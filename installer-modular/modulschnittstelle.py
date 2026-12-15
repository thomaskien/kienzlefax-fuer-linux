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
VERSION = "3.5.4"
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


def check_phone(features, *, channels=False):
    if not features & {"telefoniebasis", "fax"}:
        return
    if channels:
        idle()
    if "fax" in features:
        response = invoke("asterisk", "-rx", "dialplan show fax-out")
        require("fax-out" in response and "There is no" not in response,
                "Asterisk hat den Fax-Dialplan nicht geladen.")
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


def update(contents, before):
    features = active(before)
    programs = program_files(contents, features)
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
        for path, data in programs.items():
            mode = 0o755 if path.parent == LIB / "modules" else 0o644
            atomic(path, data, mode, path if path.exists() else None, changed=True)
        for path, data in programs.items():
            require(path.read_bytes() == data, f"Installierte Datei weicht ab: {path.name}")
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
                             *(["--rollenplan", role] if role else [])])
    if result.returncode:
        code = 2 if result.returncode in (-2, 130) else result.returncode
        raise Problem("Einrichtung abgebrochen.", code if 1 <= code <= 6 else 1)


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
        if previous is not None:
            atomic(candidate, previous)
        phase(main, "collect", work, mode, role)
        features = roles(candidate)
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
            phase(main, "apply", work, mode, role)
            if features == {"telefoniebasis"} and old & {"fax", "kim"}:
                # Ohne Webrolle keine veralteten Versanddialoge zurücklassen.
                page = WEB / "kienzlefax.php"
                if page.is_file():
                    atomic(STATE / "web-inaktiv.php", page.read_bytes())
                    page.unlink()
            check_components(features)
            check_phone(features)
            for service in services(features if mode not in ("add-kim", "keep-fon") else features - old):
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
            print("KienzleFax-Paket und lokale Voraussetzungen geprüft.")
        elif action == "update":
            update(contents, before)
        else:
            setup(main, action, role, before, contents)


if __name__ == "__main__":
    try:
        if sys.argv[1:] == ["--paket-intern"]:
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
