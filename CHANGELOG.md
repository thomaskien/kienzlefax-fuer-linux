# KienzleFax – Changelog

## 3.5.8 · 21. Dezember 2026

- **Faxwahl je Provider.** Für deutsche Faxziele verwendet Telekom-Festnetz jetzt `+49…`. Die Weboberfläche nimmt weiterhin `0…`, `0049…`, `+49…` und `49…` an. Bei 1&1, voip2gsm und den übrigen Providern bleibt die bisherige Wahlweise erhalten.
- **Mehrere Faxleitungen.** Der Provider des unter **2 → S** ausgewählten Standardabsenders bestimmt das Zielformat. Die Wahlregeln der Telefonie unter **3 → W** sind davon unabhängig.
- **Update von 3.5.7.** Auch auf reinen Faxanlagen gleicht `--update` den Faxausgang bei freier Anlage ab. Der Installer prüft den geladenen Rufplan und stellt bei einem Fehler den vorherigen Stand wieder her. Faxempfang, Absenderrufnummer und SIP-Anmeldung bleiben unverändert.

[Installationspaket](https://github.com/thomaskien/kienzlefax-fuer-linux/releases/download/v3.5.8/kienzlefax-3.5.8.tar.gz) · [SHA-256-Prüfsumme](https://github.com/thomaskien/kienzlefax-fuer-linux/releases/download/v3.5.8/kienzlefax-3.5.8.tar.gz.sha256) · [Anleitung](readme.md#rufnummern-wahlregeln-und-zugriffsschutz)

## 3.5.7 · 20. Dezember 2026

KienzleFax 3.5.7 behebt einen Fehler bei ausgehenden Anrufen über Telekom-Festnetz. Der Anschluss konnte deutsche Rufnummern im Format `49…` ohne Plus mit `404 Not Found` ablehnen.

- **Wahlregeln je Anschluss.** Im Fachmenü unter **3 → W** lässt sich für die Hauptleitung und eine separate Ausgangsleitung jeweils `+49…`, `0…` oder `49…` wählen. Die Provider-Vorgabe lässt sich jederzeit wiederherstellen.
- **Providerwechsel.** Telekom-Festnetz verwendet für deutsche Ziele standardmäßig `+49…`, voip2gsm weiterhin `0…`. Bei einem Providerwechsel passt der Installer automatisch gesetzte Vorgaben an. Eigene Einstellungen bleiben erhalten. Die Standardwahl über 1&1, Faxversand, Absenderrufnummern, Sperr- und Notrufregeln bleiben unverändert.
- **Handy-Nebenstellen.** Auf Anlagen mit KienzleFon prüft der Installer auch die im Rufplan gespeicherten Mobilziele. So korrigiert er ein veraltetes Format sowohl für Anrufe zur Handy-Nebenstelle als auch für den Rückruf der App.
- **Update von 3.5.6.** Bei freier Anlage gleicht `--update` die Wahlregeln ab. Einen geänderten Rufplan lädt der Installer neu und prüft die Mobilziele. Bei einem Fehler stellt er den vorherigen Stand wieder her. Wurde KienzleFon erst nachträglich installiert, lässt sich der Abgleich über **3 → W** mit **Enter** erneut starten.

[Installationspaket](https://github.com/thomaskien/kienzlefax-fuer-linux/releases/download/v3.5.7/kienzlefax-3.5.7.tar.gz) · [SHA-256-Prüfsumme](https://github.com/thomaskien/kienzlefax-fuer-linux/releases/download/v3.5.7/kienzlefax-3.5.7.tar.gz.sha256) · [Anleitung](readme.md#rufnummern-wahlregeln-und-zugriffsschutz)

## 3.5.6 · 19. Dezember 2026

- **Telefonie-Anschlüsse.** Unter Punkt 3 lässt sich eine separate Ausgangsleitung mit Rufnummer, Provider und SIP-Zugang einrichten, ändern oder entfernen. Nach dem Entfernen übernimmt die Hauptleitung wieder ausgehende Gespräche. Eine reine Änderung der Hauptnummer lässt den separaten Ausgang bestehen.
- **KienzleFon.** Die Telefoniekonfiguration und der Asterisk-Rufplan werden gemeinsam aktualisiert. Nebenstellen, Direktwahlen, Rufverteilung und KIM bleiben erhalten.
- **SMB und Web.** Bei der Ersteinrichtung und über Punkt 6 lassen sich die bisherigen SMB-Gastordner und die Weboberfläche unabhängig schützen. Beide verwenden dasselbe Konto. Benutzername und Passwort lassen sich nachträglich ändern. Die Webanmeldung läuft über HTTPS.
- **Getrennte Freigaben.** Individuell geschützte Ordner bleiben separat. `sendeberichte` bleibt auf `admin` beschränkt. Der optionale Installationsbericht bleibt in `fax-eingang`. Drucker behalten ihre bisherigen Einstellungen.
- **Prüfung und Rücknahme.** Der Installer prüft die Freigaben mit und ohne Anmeldung. Scheitert eine Änderung über Punkt 6, stellt er die vorherigen Zugangseinstellungen wieder her. Ein reines Softwareupdate ändert die Zugangseinstellungen nicht.

## 3.5.5 · 19. Dezember 2026

- **Faxnummern verwalten.** Die vorhandene Faxnummer wird als erste Leitung übernommen. Weitere Leitungen erhalten eigene SIP-Zugänge und Provider. Empfang und Versand sind je Nummer getrennt schaltbar. Alle nutzen denselben Faxeingang und dieselben Kanalgrenzen. Ein Standardabsender gilt für alle Versandwege.
- **Hauptnummern ändern.** Fax und Telefonie lassen sich im Fachmenü gemeinsam ändern, auch mit KienzleFon. Die separate Ausgangsleitung, Nebenstellen, Direktwahlen und Rufverteilung bleiben erhalten. Die maximale Zahl wartender Anrufer lässt sich getrennt anpassen.
- **KIM beibehalten.** „Vollständiges Kienzlefax“ übernimmt vorhandenes KIM samt Zugangsdaten und Zertifikatsbindungen. Bei der Ersteinrichtung ist KIM optional. Das Abschalten erfordert eine ausdrückliche Bestätigung.
- **Übernahme prüfen.** Vor dem Speichern prüft der Installer die Rufnummern und zeigt die geplanten Änderungen an. Bei belegten Kanälen verschiebt er die Übernahme. Schlägt die Aktivierung fehl, versucht er, die gesicherten Dateien und Rufwege wiederherzustellen.

## 3.5.4 · 15. Dezember 2026

Seit dem letzten GitHub-Release 3.5.2 sind der KIM-Versand, die Telekom-SIP-Vorlage und die gemeinsame Modulschnittstelle hinzugekommen. Die Änderungen aus dem lokalen Zwischenstand 3.5.3 sind in diesem Paket enthalten.

- **Modulschnittstelle 1 ab Universalinstaller 1.13.** Das Paket unterstützt alle sieben Kombinationen von Fax, KIM und Telefoniebasis. Der direkte Start ohne Parameter öffnet weiterhin das eigenständige Menü.
- **Bestandsschutz.** `--update` übernimmt die bisherigen Rollen, SIP-Netzfreigaben, Rufwege, Drucker und Dienstzustände. Asterisk wird dabei weder neu gebaut noch neu gestartet. Bei belegten Kanälen oder laufendem KIM-Versand meldet der Installer Code 4. Das Update kann später erneut gestartet werden.
- **Wiederherstellung.** Vor der Aktivierung sichert der Installer die Programmdateien. Scheitert die Aktivierung, stellt er den vorherigen Stand und die Dienstzustände wieder her. Nach einer Unterbrechung stößt ein erneuter Aufruf mit `--update` die Wiederherstellung an. Code 5 bestätigt die Rücknahme. Bei Code 6 ist die Anlage zu prüfen.
- **Rollenwechsel.** `--konfigurieren` ergänzt auf Wunsch weitere Funktionen. Das Abschalten einer Funktion im Menü erfordert eine eigene Bestätigung. Die Praxisqueue einer vorhandenen KienzleFon-Anbindung bleibt geschützt.
- **Paket und Status.** `modul.json` beschreibt den Installer und seine Funktionen. `--status` meldet den lokalen Bestand als JSON. Nach erfolgreicher Funktionsprüfung schreibt der Installer die technischen Metadaten atomar nach `/var/lib/kienzle/kienzlefax.json`.

Für den Universalinstaller die Dateien `kienzlefax-3.5.4.tar.gz` und `kienzlefax-3.5.4.tar.gz.sha256` zusammen im Verzeichnis `pakete/` ablegen. Die [Anleitung zu Installation und Update](readme.md#modulschnittstelle-1-ab-kienzlefax-354) beschreibt auch die Erkennung älterer Installationen.

## 3.5.3 · Lokaler Zwischenstand vom 13. Dezember 2026

- **KIM-Versand.** Eigene KIM-Drucker und PDF-Ordner öffnen den KIM-Dialog. Empfänger lassen sich im TI-Verzeichnis suchen, als Praxisfavoriten speichern oder direkt eintragen. Textvorlagen liefern Betreff und Nachricht.
- **Nachvollziehbarkeit.** Jede Adresse erhält eine eigene Nachricht mit den ausgewählten PDFs. Fax und KIM haben getrennte Protokolle und Fehlerlisten. Jeder KIM-Versuch erhält einen PDF-Bericht. Bei unklarer Annahme folgt einmalig ein automatischer Wiederholungsversuch. Dadurch sind Doppelzustellungen möglich.
- **Installation.** Der Hauptinstaller unterstützt KIM allein, mit Fax und mit der Telefoniewarteschlange ohne Faxnummer. SMTP und LDAPS benötigen eine Bestätigung der Zertifikate bei der Einrichtung und bei Zertifikatswechseln.
- **Telekom.** Das SIP-Profil für Fax und Telefonie trennt die internationale Rufnummer von der anschlussbezogenen Anmeldung oder der Anmeldung mit E-Mail-Alias.

## 3.5.2 · 1. Dezember 2026

- **Faxdrucker über IPP.** Alle Clients, die den Faxserver laut Firewall auf TCP-Port 631 erreichen dürfen, können die Druckerliste abrufen und drucken. Das gilt auch für Windows und macOS über WireGuard. Für den ersten Drucker lautet die Adresse `ipp://SERVER:631/printers/fax1`. Die separaten CUPS-Regeln für die Administration bleiben erhalten.
- **DynDNS für SIP und Medien.** Bei einem konfigurierten öffentlichen Hostnamen aktualisiert Asterisk die externe Adresse alle 300 Sekunden. Das gilt für UDP und 1&1-TLS sowie im reinen Telefoniebetrieb. Der Installer prüft, ob Asterisk die Adressen tatsächlich überwacht.
- **SIP-Registrierung beim Update.** Am Ende des Installerlaufs prüft KienzleFax die von ihm eingerichteten Providerleitungen und meldet fehlende Registrierungen erneut an. Bleibt die Störung nach 30 Sekunden bestehen, startet der Installer Asterisk einmal neu und prüft das Ergebnis. **Erforderliche Neustarts trennen aktive Gespräche, wartende Anrufer und laufende Faxverbindungen.** Die Registrierungsprüfung ist auf den Installerlauf begrenzt.
- **Gemeinsame Versionsnummer.** Installer und Weboberfläche verwenden 3.5.2. Der Paketbau prüft die Versionsangabe im PHP-Dateikopf und im sichtbaren Footer.
- **Faxabbruch.** Die Korrekturen aus dem lokalen Zwischenstand 3.5.1 sind enthalten. Weboberfläche, Worker und AGI verarbeiten Abbruchwünsche auch bei älteren Jobdateien. Gleichzeitige Abschlussmeldungen bleiben erhalten. Beim Update stoppt der Installer den Worker auch während eines automatischen Wiederanlaufs.

Beim Update über den Online-Bootstrap die angebotenen Aktualisierungen für `pjsip-provider.sh`, `telefonie-queue.sh`, `worker.sh`, `agi.sh` und `kienzlefax.php` bestätigen. Bei Nutzung des WireGuard-Folgeinstallers auch `wireguard-installer.sh` aktualisieren. Das Releasepaket enthält diese Dateien bereits.

## 3.5.0 · 25. November 2026

- Providerprofile für voip2gsm und Fonial/Plusnet lassen sich getrennt für Fax, eingehende Telefonie und eine separate Ausgangsleitung wählen.
- Das Installationspaket unterstützt Vollinstallation, reine Telefoniewarteschlange und die Rollenübergabe des Universalinstallers. Ein Asterisk-Neubau umfasst in beiden Betriebsarten die Faxmodule.

Die älteren Einträge stehen im [vollständigen Installer-Changelog](installer-modular/kienzlefax-install-modular.sh).
