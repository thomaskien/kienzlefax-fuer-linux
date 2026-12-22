# KienzleFax und Telefoniewarteschlange

**Faxserver und optionale Asterisk-Telefoniewarteschlange für Arztpraxen und andere kleine Einrichtungen**

**Installer und Weboberfläche** 3.5.8 · **Zielsystem** Debian Linux · **Telefonie** Asterisk/PJSIP

[Changelog](CHANGELOG.md) · [Veröffentlichte Installationspakete auf GitHub](https://github.com/thomaskien/kienzlefax-fuer-linux/releases)

https://www.kienzlefax.de

- läuft einfach in einer VM auf dem server
- alles open source und unter linux
- angebunden per SIP direkt an die eigene nummer
- optimal für den workflow von arztpraxen
- stabiler empfang und senden
- voll anpassbar
- papierfreies fax: ende der zettelwirtschaft
- optimale lesbarkeit der wichtigen befunde da nicht z.B "mal wieder bei fast leerem toner ausgedruckt und anschließend gefaxt" wird
- clients drucken einfach auf einem freigegebenen windows-drucker aus (geht von windows, linux, mac, ega)
- separater faxdrucker für jeden arbeitsplatz
- wenn der server läuft absichern nicht vergessen: sichere passwörter, ssh-mit key usw

## Installation

Als `root` im gewünschten Arbeitsverzeichnis:

```bash
wget https://raw.githubusercontent.com/thomaskien/kienzlefax-fuer-linux/main/kienzlefax-installer.sh
chmod +x kienzlefax-installer.sh
./kienzlefax-installer.sh
```

Der Bootstrap lädt den modularen Hauptinstaller. Grundoptionen werden in
`/etc/kienzlefax-installer.env` gespeichert; die Datei enthält Passwörter und hat den Modus `0600`.
Bei einem erneuten Lauf können vorhandene Optionen weiterverwendet werden. Die Asterisk-Dateien
werden anschließend erneut aus der ENV erzeugt, auch wenn keine Remote-Module aktualisiert werden.
Lokale SIP-Passwörter für Telefon-Nebenstellen bleiben bei erneuter Konfiguration standardmäßig
erhalten; neue Passwörter werden nur nach expliziter Rückfrage erzeugt.
Für 1&1 stehen getrennte UDP- und TLS-Templates zur Verfügung. Bei aktivierter Telefoniewarteschlange
kann außerdem ein separater WireGuard-Telefonie-Installer für die Ausführung im Anschluss gewählt werden.

### Rufnummern, Wahlregeln und Zugriffsschutz

Eine Anlage mit älterem Stand zuerst mit dem lokalen Paket 3.5.8 aktualisieren.
Anschließend im Universalinstaller **Kienzlefax / KIM → Konfigurieren**
wählen oder im entpackten KienzleFax-Verzeichnis die beiden Schritte einzeln ausführen.

```bash
bash ./kienzlefax-installer.sh --update
bash ./kienzlefax-installer.sh --konfigurieren
```

Bei bereits installiertem 3.5.8 genügt der zweite Aufruf. Das Fachmenü
erscheint auch beim direkten Start auf einer eingerichteten Anlage.
Die verfügbaren Punkte hängen von den installierten Funktionen ab.

| Auswahl | Funktion |
|---|---|
| 1 | Vollständige Konfiguration und Betriebsartwahl |
| 2 | Faxnummern hinzufügen, bearbeiten, entfernen und Standardabsender festlegen |
| 3 | Telefonie-Anschlüsse und SIP-Zielformate konfigurieren |
| 4 | KIM einrichten, bearbeiten oder mit ausdrücklicher Bestätigung deaktivieren |
| 5 | Maximale Zahl wartender Anrufer in der Praxisqueue ändern |
| 6 | SMB- und Web-Passwortschutz konfigurieren |
| 0 | Zurück ohne Änderungen |

**Fax- und Telefonie-Hauptnummer zusammen ändern.** Unter **2** mit **B**
Leitung **1** bearbeiten. Mit **W** zur Übersicht wechseln, dort **3** wählen
und mit **H** die Hauptnummer ändern. Erst **J** übernimmt beide Änderungen.
KIM bleibt dabei unverändert. Eine separate Telefonie-Ausgangsleitung,
Nebenstellen und KienzleFon-Direktwahlen bleiben erhalten. Zum Abgleich mit
der KienzleFon-Konfiguration wird Python ab 3.11 benötigt.

**Separate Ausgangsleitung.** Unter **3 → A** einen eigenen Provider,
die Rufnummer und die SIP-Anmeldedaten für ausgehende Telefonate festlegen.
Ist ein Ausgang eingerichtet, bearbeitet **A** genau diesen Anschluss.
Standardmäßig zählen die Gespräche zur Haupt-Kanalgrenze. Eine Ausnahme
erfordert eine zusätzliche Bestätigung. **3 → E** entfernt den separaten
Ausgang nach Bestätigung. Anschließend nutzt die Anlage wieder die Hauptleitung.
**3 → H** ändert nur den Hauptanschluss, wenn der separate Ausgang eingerichtet ist.

**Faxwahl ab 3.5.8.** Für den Versand gilt automatisch der Provider des
Standardabsenders. Unter **2 → S** lässt sich die Faxleitung wechseln.
Die Weboberfläche akzeptiert für deutsche Ziele `0…`, `0049…`, `+49…` und
`49…`. Über Telekom-Festnetz wählt Asterisk daraus `+49…`, über 1&1 und
voip2gsm wie bisher `0…`. Die Faxnummer des Absenders bleibt dabei erhalten.
Das Update übernimmt die neue Wahlregel auch auf reinen Faxanlagen.
Eine erneute Konfiguration ist dafür nicht erforderlich.

**Telefonie-Wahlregeln ab 3.5.7.** Unter **3 → W** die Hauptleitung mit **H** oder
die separate Ausgangsleitung mit **A** wählen. Das Zielformat bestimmt, wie
der Anschluss eine deutsche Zielrufnummer an den Provider übergibt.
Die Absenderrufnummer, die Faxwahl und die Berechtigungen bleiben dabei erhalten.

| Auswahl | Format |
|---|---|
| Enter | Einstellung beibehalten und gespeicherte Mobilziele prüfen |
| 1 | Provider-Vorgabe wiederherstellen |
| 2 | `+49…` (`e164_plus`) |
| 3 | `0…` (`national`) |
| 4 | `49…` (`digits`) |

Telekom-Festnetz verwendet standardmäßig `+49…`, voip2gsm `0…`. Für andere
Anschlüsse einschließlich 1&1 gilt ohne Auswahl die bisherige Wahlweise.
Bei einem Providerwechsel folgen automatische Vorgaben dem neuen Provider.
Eine eigene Auswahl bleibt bestehen, bis sie ausdrücklich geändert wird.
Erst **J** bestätigt die angezeigten Änderungen.

Bei vorhandenem KienzleFon berücksichtigt der Installer die Einträge in
`[wahlregeln].sip_zielformate`. Er verwendet die installierte KienzleFon-Version
zur Prüfung und Erzeugung der Mobilziele. Ein Anruf zur Handy-Nebenstelle und
der Rückruf der App verwenden dasselbe gespeicherte Ziel. Wird KienzleFon
erst später hinzugefügt, unter **3 → W** den Abgleich erneut aufrufen.
Die Auswahl einer eigenen Leitung für den ersten Anruf zum Handy bleibt
Aufgabe von KienzleFon.
Nach dem Wechsel bei einem Testanruf die übermittelte Nummer kontrollieren.

**Zugriffsschutz.** Bei der ersten Einrichtung von Fax oder KIM fragt der
Installer nach dem optionalen Passwortschutz. Später öffnet **6** denselben
Dialog. SMB und Web lassen sich unabhängig schalten. Wird beides aktiviert,
gelten derselbe Benutzername und dasselbe Passwort. Änderungen betreffen beide
aktiven Zugänge. Ein reines Update aktiviert keinen Schutz.

Für den Benutzernamen einen freien Namen mit bis zu 31 Kleinbuchstaben, Ziffern,
Bindestrichen oder Unterstrichen wählen. Das erste Zeichen muss ein Buchstabe sein.
Das Passwort zweimal verdeckt eingeben. Es darf bis zu 72 UTF-8-Byte enthalten,
ohne Leerzeichen am Rand oder Steuerzeichen. Bei einem Wechsel auf den Clients
gespeicherte Zugangsdaten aktualisieren. Ein Neustart des SMB-Dienstes kann
bestehende Verbindungen trennen.

Die Zugangsdaten stehen in `/etc/kienzlefax-installer.env` mit Modus `0600`.
Die Weboberfläche liest nur Benutzername, Passwort-Hash und Hostname aus
`/etc/kienzlefax-webzugang.json`. Zum Anmelden `https://HOSTNAME/kienzlefax.php`
aufrufen. Die Anmeldung gilt auch für Downloads, KIM und Statusabfragen.
Die Webports 80 und 443 dürfen nicht ins Internet weitergeleitet werden.
Bei einer Unterbrechung der Umstellung über Punkt 6 den lokalen Installer
erneut mit `--konfigurieren` starten. Bis zur erfolgreichen Rücknahme die
Sicherung in `/var/lib/kienzlefax-installer/zugriff` aufbewahren.

**Weitere Faxnummern.** Die bisherige Faxnummer wird als Leitung 1 übernommen.
Der Installer verwaltet bis zu 100 Leitungen. Mit **H** einen eigenen
SIP-Zugang hinzufügen. Eingangsnummer, Empfang und
Versand je Leitung festlegen. Mit **S** eine sendefähige Leitung als
Standardabsender wählen. Die Weboberfläche bietet keine Absenderwahl pro Fax.
Alle Leitungen teilen sich Faxeingang, OCR und Kanalgrenzen. **E** entfernt
eine Leitung. Die letzte Faxleitung und mindestens eine sendefähige Leitung
müssen erhalten bleiben. Manuell gepflegte Trunks separat verwalten.

**Übernahme und Prüfung.** Der Installer prüft Überschneidungen. Bei belegten
Kanälen bricht er mit Code 4 ab. Dann den Aufruf wiederholen. Er lädt die
betroffenen Asterisk-Konfigurationen neu und prüft nach SIP-Änderungen die
Registrierungen. Ein erstmals benötigter TLS-Transport erfordert einen
angekündigten Neustart. Bei einer Unterbrechung die Sicherung unter
`/var/lib/kienzlefax-installer/rufnummern` erhalten und den lokalen
Modulinstaller mit `--konfigurieren` erneut starten. Code 5 bestätigt die
Rücknahme. Bei Code 6 die Sicherung und den Anlagenzustand prüfen.
Anschließend jede aktive Empfangsnummer anfaxen, ein Testfax ohne Patientendaten
versenden und die Absendernummer beim Empfänger prüfen. Nach einem Wechsel der
Telefonie-Hauptnummer auch die Praxisqueue und eine Direktwahl anrufen.

### KIM einrichten und testen

„Vollständiges Kienzlefax“ bietet KIM bei der ersten Einrichtung optional an.
Vorhandenes KIM bleibt mit seinen Einstellungen und Zertifikatsbindungen erhalten.
Für Änderungen und Zertifikatswechsel im Fachmenü **4** wählen.

Für die Installation das lokale Paket wie unten beschrieben verwenden. Der
Hauptinstaller fragt nach Absenderadresse, SMTP-Server, Port, vollständigem
SMTP-Benutzernamen mit Aufrufkontext, Passwort und dem LDAP-Server mit Port.
Die Vorgaben sind 10025 für SMTP und 636 für LDAPS. Beide Verbindungen beginnen
direkt mit TLS. Die angezeigten SHA-256-Fingerabdrücke mit den vertrauenswürdigen
Angaben der Gegenstellen abgleichen und einzeln bestätigen. Ein Zertifikatswechsel
erfordert einen neuen Installerlauf. Die Suche verwendet die Basis
`dc=data,dc=vzd` mit anonymer Anmeldung.

1. Ein Testdokument ohne Patientendaten auf `kim1` drucken oder unter
   `pdf-zu-kim` ablegen. Bei mehreren Arbeitsplätzen heißen die Freigaben
   `pdf-zu-kim1`, `pdf-zu-kim2` usw.
2. Die Quelle in der Weboberfläche wählen. Die Adresse über die TI-Suche,
   die gemeinsamen KIM-Favoriten oder direkt eingeben. Weitere Empfänger
   lassen sich wie beim Fax hinzufügen. Die Vorlage über den Betreff auswählen
   und Betreff und Text bei Bedarf bearbeiten.
3. Die ausgewählten PDFs gehen je Adresse in einer eigenen Nachricht an das
   konfigurierte KIM-Clientmodul. Das **Sendeprotokoll KIM** enthält für jeden
   Versuch einen PDF-Bericht. Die SMTP-Bestätigung belegt die Annahme durch
   den Server. Der KIM-Eingang bleibt beim PVS.
4. Bei einer fehlenden Abschlussbestätigung oder einem Abbruch des Dienstes
   während des Versands wiederholt der Dienst den Erstversuch einmal automatisch.
   **Doppelzustellungen sind möglich.** Offene Fälle unter **Sendefehler KIM**
   prüfen und bei Bedarf einzeln erneut senden.

Der Dienst `kienzlekim.service` hält Aufträge, Anhänge, Favoriten, Vorlagen und
Berichte unter `/var/lib/kienzlekim`. Für diesen Datenbestand die Datensicherung
und Speicherbelegung einplanen. Es erfolgt keine automatische Löschung.
Das SMTP-Passwort liegt in der geschützten Installerdatei und in
`/etc/kienzlekim/smtp.json`. Weboberfläche und Freigaben im Praxisnetz schützen.

### Telekom-IP-Festnetz

Für Fax und Telefonie die Rufnummer mit Vorwahl eingeben. Das Profil verwendet
die SIP-ID im Format `+49…` und `tel.t-online.de` als Registrar und Realm.
Die Authentifizierung erfolgt mit `anonymous@t-online.de` ohne Passwort oder
mit der kleingeschriebenen E-Mail-Adresse und dem Passwort des Alias.
Die [Telekom-Hilfe zur SIP-Konfiguration](https://www.telekom.de/hilfe/internet-telefonie/telefonie/voice-over-ip-sip-client)
beschreibt die Anschlussvoraussetzungen und Netzwerkparameter.

### DynDNS für den SIP-Trunk

Bei einem öffentlichen Hostnamen übernimmt Asterisk dessen IPv4-Adresse für die
SIP-Signalisierung und die Medienverbindung. Der Installer aktiviert dafür in
`/etc/asterisk/dnsmgr.conf` die Aktualisierung alle 300 Sekunden. Das gilt auch im
reinen Telefoniebetrieb. Bei einem regulären Update mit 1&1-TLS das Modul
`pjsip-provider.sh` mit aktualisieren, damit UDP und TLS beide Adressen erhalten.

Mit `sudo asterisk -rx 'dnsmgr status'` lassen sich Intervall und Anzahl der
überwachten Einträge prüfen. Meldet ein bestehender Transport nach dem Neuladen
zu wenige Einträge, startet der Installer Asterisk neu und prüft die überwachten Einträge.
Der Hauptinstaller prüft vor einem Neustart die Asterisk-Kanäle. Bei belegten
Kanälen bricht er mit Code 4 ab. Zwischen Prüfung und Neustart neu begonnene
Gespräche und Faxverbindungen können unterbrochen werden.
Am Ende des Installerlaufs prüft das Provider-Modul die eingerichteten
Fax- und Telefonieleitungen. Für ausstehende Registrierungen stößt es eine neue Anmeldung
an. Bleibt sie nach 30 Sekunden erfolglos, startet es Asterisk einmal neu und prüft
die Registrierungen erneut. Beim regulären Online-Update die geänderten Module aktualisieren.

### Fonial/Plusnet und voip2gsm

Die Auswahl gilt je Leitung für Fax, eingehende Telefonie und eine separate
Telefonie-Ausgangsleitung. Bei einer Neukonfiguration bietet der Installer die
gespeicherten Werte desselben Providers wieder an. Enter übernimmt sie, bei Proxy
und Identify löscht `-` die Vorgabe. Beim ersten regulären Update auf diese Vorlagen
`extensions.sh`, `pjsip-provider.sh` und `telefonie-queue.sh` aktualisieren.

- **Fonial/Plusnet (7)** verwendet `sip.plusnet.de` und den Proxy
  `sbc.sip.plusnet.de`. Auth-ID, vollständige Client-URI und From-User können
  voneinander abweichen. Registrierung, AOR und Endpunkt enthalten jeweils
  `outbound_proxy=sip:sbc.sip.plusnet.de\;lr`. Für die gemeinsame DID-Verteilung
  setzt der Installer die Zielnummer der Leitung als `contact_user`.
  [Vereinbarte Fonial-Vorlage](docs/provider/pjsip-fonial.conf.example)
- **voip2gsm (6, auch `v2g`)** verwendet den im Kundencenter zugewiesenen Registrar, Vorgabe
  `b.vsip.eu`. Fax- und Telefoniekonto erhalten eigene Endpunkte. Eingehend
  führen `+49…` und `49…` auf dieselbe konfigurierte DID. Ausgehend wird ein
  deutsches Ziel über diesen Provider als `0…` gewählt. Bei
  `404 Invalid phone number` die tatsächlich gewählte Zielnummer und den
  verwendeten Endpunkt im SIP-Protokoll prüfen. Kienzlefon 2.6.0 liest
  `KFX_PHONE_IN_PROVIDER` und `KFX_PHONE_OUT_PROVIDER` aus der Installer-ENV
  und übernimmt für `voip2gsm` das Zielformat `national` als Vorgabe.
  [voip2gsm-Vorlage](docs/provider/pjsip-voip2gsm.conf.example)

### Modulschnittstelle 1 ab KienzleFax 3.5.4

Der Universalinstaller ab 1.13 liest `modul.json` und startet im Modulverzeichnis
`bash ./kienzlefax-installer.sh`. Einzeln sind dieselben Aufrufe aus dem lokalen
Paket möglich. Der Einstieg findet seine Dateien auch aus anderen Verzeichnissen.

| Argumente | Verhalten |
|---|---|
| ohne Parameter | Betriebsart und Fachoptionen interaktiv einrichten |
| `--status` | Bestand lesend als ein JSON-Objekt melden |
| `--pruefen` | Paket, Voraussetzungen und gegebenenfalls den übergebenen Plan prüfen |
| `--installieren --rollenplan kim-fon` | Beispiel für eine neue Installation mit KIM und Telefoniebasis |
| `--update` | Einen älteren Stand bei unveränderten Rollen aktualisieren |
| `--konfigurieren` | Fachmenü der installierten Version öffnen |
| `--konfigurieren --rollenplan fax-kim-fon` | Fehlende Funktionen der installierten Version ergänzen |

Für das Modul sind keine weiteren Kienzle-Module zwingend erforderlich.
KienzleFon nutzt die Telefoniebasis von KienzleFax. Eine vorhandene Anbindung
schützt die Praxisqueue vor der Abschaltung. Beim Ergänzen per Rollenplan müssen
alle bisherigen Funktionen im Ziel enthalten sein. Eine Abwahl im Fachmenü
erfordert eine gesonderte Bestätigung. Enter oder Nein bricht vor der Umstellung ab.

Für den kombinierten Lauf verweist `KIENZLE_PLAN` auf die absolute, nur lesend
verwendete Plandatei. Einzelaufrufe benötigen diese Variable nicht.
Als Ziel ist Debian mit systemd und Python ab 3.9 vorgesehen. Der Universalinstaller
selbst setzt Python ab 3.11 voraus. Die Vorprüfung führt weder Paketinstallationen
noch einen Dienstneustart aus. `bash scripts/pack.sh --pruefen` prüft die lokalen
Paketquellen samt Manifest, Skripten und Prüfsumme des Faxtons ohne Archivbau.

#### Bestand, Update und Wiederanlauf

Nach der Funktionsprüfung steht der technische Status unter
`/var/lib/kienzle/kienzlefax.json`. Eine ältere Installation wird anhand ihrer
ENV, Programmdateien und Asterisk-Konfiguration erkannt. Als Versionsnachweis
dienen unter anderem die gemeinsame Webversion ab 3.5.2 oder die unveränderten
lokalen Installationsmodule von 3.5.2 und 3.5.3. Bei widersprüchlichem Bestand oder
fehlendem Versionsnachweis hält der Installer mit Code 3 an.

Für einen Versionswechsel `--update` ohne Rollenargument verwenden. Das Update
sichert und ersetzt die betroffenen Programmdateien und hinterlegt den Paketstand
unter `/usr/local/lib/kienzlefax-installer/release`. Ab 3.5.7 prüft es außerdem
die Zielformate der Telefonieanschlüsse und korrigiert bei Bedarf die zugehörigen
Wahlregeln und Mobilziele. Ab 3.5.8 gleicht es auch das Zielformat der
sendenden Faxleitung in `[fax-out]` ab. Ein geänderter Rufplan wird bei freier Anlage neu
geladen und geprüft. Eigene Wahlformate, Rufverteilung, Netzfreigaben, Drucker,
Daten und Dienstaktivierungen bleiben erhalten.
Asterisk wird für ein Softwareupdate nicht neu gebaut oder neu gestartet. Bei
belegten Kanälen wartet die Aktualisierung auf einen späteren Aufruf. Nur vorher
laufende betroffene Worker werden angehalten und wieder gestartet.

Bei einer Unterbrechung bleibt die Sicherung unter
`/var/lib/kienzlefax-installer/update` erhalten. Status und Vorprüfung melden
die ausstehende Wiederherstellung. Dazu den Modulinstaller mit `--update`
erneut aufrufen. Nach erfolgreicher Rücknahme den Bestand prüfen und das
Update erneut anstoßen. Bei Code 6 nach dem Wiederherstellungsversuch die
Sicherung aufbewahren und die Anlage vor weiteren Änderungen prüfen.

| Code | Ergebnis |
|---|---|
| 0 | Erfolgreich |
| 1 | Allgemeiner Fehler |
| 2 | Abbruch |
| 3 | Voraussetzungen fehlen oder Bestand unklar |
| 4 | Vorübergehend belegt |
| 5 | Bisherigen Programmstand und Dienstzustände oder vorherige Rufnummernkonfiguration wiederhergestellt |
| 6 | Wiederherstellung ausstehend oder manueller Eingriff erforderlich |

### Lokales Paket mit Menüwahl oder Kombi-Installation

Im Kienzlefax-Arbeitsverzeichnis auf macOS oder Linux packen.

```bash
bash scripts/pack.sh --output /absoluter/pfad/kienzlefax-3.5.8.tar.gz
```

Die Positivliste `installer-modular/package-files.txt` legt den Archivinhalt fest.
Für eine neue Programmdatei den relativen Pfad ergänzen. Der Packbefehl liest die
Dateien direkt aus dem Arbeitsverzeichnis und erfasst damit auch uncommittete und
noch ungetrackte Änderungen.

Auf dem Debian-Zielsystem in ein leeres Verzeichnis entpacken und den Installer
als `root` starten. Für das Installationspaket 3.5.8 gilt folgender Aufruf.

```bash
mkdir -p /opt/kombi
tar -xzf /absoluter/pfad/kienzlefax-3.5.8.tar.gz -C /opt/kombi
bash /opt/kombi/kienzlefax/kienzlefax-installer.sh
```

Bei einer Neuinstallation im Einzelstart erscheint zuerst die Betriebsartwahl. `1` wählt **Vollständiges
Kienzlefax**, `2` wählt **Nur Telefoniewarteschlange**, `3` **Nur KIM**,
`4` **Fax und KIM** und `5` **KIM und Telefoniewarteschlange**. Enter übernimmt die
gespeicherte Betriebsart, auf einem neuen System die Vollinstallation. Bei den
Optionen 1 und 4 ist die Praxisqueue separat wählbar. Option 3 überspringt
Asterisk. Option 5 richtet Asterisk und die Praxisqueue ohne Faxnummer ein.
Ein Wechsel der Betriebsart entfernt vorhandene Faxkomponenten nicht automatisch.

Diese Rollenpläne gelten für die Einrichtung und Ergänzung. Der bisherige
direkte Aufruf mit `--rollenplan` bleibt erhalten.

| Rollen auf diesem Server | Aufrufoption | Installation |
|---|---|---|
| Fax | `--rollenplan fax` | Vollständiges Kienzlefax, Praxisqueue aus |
| Fon | `--rollenplan fon` | Nur Telefoniewarteschlange mit Praxisqueue |
| Fax und Fon | `--rollenplan fax-fon` | Vollständiges Kienzlefax mit Praxisqueue |
| KIM | `--rollenplan kim` | KIM ohne Asterisk |
| KIM und Fon | `--rollenplan kim-fon` | KIM und Asterisk mit Praxisqueue ohne Fax |
| Fax und KIM | `--rollenplan fax-kim` | Fax und KIM ohne Praxisqueue |
| Fax, KIM und Fon | `--rollenplan fax-kim-fon` | Fax und KIM mit Praxisqueue |

Für einen direkten Aufruf mit fest vorgegebener Vollinstallation und Praxisqueue lautet der Befehl
`bash /opt/kombi/kienzlefax/installer-modular/kienzlefax-install-modular.sh --kombi`.
Er installiert den vollständigen Faxworkflow und richtet die Praxisqueue
für Kienzlefon ein. Fehlen Telefoniedaten, fragt der Installer sie ab. Bei einer
bisherigen Queue-only-Konfiguration erfasst er auch die Fax-Grunddaten.

Alle Kienzlefax-Module, die Weboberfläche und der Faxton stammen für diesen Lauf aus
dem Paket. WireGuard ist mitgeliefert und wird auf Wunsch gestartet. APT-Pakete,
deutsche Asterisk-Ansagen und ein gewählter Asterisk-Build nutzen die bisherigen
externen Quellen. Nach erfolgreicher Prüfung der Praxisqueue kann der aufrufende
Kombi-Installer mit Kienzlefon fortfahren.

## Bestehende Installation pausieren oder wieder aktivieren

Der separate Assistent **`kienzlefax-verwalten.sh` (0.2.0)** schaltet Faxversand,
Faxempfang, Telefonie, Webinterface, Scan-/Fax-OCR, einzelne Netzwerkfreigaben und
Faxdrucker gezielt um. Dokumente und Konfigurationen bleiben zur Wiederherstellung
erhalten. Er zeigt zuerst eine Vorschau und speichert die Auswahl für den nächsten
Neustart; die letzte Änderung lässt sich zurücknehmen.

[Download, Bedienung und Grenzen des Verwaltungsassistenten](README-verwalten.md)

## Installationsmodi

### Vollinstallation

Installiert den Faxworkflow mit Asterisk, Faxempfang und -versand, Faxdruckern, Weboberfläche,
Samba, OCR, Worker und optionaler Telefoniewarteschlange.

### Nur Telefoniewarteschlange

Setzt `KFX_QUEUE_ONLY=y` und installiert ausschließlich:

- Asterisk/PJSIP und RTP. Bei einem Neubau werden auch die Faxmodule `res_fax` und `res_fax_spandsp` mitgebaut. Bei einer bestehenden Installation die Rebuild-Frage mit `y` beantworten, um die Module nachzurüsten.
- lokale SIP-Nebenstellen, standardmäßig ab `201`
- die Telefoniewarteschlange und ihre Kanalbegrenzungen
- deutsche Positionsansagen

Nicht installiert werden Fax-DID oder Fax-Endpunkt, Faxdrucker, CUPS/Samba, Weboberfläche,
OCR, AMI, AGI, Faxworker oder ein Installations-PDF. Konfiguration und Passwörter stehen nur
in `/etc/kienzlefax-installer.env`. Bereits vorhandene Faxkomponenten werden beim Wechsel in
diesen Modus nicht automatisch entfernt.

## Verhalten der Telefoniewarteschlange

- Das erste freie Telefon klingelt zuerst.
- Ist es belegt, beginnt unmittelbar das nächste freie Telefon.
- Wird nicht abgenommen, kommt alle 20 Sekunden das nächste Telefon hinzu.
- Die Warteposition wird sofort beim Eintritt und anschließend höchstens einmal pro Minute angesagt.
- Als Wartesignal wird ein Klingelzeichen statt Wartemusik verwendet.
- Telefonie bevorzugt `G.722`, danach `alaw` und `ulaw`.
- Überlast wird vor Annahme mit Q.850 Cause 17 beziehungsweise SIP `486 Busy Here` abgewiesen.
- Eine netzseitige Besetztumleitung kann dadurch greifen; Steuercodes sind providerabhängig.
- Interne Nebenstellenanrufe klingeln nur bei freiem Ziel; Anklopfen wird mit SIP-Besetzt verhindert.

Empfohlene Standardgrenzen für die Hauptleitung sind vier externe Kanäle insgesamt,
davon höchstens drei für Telefonie und bei der Vollinstallation höchstens drei für Fax.
Die maximale Anzahl wartender Anrufer ist standardmäßig fünf. Der experimentelle
Sipgate-Überlauf über `sipconnect.sipgate.de` hat eine separate additive Grenze von zwei Kanälen.

## SIP-Zugriff und Sicherheit

Lokale Nebenstellen dürfen sich standardmäßig nur aus dem automatisch erkannten internen Netz
registrieren. Der Installer kann optional Registrierungen aus anderen Netzen oder dem Internet
zulassen und fragt dafür ein erlaubtes IPv4-Quellnetz ab. `0.0.0.0/0` erlaubt das gesamte Internet
und sollte nur mit zusätzlichen Schutzmaßnahmen verwendet werden. Bei konkreten Quellnetzen schreibt
der Installer eine PJSIP-ACL nach dem Muster „deny all, permit Netz“; bei `0.0.0.0/0` wird keine
redundante PJSIP-ACL geschrieben.

Der Installer richtet bewusst keine Firewallregeln ein. Betreiber müssen insbesondere Firewall,
Quellnetzbegrenzung, starke Passwörter und gegebenenfalls Angriffsschutz selbst konfigurieren.
Webports `80/443` der Fax-Vollinstallation dürfen wegen der enthaltenen Patientendaten nicht ins
Internet weitergeleitet werden.

## Faxdrucker im LAN und über WireGuard

Ab 3.5.2 dürfen Clients auf die freigegebenen Faxdrucker zugreifen, wenn die Firewall
die Verbindung zum Faxserver auf TCP-Port 631 erlaubt. Für den ersten Faxdrucker lautet
die IPP-Adresse `ipp://SERVER:631/printers/fax1`. Für weitere Arbeitsplätze entsprechend
`fax2` bis zur eingerichteten Druckeranzahl verwenden.

Auf dem Mac unter **Drucker & Scanner → Drucker hinzufügen → IP** die erreichbare
Serveradresse, das Protokoll **IPP** und die Warteliste `printers/fax1` eintragen.
Unter Windows 11 beim manuellen Hinzufügen **IPP-Gerät** wählen und die vollständige
IPP-Adresse angeben. Über einen gerouteten VPN-Tunnel funktioniert die Einrichtung
per Adresse auch ohne die lokale Bonjour-Suche.

## Optionale WireGuard-Telefonie

Der WireGuard-Folgeinstaller wird nur nach vorheriger Auswahl und erst nach Abschluss der
Hauptinstallation gestartet. Er erzeugt FRITZ!Box-Konfigurationen ohne Routing, NAT oder
Firewallregeln. Wird der interne Asterisk-Transport auf WireGuard umgestellt, speichert er Interface,
VPN-IP, Netz und SIP-Port dauerhaft in `/etc/kienzlefax-installer.env`. Beim Aufruf über den
Hauptinstaller werden die Kanäle vor dem Asterisk-Neustart geprüft. Den eigenständig
gestarteten Folgeinstaller nur in einer Betriebspause ausführen, da er auch bei aktiven
Kanälen neu starten kann. Anschließend prüft der Folgeinstaller
den Transport und den tatsächlich geöffneten UDP-Socket.

**Einfach was ausdrucken auf einem der faxdrucker:**

<img src="Screenshot 2026-02-14 at 11.57.13.png" alt="drawing" width="800"/>

**Eine oder mehrere Dateien zum versenden auswählen:**

<img src="Screenshot 2026-02-14 at 11.57.36.png" alt="drawing" width="800"/>

**Faxe werden je datei einzeln abgeschickt, ggf mehrere an die selbe Nummer hintereinander:**
<img src="Screenshot 2026-02-14 at 11.58.14.png" alt="drawing" width="800"/>

**Sendeberichte:**

<img src="Screenshot 2026-02-14 at 12.08.20.png" alt="drawing" width="800"/>





# Historische Systemdesign-Notizen

> Die folgenden Abschnitte dokumentieren den früheren Entwurfsstand vom 13.02.2026.
> Hinweise auf HylaFAX und feste fünf Drucker sind historisch; maßgeblich sind der aktuelle
> modulare Installer, `AGENTS.md` und die vorstehenden Installationsmodi.

**Historischer Stand:** 2026-02-13  
**Historisches Ziel:** Ubuntu-LTS-Faxworkflow (SMB→PDF→Web-UI→Queue→Worker→HylaFAX→Archiv/Fehler).

---

## 1) Zielbild
- Mehrere Eingangsquellen liefern PDFs:
  - SMB-“Drucker” **fax1..fax5** schreiben PDFs serverseitig in Verzeichnisse.
  - Zusätzliches Drop-in **pdf-zu-fax** (SMB-Share) für direkt abgelegte PDFs.
- Versand erfolgt **nur über das Web-UI** (keine direkte Sendelogik in PHP).
- Web-UI erzeugt Jobs (PDF + job.json) in der Queue.
- Separater Worker-Dienst (systemd, eigener User) sendet Jobs via HylaFAX (`sendfax`), erzeugt einen **PDF-Sendebericht**, merge’t ihn mit dem Dokument und legt Ergebnis in Archiv/Fehlerbereich ab.
- **Archiv ist flach**, keine Unterverzeichnisse, **keine Redundanz**:
  - pro erfolgreichem Fax genau **2 Dateien**: `<...>__OK.pdf` und `<...>.json`.
- Eingangsverzeichnis **fax-eingang** für den Import der Faxe ins PVS oder x.archiv oder was auch immer man benutzt.

---

## 2) Begriffe / feste Namen
- Drucker-Namen: **fax1, fax2, fax3, fax4, fax5**
- Drop-in-Verzeichnis: **pdf-zu-fax**
- Fehlerbereich: **sendefehler** (bewusst guest-write)
- Archiv-Share: **sendeberichte** (nur Archiv, admin-only)

---

## 3) Verzeichnislayout
Basis: `/srv/kienzlefax/`

### 3.1 Eingang (aus “Druckern”)
`/srv/kienzlefax/incoming/`
- `fax1/`
- `fax2/`
- `fax3/`
- `fax4/`
- `fax5/`

### 3.2 Drop-in (ohne Drucken)
`/srv/kienzlefax/pdf-zu-fax/`

### 3.3 Queue (Producer → Consumer)
- `/srv/kienzlefax/staging/` (Web-UI baut Jobordner hier)
- `/srv/kienzlefax/queue/` (fertige Jobs)
- `/srv/kienzlefax/processing/` (vom Worker geclaimte Jobs)

### 3.4 Archiv (admin-only Share “sendeberichte”, flach)
`/srv/kienzlefax/sendeberichte/`
- `<basename>__<jobid>__OK.pdf`
- `<basename>__<jobid>.json`

### 3.5 sendefehler (guest-write) – zweigeteilt
A) Drop-in / Nachbearbeitung (Original unverändert, OHNE Report):
- `/srv/kienzlefax/sendefehler/eingang/<original>.pdf`

B) Fehler-Ausgabe (Report+Dokument, NICHT sendbar):
- `/srv/kienzlefax/sendefehler/berichte/<basename>__<jobid>__FAILED.pdf`
- `/srv/kienzlefax/sendefehler/berichte/<basename>__<jobid>.json`

### 3.6 Telefonbuch
`/srv/kienzlefax/phonebook.sqlite`

### 3.7 Web
- einzige PHP-Datei: `/var/www/html/kienzlefax.php`
- optional statisch (admin-only): `/var/www/html/webroot/`

---

## 4) Exklusionsregel (wichtig)
Ziel: `sendefehler/eingang` ist sendbar, `sendefehler/berichte` niemals.

Web-UI bietet als sendbare Quellen nur:
- `incoming/fax1..fax5`
- `pdf-zu-fax`
- `sendefehler/eingang` (im UI: `src=sendefehler`)

Defensiver Dateifilter in sendbaren Quellen:
- nur `*.pdf`
- Dateiname darf NICHT enden auf `__OK.pdf` oder `__FAILED.pdf`
- Dateiname darf NICHT `__REPORT__` enthalten (reserviert)

Benennung (filterbar):
- Archiv-PDF: `<basename>__<jobid>__OK.pdf`
- Fehler-PDF: `<basename>__<jobid>__FAILED.pdf`
- JSON: `<basename>__<jobid>.json`

---

## 5) Execution Model (Producer–Consumer)
### 5.1 Producer: Web-UI (PHP)
- Web-UI sendet **nicht** selbst.
- Web-UI erzeugt Jobordner:
  - `/srv/kienzlefax/queue/<jobid>/doc.pdf`
  - `/srv/kienzlefax/queue/<jobid>/job.json`
- Quelle kann sein: `fax1..fax5`, `pdf-zu-fax`, `sendefehler/eingang`

### 5.2 Consumer: Worker (systemd service)
- eigener User, z.B. `faxworker`
- Worker:
  1) claimt Job: `queue/<jobid> → processing/<jobid>` (atomic rename)
  2) ruft `sendfax` auf
  3) finalisiert Ergebnis über HylaFAX `doneq/q<JID>`
  4) erzeugt Report-PDF + merged PDF
  5) schreibt final `job.json`
  6) legt Erfolg im Archiv ab, Fehler im sendefehler-Bereich
  7) räumt processing/<jobid> auf

---

## 6) Job-Format
Jobordner: `/srv/kienzlefax/queue/<jobid>/`

**doc.pdf**  
**job.json (Minimal durch UI):**
```json
{
  "job_id": "JOB-YYYYMMDD-HHMMSS-rand",
  "created_at": "ISO8601",
  "source": { "src": "fax1|...|sendefehler", "filename_original": "..." },
  "recipient": { "name": "...", "number": "49...." },
  "options": { "ecm": true, "resolution": "fine|standard" },
  "status": "queued"
}
```

## 7) HylaFAX: Realisierter Finalize-Mechanismus (B)
Finalisierung erfolgt nicht “naiv” nur über Rückgabecode von `sendfax`, sondern über:
- `sendfax` liefert **request id = JID**
- Worker beobachtet `/var/spool/hylafax/doneq/q<JID>` und entscheidet:
  - `statuscode == 0` → OK
  - sonst → FAILED
- Dadurch sind parallele Sends zuverlässig matchbar, auch bei mehreren gleichzeitigen Jobs.

---

## 8) PDF-Sendebericht
Der Worker erzeugt pro Job einen **PDF-Sendebericht** (Seite 1) und merge’t ihn mit dem gesendeten Dokument (Seite 2..n).

Erforderliche Felder (aus doneq/q<JID> und job.json):
- Status (deutlich: **ERFOLGREICH** / **FEHLGESCHLAGEN**)
- Empfängername, Faxnummer
- Dokumentname
- Seiten (npages/totpages)
- Signalrate
- CSI
- Dauer (aus Start/Ende; im UI als Differenz berechnet)
- HylaFAX JID, CommID

Archiv/Fehler-PDF enthält **Report + Dokument in einer Datei** (keine separaten report/doc Dateien).

---

## 9) Header-Erweiterung (neu umgesetzt)
**Änderung nach Absprache:** Direkt vor `sendfax` wird optional ein Header in das PDF eingearbeitet.

### 9.1 Mechanik
- Worker versucht, vor dem Versand `doc.pdf` per Script zu verarbeiten:
  - Script: `/usr/local/bin/pdf_with_header.sh`
  - Aufruf: `pdf_with_header.sh <in.pdf> <out.pdf>`
- Outputdatei im Jobdir:
  - `doc_hdr.pdf` (aus `doc.pdf`)

### 9.2 Regeln
- Für `sendfax` wird **doc_hdr.pdf** verwendet, wenn das Script vorhanden ist und erfolgreich erzeugt.
- Für Report-Merge (Archiv/Fehler-PDF) wird **die gleiche Version wie gesendet** verwendet (Header-Version).
- Unverändertes Original bleibt für Fehler-Drop-in:
  - Bei FAILED wird **source.pdf** (Original) nach `sendefehler/eingang/` kopiert.
- Fallback:
  - Wenn Script fehlt oder fehlschlägt → Versand ohne Header (doc.pdf).

---

## 10) CUPS “Drucker” → PDF-Ablage (realisiert)
Es werden 5 CUPS-Queues `fax1..fax5` angelegt, die **PDF-Dateien direkt in**
`/srv/kienzlefax/incoming/faxX/` schreiben.

### 10.1 Technische Umsetzung (robust)
- Custom CUPS backend:
  - `/usr/lib/cups/backend/kienzlefaxpdf`
- DeviceURI pro Queue:
  - `kienzlefaxpdf:/fax1` … `kienzlefaxpdf:/fax5`
- Das Backend erzwingt PDF-Ausgabe (Ghostscript) und schreibt ins Zielverzeichnis.

### 10.2 AppArmor Hinweis
CUPS läuft häufig unter AppArmor. Bei Problemen:
- CUPS-Scheduler “shutting down due to program error”
- Backend bricht ab / keine PDFs erscheinen
Dann AppArmor-Regeln prüfen/anpassen oder temporär “complain” für cupsd setzen.

---

## 11) Rechtekonzept (praktisch bewährt)
Damit CUPS (`lp`), Apache (`www-data`) und Worker (`faxworker`) zuverlässig arbeiten und Dateien verschieben können:

### 11.1 Gemeinsame Gruppe
- Systemgruppe: `kienzlefax`
- Mitglieder: `lp`, `www-data`, `faxworker`, `admin` (und ggf. Login-User)

### 11.2 Setgid + Default-ACL
- Verzeichnisse unter `/srv/kienzlefax` gruppenschreibbar und setgid
- Default-ACL stellt sicher, dass neu erzeugte Dateien/Ordner automatisch gruppen-rwx erhalten.
- Kritisch für:
  - `/srv/kienzlefax/staging`, `/srv/kienzlefax/queue`, `/srv/kienzlefax/processing`
  - `/srv/kienzlefax/incoming/fax1..fax5`

---

## 12) Samba-Freigaben

Der optionale gemeinsame Schutz erfasst die bisherigen Gastordner
`pdf-zu-fax`, `pdf-zu-kim` einschließlich nummerierter Varianten,
`fax-eingang`, `hierhin-scannen-fuer-ocr`, `scan-eingang`,
`sendefehler-eingang` und `sendefehler-berichte`. Bei aktiviertem Schutz
entfällt dort der Gastzugriff. Schreib- und Leserechte bleiben erhalten.
Das SMB-Konto erhält keine Anmeldeshell und keine Administratorrechte.
Beim Entfernen der SMB-Anmeldung bleibt das gesperrte lokale Systemkonto bestehen.

Bereits einzeln geschützte Ordner behalten ihre eigenen Regeln.
`sendeberichte` bleibt ausschließlich für `admin` zugänglich.
Der optionale Installationsbericht mit Klartextpasswörtern liegt weiterhin in
`fax-eingang`. Nach dem Sichern der Zugangsdaten den Bericht dort löschen.
Die Samba-Druckerfreigabe und CUPS bleiben vom Ordnerschutz unabhängig.

---

## 13) UI-Konzept (eine PHP-Datei)
### Quellen / Views (bookmarkbar)
- `?src=fax1|fax2|fax3|fax4|fax5|pdf-zu-fax|sendefehler`
  - `src=sendefehler` zeigt `sendefehler/eingang`
- `?view=sendelog|phonebook|sendefehler-berichte`

### Navigation immer sichtbar
- Tabs für sendbare Quellen
- Sendeprotokoll (letzte 25) aus Archiv-JSONs
- Telefonbuch
- Sendefehler-Berichte (Ansicht-only)

### Aktive Jobs immer sichtbar
- Counts/Listen aus `queue/` und `processing/`
