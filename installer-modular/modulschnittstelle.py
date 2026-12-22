#!/usr/bin/env python3
"""IMMER verwenden wenn KienzleFax einen Modulaufruf oder einen eigenständigen Lauf prüft."""
import contextlib
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time

MODULE = "kienzlefax"
VERSION = "3.5.8"
ROLES = ("fax", "kim", "fon", "fax-kim", "fax-fon", "kim-fon", "fax-kim-fon")
FEATURES = {"fax": "fax", "kim": "kim", "fon": "telefoniebasis"}
ROOT = Path("/")
ENV = ROOT / "etc/kienzlefax-installer.env"
AST = ROOT / "etc/asterisk"
WEB = ROOT / "var/www/html"
BIN = ROOT / "usr/local/bin"
LIB = ROOT / "usr/local/lib/kienzlefax-installer"
RELEASE = LIB / "release"
STATE = ROOT / "var/lib/kienzlefax-installer"
STATUS = ROOT / "var/lib/kienzle/kienzlefax.json"
PENDING = STATE / "update"
MAIN = "installer-modular/kienzlefax-install-modular.sh"
INVENTORY = "installer-modular/package-files.txt"
SOUND_HASH = "6e63465e2353980d3d2718f01dc68edcc32f6e827b99e535361b44b637fed018"
REQUIRED = {
    "modul.json", "LICENSE", "kienzlefax-installer.sh", MAIN, INVENTORY, "kienzlefax.php",
    "faxton.mp3", "installer-modular/modulschnittstelle.py", "installer-modular/kienzlekim.py",
    "docs/provider/pjsip-fonial.conf.example", "docs/provider/pjsip-voip2gsm.conf.example",
    *("installer-modular/" + name + ".sh" for name in (
        "pjsip-provider", "pjsip-1und1", "extensions", "telefonie-queue", "worker",
        "agi", "scan_ocr", "pdf_with_header", "wireguard-installer")),
}
METADATA = {"modul": MODULE, "version": VERSION, "abhaengigkeiten": {}, "kompatibilitaet": {}}


class Problem(Exception):
    def __init__(self, message, code=3):
        super().__init__(message)
        self.code = code


def require(condition, message, code=3):
    if not condition:
        raise Problem(message, code)


def json_file(path):
    try:
        require(path.is_file() and not path.is_symlink(), f"Datei fehlt oder verlinkt: {path}")
        value = json.loads(path.read_bytes())
        require(isinstance(value, dict), f"JSON-Objekt erwartet: {path}")
        return value
    except (ValueError, OSError) as exc:
        raise Problem(f"JSON-Datei nicht lesbar: {path}") from exc


def version_key(value):
    match = re.fullmatch(r"(\d+(?:\.\d+){0,3})(?:-([A-Za-z0-9][A-Za-z0-9.-]*))?(?:\+[A-Za-z0-9.-]+)?",
                         value if isinstance(value, str) else "", re.ASCII)
    require(match and len(value) <= 96, "Versionsangabe fehlt oder ist unklar.")
    parts = tuple(map(int, match[1].split(".")))
    suffix = tuple((1, int(s)) if s.isdigit() else (0, s.lower())
                   for s in re.findall(r"\d+|\D+", match[2] or ""))
    return parts + (0,) * (4 - len(parts)), not match[2], suffix


def invoke(*args, data=None, codes=(0,), timeout=30):
    try:
        result = subprocess.run(args, input=data, capture_output=True, timeout=timeout,
                                env={**os.environ, "LC_ALL": "C"})
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise Problem(f"{args[0]} ist nicht verfügbar oder antwortet nicht.") from exc
    require(result.returncode in codes, f"Prüfung fehlgeschlagen: {args[0]} {args[1]}")
    return result.stdout.decode(errors="replace").strip()


def syntax(name, data):
    if name.endswith(".sh"):
        invoke("bash", "-n", data=data)
    elif name.endswith((".py", ".agi")):
        try:
            compile(data, name, "exec")
        except (ValueError, SyntaxError) as exc:
            raise Problem(f"Python-Syntaxfehler in {name}") from exc
    elif name.endswith(".php") and shutil.which("php"):
        invoke("php", "-n", "-l", data=data)


def package(root, *, optional_wireguard=False):
    listing = root / INVENTORY
    require(listing.is_file() and listing.resolve() == listing, f"Reguläre Paketliste fehlt: {listing}")
    names = listing.read_text().splitlines()
    require(REQUIRED <= set(names) and len(names) == len(set(names)), "Paketliste ist unvollständig oder doppelt.")
    contents = {}
    for name in names:
        require(re.fullmatch(r"[\w.-]+(?:/[\w.-]+)*", name) and not {"..", "."} & set(name.split("/")),
                "Unsicherer Paketpfad.")
        path = root / name
        if optional_wireguard and name == "installer-modular/wireguard-installer.sh" and not path.exists():
            continue
        require(path.is_file() and path.resolve() == path and path.stat().st_size,
                f"Paketdatei fehlt, ist leer oder verlinkt: {path}")
        data = contents[name] = path.read_bytes()
        syntax(name, data)
    meta = json_file(root / "modul.json")
    require(len(contents["modul.json"]) <= 65536 and type(meta.get("schnittstelle")) is int and
            meta == {**METADATA, "schnittstelle": 1, "installer": "kienzlefax-installer.sh",
                     "funktionen": list(FEATURES.values())}, "modul.json stimmt nicht mit dem Installer überein.")
    require(hashlib.sha256(contents["faxton.mp3"]).hexdigest() == SOUND_HASH, "Prüfsumme faxton.mp3 stimmt nicht.")
    php = contents["kienzlefax.php"].decode().splitlines()
    require(f"# Version: {VERSION}" in contents[MAIN].decode().splitlines() and f" * Version: {VERSION}" in php and
            f"$APP_VERSION = '{VERSION}';" in php, "Installer, Modul und Weboberfläche haben verschiedene Versionen.")
    generated = local_modules(contents)
    require(len(generated) == 13, "Eingebettete Installationsmodule fehlen.")
    for path, data in generated.items():
        syntax(path.name, data)
    runtime_files(contents, set(FEATURES.values()))
    return contents


def local_modules(contents):
    scripts = re.findall(r'cat >"[^"]+/(\d\d-[^/"]+\.sh)" <<\x27EOF\x27\n(.*?)^EOF$',
                         contents[MAIN].decode(), re.M | re.S)
    return {LIB / "modules" / name: script.encode() for name, script in scripts}


def legacy_version():
    # Geprüfte unveränderte Modulsätze. 3.5.0 und 3.5.1 sind damit nicht unterscheidbar.
    digest = hashlib.sha256()
    for path in sorted((LIB / "modules").glob("[0-9][0-9]-*.sh")):
        require(path.is_file() and not path.is_symlink(), "Unsicheres Bestandsmodul.")
        digest.update(path.name.encode() + b"\x00" + path.read_bytes())
    return {
        "2a661e49034fc6359a45d5ad9fa4d8c4d27da373e2c81dbc9a8e4e605e41ff93": "3.5.2",
        "1fe1aeb0e2d88fda805e5dd2db9ece8741a42889a137477404a24a7721c60dd3": "3.5.3",
    }.get(digest.hexdigest())


def text_file(path):
    return path.read_text(errors="replace") if path.is_file() else ""


def flags(path):
    # Die lesenden Operationen führen weder die ENV noch fremde Shellfragmente aus.
    values = {}
    for line in text_file(path).splitlines():
        match = re.match(r"^(?:export\s+)?KFX_(QUEUE_ONLY|FAX_ENABLED|KIM_ENABLED|PHONE_QUEUE_ENABLED)=(.*)$", line)
        if match:
            val = match[2].split("#", 1)[0].strip().strip("\"'")
            require(val in ("y", "n"), "Ungültige Betriebsart in der Installerdatei.")
            values[match[1]] = val == "y"
    return values


def roles(path):
    values = flags(path)
    queue = values.get("QUEUE_ONLY", False)
    result = {"fax": values.get("FAX_ENABLED", not queue), "kim": values.get("KIM_ENABLED", False),
              "telefoniebasis": values.get("PHONE_QUEUE_ENABLED", queue)}
    require(any(result.values()) and (not queue or (result["telefoniebasis"] and not result["fax"])),
            "Widersprüchliche Betriebsarten in der Installerdatei.")
    return {f for f, enabled in result.items() if enabled}


def active(status):
    return {f for f, on in status["funktionen"].items() if on} if status else set()


def record(features, version=VERSION):
    return {**METADATA, "version": version, "funktionen": {f: f in features for f in FEATURES.values()}}


def fon_attached():
    return any(p.exists() for p in (STATUS.with_name("kienzlefon.json"), AST / "extensions-kienzlefon.conf",
                                    ROOT / "etc/kienzlefon/kienzlefon.toml", AST / "pjsip-kienzlefon.conf"))


def check_components(features):
    if "fax" in features or "kim" in features:
        require((WEB / "kienzlefax.php").is_file(), "KienzleFax-Weboberfläche fehlt.")
    if "fax" in features:
        require((BIN / "kienzlefax-worker.py").is_file() and "[fax-out]" in text_file(AST / "extensions.conf"),
                "Faxworker oder Fax-Dialplan fehlt.")
    if "kim" in features:
        require((BIN / "kienzlekim.py").is_file() and (ROOT / "etc/kienzlekim/smtp.json").is_file()
                and (ROOT / "etc/kienzlekim/directory.json").is_file(), "KIM-Programm oder Konfiguration fehlt.")
    if "telefoniebasis" in features:
        phone = text_file(AST / "extensions-kfx-telefonie.conf")
        require("[praxis]" in text_file(AST / "queues-kfx.conf") and "[kfx-phone-queue]" in phone
                and "[kfx-phone-in]" in phone and "[transport-kfx-phone]" in text_file(AST / "pjsip-kfx-telefonie.conf")
                and "[kfx_external_capacity]" in phone + text_file(AST / "extensions.conf"),
                "Telefoniebasis, Kapazitätskontrolle oder Praxisqueue unvollständig.")


def installed():
    registered = json_file(STATUS) if STATUS.exists() or STATUS.is_symlink() else None
    local = RELEASE / "modul.json"
    if not ENV.exists():
        require(not registered and not local.exists() and not any(p.exists() for p in (
            BIN / "kienzlefax-worker.py", BIN / "kienzlekim.py", AST / "queues-kfx.conf",
            ROOT / "etc/kienzlekim/smtp.json", WEB / "kienzlefax.php")) and not ENV.is_symlink(),
            "KienzleFax-Spuren ohne Installerdatei. Bestand bitte prüfen.")
        return None
    require(ENV.is_file() and not ENV.is_symlink(), "Unsichere Installerdatei.")
    features = roles(ENV)
    check_components(features)
    versions = []
    if registered is not None:
        require(registered == record(features, registered.get("version")) and
                all(type(v) is bool for v in registered["funktionen"].values()),
                "Statusdatei und konfigurierter Funktionsumfang widersprechen sich.")
        versions.append(registered.get("version"))
    if local.exists():
        meta = json_file(local)
        require(meta.get("modul") == MODULE, "Unbekannter installierter Modulstand.")
        versions.append(meta.get("version"))
    if features & {"kim", "fax"}:
        version = web_version()
        if version:
            versions.append(version)
    if not versions:
        detected = legacy_version()
        if detected:
            versions.append(detected)
        for path in (LIB / "kienzlefax-install-modular.sh", LIB / MAIN):
            marker = re.search(r"^# Version: (\S+)$", text_file(path), re.M)
            if marker:
                versions.append(marker[1])
    require(versions and all(x == versions[0] for x in versions),
            "Installierte Version nicht eindeutig bestimmbar. Bitte den bisherigen Programmstand prüfen.")
    version_key(versions[0])
    return record(features, versions[0])


def web_version():
    php = text_file(WEB / "kienzlefax.php")
    match = re.search(r"""^\s*\$APP_VERSION\s*=\s*['"]([^'"]+)['"]""", php, re.M)
    if not match:
        match = re.search(r"^ \* Version: (\S+)$", php, re.M)
    # Ältere Weboberflächen verwendeten eine eigene Versionsreihe.
    if match and version_key(match[1]) >= version_key("3.5.2"):
        return match[1]
    return None


def target(role):
    require(role in ROLES, "Ungültiger --rollenplan. Erlaubt sind " + ", ".join(ROLES))
    return {FEATURES[item] for item in role.split("-")}


def request(args):
    if not args:
        return "menue", None
    if args == ["--kombi"]:
        return "menue", "fax-fon"
    if args[0] == "--rollenplan":
        args = ["--menue", *args]
    action = args[0].removeprefix("--")
    require(args[0].startswith("--") and action in ("installieren", "konfigurieren", "update", "pruefen", "status", "menue"),
            "Unbekannter Modulaufruf.")
    if len(args) == 1 and action not in ("installieren", "menue"):
        return action, None
    require(action in ("menue", "installieren", "konfigurieren") and len(args) == 3 and args[1] == "--rollenplan",
            "Aufruf prüfen. --installieren benötigt --rollenplan, --update hat keine weiteren Parameter.")
    role = "fax-kim-fon" if action == "menue" and args[2] == "fax-fon-kim" else args[2]
    target(role)
    return action, role


def check_request(action, role, before):
    path = os.environ.get("KIENZLE_PLAN")
    if path:
        require(Path(path).is_absolute(), "KIENZLE_PLAN muss absolut sein.")
        plan = json_file(Path(path))
        require(version_key(plan.get("installer")) >= version_key("1.13") and
                isinstance(plan.get("bestand"), dict) and isinstance(plan.get("schritte"), list)
                and isinstance(plan.get("registriert"), list), "Ungültiger Universalinstallerplan.")
        steps = [s for s in plan["schritte"] if isinstance(s, dict) and s.get("modul") == MODULE]
        require(len(steps) == 1 and steps[0].get("version") == VERSION and plan["bestand"].get(MODULE) == before,
                "Paketversion oder Bestand weicht vom bestätigten Plan ab.")
        step = steps[0]
        planned = step.get("aktion"), step.get("rollenplan")
        require(planned[0] in ("installieren", "konfigurieren", "update") and
                not set(step) - {"modul", "aktion", "version", "archiv", "sha256", "quelle", "rollenplan"},
                "Unerwartete Aktion oder Parameter im Plan.")
        require(action == "pruefen" or (action, role) == planned, "Aufruf weicht vom Plan ab.")
        action, role = planned
        require("rollenplan" not in step or role in ROLES, "Rollenplan fehlt oder ist ungültig.")
    if action == "installieren":
        require(not before, "KienzleFax ist bereits installiert. Konfiguration oder Update wählen.")
        target(role)
    elif action == "konfigurieren":
        require(before and before["version"] == VERSION, "Konfiguration benötigt die installierte Paketversion.")
        if role:
            require(active(before) <= target(role), "Ein Ergänzungsplan darf keine Funktion entfernen.")
    elif action == "update":
        require(before and role is None and version_key(before["version"]) < version_key(VERSION),
                "Update erfordert einen vorhandenen, älteren Stand und keinen Rollenplan.")
    if role and fon_attached():
        require("telefoniebasis" in target(role), "KienzleFon benötigt die Telefoniebasis mit Praxisqueue.")
    if action == "update" and fon_attached():
        require("telefoniebasis" in active(before), "KienzleFon-Anbindung ohne Telefoniebasis. Bestand prüfen.")
    return action, role


def service_active(unit):
    result = invoke("systemctl", "is-active", unit, codes=(0, 3, 4))
    require(result in ("active", "inactive", "failed", "activating", "reloading", "deactivating"),
            f"Dienstzustand von {unit} ist unklar.")
    require(result in ("active", "inactive"), f"{unit} ist im Übergang oder gestört.", 4)
    return result == "active"


def idle():
    result = invoke("asterisk", "-rx", "core show channels count")
    match = re.search(r"^\s*(\d+)\s+active channels?\b", result, re.M)
    require(match and int(match[1]) == 0,
            "Asterisk hat belegte Kanäle oder der Kanalstatus ist unklar. Später erneut versuchen.", 4)


def check_phone(features, *, channels=False, verify_fax=False):
    if not features & {"telefoniebasis", "fax"}:
        return
    if channels:
        idle()
    if "fax" in features:
        response = invoke("asterisk", "-rx", "dialplan show fax-out")
        require("fax-out" in response and "There is no" not in response,
                "Asterisk hat den Fax-Dialplan nicht geladen.")
        if verify_fax and "; BEGIN KFX Faxziel" in text_file(FAX_PLAN):
            fax = section(FAX_PLAN.read_text(), "fax-out")
            expected = re.findall(r"Set\(NORM=[^)]+\)|Dial\(PJSIP/\$\{NORM\}@[^,]+,", fax)
            require(len(expected) == 2 and all(value in response for value in expected),
                    "Asterisk hat die Faxwahlregel nicht vollständig geladen.")
    if "telefoniebasis" in features:
        require(re.search(r"^praxis has ", invoke("asterisk", "-rx", "queue show praxis"), re.M),
                "Asterisk hat die Queue praxis nicht geladen.")


def services(features):
    result = []
    if "fax" in features:
        result.extend(["kienzlefax-worker", "scan-ocr", "scan-ocr-fax"])
    if "kim" in features:
        result.append("kienzlekim")
    return result


def prerequisites(features, update):
    require(sys.platform.startswith("linux") and (ROOT / "etc/debian_version").exists(),
            "KienzleFax benötigt ein Debian-System mit systemd.")
    require(sys.version_info >= (3, 9) and shutil.which("systemctl") and shutil.which("apt-get"),
            "Python ab 3.9, systemd und APT werden benötigt.")
    if features & {"fax", "kim"}:
        require(shutil.which("php"), "PHP CLI fehlt.")
        invoke("php", "-r", 'exit(PHP_VERSION_ID >= 80000 && extension_loaded("pdo_sqlite") ? 0 : 1);')
    if update:
        for unit in services(features):
            service_active(unit)
        if "kim" in features:
            invoke("python3", "-IB", "-c", "import ldap3, reportlab, importlib.util as u; "
                   "assert u.find_spec('pypdf') or u.find_spec('PyPDF2')")
            db = ROOT / "var/lib/kienzlekim/kim.sqlite"
            with contextlib.closing(sqlite3.connect(db.as_uri() + "?mode=ro&immutable=1", uri=True)) as conn:
                require(not conn.execute("SELECT 1 FROM deliveries WHERE state='sending' LIMIT 1").fetchone(),
                        "KIM-Versand läuft. Später erneut versuchen.", 4)
    check_phone(features, channels=update)


def runtime_files(contents, features):
    """Diese Nutzdateien stammen aus denselben Heredocs wie bei der Ersteinrichtung."""
    result = {}
    if features & {"fax", "kim"}:
        for name in ("kienzlefax.php", "faxton.mp3"):
            result[WEB / name] = contents[name]
    if "kim" in features:
        result[BIN / "kienzlekim.py"] = contents["installer-modular/kienzlekim.py"]
    if "fax" in features:
        for source, delimiter, destination in (
            ("worker", "PY", BIN / "kienzlefax-worker.py"),
            ("agi", "PY", ROOT / "var/lib/asterisk/agi-bin/kfx_update_status.agi"),
            ("pdf_with_header", "EOF", BIN / "pdf_with_header.sh"),
            ("scan_ocr", "PY", BIN / "embed-json-in-pdf.py"),
            ("scan_ocr", "WATCH", BIN / "scan-ocr-watch.sh"),
        ):
            script = contents[f"installer-modular/{source}.sh"].decode()
            match = re.search(r"<<" + "'" + delimiter + r"'\n(.*?)^" + delimiter + "$", script, re.M | re.S)
            require(match and match[1].startswith("#!"), f"Programmteil für {destination.name} fehlt.")
            result[destination] = match[1].encode()
            syntax(destination.name, result[destination])
    return result


def sync_dir(path):
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def atomic(path, data, mode=0o600, attributes=None, *, changed=False):
    path.parent.mkdir(parents=True, exist_ok=True)
    require(not path.is_symlink() and path.parent.resolve() == path.parent, f"Verlinktes Systemziel: {path}")
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as handle:
        tmp = Path(handle.name)
        try:
            handle.write(data)
            handle.flush()
            if attributes:
                old = attributes.stat()
                os.fchown(handle.fileno(), old.st_uid, old.st_gid)
                shutil.copystat(attributes, tmp)
                if changed:
                    os.utime(tmp)
            else:
                os.fchmod(handle.fileno(), mode)
            os.fsync(handle.fileno())
            os.replace(tmp, path)
            sync_dir(path.parent)
        finally:
            tmp.unlink(missing_ok=True)


def save(path, value):
    atomic(path, (json.dumps(value, sort_keys=True) + "\n").encode())


def check_status_dir():
    for path in (STATUS.parent, STATE):
        if path.exists():
            require(path.is_dir() and path.resolve() == path and path.stat().st_uid == 0
                    and not path.stat().st_mode & 0o022, f"Unsicheres Verwaltungsverzeichnis: {path}")
    if STATUS.exists():
        require(STATUS.stat().st_uid == 0 and not STATUS.stat().st_mode & 0o022,
                "Statusdatei ist nicht administrativ geschützt.")


def program_files(contents, features):
    programs = {RELEASE / name: data for name, data in contents.items()}
    programs.update(local_modules(contents))
    for name, data in contents.items():
        path = LIB / "cache" / Path(name).name
        if name.startswith("installer-modular/") and name.endswith((".sh", ".py")) and path.is_file():
            programs[path] = data
    programs.update(runtime_files(contents, features))
    return programs


def snapshot(files, states, before):
    # Erst das vollständig geschriebene Journal macht die Sicherung aktiv.
    with tempfile.TemporaryDirectory(dir=STATE) as folder:
        work = Path(folder)
        entries = []
        for path in files:
            require(path == path.resolve() and (not path.exists() or path.is_file()),
                    f"Kein reguläres Updateziel: {path}")
            entry = {"path": str(path), "existed": path.exists()}
            if path.exists():
                data = path.read_bytes()
                atomic(work / str(len(entries)), data, attributes=path)
                entry["sha256"] = hashlib.sha256(data).hexdigest()
            entries.append(entry)
        save(work / "journal.json", {"files": entries, "services": states, "before": before})
        os.rename(work, PENDING)
        sync_dir(STATE)


def commit():
    completed = STATE / "erledigt"
    if completed.exists():
        shutil.rmtree(completed)
    os.rename(PENDING, completed)
    sync_dir(STATE)
    shutil.rmtree(completed, ignore_errors=True)


def stop_running(states):
    for unit, running in states.items():
        if running:
            invoke("systemctl", "stop", unit, timeout=120)


def restart(states):
    for unit, running in states.items():
        if running:
            invoke("systemctl", "start", unit, timeout=120)
    if any(states.values()):
        time.sleep(2)
    for unit, running in states.items():
        require(service_active(unit) == running, f"Dienstzustand von {unit} weicht ab.")


def restore():
    checking_channels = False
    try:
        info = json_file(PENDING / "journal.json")
        states = info["services"]
        features = active(info["before"])
        require(set(states) == set(services(features)), "Sicherungsjournal ist unvollständig.")
        for i, entry in enumerate(info["files"]):
            if entry["existed"]:
                data = (PENDING / str(i)).read_bytes()
                require(hashlib.sha256(data).hexdigest() == entry["sha256"], "Sicherung beschädigt.")
        if features & {"fax", "telefoniebasis"}:
            checking_channels = True
            idle()
            checking_channels = False
        stop_running(states)
        for i, entry in enumerate(info["files"]):
            path = Path(entry["path"])
            if entry["existed"]:
                copy = PENDING / str(i)
                atomic(path, copy.read_bytes(), attributes=copy)
            else:
                path.unlink(missing_ok=True)
        changed = {Path(entry["path"]) for entry in info["files"]} & {FAX_PLAN, PHONE_PLAN, FON_PLAN}
        if changed:
            reload_numbers(changed, False)
        restart(states)
        require(installed() == info["before"], "Alter Versionsstand konnte nicht bestätigt werden.")
        check_phone(features)
        commit()
    except Exception as exc:
        if checking_channels and isinstance(exc, Problem) and exc.code == 4:
            raise
        raise Problem(f"Wiederherstellung unvollständig. {PENDING} prüfen. Manueller Eingriff erforderlich.", 6) from exc
    raise Problem("Vorheriger Programmstand und Dienstzustände wiederhergestellt.", 5)


def check_targets(contents, features):
    paths = runtime_files(contents, features)
    for path in paths:
        require(path.is_file() and path.resolve() == path, f"Bestandsdatei fehlt oder ist verlinkt: {path}")


@contextlib.contextmanager
def phone_lock():
    with ENV.open("rb") as source:
        try:
            fcntl.flock(source, fcntl.LOCK_NB | fcntl.LOCK_EX)
        except BlockingIOError as exc:
            raise Problem("Die Anschlusskonfiguration wird gerade bearbeitet.", 4) from exc
        yield


def update_targets(contents):
    with tempfile.TemporaryDirectory() as name:
        originals = number_files()
        env, features = settings(ENV), roles(ENV)
        rules = {}
        if "telefoniebasis" in features:
            rules = target_changes(Path(name).resolve(), originals, env,
                                   contents["installer-modular/telefonie-queue.sh"].decode())
        if "fax" in features:
            require(FAX_PLAN in originals, "Fax-Rufplan fehlt.")
            plan = fax_targets(originals[FAX_PLAN].decode(), contents["installer-modular/extensions.sh"].decode(), env)
            if plan.encode() != originals[FAX_PLAN]:
                rules[FAX_PLAN] = plan.encode()
        require(number_files() == originals, "Die Anschlusskonfiguration hat sich zwischenzeitlich geändert.")
        return originals, rules


def update(contents, before):
    features = active(before)
    programs = program_files(contents, features)
    rules = {}
    if features & {"fax", "telefoniebasis"}:
        originals, rules = update_targets(contents)
        programs.update(rules)
    states = {name: service_active(name) for name in services(features)}
    require(installed() == before, "Bestand hat sich vor dem Update geändert.")
    check_request("update", None, before)
    check_phone(features, channels=True)
    snapshot([*programs, STATUS], states, before)
    try:
        stop_running(states)
        if features & {"fax", "telefoniebasis"}:
            try:
                idle()
            except Problem:
                # Seit der ersten Prüfung kann ein Anruf eingegangen sein.
                # Die Programme sind noch unverändert, nur die Dienste anlaufen lassen.
                restart(states)
                commit()
                raise
        if rules:
            require(number_files() == originals, "Anschlusskonfiguration während der Aktualisierung geändert.")
        for path, data in programs.items():
            mode = 0o755 if path.parent == LIB / "modules" else 0o644
            atomic(path, data, mode, path if path.exists() else None, changed=True)
        for path, data in programs.items():
            require(path.read_bytes() == data, f"Installierte Datei weicht ab: {path.name}")
        if rules:
            idle()
            reload_numbers(rules, False)
            print("[OK] SIP-Zielformate abgeglichen und Rufplan geprüft.")
        restart(states)
        check_components(features)
        check_phone(features)
        save(STATUS, record(features))
        require(installed() == record(features), "Zielversion nicht nachweisbar.")
        commit()
    except (Exception, KeyboardInterrupt) as exc:
        if not PENDING.exists():
            raise
        print(f"Aktivierung abgebrochen ({exc}).", file=sys.stderr)
        restore()


def confirm_shutdown(old, new):
    effects = {
        "fax": "Faxversand und Faxannahme entfallen. Die Faxdrucker stehen im Webdialog nicht mehr bereit.",
        "kim": "KIM-Versand und KIM-Drucker entfallen. Wartende KIM-Nachrichten werden nicht mehr gesendet.",
        "telefoniebasis": "Die Praxisqueue und die lokalen Nebenstellen entfallen. Anrufe erreichen diese Telefone nicht mehr.",
    }
    for key in sorted(old - new):
        extra = " Asterisk wird angehalten und beim Boot nicht mehr gestartet." if (
            new == {"kim"} and key in ("fax", "telefoniebasis")) else ""
        answer = input(effects[key] + extra + " Wirklich abschalten? [j/N] ")
        require(answer.strip().lower() in ("ja", "j", "y", "yes"), "Umstellung abgebrochen.", 2)


def phase(main, stage, work, mode, role):
    command = 'source "$1"; shift; kfx_phase "$@"'
    result = subprocess.run(["bash", "-c", command, "kienzlefax", main, stage, work, mode,
                             *(["--rollenplan", role] if role else [])],
                            env={**os.environ, "KFX_INTERFACE": str(Path(__file__).resolve())})
    if result.returncode:
        code = 2 if result.returncode in (-2, 130) else result.returncode
        raise Problem("Einrichtung abgebrochen.", code if 1 <= code <= 6 else 1)


# Die Fachdialoge bearbeiten nur die private Kopie der Optionen. Keine Werte
# als Shell-Code auswerten, kein Passwort in argv, Vorschau oder Protokoll.
def read_line():
    # Bash liest zwischendurch seine Providerdialoge vom gleichen stdin.
    # Kein Vorlesen weiterer Antworten aus einer Pipe.
    line = bytearray()
    while True:
        char = os.read(0, 1)
        if not char:
            raise EOFError
        if char == b"\n":
            return line.decode()
        line.extend(char)


def ask(label, default="", options=None):
    while True:
        print(label + (f" [{default}]" if default else "") + " ", end="", flush=True)
        answer = read_line().strip().lower() or default
        if options is None or answer in tuple(options):
            return answer
        print("Bitte eine der angezeigten Möglichkeiten wählen.")


def yes(label, default="n"):
    return ask(label + " (j/n)", default, ("j", "ja", "y", "yes", "n", "nein", "no")) in ("j", "ja", "y", "yes")


def settings(path):
    result = {}
    for row in path.read_text().splitlines():
        match = re.fullmatch(r"(?:export\s+)?(KFX_[A-Z0-9_]+|PJSIP_[A-Z_]+|FAX_DID)=(.*)", row)
        if not match:
            continue
        key, value = match.groups()
        if value.startswith('"') and value.endswith('"'):
            value = re.sub(r'\\(["\\$`])', r'\1', value[1:-1])
        elif value.startswith("'") and value.endswith("'"):
            value = value[1:-1]
        result[key] = value
    return result


def revise(path, changes, remove=()):
    keys = set(remove) | changes.keys()
    rows = [row for row in path.read_text().splitlines()
            if row.removeprefix("export ").partition("=")[0] not in keys]
    for key, value in changes.items():
        value = str(value)
        require(re.fullmatch(r"KFX_[A-Z0-9_]+", key) and not any(c in value for c in "\n\r\0"),
                "Ungültiges Feld in den Rufnummerndaten.")
        if not re.fullmatch(r"[0-9]+|[yn]", value) or key.endswith("PASSWORD"):
            value = '"' + re.sub(r'(["\\$`])', r'\\\1', value) + '"'
        rows.append(f"{key}={value}")
    data = ("\n".join(rows) + "\n").encode()
    syntax("options.sh", data)
    atomic(path, data)


def provider(work, prefix, label):
    path = work / "options"
    result = subprocess.run(["bash", work / "00-base.sh", "", "n", "", "", "n", path,
                             "edit-provider", prefix, label])
    require(result.returncode == 0, "Eingabe abgebrochen.", 2)
    line = path.with_suffix(".line")
    values = settings(line)
    line.unlink()
    return {k[4:]: v for k, v in values.items()}


def fax_lines(env):
    count = env.get("KFX_FAX_LINE_COUNT", "1")
    require(re.fullmatch(r"[1-9][0-9]?|100", count), "Ungültige Anzahl Faxleitungen.")
    lines = []
    for i in range(1, int(count) + 1):
        fax = f"KFX_FAX_{i}_"
        prefix = "KFX_" if i == 1 else fax
        line = {k[len(prefix):]: v for k, v in env.items()
                if k.startswith(prefix) and k[len(prefix):] in PROVIDER_FIELDS}
        line.update(DID=env.get("KFX_FAX_DID" if i == 1 else fax+"DID", ""),
                    RECEIVE=env.get(fax+"RECEIVE", "y"), SEND=env.get(fax+"SEND", "y"))
        lines.append(line)
    return lines


PROVIDER_FIELDS = ("PROVIDER", "PROVIDER_LABEL", "SIP_NUMBER", "SIP_USER", "SIP_PASSWORD",
                   "SIP_DOMAIN", "SIP_OUTBOUND_PROXY", "SIP_IDENTIFY_MATCH", "SIP_EXPIRATION",
                   "PJSIP_CLIENT_URI", "PJSIP_FROM_USER")


def number_key(value):
    value = value.lstrip("+")
    if value.startswith("0049"):
        return value[2:]
    if value.startswith("0") and not value.startswith("00"):
        return "49" + value[1:]
    return value


def check_numbers(env):
    used = {}
    accounts = {}

    def reserve(number, label):
        require(re.fullmatch(r"[0-9]{1,32}", number), f"Ungültige Rufnummer für {label}.")
        key = number_key(number)
        other = used.setdefault(key, label)
        require(other == label, f"Rufnummer für {label} ist bereits für {other} belegt.")

    def account(line, label):
        domain = line.get("SIP_DOMAIN", "").lower()
        user = line.get("SIP_USER")
        if not domain or not user or line.get("PROVIDER") == "manual":
            return
        if line.get("PROVIDER") == "telekom":
            user = "+" + number_key(line["SIP_NUMBER"])
        key = line.get("PJSIP_CLIENT_URI") or f"sip:{user}@{domain}"
        other = accounts.setdefault(key, label)
        require(other == label, f"SIP-Anmeldung für {label} bereits für {other} eingerichtet.")

    if env.get("KFX_PHONE_QUEUE_ENABLED") == "y":
        reserve(env.get("KFX_PHONE_IN_SIP_NUMBER", ""), "Telefonie")
        account({k.removeprefix("KFX_PHONE_IN_"): v for k, v in env.items() if k.startswith("KFX_PHONE_IN_")},
                "Telefonie")
        if env.get("KFX_PHONE_SEPARATE_OUTBOUND") == "y":
            reserve(env.get("KFX_PHONE_OUT_SIP_NUMBER", ""), "separaten Ausgang")
            account({k.removeprefix("KFX_PHONE_OUT_"): v for k, v in env.items() if k.startswith("KFX_PHONE_OUT_")},
                    "separaten Ausgang")
        if env.get("KFX_SIPGATE_OVERFLOW_ENABLED") == "y":
            reserve(env.get("KFX_SIPGATE_OVERFLOW_DID", ""), "Sipgate-Überlauf")
        for file in ("extensions.conf", "extensions-kfx-telefonie.conf"):
            text = text_file(AST / file)
            for block in re.findall(r"(?ms)^; kienzlefon direct did routes begin\n(.*?)^; kienzlefon direct did routes end", text):
                for did in re.findall(r"(?m)^exten => [ +]*([0-9]+),", block):
                    reserve(did, "KienzleFon-Direktwahl")
    if env.get("KFX_FAX_ENABLED", "n" if env.get("KFX_QUEUE_ONLY") == "y" else "y") == "y":
        lines = fax_lines(env)
        for i, line in enumerate(lines, 1):
            reserve(line["DID"], f"Fax {i}")
            reserve(line.get("SIP_NUMBER", ""), f"Fax {i}")
            account(line, f"Fax {i}")
            require(line["SEND"] in ("y", "n") and line["RECEIVE"] in ("y", "n"),
                    "Ungültige Faxrichtung.")
            require(len(lines) == 1 or line.get("PROVIDER") != "manual",
                    "Manuelle Faxtrunks können nicht automatisch erweitert werden.")
        default = env.get("KFX_FAX_DEFAULT", "1")
        require(default in {str(i) for i, line in enumerate(lines, 1) if line["SEND"] == "y"},
                "Bitte einen zum Versand freigegebenen Standardabsender auswählen.")


def describe_fax(lines, default):
    print("\nFaxnummern                     Provider          Empfang   Versand")
    for i, row in enumerate(lines, 1):
        send = "Standard" if default == i and row["SEND"] == "y" else ("Ja" if row["SEND"] == "y" else "Nein")
        receive = "Ja" if row["RECEIVE"] == "y" else "Nein"
        print(f" {i:3}  {row['DID']:<24} {row.get('PROVIDER', '-'):<17} {receive:<9} {send}")


def edit_fax(work):
    path = work / "options"
    while True:
        env = settings(path)
        lines = fax_lines(env)
        default = int(env.get("KFX_FAX_DEFAULT", "1"))
        describe_fax(lines, default)
        print("  H Hinzufügen   B Bearbeiten   E Entfernen   S Standardabsender   W Weiter   0 Abbrechen")
        action = ask("Auswahl", "w", "hbesw0")
        if action == "0":
            raise Problem("Änderungen verworfen.", 2)
        if action == "w":
            try:
                check_numbers(env)
            except Problem as error:
                print(error)
                continue
            return
        if action == "h":
            if len(lines) >= 100:
                print("Maximal 100 Faxnummern.")
                continue
            index = len(lines)+1
        else:
            index = int(ask("Leitung Nr.", "", [str(n) for n in range(1, len(lines)+1)]))
        if action == "s":
            default = index
        elif action == "e":
            if len(lines) == 1:
                print("Die letzte Faxnummer bleibt für die Faxfunktion erforderlich.")
                continue
            if not yes(f"Faxnummer {lines[index-1]['DID']} entfernen?"):
                continue
            lines.pop(index-1)
            if default == index:
                default = next((i for i, row in enumerate(lines, 1) if row["SEND"] == "y"), 0)
            elif default > index:
                default -= 1
        else:
            previous = lines[index-1] if action == "b" else {}
            row = previous.copy()
            if not previous or yes("SIP-Zugang, Rufnummer oder Provider ändern?", "j"):
                row.update(provider(work, "KFX" if index == 1 else f"KFX_FAX_{index}", f"Faxleitung {index}"))
            suggested = previous.get("DID") if previous.get("SIP_NUMBER") == row["SIP_NUMBER"] else row["SIP_NUMBER"]
            while True:
                did = ask("Fax-Eingangsnummer (DID)", suggested).lstrip("+")
                if re.fullmatch(r"[0-9]{1,32}", did):
                    break
                print("Bitte nur die Rufnummer eingeben.")
            row.update(DID=did, RECEIVE="y" if yes("Empfangen?", previous.get("RECEIVE", "y")) else "n",
                       SEND="y" if yes("Zum Versand freigeben?", previous.get("SEND", "y")) else "n")
            if action == "h":
                lines.append(row)
            else:
                lines[index-1] = row
            if default == index and row["SEND"] == "n":
                available = [str(n) for n, other in enumerate(lines, 1) if other["SEND"] == "y"]
                if not available:
                    print("Mindestens eine Leitung muss senden können. Zuerst eine weitere Leitung freigeben.")
                    continue
                default = int(ask("Neuer Standardabsender Nr.", available[0], available))
        updates = {"KFX_FAX_DEFAULT": str(default), "KFX_FAX_LINE_COUNT": str(len(lines))}
        for i, line in enumerate(lines, 1):
            prefix = f"KFX_FAX_{i}_"
            for field, value in line.items():
                key = prefix + field
                if i == 1 and field not in ("SEND", "RECEIVE"):
                    key = "KFX_FAX_DID" if field == "DID" else "KFX_" + field
                updates[key] = value
        try:
            check_numbers({**env, **updates})
        except Problem as error:
            print(error)
            continue
        remove = [k for k in env if re.fullmatch(r"KFX_FAX_[0-9]+_[A-Z_]+", k)]
        if lines[0].get("SIP_NUMBER") != env.get("KFX_SIP_NUMBER"):
            remove.append("KFX_CALLERID_NUM")
        if any(env.get(k) != v for k, v in updates.items() if not k.startswith("KFX_FAX_")):
            remove += ["PJSIP_USER", "PJSIP_PASS", "PJSIP_CLIENT_URI", "PJSIP_EXPIRATION",
                       "PJSIP_IDENTIFY_MATCH", "PJSIP_OUTBOUND_PROXY"]
        if env.get("KFX_FAX_DID") != lines[0]["DID"]:
            remove.append("FAX_DID")
        revise(path, updates, remove)


def phone_trunk(env, role):
    prefix = f"KFX_PHONE_{role}_"
    return {k: env[prefix+k] for k in PROVIDER_FIELDS if prefix+k in env}


PROVIDER_FORMAT = {"telekom": "e164_plus", "voip2gsm": "national"}
TARGET_FORMATS = {"auto": "Provider-Vorgabe", "e164_plus": "+49…", "national": "0…", "digits": "49…"}


def phone_roles(env):
    return ("IN", "OUT") if env.get("KFX_PHONE_SEPARATE_OUTBOUND") == "y" else ("IN",)


def phone_endpoint(role):
    return f"kfx-phone-{role.lower()}-endpoint"


def format_key(role):
    return f"KFX_PHONE_{role}_SIP_TARGET_FORMAT"


def target_format(env, role):
    value = env.get(format_key(role), "auto")
    require(value in TARGET_FORMATS, "Ungültiges SIP-Zielformat.")
    if value == "auto":
        return PROVIDER_FORMAT.get(env.get(f"KFX_PHONE_{role}_PROVIDER"))
    return value


def outgoing(env):
    role = "OUT" if env.get("KFX_PHONE_SEPARATE_OUTBOUND") == "y" else "IN"
    return phone_endpoint(role), env[f"KFX_PHONE_{role}_SIP_NUMBER"]


def fax_targets(text, template, env):
    """Nur die deutsche Zielwahl des aktiven Faxabsenders abgleichen."""
    sender = env.get("KFX_FAX_DEFAULT", "1")
    lines = fax_lines(env)
    require(sender in {str(i) for i, line in enumerate(lines, 1) if line["SEND"] == "y"},
            "Ungültiger Standardabsender für die Faxwahl.")
    provider = lines[int(sender)-1].get("PROVIDER")
    fmt = PROVIDER_FORMAT.get(provider, "national")
    if fmt == "national" and "; BEGIN KFX Faxziel" not in text:
        return text
    local = section(text, "fax-out")
    pattern = re.compile(r"(?ms)^; BEGIN KFX Faxziel\n.*?^; END KFX Faxziel\n")
    blocks = pattern.findall(template)
    require(len(blocks) == 1, "Bitte extensions.sh für die Faxwahlregeln aktualisieren.")
    block = blocks[0]
    result = local.replace(block, "", 1)
    require("; BEGIN KFX Faxziel" not in result and "; END KFX Faxziel" not in result,
            "Faxwahlregel in [fax-out] wurde verändert oder ist mehrfach vorhanden.")
    endpoint = env.get("KFX_PJSIP_ENDPOINT") or "kfx-provider-endpoint"
    if sender != "1":
        endpoint = f"kfx-fax-{sender}-endpoint"
    dial = "Dial(PJSIP/${NORM}@"+endpoint+",60,gU(kfx_sendfax^"
    formats = {"national": "0${EXTEN:2}", "e164_plus": "+${EXTEN}"}
    current = re.findall(r"(?m)^exten => _49X\.,1,NoOp\(FAX OUT normalize 49\.\.\. -> (\w+) \|", result)
    require(len(current) == 1 and current[0] in formats and result.count(dial) == 1 and
            result.count("Set(NORM=") == 1 and f" same => n,Set(NORM={formats[current[0]]})\n" in result,
            "Faxausgang weicht von der installierten Wahlregel ab. Bitte [fax-out] prüfen.")
    if fmt != "national":
        require(not re.search(r"(?m)^\s*exten\s*=>\s*_(?:\+49|0049|0\[1-9\])", result),
                "Eigene Faxwahlregel vorhanden. Bitte [fax-out] prüfen.")
        result = result.replace("\n", "\n"+block, 1)
    old = current[0]
    result = result.replace("normalize 49... -> "+old, "normalize 49... -> "+fmt, 1)
    result = result.replace(f"Set(NORM={formats[old]})", f"Set(NORM={formats[fmt]})", 1)
    return text.replace(local, result, 1)


def local_targets(text, template, env):
    """Nur die markierten Wahlregeln des eigenen Asterisk-Ausgangs ersetzen."""
    fmt = target_format(env, phone_roles(env)[-1])
    start = "[kfx-phone-local]\n"
    local = section(text, "kfx-phone-local")
    endpoint = outgoing(env)[0]
    dial = " same => n,Dial(PJSIP/${EXTEN}@"+endpoint+",120)\n"
    result = local
    for label, enable, anchor in (("voip2gsm", fmt == "national", start),
                                  ("KFX plus", fmt in ("digits", "e164_plus"), start),
                                  ("KFX Zielformat", fmt in ("digits", "e164_plus"), dial)):
        pattern = re.compile(r"(?ms)^; BEGIN "+label+r"\n.*?^; END "+label+r"\n")
        blocks = pattern.findall(template)
        require(len(blocks) == 1, "Bitte telefonie-queue.sh für Wahlregeln aktualisieren.")
        block = blocks[0].replace("__KFX_PHONE_OUT_ENDPOINT__", endpoint).replace(
            "__KFX_TARGET_PREFIX__", "+" if fmt == "e164_plus" else "")
        result, count = pattern.subn(lambda _: block if enable else "", result)
        require(count <= 1, "Wahlregel mehrfach vorhanden.")
        if enable and not count:
            require(result.count(anchor) == 1, "Telefonie-Ausgang nicht eindeutig.")
            result = result.replace(anchor, start+block if anchor == start else block+dial, 1)
    if fmt or result != local:
        require(result.count(dial) == 1, "Ausgangsleitung im Rufplan stimmt nicht mit der Konfiguration überein.")
    return text.replace(local, result, 1)


def edit_formats(work, env):
    roles = phone_roles(env)
    formats = {}
    if FON_CONFIG.is_file():
        formats = fon_data(FON_CONFIG.read_text()).get("wahlregeln", {}).get("sip_zielformate", {})
    print("SIP-Zielformat für deutsche Telefonziele. Fax und Absenderrufnummer bleiben unverändert.")
    for role, name in zip(roles, ("H  Hauptleitung", "A  Separate Ausgangsleitung")):
        key = registered_endpoint(role)
        provider_name = env[f"KFX_PHONE_{role}_PROVIDER"]
        value = formats.get(key, target_format(env, role))
        print(f"  {name} ({provider_name})  {TARGET_FORMATS.get(value, 'unverändert')}")
    choice = ask("Leitung (0 abbrechen)", "h", "ha0" if len(roles) == 2 else "h0")
    require(choice != "0", "Abgebrochen.", 2)
    role = "IN" if choice == "h" else "OUT"
    print("  Enter  Bestehendes Format beibehalten und Rufplan abgleichen")
    for i, (name, label) in enumerate(TARGET_FORMATS.items(), 1):
        print(f"  {i}  {label} ({name})")
    option = ask("Zielformat (0 abbrechen)", "", ("", "0", "1", "2", "3", "4"))
    require(option != "0", "Abgebrochen.", 2)
    if option:
        value = tuple(TARGET_FORMATS)[int(option)-1]
        revise(work / "options", {format_key(role): value})
        (work / ("format-"+role)).touch()


def edit_phone(work):
    path = work / "options"
    env = settings(path)
    separate = env.get("KFX_PHONE_SEPARATE_OUTBOUND") == "y"
    print("Telefonie-Anschlüsse konfigurieren")
    print("  H  Hauptnummer und SIP-Zugang ändern", env["KFX_PHONE_IN_SIP_NUMBER"])
    if separate:
        print("  A  Separate Ausgangsleitung ändern", env["KFX_PHONE_OUT_SIP_NUMBER"])
        print("  E  Ausgangsleitung entfernen und wieder die Hauptnummer verwenden")
    else:
        print("  A  Separate Ausgangsleitung einrichten")
    print("  W  Wahlregeln und SIP-Zielformate")
    print("  0  Abbrechen")
    choice = ask("Auswahl", "h", "haew0" if separate else "haw0")
    require(choice != "0", "Abgebrochen.", 2)
    if choice == "w":
        edit_formats(work, env)
        return "w"
    if choice == "h":
        require(env.get("KFX_PHONE_IN_PROVIDER") != "manual", "Manuellen Telefonietrunk separat verwalten.")
        if separate:
            print("Die separate Ausgangsleitung bleibt unverändert.")
    elif separate:
        require(env.get("KFX_PHONE_OUT_PROVIDER") != "manual", "Manuellen Ausgangstrunk separat verwalten.")
    while True:
        if choice == "h":
            line = provider(work, "KFX_PHONE_IN", "die Telefonie-Hauptnummer")
            roles_to_write = ("IN",) if separate else ("IN", "OUT")
        elif choice == "a":
            line = provider(work, "KFX_PHONE_OUT" if separate else "NEW", "die separate Ausgangsleitung")
            roles_to_write = ("OUT",)
        else:
            require(yes("Separate Ausgangsleitung entfernen und über die Hauptnummer telefonieren?"),
                    "Ausgangsleitung beibehalten.", 2)
            line = phone_trunk(env, "IN")
            roles_to_write = ("OUT",)
        updates = {f"KFX_PHONE_{role}_{k}": line.get(k, "") for role in roles_to_write for k in PROVIDER_FIELDS}
        if choice != "h":
            updates["KFX_PHONE_SEPARATE_OUTBOUND"] = "y" if choice == "a" else "n"
            updates["KFX_PHONE_OUT_COUNTS_PROVIDER_LIMIT"] = "y"
        try:
            check_numbers({**env, **updates})
        except Problem as error:
            if choice == "e":
                raise
            print(error)
            continue
        if choice == "a" and not yes("Ausgehende Gespräche zur Haupt-Kanalgrenze zählen?",
                                     env.get("KFX_PHONE_OUT_COUNTS_PROVIDER_LIMIT", "y")):
            print("Ohne Anrechnung kann die Kanalgrenze des Providers überschritten werden.")
            require(yes("Ausgangsleitung wirklich von der Grenze ausnehmen?"), "Abgebrochen.", 2)
            updates["KFX_PHONE_OUT_COUNTS_PROVIDER_LIMIT"] = "n"
        revise(path, updates, [format_key("OUT")] if choice == "e" else [])
        return


def edit_queue(path):
    env = settings(path)
    print("Praxiswarteschlange · Geräte, Prioritäten und Rufwege bleiben erhalten.")
    value = ask("Maximale Zahl wartender Anrufer (1–100)", env.get("KFX_QUEUE_MAX_WAITING", "5"),
                [str(n) for n in range(1, 101)])
    if value != "5":
        print("Zu hohe Werte können die Stabilität beeinträchtigen.")
        require(yes("Abweichende Warteschlangengröße übernehmen?"), "Abgebrochen.", 2)
    revise(path, {"KFX_QUEUE_MAX_WAITING": value})


# Zugriffsschutz für die bisherigen Gastordner und die gemeinsame Weboberfläche.
SMB = ROOT / "etc/samba/smb.conf"
WEB_AUTH = ROOT / "etc/kienzlefax-webzugang.json"
ACCESS_BACKUP = STATE / "zugriff"
ACCESS_KEYS = ("KFX_SMB_PROTECTED", "KFX_WEB_PROTECTED", "KFX_ACCESS_USER", "KFX_ACCESS_PASSWORD")
SHARE_MARK = "; KienzleFax SMB-Zugang"
DATA_SHARE = re.compile(r"(?:pdf-zu-(?:fax|kim)[0-9]*|sendefehler-(?:eingang|berichte)|fax-eingang|hierhin-scannen-fuer-ocr|scan-eingang)")
SMB_OWNER = "KienzleFax-SMB"


def username_ok(user):
    return bool(re.fullmatch(r"[a-z][a-z0-9_-]{0,30}", user)) and user not in {
        "root", "admin", "nobody", "guest", "www-data", "scanocr", "kienzlekim", "asterisk", "daemon"}


def validate_access(env):
    for k in ACCESS_KEYS[:2]:
        require(env.get(k, "n") in ("y", "n"), "Ungültige Einstellung für den Zugriffsschutz.")
    if any(env.get(k) == "y" for k in ACCESS_KEYS[:2]):
        require(username_ok(env.get("KFX_ACCESS_USER", "")), "Ungültiger Benutzername für den Zugriffsschutz.")
        password = env.get("KFX_ACCESS_PASSWORD", "")
        require(password and password == password.strip() and len(password.encode()) <= 72 and
                password.isprintable(), "Passwort muss 1 bis 72 Byte lang sein, ohne Rand- oder Steuerzeichen.")


def read_access_password():
    import getpass
    import warnings
    def read(label):
        if not sys.stdin.isatty():
            return read_line()
        with warnings.catch_warnings():
            warnings.simplefilter("error", getpass.GetPassWarning)
            try:
                return getpass.getpass(label + " ")
            except getpass.GetPassWarning:
                raise Problem("Verdeckte Passworteingabe nicht möglich.", 2)
    while True:
        password = read("Neues Passwort")
        if password != read("Passwort wiederholen"):
            print("Passwörter stimmen nicht überein.")
        elif password and password.isprintable() and password.strip() == password and len(password.encode()) <= 72:
            return password
        else:
            print("Bitte 1 bis 72 Byte ohne Rand- oder Steuerzeichen eingeben.")


def edit_access(path):
    env = settings(path)
    print("Zugriffsschutz für SMB und Weboberfläche")
    print("Separat geschützte Ordner, Admin-Konto und Drucker bleiben unverändert.")
    smb = yes("Bisherige SMB-Gastordner mit Passwort schützen?", env.get("KFX_SMB_PROTECTED", "n"))
    web = yes("Weboberfläche über HTTPS mit Passwort schützen?", env.get("KFX_WEB_PROTECTED", "n"))
    values = {"KFX_SMB_PROTECTED": "y" if smb else "n", "KFX_WEB_PROTECTED": "y" if web else "n"}
    if smb or web:
        print("Beide Zugänge verwenden bei gemeinsamem Schutz dasselbe Konto ohne Adminrechte.")
        while True:
            user = ask("Benutzername", env.get("KFX_ACCESS_USER", "faxzugang"))
            if username_ok(user):
                break
            print("Bitte einen eigenen Namen mit Kleinbuchstaben, Ziffern, _ oder - wählen, beginnend mit einem Buchstaben.")
        if smb:
            local_smb_user(user)
        password = env.get("KFX_ACCESS_PASSWORD")
        if not password or yes("Gespeichertes Passwort ändern?"):
            password = read_access_password()
        values.update(KFX_ACCESS_USER=user, KFX_ACCESS_PASSWORD=password)
    validate_access(values)
    if {k: env.get(k, "n" if k in ACCESS_KEYS[:2] else "") for k in ACCESS_KEYS} == {
            k: values.get(k, "") for k in ACCESS_KEYS}:
        print("Zugriffsschutz unverändert.")
        return False
    print("SMB-Datenordner", "geschützt" if smb else "Gastzugriff")
    print("Weboberfläche", "geschützt über HTTPS" if web else "ohne Anmeldung")
    if smb or web:
        print("Benutzername", user)
    if env.get("KFX_SMB_PROTECTED") == "y" and not smb:
        print("Achtung, die bisher gemeinsam geschützten Ordner werden wieder für Gäste freigegeben.")
    if env.get("KFX_WEB_PROTECTED") == "y" and not web:
        print("Achtung, die Weboberfläche ist wieder ohne Anmeldung zugänglich.")
    require(yes("Zugriffseinstellungen übernehmen?"), "Abgebrochen.", 2)
    revise(path, values, ACCESS_KEYS)
    return True


def web_credentials(env):
    validate_access(env)
    host = env.get("KFX_HOSTNAME", "")
    require(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9.-]*", host), "Hostname für HTTPS prüfen.")
    digest = invoke("php", "-n", "-r",
                    "$p=stream_get_contents(STDIN); $hash=password_hash($p,PASSWORD_BCRYPT,['cost'=>12]); "
                    "if (!password_verify($p,$hash)) exit(1); echo $hash;",
                    data=env["KFX_ACCESS_PASSWORD"].encode())
    require(re.fullmatch(r"\$2y\$12\$[./A-Za-z0-9]{53}", digest), "Web-Passwort konnte nicht gesetzt werden.")
    return (json.dumps(dict(user=env["KFX_ACCESS_USER"], hash=digest, host=host))+"\n").encode()


def write_web_auth(data):
    import grp
    require(not WEB_AUTH.is_symlink(), "Verlinkte Web-Zugangsdatei.")
    if data is None:
        WEB_AUTH.unlink(missing_ok=True)
        return
    # Nur der Webserver darf den Hash lesen. Das Klartextpasswort bleibt in der Installer-ENV.
    try:
        group = grp.getgrnam("www-data").gr_gid
    except KeyError as exc:
        raise Problem("Webserver-Gruppe www-data fehlt.") from exc
    atomic(WEB_AUTH, data)
    os.chown(WEB_AUTH, 0, group)
    WEB_AUTH.chmod(0o640)


def local_smb_user(user):
    require(username_ok(user), "Ungültiges SMB-Konto.")
    entry = invoke("getent", "passwd", user, codes=(0, 2))
    if entry:
        fields = entry.split(":")
        require(len(fields) == 7 and fields[0] == user and fields[2] != "0" and fields[4] == SMB_OWNER
                and fields[6] == "/usr/sbin/nologin", "Vorhandenes Systemkonto bleibt unverändert. Anderen Namen wählen.")
    return bool(entry)


def smb_account(user):
    entry = local_smb_user(user)
    exists = any(row.partition(":")[0].lower() == user for row in invoke("pdbedit", "-L").splitlines())
    require(entry or not exists, "Vorhandenes Samba-Konto bleibt unverändert. Anderen Namen wählen.")
    return entry, exists


def set_smb_account(env, *, allow_existing):
    validate_access(env)
    user = env["KFX_ACCESS_USER"]
    local, exists = smb_account(user)
    require(allow_existing or not exists, "Der Samba-Name ist bereits belegt.")
    if not local:
        invoke("useradd", "--system", "--no-create-home", "--home-dir", "/nonexistent",
               "--shell", "/usr/sbin/nologin", "--comment", SMB_OWNER, "--gid", "nogroup", user)
    secret = (env["KFX_ACCESS_PASSWORD"]+"\n").encode()
    invoke("smbpasswd", *(("-s",) if exists else ("-a", "-s")), user, data=secret*2)
    invoke("smbpasswd", "-e", user)


def remove_smb_login(user):
    if user and smb_account(user)[1]:
        # Nur die eigene Samba-Anmeldung entfernen. Kein Linux-Konto löschen.
        invoke("smbpasswd", "-x", user)


def smb_sections(text):
    blocks = {}
    for part in re.split(r"(?m)(?=^[ \t]*\[[^\]\n]+\])", text):
        if not part:
            continue
        match = re.match(r"[ \t]*\[([^\]\n]+)\]", part)
        name = match[1].strip().lower() if match else ""
        require(name not in blocks, "Doppelte Samba-Freigabe. Bitte smb.conf prüfen.")
        blocks[name] = part
    return blocks


def share_kind(block):
    if SHARE_MARK in block.splitlines():
        return "shared"
    if re.search(r"(?im)^[ \t]*(?:valid users|invalid users|admin users|include|copy)[ \t]*=", block):
        return "individual"
    flags = re.findall(r"(?im)^[ \t]*(?:guest ok|public)[ \t]*=[ \t]*(\w+)", block)
    return "guest" if flags and all(v.lower() in ("yes", "true", "1") for v in flags) else "individual"


def samba_text(existing, env, template=None):
    """Den gemeinsamen Schutz nur auf eigene Gastfreigaben anwenden."""
    validate_access(env)
    old = smb_sections(existing)
    blocks = smb_sections(template) if template is not None else old.copy()
    if template is not None:
        for name, block in old.items():
            if DATA_SHARE.fullmatch(name) and share_kind(block) == "individual":
                blocks[name] = block
            elif name and not DATA_SHARE.fullmatch(name) and name not in ("global", "printers", "sendeberichte"):
                blocks.setdefault(name, block)
    protected = env.get("KFX_SMB_PROTECTED") == "y"
    for name, block in blocks.items():
        if not DATA_SHARE.fullmatch(name):
            continue
        kind = share_kind(block)
        if kind == "individual" or (kind == "guest" and not protected):
            continue
        if kind == "shared":
            block = re.sub(r"(?m)^; KienzleFax SMB-Zugang\n   guest ok = no\n   valid users = [a-z][a-z0-9_-]*\n",
                           "", block)
            require(SHARE_MARK not in block and not re.search(
                    r"(?im)^[ \t]*(?:guest ok|public|valid users|invalid users|admin users|include|copy)[ \t]*=", block),
                    f"Geänderte Zugriffsregeln für {name}. Bitte prüfen.")
        if protected:
            block = re.sub(r"(?im)^[ \t]*(?:guest ok|public|guest only|only guest)[ \t]*=.*\n?", "", block)
            block = block.rstrip()+"\n"+SHARE_MARK+"\n   guest ok = no\n   valid users = "+env["KFX_ACCESS_USER"]+"\n\n"
        else:
            block = block.rstrip()+"\n   guest ok = yes\n\n"
        blocks[name] = block
    return "".join(blocks.values())


def publish_samba(draft, env, template=None):
    require(not SMB.is_symlink(), "Verlinkte Samba-Konfiguration.")
    data = samba_text(text_file(SMB), env, template).encode()
    atomic(draft, data)
    invoke("testparm", "-s", draft)
    atomic(SMB, data, mode=0o644, attributes=SMB if SMB.exists() else None, changed=True)


def check_samba(env):
    shares = []
    if env.get("KFX_FAX_ENABLED", "y") == "y":
        shares.extend(("fax-eingang", "sendefehler-eingang", "sendefehler-berichte",
                       "scan-eingang", "hierhin-scannen-fuer-ocr"))
    for feature, key in (("FAX", "KFX_PDF_INPUT_COUNT"), ("KIM", "KFX_KIM_PDF_COUNT")):
        if env.get("KFX_"+feature+"_ENABLED", "y" if feature == "FAX" else "n") == "y":
            count = int(env.get(key, "1"))
            require(1 <= count <= 100, "Ungültige Zahl von PDF-Ordnern.")
            shares.extend("pdf-zu-"+feature.lower()+(str(i) if count > 1 else "") for i in range(1, count+1))
    blocks = smb_sections(SMB.read_text())
    with tempfile.TemporaryDirectory() as name:
        def credentials(user, password):
            require(username_ok(user) or user == "admin", "Unbekanntes Samba-Konto.")
            require(password and "\n" not in password, "Samba-Zugangsdaten fehlen.")
            path = Path(name).resolve() / user
            atomic(path, f"username = {user}\npassword = {password}\n".encode())
            return ("-A", path)
        def access(share, login, allowed):
            result = subprocess.run(["smbclient", "//localhost/"+share, *login, "-c", "ls"],
                                    capture_output=True, timeout=30, env={**os.environ, "LC_ALL": "C"})
            if allowed:
                require(result.returncode == 0, f"Samba-Zugriff fehlgeschlagen für {share}.")
            else:
                require(result.returncode != 0 and any(status in result.stdout+result.stderr
                        for status in (b"NT_STATUS_ACCESS_DENIED", b"NT_STATUS_LOGON_FAILURE")),
                        f"Zugriffssperre nicht bestätigt für {share}.")
        anonymous = ("-N", "-U", "%")
        protected = env.get("KFX_SMB_PROTECTED") == "y"
        if protected:
            shared = credentials(env["KFX_ACCESS_USER"], env["KFX_ACCESS_PASSWORD"])
        for share in shares:
            require(share in blocks, f"Samba-Freigabe fehlt: {share}")
            kind = share_kind(blocks[share])
            if kind == "individual":
                access(share, anonymous, False)
                print(f"Eigene Zugriffsregeln für {share} beibehalten.")
                continue
            require((kind == "shared") == protected, f"Zugriffsregel fehlt für {share}.")
            access(share, anonymous if protected else ("-N",), not protected)
            if protected:
                access(share, shared, True)
        if "fax-eingang" in shares:
            access("sendeberichte", credentials("admin", env.get("KFX_ADMIN_PASSWORD")), True)
            access("sendeberichte", anonymous, False)
            if protected:
                access("sendeberichte", shared, False)


def smb_user(env):
    return env.get("KFX_ACCESS_USER") if env.get("KFX_SMB_PROTECTED") == "y" else None


def finish_access():
    with tempfile.TemporaryDirectory(dir=STATE) as folder:
        os.replace(ACCESS_BACKUP, folder)
        sync_dir(STATE)


def restore_access():
    try:
        info = json_file(ACCESS_BACKUP / "journal.json")
        old = settings(ACCESS_BACKUP / ENV.name)
        for path in (ENV, WEB_AUTH, SMB):
            if path.name not in info["files"]:
                continue
            digest = info["files"][path.name]
            backup = ACCESS_BACKUP / path.name
            if digest is not None:
                require(hashlib.sha256(backup.read_bytes()).hexdigest() == digest, "Zugriffssicherung beschädigt.")
        if SMB.name in info["files"]:
            if smb_user(old):
                set_smb_account(old, allow_existing=True)
            if info["new_user"] != smb_user(old):
                remove_smb_login(info["new_user"])
        for path in (SMB, WEB_AUTH, ENV):
            if path.name not in info["files"]:
                continue
            if info["files"][path.name] is None:
                path.unlink(missing_ok=True)
            else:
                copy = ACCESS_BACKUP / path.name
                atomic(path, copy.read_bytes(), attributes=copy)
        if SMB.name in info["files"]:
            invoke("testparm", "-s", SMB)
            invoke("systemctl", "restart", "smbd", timeout=90)
            check_samba(old)
        finish_access()
    except Exception as exc:
        raise Problem(f"Zugriffsschutz unvollständig wiederhergestellt. Sicherung in {ACCESS_BACKUP} prüfen.", 6) from exc
    raise Problem("Vorherige Zugriffseinstellungen wiederhergestellt.", 5)


def configure_access(candidate, before, action):
    original = candidate.read_bytes()
    old = settings(candidate)
    if not edit_access(candidate):
        return
    env = settings(candidate)
    user = smb_user(env)
    previous = smb_user(old)
    smb_change = user != previous or bool(user and env["KFX_ACCESS_PASSWORD"] != old.get("KFX_ACCESS_PASSWORD"))
    web_change = env.get("KFX_WEB_PROTECTED", "n") != old.get("KFX_WEB_PROTECTED", "n") or (
        env["KFX_WEB_PROTECTED"] == "y" and any(env.get(k) != old.get(k) for k in ACCESS_KEYS[2:]))
    affected = [ENV]
    if web_change:
        affected.append(WEB_AUTH)
        require("function require_web_access(" in text_file(WEB / "kienzlefax.php"),
                "Weboberfläche vor dem Zugriffsschutz aktualisieren.")
        web = web_credentials(env) if env["KFX_WEB_PROTECTED"] == "y" else None
    if smb_change:
        affected.append(SMB)
        require(SMB.is_file() and service_active("smbd"), "Samba ist nicht aktiv.")
        if previous:
            require(smb_account(previous)[1], "Bisherige Samba-Anmeldung fehlt.")
        if user and user != previous:
            require(not smb_account(user)[1], "Dieser Samba-Name ist bereits belegt.")
    require(all(p.resolve() == p for p in affected), "Verlinkte Zugriffsdatei.")
    require(installed() == before and ENV.read_bytes() == original, "Konfiguration zwischenzeitlich geändert.")
    check_request(action, None, before)
    with tempfile.TemporaryDirectory(dir=STATE) as name:
        journal = Path(name)
        hashes = {}
        for path in affected:
            hashes[path.name] = None
            if path.exists():
                data = path.read_bytes()
                atomic(journal / path.name, data, attributes=path)
                hashes[path.name] = hashlib.sha256(data).hexdigest()
        save(journal / "journal.json", {"files": hashes, "new_user": user})
        os.rename(journal, ACCESS_BACKUP)
        sync_dir(STATE)
    try:
        if smb_change:
            publish_samba(candidate.parent / "smb.conf", env)
            if user:
                set_smb_account(env, allow_existing=user == previous)
            invoke("systemctl", "restart", "smbd", timeout=90)
            check_samba(env)
            if previous and previous != user:
                remove_smb_login(previous)
        if web_change:
            write_web_auth(web)
        require(ENV.read_bytes() == original, "Installerdatei wurde zwischenzeitlich geändert.")
        atomic(ENV, candidate.read_bytes())
        finish_access()
    except (Exception, KeyboardInterrupt) as error:
        print(f"Zugriff konnte nicht umgestellt werden ({error}).", file=sys.stderr)
        restore_access()
    print("[OK] Zugriffsschutz übernommen.")


def install_access(args):
    """Eingebettete Module nutzen dieselben Regeln wie die nachträgliche Änderung."""
    require(os.geteuid() == 0 and ENV.is_file() and not ENV.is_symlink(), "Unsichere Installerdatei.")
    env = settings(ENV)
    validate_access(env)
    if args == ["--web-intern"]:
        write_web_auth(web_credentials(env))
    elif args == ["--samba-pruefen-intern"]:
        check_samba(env)
    else:
        require(len(args) == 2 and args[0] == "--samba-intern", "Ungültiger interner Samba-Aufruf.")
        draft = Path(args[1])
        require(draft.is_file() and draft.resolve() == draft and draft.name == "smb.conf" and draft != SMB,
                "Samba-Entwurf fehlt.")
        if smb_user(env):
            set_smb_account(env, allow_existing=True)
        publish_samba(draft, env, draft.read_text())


def configuration_menu(features):
    print("\nKienzleFax – Konfiguration")
    print("  1  Vollständige Konfiguration")
    if "fax" in features:
        print("  2  Faxnummern verwalten")
    if "telefoniebasis" in features:
        print("  3  Telefonie-Anschlüsse konfigurieren")
    print("  4  KIM konfigurieren")
    if "telefoniebasis" in features:
        print("  5  Telefoniewarteschlange konfigurieren")
    if features & {"fax", "kim"}:
        print("  6  SMB- und Web-Passwortschutz konfigurieren")
    print("  0  Zurück")
    return ask("Auswahl", "1", "014" + ("2" if "fax" in features else "") +
               ("35" if "telefoniebasis" in features else "") + ("6" if features & {"fax", "kim"} else ""))


FON_CONFIG = ROOT / "etc/kienzlefon/kienzlefon.toml"
PHONE_SIP = AST / "pjsip-kfx-telefonie.conf"
PHONE_PLAN = AST / "extensions-kfx-telefonie.conf"
FAX_SIP = AST / "pjsip.conf"
FAX_PLAN = AST / "extensions.conf"
QUEUE = AST / "queues-kfx.conf"
FON_PLAN = AST / "extensions-kienzlefon.conf"


def section(text, name):
    hits = re.findall(r"(?ms)^\[" + re.escape(name) + r"\][ \t]*\n.*?(?=^\[|^#(?:try)?include\b|\Z)", text)
    require(len(hits) == 1, f"Abschnitt [{name}] fehlt oder ist mehrfach vorhanden.")
    return hits[0]


def merge_trunks(text, generated, names, first, *, adding=False):
    # Die vom Provider-Modul verwalteten Abschnitte ersetzen, übrige Trunks,
    # Transport, Namensblöcke und KienzleFon-Includes bytegenau erhalten.
    pattern = re.compile(r"(?ms)^\[(" + "|".join(map(re.escape, sorted(names))) +
                         r")\][ \t]*\n.*?(?=^\[|^#|^; kienzlefon endpoint names begin|\Z)")
    old = [m[1] for m in pattern.finditer(text)]
    if not adding:
        require(first in old and len(set(old)) == len(old), "Bestehende SIP-Anmeldung ist nicht eindeutig.")
    else:
        require(not old, "SIP-Abschnitte für die separate Leitung sind bereits belegt.")
    if generated is None:
        return pattern.sub("", text)
    parts = list(pattern.finditer(generated))
    require(parts and parts[0][1] == first and len({m[1] for m in parts}) == len(parts),
            "Neue SIP-Abschnitte sind unvollständig oder doppelt.")
    merged = "\n\n".join(m[0].rstrip() for m in parts) + "\n\n"
    if adding:
        return text.rstrip() + "\n\n" + merged
    return pattern.sub(lambda m: merged if m[1] == first else "", text)


def fon_data(text):
    try:
        import tomllib
    except ImportError:
        raise Problem("Für die KienzleFon-Konfiguration wird Python ab 3.11 benötigt.")
    return tomllib.loads(text)


def registered_endpoint(role):
    # Registrierungen mit line=yes benennen auch einen individuell vergebenen Endpunkt.
    prefix = f"kfx-phone-{role.lower()}-registration"
    sip = text_file(PHONE_SIP)
    if f"[{prefix}]" in sip:
        names = re.findall(r"(?m)^endpoint\s*=\s*([A-Za-z0-9_-]+)\s*$", section(sip, prefix))
        require(len(names) <= 1, "Telefonie-Endpunkt nicht eindeutig.")
        if names:
            return names[0]
    return phone_endpoint(role)


def fon_targets(work, text, env):
    """Vorhandene Vorgaben gehören dem Betreiber, sofern wir sie nicht selbst markiert haben."""
    data = fon_data(text)
    rules = data.get("wahlregeln", {})
    formats = rules.get("sip_zielformate", {})
    require(isinstance(formats, dict), "Ungültige Tabelle für SIP-Zielformate.")
    values = formats.copy()
    marker = re.compile(r"(?m)^# KienzleFax-Automatik ([A-Za-z0-9_-]+)=(e164_plus|national)\n")
    previous = dict(marker.findall(text))
    automatic = {}
    seen = set()
    for role in phone_roles(env):
        key = registered_endpoint(role)
        require(key not in seen, "Mehrere Anschlüsse teilen denselben SIP-Endpunkt.")
        seen.add(key)
        if key in values and previous.get(key) != values[key] and not (work / ("format-"+role)).exists():
            continue
        value = target_format(env, role)
        if value:
            values[key] = value
            if env.get(format_key(role), "auto") == "auto":
                automatic[key] = value
        else:
            values.pop(key, None)
    for key in previous.keys() - seen:
        if previous[key] == values.get(key):
            del values[key]
    if formats == values and previous == automatic:
        return text
    text = marker.sub("", text)
    comments = "".join(f"# KienzleFax-Automatik {key}={value}\n" for key, value in automatic.items())
    table = "wahlregeln.sip_zielformate"
    if re.search(r"(?m)^\[wahlregeln\.sip_zielformate\][ \t]*$", text):
        before = section(text, table)
        after = before
        for key in formats.keys() | values.keys():
            if formats.get(key) == values.get(key):
                continue
            row = re.compile(r"(?m)^[ \t]*[\"']?"+re.escape(key)+r"[\"']?[ \t]*=.*(?:\n|$)")
            after = row.sub("", after)
            if key in values:
                after = after.rstrip()+"\n"+json.dumps(key)+" = "+json.dumps(values[key])+"\n"
        after = after.replace("\n", "\n"+comments, 1)
    else:
        before = section(text, "wahlregeln")
        literal = ", ".join(f"{json.dumps(k)} = {json.dumps(v)}" for k, v in values.items())
        line = comments+"sip_zielformate = { "+literal+" }"
        after, count = re.subn(r"(?m)^[ \t]*sip_zielformate[ \t]*=.*$", lambda _: line, before)
        if not count:
            after = before.rstrip()+"\n"+line+"\n\n"
    text = text.replace(before, after, 1)
    rules["sip_zielformate"] = values
    require(fon_data(text) == data, "SIP-Zielformate konnten nicht sicher abgeglichen werden.")
    return text


def sync_fon(work, original, old, env, change_main, *, align_targets=True):
    text = original.decode()
    data = fon_data(text)
    area = str(data.get("wahlregeln", {}).get("ortsvorwahl", ""))
    def canonical(number):
        n = str(number).lstrip("+")
        if area and n and not n.startswith(("0", "49")):
            n = area + n
        return number_key(n)
    book = data.get("telefonie", {})
    numbers = {canonical(env["KFX_PHONE_IN_SIP_NUMBER"])}
    if env.get("KFX_PHONE_SEPARATE_OUTBOUND") == "y":
        number = canonical(env["KFX_PHONE_OUT_SIP_NUMBER"])
        require(number not in numbers, "Ausgangsleitung überschneidet sich mit der Hauptnummer.")
        numbers.add(number)
    if "fax" in roles(work / "options"):
        for line in fax_lines(env):
            for value in {canonical(line["DID"]), canonical(line["SIP_NUMBER"])}:
                require(value not in numbers, "Fax und Telefonie überschneiden sich inklusive Ortsvorwahl.")
                numbers.add(value)
    for line in book.get("lines", []):
        if line.get("id") != "main":
            require(canonical(line.get("did", "")) not in numbers, "KienzleFon-Direktnummer bereits belegt.")
    for key in ("sip_direkte_queue", "sip_rotes_telefon"):
        other = data.get(key, {})
        if other.get("aktiv"):
            require(canonical(other.get("rufnummer", "")) not in numbers, "Direktnummer für Queue oder ROT bereits belegt.")
    for phone in book.get("phones", []):
        if phone.get("kind") == "external":
            require(canonical(phone.get("mobile", "")) not in numbers, "Rufnummer ist bereits ein externes Telefonziel.")

    def update(block, key, value):
        literal = json.dumps(value, ensure_ascii=False)
        row = key + " = " + literal
        return re.sub(r"(?m)^[ \t]*"+key+r"[ \t]*=.*$", lambda _: row, block) if re.search(
            r"(?m)^[ \t]*"+key+r"[ \t]*=", block) else block.rstrip()+"\n"+row+"\n\n"

    def update_section(name, fields):
        nonlocal text
        before = section(text, name)
        after = before
        for field, value in fields.items():
            after = update(after, field, value)
        text = text.replace(before, after, 1)

    if book and env.get("KFX_FAX_DID") != old.get("KFX_FAX_DID"):
        update_section("telefonie", {"fax": env["KFX_FAX_DID"]})
    change_out = (outgoing(old) != outgoing(env) or old.get("KFX_PHONE_OUT_PROVIDER") != env.get("KFX_PHONE_OUT_PROVIDER") or
                  old.get("KFX_PHONE_OUT_COUNTS_PROVIDER_LIMIT", "y") != env.get("KFX_PHONE_OUT_COUNTS_PROVIDER_LIMIT", "y"))
    if change_out:
        previous, prior_number = outgoing(old)
        endpoint, sender = outgoing(env)
        config = data["asterisk"]
        require(config.get("hauptausgang_endpoint") == previous and
                canonical(config.get("hauptausgang_nummer", "")) == canonical(prior_number),
                "Die KienzleFon-Ausgangsleitung weicht vom KienzleFax-Bestand ab.")
        update_section("asterisk", {"hauptausgang_endpoint": endpoint, "hauptausgang_nummer": sender,
                                    "ausgehend_zaehlt_kanalgrenze": env.get("KFX_PHONE_OUT_COUNTS_PROVIDER_LIMIT", "y") == "y"})
    if change_main:
        number = env["KFX_PHONE_IN_SIP_NUMBER"]
        practice = data.get("wahlregeln", {}).get("praxisrufnummer")
        if practice and canonical(practice) == canonical(old["KFX_PHONE_IN_SIP_NUMBER"]):
            local = "49"+area.lstrip("0")
            new = canonical(number)
            if area and new.startswith(local) and not practice.startswith(("0", "49")):
                new = new[len(local):]
            update_section("wahlregeln", {"praxisrufnummer": new})
        if book:
            main = [line for line in book.get("lines", []) if line.get("id") == "main"]
            require(len(main) == 1 and canonical(main[0]["did"]) == canonical(old["KFX_PHONE_IN_SIP_NUMBER"]),
                    "Hauptnummer in KienzleFon und KienzleFax weicht ab. Bitte vor der Übernahme abgleichen.")
            fields = dict(did=number, user=env["KFX_PHONE_IN_SIP_USER"], domain=env["KFX_PHONE_IN_SIP_DOMAIN"],
                          password=env["KFX_PHONE_IN_SIP_PASSWORD"],
                          outbound_proxy=env["KFX_PHONE_IN_SIP_OUTBOUND_PROXY"].replace(r"\;", ";"),
                          expiration=int(env["KFX_PHONE_IN_SIP_EXPIRATION"]))
            def replace_main(match):
                block = match[0]
                if fon_data(block)["telefonie"]["lines"][0]["id"] == "main":
                    for key, value in fields.items():
                        block = update(block, key, value)
                return block
            text = re.sub(r"(?ms)^\[\[telefonie\.lines\]\]\s*\n.*?(?=^\[|\Z)", replace_main, text)
            changed = next(item for item in fon_data(text)["telefonie"]["lines"] if item["id"] == "main")
            require(changed == {**main[0], **fields}, "KienzleFon-Hauptleitung konnte nicht abgeglichen werden.")
    return preview_fon(work, text, env, change_out, align_targets=align_targets)


def preview_fon(work, text, env, change_out=False, *, align_targets=True):
    touched = []
    if align_targets:
        touched = [registered_endpoint(role) for role in phone_roles(env)
                   if target_format(env, role) or (work / ("format-"+role)).exists()]
        touched.extend(re.findall(r"(?m)^# KienzleFax-Automatik ([A-Za-z0-9_-]+)=", text))
        text = fon_targets(work, text, env)
    phones = fon_data(text).get("telefonie", {}).get("phones", [])
    mobile = any(item.get("kind") == "external" for item in phones)
    test = work / "kienzlefon.toml"
    atomic(test, text.encode())
    python = ROOT / "opt/kienzlefon/venv/bin/python"
    require(not mobile or not (change_out or touched) or (python.is_file() and FON_PLAN.is_file()),
            "KienzleFon-Rufplan oder Wahlprüfung fehlt. Mobilziele bleiben unverändert.")
    if python.is_file():
        # Die installierte KienzleFon-Version kennt auch externe Geräte mit
        # eigenen Absendern. Nur deren tatsächlich geänderte Kontexte übernehmen.
        invoke(python, "-IB", "-c", FON_PREVIEW, test, FON_CONFIG, AST, "y" if change_out else "n",
               *touched)
    return text.encode()


FON_PREVIEW = r"""
from pathlib import Path
import re, sys
from kienzlefon.config import load_config
draft, original, etc = map(Path, sys.argv[1:4])
new = load_config(draft)
change_out = sys.argv[4] == "y"
if change_out or (sys.argv[5:] and getattr(new, "mobile_extensions", ())):
    from kienzlefon.asterisk import practice_timing, render_extensions, resolve_transfer_features
    before = load_config(original)
    def contexts(config):
        features = resolve_transfer_features(etc) if config.middleware.enabled or config.directory else None
        timing = practice_timing(etc / "queues-kfx.conf", config.ivr.queue_name)
        plan = render_extensions(config, features, timing)
        return {part.splitlines()[0]: part.rstrip() for part in re.split(r"(?m)(?=^\[)", plan) if part.startswith("[")}
    current, wanted = contexts(before), contexts(new)
    if current.keys() != wanted.keys():
        raise ValueError("Unerwartete Änderung der Telefoniekontexte")
    text = (etc / "extensions-kienzlefon.conf").read_text()
    if getattr(new, "mobile_extensions", ()):
        from dataclasses import replace
        from kienzlefon.dialing import decide_number, format_sip_target
        # Auch nach einer manuellen TOML-Korrektur kann im aktiven Plan noch
        # das alte Format derselben Mobilnummer stehen. Fremde Ziele ablehnen.
        key = "[kzf-phone]"
        blocks = re.findall(r"(?ms)^\[kzf-phone\]\n.*?(?=^\[|\Z)", text)
        if len(blocks) != 1:
            raise ValueError("Mobilkontext nicht eindeutig")
        actual = blocks[0].rstrip()
        checked = actual
        def mobile_trunk(context, ext):
            route, = re.findall(r"(?ms)^exten => "+re.escape(ext)+r",1,.*?(?=^exten => |\Z)", context)
            endpoint, = re.findall(r"Dial\(PJSIP/\+?[0-9]+@([A-Za-z0-9_-]+),", route)
            return endpoint
        for ext in new.mobile_extensions:
            trunk = mobile_trunk(current[key], ext)
            if mobile_trunk(wanted[key], ext) not in sys.argv[5:]:
                continue
            rules = before.dial_rules
            decision = decide_number(rules, before.directory.phones[ext].mobile)
            normal = format_sip_target(rules, decision, trunk)
            for fmt in ("digits", "national", "e164_plus"):
                allowed = replace(rules, sip_target_formats={trunk: fmt})
                other = format_sip_target(allowed, decision, trunk)
                if "Dial(PJSIP/"+normal+"@"+trunk+"," not in checked:
                    checked = checked.replace("Dial(PJSIP/"+other+"@"+trunk+",",
                                              "Dial(PJSIP/"+normal+"@"+trunk+",")
        if checked != current[key]:
            raise ValueError("Abweichende Mobilziele oder Rufwege")
        current[key] = actual
    for key, block in current.items():
        if not change_out and key != "[kzf-phone]":
            continue
        if block == wanted[key]:
            continue
        if text.count(block) != 1:
            raise ValueError("Abweichender KienzleFon-Dialplan")
        text = text.replace(block, wanted[key], 1)
    draft.with_name("extensions-kienzlefon.conf").write_text(text)
"""


def generator_dir(main):
    return main.parent if main.parent.name == "installer-modular" else LIB / "cache"


def prepare_numbers(main, work, originals, old, env, changes):
    candidate = work / "options"
    draft = work / "asterisk"
    draft.mkdir(mode=0o700, exist_ok=True)
    (work / "extensions-kienzlefon.conf").unlink(missing_ok=True)
    scripts = generator_dir(main)
    output = {ENV: candidate.read_bytes()}
    def read(path):
        require(path in originals, f"Konfiguration fehlt: {path.name}")
        return output.get(path, originals[path]).decode()
    def set_text(path, text):
        output[path] = text.encode()

    change_main = "3" in changes and phone_trunk(old, "IN") != phone_trunk(env, "IN")
    if "2" in changes or "3" in changes:
        generated = scripts / "pjsip-provider.sh"
        invoke("bash", generated, "--render", candidate, draft)
        sip = read(FAX_SIP)
        planned = (draft / FAX_SIP.name).read_text()
        def fax_trunks(values):
            return [{k: v for k, v in line.items() if k not in ("SEND", "RECEIVE")}
                    for line in fax_lines(values)]
        if "2" in changes and fax_trunks(old) != fax_trunks(env):
            require(sip.startswith("; generated by kienzlefax provider template:"), "Unbekannte Fax-Trunk-Konfiguration.")
            first = env.get("KFX_PJSIP_REGISTRATION", "kfx-provider")
            names = {first, *(env.get("KFX_PJSIP_"+suffix.upper(), "kfx-provider-"+suffix)
                              for suffix in ("auth", "aor", "endpoint", "identify"))}
            for i in range(2, max(len(fax_lines(old)), len(fax_lines(env)))+1):
                names.update(f"kfx-fax-{i}{part}" for part in ("", "-auth", "-aor", "-endpoint", "-identify"))
            sip = merge_trunks(sip, planned, names, first)
            sip = planned.partition("\n")[0] + "\n" + sip.partition("\n")[2]
        if "[transport-1und1-tls]" in planned and "[transport-1und1-tls]" not in sip:
            sip = sip.rstrip() + "\n\n" + section(planned, "transport-1und1-tls")
        set_text(FAX_SIP, sip)
        if ("2" in changes or change_main) and "fax" in roles(candidate):
            invoke("env", "KFX_INTERFACE="+str(Path(__file__).resolve()),
                   "bash", scripts / "extensions.sh", "--render", candidate, draft)
            generated_plan = (draft / FAX_PLAN.name).read_text()
            plan = read(FAX_PLAN)
            if "2" in changes:
                for name in ("fax-out", "fax-in"):
                    plan = plan.replace(section(plan, name), section(generated_plan, name), 1)
            incoming = section(plan, "kfx-provider-in")
            routes = re.compile(r"(?m)^exten => (\+?[0-9]+),1,Goto\((?:fax-in,[0-9]+|kfx-phone-in,s),1\)\n")
            new = "".join(m[0] for m in routes.finditer(section(generated_plan, "kfx-provider-in")))
            managed = {number_key(line[key]) for line in fax_lines(old) for key in ("DID", "SIP_NUMBER")}
            if old.get("KFX_PHONE_QUEUE_ENABLED") == "y":
                managed.add(number_key(old["KFX_PHONE_IN_SIP_NUMBER"]))
            kept = routes.sub(lambda m: "" if number_key(m[1]) in managed else m[0], incoming)
            route_nums = {number_key(m[1]) for m in routes.finditer(new)}
            require(not route_nums.intersection(number_key(n) for n in re.findall(
                        r"(?m)^\s*exten\s*=>\s*\+?([0-9]+)\s*,", kept)),
                    "Diese Rufnummer ist bereits einer anderen Eingangsroute zugeordnet.")
            set_text(FAX_PLAN, plan.replace(incoming, kept.replace("\n", "\n"+new, 1), 1))
        if FON_CONFIG in originals:
            output[FON_CONFIG] = sync_fon(work, originals[FON_CONFIG], old, env, change_main,
                                          align_targets="3" in changes)
            preview = work / FON_PLAN.name
            if preview.is_file():
                output[FON_PLAN] = preview.read_bytes()
        elif fon_attached() and "3" in changes:
            raise Problem("KienzleFon-Konfiguration fehlt. Telefonie bleibt unverändert.")

    if "3" in changes:
        script = scripts / "telefonie-queue.sh"
        require("# KFX_PHONE_TRUNKS=2" in script.read_text().splitlines(),
                "Bitte telefonie-queue.sh auf den Stand des Installers aktualisieren.")
        sip = read(PHONE_SIP)
        for role in ("in", "out"):
            existed = role == "in" or old.get("KFX_PHONE_SEPARATE_OUTBOUND") == "y"
            active_line = role == "in" or env.get("KFX_PHONE_SEPARATE_OUTBOUND") == "y"
            if existed == active_line and (not active_line or
                    phone_trunk(old, role.upper()) == phone_trunk(env, role.upper())):
                continue
            generated = None
            if active_line:
                result = subprocess.run(["bash", script, "--render-provider", draft, role],
                                        env={**os.environ, "KFX_INSTALLER_ENVFILE": str(candidate)},
                                        capture_output=True, timeout=30)
                require(not result.returncode, "Telefonie-Anmeldung konnte nicht vorbereitet werden.")
                generated = (draft / f"phone-{role}.conf").read_text()
            prefix = f"kfx-phone-{role}-"
            names = {prefix+part for part in ("registration", "auth", "aor", "endpoint", "identify")}
            sip = merge_trunks(sip, generated, names, prefix+"registration", adding=not existed)
        set_text(PHONE_SIP, sip)
        prior_endpoint, prior = outgoing(old)
        endpoint, number = outgoing(env)
        counts = env.get("KFX_PHONE_OUT_COUNTS_PROVIDER_LIMIT", "y")
        if (prior_endpoint, prior, old.get("KFX_PHONE_OUT_COUNTS_PROVIDER_LIMIT", "y"),
            old.get("KFX_PHONE_OUT_PROVIDER")) != (endpoint, number, counts, env.get("KFX_PHONE_OUT_PROVIDER")):
            for path in (PHONE_PLAN, FON_PLAN):
                if path not in originals:
                    continue
                text = read(path)
                text = text.replace(f"Set(KZF_OUT_ENDPOINT={prior_endpoint})", f"Set(KZF_OUT_ENDPOINT={endpoint})")
                text = text.replace(f"Set(KZF_OUT_CALLERID={prior})", f"Set(KZF_OUT_CALLERID={number})")
                if path == PHONE_PLAN:
                    text = text.replace(f"n(dial),Set(CALLERID(num)={prior})", f"n(dial),Set(CALLERID(num)={number})")
                    text = text.replace("Dial(PJSIP/${EXTEN}@"+prior_endpoint+",120)",
                                        "Dial(PJSIP/${EXTEN}@"+endpoint+",120)")
                    text = re.sub(r'(?m)^ same => n,GotoIf\(\$\["[yn]"!="y"\]\?dial\)$',
                                  ' same => n,GotoIf($["'+counts+'"!="y"]?dial)', text)
                elif (work / "extensions-kienzlefon.conf").is_file():
                    text = (work / "extensions-kienzlefon.conf").read_text()
                set_text(path, text)
        if not fon_attached():
            set_text(PHONE_PLAN, local_targets(read(PHONE_PLAN), script.read_text(), env))

    if "5" in changes:
        size = env["KFX_QUEUE_MAX_WAITING"]
        for path, context, pattern in ((QUEUE, "praxis", r"(?m)^(maxlen\s*=\s*)[0-9]+$"),
                                       (PHONE_PLAN, "kfx-phone-queue", r"(\$\{KFX_QUEUE_WAITING\}\s*>=\s*)[0-9]+")):
            text = read(path)
            block = section(text, context)
            after, count = re.subn(pattern, lambda m: m[1]+size, block)
            require(count == 1, f"Warteschlangengrenze in {path.name} ist nicht eindeutig.")
            for limit in re.findall(r"Set\(KZF_LIMIT=([1-9][0-9]*)\)", block):
                require(int(limit) < int(size), "Die Warteschlange muss größer als die Rückrufschwelle bleiben.")
            set_text(path, text.replace(block, after, 1))

    return {path: data for path, data in output.items() if originals[path] != data}


NUMBER_BACKUP = STATE / "rufnummern"
NUMBER_FILES = (ENV, FAX_SIP, FAX_PLAN, PHONE_SIP, PHONE_PLAN, QUEUE, FON_CONFIG, FON_PLAN)


def number_files():
    originals = {p: p.read_bytes() for p in NUMBER_FILES if p.is_file()}
    require(all(p.resolve() == p for p in originals), "Verlinkte Konfigurationsdatei. Bitte Bestand prüfen.")
    return originals


def target_changes(work, originals, env, template):
    output = {}
    preview = work / FON_PLAN.name
    preview.unlink(missing_ok=True)
    if fon_attached():
        if not any(target_format(env, r) or (work / ("format-"+r)).exists() for r in phone_roles(env)) and (
                b"# KienzleFax-Automatik " not in originals.get(FON_CONFIG, b"")):
            return {}
        if FON_CONFIG not in originals:
            raise Problem("KienzleFon-Konfiguration fehlt.")
        output[FON_CONFIG] = preview_fon(work, originals[FON_CONFIG].decode(), env)
        if preview.is_file():
            output[FON_PLAN] = preview.read_bytes()
    else:
        local = originals.get(PHONE_PLAN, b"").decode()
        if target_format(env, phone_roles(env)[-1]) or "; BEGIN KFX plus" in local or "; BEGIN voip2gsm" in local:
            output[PHONE_PLAN] = local_targets(local, template, env).encode()
    return {path: data for path, data in output.items() if originals.get(path) != data}


def expected_registrations(env, features):
    names = []
    if "fax" in features and env.get("KFX_PROVIDER") != "manual":
        names.append(env.get("KFX_PJSIP_REGISTRATION", "kfx-provider"))
        names.extend(f"kfx-fax-{i}" for i in range(2, len(fax_lines(env))+1))
    if "telefoniebasis" in features:
        if env.get("KFX_PHONE_IN_PROVIDER") != "manual":
            names.append("kfx-phone-in-registration")
        if env.get("KFX_PHONE_SEPARATE_OUTBOUND") == "y" and env.get("KFX_PHONE_OUT_PROVIDER") != "manual":
            names.append("kfx-phone-out-registration")
        if env.get("KFX_SIPGATE_OVERFLOW_ENABLED") == "y":
            names.append("kfx-sipgate-overflow-registration")
    return set(names)


def verify_registrations(env, features):
    expected = expected_registrations(env, features)
    if not expected:
        return
    deadline = time.monotonic() + 30
    while True:
        listing = invoke("asterisk", "-rx", "pjsip show registrations")
        matches = {row[0].partition("/")[0]: row[2] for line in listing.splitlines()
                   if len(row := line.split()) >= 3 and "/" in row[0]}
        missing = {key for key in expected if matches.get(key) != "Registered"}
        if not missing:
            return
        if time.monotonic() >= deadline:
            raise Problem("SIP-Anmeldung nicht bestätigt für " + ", ".join(sorted(missing)))
        time.sleep(1)


def reload_numbers(paths, restart_transport):
    def reload(command):
        result = invoke("asterisk", "-rx", command)
        require(not re.search(r"(?i)no such command|unable to reload|failed to reload|not loaded", result),
                f"Asterisk konnte {command} nicht übernehmen.")
    if restart_transport:
        idle()
        invoke("systemctl", "restart", "asterisk", timeout=120)
        deadline = time.monotonic() + 90
        while True:
            try:
                invoke("asterisk", "-rx", "core waitfullybooted", timeout=10)
                break
            except Problem:
                if time.monotonic() >= deadline:
                    raise
                time.sleep(1)
    else:
        if {FAX_SIP, PHONE_SIP}.intersection(paths):
            reload("pjsip reload")
        if {FAX_PLAN, PHONE_PLAN, FON_PLAN}.intersection(paths):
            reload("dialplan reload")
        if QUEUE in paths:
            reload("module reload app_queue.so")
    features = roles(ENV)
    check_phone(features, verify_fax=FAX_PLAN in paths)
    if FON_PLAN in paths and "[kzf-phone]" in text_file(FON_PLAN):
        mobile = section(FON_PLAN.read_text(), "kzf-phone")
        targets = re.findall(r"Dial\((PJSIP/\+?[0-9]+@[A-Za-z0-9_-]+),", mobile)
        if targets:
            live = invoke("asterisk", "-rx", "dialplan show kzf-phone")
            require(all(target+"," in live for target in targets),
                    "Asterisk hat die Mobilziele nicht vollständig geladen.")
    if {FAX_SIP, PHONE_SIP}.intersection(paths):
        verify_registrations(settings(ENV), features)


def complete_numbers():
    with tempfile.TemporaryDirectory(dir=STATE) as folder:
        os.replace(NUMBER_BACKUP, folder)
        sync_dir(STATE)


def restore_numbers():
    try:
        info = json_file(NUMBER_BACKUP / "journal.json")
        paths = {path for path in NUMBER_FILES if path.name in info["files"]}
        require(len(paths) == len(info["files"]), "Ungültige Zieldateien der Sicherung.")
        idle()
        for path in paths:
            copy = NUMBER_BACKUP / path.name
            require(hashlib.sha256(copy.read_bytes()).hexdigest() == info["files"][path.name],
                    "Rufnummernsicherung beschädigt.")
        for path in paths:
            copy = NUMBER_BACKUP / path.name
            atomic(path, copy.read_bytes(), attributes=copy)
        reload_numbers(paths, info["restart"])
        complete_numbers()
    except Exception as exc:
        raise Problem(f"Wiederherstellung unvollständig. Sicherung in {NUMBER_BACKUP} prüfen.", 6) from exc
    raise Problem("Vorherige Rufnummern und Konfiguration wiederhergestellt.", 5)


def apply_numbers(output, originals, restart_transport):
    idle()
    with tempfile.TemporaryDirectory(dir=STATE) as name:
        draft = Path(name)
        hashes = {}
        for path in output:
            atomic(draft / path.name, originals[path], attributes=path)
            hashes[path.name] = hashlib.sha256(originals[path]).hexdigest()
        save(draft / "journal.json", {"files": hashes, "restart": restart_transport})
        require({p for p in NUMBER_FILES if p.exists() or p.is_symlink()} == originals.keys() and
                all(p.resolve() == p and p.read_bytes() == data for p, data in originals.items()),
                "Die Anlage wurde während der Eingabe geändert. Bitte neu prüfen.")
        idle()
        os.rename(draft, NUMBER_BACKUP)
        sync_dir(STATE)
    try:
        for path, data in output.items():
            if path != ENV:
                atomic(path, data, attributes=path, changed=True)
        if ENV in output:
            atomic(ENV, output[ENV])
        reload_numbers(output, restart_transport)
        complete_numbers()
    except (Exception, KeyboardInterrupt) as error:
        print(f"Aktivierung abgebrochen ({error}).", file=sys.stderr)
        restore_numbers()
    print("[OK] Änderung übernommen und Asterisk geprüft.")


def configure_numbers(main, work, choice, before, action):
    features = active(before)
    originals = number_files()
    path = work / "options"
    require(path.read_bytes() == originals[ENV], "Die Einstellungen wurden zwischenzeitlich geändert.")
    old = settings(path)
    scripts = generator_dir(main)
    if choice != "5":
        for name in ("pjsip-provider.sh", "extensions.sh", "telefonie-queue.sh"):
            require("# KFX_FAX_LINES=1" in text_file(scripts / name).splitlines(),
                    f"Bitte zuerst {name} auf den Stand des Installers aktualisieren.")
    require(not any("KienzleFax Verwaltung" in text_file(p) for p in (FAX_PLAN, PHONE_PLAN)),
            "Bitte pausierte Rufwege vor dem Ändern über die Verwaltung freigeben.")
    changed = set()
    while True:
        if choice == "2":
            require("# KFX_FAX_FORMATS=1" in text_file(scripts / "extensions.sh").splitlines(),
                    "Bitte extensions.sh für die Faxwahlregeln aktualisieren.")
            edit_fax(work)
        elif choice == "3":
            if edit_phone(work) != "w":
                changed.add("trunk")
        else:
            edit_queue(path)
        changed.add(choice)
        env = settings(path)
        if env == old and choice != "3":
            print("Keine Änderungen.")
            return
        try:
            if changed == {"3"} or (choice == "3" and env == old):
                output = target_changes(work, originals, env, (scripts / "telefonie-queue.sh").read_text())
                if env != old:
                    output[ENV] = path.read_bytes()
            else:
                if choice != "5":
                    require("fax" not in features or old.get("KFX_PROVIDER") != "manual",
                            "Manuell verwaltete Faxtrunks bleiben unverändert.")
                    check_numbers(env)
                output = prepare_numbers(main, work, originals, old, env, changed)
            if not output:
                print("Keine Änderungen.")
                return
        except Problem as error:
            print(f"Prüfung fehlgeschlagen. {error}")
            if yes("Eingabe korrigieren?", "j"):
                continue
            raise Problem("Änderungen verworfen.", 2)
        restart_transport = (FAX_SIP in output and b"[transport-1und1-tls]" in output[FAX_SIP]
                             and b"[transport-1und1-tls]" not in originals[FAX_SIP])
        print("\nÄnderungsübersicht")
        if "2" in changed:
            print("Bisher")
            describe_fax(fax_lines(old), int(old.get("KFX_FAX_DEFAULT", "1")))
            print("Neu")
            describe_fax(fax_lines(env), int(env.get("KFX_FAX_DEFAULT", "1")))
        if "3" in changed:
            def description(values, role):
                if role == "OUT" and values.get("KFX_PHONE_SEPARATE_OUTBOUND") != "y":
                    return "über Hauptnummer"
                line = phone_trunk(values, role)
                return f"{line['SIP_NUMBER']} ({line['PROVIDER']}, {line['SIP_DOMAIN']})"
            for role, label in (("IN", "Hauptnummer"), ("OUT", "Ausgang")):
                print(label, description(old, role), "→", description(env, role))
            formats = {}
            if FON_CONFIG in originals:
                config = output.get(FON_CONFIG, originals[FON_CONFIG])
                formats = fon_data(config.decode()).get("wahlregeln", {}).get("sip_zielformate", {})
            for role in phone_roles(env):
                fmt = formats.get(registered_endpoint(role), target_format(env, role))
                print("Zielformat", "Hauptleitung" if role == "IN" else "Ausgang", TARGET_FORMATS.get(fmt, "unverändert"))
            if FON_PLAN in output:
                print("Der Rufplan von KienzleFon wird neu geladen.")
            if env.get("KFX_PHONE_SEPARATE_OUTBOUND") == "y":
                counts = env.get("KFX_PHONE_OUT_COUNTS_PROVIDER_LIMIT", "y") == "y"
                print("Ausgang zählt zur Haupt-Kanalgrenze", "ja" if counts else "nein")
        if "5" in changed:
            print("Wartende", old.get("KFX_QUEUE_MAX_WAITING"), "→", env["KFX_QUEUE_MAX_WAITING"])
        if any("PASSWORD" in k and old.get(k) != env.get(k) for k in set(old) | set(env)):
            print("SIP-Passwort geändert, ergänzt oder entfernt.")
        print("KIM bleibt unverändert.")
        if restart_transport:
            print("Der neue TLS-Transport erfordert einen Asterisk-Neustart. Aktive Verbindungen würden getrennt.")
        print("  J Übernehmen   B Bearbeiten   N Verwerfen")
        other = "3" if choice == "2" else "2"
        both = choice in ("2", "3") and {"telefoniebasis", "fax"} <= features
        if both:
            print("  " + other + (" Telefonie-Anschlüsse ebenfalls ändern" if other == "3" else " Faxnummern ebenfalls ändern"))
        answer = ask("Auswahl", "n", ("j", "ja", "y", "yes", "b", "n", "nein", "0") + ((other,) if both else ()))
        if answer == other:
            choice = other
            continue
        if answer == "b":
            continue
        require(answer in ("j", "ja", "y", "yes"), "Änderungen verworfen.", 2)
        require(installed() == before and roles(path) == features, "Bestand hat sich geändert.")
        check_request(action, None, before)
        # KienzleFon sperrt dieselbe ENV während Änderungen aus seiner Verwaltung.
        with phone_lock():
            apply_numbers(output, originals, restart_transport)
        return


def setup(main, action, role, before, contents):
    old = active(before)
    explicit = target(role) if role else None
    mode = "normal"
    if action == "konfigurieren" and explicit:
        extra = explicit - old
        if not extra:
            print("Die gewünschten Funktionen sind bereits eingerichtet.")
            check_phone(old)
            save(STATUS, record(old))
            return
        if extra == {"kim"}:
            mode = "add-kim"
        elif "fax" in extra and "telefoniebasis" in old:
            mode = "add-fax"
        else:
            mode = "add-role"
    with tempfile.TemporaryDirectory() as name:
        work = Path(name).resolve()
        candidate = work / "options"
        previous = ENV.read_bytes() if ENV.exists() else None
        access = {}
        if previous is not None:
            atomic(candidate, previous)
            access = {k: v for k, v in settings(candidate).items() if k in ACCESS_KEYS}
        collect_role = role
        if not explicit and previous is not None:
            choice = configuration_menu(old)
            if choice == "0":
                return
            if choice == "6":
                require(before and installed() == before, f"Bitte zuerst auf {VERSION} aktualisieren.")
                configure_access(candidate, before, action)
                return
            if choice in ("2", "3", "5"):
                require(before and installed() == before,
                        f"Die Nummernverwaltung benötigt den installierten Stand {VERSION}. Bitte zuerst aktualisieren.")
                atomic(work / "00-base.sh", local_modules(contents)[LIB / "modules/00-base.sh"])
                configure_numbers(main, work, choice, before, action)
                return
            if choice == "4":
                keep = set(old)
                if "kim" in old and old != {"kim"} and yes("KIM deaktivieren?"):
                    keep.remove("kim")
                else:
                    keep.add("kim")
                collect_role = "-".join(key for key, feature in FEATURES.items() if feature in keep)
                mode = "edit-kim"
            elif fon_attached():
                mode = "protected"
        phase(main, "collect", work, mode, collect_role)
        features = roles(candidate)
        if previous is not None and "telefoniebasis" in features and "telefoniebasis" in old:
            old_values, new_values = settings(ENV), settings(candidate)
            saved = {format_key(role): old_values[format_key(role)] for role in phone_roles(new_values)
                     if format_key(role) in old_values and format_key(role) not in new_values}
            if saved:
                revise(candidate, saved)
        if access:
            if any(settings(candidate).get(k) != v for k, v in access.items()):
                revise(candidate, access)
            validate_access(settings(candidate))
            print("Vorhandener Zugriffsschutz bleibt erhalten. Änderungen über Menüpunkt 6.")
        if (work / "options.fax").exists():
            atomic(work / "00-base.sh", local_modules(contents)[LIB / "modules/00-base.sh"])
            edit_fax(work)
        if "fax" in features and mode not in ("protected", "add-kim", "edit-kim"):
            check_numbers(settings(candidate))
        if mode == "edit-kim":
            require(features == keep, "KIM-Konfiguration würde andere Rollen verändern.")
            mode = "add-kim"
        require(not explicit or features == explicit, "Ausgewählte Betriebsart weicht vom Rollenplan ab.")
        if main.parent.name != "installer-modular" and features & {"kim", "fax"}:
            page = WEB / "kienzlefax.php"
            if page.is_file() and page.stat().st_size and re.search(
                    r"""^KFX_WEB_REFRESH=['"]?n['"]?$""", candidate.read_text(), re.M):
                require(web_version() == VERSION,
                        "Die bisherige Weboberfläche hat eine andere Version. Bitte die Aktualisierung auswählen.")
        if fon_attached():
            require("telefoniebasis" in features, "KienzleFon benötigt die Praxisqueue. Umstellung abgebrochen.")
            if mode not in ("add-fax", "add-kim"):
                require(old & {"fax", "telefoniebasis"} == features & {"fax", "telefoniebasis"},
                        "Bei aktiver KienzleFon-Anbindung die Erweiterung über den Rollenplan einrichten.")
                def sip(data):
                    return sorted(line for line in data.splitlines() if line.startswith(
                        (b"KFX_PHONE_", b"KFX_SIP", b"KFX_FAX_DID", b"KFX_RTP", b"KFX_PJSIP", b"KFX_PROVIDER")))
                require(sip(previous or b"") == sip(candidate.read_bytes()),
                        "Diese Änderung würde KienzleFon-Rufwege überschreiben. Telefoniekonfiguration beibehalten.")
                mode = "keep-fon"
        if action != "menue":
            require(installed() == before, "Bestand hat sich während der Einrichtung geändert.")
            check_request(action, role, before)
        require((ENV.read_bytes() if ENV.exists() else None) == previous, "Konfiguration zwischenzeitlich geändert.")
        if mode == "keep-fon" and features == old and installed() == before:
            check_phone(features)
            with phone_lock():
                originals = number_files()
                require(originals[ENV] == previous, "Bestand hat sich geändert.")
                rules = target_changes(work, originals, settings(ENV), "")
                if rules:
                    require(yes("SIP-Zielformate und Mobilziele abgleichen?"), "Abgebrochen.", 2)
                    apply_numbers(rules, originals, False)
                    return
            print("Funktionen und KienzleFon-Rufwege unverändert. Keine Dienständerungen erforderlich.")
            return
        if (work / "options.fax").exists():
            selected = settings(candidate)
            describe_fax(fax_lines(selected), int(selected.get("KFX_FAX_DEFAULT", "1")))
            require(yes("Diese Faxleitungen einrichten?"), "Abgebrochen.", 2)
        if not access and not old & {"fax", "kim"} and features & {"fax", "kim"}:
            if yes("Passwortschutz für SMB-Ordner oder Weboberfläche einrichten?"):
                edit_access(candidate)
        confirm_shutdown(old, features)
        if mode not in ("add-kim", "keep-fon") and old & {"fax", "telefoniebasis"}:
            idle()
        atomic(ENV, candidate.read_bytes())
        try:
            if "kim" in old - features:
                invoke("systemctl", "disable", "--now", "kienzlekim.service", timeout=120)
            if "fax" in old - features:
                invoke("systemctl", "disable", "--now", "kienzlefax-worker.service", timeout=120)
            if old & {"fax", "telefoniebasis"} and features == {"kim"}:
                idle()
                invoke("systemctl", "disable", "--now", "asterisk", timeout=120)
            phase(main, "apply", work, mode, collect_role)
            if features == {"telefoniebasis"} and old & {"fax", "kim"}:
                # Ohne Webrolle keine veralteten Versanddialoge zurücklassen.
                page = WEB / "kienzlefax.php"
                if page.is_file():
                    atomic(STATE / "web-inaktiv.php", page.read_bytes())
                    page.unlink()
            check_components(features)
            configured = features if mode not in ("add-kim", "keep-fon") else features - old
            check_phone(features, verify_fax="fax" in configured)
            if (work / "options.keep-kim").exists():
                configured = configured - {"kim"}
            for service in services(configured):
                require(service_active(service), f"Dienst {service} läuft nicht.", 1)
            if features & {"fax", "kim"}:
                invoke("php", "-n", "-l", WEB / "kienzlefax.php")
                require(web_version() == VERSION, "Weboberfläche aktualisieren. Ihre Version weicht vom Modul ab.")
            for filename, data in contents.items():
                atomic(RELEASE / filename, data, 0o644)
            save(STATUS, record(features))
        except BaseException:
            if previous is not None:
                atomic(ENV, previous)
            raise


@contextlib.contextmanager
def locked():
    STATE.mkdir(parents=True, exist_ok=True, mode=0o700)
    fd = os.open(STATE, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_NB | fcntl.LOCK_EX)
        except BlockingIOError as exc:
            raise Problem("Ein anderer KienzleFax-Lauf ist aktiv.", 4) from exc
        yield
    finally:
        os.close(fd)


def run(main, args):
    action, role = request(args)
    reading = action in ("status", "pruefen")
    local = main.parent.name == "installer-modular"
    check_status_dir()
    if local and action == "menue":
        contents = package(main.parent.parent, optional_wireguard=True)
    if not reading:
        require(os.geteuid() == 0, "Bitte den Installer als root starten.")
    if action == "installieren" and not PENDING.exists():
        require(not installed(), "KienzleFax ist bereits installiert. Konfiguration oder Update wählen.")
    with contextlib.nullcontext() if reading else locked():
        if ACCESS_BACKUP.exists():
            require(not reading, "Unterbrochene Zugriffsänderung. Installer zur Wiederherstellung erneut starten.", 6)
            restore_access()
        if NUMBER_BACKUP.exists():
            require(not reading, "Unterbrochene Rufnummernänderung. Installer zur Wiederherstellung erneut starten.", 6)
            restore_numbers()
        if PENDING.exists():
            require(not reading, "Unterbrochenes Update. --update zur Wiederherstellung erneut starten.", 6)
            restore()
        if action == "status":
            print(json.dumps(installed() or {"modul": MODULE, "version": None, "funktionen": {}}))
            return
        require(local or (action == "menue" and not role), "Dieser Aufruf benötigt das lokale Paket.")
        if action == "menue":
            # Auch eine ältere, unvollständige Einrichtung darf im Fachmenü repariert werden.
            require(not ENV.is_symlink(), "Unsichere Installerdatei.")
            existing = roles(ENV) if ENV.exists() else set()
            if STATUS.exists():
                existing |= active(json_file(STATUS))
            before = record(existing) if existing else None
            if not local:
                contents = {"modul.json": json.dumps(METADATA).encode(), MAIN: main.read_bytes(),
                            "installer-modular/modulschnittstelle.py": Path(__file__).read_bytes()}
        else:
            before = installed()
            contents = package(main.parent.parent)
        planned, _ = check_request(action, role, before)
        if action != "menue":
            prerequisites(active(before), planned == "update")
            if planned == "update":
                check_targets(contents, active(before))
        if action == "pruefen":
            if planned == "update" and active(before) & {"fax", "telefoniebasis"}:
                _, rules = update_targets(contents)
                if rules:
                    print("Das Update gleicht SIP-Zielformate und gegebenenfalls Mobilziele ab.")
            print("KienzleFax-Paket und lokale Voraussetzungen geprüft.")
        elif action == "update":
            with phone_lock() if active(before) & {"fax", "telefoniebasis"} else contextlib.nullcontext():
                update(contents, before)
        else:
            setup(main, action, role, before, contents)


if __name__ == "__main__":
    try:
        if sys.argv[1:2] == ["--faxwahl-intern"]:
            options, plan, script = map(Path, sys.argv[2:])
            plan.write_text(fax_targets(plan.read_text(), script.read_text(), settings(options)))
        elif sys.argv[1:2] == ["--wahl-intern"]:
            options, plan, script = map(Path, sys.argv[2:])
            plan.write_text(local_targets(plan.read_text(), script.read_text(), settings(options)))
        elif sys.argv[1:2] in (["--web-intern"], ["--samba-intern"], ["--samba-pruefen-intern"]):
            install_access(sys.argv[1:])
        elif sys.argv[1:] == ["--paket-intern"]:
            package(Path(__file__).resolve().parent.parent)
        else:
            run(Path(sys.argv[1]).resolve(), sys.argv[2:])
    except Problem as error:
        print(error, file=sys.stderr)
        sys.exit(error.code)
    except (KeyboardInterrupt, EOFError):
        print("Abgebrochen.", file=sys.stderr)
        sys.exit(2)
    except (OSError, ValueError, sqlite3.Error) as error:
        print(f"Lokale Voraussetzung nicht erfüllt ({type(error).__name__}).", file=sys.stderr)
        sys.exit(3)
