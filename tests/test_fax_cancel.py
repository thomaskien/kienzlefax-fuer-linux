"""Faxabbruch mit isolierter Warteschlange und den vom Installer gelieferten Dateien."""
import json
import shutil
import subprocess
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
JOB_ID = "JOB-20261201-080000-abcdef"


def installer_source(name):
    script = ROOT / "installer-modular" / (name + ".sh")
    return script.read_text().split("<<'PY'\n", 1)[1].split("\nPY\n", 1)[0]


class FaxCancelTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)
        self.worker = types.ModuleType("worker")
        exec(compile(installer_source("worker"), "kienzlefax-worker.py", "exec"), self.worker.__dict__)
        for field, directory in [
            ("PROC", "processing"), ("QUEUE", "queue"), ("ARCH_OK", "sendeberichte"),
            ("FAIL_IN", "sendefehler/eingang"), ("FAIL_OUT", "sendefehler/berichte"),
        ]:
            path = self.base / directory
            path.mkdir(parents=True)
            setattr(self.worker, field, path)
        (self.base / "staging").mkdir()

    def create_job(self, area, status, result, **fields):
        directory = self.base / area / JOB_ID
        directory.mkdir()
        path = directory / "job.json"
        job = dict(job_id=JOB_ID, status=status, result=result, **fields)
        path.write_text(json.dumps(job))
        return path

    @unittest.skipUnless(shutil.which("php"), "PHP CLI erforderlich")
    def test_web_cancel_preserves_json_types_and_repeat_request(self):
        path = self.create_job("processing", "SENDING", {}, details=[{}, [], {"0": "a"}])
        ui = self.base / "kienzlefax.php"
        source = (ROOT / ui.name).read_text()
        for directory, target in [("/srv/kienzlefax", self.base), ("/var/spool/asterisk/fax", self.base / "fax"),
                                  ("/srv/scan/ocr", self.base / "ocr")]:
            source = source.replace("'" + directory + "'", json.dumps(str(target)))
        ui.write_text(source)
        command = ["php", "-r", '$_POST = ["action"=>"cancel_job", "where"=>"processing", '
                   '"job_id"=>$argv[1]]; require $argv[2];', JOB_ID, str(ui)]
        response = subprocess.run(command, check=True, capture_output=True, text=True)
        self.assertIn("Abbruch angefordert", response.stdout)
        job = json.loads(path.read_text())
        self.assertEqual(job["result"], {})
        self.assertEqual(job["details"], [{}, [], {"0": "a"}])
        self.assertTrue(job["cancel"]["requested"])
        self.assertTrue(job["cancel"]["requested_at"])
        job["cancel"]["handled_at"] = "2026-12-01T08:01:00Z"
        path.write_text(json.dumps(job))
        subprocess.run(command, check=True, capture_output=True)
        self.assertEqual(json.loads(path.read_text()), job)

    def test_existing_cancel_archived_from_processing_and_queue(self):
        for area, status in (("processing", "SENDING"), ("queue", "queued")):
            with self.subTest(area=area):
                path = self.create_job(area, status, [], cancel={"requested": True})
                (path.parent / "doc.pdf").write_bytes(b"synthetic original")
                with patch.object(self.worker, "_find_channels_for_job", return_value=[]), \
                     patch.object(self.worker, "build_report_pdf", side_effect=lambda j, p: p.write_bytes(b"report")), \
                     patch.object(self.worker, "merge_report_and_doc", side_effect=lambda r, d, p: p.write_bytes(b"merged")):
                    if area == "queue":
                        self.worker.step_queue_cancels()
                    else:
                        self.worker.step_cancel_processing()
                        self.worker.step_finalize_processing()
                archived_path = self.worker.FAIL_OUT / ("fax__" + JOB_ID + ".json")
                archived = json.loads(archived_path.read_text())
                self.assertEqual(archived["status"], "CANCELLED")
                self.assertEqual(archived["result"]["reason"], "cancelled")
                self.assertTrue(archived["cancel"]["handled_at"])
                self.assertFalse(path.parent.exists())
                archived_path.unlink()

    def test_hangup_preserves_concurrent_agi_result(self):
        path = self.create_job("processing", "SENDING", [], cancel={"requested": True})
        agi = self.base / "kfx_update_status.agi"
        agi.write_text(installer_source("agi").replace('Path("/srv/kienzlefax")', f"Path({str(self.base)!r})"))

        def finish_call(channel):
            args = [sys.executable, str(agi), JOB_ID, "send_end", "FAILED", "hangup", "1/2", "", "", "ANSWER", "16"]
            subprocess.run(args, input="\n", text=True, capture_output=True, check=True, timeout=5)
            return True

        with patch.object(self.worker, "_find_channels_for_job", return_value=["PJSIP/test"]), \
             patch.object(self.worker, "ami_hangup_channel", side_effect=finish_call):
            self.worker.step_cancel_processing()
        job = json.loads(path.read_text())
        self.assertEqual(job["status"], "FAILED")
        self.assertEqual(job["result"]["reason"], "cancelled")
        self.assertEqual(job["result"]["faxpages_sent"], 1)
