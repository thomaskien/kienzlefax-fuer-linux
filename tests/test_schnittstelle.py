"""Abnahme der Modulschnittstelle mit lokalem Zielbaum, ohne Root oder Archivbau."""
import json
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
import unittest
from unittest.mock import patch

import test_kombi as kombi


class SchnittstelleTests(unittest.TestCase):
    def setUp(self):
        t = self.t = kombi.KombiTests()
        t.setUp()
        self.addCleanup(t.doCleanups)
        self.addCleanup(t.tearDown)
        t.pack = lambda: shutil.copytree(t.work, t.package)
        self.kim = t.prepare_kim()
        self.base = t.host
        (t.web / "kienzlefax.php").unlink()
        self.ast = self.base / "etc/asterisk"
        self.status = self.base / "var/lib/kienzle/kienzlefax.json"
        self.state = self.base / "var/lib/kienzlefax-installer"
        self.entry = t.package / "kienzlefax-installer.sh"
        self.version = json.loads((t.package / "modul.json").read_text())["version"]
        t.stub("systemctl", '''
case "$1" in
  is-active)
    if [ -f "$TEST_HOST/$2.paused" ]; then echo inactive; exit 3; fi
    echo active ;;
  stop|start)
    echo "$*" >>"$TEST_HOST/service-trace"
    if [ "$1" = start ] && [ -f "$TEST_HOST/fail" ]; then
      mv "$TEST_HOST/fail" "$TEST_HOST/failed"; exit 1
    fi
    if [ "$1" = start ] && [ -f "$TEST_HOST/interrupt" ]; then
      mv "$TEST_HOST/interrupt" "$TEST_HOST/interrupted"; kill -KILL "$PPID"; exit 1
    fi ;;
esac
exit 0''')

    def call(self, *args, code=0, answers=()):
        p = subprocess.run(["bash", self.entry, *args], env=self.t.env, cwd=self.t.cwd,
                           input="".join(x + "\n" for x in answers), capture_output=True,
                           text=True, timeout=60)
        self.assertEqual(p.returncode, code, p.stdout[-1200:] + p.stderr[-1200:])
        if args == ("--status",) and not code:
            self.assertEqual(len(p.stdout.splitlines()), 1)
            return json.loads(p.stdout)
        return p

    def plan(self, action, role=None):
        state = self.call("--status")
        step = dict(modul="kienzlefax", version=self.version, aktion=action,
                    quelle="lokal", archiv="kienzlefax.tar.gz", sha256="a"*64)
        if role:
            step["rollenplan"] = role
        plan = dict(installer="1.13", standort="praxis", registriert=[], schritte=[step],
                    bestand={"kienzlefax": state} if state["version"] else {})
        path = self.t.tmp / "plan.json"
        path.write_text(json.dumps(plan))
        self.t.env["KIENZLE_PLAN"] = str(path)
        return path

    def fax(self):
        files = {
            "etc/kienzlefax-installer.env": 'KFX_QUEUE_ONLY=n\nKFX_PHONE_QUEUE_ENABLED=y\n'
                'KFX_PHONE_ALLOWED_CIDR="192.0.2.0/24,198.51.100.0/24"\n'
                'KFX_SIP_PASSWORD="privat"\nKFX_PHONE_ENDPOINT_201_PASSWORD="privat"\n',
            "etc/asterisk/queues-kfx.conf": "[praxis]\nmember=PJSIP/201\n",
            "etc/asterisk/extensions-kfx-telefonie.conf": "[kfx-phone-in]\n[kfx-phone-queue]\n;Rufwege",
            "etc/asterisk/pjsip-kfx-telefonie.conf": "[transport-kfx-phone]\npermit=192.0.2.0/24\npermit=198.51.100.0/24\n",
            "etc/asterisk/pjsip.conf": '#tryinclude "/etc/asterisk/pjsip-kienzlefon.conf"\n',
            "etc/asterisk/extensions.conf": "[fax-out]\n[kfx_external_capacity]\n",
            "etc/asterisk/extensions-kienzlefon.conf": "[kienzlefon]\n",
            "usr/local/bin/kienzlefax-worker.py": "# alter Worker",
            "usr/local/bin/pdf_with_header.sh": "# alter Header",
            "usr/local/bin/scan-ocr-watch.sh": "# alter Watcher",
            "usr/local/bin/embed-json-in-pdf.py": "# alte Metadaten",
            "var/lib/asterisk/agi-bin/kfx_update_status.agi": "# alte AGI",
            "var/www/html/kienzlefax.php": "<?php\n$APP_VERSION = '3.5.2';\n",
            "var/www/html/faxton.mp3": "alter Ton",
            "srv/kienzlefax/config/sources.json": '{"custom": "Ortsdaten"}',
        }
        for name, value in files.items():
            kombi.write(self.base / name, value)
        self.t.envfile.chmod(0o600)
        (self.base / "kienzlefax-worker.paused").touch()
        return files

    def test_empty_status_preflight_and_protocol(self):
        self.assertEqual(self.call("--status"), dict(modul="kienzlefax", version=None, funktionen={}))
        for role in ("fax", "kim", "fon", "fax-kim", "fax-fon", "kim-fon", "fax-kim-fon"):
            path = self.plan("installieren", role)
            raw = path.read_bytes()
            self.call("--pruefen")
            self.assertEqual(path.read_bytes(), raw)
        self.assertFalse(self.state.exists())
        self.assertFalse(self.status.exists())
        self.call("--installieren", "--rollenplan", "kim", code=3)
        self.call("--update", "--rollenplan", "fon", code=3)
        self.call("--installieren", code=3)
        self.call("--konfigurieren", code=3)
        (self.t.package / "faxton.mp3").write_bytes(b"falsch")
        self.call("--pruefen", code=3)

    def test_install_and_recheck(self):
        plan = self.plan("installieren", "kim")
        self.call("--pruefen")
        self.call("--installieren", "--rollenplan", "kim", answers=[*self.kim, "test", "n"])
        after = self.call("--status")
        self.assertEqual(after, json.loads(self.status.read_text()))
        self.assertEqual(after["version"], self.version)
        self.assertEqual(after["funktionen"], dict(fax=False, kim=True, telefoniebasis=False))
        self.assertEqual(0o600, self.status.stat().st_mode & 0o777)
        self.assertNotIn("example", self.status.read_text())
        self.call("--installieren", "--rollenplan", "kim", code=3)
        self.t.env.pop("KIENZLE_PLAN")
        self.call("--installieren", "--rollenplan", "kim", code=3)
        self.call("--konfigurieren", "--rollenplan", "fax", code=3)
        self.call("--konfigurieren", answers=["1", "", "n"])
        self.assertEqual(after, self.call("--status"))
        self.assertTrue(plan.is_file())

    def test_extend_fon_without_touching_asterisk(self):
        answers = kombi.PHONE_ANSWERS
        self.plan("installieren", "fon")
        self.call("--installieren", "--rollenplan", "fon",
                  answers=["n", "queue-test", "", "", "", "", *answers[:2], *answers[3:], "n", "y", ""])
        self.assertEqual(self.call("--status")["funktionen"],
                         dict(fax=False, kim=False, telefoniebasis=True))
        kombi.write(self.ast / "extensions-kienzlefon.conf", "[kienzlefon]\n")
        files = {f: f.read_bytes() for f in self.ast.glob("*.conf")}
        self.plan("konfigurieren", "kim-fon")
        self.call("--pruefen")
        self.call("--konfigurieren", "--rollenplan", "kim-fon", answers=[*self.kim, "n"])
        self.assertEqual(files, {f: f.read_bytes() for f in self.ast.glob("*.conf")})
        self.assertEqual(self.call("--status")["funktionen"], dict(fax=False, kim=True, telefoniebasis=True))

    def test_extend_fon_with_fax(self):
        answers = kombi.PHONE_ANSWERS
        self.call("--installieren", "--rollenplan", "fon",
                  answers=["n", "queue-test", "", "", "", "", *answers[:2], *answers[3:], "n", "y", ""])
        phone = self.ast / "pjsip-kfx-telefonie.conf"
        with phone.open("a") as out:
            out.write("\npermit=198.51.100.0/24\n")
        before = phone.read_bytes()
        for kind in ("pjsip", "extensions"):
            kombi.write(self.ast / f"{kind}-kienzlefon.conf", "[kienzlefon]\n")
        self.plan("konfigurieren", "fax-fon")
        self.call("--konfigurieren", "--rollenplan", "fax-fon",
                  answers=["n", *kombi.FAX_ANSWERS, "n", "n", "n", "", "n"])
        self.assertEqual(phone.read_bytes(), before)
        for kind in ("pjsip", "extensions"):
            self.assertIn(f"{kind}-kienzlefon.conf", (self.ast / f"{kind}.conf").read_text())
        self.assertNotIn("[kfx_external_capacity]", (self.ast / "extensions-kfx-telefonie.conf").read_text())
        self.assertEqual(self.call("--status")["funktionen"], dict(fax=True, kim=False, telefoniebasis=True))

    def test_reference_contract(self):
        script = kombi.ROOT.parent / "kombi-installer-fon-fax/kienzlefon-installieren.sh"
        if not script.is_file():
            self.skipTest("Lokale Universalinstaller-Referenz nicht vorhanden")
        program = script.read_text().split("3<<'PYTHON_TOOL'\n", 1)[1].split("\nPYTHON_TOOL", 1)[0]
        api = {"__name__": "reference", "REGISTRY": self.status.parent}
        with patch.object(sys, "argv", ["reference", str(script), "1.13"]):
            exec(compile(program, str(script), "exec"), api)
        api["REGISTRY"] = self.status.parent
        meta = api["manifest_data"]("kienzlefax", (self.t.package / "modul.json").read_bytes())
        self.assertEqual(meta["installer"], self.entry.name)
        self.assertEqual(set(meta["funktionen"]), api["ROLE_KEYS"]["kienzlefax"])
        self.fax()
        before = api["status_data"]("kienzlefax", json.dumps(self.call("--status")))
        step = dict(modul="kienzlefax", aktion="update", version=self.version)
        self.call(*api["arguments"]("kienzlefax", step))
        after = api["status_data"]("kienzlefax", json.dumps(self.call("--status")))
        api["verify_result"](step, before, after)

    def test_legacy_update_and_paused_worker(self):
        old = self.fax()
        status = self.call("--status")
        self.assertEqual(status["version"], "3.5.2")
        self.assertNotIn("privat", str(status))
        denied = self.call(answers=["3"], code=3)
        self.assertIn("Bitte zuerst aktualisieren", denied.stderr)
        self.assertNotIn("Provider-Auswahl", denied.stdout)
        self.assertFalse(self.status.exists())
        self.plan("update")
        self.call("--pruefen")
        self.t.env["TEST_CHANNELS"] = "1"
        self.call("--update", code=4)
        self.assertFalse((self.base / "service-trace").exists())
        self.t.env["TEST_CHANNELS"] = "0"
        self.call("--update")
        changed = self.call("--status")
        self.assertEqual(changed, {**status, "version": self.version})
        self.assertEqual(changed, json.loads(self.status.read_text()))
        for name in old:
            if name.startswith(("etc/", "srv/")):
                self.assertEqual((self.base / name).read_text(), old[name])
        self.assertNotIn("kienzlefax-worker", (self.base / "service-trace").read_text())
        self.call("--update", code=3)

    def test_call_during_service_stop(self):
        old = self.fax()
        self.t.stub("asterisk", '''case "$2" in
            "core show channels count")
                if [ -f "$TEST_HOST/service-trace" ]; then echo "1 active channel"
                else echo "0 active channels"; fi ;;
            "dialplan show fax-out") echo "Context fax-out" ;;
            "queue show praxis") echo "praxis has 1 call" ;;
        esac''')
        self.call("--update", code=4)
        self.assertFalse((self.state / "update").exists())
        self.assertEqual(self.call("--status")["version"], "3.5.2")
        for path, content in old.items():
            self.assertEqual((self.base / path).read_text(), content)
        self.assertEqual((self.base / "service-trace").read_text().splitlines(),
                         ["stop scan-ocr", "stop scan-ocr-fax", "start scan-ocr", "start scan-ocr-fax"])

    def test_kim_update_in_progress_and_paused(self):
        files = {
            "etc/kienzlefax-installer.env": "KFX_FAX_ENABLED=n\nKFX_KIM_ENABLED=y\n",
            "etc/kienzlekim/smtp.json": '{"password":"privat"}',
            "etc/kienzlekim/directory.json": '{"port":636}',
            "usr/local/bin/kienzlekim.py": "# alter KIM-Worker",
            "var/www/html/kienzlefax.php": "<?php\n$APP_VERSION = '3.5.3';\n",
        }
        for name, value in files.items():
            kombi.write(self.base / name, value)
        (self.base / "kienzlekim.paused").touch()
        self.t.stub("python3", f'''if [ "$2" = -c ]; then exit 0; fi
            exec "{sys.executable}" "$@"''')
        db = self.base / "var/lib/kienzlekim/kim.sqlite"
        db.parent.mkdir(parents=True)
        connection = sqlite3.connect(db)
        self.addCleanup(connection.close)
        connection.executescript("CREATE TABLE deliveries(state TEXT); INSERT INTO deliveries VALUES('sending');")
        self.plan("update")
        self.call("--pruefen", code=4)
        self.call("--update", code=4)
        connection.executescript("UPDATE deliveries SET state='accepted';")
        original = db.read_bytes()
        self.call("--pruefen")
        self.call("--update")
        self.assertEqual(db.read_bytes(), original)
        for name, value in files.items():
            if name.startswith("etc/"):
                self.assertEqual((self.base / name).read_text(), value)
        self.assertFalse((self.base / "service-trace").exists())
        self.assertEqual(self.call("--status")["version"], self.version)
        self.assertNotIn("privat", self.status.read_text())

    def test_fault_recovery(self):
        old = self.fax()
        for event in ("fail", "interrupt"):
            (self.base / event).touch()
            if event == "interrupt":
                self.call("--update", code=137)
                self.call("--status", code=6)
                self.call("--pruefen", code=6)
            self.call("--update", code=5)
            self.assertEqual(self.call("--status")["version"], "3.5.2")
            self.assertFalse(self.status.exists())
            for path, content in old.items():
                self.assertEqual((self.base / path).read_text(), content)
        self.assertFalse((self.state / "update").exists())

    def test_broken_restore(self):
        self.fax()
        (self.base / "interrupt").touch()
        self.call("--update", code=137)
        backup = next(p for p in (self.state / "update").iterdir() if p.name.isdigit())
        backup.write_bytes(b"defekt")
        self.call("--update", code=6)
        self.call("--status", code=6)

    def test_disable_veto_and_fon(self):
        self.fax()
        original = self.t.envfile.read_bytes()
        self.call("--rollenplan", "fax", code=3)
        self.assertEqual(self.t.envfile.read_bytes(), original)
        (self.ast / "extensions-kienzlefon.conf").unlink()
        # Eine Abwahl im interaktiven Fachmenü darf keine Systemdatei verändern.
        self.t.envfile.write_text("KFX_QUEUE_ONLY=y\nKFX_PHONE_QUEUE_ENABLED=y\n")
        for reply in ("", "n"):
            p = self.call(answers=["1", "3", "n", *self.kim, "test", "n", reply], code=2)
            self.assertIn("Praxisqueue", p.stdout)
            self.assertEqual(self.t.envfile.read_text(), "KFX_QUEUE_ONLY=y\nKFX_PHONE_QUEUE_ENABLED=y\n")
            self.assertEqual((self.base / "etc/hosts").read_text(), "ALT\n")
            self.assertFalse(self.status.exists())
        self.call("--status", code=3)


if __name__ == "__main__":
    unittest.main()
