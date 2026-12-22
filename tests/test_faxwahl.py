"""Faxziele aus echten KienzleFax-Rufplänen in einem isolierten Zielbaum prüfen."""
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import test_kombi as kombi
import test_schnittstelle as interface

with patch.object(sys, "path", [str(kombi.ROOT / kombi.MOD), *sys.path]):
    import modulschnittstelle as module


class FaxwahlTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.work = Path(tmp.name).resolve()
        self.script = kombi.ROOT / kombi.MOD / "extensions.sh"
        self.env = {"PATH": str(self.work) + os.pathsep + os.environ["PATH"]}
        if sys.platform == "darwin":
            sed = self.work / "sed"
            sed.write_text('#!/bin/sh\nif [ "$1" = -i ]; then shift; exec /usr/bin/sed -i "" "$@"; fi\n'
                           'exec /usr/bin/sed "$@"\n')
            sed.chmod(0o755)

    def render(self, provider, **values):
        settings = dict(KFX_PROVIDER=provider, KFX_SIP_NUMBER="49305550101", KFX_FAX_DID="49305550101")
        settings.update(values)
        options = self.work / "options"
        options.write_text("".join(f"{key}={value}\n" for key, value in settings.items()))
        subprocess.run(["bash", self.script, "--render", options, self.work], check=True, env=self.env)
        text = (self.work / "extensions.conf").read_text()
        self.assertEqual(module.fax_targets(text, self.script.read_text(), settings), text)
        return text

    def test_telekom_direct_and_foreign(self):
        plan = module.section(self.render("telekom"), "fax-out")
        self.assertIn("Set(NORM=+${EXTEN})", plan)
        self.assertNotIn("Set(NORM=0", plan)
        self.assertIn("Dial(PJSIP/${NORM}@kfx-provider-endpoint,60,gU(kfx_sendfax^", plan)
        self.assertIn("exten => _+49X.,1,Goto(${EXTEN:1},1)", plan)
        self.assertIn("exten => _0049X.,1,Goto(${EXTEN:2},1)", plan)
        self.assertIn("exten => _0[1-9]X.,1,Goto(49${EXTEN:1},1)", plan)
        self.assertEqual(plan.count("Gosub(kfx_external_capacity,primary-fax,1)"), 2)
        foreign = plan.split("exten => _0X.,", 1)[1]
        self.assertIn("Dial(PJSIP/${EXTEN}@kfx-provider-endpoint,60,", foreign)

    @unittest.skipUnless(shutil.which("php"), "PHP CLI erforderlich")
    def test_web_worker_and_sip(self):
        web = (kombi.ROOT / "kienzlefax.php").read_text()
        php = re.search(r"(?ms)^function normalize_fax_number\(.*?^\}", web)[0]
        inputs = ["0305550102", "0049305550102", "+49305550102", "49305550102"]
        numbers = subprocess.check_output(
            ["php", "-n", "-r", php + ' foreach(array_slice($argv,1) as $n) echo normalize_fax_number($n), PHP_EOL;',
             "--", *inputs], text=True).splitlines()
        worker = (kombi.ROOT / kombi.MOD / "worker.sh").read_text()
        ns = {"re": re}
        exec(re.search(r"(?ms)^def normalize_number\(.*?\n\n", worker)[0], ns)
        numbers = [ns["normalize_number"](n) for n in numbers]
        self.assertEqual(numbers, ["49305550102"] * 4)
        for provider in ("telekom", "1und1", "voip2gsm", "sipgate", "fonial", "manual"):
            with self.subTest(provider=provider):
                plan = module.section(self.render(provider, KFX_PHONE_IN_PROVIDER="telekom",
                                                  KFX_PHONE_IN_SIP_TARGET_FORMAT="digits"), "fax-out")
                rule = plan.split("exten => _49X.,1,", 1)[1].split("exten => ", 1)[0]
                value = re.search(r"Set\(NORM=([^)]+)\)", rule)[1]
                target = re.search(r"Dial\(PJSIP/([^,]+),", rule)[1]
                expected = "+49305550102" if provider == "telekom" else "0305550102"
                for number in numbers:
                    norm = value.replace("${EXTEN:2}", number[2:]).replace("${EXTEN}", number)
                    self.assertEqual(target.replace("${NORM}", norm), expected + "@kfx-provider-endpoint")
                self.assertEqual("; BEGIN voip2gsm" in plan, provider == "voip2gsm")

    def test_selected_sender(self):
        extra = dict(KFX_FAX_LINE_COUNT="2", KFX_FAX_2_PROVIDER="telekom",
                     KFX_FAX_2_SIP_NUMBER="49305550202", KFX_FAX_2_DID="49305550202")
        first = self.render("1und1", **extra)
        second = self.render("1und1", KFX_FAX_DEFAULT="2", **extra)
        self.assertIn("Set(NORM=0${EXTEN:2})", first)
        self.assertIn("Set(NORM=+${EXTEN})", second)
        self.assertIn("Set(CALLERID(num)=49305550202)", second)
        self.assertIn("Dial(PJSIP/${NORM}@kfx-fax-2-endpoint,60,", second)
        for name in ("fax-in", "kfx-provider-in", "kfx_external_capacity", "kfx_sendfax"):
            self.assertEqual(module.section(first, name), module.section(second, name))
        extra["KFX_FAX_2_PROVIDER"] = "voip2gsm"
        other = self.render("telekom", KFX_FAX_DEFAULT="2", **extra)
        self.assertIn("Set(NORM=0${EXTEN:2})", other)
        self.assertNotIn("; BEGIN KFX Faxziel", other)

    def legacy(self):
        f = interface.SchnittstelleTests()
        f.setUp()
        self.addCleanup(f.doCleanups)
        f.fax()
        for name in ("extensions-kienzlefon.conf", "extensions-kfx-telefonie.conf", "pjsip-kfx-telefonie.conf",
                     "queues-kfx.conf"):
            (f.ast / name).unlink()
        f.t.envfile.write_text("KFX_QUEUE_ONLY=n\nKFX_PHONE_QUEUE_ENABLED=n\nKFX_PROVIDER=telekom\n"
                               "KFX_FAX_DID=49305550101\nKFX_SIP_NUMBER=49305550101\n")
        web = f.t.web / "kienzlefax.php"
        web.write_text(web.read_text().replace("3.5.2", "3.5.7"))
        path = f.ast / "extensions.conf"
        path.write_text(self.render("1und1") + "\n[custom]\nexten => s,1,NoOp(test)\n")
        f.plan("update")
        return f, path

    def test_fax_only_update(self):
        f, path = self.legacy()
        before = path.read_bytes()
        unchanged = {p: p.read_bytes() for p in (f.t.envfile, *f.ast.glob("*.conf")) if p != path}
        f.call("--pruefen")
        f.t.env["TEST_CHANNELS"] = "1"
        f.call("--update", code=4)
        self.assertEqual(before, path.read_bytes())
        f.t.env["TEST_CHANNELS"] = "0"
        f.call("--update")
        self.assertEqual(path.read_text(), self.render("telekom") + "\n[custom]\nexten => s,1,NoOp(test)\n")
        self.assertEqual(f.call("--status")["version"], f.version)
        self.assertEqual(unchanged, {p: p.read_bytes() for p in unchanged})

    def test_unrecognized_fax_route(self):
        f, path = self.legacy()
        path.write_text(path.read_text().replace("Set(NORM=0", "Set(NORM=99"))
        before = path.read_bytes()
        self.assertIn("[fax-out]", f.call("--pruefen", code=3).stderr)
        f.call("--update", code=3)
        self.assertEqual(path.read_bytes(), before)
        self.assertFalse((f.base / "service-trace").exists())

    def test_rollback_stale_live_plan(self):
        f, path = self.legacy()
        old = path.read_bytes()
        cli = f.t.bin / "asterisk"
        cli.write_text(cli.read_text().replace('cat "$TEST_HOST/etc/asterisk/extensions.conf"', ':'))
        f.call("--update", code=5)
        self.assertEqual(path.read_bytes(), old)
        self.assertEqual(f.call("--status")["version"], "3.5.7")


if __name__ == "__main__":
    unittest.main()
