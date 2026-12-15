#!/usr/bin/env python3
"""IMMER verwenden wenn KienzleFax KIM-Aufträge einliefert, versendet oder im VZD sucht."""
import base64
import contextlib
import fcntl
import hashlib
import json
import os
import re
import shutil
import smtplib
import sqlite3
import ssl
import stat
import sys
import tempfile
import time
import uuid
from datetime import datetime
from email import policy
from email.message import EmailMessage
from email.utils import formatdate
from pathlib import Path
from zoneinfo import ZoneInfo

STATE = Path("/var/lib/kienzlekim")
DIRECTORY = Path("/etc/kienzlekim/directory.json")
ACCOUNT = Path("/etc/kienzlekim/smtp.json")
SOURCES = Path("/srv/kienzlefax/config/sources.json")
RESULTS = {"accepted": "Vom KIM-Server angenommen", "failed": "Fehlgeschlagen",
           "uncertain": "Annahme unklar"}


class InputError(Exception):
    """Diese Meldung darf im Browser angezeigt werden."""


def connect_db():
    db = sqlite3.connect(STATE / "kim.sqlite", timeout=15)
    db.row_factory = sqlite3.Row
    return db


def initialize(db):
    db.executescript("""
        CREATE TABLE IF NOT EXISTS favorites (
            id INTEGER PRIMARY KEY, name TEXT NOT NULL, address TEXT UNIQUE COLLATE NOCASE NOT NULL);
        CREATE TABLE IF NOT EXISTS templates (
            id INTEGER PRIMARY KEY, subject TEXT UNIQUE COLLATE NOCASE NOT NULL, body TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS batches (
            id TEXT PRIMARY KEY, source TEXT NOT NULL, files TEXT NOT NULL,
            sender TEXT NOT NULL, subject TEXT NOT NULL, body TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS deliveries (
            id INTEGER PRIMARY KEY, batch TEXT NOT NULL REFERENCES batches(id),
            recipient TEXT NOT NULL, name TEXT NOT NULL, state TEXT NOT NULL DEFAULT 'queued',
            created INTEGER NOT NULL, finished INTEGER, detail TEXT DEFAULT '',
            retry_of INTEGER UNIQUE REFERENCES deliveries(id), report INTEGER DEFAULT 0);
        CREATE INDEX IF NOT EXISTS delivery_state ON deliveries(state, id);
        CREATE TABLE IF NOT EXISTS originals (fingerprint TEXT PRIMARY KEY, batch TEXT NOT NULL);
    """)
    # SQLite legt die Datei auf Debian üblicherweise mit 0644 vor umask an.
    # Der Webprozess (Gruppe www-data) muss ebenfalls schreiben können.
    (STATE / "kim.sqlite").chmod(0o660)


def address(value):
    value = value.strip()
    if (len(value) > 254 or not re.fullmatch(
            r"[A-Za-z0-9!#$%&'*+/=?^_{}|~.-]+@[A-Za-z0-9.-]+\.[A-Za-z0-9-]+", value)
            or ".." in value or value.startswith(".") or ".@" in value):
        raise InputError("Bitte eine gültige KIM-Adresse eintragen.")
    return value


def file_key(path, info):
    return f"{path}:{info.st_dev}:{info.st_ino}:{info.st_size}:{info.st_mtime_ns}"


def copy_pdf(source, target):
    fd = os.open(source, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as src:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or b"%PDF-" not in src.read(1024):
            raise InputError("Die Auswahl enthält eine ungültige PDF-Datei.")
        key = file_key(source, info)
        src.seek(0)
        digest = hashlib.sha256()
        with target.open("xb") as dest:
            while chunk := src.read(1024 * 1024):
                digest.update(chunk)
                dest.write(chunk)
            dest.flush()
            os.fsync(dest.fileno())
        if key != file_key(source, source.lstat()):
            raise InputError("Eine Datei wurde während der Übernahme verändert. Bitte erneut prüfen.")
    return key, digest.hexdigest()


def submit(db, request):
    sources = json.loads(SOURCES.read_text())["sources"]
    src = next((item for item in sources if item["id"] == request["src"]
                and item["kind"] in ("kim_printer", "kim_dropin")
                and item["enabled"] and item["sendable"]), None)
    if not src or any(not isinstance(request.get(key), list) or not request[key]
                      for key in ("files", "recipients")):
        raise InputError("KIM-Quelle, PDF und Empfänger auswählen.")
    subject = request["subject"].strip()
    if not subject or re.search(r"[\x00-\x1f]", subject):
        raise InputError("Bitte einen einzeiligen Betreff eingeben.")
    recipients = {}
    for item in request["recipients"]:
        email = address(item.get("number", ""))
        name = item.get("name", "").strip()
        save = bool(item.get("save_to_phonebook"))
        if save and not name:
            raise InputError("Für einen Favoriten bitte einen Namen eingeben.")
        recipients[email.lower()] = (email, name, save)
    sender = address(json.loads(DIRECTORY.read_text())["sender"])
    batch = uuid.uuid4().hex
    folder = STATE / batch
    folder.mkdir(mode=0o770)
    originals = {}
    files = []
    try:
        for index, name in enumerate(dict.fromkeys(request["files"])):
            if (Path(name).name != name or not name.lower().endswith(".pdf")
                    or re.search(r"[\x00-\x1f]", name)):
                raise InputError("Ungültiger PDF-Dateiname.")
            path = Path(src["path"]) / name
            key, digest = copy_pdf(path, folder / f"{index}.pdf")
            originals[path] = key
            files.append({"name": name, "sha256": digest})
        with db:
            db.execute("INSERT INTO batches VALUES (?,?,?,?,?,?)",
                       (batch, src["id"], json.dumps(files), sender, subject, request["body"]))
            for key in originals.values():
                db.execute("INSERT INTO originals VALUES (?,?)", (key, batch))
            for email, name, save in recipients.values():
                if save:
                    db.execute("""INSERT INTO favorites(name,address) VALUES (?,?)
                                ON CONFLICT(address) DO UPDATE SET name=excluded.name""", (name, email))
                db.execute("""INSERT INTO deliveries(batch,recipient,name,created)
                              VALUES (?,?,?,?)""", (batch, email, name, int(time.time())))
    except Exception:
        shutil.rmtree(folder)
        raise
    # Erst nach dem Commit entfernen. Ein verbliebenes Original wird am Dateischlüssel erkannt.
    for path, key in originals.items():
        with contextlib.suppress(OSError):
            if file_key(path, path.lstat()) == key:
                path.unlink()
    return len(recipients)


def retry(db, request):
    with db:
        inserted = db.execute("""
            INSERT INTO deliveries(batch, recipient, name, created, retry_of)
            SELECT batch,recipient,name,?,id FROM deliveries WHERE id=?
            AND (state='failed' OR (state='uncertain' AND ?=1))
            AND NOT EXISTS (SELECT 1 FROM deliveries d WHERE d.retry_of=deliveries.id)
        """, (int(time.time()), int(request["id"]), bool(request.get("confirm"))))
        if not inserted.rowcount:
            raise InputError("Wiederholung bereits beauftragt oder Bestätigung fehlt.")
    return 1


def tls_context():
    # Die Freigabe erfolgt ausschließlich über den vorab bestätigten SHA-256-Pin.
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    context.check_hostname = False
    context.verify_mode = ssl.CERT_NONE
    return context


def fingerprint(sock):
    return hashlib.sha256(sock.getpeercert(binary_form=True)).hexdigest()


def check_pin(sock, config):
    if fingerprint(sock) != config["pin"]:
        raise InputError("Serverzertifikat geändert. Im Installer prüfen und bestätigen.")


def search(config, query):
    from ldap3 import Connection, NONE, Server, SUBTREE, Tls
    from ldap3.utils.conv import escape_filter_chars

    class PinnedTLS(Tls):
        def wrap_socket(self, connection, do_handshake=False):
            connection.socket = tls_context().wrap_socket(connection.socket, server_hostname=config["host"])
            try:
                check_pin(connection.socket, config)
            except Exception:
                connection.socket.close()
                raise
            return connection.socket

    term = query.strip()
    if not 2 <= len(term) <= 150:
        raise InputError("Bitte 2 bis 150 Zeichen für die Suche eingeben.")
    value = escape_filter_chars(term)
    ldap_filter = f"(&(mail=*)(|(displayName=*{value}*)(cn=*{value}*)(mail=*{value}*)))"
    server = Server(config["host"], port=config["port"], use_ssl=True, tls=PinnedTLS(),
                    connect_timeout=7, get_info=NONE)
    directory = Connection(server, receive_timeout=12, auto_referrals=False, check_names=False)
    try:
        if not directory.bind():
            raise InputError("Anonyme Anmeldung im TI-Verzeichnis fehlgeschlagen.")
        directory.search("dc=data,dc=vzd", ldap_filter, SUBTREE,
                         attributes=["displayName", "cn", "localityName", "mail"],
                         size_limit=50, time_limit=10)
        if directory.result["result"] not in (0, 4):
            raise InputError("Suche im TI-Verzeichnis fehlgeschlagen. Suchbegriff präzisieren.")
        hits = {}
        for entry in directory.response:
            if entry["type"] != "searchResEntry":
                continue
            fields = {k.lower(): v for k, v in entry["attributes"].items()}
            name = (fields.get("displayname") or fields.get("cn") or [""])[0]
            place = (fields.get("localityname") or fields.get("l") or [""])[0]
            for email in fields.get("mail", []):
                hits[email] = {"name": name, "place": place, "address": email}
        return list(hits.values())
    finally:
        directory.unbind()


def message_parts(job):
    """MIME mit begrenztem Speicherverbrauch auch bei großen KAS-Anhängen."""
    message = EmailMessage(policy=policy.SMTP)
    message["From"] = job["sender"]
    message["To"] = job["recipient"]
    message["Subject"] = job["subject"]
    message["Date"] = formatdate(localtime=True)
    message["Message-ID"] = message_id(job)
    message["X-KIM-Dienstkennung"] = "eNachricht;Lieferung;V2.1"
    message["MIME-Version"] = "1.0"
    message.make_mixed()
    boundary = "kfx-" + uuid.uuid4().hex
    message.set_boundary(boundary)
    marker = b"--" + boundary.encode()
    yield message.as_bytes().split(b"\r\n\r\n", 1)[0] + b"\r\n\r\n"
    text = EmailMessage(policy=policy.SMTP)
    text.set_content(job["body"], charset="utf-8", cte="base64")
    yield marker + b"\r\n" + text.as_bytes() + b"\r\n"
    for index, item in enumerate(json.loads(job["files"])):
        attachment = EmailMessage(policy=policy.SMTP)
        attachment["Content-Type"] = "application/pdf"
        attachment["Content-Transfer-Encoding"] = "base64"
        attachment.add_header("Content-Disposition", "attachment", filename=item["name"])
        yield marker + b"\r\n" + attachment.as_bytes()
        digest = hashlib.sha256()
        with (STATE / job["batch"] / f"{index}.pdf").open("rb") as pdf:
            while data := pdf.read(57 * 1024):
                digest.update(data)
                yield base64.encodebytes(data).replace(b"\n", b"\r\n")
        if digest.hexdigest() != item["sha256"]:
            raise InputError("PDF-Prüfsumme stimmt nicht mit dem Auftrag überein.")
    yield marker + b"--\r\n"


def message_id(job):
    return f"<{job['batch']}.{job['id']}@{job['sender'].split('@')[-1]}>"


def send(config, job):
    if job["sender"] != config["sender"]:
        raise InputError("Absender wurde geändert. Gespeicherten Auftrag prüfen.")
    client = smtplib.SMTP_SSL(config["host"], config["port"], timeout=60, context=tls_context())
    try:
        check_pin(client.sock, config)
        client.login(config["user"], config["password"])
        for command, argument, expected in ((client.mail, job["sender"], (250,)),
                                            (client.rcpt, job["recipient"], (250, 251)),
                                            (client.docmd, "DATA", (354,))):
            code, reply = command(argument)
            if code not in expected:
                raise smtplib.SMTPResponseException(code, reply)
        client.sock.settimeout(300)
        for part in message_parts(job):
            client.send(part)
        # Erst mit dem abschließenden Punkt kann der Server die Mail annehmen.
        try:
            client.send(b".\r\n")
            code, reply = client.getreply()
        except (OSError, smtplib.SMTPException):
            return "uncertain", "Abschlussbestätigung ausgeblieben. Doppelzustellung möglich."
        if code == 250:
            return "accepted", "SMTP 250"
        if 400 <= code < 600:
            raise smtplib.SMTPResponseException(code, reply)
        return "uncertain", "Unerwartete SMTP-Abschlussantwort."
    finally:
        client.close()


def deliver(config, job):
    try:
        return send(config, job)
    except InputError as exc:
        return "failed", str(exc)
    except smtplib.SMTPAuthenticationError as exc:
        return "failed", f"SMTP-Anmeldung abgelehnt ({exc.smtp_code})."
    except smtplib.SMTPResponseException as exc:
        return "failed", f"SMTP {exc.smtp_code} – Server hat den Versand abgelehnt."
    except (OSError, smtplib.SMTPException) as exc:
        return "failed", f"Verbindungs- oder Übertragungsfehler ({type(exc).__name__})."
    except Exception as exc:
        return "failed", f"Auftrag konnte nicht verarbeitet werden ({type(exc).__name__})."


def report(job):
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.lib.utils import simpleSplit
    try:
        from pypdf import PdfWriter, PdfReader
    except ImportError:
        from PyPDF2 import PdfWriter, PdfReader

    font = "Helvetica"
    fontfile = Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf")
    if fontfile.exists():
        font = "DejaVuSans"
        if font not in pdfmetrics.getRegisteredFontNames():
            pdfmetrics.registerFont(TTFont(font, str(fontfile)))
    files = json.loads(job["files"])
    folder = STATE / job["batch"]
    finished = datetime.fromtimestamp(job["finished"], ZoneInfo("Europe/Berlin"))
    with tempfile.TemporaryDirectory(dir=STATE) as scratch:
        cover = Path(scratch) / "bericht.pdf"
        doc = canvas.Canvas(str(cover), pagesize=A4)
        doc.setTitle("KIM-Sendebericht")
        doc.setFont("Helvetica-Bold", 19)
        doc.drawString(44, 785, "KIM-Sendebericht")
        y = 751

        def field(label, value):
            nonlocal y
            for line in simpleSplit(f"{label}  {value}", font, 10, 500):
                # Lange Dateinamen und Message-IDs dürfen nicht abgeschnitten werden.
                while line:
                    count = min(len(line), 140)
                    while count > 1 and pdfmetrics.stringWidth(line[:count], font, 10) > 500:
                        count -= 1
                    if y < 50:
                        doc.showPage()
                        y = 790
                    doc.setFont(font, 10)
                    doc.drawString(44, y, line[:count])
                    line = line[count:]
                    y -= 15
            y -= 5

        field("Auftrag", job["id"])
        if job["retry_of"]:
            field("Wiederholung von", job["retry_of"])
        field("Zeitpunkt", finished.strftime("%d.%m.%Y %H:%M:%S %Z"))
        field("Status", RESULTS[job["state"]])
        field("Details", job["detail"])
        field("Absender", job["sender"])
        field("Empfänger", f"{job['name']}  {job['recipient']}")
        field("Betreff", job["subject"])
        field("Message-ID", message_id(job))
        field("Quelle", job["source"])
        for item in files:
            field("PDF", item["name"])
            field("SHA-256", item["sha256"])
        field("Nachricht", job["body"])
        doc.save()

        combined = Path(scratch) / "gesamt.pdf"
        try:
            writer = PdfWriter()
            for pdf in [cover, *(folder / f"{i}.pdf" for i in range(len(files)))]:
                for page in PdfReader(str(pdf)).pages:
                    writer.add_page(page)
            with combined.open("wb") as stream:
                writer.write(stream)
            output = combined
        except Exception:
            # Auch geschützte oder beschädigte Anhänge erhalten ein Protokoll.
            output = cover
        output.replace(STATE / f"{job['id']}.pdf")


JOB_SQL = """SELECT d.*, b.source, b.files, b.sender, b.subject, b.body
             FROM deliveries d JOIN batches b ON d.batch=b.id """


def finish(db, job, state, detail):
    """Ergebnis und ggf. genau einen Folgeauftrag gemeinsam sichern."""
    now = int(time.time())
    with db:
        if state == "uncertain" and job["retry_of"] is None:
            followup = db.execute("""INSERT INTO deliveries(batch,recipient,name,created,retry_of)
                                    VALUES (?,?,?,?,?)""",
                                  (job["batch"], job["recipient"], job["name"], now, job["id"]))
            detail += f" Automatische Wiederholung als #{followup.lastrowid}."
        db.execute("UPDATE deliveries SET state=?,detail=?,finished=? WHERE id=?",
                   (state, detail, now, job["id"]))


def recover(db):
    for job in db.execute("SELECT * FROM deliveries WHERE state='sending'").fetchall():
        finish(db, job, "uncertain", "Dienst beim Versand unterbrochen. Doppelzustellung möglich.")


def process_next(db, config):
    job = db.execute(JOB_SQL + "WHERE state='queued' ORDER BY d.id LIMIT 1").fetchone()
    if not job:
        return False
    with db:
        db.execute("UPDATE deliveries SET state='sending' WHERE id=?", (job["id"],))
    finish(db, job, *deliver(config, job))
    return True


def pending_reports(db):
    jobs = db.execute(JOB_SQL + "WHERE finished IS NOT NULL AND report=0").fetchall()
    for job in jobs:
        try:
            report(job)
            with db:
                db.execute("UPDATE deliveries SET report=1 WHERE id=?", (job["id"],))
        except Exception as exc:
            print(f"KIM-Bericht #{job['id']} ausstehend ({type(exc).__name__})", file=sys.stderr)


def run_worker(db):
    config = json.loads(ACCOUNT.read_text())
    with (STATE / "worker.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        recover(db)
        next_report = 0
        while True:
            sent = process_next(db, config)
            if sent or time.monotonic() >= next_report:
                pending_reports(db)
                next_report = time.monotonic() + 60
            if not sent:
                time.sleep(2)


def main():
    os.umask(0o007)
    action = sys.argv[1]
    if action == "search":
        return search(json.loads(DIRECTORY.read_text()), json.load(sys.stdin)["query"])
    with contextlib.closing(connect_db()) as db:
        if action == "init":
            initialize(db)
        elif action == "worker":
            run_worker(db)
        elif action == "submit":
            return submit(db, json.load(sys.stdin))
        elif action == "retry":
            return retry(db, json.load(sys.stdin))
        else:
            raise InputError("Unbekannte KIM-Aktion.")


if __name__ == "__main__":
    if sys.argv[1] in ("worker", "init"):
        main()
    else:
        try:
            print(json.dumps({"result": main()}))
        except InputError as error:
            print(json.dumps({"error": str(error)}))
        except sqlite3.IntegrityError:
            print(json.dumps({"error": "Auftrag bereits erfasst. Bitte Sendeprotokoll prüfen."}))
        except Exception:
            message = ("TI-Verzeichnis nicht erreichbar. LDAPS und Zertifikat prüfen."
                       if sys.argv[1] == "search" else "KIM-Auftrag konnte nicht übernommen werden.")
            print(json.dumps({"error": message}))
