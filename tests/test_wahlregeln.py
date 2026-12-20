"""Regressionstests für die SIP-Ziele im isolierten Kienzlefax-Zielbaum."""
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import test_kombi as kombi
import test_schnittstelle as interface

with patch.object(sys, "path", [str(kombi.ROOT / kombi.MOD), *sys.path]):
    import modulschnittstelle as module


@unittest.skipUnless(sys.version_info >= (3, 11), "TOML-Unterstützung ab Python 3.11")
class FormatTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.work = Path(tmp.name)
        sip = self.work / "phone.conf"
        sip.write_text("[kfx-phone-in-registration]\nendpoint=provider-office\n")
        replace = patch.object(module, "PHONE_SIP", sip)
        replace.start()
        self.addCleanup(replace.stop)
        self.env = {"KFX_PHONE_IN_PROVIDER": "telekom", "KFX_PHONE_OUT_PROVIDER": "voip2gsm"}
        self.rules = '[wahlregeln]\nortsvorwahl = "030"\n'

    def test_auto_and_explicit(self):
        for table in ("", "sip_zielformate = {}\n",
                      "sip_zielformate = { another = 'national' }\n",
                      "[wahlregeln.sip_zielformate]\nanother = 'national'\n"):
            with self.subTest(table=table):
                source = self.rules+table+'[other]\nkey = "value"\n'
                result = module.fon_targets(self.work, source, self.env)
                rules = module.fon_data(result)["wahlregeln"]["sip_zielformate"]
                self.assertEqual(rules["provider-office"], "e164_plus")
                self.assertEqual("another" in rules, "another" in table)
                self.assertNotIn("kfx-phone-out-endpoint", rules)
                self.assertEqual(module.fon_targets(self.work, result, self.env), result)
                switched = dict(self.env, KFX_PHONE_IN_PROVIDER="1und1")
                self.assertNotIn("provider-office", module.fon_targets(self.work, result, switched))
                explicit = result.replace('"e164_plus"', '"digits"')
                preserved = module.fon_targets(self.work, explicit, self.env)
                self.assertEqual(module.fon_data(preserved)["wahlregeln"]["sip_zielformate"]["provider-office"],
                                 "digits")
                self.assertNotIn("KienzleFax-Automatik", preserved)
                self.assertEqual(module.fon_targets(self.work, source, switched), source)

    def test_outbound(self):
        self.env["KFX_PHONE_SEPARATE_OUTBOUND"] = "y"
        source = self.rules+'[wahlregeln.sip_zielformate]\n"provider-office" = "digits"\n'
        result = module.fon_targets(self.work, source, self.env)
        self.assertEqual(module.fon_data(result)["wahlregeln"]["sip_zielformate"],
                         {"kfx-phone-out-endpoint": "national", "provider-office": "digits"})
        self.env["KFX_PHONE_OUT_PROVIDER"] = "telekom"
        result = module.fon_targets(self.work, result, self.env)
        self.assertEqual(module.fon_data(result)["wahlregeln"]["sip_zielformate"],
                         {"kfx-phone-out-endpoint": "e164_plus", "provider-office": "digits"})
        self.env["KFX_PHONE_SEPARATE_OUTBOUND"] = "n"
        self.assertNotIn("kfx-phone-out-endpoint", module.fon_targets(self.work, result, self.env))


FON = kombi.ROOT.parent / "kienzlefon"


@unittest.skipUnless((FON / "kienzlefon/phone_plan.py").is_file() and sys.version_info >= (3, 11),
                     "Lesender Schnittstellentest benötigt die lokale KienzleFon-Referenz")
class PhonePlanTests(unittest.TestCase):
    def setUp(self):
        imports = patch.object(sys, "path", [str(FON), *sys.path])
        imports.start()
        self.addCleanup(imports.stop)
        from kienzlefon.directory import initial, append_directory, Phone
        from kienzlefon.config import load_config
        from kienzlefon.asterisk import render_extensions, resolve_transfer_features
        self.f = f = interface.SchnittstelleTests()
        f.setUp()
        self.addCleanup(f.doCleanups)
        f.fax()
        with f.t.envfile.open("a") as out:
            out.write('KFX_PHONE_IN_PROVIDER="telekom"\nKFX_PHONE_IN_SIP_NUMBER="49305550101"\n')
        self.original = f.t.envfile.read_bytes()
        self.path = f.base/"etc/kienzlefon/kienzlefon.toml"
        example = (FON / "config/kienzlefon.toml.example").read_text()
        kombi.write(self.path, example.replace("CHANGE_ME_MAIN_NUMBER", "49305550101")
                    .replace("CHANGE_ME_RED_PHONE_SECRET", "test-red-secret"))
        env = dict(KFX_PHONE_IN_SIP_USER="49305550101", KFX_PHONE_IN_SIP_PASSWORD="test",
                   KFX_PHONE_IN_SIP_DOMAIN="tel.t-online.de", KFX_PHONE_ALLOWED_CIDR="192.0.2.0/24")
        env.update({f"KFX_PHONE_ENDPOINT_{i}_PASSWORD": "test" for i in range(201, 211)})
        self.ext = "384"
        book = initial(load_config(self.path), env)
        book.phones[self.ext] = Phone(self.ext, "Mobil", kind="external", mobile="01705550123")
        self.path.write_text(append_directory(self.path.read_text(), book))
        (f.ast/"features.conf").touch()
        self.render = lambda: render_extensions(load_config(self.path), resolve_transfer_features(f.ast))
        self.plan = f.ast/"extensions-kienzlefon.conf"
        self.plan.write_text(self.render())
        self.before = self.plan.read_text()
        self.assertIn("PJSIP/491705550123@", self.before)
        interpreter = f.base/"opt/kienzlefon/venv/bin/python"
        kombi.write(interpreter, f'#!{sys.executable}\nimport sys\nsys.dont_write_bytecode=True\n'
                    f'sys.path.insert(0,{str(FON)!r})\ncode=sys.argv[3]\nsys.argv=sys.argv[3:]\nexec(code)\n')
        interpreter.chmod(0o755)
        cli = f.t.bin / "asterisk"
        cli.write_text(cli.read_text().replace('"dialplan show fax-out")', '''
          "dialplan show kzf-phone")
              if [ -f "$TEST_HOST/reject-plan" ]; then
                mv "$TEST_HOST/reject-plan" "$TEST_HOST/rejected"
              else cat "$TEST_HOST/etc/asterisk/extensions-kienzlefon.conf"; fi ;;
          "dialplan show fax-out")'''))
        f.plan("update")

    def test_upgrade(self):
        from kienzlefon.config import load_config
        from kienzlefon.dialing import decide_number, format_sip_target
        from kienzlefon.phone_plan import endpoint
        self.f.call("--pruefen")
        self.f.call("--update")
        cfg = load_config(self.path)
        self.assertEqual(self.original, self.f.t.envfile.read_bytes())
        self.assertEqual(self.plan.read_text(), self.render())
        self.assertEqual(self.plan.read_text(), self.before.replace("PJSIP/491705550123@", "PJSIP/+491705550123@"))
        self.assertEqual(endpoint(cfg, self.ext), f"Local/{self.ext}@kzf-phone/n")
        trunk = cfg.asterisk.main_outbound_endpoint
        rules = cfg.dial_rules
        for number in ("0305550102", "0049305550102", "+49305550102", "49305550102"):
            decision = decide_number(rules, number)
            self.assertEqual(format_sip_target(rules, decision, trunk), "+49305550102")
            self.assertEqual(format_sip_target(rules, decision, "another"), "49305550102")
        for number in ("110", "112", "116116", "116117"):
            self.assertEqual(format_sip_target(rules, decide_number(rules, number), trunk), number)
        self.assertFalse(decide_number(rules, "09005550101").allowed)

    def test_stale_mobile_only(self):
        self.path.write_text(self.path.read_text().replace("sip_zielformate = {}",
                             'sip_zielformate = { "kfx-phone-in-endpoint" = "e164_plus" }'))
        before = self.path.read_bytes()
        self.f.call("--update")
        self.assertEqual(before, self.path.read_bytes())
        self.assertIn("PJSIP/+491705550123@", self.plan.read_text())
        self.assertEqual(self.plan.read_text(), self.render())

    def test_live_check_failed(self):
        before = self.path.read_bytes()
        (self.f.base/"reject-plan").touch()
        self.f.call("--update", code=5)
        self.assertEqual(before, self.path.read_bytes())
        self.assertEqual(self.before, self.plan.read_text())
        self.assertEqual(self.f.call("--status")["version"], "3.5.2")


if __name__ == "__main__":
    unittest.main()
