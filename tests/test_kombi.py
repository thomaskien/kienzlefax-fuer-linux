"""Paketabnahme ohne Root, Netzwerkzugriffe oder laufende Linux-Dienste."""
import os
import re
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
MOD = Path("installer-modular")
MAIN = MOD / "kienzlefax-install-modular.sh"
MANIFEST = MOD / "package-files.txt"
PACK = Path("scripts/pack.sh")

# Debian-Zielpfade für den isolierten Lauf in eine Wegwerfkopie umleiten.
HOST_PATHS = ("/etc/", "/usr/local/", "/usr/share/", "/usr/src/", "/var/lib/", "/var/www/",
              "/var/spool/", "/srv/", "/var/log/", "/usr/lib/cups/")
PHONE_ANSWERS = [
    "", "", "", "", "1",           # Kanalgrenzen, ein Empfangstelefon
    "n",                           # nur internes Netz
    "", "1002", "", "test", "test",  # Telefonieprovider und SIP-Zugang
    "", "", "", "",                # Registrar, Proxy, Identify, Expiration
    "n", "n",                      # separate Ausgangsleitung und Überlauf
]
FAX_ANSWERS = [
    "fax-test", "", "", "1001", "", "test", "test",
    "", "", "", "",                # Registrar, Proxy, Identify, Expiration
    "y", "", "n", "", "1", "1",    # Adminpasswort, DID, weitere Faxnummern, Kopfzeile, Drucker, Drop-ins
    "", "", "",                    # SIP und RTP
]


def write(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content)


class KombiTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(dir="/tmp")
        self.addCleanup(temp.cleanup)
        self.tmp = Path(temp.name).resolve()
        self.work = self.tmp / "Arbeitsstand mit Leerzeichen"
        self.cwd = self.tmp / "fremder Ordner"
        self.cwd.mkdir()
        self.archive = self.tmp / "Ausgabe" / "lokales Paket.tar.gz"
        self.package = self.tmp / "entpacktes Paket" / "kienzlefax"
        self.host = self.tmp / "host"
        self.trace = self.tmp / "executed"
        self.blocked = self.tmp / "downloads"
        self.envfile = self.host / "etc/kienzlefax-installer.env"
        self.standalone = self.cwd / MAIN.name
        self.web = self.host / "var/www/html"
        self.cache = self.host / "usr/local/lib/kienzlefax-installer/cache"
        self.bin = self.tmp / "bin"
        self.env = {
            "PATH": str(self.bin) + os.pathsep + os.environ["PATH"],
            "HOME": str(self.tmp), "LC_ALL": "C", "TEST_TRACE": str(self.trace),
            "TEST_BLOCKED": str(self.blocked), "TEST_HOST": str(self.host),
        }
        for name in ("curl", "wget", "git"):
            self.stub(name, 'echo "$0 $*" >> "$TEST_BLOCKED"; exit 90')
        for rel in [*(ROOT / MANIFEST).read_text().splitlines(), PACK]:
            (self.work / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(ROOT / rel, self.work / rel)

    def tearDown(self):
        self.assertFalse(self.blocked.exists(), self.blocked.read_text() if self.blocked.exists() else "")

    def stub(self, name, body):
        path = self.bin / name
        write(path, "#!/bin/sh\n" + body + "\n")
        path.chmod(0o755)

    def shell(self, *args, answers=(), success=True):
        result = subprocess.run(
            ["bash", *args], env=self.env, cwd=self.cwd, input="".join(a + "\n" for a in answers),
            text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=45,
        )
        if success:
            self.assertEqual(result.returncode, 0, result.stdout)
        else:
            self.assertNotEqual(result.returncode, 0, result.stdout)
        return result.stdout

    def pack(self):
        if os.environ.get("KFX_TEST_SOURCE_ONLY"):
            # Für Installerprüfungen vor der Freigabe eines Paketbaus.
            shutil.copytree(self.work, self.package)
            return
        self.shell(self.work / PACK, "--output", self.archive)
        self.unpack(self.archive)

    def unpack(self, package_archive):
        expected = (self.work / MANIFEST).read_text().splitlines()
        with tarfile.open(package_archive, "r:gz") as archive:
            files = [member.name for member in archive if member.isfile()]
            self.assertCountEqual(files, ["kienzlefax/" + name for name in expected])
            self.assertTrue(all(m.name.split("/")[0] == "kienzlefax" and (m.isdir() or m.isfile())
                                for m in archive.getmembers()))
        self.package.parent.mkdir(exist_ok=True)
        subprocess.run(["tar", "-xzf", package_archive, "-C", self.package.parent], check=True)
        for name in expected:
            self.assertEqual((self.package / name).read_bytes(), (self.work / name).read_bytes())

    @unittest.skipIf(os.environ.get("KFX_TEST_SOURCE_ONLY"), "Archivbau nicht angefordert")
    def test_archive_and_missing_required_file(self):
        for name in (".env", "install.log", "installer-modular/test-output.sh", "sources.json"):
            write(self.work / name, "lokale Testdaten\n")
        self.pack()
        dest = self.package / MOD / "agi.sh"
        dest.unlink()
        message = self.shell(self.package / MAIN, "--kombi", success=False)
        self.assertIn(str(dest), message)
        self.assertNotIn("Optionen sammeln", message)
        original = self.archive.read_bytes()
        (self.work / MOD / "agi.sh").unlink()
        message = self.shell(self.work / PACK, "--output", self.archive, success=False)
        self.assertIn(str(self.work / MOD / "agi.sh"), message)
        self.assertEqual(self.archive.read_bytes(), original)

    def test_pack_refuses_file_outside_the_working_tree(self):
        external = self.tmp / "private"
        write(external / "local.sh", "nur lokal\n")
        (self.work / "linked").symlink_to(external, target_is_directory=True)
        with (self.work / MANIFEST).open("a") as f:
            f.write("linked/local.sh\n")
        args = ["--pruefen"] if os.environ.get("KFX_TEST_SOURCE_ONLY") else ["--output", self.archive]
        self.assertIn(str(self.work / "linked"), self.shell(self.work / PACK, *args, success=False))
        self.assertFalse(self.archive.exists())

    def test_pack_rejects_mismatched_web_footer(self):
        web = self.work / "kienzlefax.php"
        web.write_text(re.sub(r"^\$APP_VERSION = .*?;$", "$APP_VERSION = '1.4.6';",
                              web.read_text(), count=1, flags=re.M))
        args = ["--pruefen"] if os.environ.get("KFX_TEST_SOURCE_ONLY") else ["--output", self.archive]
        message = self.shell(self.work / PACK, *args, success=False)
        self.assertRegex(message, "dieselbe Releaseversion|verschiedene Versionen")
        self.assertFalse(self.archive.exists())

    def test_cups_firewall_access_preserves_admin_and_method_rules(self):
        source = (self.work / MAIN).read_text()
        program = source.split("python3 - /etc/cups/cupsd.conf <<'PY'\n", 1)[1].split("\nPY\n", 1)[0]
        config = self.tmp / "cupsd.conf"
        nested = "  <Limit POST>\n    Require valid-user\n    Allow @LOCAL\n  </Limit>\n"
        admin = "<Location /admin>\n  Require user @SYSTEM\n  Order allow,deny\n</Location>\n"
        old = "<Location />\n  Order allow,deny\n  Allow @LOCAL\n" + nested + "</Location>\n" + admin
        expected = "<Location />\n  Order allow,deny\n  Allow all\n" + nested + "</Location>\n" + admin
        config.write_text(old)
        config.chmod(0o640)
        self.stub("cupsd", 'exit 1')
        def apply_acl():
            return subprocess.run([sys.executable, "-", str(config)], input=program, env=self.env,
                                  text=True, capture_output=True)
        self.assertNotEqual(apply_acl().returncode, 0)
        self.assertEqual(config.read_text(), old)
        self.stub("cupsd", '[ "$1" = -t ] && [ "$2" = -c ] && [ -f "$3" ]')
        self.assertEqual(apply_acl().returncode, 0)
        self.assertEqual(config.read_text(), expected)
        self.assertEqual(config.stat().st_mode & 0o777, 0o640)
        inode = config.stat().st_ino
        self.assertEqual(apply_acl().returncode, 0)
        self.assertEqual(config.stat().st_ino, inode)

    def test_installer_registration_recovery(self):
        self.pack()
        self.prepare_host()
        self.stub("sleep", "exit 0")
        self.stub("systemctl", '''echo "$*" >>"$TEST_TRACE"
            [ "$*" = "restart asterisk" ] && touch "$TEST_HOST/restarted"''')
        self.stub("asterisk", '''case "$2" in
            "pjsip show registrations")
                if [ "$PHASE" = cli-down ] && [ ! -f "$TEST_HOST/restarted" ]; then exit 1; fi
                echo "healthy/sip:test x Registered"
                if [ "$PHASE" = healthy ] || [ "$PHASE" = cli-down ] ||
                   { [ "$PHASE" = retry ] && [ -f "$TEST_HOST/retry" ]; } ||
                   { [ "$PHASE" = restart ] && [ -f "$TEST_HOST/restarted" ]; } ||
                   { [ "$PHASE" = telekom ] && [ -f "$TEST_HOST/started" ] && [ ! -f "$TEST_HOST/forbidden" ]; }; then
                    echo "phone/sip:test x Registered"
                else echo "phone/sip:test x Rejected"; fi
                # Die eigene Anmeldung nach dem Start braucht einen Moment.
                if [ -f "$TEST_HOST/restarted" ]; then touch "$TEST_HOST/started"; fi ;;
            "pjsip send register "*) echo "$2" >>"$TEST_TRACE"; touch "$TEST_HOST/retry"
                if [ -f "$TEST_HOST/restarted" ]; then touch "$TEST_HOST/forbidden"; fi ;;
            "core show channels count") echo "3 active channels" ;;
        esac''')
        for phase in ("healthy", "retry", "restart", "telekom", "outage", "cli-down"):
            with self.subTest(phase=phase):
                self.env["PHASE"] = phase
                self.trace.write_text("")
                for marker in ("retry", "restarted", "started", "forbidden"):
                    (self.host / marker).unlink(missing_ok=True)
                out = self.shell(self.package / MOD / "pjsip-provider.sh", "--check-registrations",
                                 "healthy", "phone", success=phase != "outage")
                trace = self.trace.read_text().splitlines()
                self.assertNotIn("pjsip send register healthy", trace)
                self.assertEqual(trace.count("pjsip send register phone"),
                                 int(phase in ("retry", "restart", "telekom", "outage")))
                self.assertEqual(trace.count("restart asterisk"),
                                 int(phase in ("restart", "telekom", "outage", "cli-down")))
                if "restart asterisk" in trace:
                    # Nach dem Neustart nur warten, sonst sperrt ein 403 die Anmeldung.
                    self.assertEqual(trace[-1], "restart asterisk")
                if phase == "outage":
                    self.assertIn("weiterhin gestört", out)

    def test_local_menu_refuses_incomplete_package(self):
        self.pack()
        for rel in (MOD / "extensions.sh", MANIFEST):
            path = self.package / rel
            path.unlink()
            output = self.shell(self.package / "kienzlefax-installer.sh", success=False)
            self.assertIn(str(path), output)
            self.assertNotIn("Optionen sammeln", output)
            shutil.copyfile(self.work / rel, path)

    def prepare_host(self):
        # Produktiver Pack-/Quellpfad und Modulaufrufe bleiben erhalten. Nur
        # absolute Systemziele, Root-Prüfung und externe Hostoperationen ersetzen.
        for script in (self.package / MOD).glob("*.sh"):
            body = script.read_text()
            for prefix in HOST_PATHS:
                body = body.replace(prefix, str(self.host) + prefix)
            if script == self.package / MAIN:
                self.assertEqual(body.count("\nrequire_root\n"), 1)
                body = body.replace("\nrequire_root\n", "\n:\n")
            script.write_text(body)
        helper = self.package / MOD / "modulschnittstelle.py"
        helper.write_text(helper.read_text()
                          .replace('ROOT = Path("/")', f'ROOT = Path("{self.host}")')
                          .replace('os.geteuid() == 0', 'True')
                          .replace('.st_uid == 0', '.st_uid == os.getuid()')
                          .replace('sys.platform.startswith("linux")', 'True'))
        shutil.copyfile(self.package / MAIN, self.standalone)
        shutil.copyfile(helper, self.cwd / helper.name)
        write(self.host / "etc/debian_version", "13")
        startup = self.tmp / "bash-env"
        write(startup, '''
case "${0##*/}" in
  [0-9][0-9]-*.sh)
    echo "${0##*/}" >>"$TEST_TRACE"
    case "${0##*/}" in
      90-worker-unit.sh)
        mkdir -p "$TEST_HOST/usr/local/bin"
        echo test >"$TEST_HOST/usr/local/bin/kienzlefax-worker.py" ;;
      55-kim.sh)
        mkdir -p "$TEST_HOST/usr/local/bin" "$TEST_HOST/etc/kienzlekim"
        echo test >"$TEST_HOST/usr/local/bin/kienzlekim.py"
        echo '{}' >"$TEST_HOST/etc/kienzlekim/smtp.json"
        echo '{}' >"$TEST_HOST/etc/kienzlekim/directory.json" ;;
    esac
    case "${0##*/}" in
      00-base.sh|40-web-ssl.sh) ;;
      10-packages.sh|60-asterisk-build.sh) [ "${TEST_BUILD:-}" = y ] || exit 0 ;;
      *) exit 0 ;;
    esac ;;
esac
''')
        self.env["BASH_ENV"] = str(startup)
        for name in ("systemctl", "chown", "hostnamectl", "a2enmod", "a2ensite"):
            self.stub(name, "exit 0")
        self.stub("systemctl", 'if [ "$1" = is-active ]; then echo active; fi')
        for name in ("logname", "getent"):
            self.stub(name, "exit 1")
        self.stub("ip", '''case "$*" in
          *"route get"*) echo "1.1.1.1 dev eth0 src 192.0.2.10" ;;
          *) echo "2: eth0 inet 192.0.2.10/24 scope global eth0" ;;
        esac''')
        self.stub("ss", 'echo "192.0.2.10:5060 asterisk"')
        self.stub("asterisk", '''case "$2" in
          "module show like "*) module=${2##* }; echo "${module%.so}.so Running" ;;
          "pjsip show registrations")
              for reg in kfx-provider kfx-phone-in-registration kfx-phone-out-registration kfx-sipgate-overflow-registration; do
                  echo "$reg/sip:test test Registered"
              done ;;
          "dnsmgr status")
              if [ -f "$TEST_HOST/dns-disabled" ]; then echo "DNS Manager: disabled"
              else echo "DNS Manager: enabled"; fi
              echo "Refresh Interval: 300 seconds"
              echo "Number of entries: $(cat "$TEST_HOST/dns-entries")" ;;
          "core show channels count") echo "${TEST_CHANNELS:-0} active channels" ;;
          "dialplan show fax-out") echo "Context fax-out"
              if [ -f "$TEST_HOST/etc/asterisk/extensions.conf" ]; then
                  cat "$TEST_HOST/etc/asterisk/extensions.conf"
              fi ;;
          "core show settings") echo "Data directory: $TEST_HOST/var/lib/asterisk" ;;
          "queue show praxis")
              if [ -f "$TEST_HOST/queue-unavailable" ]; then echo "No such queue"
              else echo "praxis has 0 calls (max 5)"; fi ;;
        esac''')
        if sys.platform == "darwin":
            self.stub("sed", 'if [ "$1" = -i ]; then shift; exec /usr/bin/sed -i "" "$@"; fi\nexec /usr/bin/sed "$@"')
        for name in ("queue-thankyou", "queue-youarenext", "queue-thereare", "queue-callswaiting"):
            write(self.host / f"usr/share/asterisk/sounds/de/{name}.gsm", "test")
        for path in ("etc/hosts", "etc/ssl/kienzlefax/kienzlefax.crt", "etc/ssl/kienzlefax/kienzlefax.key",
                     "var/www/html/kienzlefax.php", "var/www/html/faxton.mp3"):
            write(self.host / path, "ALT\n")
        self.old_web = (self.work / "kienzlefax.php").read_text() + "\n<!-- Bestand -->\n"
        write(self.web / "kienzlefax.php", self.old_web)
        (self.host / "etc/apache2/sites-available").mkdir(parents=True)
        (self.host / "etc/asterisk").mkdir(parents=True)
        for script in (self.package / MOD).glob("*.sh"):
            write(self.cache / script.name, 'echo "ALTER CACHE"; exit 91\n')
            (self.cache / script.name).chmod(0o755)

    def prepare_local_menu(self):
        if os.environ.get("KFX_TEST_PACKAGE"):
            self.unpack(Path(os.environ["KFX_TEST_PACKAGE"]).resolve())
        else:
            self.pack()
        self.prepare_host()
        self.env["TEST_BUILD"] = "y"
        src = self.host / "usr/src/asterisk"
        (src / ".git").mkdir(parents=True)
        (src / "res").mkdir()
        (self.host / "etc/systemd/system").mkdir(parents=True)
        for name in ("apt-cache", "ldconfig"):
            self.stub(name, "exit 0")
        self.stub("apt-get", 'echo "apt-get $*" >>"$TEST_TRACE"')
        self.stub("git", '''if [ "$PWD" = "$TEST_HOST/usr/src/asterisk" ]; then
  case "$*" in "fetch --all --tags"|"checkout -f 20") exit 0 ;; esac
fi
echo "$*" >>"$TEST_BLOCKED"; exit 90''')
        configure = src / "configure"
        write(configure, '#!/bin/sh\n[ "$1" = --with-pjproject-bundled ]\n')
        configure.chmod(0o755)
        menuselect = src / "menuselect/menuselect"
        write(menuselect, '''#!/bin/sh
case "$1" in
  --enable)
    case "$2" in app_fax|format_tiff) exit 1 ;; esac
    echo "$2" >> menuselect.makeopts ;;
  --check-deps) exit 0 ;;
  *) exit 1 ;;
esac
''')
        menuselect.chmod(0o755)
        self.stub("make", '''case "$1" in
  distclean) rm -f menuselect.makeopts res/res_fax*.so ;;
  menuselect.makeopts|menuselect) : > menuselect.makeopts ;;
  -j*) for mod in res_fax res_fax_spandsp; do
         if grep -Fxq "$mod" menuselect.makeopts && [ "$mod" != "${TEST_OMIT_MODULE:-}" ]; then
           echo "Testmodul" > "res/$mod.so"
         fi
       done ;;
  install) echo "make install" >>"$TEST_TRACE" ;;
esac''')
        self.env["TEST_MODULES"] = str(self.package / MOD)
        # Die drei Asterisk-Konfigurationsgeneratoren laufen wirklich.
        # Andere Projektmodule an der Grenze zur Linux-Installation protokollieren.
        with Path(self.env["BASH_ENV"]).open("a") as f:
            f.write('''
case "$0" in
  "$TEST_MODULES"/*.sh)
    echo "$0" >>"$TEST_TRACE"
    case "${0##*/}" in worker.sh|agi.sh|pdf_with_header.sh|scan_ocr.sh|wireguard-installer.sh) exit 0 ;; esac ;;
esac
''')

    def prepare_kim(self):
        self.prepare_local_menu()
        # Nur die Zertifikatsabfrage ersetzen. Die übrigen Python-Generatoren laufen echt.
        self.stub("python3", f'''if [ "$2" = smtp.invalid ] || [ "$2" = ldap.invalid ]; then
            cat >/dev/null
            if [ "$2" = smtp.invalid ]; then echo {"a"*64}; else echo {"b"*64}; fi
        else
            exec "{sys.executable}" "$@"
        fi''')
        startup = Path(self.env["BASH_ENV"])
        startup.write_text(startup.read_text().replace("00-base.sh|40-web-ssl.sh)",
                                                      "00-base.sh|20-dirs-acl.sh|40-web-ssl.sh)"))
        return ["2", "2", "absender@example.invalid", "smtp.invalid", "", "user#host:465#M1#CS2#A1#S1",
                'test$&|;"\\', 'test$&|;"\\', "ldap.invalid", "", "y", "y"]

    def test_kim_only_and_update(self):
        import json
        kim = self.prepare_kim()
        # Auch die Drucker-, Freigabe- und Dienstkonfiguration im Testbaum erzeugen.
        startup = Path(self.env["BASH_ENV"])
        startup.write_text(startup.read_text().replace("40-web-ssl.sh) ;;",
            "40-web-ssl.sh|50-cups-samba.sh|55-kim.sh|80-samba-access-check.sh) ;;"))
        for folder in ("usr/lib/cups/backend", "var/log", "etc/samba", "usr/local/bin"):
            (self.host / folder).mkdir(parents=True, exist_ok=True)
        write(self.host / "etc/cups/cupsd.conf", "<Location />\n  Allow @LOCAL\n</Location>\n")
        for name in ("cupsctl", "lpinfo", "lpadmin", "cupsenable", "cupsaccept",
                     "testparm", "cupsd", "smbclient"):
            self.stub(name, 'echo "${0##*/} $*" >>"$TEST_TRACE"')
        self.stub("lpstat", 'echo "device for kim3: kienzlefaxpdf:/kim3"; echo "device for kim4: usb://test"')
        self.stub("useradd", 'exit 0')
        self.stub("runuser", f'shift 6; exec "{sys.executable}" "$@"')
        installer = self.package / MAIN
        installer.write_text(installer.read_text()
            .replace(" -o kienzlekim -g www-data ", " ")
            .replace("0, grp.getgrnam(group).gr_gid", "os.getuid(), os.getgid()"))
        service = self.package / MOD / "kienzlekim.py"
        service.write_text(service.read_text().replace('"/var/lib/', f'"{self.host}/var/lib/'))
        result = self.shell(self.package / "kienzlefax-installer.sh", answers=["3", *kim, "kim-test", "n"])
        self.assertNotIn(kim[6], result)
        self.assertEqual(self.envfile.stat().st_mode & 0o777, 0o600)
        self.assertIn("KFX_FAX_ENABLED=n", self.envfile.read_text())
        self.assertIn("KFX_PHONE_QUEUE_ENABLED=n", self.envfile.read_text())
        self.assertIn("KFX_KIM_ENABLED=y", self.envfile.read_text())
        trace = self.trace.read_text()
        self.assertNotIn("asterisk", trace)
        self.assertNotIn("libspandsp", trace)
        for module in ("40-web-ssl.sh", "50-cups-samba.sh", "55-kim.sh", "80-samba-access-check.sh"):
            self.assertIn(module, trace)
        backend = self.shell(self.host / "usr/lib/cups/backend/kienzlefaxpdf")
        samba = (self.host / "etc/samba/smb.conf").read_text()
        for index in (1, 2):
            self.assertIn(f"lpadmin -p kim{index} -E -v kienzlefaxpdf:/kim{index}", trace)
            self.assertIn(f"kienzlefaxpdf:/kim{index}", backend)
            self.assertIn(f"[pdf-zu-kim{index}]", samba)
            self.assertIn(f"smbclient //localhost/pdf-zu-kim{index} -N -c ls", trace)
        self.assertIn("lpadmin -x kim3", trace)
        self.assertNotIn("lpadmin -x kim4", trace)
        self.assertNotIn("kienzlefaxpdf:/fax", backend)
        self.assertNotIn("[fax-eingang]", samba)
        settings = self.host / "etc/kienzlekim"
        self.assertEqual(json.loads((settings / "smtp.json").read_text())["password"], kim[6])
        self.assertNotIn("password", json.loads((settings / "directory.json").read_text()))
        self.assertEqual((settings / "smtp.json").stat().st_mode & 0o777, 0o640)
        self.assertEqual((self.host / "var/lib/kienzlekim/kim.sqlite").stat().st_mode & 0o777, 0o660)
        base = self.host / "srv/kienzlefax"
        sources = json.loads((base / "config/sources.json").read_text())
        self.assertEqual(sources["default_source"], "kim1")
        self.assertEqual([row["id"] for row in sources["sources"]],
                         ["kim1", "kim2", "pdf-zu-kim1", "pdf-zu-kim2"])
        self.assertFalse((base / "queue").exists())
        self.assertTrue(all(Path(item["path"]).is_dir() for item in sources["sources"]))
        before = self.envfile.read_text()
        result = self.shell(self.package / MAIN, "--rollenplan", "kim", answers=["n"])
        self.assertNotIn("Zertifikat SHA-256", result)
        self.assertIn('KFX_KIM_SMTP_PIN="' + "a" * 64 + '"', self.envfile.read_text())
        self.assertEqual(self.shell("-c", 'source "$1"; printf "%s" "$KFX_KIM_SMTP_PASSWORD"',
                                    "_", self.envfile), kim[6])
        self.envfile.write_text(before.replace("b"*64, "c"*64))
        changed = self.envfile.read_bytes()
        denied = self.shell(self.package / MAIN, answers=["4", *([""] * 9), "n"], success=False)
        self.assertIn("LDAPS-Zertifikat abgelehnt", denied)
        self.assertEqual(changed, self.envfile.read_bytes())

    def test_fax_kim_with_and_without_fon(self):
        kim = self.prepare_kim()
        self.shell(self.package / MAIN, "--rollenplan", "fax-kim-fon", answers=[
            "n", *kim, *FAX_ANSWERS, *PHONE_ANSWERS, "n", "y", "n", "", "n"])
        etc = self.host / "etc/asterisk"
        self.assertIn("[praxis]", (etc / "queues-kfx.conf").read_text())
        self.assertIn("[fax-out]", (etc / "extensions.conf").read_text())
        self.assertIn("55-kim.sh", self.trace.read_text())
        self.assertIn("90-worker-unit.sh", self.trace.read_text())
        self.shell(self.package / MAIN, "--rollenplan", "fax-kim", answers=["n", "n", "n", "n", "j"])
        self.assertNotIn("[praxis]", (etc / "queues-kfx.conf").read_text())
        self.assertIn("[fax-out]", (etc / "extensions.conf").read_text())
        self.assertIn("KFX_KIM_ENABLED=y", self.envfile.read_text())

    def test_kim_fon_and_telekom(self):
        kim = self.prepare_kim()
        answers = ["n", *kim, "queue-test", "", "", "", "", "", "", "", "1", "n",
                   "telekom", "+49305550101", "", "", "", "", "", "n", "n", "n", "y", "", "n"]
        self.shell(self.package / MAIN, "--rollenplan", "kim-fon", answers=answers)
        trace = self.trace.read_text()
        self.assertIn("make install", trace)
        self.assertIn("55-kim.sh", trace)
        self.assertNotIn("90-worker-unit.sh", trace)
        etc = self.host / "etc/asterisk"
        self.assertIn("[praxis]", (etc / "queues-kfx.conf").read_text())
        self.assertNotIn("[fax-out]", (etc / "extensions.conf").read_text())
        phone = (etc / "pjsip-kfx-telefonie.conf").read_text()
        for value in ("username=anonymous@t-online.de", "client_uri=sip:+49305550101@tel.t-online.de",
                      "realm=tel.t-online.de", "md5_cred=", "from_user=+49305550101", "line=yes",
                      "expiration=1800"):
            self.assertIn(value, phone)
        self.assertNotIn("anonymous@t-online.de@", phone)
        local = (etc / "extensions-kfx-telefonie.conf").read_text()
        self.assertIn("Dial(PJSIP/+${KFX_SIP_TARGET}@kfx-phone-in-endpoint,120)", local)
        self.assertIn("exten => _+49X.,1,Goto(0049${EXTEN:3},1)", local)
        self.assertNotIn("__KFX_TARGET_PREFIX__", local)
        self.assertNotIn("BEGIN voip2gsm", local)

    def test_telekom_fax_and_retrofit_kim(self):
        import json
        kim = self.prepare_kim()
        fax = ["fax-test", "2", "", "0049305550101", "ALIAS@EXAMPLE.INVALID", "test", "test",
               *FAX_ANSWERS[7:]]
        fax[12] = "0305550101"
        self.shell(self.package / MAIN, answers=["1", "n", *fax, "n", "", "", "", "", "n", "y", "n", "", "n"])
        config = self.host / "etc/asterisk/pjsip.conf"
        self.assertIn("exten => 49305550101,1,Goto(fax-in,0305550101,1)",
                      (config.parent / "extensions.conf").read_text())
        self.assertIn("Set(NORM=+${EXTEN})", (config.parent / "extensions.conf").read_text())
        before = config.read_text()
        for value in ("username=alias@example.invalid", "contact_user=+49305550101", "password=test",
                      "client_uri=sip:+49305550101@tel.t-online.de", "server_uri=sip:tel.t-online.de",
                      "expiration=1800"):
            self.assertIn(value, before)
        self.envfile.write_text("\n".join(line for line in self.envfile.read_text().splitlines()
                                         if not line.startswith(("KFX_KIM_", "KFX_FAX_ENABLED="))) + "\n")
        book = self.host / "srv/kienzlefax/phonebook.sqlite"
        book.write_bytes(b"test history")
        kim[1] = "1"
        self.shell(self.package / MAIN, answers=["1", "4", "n", *kim, "n", "y", "n"])
        self.assertEqual(before, config.read_text())
        self.assertEqual(book.read_bytes(), b"test history")
        sources = json.loads((book.parent / "config/sources.json").read_text())["sources"]
        self.assertEqual({row["id"] for row in sources},
                         {"fax1", "pdf-zu-fax", "sendefehler", "kim1", "kim2", "pdf-zu-kim"})

    def test_local_menu_full_install(self):
        self.prepare_local_menu()
        self.stub("systemctl", '''case "$*" in
          "is-active kienzlefax-worker")
            if [ ! -f "$TEST_HOST/stopped" ]; then echo activating; exit 3; fi
            echo active ;;
          "is-active "*) echo active ;;
          "stop kienzlefax-worker") touch "$TEST_HOST/stopped"; echo "worker gestoppt" >>"$TEST_TRACE" ;;
        esac
        exit 0''')
        write(self.host / "dns-entries", "4\n")
        write(self.host / "etc/ssl/certs/ca-certificates.crt", "Test-CA\n")
        fax = FAX_ANSWERS.copy()
        fax[1:3] = ["5", "pbx.example.test"]
        output = self.shell(self.package / "kienzlefax-installer.sh", answers=[
            "y", "02", "1", "n", *fax,  # vollständiges Kienzlefax
            "n", "", "", "", "",                  # ohne Telefoniequeue
            "n", "y", "n", "", "n",               # menuselect, Build, Bericht, Git-Ref, Schutz
        ])
        self.assertIn("1  Vollständiges Kienzlefax", output)
        self.assertIn("2  Nur Telefoniewarteschlange", output)
        self.assertEqual(output.count("Bitte 1 bis 5 wählen."), 2)
        settings = self.envfile.read_text()
        self.assertIn("KFX_QUEUE_ONLY=n", settings.splitlines())
        self.assertIn("KFX_PHONE_QUEUE_ENABLED=n", settings)
        trace = self.trace.read_text().splitlines()
        self.assertLess(trace.index("worker gestoppt"), trace.index(str(self.package / MOD / "agi.sh")))
        self.assertIn("make install", trace)
        for name in ("pjsip-provider.sh", "extensions.sh", "telefonie-queue.sh", "worker.sh",
                     "agi.sh", "pdf_with_header.sh", "scan_ocr.sh"):
            self.assertIn(str(self.package / MOD / name), trace)
        self.assertNotIn(str(self.package / MOD / "wireguard-installer.sh"), trace)
        self.assertIn("[fax-out]", (self.host / "etc/asterisk/extensions.conf").read_text())
        self.assertEqual((self.host / "etc/asterisk/dnsmgr.conf").read_text().splitlines(),
                         ["[general]", "enable=yes", "refreshinterval=300"])
        pjsip = (self.host / "etc/asterisk/pjsip.conf").read_text()
        for name in ("transport-udp", "transport-1und1-tls"):
            section = pjsip.split("[" + name + "]", 1)[1].split("[", 1)[0]
            for option in ("external_signaling_address", "external_media_address"):
                self.assertRegex(section, rf"(?m)^{option}\s*=\s*pbx\.example\.test$")
            self.assertIn("local_net = 10.0.0.0/8", section)
        for name in ("kienzlefax.php", "faxton.mp3"):
            self.assertEqual((self.web / name).read_bytes(), (self.work / name).read_bytes())

    def test_local_menu_queue_only(self):
        self.prepare_local_menu()
        write(self.host / "dns-entries", "2\n")
        self.shell(self.package / "kienzlefax-installer.sh", answers=[
            "2", "queue-test", "pbx.example.test", "", "", "",    # Queue-only, FQDN, SIP und RTP
            *PHONE_ANSWERS[:2], *PHONE_ANSWERS[3:],  # ohne Fax-Kanalgrenze
            "y", "y", "y", "",                    # WireGuard, manuelles menuselect, Build, Git-Ref
        ])
        settings = self.envfile.read_text()
        self.assertIn("KFX_QUEUE_ONLY=y", settings.splitlines())
        self.assertIn("KFX_PHONE_QUEUE_ENABLED=y", settings.splitlines())
        trace = self.trace.read_text().splitlines()
        self.assertIn("make install", trace)
        packages = next(line.split() for line in trace if line.startswith("apt-get install "))
        self.assertTrue({"libspandsp-dev", "libtiff-dev"} <= set(packages))
        self.assertFalse({"apache2", "cups", "samba"} & set(packages))
        selected = (self.host / "usr/src/asterisk/menuselect.makeopts").read_text().splitlines()
        self.assertTrue({"res_fax", "res_fax_spandsp", "app_queue", "res_musiconhold"} <= set(selected))
        for name in ("pjsip-provider.sh", "extensions.sh", "telefonie-queue.sh", "wireguard-installer.sh"):
            self.assertIn(str(self.package / MOD / name), trace)
        for name in ("worker.sh", "agi.sh", "pdf_with_header.sh", "scan_ocr.sh"):
            self.assertNotIn(str(self.package / MOD / name), trace)
        self.assertNotIn("40-web-ssl.sh", trace)
        self.assertNotIn("50-cups-samba.sh", trace)
        self.assertNotIn("90-worker-unit.sh", trace)
        etc = self.host / "etc/asterisk"
        self.assertIn("enable=yes", (etc / "dnsmgr.conf").read_text().splitlines())
        self.assertIn("[praxis]", (etc / "queues-kfx.conf").read_text())
        self.assertNotIn("[fax-out]", (etc / "extensions.conf").read_text())
        self.assertEqual((self.web / "kienzlefax.php").read_text(), self.old_web)
        # Bei einer Wiederholung mit gespeicherten Optionen Queue-only übernehmen.
        self.shell(self.package / MAIN, answers=["1", "", "n", "n", "n", "y"])
        self.assertIn("KFX_QUEUE_ONLY=y", self.envfile.read_text())
        self.env["TEST_OMIT_MODULE"] = "res_fax_spandsp"
        self.trace.unlink()
        build = self.host / "usr/local/lib/kienzlefax-installer/modules/60-asterisk-build.sh"
        self.assertIn("res/res_fax_spandsp.so fehlt", self.shell(build, success=False))
        self.assertNotIn("make install", self.trace.read_text().splitlines())

    def run_role(self, role, answers):
        # Im Integrationstest trifft der echte Universaldialog die Auswahl und
        # lädt seinen gespeicherten Plan vor dem Aufruf des entpackten Faxpakets.
        universal = os.environ.get("KFX_TEST_UNIVERSAL")
        if universal:
            launcher = self.tmp / "kienzle-installieren.sh"
            write(launcher, Path(universal).read_text().replace(
                "/etc/kienzlefax-installer.env", str(self.envfile)))
            choices = {
                "fax": ["1", "1", "w"],
                "fon": ["2", "4", "w", "testpraxis"],
                "fax-fon": ["1", "1", "4", "w", "2", "testpraxis"],
            }
            command = """
                source "$1"
                fach=$2; lauf=$3
                rollen; plan_speichern
                unset fax fon; plan_laden
                telefoniebasis
            """
            output = self.shell("-c", command, "_", launcher, self.package.parent, self.tmp,
                                answers=[*choices[role], *answers])
        else:
            output = self.shell(self.package / MAIN, "--rollenplan", role, answers=answers)
        self.assertIn("Übernommener Rollenplan: " + role, output)
        self.assertNotIn("Betriebsart wählen", output)
        return output

    def check_role(self, role):
        self.prepare_local_menu()
        # Der gespeicherte Altmodus ist absichtlich entgegengesetzt.
        queue_only = role == "fon"
        phone = role != "fax"
        write(self.envfile, "KFX_QUEUE_ONLY=" + ("n" if queue_only else "y") + "\n")
        answers = ["n"] if phone else []  # WireGuard
        answers += ["n"]                  # vorhandene Optionen wiederverwenden
        if queue_only:
            answers += ["queue-test", "", "", "", "", *PHONE_ANSWERS[:2], *PHONE_ANSWERS[3:],
                        "n", "y", ""]
        else:
            fax = FAX_ANSWERS.copy()
            if role == "fax":
                fax[2] = "192.0.2.44"
            answers += [*fax, *(PHONE_ANSWERS if phone else [""] * 4),
                        "n", "y", "n", "", "n"]
        if role in ("fax", "fon"):
            answers.append("j")  # Wechsel von der jeweils anderen Betriebsart bestätigen
        output = self.run_role(role, answers)
        settings = self.envfile.read_text().splitlines()
        self.assertIn("KFX_QUEUE_ONLY=" + ("y" if queue_only else "n"), settings)
        self.assertIn("KFX_PHONE_QUEUE_ENABLED=" + ("y" if phone else "n"), settings)
        etc = self.host / "etc/asterisk"
        self.assertEqual("[fax-out]" in (etc / "extensions.conf").read_text(), not queue_only)
        self.assertEqual("[praxis]" in (etc / "queues-kfx.conf").read_text(), phone)
        self.assertEqual("Praxisqueue und Telefonieintegration für Kienzlefon geprüft." in output, phone)
        if role == "fax-fon":
            # Bei unveränderter Faxbetriebsart muss auch der Wechsel der Fon-Rolle greifen.
            before = self.envfile.read_text()
            self.shell(self.package / MAIN, "--rollenplan", "fax", answers=["n"], success=False)
            self.assertEqual(self.envfile.read_text(), before)
            self.run_role("fax", ["n", "n", "n", "n", "j"])
            settings = self.envfile.read_text()
            self.assertIn("KFX_PHONE_QUEUE_ENABLED=n", settings.splitlines())
            self.assertNotIn("[praxis]", (etc / "queues-kfx.conf").read_text())
            endpoint = next(v for v in before.splitlines() if v.startswith("KFX_PHONE_ENDPOINT_201_PASSWORD="))
            self.assertIn(endpoint, settings.splitlines())

    def test_role_fax(self):
        self.check_role("fax")
        self.assertFalse((self.host / "etc/asterisk/dnsmgr.conf").exists())

    def test_role_fon(self):
        self.check_role("fon")
        self.assertFalse((self.host / "etc/asterisk/dnsmgr.conf").exists())

    def test_dyndns_update_with_unchanged_transport(self):
        self.prepare_local_menu()
        counts = self.host / "dns-entries"
        write(counts, "2\n")
        self.run_role("fon", ["n", "queue-test", "pbx.example.test", "", "", "",
                              *PHONE_ANSWERS[:2], *PHONE_ANSWERS[3:], "n", "y", ""])
        # Bestandsanlage: FQDN ist schon eingetragen, der alte Transport hat
        # beim ersten DNS-Reload jedoch noch keine verwalteten Einträge.
        conf = self.host / "etc/asterisk/dnsmgr.conf"
        original = "; behalten\n[general] ; Einstellungen\nenable = no ; lokal\nrefreshinterval = 0\n[other]\nenable=no\n"
        conf.write_text(original)
        disabled = self.host / "dns-disabled"
        disabled.touch()
        self.stub("systemctl", '''if [ "$*" = "restart asterisk" ]; then
            echo restart >> "$TEST_HOST/dns-restarts"
            rm -f "$TEST_HOST/dns-disabled"
            echo 2 > "$TEST_HOST/dns-entries"
        fi''')
        repeat = ["n", "n", "n", "n"]
        self.env["TEST_CHANNELS"] = "1"
        result = self.shell(self.package / MAIN, "--rollenplan", "fon", answers=repeat, success=False)
        self.assertIn("belegte Kanäle", result)
        self.assertFalse((self.host / "dns-restarts").exists())
        self.env["TEST_CHANNELS"] = "0"
        self.run_role("fon", repeat)
        self.run_role("fon", repeat)
        self.assertEqual((self.host / "dns-restarts").read_text().splitlines(), ["restart"])
        self.assertEqual(conf.read_text(), original.replace("no ; lokal", "yes ; lokal")
                         .replace("refreshinterval = 0", "refreshinterval = 300"))
        self.assertEqual([p.read_text() for p in conf.parent.glob("dnsmgr.conf.old.kienzlefax.*")], [original])

    def test_role_fax_and_fon(self):
        self.check_role("fax-fon")

    def test_invalid_plan_precedes_configuration(self):
        self.pack()
        for args in (["--rollenplan"], ["--rollenplan", "falsch"], ["--rollenplan", "fax", "fon"]):
            with self.subTest(args=args):
                output = self.shell(self.package / MAIN, *args, success=False)
                self.assertIn("rollenplan", output.lower())
                self.assertNotIn("Optionen sammeln", output)
        bootstrap = self.cwd / "kienzlefax-installer.sh"
        shutil.copyfile(self.package / bootstrap.name, bootstrap)
        output = self.shell(bootstrap, "--rollenplan", "fon", success=False)
        self.assertIn(str(self.cwd / MAIN), output)

    def test_public_bootstrap_and_standalone_full_install(self):
        self.pack()
        self.prepare_host()
        # Offline-Antworten ausschließlich für die erwarteten Abrufe
        # des Einzelinstallers. Jeder andere Abruf schlägt fehl.
        self.env["TEST_MAIN"] = str(self.package / MAIN)
        (self.cwd / "modulschnittstelle.py").unlink()
        self.stub("wget", '''
if [ "$1" = "https://raw.githubusercontent.com/thomaskien/kienzlefax-fuer-linux/main/installer-modular/kienzlefax-install-modular.sh" ] &&
   [ "$2" = "-O" ]; then exec cp "$TEST_MAIN" "$3"; fi
echo "$*" >>"$TEST_BLOCKED"; exit 90''')
        self.stub("curl", '''
if [ "$2" = "https://raw.githubusercontent.com/thomaskien/kienzlefax-fuer-linux/refs/heads/main/installer-modular/modulschnittstelle.py" ] &&
   [ "$3" = "-o" ]; then exec cp "${TEST_MAIN%/*}/modulschnittstelle.py" "$4"; fi
if [ "$2" = "-o" ] && [ "$3" = "$TEST_HOST/var/www/html/faxton.mp3" ] &&
   [ "$4" = "https://github.com/thomaskien/kienzlefax-fuer-linux/raw/refs/heads/main/faxton.mp3" ]; then
  echo "Faxton-Testantwort" >"$3"; exit 0
fi
echo "$*" >>"$TEST_BLOCKED"; exit 90''')
        for script in self.cache.glob("*.sh"):
            script.write_text('echo "$0" >>"$TEST_TRACE"\n')
        (self.cache / "extensions.sh").write_text(
            '# KFX_FAX_FORMATS=1\necho "[fax-out]" >"$TEST_HOST/etc/asterisk/extensions.conf"\n')
        bootstrap = self.cwd / "kienzlefax-installer.sh"
        shutil.copyfile(self.package / bootstrap.name, bootstrap)
        answers = [
            "1", "n", *FAX_ANSWERS,  # Vollinstallation
            "n", "", "", "", "",                    # Telefonie aus, Kanalgrenzen
            *([""] * 9),                             # Cache und vorhandene PHP behalten
            "n", "y", "n", "", "n",                 # Build, Bericht, Git-Ref, Schutz
        ]
        write(self.web / "kienzlefax.php", "<?php\n$APP_VERSION = '3.5.2';\n")
        self.assertIn("andere Version", self.shell(bootstrap, answers=answers, success=False))
        self.assertFalse(self.envfile.exists())
        write(self.web / "kienzlefax.php", self.old_web)
        self.shell(bootstrap, answers=answers)
        self.assertIn("KFX_PHONE_QUEUE_ENABLED=n", self.envfile.read_text())
        self.assertIn(str(self.cache / "worker.sh"), self.trace.read_text().splitlines())
        self.assertEqual((self.web / "kienzlefax.php").read_text(), self.old_web)
        self.assertEqual((self.web / "faxton.mp3").read_text(), "Faxton-Testantwort\n")

    def prepare_regular_provider_install(self):
        self.pack()
        self.prepare_host()
        self.env["TEST_MODULES"] = str(self.package / MOD)
        self.stub("curl", '''
case "$*" in
  *raw.githubusercontent.com/thomaskien/kienzlefax-fuer-linux/refs/heads/main/installer-modular/*)
    case "${2##*/}" in
      pjsip-provider.sh|extensions.sh|telefonie-queue.sh) exec cp "$TEST_MODULES/${2##*/}" "$4" ;;
    esac ;;
  *faxton.mp3) echo "Testton" > "$3"; exit 0 ;;
esac
echo "$*" >> "$TEST_BLOCKED"; exit 90''')
        for script in self.cache.glob("*.sh"):
            if script.name in ("pjsip-provider.sh", "extensions.sh", "telefonie-queue.sh"):
                script.unlink()
            else:
                script.write_text("exit 0\n")

    def assert_trunk(self, filename, registration, endpoint, domain, user, number, *,
                     proxy="", client="", from_user="", password, expiration="300", identify=""):
        text = (self.host / "etc/asterisk" / filename).read_text()

        def section(name):
            blocks = re.findall(r"^\[" + re.escape(name) + r"\]\n((?:[^\[\n][^\n]*\n|\n)*)", text, re.M)
            self.assertEqual(len(blocks), 1, name)
            return dict(line.split("=", 1) for line in blocks[0].splitlines()
                        if "=" in line and not line.startswith(";"))

        reg = section(registration)
        ep = section(endpoint)
        auth = section(reg["outbound_auth"])
        aor = section(ep["aors"])
        self.assertEqual([reg["type"], auth["type"], aor["type"], ep["type"]],
                         ["registration", "auth", "aor", "endpoint"])
        self.assertEqual(reg["endpoint"], endpoint)
        self.assertEqual(reg["line"], "yes")
        self.assertEqual(ep["outbound_auth"], reg["outbound_auth"])
        self.assertEqual(reg["server_uri"], "sip:" + domain)
        self.assertEqual(aor["contact"], reg["server_uri"])
        self.assertEqual(reg["client_uri"], client or f"sip:{user}@{domain}")
        self.assertEqual(reg["contact_user"], number)
        self.assertEqual(reg["expiration"], expiration)
        self.assertEqual(auth["username"], user)
        self.assertEqual(auth["password"], password.replace("\\", "\\\\").replace(";", "\\;"))
        self.assertEqual(ep["from_user"], from_user or user)
        self.assertEqual(ep["from_domain"], domain)
        self.assertEqual(ep["context"], "kfx-provider-in")
        for obj in (reg, ep, aor):
            self.assertEqual(obj.get("outbound_proxy", ""), proxy)
        identify_name = reg["outbound_auth"].removesuffix("-auth") + "-identify"
        if identify:
            match = section(identify_name)
            self.assertEqual((match["endpoint"], match["match"]), (endpoint, identify))
        else:
            self.assertNotIn(f"\n[{identify_name}]\n", text)

    def regular_provider_roundtrip(self, fax_provider, phone_provider, separate_provider=None):
        self.prepare_regular_provider_install()
        secret = r'Test$mit;"A\B`'
        fax_did, phone_did, out_did = "49305550101", "49305550102", "49305550103"
        # In- und Ausgang unterscheiden, damit ein vertauschter Provider auffaellt.

        def inputs(provider, role, number):
            if provider == "fonial":
                return ["Plusnet", role, number, secret, secret, "", "", "", "420",
                        f"sip:client-{role}@other.invalid", "from-" + role]
            voip2gsm_choice = {"fax": "6", "phone": "voip2gsm", "out": "v2g"}[role]
            return [voip2gsm_choice, role, number, secret, secret, "custom.invalid" if role == "out" else "",
                    "", "-" if role == "out" else "", ""]

        fax = inputs(fax_provider, "fax", fax_did)
        phone = inputs(phone_provider, "phone", phone_did)
        run_options = ["", "", "", "n", *([""] * 6), "n", "y", "n"]
        answers = ["1", "n", "fax-test", fax[0], "", *fax[1:], "y", "", "n", "", "1", "1",
                   "", "", "", "y", "", "", "", "", "1", "n", *phone]
        if separate_provider:
            answers += ["y", *inputs(separate_provider, "out", out_did), "y"]
        else:
            answers += ["n"]
        output = self.shell(self.standalone, answers=[*answers, "n", *run_options, "", "n"])
        self.assertNotIn(secret, output)
        self.assertEqual(self.envfile.stat().st_mode & 0o777, 0o600)
        self.assertIn(f'KFX_PHONE_IN_PROVIDER="{phone_provider}"', self.envfile.read_text())
        out_provider = separate_provider or phone_provider
        self.assertIn(f'KFX_PHONE_OUT_PROVIDER="{out_provider}"', self.envfile.read_text())

        def check(provider, role, did, filename, reg, endpoint):
            if provider == "fonial":
                options = dict(domain="sip.plusnet.de", proxy=r"sip:sbc.sip.plusnet.de\;lr",
                               expiration="420", client=f"sip:client-{role}@other.invalid",
                               from_user="from-" + role)
            else:
                domain = "custom.invalid" if role == "out" else "b.vsip.eu"
                options = dict(domain=domain, identify="" if role == "out" else domain)
            self.assert_trunk(filename, reg, endpoint, user=role, number=did, password=secret, **options)

        check(fax_provider, "fax", fax_did, "pjsip.conf", "kfx-provider", "kfx-provider-endpoint")
        check(phone_provider, "phone", phone_did, "pjsip-kfx-telefonie.conf", "kfx-phone-in-registration",
              "kfx-phone-in-endpoint")
        if separate_provider:
            check(separate_provider, "out", out_did, "pjsip-kfx-telefonie.conf", "kfx-phone-out-registration",
                  "kfx-phone-out-endpoint")
        etc = self.host / "etc/asterisk"
        incoming = (etc / "extensions.conf").read_text()
        self.assertIn('exten => _+X.,1,Goto(kfx-provider-in,${EXTEN:1},1)', incoming)
        self.assertIn(f'exten => {fax_did},1,Goto(fax-in,{fax_did},1)', incoming)
        self.assertIn(f'exten => {phone_did},1,Goto(kfx-phone-in,s,1)', incoming)
        self.assertIn('Set(NORM=0${EXTEN:2})', incoming)
        self.assertIn('Dial(PJSIP/${NORM}@kfx-provider-endpoint', incoming)
        phone_dialplan = (etc / "extensions-kfx-telefonie.conf").read_text()
        self.assertEqual('exten => _49X.,1,Goto(0${EXTEN:2},1)' in phone_dialplan, out_provider == "voip2gsm")
        self.assertEqual('exten => _0049X.,1,Goto(0${EXTEN:4},1)' in incoming, fax_provider == "voip2gsm")
        out_role = "out" if separate_provider else "in"
        self.assertIn(f'Dial(PJSIP/${{EXTEN}}@kfx-phone-{out_role}-endpoint,120)', phone_dialplan)

        generated = {path: path.read_bytes() for path in etc.glob("*.conf")}
        # Eine aus Asterisk uebernommene vollstaendige Proxy-URI soll dasselbe
        # Ergebnis haben wie der Hostname. Die ENV bleibt shell-quotiert.
        settings = self.envfile.read_text()
        self.assertIn('="sbc.sip.plusnet.de"', settings)
        self.envfile.write_text(settings.replace('="sbc.sip.plusnet.de"', r"='sip:sbc.sip.plusnet.de\\;lr'"))
        if separate_provider:
            stale = self.cache / "telefonie-queue.sh"
            stale.write_text("# alter Cache ohne Providerprofile\nexit 91\n")
            output = self.shell(self.standalone, answers=["1", "", "n", *run_options], success=False)
            self.assertIn("Modulcache: telefonie-queue.sh", output)
            self.assertNotIn("Module ausführen", output)
        # Regulärer Updatepfad mit separat bestätigtem Austausch der drei Generatoren.
        self.shell(self.standalone, answers=["1", "", "n", "y", "y", "y", *run_options[3:]])
        for path, data in generated.items():
            self.assertEqual(path.read_bytes(), data, path.name)
        # Alle Providerwerte beim erneuten Durchlaufen des Dialogs übernehmen.
        # Erwartet: nur eine Bestätigung pro gespeichertem Passwort.
        reset = [
            "1", "y", "",                     # Vollinstallation, neu setzen, Hostname
            "", "", "", "", "",               # Faxprovider, FQDN, Auth-ID, Nummer, Passwort behalten
            "", "", "", "",                   # Registrar, Proxy, Identify, Expiration
        ]
        if fax_provider == "fonial":
            reset += ["", ""]                 # Client-URI, From-User
        reset += [
            "", "", "", "1", "1", "", "", "",  # Adminpasswort, DID, Kopfzeile, Drucker, SIP/RTP
            "", "", "", "", "", "", "",       # Queue, Kanalgrenzen, Telefone, internes Netz
            *([""] * 8),                      # Phone-IN inkl. Passwort behalten
        ]
        if phone_provider == "fonial":
            reset += ["", ""]
        reset += [""]                         # Wahl der Ausgangsleitung beibehalten
        if separate_provider:
            reset += [""] * (9 + (2 if separate_provider == "fonial" else 0))  # Phone-OUT und Kanalzählung
        output = self.shell(self.standalone, answers=["1", *reset, "", "", *run_options, ""])
        self.assertNotIn(secret, output)
        for path, data in generated.items():
            self.assertEqual(path.read_bytes(), data, path.name)

    def test_fonial_fax_and_voip2gsm_phone(self):
        self.regular_provider_roundtrip("fonial", "voip2gsm")

    def test_voip2gsm_fax_and_separate_phone_trunks(self):
        self.regular_provider_roundtrip("voip2gsm", "fonial", separate_provider="voip2gsm")

    def test_voip2gsm_fax_and_phone_on_same_registrar_with_fonial_outbound(self):
        self.regular_provider_roundtrip("voip2gsm", "voip2gsm", separate_provider="fonial")

    def test_packaged_full_install_and_standalone_queue_only(self):
        # Neue, noch ungetrackte Programmdatei und unveröffentlichter Worker
        # sind nur in dieser Arbeitskopie vorhanden.
        helper = MOD / "local-helper.sh"
        with (self.work / MANIFEST).open("a") as f:
            f.write(str(helper) + "\n")
        write(self.work / helper, 'echo "lokaler Worker ausgeführt" >>"$TEST_TRACE"\n')
        worker = self.work / MOD / "worker.sh"
        write(worker, "source installer-modular/local-helper.sh\nexit 0\n" + worker.read_text())
        write(self.cwd / helper, "exit 94\n")
        for name in ("agi.sh", "scan_ocr.sh", "pdf_with_header.sh", "wireguard-installer.sh"):
            module = self.work / MOD / name
            write(module, 'echo "$0" >>"$TEST_TRACE"\nexit 0\n' + module.read_text())
        with (self.work / "kienzlefax.php").open("a") as f:
            f.write("\n<!-- lokaler Webstand -->\n")
        self.pack()
        self.prepare_host()
        # Eine gespeicherte Queue-only-Konfiguration darf im Kombilauf keine
        # Faxstufe unterdrücken. Das bestehende Nebenstellenpasswort bleibt erhalten.
        write(self.envfile, "KFX_QUEUE_ONLY=y\nKFX_PROVIDER=none\nKFX_SIP_USER=\nKFX_SIP_DOMAIN=\n"
              "KFX_PHONE_IN_PROVIDER=\nKFX_PHONE_IN_SIP_DOMAIN=\nKFX_PHONE_IN_SIP_EXPIRATION=\n"
              "KFX_PHONE_ENDPOINT_201_PASSWORD=test-bestand\n")
        self.shell(self.package / MAIN, "--kombi", answers=[
            "y", "n", *FAX_ANSWERS, *PHONE_ANSWERS, "n", "n", "y", "n", "", "n",
        ])
        settings = self.envfile.read_text()
        for setting in ("KFX_QUEUE_ONLY=n", "KFX_PHONE_QUEUE_ENABLED=y", 'KFX_PHONE_ENDPOINT_201_PASSWORD="test-bestand"'):
            self.assertIn(setting, settings)
        self.assertNotIn(str(self.package), settings)
        for name in ("kienzlefax.php", "faxton.mp3"):
            self.assertEqual((self.web / name).read_bytes(), (self.work / name).read_bytes())
        executed = self.trace.read_text().splitlines()
        for name in ("agi.sh", "scan_ocr.sh", "pdf_with_header.sh", "wireguard-installer.sh"):
            self.assertIn(str(self.package / MOD / name), executed)
        self.assertIn("lokaler Worker ausgeführt", executed)
        self.assertIn("50-cups-samba.sh", executed)
        self.assertIn("90-worker-unit.sh", executed)
        self.assertIn("ALTER CACHE", (self.cache / "worker.sh").read_text())
        etc = self.host / "etc/asterisk"
        for name, marker in (("queues-kfx.conf", "[praxis]"), ("extensions-kfx-telefonie.conf", "Queue(praxis,r)"),
                             ("extensions.conf", "[fax-out]"), ("extensions.conf", "[kfx_external_capacity]"),
                             ("extensions.conf", "1002,1,Goto(kfx-phone-in,s,1)"),
                             ("pjsip-kfx-telefonie.conf", "[kfx-phone-in-endpoint]")):
            self.assertIn(marker, (etc / name).read_text())

        # Bestehende Faxkonfiguration ohne aktive Telefonie ergänzen. Bei
        # abgewähltem WireGuard ist dessen Quelldatei entbehrlich.
        self.envfile.write_text(settings.replace("KFX_PHONE_QUEUE_ENABLED=y", "KFX_PHONE_QUEUE_ENABLED=n"))
        (self.package / MOD / "wireguard-installer.sh").unlink()
        self.shell(self.package / MAIN, "--kombi", answers=["n", "n", *PHONE_ANSWERS[:6], *([""] * 8), "n", "n", "n", "n", "y", "n"])
        self.assertIn("KFX_PHONE_QUEUE_ENABLED=y", self.envfile.read_text())
        self.assertIn('KFX_SIP_USER="1001"', self.envfile.read_text())

        missing_wg = self.shell(self.package / MAIN, "--kombi", answers=["y"], success=False)
        self.assertIn(str(self.package / MOD / "wireguard-installer.sh"), missing_wg)
        self.assertNotIn("Optionen sammeln", missing_wg)
        (self.host / "queue-unavailable").touch()
        result = self.shell(self.package / MAIN, "--kombi", answers=["n", "n", "n", "y", "n"], success=False)
        self.assertIn("Queue praxis nicht geladen", result)
        (self.host / "queue-unavailable").unlink()

        # Eigenständiger Aufruf des Hauptinstallers mit den drei Queue-only-
        # Modulen aus dem Bestandscache, ohne Zugriff auf eine Paketliste.
        self.envfile.write_text(self.envfile.read_text().replace("KFX_QUEUE_ONLY=n", "KFX_QUEUE_ONLY=y")
                                .replace("KFX_FAX_ENABLED=y", "KFX_FAX_ENABLED=n"))
        for name in ("pjsip-provider.sh", "extensions.sh", "telefonie-queue.sh"):
            shutil.copyfile(self.package / MOD / name, self.cache / name)
        (self.package / MANIFEST).unlink()
        self.trace.unlink()
        self.shell(self.standalone, answers=["1", "", "n", "", "", "", "n", "n", "y", "j"])
        self.assertNotIn("40-web-ssl.sh", self.trace.read_text())
        self.assertNotIn("90-worker-unit.sh", self.trace.read_text())
        self.assertNotIn("[fax-out]", (etc / "extensions.conf").read_text())
        self.assertIn("[praxis]", (etc / "queues-kfx.conf").read_text())


if __name__ == "__main__":
    unittest.main()
