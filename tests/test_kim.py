"""Lokale KIM-Abnahme mit synthetischen Dokumenten und einem TLS-Testserver."""
import email
from email import policy
import hashlib
import importlib.util
import json
from pathlib import Path
import re
import shutil
import socketserver
import ssl
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "installer-modular/kienzlekim.py"
spec = importlib.util.spec_from_file_location("kim", SCRIPT)
kim = importlib.util.module_from_spec(spec)
spec.loader.exec_module(kim)


class LocalMail(socketserver.StreamRequestHandler):
    def handle(self):
        self.wfile.write(b"220 loopback\r\n")
        for line in self.rfile:
            if line.startswith(b"ehlo"):
                self.wfile.write(b"250-test\r\n250 AUTH PLAIN\r\n")
            elif line.startswith(b"AUTH "):
                self.server.auth += 1
                self.wfile.write(b"235 OK\r\n")
            elif line.startswith(b"rcpt "):
                self.server.envelopes.append(line)
                self.wfile.write(b"550 rejected\r\n" if b"fail@" in line else b"250 OK\r\n")
            elif line.startswith(b"DATA"):
                self.wfile.write(b"354 go\r\n")
                data = []
                for item in self.rfile:
                    if item == b".\r\n":
                        break
                    data.append(item)
                self.server.messages.append(email.message_from_bytes(b"".join(data), policy=policy.default))
                if b"unknown@" in self.server.envelopes[-1]:
                    return
                self.wfile.write(b"250 OK\r\n")
            else:
                self.wfile.write(b"250 OK\r\n")


class KimTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.inbox = self.root / "incoming/kim1"
        self.inbox.mkdir(parents=True)
        kim.STATE = self.root / "state"
        kim.STATE.mkdir()
        kim.SOURCES = self.root / "config/sources.json"
        kim.SOURCES.parent.mkdir()
        kim.SOURCES.write_text(json.dumps({"schema_version": 1, "default_source": "kim1",
            "sources": [{"id": "kim1", "label": "KIM-Drucker 1", "path": str(self.inbox),
                         "kind": "kim_printer", "enabled": True, "sendable": True, "order": 10}]}))
        kim.DIRECTORY = self.root / "directory.json"
        kim.DIRECTORY.write_text(json.dumps({"sender": "sender@example.invalid"}))
        self.db = kim.connect_db()
        self.addCleanup(self.db.close)
        kim.initialize(self.db)
        self.request = {"src": "kim1", "subject": "Befund für Test", "body": "Grüße\n.Test",
                        "files": ["Test ü.pdf"], "recipients": [
                            {"number": user + "@example.invalid", "name": user}
                            for user in ("ok", "fail", "unknown", "ok")]}
        self.pdf = self.inbox / self.request["files"][0]
        self.pdf.write_bytes(b"%PDF-1.4\ntest\n")

    def test_submit_rolls_back_and_rejects_wrong_source(self):
        with self.assertRaises(kim.InputError):
            kim.submit(self.db, dict(self.request, src="fax1"))
        with self.assertRaises(FileNotFoundError):
            kim.submit(self.db, dict(self.request, files=[self.pdf.name, "missing.pdf"]))
        self.assertTrue(self.pdf.exists())
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM deliveries").fetchone()[0], 0)
        self.assertEqual(list(kim.STATE.glob("*/")), [])

    def test_recover_and_retry(self):
        self.assertEqual(kim.submit(self.db, self.request), 3)
        self.db.execute("UPDATE deliveries SET state='sending' WHERE id=2")
        kim.recover(self.db)
        with self.assertRaises(kim.InputError):
            kim.retry(self.db, {"id": 2, "confirm": True})
        self.assertEqual([tuple(row) for row in self.db.execute(
            "SELECT state,retry_of FROM deliveries ORDER BY id")],
            [("queued", None), ("uncertain", None), ("queued", None), ("queued", 2)])
        self.db.execute("UPDATE deliveries SET state='sending' WHERE id=4")
        kim.recover(self.db)
        self.assertEqual(self.db.execute("SELECT count(*) FROM deliveries").fetchone()[0], 4)
        with self.assertRaises(kim.InputError):
            kim.retry(self.db, {"id": 4})
        kim.retry(self.db, {"id": 4, "confirm": True})
        with self.assertRaises(kim.InputError):
            kim.retry(self.db, {"id": 4, "confirm": True})

    def server(self, handler):
        key = self.root / "key.pem"
        cert = self.root / "cert.pem"
        subprocess.run(["openssl", "req", "-x509", "-nodes", "-newkey", "rsa:2048",
                        "-subj", "/CN=localhost", "-days", "1", "-out", cert, "-keyout", key],
                       capture_output=True, check=True)
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(cert, key)
        server = socketserver.TCPServer(("127.0.0.1", 0), handler)
        server.socket = context.wrap_socket(server.socket, server_side=True)
        server.messages, server.envelopes, server.auth = [], [], 0
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        config = {"sender": "sender@example.invalid", "host": "127.0.0.1",
                  "port": server.server_address[1], "user": "test#context", "password": "test",
                  "pin": hashlib.sha256(ssl.PEM_cert_to_DER_cert(cert.read_text())).hexdigest()}
        return server, config

    @unittest.skipUnless(importlib.util.find_spec("reportlab") and importlib.util.find_spec("pypdf"),
                         "Für den TLS-/PDF-Test reportlab und pypdf installieren")
    def test_per_recipient_tls_delivery_and_pdf(self):
        from reportlab.pdfgen import canvas
        from pypdf import PdfReader
        pdf = canvas.Canvas(str(self.pdf))
        pdf.drawString(40, 750, "Dokument zum Test")
        pdf.save()
        attachment = self.pdf.read_bytes()
        other = self.inbox / "Zusatz.pdf"
        other.write_bytes(attachment)
        self.request["files"].append(other.name)
        self.assertEqual(kim.submit(self.db, self.request), 3)
        self.assertFalse(self.pdf.exists())
        server, config = self.server(LocalMail)
        first = self.db.execute(kim.JOB_SQL).fetchone()
        self.assertEqual(kim.deliver(dict(config, pin="0"*64), first)[0], "failed")
        self.assertEqual(server.auth, 0)
        for _ in range(4):
            self.assertTrue(kim.process_next(self.db, config))
        self.assertFalse(kim.process_next(self.db, config))
        self.assertEqual([x[0] for x in self.db.execute("SELECT state FROM deliveries ORDER BY id")],
                         ["accepted", "failed", "uncertain", "uncertain"])
        self.assertEqual(server.auth, 4)
        self.assertEqual(len(server.messages), 3)
        for msg, user in zip(server.messages, ("ok", "unknown", "unknown")):
            self.assertEqual(str(msg["To"]), user + "@example.invalid")
            self.assertEqual(msg["X-KIM-Dienstkennung"], "eNachricht;Lieferung;V2.1")
            self.assertEqual(msg["Subject"], self.request["subject"])
            self.assertEqual(msg.get_body().get_content().splitlines(), ["Grüße", ".Test"])
            self.assertEqual([part.get_payload(decode=True) for part in msg.iter_attachments()],
                             [attachment, attachment])
        with patch.object(kim, "report", side_effect=OSError()):
            kim.pending_reports(self.db)
        kim.recover(self.db)
        self.assertFalse(kim.process_next(self.db, config))
        kim.pending_reports(self.db)
        for i, status in enumerate([*kim.RESULTS.values(), kim.RESULTS["uncertain"]], 1):
            report = PdfReader(str(kim.STATE / f"{i}.pdf"))
            self.assertEqual(len(report.pages), 3)
            self.assertIn(status, report.pages[0].extract_text())
            self.assertIn("Dokument zum Test", report.pages[1].extract_text())
        kim.retry(self.db, {"id": 2})
        kim.process_next(self.db, config)
        self.assertEqual(len(server.envelopes), 5)
        self.assertIn(b"fail@", server.envelopes[-1])

    @unittest.skipUnless(importlib.util.find_spec("ldap3"), "python3-ldap3 fehlt")
    def test_ldaps_lookup_and_pin(self):
        from ldap3.protocol.rfc4511 import LDAPMessage
        from pyasn1.codec.ber import encoder, decoder
        from pyasn1.type import univ

        class Directory(socketserver.BaseRequestHandler):
            def handle(self):
                for response_type in ("bindResponse", "searchResDone"):
                    data = self.request.recv(8192)
                    if not data:
                        return
                    # LDAP-Filter sind rekursiv. Hier reicht die Nachrichten-ID aus dem Umschlag.
                    fields, _ = decoder.decode(data, asn1Spec=univ.SequenceOf(componentType=univ.Any()))
                    message_id = int(decoder.decode(bytes(fields[0]))[0])
                    response = LDAPMessage()
                    response["messageID"] = message_id
                    if response_type == "searchResDone":
                        self.server.messages.append(data)
                        entry = LDAPMessage()
                        entry["messageID"] = message_id
                        item = entry["protocolOp"]["searchResEntry"]
                        item["object"] = "cn=Test,dc=data,dc=vzd"
                        for index, (key, values) in enumerate([
                                ("mail", ["a@example.invalid", "b@example.invalid"]),
                                ("displayName", ["Testpraxis"]), ("localityName", ["Berlin"])]):
                            item["attributes"][index]["type"] = key
                            for pos, value in enumerate(values):
                                item["attributes"][index]["vals"][pos] = value
                        self.request.sendall(encoder.encode(entry))
                    else:
                        self.server.auth += 1
                    result = response["protocolOp"][response_type]
                    result["resultCode"] = 0
                    result["matchedDN"] = ""
                    result["diagnosticMessage"] = ""
                    self.request.sendall(encoder.encode(response))

        server, config = self.server(Directory)
        with self.assertRaises(Exception):
            kim.search(dict(config, pin="0"*64), "Test")
        self.assertEqual(server.auth, 0)
        hits = kim.search(config, "Test*)(mail=*)")
        self.assertEqual(server.auth, 1)
        self.assertIn(b"dc=data,dc=vzd", server.messages[0])
        self.assertEqual({row["address"] for row in hits}, {"a@example.invalid", "b@example.invalid"})
        self.assertEqual(hits[0]["place"], "Berlin")
        self.assertEqual(hits[0]["name"], "Testpraxis")

    @unittest.skipUnless(shutil.which("php"), "PHP CLI fehlt")
    def test_web_dialog_and_submission(self):
        script = self.root / "kim.py"
        script.write_text(SCRIPT.read_text().replace("/var/lib/kienzlekim", str(kim.STATE))
                          .replace("/etc/kienzlekim/directory.json", str(kim.DIRECTORY))
                          .replace("/srv/kienzlefax/config/sources.json", str(kim.SOURCES)))
        web = self.root / "web.php"
        web.write_text((ROOT / "kienzlefax.php").read_text().replace("/srv/kienzlefax", str(self.root))
                       .replace("/var/lib/kienzlekim", str(kim.STATE))
                       .replace("/usr/bin/python3", sys.executable)
                       .replace("/usr/local/bin/kienzlekim.py", str(script)))

        def call(view="", data=None, src="kim1"):
            code = """session_save_path($argv[1]); session_id("testkim");
            $_GET = ["view"=>$argv[2],"src"=>$argv[4]]; $_POST = json_decode(stream_get_contents(STDIN),true);
            require $argv[3];"""
            result = subprocess.run(["php", "-r", code, str(self.root), view, str(web), src],
                                    input=json.dumps(data or {}), text=True, capture_output=True, check=True)
            self.assertEqual(result.stderr, "")
            return result.stdout

        html = call()
        self.assertIn("KIM senden", html)
        self.assertIn('name="selection_complete"', html)
        self.assertNotIn("Fax beauftragen", html)
        self.assertNotIn("Sendeprotokoll Fax", html)
        token = re.search('name="token" value="([a-f0-9]+)"', html)[1]
        call("kim-templates", dict(action="kim_template_save", label="Text </script>", value="Hallo", token=token))
        call("kim-favorites", dict(action="kim_favorite_save", label="Testname",
                                   value="ok@example.invalid", token=token))
        html = call()
        self.assertIn("Testname", html)
        self.assertIn("Text &lt;/script&gt;", html)
        self.assertNotIn("Text </script>", html)
        if shutil.which("node"):
            for code in re.findall(r"<script>(.*?)</script>", html, re.S):
                subprocess.run(["node", "--check"], input=code, text=True, check=True)
        fake = dict(self.request, action="kim_submit", token="0"*64)
        self.assertIn("ungültig", call(data=fake))
        self.assertIn("Auswahl unvollständig", call(data=dict(fake, token=token)))
        self.assertTrue(self.pdf.exists())
        self.assertEqual(call(data=dict(fake, token=token, selection_complete="1")), "")
        self.assertFalse(self.pdf.exists())
        self.assertEqual(call("kim-log").count("Befund für Test"), 3)
        self.assertIn("Keine Einträge", call("kim-errors"))
        with self.db:
            self.db.execute("UPDATE deliveries SET state='uncertain',finished=1 WHERE id=1")
        self.assertIn("Doppelzustellung", call("kim-errors"))
        call("kim-errors", dict(action="kim_retry", token=token, id=1, confirm="on"))
        self.assertIn("Keine Einträge", call("kim-errors"))
        self.assertIn("Wiederholung von #1", call("kim-log"))
        config = json.loads(kim.SOURCES.read_text())
        for folder in ("staging", "queue", "processing", "sendeberichte",
                       "sendefehler/eingang", "sendefehler/berichte", "fax1"):
            (self.root / folder).mkdir(parents=True)
        for src, kind in (("fax1", "fax_printer"), ("sendefehler", "failed_inbox")):
            config["sources"].append(dict(id=src, kind=kind, path=str(self.root / src)))
        kim.SOURCES.write_text(json.dumps(config))
        fax, choice = call(src="fax1"), call()
        for page in fax, choice:
            for entry in ("Sendefehler KIM", "Sendefehler Fax", "Sendeprotokoll KIM", "Sendeprotokoll Fax"):
                self.assertIn(entry, page)
        self.assertIn("Fax beauftragen", fax)
        self.assertNotIn("KIM senden", fax)
        self.assertNotIn("Testname", fax)
        self.assertNotIn("Fax beauftragen", choice)
        self.assertIn("Testname", choice)


if __name__ == "__main__":
    unittest.main()
