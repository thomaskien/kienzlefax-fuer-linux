"""Abnahme des gemeinsamen Zugangs ohne Systemkonten, echte SMB-Dienste oder Netzwerk."""
import base64
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import unittest

import test_kombi as kombi
import test_schnittstelle as interface


# Prüft die Aufrufgrenzen, die tatsächlichen smb.conf-Abschnitte, Anmeldeart
# und Berechtigungen der temporären Dateien im isolierten Zielbaum.
FAKE = r'''
import configparser, os, sys
from pathlib import Path
root = Path(os.environ["TEST_HOST"])
command = Path(sys.argv[0]).name
args = sys.argv[1:]
with open(os.environ["TEST_TRACE"], "a") as out:
    print(command, *args, file=out)
if command == "getent":
    if args[-1] == "vorhanden":
        print("vorhanden:x:1000:100:Alt:/home/alt:/bin/bash")
        sys.exit(0)
    if not (root/("local-"+args[-1])).exists():
        sys.exit(2)
    print(args[-1]+":x:111:65534:KienzleFax-SMB:/nonexistent:/usr/sbin/nologin")
elif command == "useradd":
    assert "--system" in args and "/usr/sbin/nologin" in args
    (root/("local-"+args[-1])).touch()
elif command == "pdbedit":
    for p in root.glob("login-*"):
        print(p.name[6:]+":111:KienzleFax-SMB")
elif command == "smbpasswd":
    target = root/("login-"+args[-1])
    if "-x" in args:
        target.unlink()
    elif "-s" in args:
        first, second = sys.stdin.read().splitlines()
        assert first == second and first not in args
        target.write_text(first)
    else:
        assert "-e" in args and target.exists()
elif command == "smbclient":
    if "-L" in args:
        sys.exit(0)
    conf = configparser.ConfigParser(interpolation=None)
    conf.read(root/"etc/samba/smb.conf")
    share = args[0].split("/")[-1]
    acl = conf[share]
    if "-N" in args:
        if acl.get("guest ok") != "yes" and acl.get("public") != "yes":
            print("NT_STATUS_ACCESS_DENIED")
            sys.exit(1)
    else:
        auth = Path(args[args.index("-A")+1])
        assert auth.stat().st_mode & 0o777 == 0o600
        user, password = [line.partition(" = ")[2] for line in auth.read_text().splitlines()]
        fail = root/"fail-once"
        interrupt = root/"interrupt-access"
        if interrupt.exists():
            interrupt.unlink()
            os.kill(os.getppid(), 9)
            sys.exit(1)
        if fail.exists():
            fail.unlink()
            sys.exit(1)
        if user != acl.get("valid users"):
            print("NT_STATUS_ACCESS_DENIED")
            sys.exit(1)
        if user != "admin":
            assert (root/("login-"+user)).read_text() == password
'''


class AccessTests(unittest.TestCase):
    secret = r'Testä$&|;"\!'

    @classmethod
    def setUpClass(cls):
        f = cls.fixture = interface.SchnittstelleTests()
        f.setUp()
        cls.addClassCleanup(f.doCleanups)
        t = f.t
        cls.root = t.host
        cls.smb = t.host/"etc/samba/smb.conf"
        cls.auth = t.host/"etc/kienzlefax-webzugang.json"
        cls.env = t.envfile
        cls.original = t.tmp/"baseline"
        for command in ("lpstat", "cupsctl", "lpinfo", "lpadmin", "cupsenable",
                        "cupsaccept", "cupsd", "testparm"):
            t.stub(command, "exit 0")
        for command in ("smbclient", "getent", "useradd", "pdbedit", "smbpasswd"):
            t.stub(command, "exit 1")
            (t.bin/command).write_text("#!"+sys.executable+"\n"+FAKE)
        for folder in ("usr/lib/cups/backend", "var/log", "etc/samba", "usr/local/bin"):
            (t.host/folder).mkdir(parents=True, exist_ok=True)
        kombi.write(t.host/"etc/cups/cupsd.conf", "<Location />\n  Allow @LOCAL\n</Location>\n")
        startup = Path(t.env["BASH_ENV"])
        startup.write_text(startup.read_text().replace("40-web-ssl.sh) ;;",
                            "40-web-ssl.sh|50-cups-samba.sh|80-samba-access-check.sh) ;;"))
        helper = t.package/kombi.MOD/"modulschnittstelle.py"
        helper.write_text(helper.read_text().replace('grp.getgrnam("www-data").gr_gid', 'os.getgid()')
                          .replace("os.chown(WEB_AUTH, 0, group)", "os.chown(WEB_AUTH, os.getuid(), group)"))
        result = f.call(answers=["1", "y", *f.kim, *kombi.FAX_ANSWERS, "n", "", "", "", "",
                                 "n", "y", "n", "", "y", "j", "j", "team", cls.secret, cls.secret, "j"])
        cls.initial = result.stdout+result.stderr
        shutil.copytree(t.host, cls.original)

    def setUp(self):
        t = self.fixture.t
        self.root.rename(t.tmp/self._testMethodName)
        shutil.copytree(self.original, self.root)
        t.trace.write_text("")
        self.fixture.plan("konfigurieren")

    def change(self, answers, code=0):
        result = self.fixture.call("--konfigurieren", answers=["6", *answers], code=code)
        self.assertNotIn(self.secret, result.stdout+result.stderr+self.fixture.t.trace.read_text())
        return result

    def web(self, user="", password="", https="on", method="GET"):
        php = (self.fixture.t.web/"kienzlefax.php").read_text()
        guard = php[php.index("function require_web_access("):php.index("require_web_access('/etc/")]
        program = guard + '''
        [$_SERVER, $path] = json_decode(stream_get_contents(STDIN),true);
        register_shutdown_function(function() {echo "\\n",http_response_code() ?: 200;});
        require_web_access($path);
        echo "ok";
        '''
        request = dict(PHP_AUTH_USER=user, PHP_AUTH_PW=password, HTTPS=https, REQUEST_METHOD=method)
        result = subprocess.run(["php", "-n", "-r", program], check=True, text=True,
                                input=json.dumps([request, str(self.auth)]), capture_output=True)
        return int(result.stdout.splitlines()[-1])

    def test_setup_and_web(self):
        self.assertNotIn(self.secret, self.initial)
        self.assertEqual(self.env.stat().st_mode & 0o777, 0o600)
        self.assertEqual(self.auth.stat().st_mode & 0o777, 0o640)
        self.assertNotIn(self.secret, self.auth.read_text()+self.smb.read_text())
        self.assertEqual(self.web(), 401)
        self.assertEqual(self.web("team", "falsch"), 401)
        self.assertEqual(self.web("team", self.secret), 200)
        self.assertEqual(self.web(https="off"), 303)
        self.assertEqual(self.web(https="off", method="POST"), 403)
        self.auth.write_text("{}")
        self.assertEqual(self.web(), 503)
        text = self.smb.read_text()
        self.assertEqual(text.count("valid users = team"), 8)
        self.assertIn("valid users = admin", text)
        self.assertNotIn("public = yes", text)
        self.assertEqual(text.count("guest ok = yes"), 1)
        self.assertIn("force user = scanocr", text)
        self.assertIn("force user = nobody", text)

    @unittest.skipUnless(shutil.which("php-cgi"), "PHP-CGI benötigt")
    def test_authentication_headers(self):
        source = (self.fixture.t.web/"kienzlefax.php").read_text()
        script = self.fixture.t.tmp/"zugang.php"
        script.write_text(source[:source.index("mb_internal_encoding(")]
                          .replace("/etc/kienzlefax-webzugang.json", str(self.auth)) + 'echo "OK";')

        def request(*, secure=True, credentials=""):
            env = dict(PATH=os.environ["PATH"], SCRIPT_FILENAME=str(script), REDIRECT_STATUS="200",
                       REQUEST_METHOD="GET", QUERY_STRING="view=kim-log", HTTPS="on" if secure else "off")
            if credentials:
                env["HTTP_AUTHORIZATION"] = "Basic "+base64.b64encode(credentials.encode()).decode()
            return subprocess.run(["php-cgi", "-n"], env=env, text=True, capture_output=True,
                                  check=True, timeout=10).stdout
        response = request(secure=False)
        self.assertIn("Location: https://fax-test/kienzlefax.php", response)
        self.assertNotIn("WWW-Authenticate", response)
        self.assertIn("WWW-Authenticate: Basic", request())
        self.assertIn("Status: 401", request(credentials="team:falsch"))
        self.assertTrue(request(credentials="team:"+self.secret).endswith("OK"))

    def test_interrupted_change(self):
        files = [self.auth, self.env, self.smb, self.root/"login-team"]
        original = [p.read_bytes() for p in files]
        (self.root/"interrupt-access").touch()
        self.change(["j", "j", "", "j", "neu", "neu", "j"], code=137)
        self.fixture.call("--status", code=6)
        self.fixture.call("--konfigurieren", code=5)
        self.assertEqual([p.read_bytes() for p in files], original)
        self.assertFalse((self.fixture.state/"zugriff").exists())

    def test_independent_switches_and_rename(self):
        self.change(["n", "j", "", "n", "j"])
        self.assertEqual(self.web("team", self.secret), 200)
        self.assertFalse((self.root/"login-team").exists())
        self.assertNotIn("valid users = team", self.smb.read_text())
        self.assertEqual(self.smb.read_text().count("guest ok = yes"), 9)
        self.change(["j", "n", "praxis", "j", "kennwort", "kennwort", "j"])
        self.assertEqual(self.web(), 200)
        self.assertFalse(self.auth.exists())
        self.assertEqual((self.root/"login-praxis").read_text(), "kennwort")
        self.assertIn("valid users = praxis", self.smb.read_text())
        self.change(["j", "j", "buero", "n", "j"])
        self.assertFalse((self.root/"login-praxis").exists())
        self.assertEqual(self.web("buero", "kennwort"), 200)
        self.assertEqual(self.web("praxis", "kennwort"), 401)
        self.change(["n", "n", "j"])
        self.assertFalse(self.auth.exists())
        self.assertFalse((self.root/"login-buero").exists())
        self.assertNotIn("KFX_ACCESS_PASSWORD=", self.env.read_text())

    def test_credentials_and_custom_permissions(self):
        text = self.smb.read_text()
        start = text.index("[sendefehler-berichte]")
        end = text.index("[sendeberichte]")
        custom = "[sendefehler-berichte]\n   guest ok = no\n   valid users = eigenes-konto\n\n"
        self.smb.write_text(text[:start]+custom+text[end:])
        self.change(["", "", "", "j", "eins", "zwei", "anders", "anders", "j"])
        self.assertEqual(self.web("team", self.secret), 401)
        self.assertEqual(self.web("team", "anders"), 200)
        self.assertIn(custom, self.smb.read_text())
        self.assertIn("valid users = admin", self.smb.read_text())
        self.assertNotIn("anders", self.fixture.t.trace.read_text())
        self.assertFalse(any(Path(row.split(" -A ")[1].split(" ")[0]).exists()
                             for row in self.fixture.t.trace.read_text().splitlines() if " -A " in row))

    def test_rollback_and_conflict(self):
        files = [self.auth, self.env, self.smb, self.root/"login-team"]
        original = [p.read_bytes() for p in files]
        self.change(["n", "n", "n"], code=2)
        self.change(["j", "j", "vorhanden", "n", "j"], code=3)
        (self.root/"fail-once").touch()
        self.change(["j", "j", "anderer", "j", "neu", "neu", "j"], code=5)
        self.assertEqual([p.read_bytes() for p in files], original)
        self.assertFalse((self.root/"login-anderer").exists())
        self.assertFalse((self.fixture.state/"zugriff").exists())

    def test_reconfigure_keeps_protection(self):
        self.fixture.call("--konfigurieren", answers=["1", "1", "n", "n", "y", "n", ""])
        self.assertEqual(self.web("team", self.secret), 200)
        self.assertEqual(self.smb.read_text().count("valid users = team"), 8)
        self.assertNotIn("55-kim", self.fixture.t.trace.read_text())


if __name__ == "__main__":
    unittest.main()
