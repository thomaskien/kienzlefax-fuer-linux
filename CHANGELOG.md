# KienzleFax – Changelog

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
