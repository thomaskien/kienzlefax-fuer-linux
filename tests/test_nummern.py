"""Fachmenü mit simuliertem Debian-Host, ohne Netzwerk, Paketbau oder Root."""

from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch

import test_kombi as kombi
import test_schnittstelle as interface


def account(number, *, new=False, secret="test", provider="1"):
    auth = [secret, secret] if new else ["n"]
    return [provider, number, "", *auth, "", "", "", ""]


class InstallTests(unittest.TestCase):
    def test_phone_only(self):
        fixture = interface.SchnittstelleTests()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        fixture.plan("installieren", "fon")
        phone = kombi.PHONE_ANSWERS
        fixture.call("--installieren", "--rollenplan", "fon", answers=[
            "n", "queue-test", "", "", "", "", *phone[:2], *phone[3:], "n", "y", ""])
        fixture.plan("konfigurieren")
        fixture.call("--konfigurieren", answers=["3", "h", *account("9002"), "j"])
        self.assertIn("username=9002", (fixture.ast/"pjsip-kfx-telefonie.conf").read_text())
        self.assertIn("CALLERID(num)=9002", (fixture.ast/"extensions-kfx-telefonie.conf").read_text())
        self.assertNotIn("[fax-in]", (fixture.ast/"extensions.conf").read_text())

    def test_extra_line_from_start(self):
        fixture = interface.SchnittstelleTests()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        cli = fixture.t.bin / "asterisk"
        cli.write_text(cli.read_text().replace("for reg in kfx-provider ", "for reg in kfx-provider kfx-fax-2 "))
        fax = kombi.FAX_ANSWERS.copy()
        fax[13] = "y"
        fixture.plan("installieren", "fax")
        fixture.call("--installieren", "--rollenplan", "fax", answers=[
            *fax, *[""]*4, "n", "y", "n", "", "h", *account("4001", new=True),
            "", "", "", "s", "2", "w", "j", "n"])
        self.assertIn("[kfx-fax-2]", (fixture.ast/"pjsip.conf").read_text())
        plan = (fixture.ast/"extensions.conf").read_text()
        self.assertIn("4001,1,Goto(fax-in,4001,1)", plan)
        self.assertIn("@kfx-fax-2-endpoint,60", plan)
        self.assertFalse(fixture.call("--status")["funktionen"]["kim"])

    @unittest.skipUnless((kombi.ROOT.parent/"kienzlefon/config/kienzlefon.toml.example").is_file()
                         and sys.version_info >= (3, 11), "KienzleFon mit Python ab 3.11 erforderlich")
    def test_kienzlefon_reference_config(self):
        fon = kombi.ROOT.parent / "kienzlefon"
        with patch.object(sys, "path", [str(fon), str(kombi.ROOT/kombi.MOD), *sys.path]):
            from kienzlefon.config import load_config
            from kienzlefon.directory import initial, append_directory
            import modulschnittstelle as module
            with tempfile.TemporaryDirectory() as name:
                work = Path(name).resolve()
                path = work / "kienzlefon.toml"
                text = (fon/"config/kienzlefon.toml.example").read_text()
                path.write_text(text.replace("CHANGE_ME_MAIN_NUMBER", "4923311234")
                                .replace("CHANGE_ME_RED_PHONE_SECRET", "test-red-secret"))
                old = dict(KFX_FAX_DID="4923311001", KFX_SIP_NUMBER="4923311001",
                           KFX_PHONE_IN_SIP_DOMAIN="sip.1und1.de", KFX_PHONE_IN_SIP_USER="4923311234",
                           KFX_PHONE_IN_SIP_NUMBER="4923311234", KFX_PHONE_IN_SIP_PASSWORD="test",
                           KFX_PHONE_IN_SIP_EXPIRATION="300", KFX_PHONE_IN_SIP_OUTBOUND_PROXY="")
                old.update({f"KFX_PHONE_ENDPOINT_{i}_PASSWORD": "test" for i in range(201, 211)})
                book = initial(load_config(path), old)
                path.write_text(append_directory(path.read_text(), book))
                before = load_config(path)
                (work/"options").write_text("KFX_FAX_ENABLED=y\n")
                env = dict(old, KFX_FAX_DID="4923318001", KFX_SIP_NUMBER="4923318001",
                           KFX_PHONE_IN_SIP_NUMBER="4923318002", KFX_PHONE_IN_SIP_USER="4923318002")
                with patch.object(module, "ROOT", work):
                    module.sync_fon(work, path.read_bytes(), old, env, True)
                new = load_config(path)
                self.assertEqual(new.asterisk.main_outbound_number, env["KFX_PHONE_IN_SIP_NUMBER"])
                self.assertEqual(new.directory.lines["main"].did, env["KFX_PHONE_IN_SIP_NUMBER"])
                self.assertEqual(new.directory.fax, env["KFX_FAX_DID"])
                self.assertEqual(new.directory.phones, before.directory.phones)
                self.assertEqual(new.ivr, before.ivr)


class NumberTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixture = cls.fixture = interface.SchnittstelleTests()
        fixture.setUp()
        cls.addClassCleanup(fixture.doCleanups)
        t = fixture.t
        # Der Einzelstart soll KIM schon bei „Vollständig“ optional anbieten.
        fixture.call(answers=["1", "y", *fixture.kim, *kombi.FAX_ANSWERS, "y",
                              *kombi.PHONE_ANSWERS, "n", "n", "y", "n", "", "n"])
        cls.host = t.host
        cls.ast = fixture.ast
        cls.env = t.envfile
        cls.kim = cls.host / "etc/kienzlekim"
        cls.toml = cls.host / "etc/kienzlefon/kienzlefon.toml"
        cls.baseline = t.tmp / "original"
        shutil.copytree(t.host, cls.baseline)
        cls.cli = (t.bin / "asterisk").read_text()
        cls.cli = cls.cli.replace("for reg in kfx-provider ", "for reg in kfx-provider kfx-fax-2 kfx-fax-3 ")
        systemctl = t.bin / "systemctl"
        systemctl.write_text(systemctl.read_text().replace('case "$1" in',
            'echo "systemctl $*" >>"$TEST_TRACE"\ncase "$1" in'))

    def setUp(self):
        t = self.fixture.t
        self.host.rename(t.tmp / self._testMethodName)
        shutil.copytree(self.baseline, self.host)
        (t.bin / "asterisk").write_text(self.cli)
        t.trace.write_text("")
        self.fixture.plan("konfigurieren")

    def snapshot(self):
        return {f: f.read_bytes() for d in (self.host/"etc", self.host/"var/lib/kienzle")
                for f in d.rglob("*") if f.is_file()}

    def attach(self):
        kombi.write(self.toml, """[asterisk]
hauptausgang_endpoint = "kfx-phone-in-endpoint"
hauptausgang_nummer = "1002"
[wahlregeln]
ortsvorwahl = ""
praxisrufnummer = "1002"
[telefonie]
fax = "1001"
cidr = "192.0.2.0/24"
[[telefonie.lines]]
id = "main"
did = "1002"
user = "1002"
domain = "sip.1und1.de"
password = "test"
outbound_proxy = ""
expiration = 300
route = "priority"
outbound = true
[[telefonie.lines]]
id = "direct-red"
did = "5003"
route = "red"
""")
        kombi.write(self.ast/"extensions-kienzlefon.conf", "[kzf-main]\n same => n,Set(KZF_OUT_CALLERID=1002)\n")
        kombi.write(self.ast/"pjsip-kienzlefon.conf", "[station]\n")
        plan = self.ast/"extensions.conf"
        plan.write_text(plan.read_text().replace("[kfx-provider-in]\n", """[kfx-provider-in]
exten => 5004,1,Goto(kfx-phone-in,s,1)
; kienzlefon direct did routes begin
exten => 5003,1,Goto(kzf-in-direct-red,5003,1)
; kienzlefon direct did routes end
""") + '#tryinclude "/etc/asterisk/extensions-kienzlefon.conf"\n')
        pjsip = self.ast/"pjsip.conf"
        pjsip.write_text(pjsip.read_text()+'#tryinclude "/etc/asterisk/pjsip-kienzlefon.conf"\n'
                         '; kienzlefon endpoint names begin\n[201](+type=endpoint)\ncallerid="A" <201>\n; kienzlefon endpoint names end\n')

    def test_change_both_with_fon(self):
        self.attach()
        before = self.snapshot()
        result = self.fixture.call("--konfigurieren", answers=[
            "2", "b", "1", "j", *account("3001"), "", "", "", "w", "3", "h", *account("3002"), "j"])
        self.assertIn("Änderungsübersicht", result.stdout)
        self.assertIn("KIM bleibt unverändert", result.stdout)
        plan = (self.ast/"extensions.conf").read_text()
        for value in ("3002,1,Goto(kfx-phone-in,s,1)", "3001,1,Goto(fax-in,3001,1)",
                      "5003,1,Goto(kzf-in-direct-red", "5004,1,Goto(kfx-phone-in,s,1)",
                      "extensions-kienzlefon.conf", "Set(CALLERID(num)=3001)"):
            self.assertIn(value, plan)
        self.assertNotIn("1001,1,Goto", plan)
        self.assertNotIn("1002,1,Goto", plan)
        self.assertIn("username=3002", (self.ast/"pjsip-kfx-telefonie.conf").read_text())
        self.assertIn("KZF_OUT_CALLERID=3002", (self.ast/"extensions-kienzlefon.conf").read_text())
        sip = (self.ast/"pjsip.conf").read_text()
        self.assertIn('callerid="A" <201>', sip)
        self.assertIn("username=3001", sip)
        self.assertIn("pjsip-kienzlefon.conf", sip)
        for marker in ('did = "3002"', 'fax = "3001"', 'route = "priority"', 'route = "red"',
                       'hauptausgang_nummer = "3002"'):
            self.assertIn(marker, self.toml.read_text())
        for path, data in before.items():
            if path.parent == self.kim or path.name in ("queues-kfx.conf", "pjsip-kienzlefon.conf"):
                self.assertEqual(path.read_bytes(), data)
        self.assertNotIn("55-kim", self.fixture.t.trace.read_text())
        self.assertNotRegex(self.fixture.t.trace.read_text(), r"systemctl (?:restart|start|stop) ")
        self.assertEqual(self.env.stat().st_mode & 0o777, 0o600)

    def test_add_default_and_remove(self):
        secret = r'new$|;&"\`'
        result = self.fixture.call("--konfigurieren", answers=[
            "2", "h", *account("4001", new=True, secret=secret, provider="6"),
            "", "n", "y", "s", "2", "w", "j"])
        self.assertNotIn(secret, result.stdout+result.stderr)
        plan = (self.ast/"extensions.conf").read_text()
        self.assertNotIn("4001,1,Goto(fax-in", plan)
        self.assertIn("Set(CALLERID(num)=4001)", plan)
        self.assertIn("@kfx-fax-2-endpoint,60", plan)
        self.assertIn("exten => _0049X.", plan)
        self.assertIn("[kfx-fax-2]", (self.ast/"pjsip.conf").read_text())
        self.assertEqual(self.fixture.t.shell("-c", 'source "$1"; printf "%s" "$KFX_FAX_2_SIP_PASSWORD"',
                                              "_", self.env), secret)
        self.fixture.call("--konfigurieren", answers=["2", "e", "2", "j", "w", "j"])
        self.assertNotIn("KFX_FAX_2_", self.env.read_text())
        self.assertNotIn("kfx-fax-2", (self.ast/"pjsip.conf").read_text())
        self.assertIn("@kfx-provider-endpoint,60", (self.ast/"extensions.conf").read_text())

    def test_reject_stale_fax_module_after_phone_menu(self):
        script = self.fixture.t.package / kombi.MOD / "extensions.sh"
        original = script.read_text()
        self.addCleanup(script.write_text, original)
        script.write_text(original.replace("# KFX_FAX_FORMATS=1", ""))
        before = self.snapshot()
        for answers in (["2"], ["3", "h", *account("3002"), "2"]):
            with self.subTest(start=answers[0]):
                result = self.fixture.call("--konfigurieren", answers=answers, code=3)
                self.assertIn("Faxwahlregeln", result.stderr)
                self.assertEqual(self.snapshot(), before)

    def test_fax_provider_follows_sender(self):
        phone = self.ast / "extensions-kfx-telefonie.conf"
        original_phone = phone.read_bytes()
        self.fixture.call("--konfigurieren", answers=[
            "2", "h", "2", "0305550101", "alias@example.invalid", "test", "test", "", "", "", "",
            "", "", "", "s", "2", "w", "j"])
        plan = self.ast / "extensions.conf"
        self.assertIn("Set(NORM=+${EXTEN})", plan.read_text())
        self.assertIn("Dial(PJSIP/${NORM}@kfx-fax-2-endpoint,60,", plan.read_text())
        sip = self.ast / "pjsip.conf"
        trunks = sip.read_bytes()
        self.fixture.call("--konfigurieren", answers=["2", "s", "1", "w", "j"])
        self.assertIn("Set(NORM=0${EXTEN:2})", plan.read_text())
        self.assertIn("Dial(PJSIP/${NORM}@kfx-provider-endpoint,60,", plan.read_text())
        self.assertNotIn("; BEGIN KFX Faxziel", plan.read_text())
        self.assertEqual(trunks, sip.read_bytes())
        self.assertEqual(original_phone, phone.read_bytes())

    def test_new_tls_and_promote_second(self):
        kombi.write(self.host/"etc/ssl/certs/ca-certificates.crt", "Test")
        result = self.fixture.call("--konfigurieren", answers=[
            "2", "h", *account("9001", new=True, provider="5"), "", "", "", "w", "j"])
        self.assertIn("Asterisk-Neustart", result.stdout)
        self.fixture.call("--konfigurieren", answers=["2", "e", "1", "j", "w", "j"])
        self.assertEqual(self.fixture.t.trace.read_text().count("systemctl restart asterisk"), 1)
        sip = (self.ast/"pjsip.conf").read_text()
        self.assertIn("username=9001", sip)
        self.assertNotIn("kfx-fax-2", sip)
        self.assertIn("transport=transport-1und1-tls", sip)
        plan = (self.ast/"extensions.conf").read_text()
        self.assertIn("Set(CALLERID(num)=9001)", plan)
        self.assertNotIn("1001,1,Goto", plan)

    def test_receive_disabled_without_changing_trunk(self):
        sip = self.ast/"pjsip.conf"
        original = sip.read_bytes()
        self.fixture.call("--konfigurieren", answers=["2", "b", "1", "n", "", "n", "y", "w", "j"])
        self.assertEqual(sip.read_bytes(), original)
        plan = (self.ast/"extensions.conf").read_text()
        self.assertNotIn("1001,1,Goto(fax-in", plan)
        self.assertIn("Set(CALLERID(num)=1001)", plan)
        self.assertIn("disabled,1,Hangup(21)", plan)

    def test_change_phone_provider_with_fon(self):
        self.attach()
        self.fixture.call("--konfigurieren", answers=["3", "h", *account("9002", new=True, provider="6"), "j"])
        self.assertIn('"kfx-phone-in-endpoint" = "national"', self.toml.read_text())
        self.assertIn('domain = "b.vsip.eu"', self.toml.read_text())
        self.assertIn("username=9002", (self.ast/"pjsip-kfx-telefonie.conf").read_text())

    def test_interrupt_and_recover(self):
        before = self.snapshot()
        cli = self.fixture.t.bin / "asterisk"
        cli.write_text(self.cli.replace('"pjsip show registrations")', '''"pjsip reload") kill -KILL "$PPID" ;;
          "pjsip show registrations")'''))
        result = self.fixture.call("--konfigurieren", answers=["3", "h", *account("9002"), "j"], code=137)
        self.assertTrue((self.fixture.state / "rufnummern/journal.json").is_file(), result.stdout)
        cli.write_text(self.cli)
        self.fixture.call("--status", code=6)
        self.fixture.call("--konfigurieren", code=5)
        self.assertEqual(self.snapshot(), before)

    def test_receive_and_collisions(self):
        self.attach()
        result = self.fixture.call("--konfigurieren", answers=[
            "2", "h", *account("5003", new=True), "", "", "",
            "h", *account("1002", new=True), "", "", "",
            "h", "1", "1001", "6001", "test", "test", *[""]*7,
            "h", *account("6002", new=True), "", "", "n", "s", "2", "w", "j"])
        self.assertIn("Direktwahl", result.stdout)
        self.assertIn("Telefonie belegt", result.stdout)
        self.assertIn("SIP-Anmeldung für Fax 2", result.stdout)
        self.assertIn("Standardabsender auswählen", result.stdout)
        plan = (self.ast/"extensions.conf").read_text()
        self.assertIn("6002,1,Goto(fax-in,6002,1)", plan)
        self.assertIn("6002,1,Goto(1001,1)", plan)
        self.assertIn("@kfx-provider-endpoint,60", plan)

    def test_cancel_queue_and_full_kim(self):
        before = self.snapshot()
        self.fixture.call("--konfigurieren", answers=["3", "h", *account("4002"), "n"], code=2)
        self.assertEqual(self.snapshot(), before)
        self.fixture.call("--konfigurieren", answers=["5", "7", "j", "j"])
        self.assertIn("maxlen=7", (self.ast/"queues-kfx.conf").read_text())
        self.assertIn('KFX_QUEUE_WAITING} >= 7', (self.ast/"extensions-kfx-telefonie.conf").read_text())
        self.attach()
        self.fixture.call("--konfigurieren", answers=["1", "1"])
        self.assertTrue(self.fixture.call("--status")["funktionen"]["kim"])
        self.assertNotIn("55-kim.sh", self.fixture.t.trace.read_text())
        for path, data in before.items():
            if path.parent == self.kim:
                self.assertEqual(path.read_bytes(), data)

    def test_restore_on_registration_failure(self):
        self.attach()
        before = self.snapshot()
        cli = self.fixture.t.bin / "asterisk"
        cli.write_text(self.cli.replace('"pjsip show registrations")', '''"pjsip show registrations")
            if grep -q '^username=8002$' "$TEST_HOST/etc/asterisk/pjsip-kfx-telefonie.conf"; then exit 1; fi'''))
        result = self.fixture.call("--konfigurieren", answers=["3", "h", *account("8002"), "y"], code=5)
        self.assertIn("wiederhergestellt", result.stderr)
        self.assertEqual(self.snapshot(), before)
        self.assertFalse((self.fixture.state / "rufnummern").exists())

    def test_full_keeps_kim_and_disable_needs_confirmation(self):
        with self.env.open("a") as out:
            out.write('KFX_KIM_CUSTOM_1="unverändert"\n')
        (self.host/"kienzlekim.paused").touch()
        before = self.snapshot()
        self.fixture.call("--konfigurieren", answers=["4", "j", "n"], code=2)
        self.assertEqual(self.snapshot(), before)
        self.fixture.call("--konfigurieren", answers=["1", "1", "n", "n", "n", "y", "n", ""])
        rows = lambda data: [row for row in data.splitlines() if row.startswith(b"KFX_KIM_")]
        self.assertEqual(rows(self.env.read_bytes()), rows(before[self.env]))
        self.assertTrue(self.fixture.call("--status")["funktionen"]["kim"])
        for path, data in before.items():
            if path.parent == self.kim:
                self.assertEqual(path.read_bytes(), data)
        self.assertNotIn("55-kim", self.fixture.t.trace.read_text())

    def test_separate_outbound_and_busy(self):
        self.attach()
        self.env.write_text(self.env.read_text().replace("KFX_PHONE_SEPARATE_OUTBOUND=n",
                                                          "KFX_PHONE_SEPARATE_OUTBOUND=y"))
        before = self.snapshot()
        self.fixture.t.env["TEST_CHANNELS"] = "1"
        try:
            self.fixture.call("--konfigurieren", answers=["3", "h", *account("8002"), "j"], code=4)
        finally:
            self.fixture.t.env.pop("TEST_CHANNELS")
        self.assertEqual(self.snapshot(), before)
        self.fixture.call("--konfigurieren", answers=["3", "h", *account("8002"), "j"])
        self.assertIn('hauptausgang_nummer = "1002"', self.toml.read_text())
        self.assertIn('KFX_PHONE_OUT_SIP_NUMBER="1002"', self.env.read_text())
        self.assertIn('did = "8002"', self.toml.read_text())

    def test_outbound_lifecycle(self):
        self.attach()
        fon = self.ast/"extensions-kienzlefon.conf"
        fon.write_text("[kzf-main]\n same => n,Set(KZF_OUT_ENDPOINT=kfx-phone-in-endpoint)\n"
                       " same => n,Set(KZF_OUT_CALLERID=1002)\n"
                       " same => n,Set(KZF_OUT_ENDPOINT=kienzlefon-direct-red-endpoint)\n")
        sip = self.ast/"pjsip-kfx-telefonie.conf"
        plan = self.ast/"extensions-kfx-telefonie.conf"
        main = sip.read_text()
        incoming = (self.ast/"extensions.conf").read_bytes()
        old = self.snapshot()
        change = ["3", "a", *account("8008", new=True, secret="out-password"), "j"]
        self.fixture.call("--konfigurieren", answers=change+["n"], code=2)
        self.assertEqual(self.snapshot(), old)
        added = self.fixture.call("--konfigurieren", answers=change+["j"])
        self.assertNotIn("out-password", added.stdout+added.stderr)
        self.assertEqual(main.strip(), sip.read_text().split("[kfx-phone-out-registration]")[0].strip())
        self.assertIn("username=8008", sip.read_text())
        self.assertIn("KZF_OUT_ENDPOINT=kfx-phone-out-endpoint", fon.read_text())
        self.assertIn('hauptausgang_nummer = "8008"', self.toml.read_text())
        self.assertIn('did = "1002"', self.toml.read_text())
        self.assertIn("@kfx-phone-out-endpoint,120", plan.read_text())
        self.assertEqual(incoming, (self.ast/"extensions.conf").read_bytes())
        self.fixture.call("--konfigurieren", answers=[
            "3", "a", *account("8010", new=True, provider="6"), "n", "j", "j"])
        self.assertIn("username=8010", sip.read_text())
        self.assertNotIn("out-password", sip.read_text()+self.env.read_text())
        self.assertIn('ausgehend_zaehlt_kanalgrenze = false', self.toml.read_text())
        self.assertIn('KFX_PHONE_OUT_COUNTS_PROVIDER_LIMIT=n', self.env.read_text())
        self.assertIn("KZF_OUT_CALLERID=8010", fon.read_text())
        outbound = sip.read_text().split("[kfx-phone-out-registration]")[1]
        self.fixture.call("--konfigurieren", answers=["3", "h", *account("1004"), "j"])
        self.assertEqual(outbound, sip.read_text().split("[kfx-phone-out-registration]")[1])
        self.assertIn('hauptausgang_nummer = "8010"', self.toml.read_text())
        before = self.snapshot()
        self.fixture.call("--konfigurieren", answers=["3", "e", "n"], code=2)
        self.assertEqual(self.snapshot(), before)
        self.fixture.call("--konfigurieren", answers=["3", "e", "j", "j"])
        self.assertNotIn("kfx-phone-out-", sip.read_text()+plan.read_text()+fon.read_text())
        self.assertNotIn("8010", self.env.read_text()+self.toml.read_text())
        self.assertIn("KZF_OUT_ENDPOINT=kfx-phone-in-endpoint", fon.read_text())
        self.assertIn("KZF_OUT_CALLERID=1004", fon.read_text())
        self.assertIn('hauptausgang_nummer = "1004"', self.toml.read_text())
        self.assertIn('ausgehend_zaehlt_kanalgrenze = true', self.toml.read_text())
        self.assertIn("KZF_OUT_ENDPOINT=kienzlefon-direct-red-endpoint", fon.read_text())
        self.assertIn('route = "red"', self.toml.read_text())
        self.assertIn("KFX_PHONE_SEPARATE_OUTBOUND=n", self.env.read_text())
        self.assertNotIn("55-kim", self.fixture.t.trace.read_text())

    def test_phone_only_outbound_no_fon(self):
        self.fixture.t.env.pop("KIENZLE_PLAN")
        self.fixture.call(answers=["3", "a", *account("9000", new=True, provider="6"), "j", "j"])
        plan = self.ast/"extensions-kfx-telefonie.conf"
        self.assertIn("BEGIN voip2gsm", plan.read_text())
        self.assertIn("CALLERID(num)=9000", plan.read_text())
        self.fixture.call(answers=["3", "e", "j", "j"])
        self.assertNotIn("BEGIN voip2gsm", plan.read_text())
        self.assertIn("CALLERID(num)=1002", plan.read_text())

    def test_sip_format_dialog(self):
        baseline = self.snapshot()
        plan = self.ast/"extensions-kfx-telefonie.conf"
        self.fixture.call("--konfigurieren", answers=["3", "w", "h", "2", "n"], code=2)
        self.assertEqual(self.snapshot(), baseline)
        self.fixture.call("--konfigurieren", answers=["3", "w", "h", "2", "j"])
        self.assertIn("Dial(PJSIP/+${KFX_SIP_TARGET}@kfx-phone-in-endpoint,120)", plan.read_text())
        self.assertIn('KFX_PHONE_IN_SIP_TARGET_FORMAT="e164_plus"', self.env.read_text())
        self.fixture.call("--konfigurieren", answers=["3", "w", "h", ""])
        self.assertEqual(plan.read_text().count("BEGIN KFX Zielformat"), 1)
        self.fixture.call("--konfigurieren", answers=["3", "w", "h", "1", "j"])
        self.assertEqual(plan.read_bytes(), baseline[plan])
        for path, data in baseline.items():
            if path != self.env:
                self.assertEqual(data, path.read_bytes(), str(path))

    def test_wahlregel_separate_line(self):
        self.attach()
        self.fixture.call("--konfigurieren", answers=["3", "a", *account("8008", new=True), "j", "j"])
        self.fixture.call("--konfigurieren", answers=["3", "w", "a", "2", "j"])
        self.assertIn('"kfx-phone-out-endpoint" = "e164_plus"', self.toml.read_text())
        self.assertNotIn('"kfx-phone-in-endpoint" =', self.toml.read_text())
        before = self.toml.read_bytes()
        self.fixture.call("--konfigurieren", answers=["3", "w", "a", ""])
        self.assertEqual(before, self.toml.read_bytes())
        self.fixture.call("--konfigurieren", answers=["3", "w", "a", "1", "j"])
        self.assertNotIn("e164_plus", self.toml.read_text())


if __name__ == "__main__":
    unittest.main()
