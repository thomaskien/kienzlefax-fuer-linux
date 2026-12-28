#!/usr/bin/env bash
# ==============================================================================
# kienzlefax-install-modular.sh
#
# Version: 3.5.8
# Stand:   2026-12-21
# Autor:   Dr. Thomas Kienzle
#
# NEU in 3.5.8:
# - Die Faxleitung des Standardabsenders bestimmt das Zielformat.
# - Deutsche Faxziele über Telekom-Festnetz mit +49 wählen.
# - Bestehende Wahlregeln beim Update auch ohne Telefoniebasis abgleichen.
#
# NEU in 3.5.7:
# - Zielformat je Telefonieanschluss unter Punkt 3 / W und bei Providerwechsel.
# - Telekom-Festnetz mit +49, individuelle Wahlformate und Faxwege erhalten.
# - Vorhandene KienzleFon-Mobilziele bei freier Anlage abgleichen und prüfen.
#
# NEU in 3.5.6:
# - Separate Telefonie-Ausgangsleitung im Fachmenü einrichten, ändern und entfernen.
# - Zugangsschutz für SMB-Datenordner und Weboberfläche unabhängig wählen.
# - Gemeinsames Konto ohne Adminrechte, bestehende Einzelrechte erhalten.
#
# NEU in 3.5.5:
# - Mehrere Faxleitungen mit Empfang, Versand und einem gemeinsamen Standardabsender.
# - Fachmenü für Faxnummern, Telefonie-Hauptnummer, KIM und Warteschlange.
# - Vorhandenes KIM bei vollständiger Einrichtung beibehalten.
# - Rufnummern vor der Aktivierung prüfen und bei einem Fehler zurücknehmen.
#
# NEU in 3.5.4:
# - Modulschnittstelle 1 mit Bestandsprüfung, sieben Rollenplänen und Statusdatei.
# - Getrenntes Softwareupdate mit Sicherung, Dienstprüfung und Wiederherstellung.
# - Abschaltschutz vor Änderungen, auch bei eigenständiger Einrichtung.
#
# NEU in 3.5.3:
# - Optionaler KIM-Versand mit eigenen Druckern, PDF-Ordnern, LDAPS-Suche,
#   Favoriten, Vorlagen und einzelnen Sendeberichten je Empfänger.
# - Nur KIM ohne Asterisk oder KIM mit Telefoniewarteschlange ohne Fax.
# - Telekom-IP-Festnetz mit getrennter SIP-ID und Authentifizierung.
#
# NEU in 3.5.2:
# - Die Firewall bestimmt den IPP-Zugriff auf die Faxdrucker, auch über WireGuard.
# - Die Weboberfläche zeigt dieselbe Releaseversion wie der Installer.
# - Erforderliche Asterisk-Neustarts beim Installieren und bei der Wiederherstellung
#   der SIP-Registrierung trennen aktive Telefonate und Faxverbindungen.
# - Der DNS-Manager aktualisiert externe PJSIP-Hostnamen alle 300 Sekunden,
#   auch bei Bestandsanlagen und im reinen Telefoniebetrieb.
# - UDP und 1&1-TLS erhalten jeweils die externen SIP- und Medienadressen.
#
# NEU in 3.5.1:
# - Beim Faxabbruch erhält die Weboberfläche die JSON-Objekttypen. Worker und AGI
#   verarbeiten auch bestehende Abbruchwünsche mit leerer Ergebnisliste.
# - Beim Update stoppt der Installer den Worker auch während eines automatischen Neustarts.
#
# NEU in 3.5.0:
# - voip2gsm (6, voip2gsm oder v2g) und Fonial/Plusnet (7) sind je Fax- und
#   Telefonieleitung wählbar. Der Registrar von voip2gsm bleibt frei wählbar.
# - Das Installationspaket enthält die Projektmodule. Der Einzelstart bietet
#   Vollinstallation und Queue-only an. Der Universalinstaller kann die Rollen
#   fax, fon oder fax-fon übergeben. --kombi bleibt als Kurzform für fax-fon verfügbar.
# - Bei jedem Asterisk-Neubau werden res_fax und res_fax_spandsp mitgebaut.
#
# Modularer Installer (alles gehört dazu; Provider per Template-Auswahl).
# - Fragt interaktiv:
#   * Optionen neu setzen? (ENV wiederverwenden möglich)
#   * Hostname setzen (Maschine + Zertifikat CN+SAN)
#   * Praxis-Kopfzeile fuer gesendete PDFs/Faxe
#   * Admin-Passwort fuer Linux und Samba
#   * optional: bisherigen Erstbenutzer entfernen
#   * optional: Asterisk-menuselect manuell pruefen (Default: N)
#   * optional: Installationsbericht mit Klartext-Passwoertern erzeugen (Default: Y)
#   * optional: separaten WireGuard-Telefonie-Installer im Anschluss starten
# - Asterisk baut nichtinteraktiv; menuselect ist nur noch optionale manuelle Pruefung
# - Fix: INI-Patching via Python (kein awk/mawk Problem)
# - Webroot: kienzlefax.php + index redirect + self-signed SSL 50y
# - Remote Module:
#     extensions.sh, pjsip-provider.sh, telefonie-queue.sh, worker.sh, agi.sh,
#     pdf_with_header.sh, scan_ocr.sh, optional wireguard-installer.sh
#
# NEU in 3.2.1 (konservativ):
# - /etc/default/kienzlefax-worker wird angelegt (KFX_AMI_PASS NICHT interaktiv; kommt aus ENV/Default).
# - systemd Unit exakt wie gewünscht: /etc/systemd/system/kienzlefax-worker.service (EnvironmentFile=...).
# - kienzlefax.php wird optional neu geladen (Abfrage).
#
# NEU in 3.2.2 (konservativ):
# - Nach Asterisk-Start wird auf die CLI/den Control-Socket gewartet, bevor AMI/PJSIP/Dialplan-Reloads laufen.
#
# NEU in 3.2.3 (konservativ):
# - CUPS-Freigabe fuer Bonjour/DNS-SD wird global aktiviert und Avahi explizit gestartet.
# - CUPS bleibt fuer Bonjour-Anzeigen aktiv (IdleExitTimeout=0).
#
# NEU in 3.2.4 (konservativ):
# - incoming/fax1..fax5 werden explizit fuer den CUPS-Backend schreibbar gemacht.
# - CUPS-Queues nutzen wieder generic.ppd, falls vorhanden; raw bleibt nur Fallback.
# - Vom CUPS-Backend erzeugte PDFs werden fuer die Web-UI lesbar abgelegt.
#
# NEU in 3.2.5 (konservativ):
# - CUPS-Backend erzwingt A4-PDF-Ausgabe; Queues setzen media und PageSize auf A4.
#
# NEU in 3.2.6 (konservativ):
# - Praxis-Kopfzeile fuer pdf_with_header.sh wird im Installer abgefragt und an den Worker durchgereicht.
#
# NEU in 3.2.7 (konservativ):
# - Scan-OCR Pipeline mit Eingangs- und Ergebnis-Share.
# - Empfangene Fax-PDFs werden zusaetzlich in die OCR-Pipeline kopiert.
#
# NEU in 3.2.8 (konservativ):
# - Empfangene Faxe erscheinen erst nach OCR/Fallback im bestehenden Share fax-eingang.
# - Zweiter Watcher scan-ocr-fax.service verarbeitet /srv/scan/fax-eingang -> /var/spool/asterisk/fax.
#
# NEU in 3.2.9 (konservativ):
# - Provider-/SIP-Passwort wird shell-sicher in /etc/kienzlefax-installer.env geschrieben.
#   Dadurch bleiben Sonderzeichen erhalten und PJSIP-Registrationen laufen nicht mit verfälschtem Passwort.
#
# NEU in 3.2.10 (konservativ):
# - Provider-PJSIP-Modul stoesst die Registrierung aktiv an, wartet auf Registered
#   und startet Asterisk einmal neu, falls die Registrierung im laufenden Zustand auf Rejected/Unregistered klebt.
#
# NEU in 3.2.11 (konservativ):
# - Asterisk-Build schreibt eine native systemd-Unit und laesst `make config` nur noch mit Timeout laufen,
#   damit `systemd-sysv-install enable asterisk` den Installer auf frischen Systemen nicht blockiert.
#
# NEU in 3.2.12 (konservativ):
# - Auch beim Ueberspringen des Asterisk-Builds wird die native Asterisk-systemd-Unit sichergestellt,
#   bevor Asterisk gestartet/aktiviert wird.
#
# NEU in 3.2.13 (konservativ):
# - Asterisk-Build nutzt auf Raspberry Pi standardmaessig maximal 2 parallele Jobs und faellt bei
#   pjproject/Compiler-Fehlern automatisch auf `make -j1` zurueck.
#
# NEU in 3.3.0:
# - Installer-Dialoge werden an den Anfang gezogen; der lange Installationslauf bleibt ohne weitere Rueckfragen.
# - Admin-Passwort wird initial gesetzt und fuer Linux-User `admin` sowie Samba-User `admin` verwendet.
# - Optional kann der bisherige Erstbenutzer nach Admin-Anlage entfernt werden; `admin` behaelt sudo mit Passwort.
# - DynDNS/Public FQDN ist optional, aber zur optimalen Stabilitaet unbedingt empfohlen.
# - Asterisk-menuselect wird standardmaessig nicht geoeffnet; benoetigte Fax-Module werden nichtinteraktiv aktiviert.
# - Installationsbericht mit SIP-/Admin-Passwort, aktueller IP, Portweiterleitungen, Config-Dateien und Share-Uebersicht.
# - Ausgehende Fax-Kopfzeile reserviert ein Headerband und verkleinert den Seiteninhalt minimal.
# - OCR-Eingangsshare heisst `hierhin-scannen-fuer-ocr` statt `scan-to-ocr`.
#
# NEU in 3.3.1:
# - Asterisk-menuselect behandelt versionsabhaengig fehlende Optionen `app_fax` und `format_tiff`
#   als optional; Pflicht fuer Fax bleibt `res_fax` und `res_fax_spandsp`.
#
# NEU in 3.3.2:
# - Laufoptionen werden bei jedem Installerstart neu abgefragt, auch wenn die Grundkonfiguration
#   wiederverwendet wird: Remote-Module, Web-Update, Asterisk-Rebuild, Bericht, Benutzerentfernung.
# - Installationsbericht warnt klar: Web-Ports 80/443 niemals ins Internet weiterleiten.
#
# NEU in 3.3.3:
# - Ausgehende Fax-Kopfzeile nutzt ein schmaleres Headerband und kleinere Schrift,
#   damit weitergeleitete Faxe deutlich weniger verkleinert werden.
#
# NEU in 3.3.4:
# - Samba-Share `sendeberichte` verzichtet auf eine nicht angelegte Force-Gruppe,
#   damit der Admin-Zugriff nicht an einer fehlenden lokalen Gruppe scheitert.
#
# NEU in 3.3.5:
# - Admin-User uebernimmt vorhandene SSH-authorized_keys des bisherigen Installationsusers,
#   damit Public-Key-only-SSH den Admin-Zugang nicht blockiert.
# - Wenn der optionale alte User wegen laufender Prozesse nicht geloescht werden kann,
#   wird sein Login gesperrt und sein SSH-Key deaktiviert.
#
# NEU in 3.3.6:
# - Admin-Passwort kann am Anfang wahlweise manuell gesetzt oder sicher generiert werden.
#
# NEU in 3.3.7:
# - Globale Begrenzung auf drei logische Faxverbindungen via Dialplan-Kapazitaetsguard.
# - Asterisk-Module func_groupcount.so und func_lock.so werden in modules.conf dauerhaft geladen
#   und vor dem Remote-Dialplan-Reload geprueft.
#
# NEU in 3.3.8:
# - Anzahl Faxdrucker wird abgefragt (1-100, Default 5) und CUPS/Backend/sources.json folgen dynamisch.
# - PDF-zu-Fax-Eingaenge werden abgefragt; Default bleibt ein unnummerierter Share `pdf-zu-fax`.
# - Provider-Auswahl am Anfang: 1und1, 1und1-TLS, Telekom, sipgate, voip2gsm oder manuell; Provider-Template schreibt pjsip.conf.
# - sources.json wird unter /srv/kienzlefax/config/sources.json erzeugt.
# - SSH authorized_keys werden neben admin auch nach /root/.ssh/authorized_keys uebernommen.
#
# NEU in 3.3.9:
# - Optionale Asterisk-Telefoniewarteschlange mit dynamisch vielen lokalen PJSIP-Konten ab 201.
# - Feste Empfangsprioritaet; alle 15 Sekunden kommt die naechste freie Nebenstelle hinzu.
# - Interner SIP-Transport auf Port 5060 mit automatisch erkanntem LAN-Netz; keine Firewall-Aenderungen.
# - Separate Provider-Templates fuer eingehende Telefonie und optional abweichende ausgehende Telefonie.
# - Telefonie bevorzugt G.722 vor G.711 (`g722,alaw,ulaw`); Fax-Codecs bleiben unveraendert.
# - Deutsches Asterisk-Sprachpaket, Klingelzeichen statt Wartemusik und Positionsansage alle 60 Sekunden.
# - Telefonie-Zugangsdaten und erkannte Netzwerte werden in ENV und Installationsbericht dokumentiert.
# - Remote-Dateien werden entsprechend der Projektvorgabe einzeln zum Aktualisieren angeboten.
#
# NEU in 3.3.10:
# - Samba-Konfiguration und Dienststart werden verbindlich geprueft; Fehler werden nicht mehr verschluckt.
# - Nach dem Asterisk-Build wird das Traversieren von /var/spool/asterisk fuer den Gastzugriff erneut
#   sichergestellt, weil der Build die Elternrechte auf frischen Ubuntu-Systemen verschaerfen kann.
# - Alle KienzleFax-Datenshares werden lokal per smbclient geoeffnet; auch der Admin-Share wird
#   ohne Passwortausgabe ueber eine temporaere, geschuetzte Auth-Datei geprueft.
#
# NEU in 3.3.11:
# - Das deutsche Asterisk-Sprachpaket wird nur noch heruntergeladen und seine Audiodateien werden
#   extrahiert; dadurch kann APT keinen distributionsseitigen Asterisk samt fremder PJPROJECT-Bibliothek
#   als Abhaengigkeit installieren.
# - Der Source-Build erzwingt das gebuendelte PJPROJECT und startet Asterisk nach `make install`
#   wirklich neu. Die native systemd-Unit priorisiert dabei die Source-Bibliotheken unter /usr/lib.
# - Installer prueft res_pjproject, res_pjsip, die PJSIP-CLI und die vom Daemon geladene
#   libasteriskpj; ein nur scheinbar gestarteter Asterisk wird nicht mehr akzeptiert.
# - PJSIP nutzt kompakte SIP-Header und einen kurzen Servernamen, damit grosse 1&1-200-OK-Antworten
#   mit Reserve unter der UDP-/MTU-Grenze bleiben und nicht fragmentiert werden.
# - Die Queue ruft das erste Telefon ohne anfaengliche Positionsansage sofort an und spielt die
#   deutsche Standard-Warteansage erstmals nach 60 Sekunden sowie danach minuetlich.
# - Der Telefonie-Modulabschluss prueft nicht nur das PJSIP-Transportobjekt, sondern auch den
#   tatsaechlich von Asterisk geoeffneten UDP-Socket auf der internen IP und Port 5060.
# - Die Asterisk-systemd-Unit wartet beim Boot ausdruecklich auf die konfigurierte interne IPv4-Adresse,
#   damit der an eine feste LAN-IP gebundene Telefonie-Transport nicht vor Abschluss von DHCP startet.
# - Syntaxwarnung im Fax-Kapazitaetsguard durch ein Semikolon innerhalb von NoOp wurde behoben.
#
# NEU in 3.3.12:
# - Gemeinsame, atomare Provider-Kanalbegrenzung mit getrennten Teilgrenzen fuer Telefonie und Fax.
# - Maximale Zahl wartender Anrufer wird abgefragt; Ueberlast wird vor Annahme mit SIP Busy abgewiesen.
# - Optionaler additiver sipgate-trunking-Ueberlauf ueber sipconnect.sipgate.de mit eigener Kanalgrenze.
# - Ausgehende Telefonate ueber eine separate SIP-Leitung koennen auf Wunsch zur Hauptgrenze zaehlen.
# - Abweichungen von den Stabilitaetsdefaults muessen nach einer erneuten deutlichen Warnung bestaetigt werden.
# - Ausgehende Faxe warten bei voller Providerkapazitaet im Worker, ohne einen Sendeversuch zu verbrauchen.
#
# NEU in 3.3.13:
# - Queue-Regression behoben: Die echte deutsche Warteposition wird sofort beim Eintritt
#   und danach hoechstens einmal pro Minute angesagt; die doppelte allgemeine Minutenansage entfaellt.
#
# NEU in 3.3.14:
# - Angenommene Queue-Anrufe werden nach allen Provider-/Queue-Busy-Pruefungen, aber vor
#   der Positionsansage beantwortet. Dadurch ist die Ansage nicht von SIP-Early-Media abhaengig.
#
# NEU in 3.3.15:
# - Der optionale Sipgate-Ueberlauf wird in Installer-Dialog, Warnung, Installationsbericht
#   und Abschlussausgabe eindeutig als experimentell gekennzeichnet.
#
# NEU in 3.3.16:
# - Neuer Installationsmodus `nur Telefoniewarteschlange`: keine Fax-DID, keine Faxdrucker,
#   keine Fax-PJSIP-Nebenstelle und keine Fax-/OCR-/Worker-/CUPS-/Samba-Webmodule.
# - Queue-only installiert nur die benoetigten Asterisk-/Telefoniekomponenten; es erzeugt
#   kein PDF, Konfiguration und Passwoerter bleiben ausschliesslich in der geschuetzten ENV-Datei.
#
# NEU in 3.3.17:
# - Falls `apt-get download asterisk-prompt-de` das Paket in der aktuellen Debian-Suite
#   nicht findet, wird das offizielle Debian-All-Paket direkt aus deb.debian.org geladen.
# - Weiterhin werden nur die Audiodateien extrahiert; ein Debian-Asterisk-Paket wird nicht installiert.
#
# NEU in 3.3.18:
# - Queue-only erzeugt PJSIP-, Dialplan- und Queue-Dateien bei jedem Installerlauf erneut
#   aus `/etc/kienzlefax-installer.env`, unabhaengig von einem Remote-Moduldownload.
# - Abfrage fuer Erreichbarkeit lokaler SIP-Nebenstellen aus anderen Netzen/Internet;
#   bei Aktivierung wird ein erlaubtes Quellnetz abgefragt und deutlich gewarnt.
# - Progressive Klingelstufen wechseln jetzt alle 20 statt alle 15 Sekunden.
#
# NEU in 3.3.19:
# - Lokale SIP-Passwoerter der Telefon-Nebenstellen werden bei erneuter Konfiguration
#   standardmaessig aus der vorhandenen ENV beibehalten.
# - Neue lokale SIP-Passwoerter werden nur nach expliziter Rueckfrage erzeugt; fehlende
#   oder neu hinzugekommene Nebenstellen erhalten weiterhin automatisch ein Passwort.
#
# NEU in 3.4.0:
# - Eigenes 1&1-TLS-Provider-Template fuer Fax sowie Telefonie-Ein-/Ausgang ergaenzt;
#   das bestehende 1&1-UDP-Template bleibt unveraendert verfuegbar.
# - Interne Nebenstellenanrufe klingeln nur bei einer freien Zielnebenstelle; Anklopfen wird
#   durch eine DEVICE_STATE-Pruefung mit SIP-Besetzt abgewiesen.
# - Der WireGuard-Telefonie-Installer kann am Anfang als separater Folgeinstaller ausgewaehlt
#   und nach Abschluss der Hauptinstallation interaktiv ausgefuehrt werden.
# - Eine gewaehlte WireGuard-Bindung wird dauerhaft in der Installer-ENV gespeichert;
#   Asterisk wird nur ohne aktive Kanaele kontrolliert neu gestartet und danach geprueft.
#
# 3.4.1-test.3 (unveröffentlicht):
# - --rollenplan fax|fon|fax-fon übernimmt die Auswahl des Universalinstallers.
# - Der Einzelstart zeigt beide Betriebsarten direkt an, auch bei vorhandener ENV.
#
# 3.4.1-test.2 (unveröffentlicht):
# - Jeder Asterisk-Neubau enthält res_fax und res_fax_spandsp, auch bei Queue-only.
#
# 3.4.1-test.1 (unveröffentlicht):
# - Der normale Start im Paket bietet die Betriebsartwahl und verwendet die mitgelieferten Dateien.
# - --kombi installiert Fax und Praxisqueue aus einem vollständigen lokalen Paket.
#   Modulcache und GitHub-Updates werden dabei übersprungen.
# - Fonial/Plusnet und voip2gsm fuer Fax und Telefonie. Vorhandene SIP-Daten
#   bleiben bei erneuter Auswahl desselben Providers als Vorgaben erhalten.
# ==============================================================================

set -euo pipefail

# ------------------------------------------------------------------------------
# Remote Module URLs
# ------------------------------------------------------------------------------
URL_KIM="https://raw.githubusercontent.com/thomaskien/kienzleKIM/refs/heads/main/installer-modular/kienzlekim.py"
URL_EXTENSIONS="https://raw.githubusercontent.com/thomaskien/kienzlefax-fuer-linux/refs/heads/main/installer-modular/extensions.sh"
URL_PJSIP_PROVIDER="https://raw.githubusercontent.com/thomaskien/kienzlefax-fuer-linux/refs/heads/main/installer-modular/pjsip-provider.sh"
URL_PJSIP_1UND1="https://raw.githubusercontent.com/thomaskien/kienzlefax-fuer-linux/refs/heads/main/installer-modular/pjsip-1und1.sh"
URL_TELEFONIE_QUEUE="https://raw.githubusercontent.com/thomaskien/kienzlefax-fuer-linux/refs/heads/main/installer-modular/telefonie-queue.sh"
URL_WORKER="https://raw.githubusercontent.com/thomaskien/kienzlefax-fuer-linux/refs/heads/main/installer-modular/worker.sh"
URL_AGI="https://raw.githubusercontent.com/thomaskien/kienzlefax-fuer-linux/refs/heads/main/installer-modular/agi.sh"
URL_PDF_WITH_HEADER="https://raw.githubusercontent.com/thomaskien/kienzlefax-fuer-linux/refs/heads/main/installer-modular/pdf_with_header.sh"
URL_SCAN_OCR="https://raw.githubusercontent.com/thomaskien/kienzlefax-fuer-linux/refs/heads/main/installer-modular/scan_ocr.sh"
URL_WIREGUARD_INSTALLER="https://raw.githubusercontent.com/thomaskien/kienzlefax-fuer-linux/refs/heads/main/installer-modular/wireguard-installer.sh"

# Installer dirs
MOD_BASE="/usr/local/lib/kienzlefax-installer"
MOD_DIR="${MOD_BASE}/modules"
MOD_CACHE="${MOD_BASE}/cache"
STATE_DIR="/var/lib/kienzlefax-installer"
ENVFILE="/etc/kienzlefax-installer.env"

# Defaults
DEFAULT_SIP_BIND_PORT="5070"
DEFAULT_PHONE_INTERNAL_PORT="5060"
DEFAULT_RTP_START="12000"
DEFAULT_RTP_END="12049"
ASTERISK_GIT_REF_DEFAULT="20"

# AMI local defaults (NICHT interaktiv; konfigurierbar über ENVFILE/Installer)
DEFAULT_AMI_SECRET="mysecret"

# Asterisk build
ASTERISK_SRC_DIR="/usr/src/asterisk"
ASTERISK_GIT_URL="https://github.com/asterisk/asterisk.git"

# AMI fixed
KFX_AMI_USER="kfx"
KFX_AMI_BINDADDR="127.0.0.1"
KFX_AMI_PORT="5038"

# ------------------------------------------------------------------------------
# Helpers
# ------------------------------------------------------------------------------
die(){ echo "ERROR: $*" >&2; exit 1; }
log(){ echo "[$(date -Is)] $*"; }
sep(){ echo; echo "======================================================================"; echo "== $*"; echo "======================================================================"; }

require_root(){ [[ ${EUID:-0} -eq 0 ]] || die "Bitte als root ausführen."; }

kfx_check_idle(){
  systemctl is-active --quiet asterisk || return 0
  local output
  output="$(asterisk -rx "core show channels count" 2>/dev/null)" || output=""
  if ! grep -Eq '^[[:space:]]*0 active channels?([[:space:]]|$)' <<<"$output"; then
    echo "Asterisk belegt oder Kanalstatus unklar. Kein Neustart." >&2
    exit 4
  fi
}
export -f kfx_check_idle

require_package_file(){
  [[ -f "$1" && -r "$1" && -s "$1" && "$(readlink -f -- "$1")" == "$1" ]] || die "Paketdatei fehlt, ist leer, verlinkt oder nicht lesbar: $1"
}

check_package(){
  local root="$1" manifest="$1/installer-modular/package-files.txt" file
  require_package_file "$manifest"
  while IFS= read -r file || [[ -n "$file" ]]; do
    # Das WireGuard-Modul wird nur bei Auswahl des Folgeinstallers benötigt.
    [[ "$file" != installer-modular/wireguard-installer.sh ]] || continue
    require_package_file "$root/$file"
  done <"$manifest"
}

verify_kombi_telephony(){
  local dir="/etc/asterisk" queue
  grep -Fxq '[kfx-phone-queue]' "$dir/extensions-kfx-telefonie.conf" || die "Telefoniedialplan für Kienzlefon fehlt."
  grep -Fxq '[transport-kfx-phone]' "$dir/pjsip-kfx-telefonie.conf" || die "Telefonie-PJSIP für Kienzlefon fehlt."
  grep -Fxq '[kfx_external_capacity]' "$dir/extensions.conf" ||
    grep -Fxq '[kfx_external_capacity]' "$dir/extensions-kfx-telefonie.conf" || die "Gemeinsamer Kapazitätsguard für Fax und Telefonie fehlt."
  grep -Fxq '[praxis]' "$dir/queues-kfx.conf" || die "Queue [praxis] für Kienzlefon fehlt."
  queue="$(asterisk -rx "queue show praxis")" && grep -q '^praxis has ' <<<"$queue" || die "Asterisk hat die Queue praxis nicht geladen."
  log "[OK] Praxisqueue und Telefonieintegration für Kienzlefon geprüft."
}

ask_yes_no(){
  # usage: ask_yes_no VAR "Prompt" "y|n(default)"
  local __var="$1"; shift
  local __prompt="$1"; shift
  local __def="$1"; shift
  local __val=""
  while true; do
    read -r -p "${__prompt} [${__def}]: " __val || exit 2
    __val="${__val:-$__def}"
    case "$__val" in
      y|Y|yes|YES) printf -v "$__var" "y"; return 0;;
      n|N|no|NO)   printf -v "$__var" "n"; return 0;;
      *) echo "Bitte y/n eingeben.";;
    esac
  done
}

download_atomic(){
  local url="$1"
  local out="$2"
  mkdir -p "$(dirname "$out")"
  local tmp="${out}.tmp.$$"
  curl -fsSL "$url" -o "$tmp"
  [[ -s "$tmp" ]] || { rm -f "$tmp"; die "Download leer/fehlgeschlagen: $url"; }
  mv -f "$tmp" "$out"
}

maybe_fetch_one(){
  # usage: maybe_fetch_one "name" "url" "/path/to/cache.sh" "y|n"
  local name="$1" url="$2" path="$3" ans="${4:-n}"
  if [[ ! -s "$path" ]]; then ans="y"; fi
  if [[ "$ans" == "y" ]]; then
    log "[DL ] ${name} <- ${url}"
    download_atomic "$url" "$path"
    chmod +x "$path"
    log "[OK ] ${name} aktualisiert."
  else
    [[ -s "$path" ]] || die "${name} fehlt im Cache, kann nicht übersprungen werden: $path"
    log "[OK ] ${name} unverändert (Cache)."
  fi
}

run_module(){
  local m="$1"
  shift
  [[ -x "$m" ]] || die "Modul nicht ausführbar: $m"
  log "[RUN] $m"
  "$m" "$@"
  log "[OK ] $m"
}

run_project_script(){
  local script="$1"
  shift
  [[ -f "$script" && -r "$script" && -s "$script" ]] || die "Installationsmodul fehlt oder ist nicht lesbar: $script"
  [[ -n "$package_root" || -x "$script" ]] || die "Cache-Modul nicht ausführbar: $script"

  (
    set -euo pipefail

    # minimal helpers (exported) for remote scripts that still rely on them
    sep(){ echo; echo "======================================================================"; echo "== $*"; echo "======================================================================"; }
    backup_file_ts(){
      local f="$1"
      local stamp=".old.kienzlefax.$(date +%Y%m%d-%H%M%S)"
      if [[ -e "$f" ]]; then
        cp -a "$f" "${f}${stamp}" 2>/dev/null || true
        echo "[INFO] backup: $f -> ${f}${stamp}"
      fi
    }
    ensure_line_in_file(){
      local file="$1" line="$2"
      touch "$file"
      grep -Fxq "$line" "$file" || echo "$line" >>"$file"
    }

    export -f sep backup_file_ts ensure_line_in_file

    if [[ -f "$ENVFILE" ]]; then
      # shellcheck disable=SC1090
      source "$ENVFILE"
    fi

    bash -euo pipefail "$script" "$@"
  )
}

wait_for_asterisk_cli(){
  local timeout="${1:-60}"
  local waited=0
  command -v asterisk >/dev/null 2>&1 || return 1
  while (( waited < timeout )); do
    if asterisk -rx "core show version" >/dev/null 2>&1; then
      return 0
    fi
    sleep 1
    waited=$((waited + 1))
  done
  return 1
}

prepare_public_dns(){
  python3 - /etc/asterisk/dnsmgr.conf <<'PY'
import os
from pathlib import Path
import re
import shutil
import sys
import tempfile
import time

path = Path(sys.argv[1]).resolve()
old = path.read_bytes() if path.exists() else b""
lines = old.splitlines(keepends=True)
settings = {b"enable": b"yes", b"refreshinterval": b"300"}
missing = dict(settings)
in_general = False
insert_at = None
for index, line in enumerate(lines):
    header = re.match(rb"^\s*\[([^\]]+)\]", line)
    if header:
        in_general = header[1].strip().lower() == b"general"
    if in_general:
        insert_at = index + 1
        field = re.match(rb"^([ \t]*(enable|refreshinterval)[ \t]*=>?[ \t]*)([^;\s]*)", line, re.I)
        if field:
            key = field[2].lower()
            lines[index] = line[:field.start(3)] + settings[key] + line[field.end(3):]
            missing.pop(key, None)
if missing:
    if insert_at is None:
        if lines and not lines[-1].endswith(b"\n"):
            lines[-1] += b"\n"
        lines.append(b"[general]\n")
        insert_at = len(lines)
    elif not lines[insert_at - 1].endswith(b"\n"):
        lines[insert_at - 1] += b"\n"
    lines[insert_at:insert_at] = [key + b"=" + value + b"\n" for key, value in missing.items()]
new = b"".join(lines)
if new != old:
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as handle:
        staged = Path(handle.name)
        handle.write(new)
    try:
        if path.exists():
            shutil.copy2(path, str(path) + ".old.kienzlefax." + str(time.time_ns()))
            st = path.stat()
            os.chown(staged, st.st_uid, st.st_gid)
            shutil.copymode(path, staged)
        else:
            staged.chmod(0o644)
        os.replace(staged, path)
    finally:
        staged.unlink(missing_ok=True)
PY
  # Vorhandene Transporte, die bei deaktiviertem DNS-Manager geladen wurden,
  # behalten beim Reload ihre unüberwachten Adressen. Falls das Provider-Modul
  # ohnehin neu startet, übernimmt dieser Start auch die neue DNS-Konfiguration.
  local status
  status="$(asterisk -rx "dnsmgr status")" || die "Status des Asterisk-DNS-Managers nicht abrufbar."
  if grep -Fxq 'DNS Manager: disabled' <<<"$status" &&
     grep -Eq '^[[:space:]]*external_(signaling|media)_address[[:space:]]*=' /etc/asterisk/pjsip.conf 2>/dev/null; then
    return 0
  fi
  asterisk -rx "dnsmgr reload"
}

public_dns_entries(){
  local status
  status="$(asterisk -rx "dnsmgr status")" || return 1
  if grep -Fxq 'DNS Manager: disabled' <<<"$status"; then
    echo 0
    return 0
  fi
  grep -Fxq 'DNS Manager: enabled' <<<"$status" &&
    grep -Fxq 'Refresh Interval: 300 seconds' <<<"$status" || return 1
  awk '/^Number of entries: [0-9]+$/ {print $NF; found=1} END {exit !found}' <<<"$status"
}

verify_public_dns(){
  local entries expected=2
  if grep -Fxq '[transport-1und1-tls]' /etc/asterisk/pjsip.conf; then expected=4; fi
  entries="$(public_dns_entries)" || die "Asterisk-DNS-Manager ist nicht mit 300 Sekunden Aktualisierungsintervall aktiv."
  if (( entries < expected )); then
    # Ein identischer, bereits geladener PJSIP-Transport behält beim Reload
    # seinen alten Zustand ohne DNS-Einträge für Signalisierung und Medien.
    log "[WARN] Neustart für die DNS-Überwachung der PJSIP-Transporte. Aktive Verbindungen werden getrennt."
    kfx_check_idle
    systemctl restart asterisk
    require_asterisk_cli 90
    timeout 90 asterisk -rx "core waitfullybooted" || die "Asterisk-Start für DynDNS nicht abgeschlossen."
    entries="$(public_dns_entries)" || die "DNS-Manager nach Neustart nicht bereit."
    (( entries >= expected )) || die "Asterisk überwacht die externen PJSIP-Adressen nicht. DNS-Auflösung und Transport prüfen."
  fi
  log "[OK] Asterisk-DNS-Manager aktiv: ${entries} Einträge, Aktualisierung alle 300 Sekunden."
}

require_asterisk_cli(){
  local timeout="${1:-60}"
  log "[WAIT] Warte auf Asterisk CLI/Control-Socket (max ${timeout}s)..."
  wait_for_asterisk_cli "$timeout" || die "Asterisk CLI ist nach ${timeout}s nicht bereit."
  log "[OK ] Asterisk CLI bereit."
}

require_asterisk_pjsip_runtime(){
  local module_output transport_output daemon_pid pj_maps

  module_output="$(asterisk -rx "module show like res_pjproject" 2>/dev/null || true)"
  [[ "$module_output" == *"res_pjproject.so"* && "$module_output" == *"Running"* ]] \
    || die "Asterisk laeuft, aber res_pjproject.so ist nicht geladen. PJPROJECT-/Paketkollision pruefen."

  module_output="$(asterisk -rx "module show like res_pjsip.so" 2>/dev/null || true)"
  [[ "$module_output" == *"res_pjsip.so"* && "$module_output" == *"Running"* ]] \
    || die "Asterisk laeuft, aber res_pjsip.so ist nicht geladen."

  transport_output="$(asterisk -rx "pjsip show transports" 2>&1 || true)"
  [[ "$transport_output" != *"No such command"* && "$transport_output" != *"Unable to connect"* ]] \
    || die "PJSIP-CLI ist nicht verfuegbar, obwohl der Asterisk-Core antwortet."

  daemon_pid="$(systemctl show asterisk -p MainPID --value 2>/dev/null || true)"
  if [[ "$daemon_pid" =~ ^[1-9][0-9]*$ && -r "/proc/${daemon_pid}/maps" && -e /usr/lib/libasteriskpj.so.2 ]]; then
    pj_maps="$(awk '/libasteriskpj[.]so/ {print $0}' "/proc/${daemon_pid}/maps" 2>/dev/null || true)"
    [[ "$pj_maps" == *"/usr/lib/libasteriskpj.so"* ]] \
      || die "Asterisk nutzt nicht die Source-PJPROJECT-Bibliothek aus /usr/lib. Geladen: ${pj_maps:-unbekannt}"
  fi

  log "[OK ] Asterisk-PJSIP-Laufzeit und PJPROJECT-Bibliothek geprueft."
}

install_asterisk_network_wait_helper(){
  install -d -m 0755 /usr/local/sbin
  cat >/usr/local/sbin/kienzlefax-wait-asterisk-network <<'SCRIPT'
#!/usr/bin/env bash
set -u

ENVFILE="/etc/kienzlefax-installer.env"
[[ -r "$ENVFILE" ]] || exit 0
# shellcheck disable=SC1090
source "$ENVFILE"

[[ "${KFX_PHONE_QUEUE_ENABLED:-n}" == "y" ]] || exit 0
BIND_IP="${KFX_PHONE_BIND_IP:-}"
[[ -n "$BIND_IP" ]] || exit 0

for (( waited=0; waited<90; waited++ )); do
  while IFS= read -r line; do
    case "$line" in
      *" ${BIND_IP}/"*) exit 0 ;;
    esac
  done < <(ip -o -4 addr show 2>/dev/null || true)
  sleep 1
done

echo "KienzleFax: interne Asterisk-Bind-Adresse ${BIND_IP} nach 90 Sekunden nicht vorhanden." >&2
exit 1
SCRIPT
  chmod 0755 /usr/local/sbin/kienzlefax-wait-asterisk-network
  chown root:root /usr/local/sbin/kienzlefax-wait-asterisk-network
}

asterisk_rx(){
  local cmd="$1"
  if wait_for_asterisk_cli 30; then
    asterisk -rx "$cmd" || true
  else
    log "[WARN] Asterisk CLI nicht bereit; überspringe: ${cmd}"
  fi
}

install_native_asterisk_unit(){
  local unit="/etc/systemd/system/asterisk.service"
  local tmp
  install_asterisk_network_wait_helper
  tmp="$(mktemp)"
  cat >"$tmp" <<'UNIT'
[Unit]
Description=Asterisk PBX
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
Environment=LD_LIBRARY_PATH=/usr/lib
ExecStartPre=/usr/local/sbin/kienzlefax-wait-asterisk-network
ExecStart=/usr/sbin/asterisk -f -C /etc/asterisk/asterisk.conf
ExecReload=/usr/sbin/asterisk -rx "core reload"
ExecStop=/usr/sbin/asterisk -rx "core stop now"
Restart=on-failure
RestartSec=3
LimitNOFILE=65536

[Install]
WantedBy=multi-user.target
UNIT
  ASTERISK_UNIT_CHANGED="n"
  if [[ ! -f "$unit" ]] || ! cmp -s "$tmp" "$unit"; then
    install -m 0644 "$tmp" "$unit"
    ASTERISK_UNIT_CHANGED="y"
    systemctl daemon-reload
  fi
  rm -f "$tmp"
}

# ------------------------------------------------------------------------------
# Local modules
# ------------------------------------------------------------------------------
bootstrap_local_modules(){
  mkdir -p "$MOD_DIR" "$STATE_DIR"

  # 00-base: options / hostname / envfile
  cat >"${MOD_DIR}/00-base.sh" <<'EOF'
#!/usr/bin/env bash
set -euo pipefail
readonly package_root="${1:-}"
readonly package_wireguard="${2:-n}"
readonly plan_queue_only="${3:-}"
readonly plan_phone_queue="${4:-}"
readonly plan_kim="${5:-n}"
readonly candidate="$6"
readonly setup_mode="$7"

die(){ echo "ERROR: $*" >&2; exit 1; }
log(){ echo "[$(date -Is)] $*"; }
sep(){ echo; echo "======================================================================"; echo "== $*"; echo "======================================================================"; }

ask_yes_no(){
  local __var="$1"; shift
  local __prompt="$1"; shift
  local __def="$1"; shift
  local __val=""
  while true; do
    read -r -p "${__prompt} [${__def}]: " __val || exit 2
    __val="${__val:-$__def}"
    case "$__val" in
      y|Y|yes|YES) printf -v "$__var" "y"; return 0;;
      n|N|no|NO)   printf -v "$__var" "n"; return 0;;
      *) echo "Bitte y/n eingeben.";;
    esac
  done
}

ask_default(){
  local __var="$1"; shift
  local __prompt="$1"; shift
  local __def="$1"; shift
  local __val=""
  read -r -p "${__prompt} [${__def}]: " __val || exit 2
  __val="${__val:-$__def}"
  printf -v "$__var" "%s" "$__val"
}

ask_int_range(){
  local __var="$1"; shift
  local __prompt="$1"; shift
  local __def="$1"; shift
  local __min="$1"; shift
  local __max="$1"; shift
  local __val=""
  while true; do
    read -r -p "${__prompt} [${__def}]: " __val || exit 2
    __val="${__val:-$__def}"
    if [[ "$__val" =~ ^[0-9]+$ ]] && (( __val >= __min && __val <= __max )); then
      printf -v "$__var" "%s" "$__val"
      return 0
    fi
    echo "Bitte eine Zahl von ${__min} bis ${__max} eingeben."
  done
}

read_secret_twice(){
  local __var="$1"; shift
  local __prompt="$1"; shift
  local __a="" __b=""
  while true; do
    read -r -s -p "${__prompt}: " __a || exit 2
    echo
    read -r -s -p "${__prompt} wiederholen: " __b || exit 2
    echo
    if [[ -z "$__a" ]]; then
      echo "Passwort darf nicht leer sein."
      continue
    fi
    if [[ "$__a" != "$__b" ]]; then
      echo "Passwoerter stimmen nicht ueberein."
      continue
    fi
    printf -v "$__var" "%s" "$__a"
    return 0
  done
}

generate_secure_password(){
  local pw=""
  if command -v python3 >/dev/null 2>&1; then
    pw="$(python3 - <<'PY'
import secrets
alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz23456789"
print("".join(secrets.choice(alphabet) for _ in range(28)))
PY
)"
  fi

  if [[ ${#pw} -lt 24 ]] && command -v openssl >/dev/null 2>&1; then
    pw="$(openssl rand -base64 64 2>/dev/null | LC_ALL=C tr -dc 'A-Za-z0-9' | head -c 28 || true)"
  fi

  [[ ${#pw} -ge 24 ]] || die "Konnte kein sicheres Passwort generieren."
  printf '%s' "$pw"
}

sanitize_digits(){ echo "$1" | tr -cd '0-9'; }

normalize_provider(){
  local p
  p="$(printf '%s' "${1:-}" | tr '[:upper:]' '[:lower:]' | tr -cd 'a-z0-9_-')"
  case "$p" in
    1|1und1|und1|ionos) echo "1und1";;
    5|1und1-tls|1und1tls|und1tls|ionostls|11-tls|11tls) echo "1und1-tls";;
    2|telekom|deutschetelekom|tkom|t-online|tonline) echo "telekom";;
    3|sipgate) echo "sipgate";;
    6|voip2gsm|v2g) echo "voip2gsm";;
    7|fonial|plusnet|fonialplusnet) echo "fonial";;
    4|manual|manuell|manuellkonfiguration) echo "manual";;
    *) echo "";;
  esac
}

provider_label(){
  case "${1:-}" in
    1und1) echo "1&1 Deutschland";;
    1und1-tls) echo "1&1 Deutschland (TLS)";;
    telekom) echo "Deutsche Telekom";;
    sipgate) echo "sipgate";;
    voip2gsm) echo "voip2gsm";;
    fonial) echo "Fonial / Plusnet";;
    manual) echo "Manuelle Konfiguration";;
    *) echo "${1:-unbekannt}";;
  esac
}

provider_defaults(){
  # usage: provider_defaults PROVIDER DOMAIN_VAR IDENTIFY_VAR EXPIRATION_VAR
  local provider="$1" domain_var="$2" identify_var="$3" expiration_var="$4"
  local domain="" identify="" expiration="300"
  case "$provider" in
    1und1|1und1-tls)
      domain="sip.1und1.de"
      identify="212.227.0.0/16"
      ;;
    telekom)
      domain="tel.t-online.de"
      # Die Telekom verlangt mindestens 1620 Sekunden.
      expiration="1800"
      ;;
    sipgate)
      domain="sipgate.de"
      expiration="600"
      ;;
    voip2gsm)
      domain="b.vsip.eu"
      ;;
    fonial)
      domain="sip.plusnet.de"
      ;;
    manual)
      ;;
  esac
  printf -v "$domain_var" '%s' "$domain"
  printf -v "$identify_var" '%s' "$identify"
  printf -v "$expiration_var" '%s' "$expiration"
}

# Ein gesetzter leerer Wert (z.B. kein Proxy/Identify) ist eine gueltige Vorgabe.
provider_value(){
  local prefix="$1" name="${1}_${2}"
  if [[ -n "$prefix" ]]; then
    printf '%s' "${!name-$3}"
  else
    printf '%s' "$3"
  fi
}

ask_optional(){
  ask_default "$1" "$2 (- = leer)" "$3"
  [[ "${!1}" != "-" ]] || printf -v "$1" '%s' ""
}

read_provider_password(){
  local name="$1" description="$2" change="y"
  if [[ -n "${!name}" ]]; then
    ask_yes_no change "Gespeichertes SIP-Passwort fuer ${description} aendern?" "n"
  fi
  if [[ "$change" == "y" ]]; then
    read_secret_twice "$name" "SIP Passwort fuer ${description}"
  fi
}

collect_provider_config(){
  local prefix="$1" description="$2" saved_prefix="$3"
  local provider_in="" provider="" previous label=""
  local user="" number_raw="" number="" password=""
  local domain_default="" identify_default="" expiration_default="" proxy_default=""
  local domain="" outbound_proxy="" identify_match="" expiration="" client_uri="" from_user=""

  previous="$(provider_value "$saved_prefix" PROVIDER "")"
  previous="$(normalize_provider "$previous")"
  echo
  echo "Provider-Auswahl fuer ${description}:"
  echo "  1 = 1&1 Deutschland (bisher getesteter Standard)"
  echo "  2 = Telekom IP-Festnetz (Rufnummer +49, Anschluss oder E-Mail-Alias)"
  echo "  3 = sipgate (Template; Felder bitte pruefen)"
  echo "  4 = manuell (Provider-Trunk wird nicht automatisch geschrieben)"
  echo "  5 = 1&1 Deutschland ueber TLS 1.2 und SDES-SRTP"
  echo "  6 = voip2gsm (v2g; Registrar aus dem Kundencenter, z. B. a.vsip.eu oder b.vsip.eu)"
  echo "  7 = Fonial / Plusnet"
  while true; do
    ask_default provider_in "Provider fuer ${description}" "${previous:-1und1}"
    provider="$(normalize_provider "$provider_in")"
    if [[ "$provider" == manual && "$setup_mode" == edit-provider ]]; then
      echo "Manuell verwaltete SIP-Trunks bleiben außerhalb der automatischen Nummernverwaltung."
      continue
    fi
    [[ -n "$provider" ]] && break
    echo "Bitte 1und1, 1und1-tls, telekom, sipgate, voip2gsm, fonial oder manuell eingeben."
  done
  label="$(provider_label "$provider")"

  # Eine deaktivierte Leitung enthaelt leere ENV-Felder. Beim Aktivieren
  # gelten die Providerdefaults. Aeltere Konten ohne Kennung koennen Daten haben.
  if [[ -n "$previous" && "$provider" != "$previous" ]] ||
     [[ -z "$previous" && -z "$(provider_value "$saved_prefix" SIP_USER "")" ]]; then
    saved_prefix=""
  fi
  if [[ "$prefix" == KFX ]]; then
    echo "DynDNS / Public FQDN ist optional, zur optimalen Stabilitaet aber unbedingt empfohlen."
    ask_optional PUBLIC_FQDN "DynDNS / Public FQDN" "${KFX_PUBLIC_FQDN:-}"
  fi
  password="$(provider_value "$saved_prefix" SIP_PASSWORD "")"
  if [[ "$provider" == telekom ]]; then
    local saved_user number_default
    saved_user="$(provider_value "$saved_prefix" SIP_USER "")"
    number_default="$(provider_value "$saved_prefix" SIP_NUMBER "")"
    if [[ "$number_default" == 49* ]]; then number_default="+$number_default"; fi
    while true; do
      ask_default number_raw "Telekom-Rufnummer für ${description} (+49…)" "$number_default"
      number="$(sanitize_digits "$number_raw")"
      case "$number" in
        0049*) number="${number#00}" ;;
        0*) number="49${number#0}" ;;
      esac
      [[ "$number" =~ ^49[1-9][0-9]{3,12}$ ]] && break
      echo "Bitte eine deutsche Festnetznummer mit Vorwahl eingeben."
    done
    echo "Anschlussbezogene Anmeldung mit anonymous@t-online.de oder Telekom-E-Mail-Adresse eingeben."
    ask_default user "Telekom-Authentifizierungsname" "${saved_user:-anonymous@t-online.de}"
    user="$(printf '%s' "$user" | tr '[:upper:]' '[:lower:]')"
    if [[ "$user" == anonymous@t-online.de ]]; then
      password=""
    else
      [[ "$user" =~ ^[^[:space:]@]+@[^[:space:]@]+$ ]] || die "Telekom-E-Mail-Adresse ungültig."
      [[ "$user" == "$saved_user" ]] || password=""
      read_provider_password password "$description"
    fi
  else
    while true; do
      ask_default user "SIP Benutzername/Auth-ID fuer ${description}" "$(provider_value "$saved_prefix" SIP_USER "")"
      [[ -n "$user" ]] && break
      echo "SIP Benutzername/Auth-ID darf nicht leer sein."
    done

    local suggested_number saved_user
    suggested_number="$(provider_value "$saved_prefix" SIP_NUMBER "$user")"
    saved_user="$(provider_value "$saved_prefix" SIP_USER "")"
    if [[ "$suggested_number" == "$saved_user" && "$user" =~ ^[+]?[0-9]+$ ]]; then
      suggested_number="$user"
    fi
    while true; do
      ask_default number_raw "SIP Rufnummer / CallerID fuer ${description}" "$suggested_number"
      number="$(sanitize_digits "$number_raw")"
      [[ -n "$number" ]] && break
      echo "Bitte eine Rufnummer/CallerID mit Ziffern eingeben."
    done

    read_provider_password password "$description"

  fi

  provider_defaults "$provider" domain_default identify_default expiration_default
  if [[ "$provider" != "manual" ]]; then
    ask_default domain "SIP Registrar/Domain fuer ${description} (${label})" "$(provider_value "$saved_prefix" SIP_DOMAIN "$domain_default")"
    [[ -n "$domain" ]] || die "SIP Registrar/Domain darf nicht leer sein."
    [[ "$provider" != "fonial" ]] || proxy_default="sbc.sip.plusnet.de"
    [[ "$provider" != "voip2gsm" ]] || identify_default="$domain"
    ask_optional outbound_proxy "SIP Outbound Proxy fuer ${description}" "$(provider_value "$saved_prefix" SIP_OUTBOUND_PROXY "$proxy_default")"
    ask_optional identify_match "PJSIP identify match fuer ${description} (Host/IP/Netz)" "$(provider_value "$saved_prefix" SIP_IDENTIFY_MATCH "$identify_default")"
    ask_default expiration "SIP Registration Expiration Sekunden fuer ${description}" "$(provider_value "$saved_prefix" SIP_EXPIRATION "$expiration_default")"
    [[ "$expiration" =~ ^[0-9]+$ ]] || die "SIP Registration Expiration ungueltig."
  else
    domain=""
    outbound_proxy=""
    identify_match=""
    expiration="$expiration_default"
  fi

  client_uri="$(provider_value "$saved_prefix" PJSIP_CLIENT_URI "")"
  from_user="$(provider_value "$saved_prefix" PJSIP_FROM_USER "")"
  if [[ "$provider" == telekom && "$number" != "$(provider_value "$saved_prefix" SIP_NUMBER "")" ]]; then
    # Beide Werte werden aus der neuen Telekom-Rufnummer abgeleitet.
    client_uri=""
    from_user=""
  fi
  if [[ "$provider" == "fonial" ]]; then
    ask_optional client_uri "Client-URI fuer ${description} (leer = sip:${user}@${domain})" "$client_uri"
    ask_optional from_user "From-User fuer ${description} (leer = ${user})" "$from_user"
  fi
  printf -v "${prefix}_PJSIP_CLIENT_URI" '%s' "$client_uri"
  printf -v "${prefix}_PJSIP_FROM_USER" '%s' "$from_user"
  printf -v "${prefix}_PROVIDER" '%s' "$provider"
  printf -v "${prefix}_PROVIDER_LABEL" '%s' "$label"
  printf -v "${prefix}_SIP_USER" '%s' "$user"
  printf -v "${prefix}_SIP_NUMBER" '%s' "$number"
  printf -v "${prefix}_SIP_PASSWORD" '%s' "$password"
  printf -v "${prefix}_SIP_DOMAIN" '%s' "$domain"
  printf -v "${prefix}_SIP_OUTBOUND_PROXY" '%s' "$outbound_proxy"
  printf -v "${prefix}_SIP_IDENTIFY_MATCH" '%s' "$identify_match"
  printf -v "${prefix}_SIP_EXPIRATION" '%s' "$expiration"
}

copy_phone_provider_config(){
  # usage: copy_phone_provider_config SOURCE_PREFIX TARGET_PREFIX
  local source_prefix="$1" target_prefix="$2" suffix="" source_var=""
  for suffix in PROVIDER PROVIDER_LABEL SIP_USER SIP_NUMBER SIP_PASSWORD SIP_DOMAIN SIP_OUTBOUND_PROXY SIP_IDENTIFY_MATCH SIP_EXPIRATION PJSIP_CLIENT_URI PJSIP_FROM_USER; do
    source_var="${source_prefix}_${suffix}"
    printf -v "${target_prefix}_${suffix}" '%s' "${!source_var-}"
  done
}

detect_default_ipv4_network(){
  command -v ip >/dev/null 2>&1 || return 1
  command -v python3 >/dev/null 2>&1 || return 1

  local route="" iface="" source_ip="" address_cidr=""
  route="$(ip -o -4 route get 1.1.1.1 2>/dev/null | sed -n '1p')"
  [[ -n "$route" ]] || return 1
  iface="$(awk '{for (i=1; i<=NF; i++) if ($i=="dev") {print $(i+1); exit}}' <<<"$route")"
  source_ip="$(awk '{for (i=1; i<=NF; i++) if ($i=="src") {print $(i+1); exit}}' <<<"$route")"
  [[ -n "$iface" && -n "$source_ip" ]] || return 1
  address_cidr="$(ip -o -4 addr show dev "$iface" scope global 2>/dev/null | awk -v ip="$source_ip" '{split($4, a, "/"); if (a[1] == ip) {print $4; exit}}')"
  [[ -n "$address_cidr" ]] || return 1

  python3 - "$iface" "$address_cidr" <<'PY'
import ipaddress
import sys

iface = sys.argv[1]
address = ipaddress.ip_interface(sys.argv[2])
print(f"{iface}|{address.ip}|{address.network}")
PY
}

validate_phone_network(){
  local bind_ip="$1" cidr="$2"
  python3 - "$bind_ip" "$cidr" <<'PY'
import ipaddress
import sys

address = ipaddress.ip_address(sys.argv[1])
network = ipaddress.ip_network(sys.argv[2], strict=False)
if address.version != 4 or network.version != 4 or address not in network:
    raise SystemExit(1)
PY
}

validate_ipv4_network(){
  python3 - "$1" <<'PY'
import ipaddress
import sys

network = ipaddress.ip_network(sys.argv[1], strict=False)
if network.version != 4:
    raise SystemExit(1)
PY
}

collect_phone_options(){
  PHONE_QUEUE_ENABLED="n"
  PHONE_COUNT="0"
  PHONE_FIRST_EXTENSION="${KFX_PHONE_FIRST_EXTENSION:-201}"
  PHONE_INTERNAL_PORT="${DEFAULT_PHONE_INTERNAL_PORT:-5060}"
  PHONE_BIND_IFACE=""
  PHONE_BIND_IP=""
  PHONE_LOCAL_CIDR=""
  PHONE_REMOTE_ACCESS_ENABLED="n"
  PHONE_ALLOWED_CIDR=""
  PHONE_SEPARATE_OUTBOUND="n"
  PHONE_OUT_COUNTS_PROVIDER_LIMIT="y"
  PROVIDER_CHANNEL_LIMIT="4"
  PROVIDER_PHONE_LIMIT="3"
  PROVIDER_FAX_LIMIT="3"
  QUEUE_MAX_WAITING="5"
  SIPGATE_OVERFLOW_ENABLED="n"
  SIPGATE_OVERFLOW_CHANNEL_LIMIT="2"
  SIPGATE_OVERFLOW_SIP_ID=""
  SIPGATE_OVERFLOW_SIP_PASSWORD=""
  SIPGATE_OVERFLOW_DID=""
  SIPGATE_OVERFLOW_DOMAIN="sipconnect.sipgate.de"
  SIPGATE_OVERFLOW_IDENTIFY_MATCH="${KFX_SIPGATE_OVERFLOW_IDENTIFY_MATCH-217.10.68.150}"

  if [[ "${KFX_QUEUE_ONLY:-${QUEUE_ONLY:-n}}" == "y" ]]; then
    PHONE_QUEUE_ENABLED="y"
    PROVIDER_FAX_LIMIT="0"
    echo "[INFO] Queue-only: Telefoniewarteschlange wird verbindlich installiert."
  elif [[ -n "$plan_phone_queue" ]]; then
    PHONE_QUEUE_ENABLED="$plan_phone_queue"
  else
    ask_yes_no PHONE_QUEUE_ENABLED "Warteschlange fuer Telefonie erstellen?" "${KFX_PHONE_QUEUE_ENABLED:-n}"
  fi

  echo
  echo "ACHTUNG – Stabilitaetsrelevante Kanalgrenzen"
  echo "Zu hohe Werte koennen massive Probleme durch Providerlimits, Bandbreite, RTP und Faxlast verursachen."
  if [[ "${KFX_QUEUE_ONLY:-${QUEUE_ONLY:-n}}" == "y" ]]; then
    echo "Empfohlene Defaults: insgesamt 4, Telefonie 3, Wartende 5. Fax ist deaktiviert."
    echo "Die Telefoniegrenze ist eine Teilgrenze; zusaetzlich gilt immer die Gesamtgrenze."
  else
    echo "Empfohlene und erprobte Defaults fuer 1&1: insgesamt 4, Telefonie 3, Fax 3, Wartende 5."
    echo "Telefonie- und Faxgrenze sind Teilgrenzen; zusaetzlich gilt immer die Gesamtgrenze."
  fi
  ask_int_range PROVIDER_CHANNEL_LIMIT "Maximale gleichzeitige Kanaele der Haupt-SIP-Leitung" "${KFX_PROVIDER_CHANNEL_LIMIT:-4}" "1" "100"
  ask_int_range PROVIDER_PHONE_LIMIT "Davon maximal fuer Telefonie" "${KFX_PROVIDER_PHONE_LIMIT:-3}" "1" "$PROVIDER_CHANNEL_LIMIT"
  if [[ "${KFX_QUEUE_ONLY:-${QUEUE_ONLY:-n}}" != "y" ]]; then
    local fax_limit="${KFX_PROVIDER_FAX_LIMIT:-3}"
    [[ "$fax_limit" != 0 ]] || fax_limit=3
    ask_int_range PROVIDER_FAX_LIMIT "Davon maximal fuer Fax (eingehend und ausgehend)" "$fax_limit" "1" "$PROVIDER_CHANNEL_LIMIT"
  fi
  ask_int_range QUEUE_MAX_WAITING "Maximale Zahl wartender Anrufer in der Warteschlange" "${KFX_QUEUE_MAX_WAITING:-5}" "1" "100"

  if [[ "$PHONE_QUEUE_ENABLED" != "y" ]]; then
    copy_phone_provider_config EMPTY PHONE_IN
    copy_phone_provider_config EMPTY PHONE_OUT
  else
    local count_default="${KFX_PHONE_COUNT:-2}"
    [[ "$count_default" != 0 ]] || count_default=2
    ask_int_range PHONE_COUNT "Zahl der Telefone in der Warteschlange" "$count_default" "1" "100"

    local detected="" detected_iface="" detected_ip="" detected_cidr=""
    detected="$(detect_default_ipv4_network || true)"
    if [[ -n "$detected" ]]; then
      IFS='|' read -r detected_iface detected_ip detected_cidr <<<"$detected"
      PHONE_BIND_IFACE="$detected_iface"
      PHONE_BIND_IP="$detected_ip"
      PHONE_LOCAL_CIDR="$detected_cidr"
      echo
      echo "Interne Telefonie automatisch erkannt:"
      echo "  Schnittstelle: ${PHONE_BIND_IFACE}"
      echo "  Bind-Adresse:  ${PHONE_BIND_IP}:${PHONE_INTERNAL_PORT}"
      echo "  Internes Netz: ${PHONE_LOCAL_CIDR}"
    else
      echo "[WARN] Internes IPv4-Netz konnte nicht automatisch erkannt werden."
      ask_default PHONE_BIND_IP "Interne IPv4-Adresse dieses Asterisk-Systems" ""
      ask_default PHONE_LOCAL_CIDR "Internes IPv4-Netz in CIDR-Schreibweise" ""
      ask_default PHONE_BIND_IFACE "Interne Netzwerkschnittstelle (nur Dokumentation)" "manuell"
    fi
    validate_phone_network "$PHONE_BIND_IP" "$PHONE_LOCAL_CIDR" \
      || die "Interne Telefonie-IP '${PHONE_BIND_IP}' liegt nicht im Netz '${PHONE_LOCAL_CIDR}'."
    [[ "$PHONE_INTERNAL_PORT" != "${SIP_BIND_PORT:-${KFX_SIP_BIND_PORT:-5070}}" ]] \
      || die "Interner Telefonie-Port und externer Provider-Port duerfen nicht identisch sein."

    ask_yes_no PHONE_REMOTE_ACCESS_ENABLED \
      "Sollen sich SIP-Nebenstellen auch aus anderen Netzen bzw. dem Internet registrieren duerfen?" "n"
    if [[ "$PHONE_REMOTE_ACCESS_ENABLED" == "y" ]]; then
      echo "[WARN] EXTERNE SIP-REGISTRIERUNG: Port ${PHONE_INTERNAL_PORT}/UDP kann dadurch Angriffen ausgesetzt sein."
      echo "[WARN] Der Installer richtet weiterhin keine Firewall ein. Sichere Passwoerter, Quellnetzbegrenzung und Schutzmassnahmen sind Betreiberaufgabe."
      ask_default PHONE_ALLOWED_CIDR "Erlaubtes Quellnetz fuer SIP-Endgeraete (CIDR; gesamtes Internet = 0.0.0.0/0)" "0.0.0.0/0"
      validate_ipv4_network "$PHONE_ALLOWED_CIDR" || die "Ungueltiges erlaubtes IPv4-Quellnetz: ${PHONE_ALLOWED_CIDR}"
    else
      PHONE_ALLOWED_CIDR="$PHONE_LOCAL_CIDR"
    fi

    collect_provider_config PHONE_IN "die eingehende Telefonieleitung" KFX_PHONE_IN
    local fax_did="${FAX_DID:-${KFX_FAX_DID:-}}"
    [[ -z "$fax_did" || "${PHONE_IN_SIP_NUMBER}" != "$fax_did" ]] \
      || die "Telefonie-DID und Fax-DID muessen verschieden sein, damit eingehende Anrufe eindeutig geroutet werden."

    ask_yes_no PHONE_SEPARATE_OUTBOUND "Fuer ausgehende Telefonate eine andere SIP-Leitung verwenden?" "${KFX_PHONE_SEPARATE_OUTBOUND:-n}"
    if [[ "$PHONE_SEPARATE_OUTBOUND" == "y" ]]; then
      collect_provider_config PHONE_OUT "die ausgehende Telefonieleitung" KFX_PHONE_OUT
      ask_yes_no PHONE_OUT_COUNTS_PROVIDER_LIMIT \
        "Ausgehende Telefonate dieser Leitung zur Haupt-Kanalgrenze zaehlen? (empfohlen)" "${KFX_PHONE_OUT_COUNTS_PROVIDER_LIMIT:-y}"
    else
      copy_phone_provider_config PHONE_IN PHONE_OUT
      PHONE_OUT_COUNTS_PROVIDER_LIMIT="y"
    fi

    echo
    echo "EXPERIMENTELL: Optional kann sipgate trunking als zusaetzlicher Eingangsweg fuer Ueberlauf-Anrufe eingerichtet werden."
    echo "Diese Funktion muss vor einem produktiven Einsatz mit Registrierung, Audio und Busy-Verhalten getestet werden."
    ask_yes_no SIPGATE_OVERFLOW_ENABLED "Experimentellen Sipgate-Ueberlauf ueber sipconnect.sipgate.de einrichten?" "${KFX_SIPGATE_OVERFLOW_ENABLED:-n}"
    if [[ "$SIPGATE_OVERFLOW_ENABLED" == "y" ]]; then
      echo "[WARN] Der Sipgate-Ueberlauf ist experimentell und noch nicht fuer jeden Anschluss validiert."
      while [[ ! "$SIPGATE_OVERFLOW_SIP_ID" =~ ^[A-Za-z0-9._-]+$ ]]; do
        ask_default SIPGATE_OVERFLOW_SIP_ID "Sipgate trunking SIP-ID" "${KFX_SIPGATE_OVERFLOW_SIP_ID:-}"
        [[ "$SIPGATE_OVERFLOW_SIP_ID" =~ ^[A-Za-z0-9._-]+$ ]] || echo "Bitte nur Buchstaben, Ziffern, Punkt, Unterstrich oder Bindestrich verwenden."
      done
      SIPGATE_OVERFLOW_SIP_PASSWORD="${KFX_SIPGATE_OVERFLOW_SIP_PASSWORD:-}"
      read_provider_password SIPGATE_OVERFLOW_SIP_PASSWORD "Sipgate trunking"
      while [[ -z "$SIPGATE_OVERFLOW_DID" ]]; do
        ask_default SIPGATE_OVERFLOW_DID "Sipgate-Ueberlauf-DID im internationalen Format (nur Ziffern)" "${KFX_SIPGATE_OVERFLOW_DID:-}"
        SIPGATE_OVERFLOW_DID="$(sanitize_digits "$SIPGATE_OVERFLOW_DID")"
      done
      ask_int_range SIPGATE_OVERFLOW_CHANNEL_LIMIT "Maximale gleichzeitige Sipgate-Ueberlaufkanaele" "${KFX_SIPGATE_OVERFLOW_CHANNEL_LIMIT:-2}" "1" "100"
    fi

    local index ext password_var existing_password_var existing_password
    local existing_password_count=0 generated_password_count=0 preserved_password_count=0
    local regenerate_phone_passwords="n"
    for (( index=0; index<PHONE_COUNT; index++ )); do
      ext=$((PHONE_FIRST_EXTENSION + index))
      existing_password_var="KFX_PHONE_ENDPOINT_${ext}_PASSWORD"
      existing_password="${!existing_password_var-}"
      [[ -n "$existing_password" ]] && existing_password_count=$((existing_password_count + 1))
    done

    if (( existing_password_count > 0 )); then
      echo
      echo "[INFO] Vorhandene lokale SIP-Passwoerter fuer ${existing_password_count} Telefon-Nebenstelle(n) wurden in ${ENVFILE} gefunden."
      echo "[INFO] Wenn neue Passwoerter erzeugt werden, muessen FRITZ!Box/Telefone entsprechend angepasst werden."
      ask_yes_no regenerate_phone_passwords "Neue lokale SIP-Passwoerter fuer die Telefon-Nebenstellen generieren?" "n"
    else
      regenerate_phone_passwords="y"
      echo "[INFO] Keine vorhandenen lokalen SIP-Passwoerter gefunden; sie werden neu generiert."
    fi

    for (( index=0; index<PHONE_COUNT; index++ )); do
      ext=$((PHONE_FIRST_EXTENSION + index))
      password_var="PHONE_ENDPOINT_${ext}_PASSWORD"
      existing_password_var="KFX_PHONE_ENDPOINT_${ext}_PASSWORD"
      existing_password="${!existing_password_var-}"
      if [[ "$regenerate_phone_passwords" == "y" || -z "$existing_password" ]]; then
        printf -v "$password_var" '%s' "$(generate_secure_password)"
        generated_password_count=$((generated_password_count + 1))
      else
        printf -v "$password_var" '%s' "$existing_password"
        preserved_password_count=$((preserved_password_count + 1))
      fi
    done
    if (( generated_password_count > 0 && preserved_password_count > 0 )); then
      echo "[OK] ${preserved_password_count} lokale PJSIP-Passwoerter wurden beibehalten; ${generated_password_count} wurden neu erzeugt."
    elif (( generated_password_count > 0 )); then
      echo "[OK] ${generated_password_count} lokale PJSIP-Passwoerter wurden sicher generiert; Ausgabe nur in ENV/Installationsbericht."
    else
      echo "[OK] ${preserved_password_count} lokale PJSIP-Passwoerter wurden aus der vorhandenen ENV beibehalten."
    fi
  fi

  local capacity_deviation="n" capacity_confirm="n" reachable_phone_capacity="$PROVIDER_PHONE_LIMIT"
  [[ "$PROVIDER_CHANNEL_LIMIT" == "4" ]] || capacity_deviation="y"
  [[ "$PROVIDER_PHONE_LIMIT" == "3" ]] || capacity_deviation="y"
  if [[ "${KFX_QUEUE_ONLY:-${QUEUE_ONLY:-n}}" != "y" ]]; then
    [[ "$PROVIDER_FAX_LIMIT" == "3" ]] || capacity_deviation="y"
  fi
  [[ "$QUEUE_MAX_WAITING" == "5" ]] || capacity_deviation="y"
  [[ "$PHONE_OUT_COUNTS_PROVIDER_LIMIT" == "y" ]] || capacity_deviation="y"
  if [[ "$SIPGATE_OVERFLOW_ENABLED" == "y" ]]; then
    reachable_phone_capacity=$((reachable_phone_capacity + SIPGATE_OVERFLOW_CHANNEL_LIMIT))
    [[ "$SIPGATE_OVERFLOW_CHANNEL_LIMIT" == "2" ]] || capacity_deviation="y"
  fi
  if (( QUEUE_MAX_WAITING > reachable_phone_capacity )); then
    echo "[WARN] Die Warteschlange (${QUEUE_MAX_WAITING}) ist groesser als die gleichzeitig erreichbare externe Telefonkapazitaet (${reachable_phone_capacity})."
  fi
  if [[ "$capacity_deviation" == "y" ]]; then
    echo
    echo "ACHTUNG: Mindestens eine Kanalgrenze weicht von den empfohlenen Vorgaben ab."
    echo "Das kann massive Stabilitaetsprobleme, Faxabbrueche, RTP-Probleme oder Provider-Ablehnungen verursachen."
    ask_yes_no capacity_confirm "Abweichende Werte trotzdem verbindlich uebernehmen?" "n"
    [[ "$capacity_confirm" == "y" ]] || die "Installation wegen nicht bestaetigter Kanalgrenzen abgebrochen."
  fi

  echo "Hinweis: Bei Busy kann eine providerseitige Umleitung z.B. mit #67*Zielrufnummer# eingerichtet werden."
  echo "Der genaue Steuercode ist provider-/anschlussabhaengig und vor Verwendung zu pruefen."
}

write_phone_options_to_env(){
  local file="${1:-$ENVFILE}" index ext password_var password prefix suffix source_var
  python3 - "$file" <<'PY'
from pathlib import Path
import sys

path = Path(sys.argv[1])
lines = path.read_text(encoding="utf-8").splitlines() if path.exists() else []
prefixes = (
    "KFX_PHONE_",
    "KFX_PROVIDER_CHANNEL_LIMIT=",
    "KFX_PROVIDER_PHONE_LIMIT=",
    "KFX_PROVIDER_FAX_LIMIT=",
    "KFX_QUEUE_MAX_WAITING=",
    "KFX_SIPGATE_OVERFLOW_",
)
path.write_text("\n".join(line for line in lines if not line.startswith(prefixes)) + "\n", encoding="utf-8")
PY
  {
    printf '\n# optionale Telefoniewarteschlange\n'
    printf 'KFX_PHONE_QUEUE_ENABLED=%s\n' "${PHONE_QUEUE_ENABLED:-n}"
    printf 'KFX_PHONE_COUNT=%s\n' "${PHONE_COUNT:-0}"
    printf 'KFX_PHONE_FIRST_EXTENSION=%s\n' "${PHONE_FIRST_EXTENSION:-201}"
    printf 'KFX_PHONE_INTERNAL_PORT=%s\n' "${PHONE_INTERNAL_PORT:-5060}"
    printf 'KFX_PHONE_BIND_IFACE=%s\n' "$(quote_env_value "${PHONE_BIND_IFACE:-}")"
    printf 'KFX_PHONE_BIND_IP=%s\n' "$(quote_env_value "${PHONE_BIND_IP:-}")"
    printf 'KFX_PHONE_LOCAL_CIDR=%s\n' "$(quote_env_value "${PHONE_LOCAL_CIDR:-}")"
    printf 'KFX_PHONE_REMOTE_ACCESS_ENABLED=%s\n' "${PHONE_REMOTE_ACCESS_ENABLED:-n}"
    printf 'KFX_PHONE_ALLOWED_CIDR=%s\n' "$(quote_env_value "${PHONE_ALLOWED_CIDR:-${PHONE_LOCAL_CIDR:-}}")"
    printf 'KFX_PHONE_SEPARATE_OUTBOUND=%s\n' "${PHONE_SEPARATE_OUTBOUND:-n}"
    printf 'KFX_PHONE_OUT_COUNTS_PROVIDER_LIMIT=%s\n' "${PHONE_OUT_COUNTS_PROVIDER_LIMIT:-y}"
    printf 'KFX_PROVIDER_CHANNEL_LIMIT=%s\n' "${PROVIDER_CHANNEL_LIMIT:-4}"
    printf 'KFX_PROVIDER_PHONE_LIMIT=%s\n' "${PROVIDER_PHONE_LIMIT:-3}"
    printf 'KFX_PROVIDER_FAX_LIMIT=%s\n' "${PROVIDER_FAX_LIMIT:-3}"
    printf 'KFX_QUEUE_MAX_WAITING=%s\n' "${QUEUE_MAX_WAITING:-5}"
    printf 'KFX_SIPGATE_OVERFLOW_ENABLED=%s\n' "${SIPGATE_OVERFLOW_ENABLED:-n}"
    printf 'KFX_SIPGATE_OVERFLOW_CHANNEL_LIMIT=%s\n' "${SIPGATE_OVERFLOW_CHANNEL_LIMIT:-2}"
    printf 'KFX_SIPGATE_OVERFLOW_SIP_ID=%s\n' "$(quote_env_value "${SIPGATE_OVERFLOW_SIP_ID:-}")"
    printf 'KFX_SIPGATE_OVERFLOW_SIP_PASSWORD=%s\n' "$(quote_env_value "${SIPGATE_OVERFLOW_SIP_PASSWORD:-}")"
    printf 'KFX_SIPGATE_OVERFLOW_DID=%s\n' "$(quote_env_value "${SIPGATE_OVERFLOW_DID:-}")"
    printf 'KFX_SIPGATE_OVERFLOW_DOMAIN=%s\n' "$(quote_env_value "${SIPGATE_OVERFLOW_DOMAIN:-sipconnect.sipgate.de}")"
    printf 'KFX_SIPGATE_OVERFLOW_IDENTIFY_MATCH=%s\n' "$(quote_env_value "${SIPGATE_OVERFLOW_IDENTIFY_MATCH:-217.10.68.150}")"
    for prefix in PHONE_IN PHONE_OUT; do
      for suffix in PROVIDER PROVIDER_LABEL SIP_USER SIP_NUMBER SIP_PASSWORD SIP_DOMAIN SIP_OUTBOUND_PROXY SIP_IDENTIFY_MATCH SIP_EXPIRATION PJSIP_CLIENT_URI PJSIP_FROM_USER; do
        source_var="${prefix}_${suffix}"
        printf 'KFX_%s_%s=%s\n' "$prefix" "$suffix" "$(quote_env_value "${!source_var-}")"
      done
    done
    if [[ "${PHONE_QUEUE_ENABLED:-n}" == "y" ]]; then
      for (( index=0; index<PHONE_COUNT; index++ )); do
        ext=$((PHONE_FIRST_EXTENSION + index))
        password_var="PHONE_ENDPOINT_${ext}_PASSWORD"
        password="${!password_var-}"
        [[ -n "$password" ]] || die "Generiertes Passwort fuer Nebenstelle ${ext} fehlt."
        printf 'KFX_PHONE_ENDPOINT_%s_PASSWORD=%s\n' "$ext" "$(quote_env_value "$password")"
      done
    fi
  } >>"$file"
  chmod 0600 "$file"
}

detect_current_user_candidate(){
  local cand=""
  cand="${SUDO_USER:-}"
  if [[ -z "$cand" || "$cand" == "root" || "$cand" == "admin" ]]; then
    cand="$(logname 2>/dev/null || true)"
  fi
  if [[ -z "$cand" || "$cand" == "root" || "$cand" == "admin" ]]; then
    cand="$(getent passwd | awk -F: '$3 >= 1000 && $3 < 60000 && $1 != "admin" && $1 != "nobody" {print $1; exit}')"
  fi
  if [[ -n "$cand" && "$cand" != "root" && "$cand" != "admin" ]] && id "$cand" >/dev/null 2>&1; then
    printf '%s\n' "$cand"
  fi
}

quote_env_value(){
  local s="${1-}"
  s="${s//\\/\\\\}"
  s="${s//\"/\\\"}"
  s="${s//\$/\\$}"
  s="${s//\`/\\\`}"
  printf '"%s"' "$s"
}

upsert_env_line(){
  local key="$1" value="$2" file="${3:-$ENVFILE}"
  if grep -qE "^${key}=" "$file" 2>/dev/null; then
    sed -i -E "s|^${key}=.*|${key}=${value}|" "$file"
  else
    printf '%s=%s\n' "$key" "$value" >>"$file"
  fi
}

ask_file_refresh(){
  local var="$1" file="$2" prompt="$3" default="n"
  if [[ -n "$package_root" ]]; then
    printf -v "$var" '%s' n
  else
    [[ -s "$file" ]] || default="y"
    ask_yes_no "$var" "$prompt" "$default"
  fi
}

confirm_kim_certificate(){
  local service="$1" host="$2" port="$3" variable="$4" pin approved
  pin="$(python3 - "$host" "$port" <<'PY'
import hashlib, socket, ssl, sys
host, port = sys.argv[1:]
context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
context.minimum_version = ssl.TLSVersion.TLSv1_2
context.check_hostname = False
context.verify_mode = ssl.CERT_NONE
with socket.create_connection((host, int(port)), timeout=10) as raw:
    with context.wrap_socket(raw, server_hostname=host) as sock:
        print(hashlib.sha256(sock.getpeercert(binary_form=True)).hexdigest())
PY
)" || die "$service TLS-Verbindung fehlgeschlagen. Server und Port prüfen."
  [[ "$pin" =~ ^[0-9a-f]{64}$ ]] || die "Kein gültiger Fingerabdruck für $service."
  if [[ "${!variable:-}" != "$pin" ]]; then
    echo "$service auf $host, Port $port – Zertifikat SHA-256"
    echo "$pin"
    ask_yes_no approved "Fingerabdruck geprüft und Zertifikat vertrauenswürdig?" n
    [[ "$approved" == y ]] || die "$service-Zertifikat abgelehnt."
    printf -v "$variable" '%s' "$pin"
  fi
}

collect_kim_options(){
  [[ "$kim_enabled" == y ]] || return 0
  if [[ "${KFX_KIM_ENABLED:-n}" == y && "$setup_mode" != edit-kim && "$setup_mode" != add-kim ]]; then
    echo "[OK] Vorhandene KIM-Einstellungen bleiben erhalten. Änderungen über „KIM konfigurieren“."
    REMOTE_REFRESH_KIM="${KFX_REMOTE_REFRESH_KIM:-n}"
    touch "$candidate.keep-kim"
    return 0
  fi
  local change=y
  sep "KIM-Versand und TI-Verzeichnis (TLS ab Verbindungsbeginn)"
  if [[ "$RESET_OPTS" == y || -z "${KFX_KIM_SMTP_PASSWORD:-}" || -z "${KFX_KIM_SENDER:-}" ]]; then
    ask_int_range KFX_KIM_PRINTER_COUNT "Anzahl KIM-Drucker" "${KFX_KIM_PRINTER_COUNT:-1}" 1 100
    ask_int_range KFX_KIM_PDF_COUNT "PDF zu KIM (1 gemeinsam, ab 2 je Arbeitsplatz)" "${KFX_KIM_PDF_COUNT:-1}" 1 100
    ask_default KFX_KIM_SENDER "KIM-Absenderadresse" "${KFX_KIM_SENDER:-}"
    [[ "$KFX_KIM_SENDER" =~ ^[^[:space:]@\<\>,]+@[^[:space:]@\<\>,]+\.[^[:space:]@\<\>,]+$ ]] || die "KIM-Absenderadresse ungültig."
    ask_default KFX_KIM_SMTP_HOST "KIM SMTP-Server" "${KFX_KIM_SMTP_HOST:-}"
    ask_int_range KFX_KIM_SMTP_PORT "SMTP-Port (TLS)" "${KFX_KIM_SMTP_PORT:-10025}" 1 65535
    ask_default KFX_KIM_SMTP_USER "Vollständiger SMTP-Benutzername einschließlich Aufrufkontext" "${KFX_KIM_SMTP_USER:-}"
    [[ -n "$KFX_KIM_SMTP_USER" ]] || die "SMTP-Benutzername fehlt."
    if [[ -n "${KFX_KIM_SMTP_PASSWORD:-}" ]]; then
      ask_yes_no change "Gespeichertes SMTP-Passwort ändern?" n
    fi
    if [[ "$change" == y ]]; then read_secret_twice KFX_KIM_SMTP_PASSWORD "SMTP-Passwort"; fi
    ask_default KFX_KIM_LDAP_HOST "TI-Verzeichnis LDAP-Server" "${KFX_KIM_LDAP_HOST:-}"
    ask_int_range KFX_KIM_LDAP_PORT "LDAPS-Port" "${KFX_KIM_LDAP_PORT:-636}" 1 65535
  fi
  [[ -n "$KFX_KIM_SMTP_HOST" && -n "$KFX_KIM_LDAP_HOST" ]] || die "SMTP- und LDAP-Server erforderlich."
  confirm_kim_certificate SMTP "$KFX_KIM_SMTP_HOST" "$KFX_KIM_SMTP_PORT" KFX_KIM_SMTP_PIN
  confirm_kim_certificate LDAPS "$KFX_KIM_LDAP_HOST" "$KFX_KIM_LDAP_PORT" KFX_KIM_LDAP_PIN
  ask_file_refresh REMOTE_REFRESH_KIM /usr/local/lib/kienzlefax-installer/cache/kienzlekim.py "KIM-Modul holen/aktualisieren?"
}

write_kim_options(){
  local file="$1" key saved_kim=""
  if [[ -f "$candidate.keep-kim" ]]; then
    saved_kim="$(grep -E '^KFX_(KIM_[A-Z0-9_]+|REMOTE_REFRESH_KIM)=' "$candidate")"
  fi
  sed -i -E '/^KFX_(KIM_[A-Z0-9_]+|REMOTE_REFRESH_KIM|FAX_ENABLED)=/d' "$file"
  if [[ -n "$saved_kim" ]]; then
    printf 'KFX_FAX_ENABLED=%s\n%s\n' "$fax_enabled" "$saved_kim" >>"$file"
    chmod 0600 "$file"
    return 0
  fi
  {
    printf 'KFX_FAX_ENABLED=%s\nKFX_KIM_ENABLED=%s\nKFX_REMOTE_REFRESH_KIM=%s\n' "$fax_enabled" "$kim_enabled" "${REMOTE_REFRESH_KIM:-n}"
    for key in KFX_KIM_PRINTER_COUNT KFX_KIM_PDF_COUNT KFX_KIM_SENDER KFX_KIM_SMTP_HOST KFX_KIM_SMTP_PORT KFX_KIM_SMTP_USER KFX_KIM_SMTP_PASSWORD KFX_KIM_SMTP_PIN KFX_KIM_LDAP_HOST KFX_KIM_LDAP_PORT KFX_KIM_LDAP_PIN; do
      if [[ -n "${!key:-}" ]]; then
        printf '%s=%s\n' "$key" "$(quote_env_value "${!key}")"
      fi
    done
  } >>"$file"
  chmod 0600 "$file"
}

collect_run_options(){
  local cache_dir="/usr/local/lib/kienzlefax-installer/cache" phone_enabled=""
  if [[ -z "$package_root" ]]; then
    case "|${KFX_PROVIDER:-}|${PHONE_IN_PROVIDER:-${KFX_PHONE_IN_PROVIDER:-}}|${PHONE_OUT_PROVIDER:-${KFX_PHONE_OUT_PROVIDER:-}}|" in
      *'|fonial|'*|*'|voip2gsm|'*)
        echo "Fuer Fonial/voip2gsm bitte beim ersten Update die folgenden drei Provider- und Dialplanmodule aktualisieren." ;;
    esac
  fi
  ask_file_refresh REMOTE_REFRESH_EXTENSIONS "${cache_dir}/extensions.sh" "Remote-Datei extensions.sh holen/aktualisieren?"
  ask_file_refresh REMOTE_REFRESH_PJSIP_PROVIDER "${cache_dir}/pjsip-provider.sh" "Remote-Datei pjsip-provider.sh holen/aktualisieren?"
  ask_file_refresh REMOTE_REFRESH_TELEFONIE_QUEUE "${cache_dir}/telefonie-queue.sh" "Remote-Datei telefonie-queue.sh holen/aktualisieren?"
  phone_enabled="${PHONE_QUEUE_ENABLED:-${KFX_PHONE_QUEUE_ENABLED:-n}}"
  if [[ "$plan_phone_queue" == y ]]; then
    RUN_WIREGUARD_INSTALLER="$package_wireguard"
    REMOTE_REFRESH_WIREGUARD_INSTALLER="n"
  elif [[ "$phone_enabled" == "y" ]]; then
    ask_yes_no RUN_WIREGUARD_INSTALLER \
      "WireGuard-Telefonie-Installer nach Abschluss separat ausfuehren?" "n"
    if [[ "$RUN_WIREGUARD_INSTALLER" == "y" ]]; then
      ask_file_refresh REMOTE_REFRESH_WIREGUARD_INSTALLER "${cache_dir}/wireguard-installer.sh" "Remote-Datei wireguard-installer.sh holen/aktualisieren?"
    else
      REMOTE_REFRESH_WIREGUARD_INSTALLER="n"
    fi
  else
    RUN_WIREGUARD_INSTALLER="n"
    REMOTE_REFRESH_WIREGUARD_INSTALLER="n"
    echo "[INFO] WireGuard-Telefonie-Folgeinstaller uebersprungen: Telefoniewarteschlange ist deaktiviert."
  fi
  if [[ "${KFX_QUEUE_ONLY:-${QUEUE_ONLY:-n}}" == "y" ]]; then
    REMOTE_REFRESH_PJSIP_1UND1="n"
    REMOTE_REFRESH_WORKER="n"
    REMOTE_REFRESH_AGI="n"
    REMOTE_REFRESH_PDF_WITH_HEADER="n"
    REMOTE_REFRESH_SCAN_OCR="n"
    WEB_REFRESH="n"
    if [[ "$kim_enabled" == y ]]; then
      ask_file_refresh WEB_REFRESH /var/www/html/kienzlefax.php "Weboberflaeche neu herunterladen/aktualisieren?"
    else
      echo "[INFO] Queue-only: Fax-, OCR-, Worker- und Webmodule werden nicht abgefragt."
    fi
  else
    ask_file_refresh REMOTE_REFRESH_PJSIP_1UND1 "${cache_dir}/pjsip-1und1.sh" "Remote-Datei pjsip-1und1.sh holen/aktualisieren?"
    ask_file_refresh REMOTE_REFRESH_WORKER "${cache_dir}/worker.sh" "Remote-Datei worker.sh holen/aktualisieren?"
    ask_file_refresh REMOTE_REFRESH_AGI "${cache_dir}/agi.sh" "Remote-Datei agi.sh holen/aktualisieren?"
    ask_file_refresh REMOTE_REFRESH_PDF_WITH_HEADER "${cache_dir}/pdf_with_header.sh" "Remote-Datei pdf_with_header.sh holen/aktualisieren?"
    ask_file_refresh REMOTE_REFRESH_SCAN_OCR "${cache_dir}/scan_ocr.sh" "Remote-Datei scan_ocr.sh holen/aktualisieren?"
    ask_file_refresh WEB_REFRESH /var/www/html/kienzlefax.php "Weboberflaeche neu herunterladen/aktualisieren?"
  fi
  ask_yes_no AST_MANUAL_MENUSELECT "Asterisk-Modulauswahl manuell zur Pruefung oeffnen? Beenden mit X" "n"

  if command -v asterisk >/dev/null 2>&1; then
    ask_yes_no AST_REBUILD "Asterisk ist bereits installiert. Nochmal aus Source kompilieren?" "n"
  else
    AST_REBUILD="y"
    log "[INFO] Asterisk ist noch nicht installiert; Build wird ausgefuehrt."
  fi

  if [[ "${KFX_QUEUE_ONLY:-${QUEUE_ONLY:-n}}" == "y" ]]; then
    INSTALL_REPORT="n"
    echo "[INFO] Queue-only: Kein Installations-PDF; Konfiguration bleibt in ${ENVFILE}."
  else
    ask_yes_no INSTALL_REPORT "Installationsbericht mit Klartext-Passwoertern erzeugen?" "y"
  fi

  REMOVE_USER_NAME=""
  REMOVE_USER_HOME="n"
  CURRENT_USER_CANDIDATE="$(detect_current_user_candidate || true)"
  if [[ "${KFX_QUEUE_ONLY:-${QUEUE_ONLY:-n}}" != "y" && -n "$CURRENT_USER_CANDIDATE" ]]; then
    ask_yes_no REMOVE_CURRENT_USER "Aktuellen Benutzer '${CURRENT_USER_CANDIDATE}' am Ende entfernen?" "n"
    if [[ "$REMOVE_CURRENT_USER" == "y" ]]; then
      REMOVE_USER_NAME="$CURRENT_USER_CANDIDATE"
      ask_yes_no REMOVE_USER_HOME "Home-Verzeichnis von '${CURRENT_USER_CANDIDATE}' ebenfalls loeschen?" "n"
    fi
  fi
}

write_run_options_to_env(){
  local remove_user_name_env
  remove_user_name_env="$(quote_env_value "${REMOVE_USER_NAME:-}")"
  upsert_env_line KFX_REMOTE_REFRESH "per-file"
  upsert_env_line KFX_REMOTE_REFRESH_EXTENSIONS "${REMOTE_REFRESH_EXTENSIONS:-n}"
  upsert_env_line KFX_REMOTE_REFRESH_PJSIP_PROVIDER "${REMOTE_REFRESH_PJSIP_PROVIDER:-n}"
  upsert_env_line KFX_REMOTE_REFRESH_PJSIP_1UND1 "${REMOTE_REFRESH_PJSIP_1UND1:-n}"
  upsert_env_line KFX_REMOTE_REFRESH_TELEFONIE_QUEUE "${REMOTE_REFRESH_TELEFONIE_QUEUE:-n}"
  upsert_env_line KFX_RUN_WIREGUARD_INSTALLER "${RUN_WIREGUARD_INSTALLER:-n}"
  upsert_env_line KFX_REMOTE_REFRESH_WIREGUARD_INSTALLER "${REMOTE_REFRESH_WIREGUARD_INSTALLER:-n}"
  upsert_env_line KFX_REMOTE_REFRESH_WORKER "${REMOTE_REFRESH_WORKER:-n}"
  upsert_env_line KFX_REMOTE_REFRESH_AGI "${REMOTE_REFRESH_AGI:-n}"
  upsert_env_line KFX_REMOTE_REFRESH_PDF_WITH_HEADER "${REMOTE_REFRESH_PDF_WITH_HEADER:-n}"
  upsert_env_line KFX_REMOTE_REFRESH_SCAN_OCR "${REMOTE_REFRESH_SCAN_OCR:-n}"
  upsert_env_line KFX_WEB_REFRESH "${WEB_REFRESH:-y}"
  upsert_env_line KFX_ASTERISK_MANUAL_MENUSELECT "${AST_MANUAL_MENUSELECT:-n}"
  upsert_env_line KFX_REBUILD_ASTERISK "${AST_REBUILD:-y}"
  upsert_env_line KFX_INSTALL_REPORT_WITH_PASSWORDS "${INSTALL_REPORT:-y}"
  upsert_env_line KFX_REMOVE_USER_NAME "${remove_user_name_env}"
  upsert_env_line KFX_REMOVE_USER_HOME "${REMOVE_USER_HOME:-n}"
  chmod 0600 "$ENVFILE"
}

backup_file_ts(){
  local f="$1"
  local stamp=".old.kienzlefax.$(date +%Y%m%d-%H%M%S)"
  if [[ -e "$f" ]]; then
    cp -a "$f" "${f}${stamp}" 2>/dev/null || true
    log "backup: $f -> ${f}${stamp}"
  fi
}

ENVFILE="$candidate"

DEFAULT_SIP_BIND_PORT="${DEFAULT_SIP_BIND_PORT:-5070}"
DEFAULT_PHONE_INTERNAL_PORT="${DEFAULT_PHONE_INTERNAL_PORT:-5060}"
DEFAULT_RTP_START="${DEFAULT_RTP_START:-12000}"
DEFAULT_RTP_END="${DEFAULT_RTP_END:-12049}"
ASTERISK_GIT_REF_DEFAULT="${ASTERISK_GIT_REF_DEFAULT:-20}"
DEFAULT_AMI_SECRET="${DEFAULT_AMI_SECRET:-mysecret}"

sep "Optionen / Hostname / Provider-Daten"

if [[ -f "$ENVFILE" ]]; then
  # Vorhandene Werte frueh laden, damit lokale Telefon-Passwoerter bei einer
  # erneuten Grundkonfiguration beibehalten werden koennen.
  # shellcheck disable=SC1090
  source "$ENVFILE"
fi

# Das Fachmenü nutzt dieselben Providerdialoge wie die Erstinstallation.
# Nur die angefragten Felder gehen in eine private Entwurfsdatei.
if [[ "$setup_mode" == edit-provider ]]; then
  saved="$8"
  [[ "$saved" =~ ^KFX(_PHONE_IN|_PHONE_OUT|_FAX_[0-9]+)?$ || "$saved" == NEW ]] || exit 3
  if [[ "$saved" == NEW ]]; then saved=""; fi
  collect_provider_config LINE "$9" "$saved"
  umask 077
  {
    for suffix in PROVIDER PROVIDER_LABEL SIP_NUMBER SIP_USER SIP_PASSWORD SIP_DOMAIN SIP_OUTBOUND_PROXY SIP_IDENTIFY_MATCH SIP_EXPIRATION PJSIP_CLIENT_URI PJSIP_FROM_USER; do
      key="LINE_$suffix"
      printf 'KFX_%s=%s\n' "$suffix" "$(quote_env_value "${!key}")"
    done
  } >"$candidate.line"
  exit 0
fi

configure_hostname(){
  ask_default KFX_HOSTNAME "Hostname für diese Maschine (z.B. fax)" "${KFX_HOSTNAME:-}"
  [[ -n "${KFX_HOSTNAME}" ]] || die "Hostname darf nicht leer sein."
  touch "$candidate.hostname"

}

kim_enabled=n
fax_enabled=y
kim_only=n
if [[ -n "$plan_queue_only" ]]; then
  QUEUE_ONLY="$plan_queue_only"
  kim_enabled="$plan_kim"
  if [[ "$plan_kim" == y && "$plan_phone_queue" == n && "$QUEUE_ONLY" == y ]]; then kim_only=y; fi
else
  echo "Betriebsart wählen"
  echo "  1  Vollständiges Kienzlefax (Fax, optional Telefoniewarteschlange, vorhandenes KIM bleibt)"
  echo "  2  Nur Telefoniewarteschlange"
  echo "  3  Nur KIM"
  echo "  4  Fax und KIM (optional Telefoniewarteschlange)"
  echo "  5  KIM und Telefoniewarteschlange (Basis für KienzleFon ohne Fax)"
  mode_default=1
  if [[ "${KFX_QUEUE_ONLY:-n}" == y ]]; then mode_default=2; fi
  if [[ "${KFX_KIM_ENABLED:-n}" == y ]]; then
    mode_default=4
    if [[ "${KFX_FAX_ENABLED:-y}" == n ]]; then
      mode_default=3
      if [[ "${KFX_PHONE_QUEUE_ENABLED:-n}" == y ]]; then mode_default=5; fi
    fi
  fi
  while true; do
    ask_default mode_choice "Betriebsart (1 bis 5)" "$mode_default"
    case "$mode_choice" in
      1)
        QUEUE_ONLY=n
        if [[ "${KFX_KIM_ENABLED:-n}" == y ]]; then
          kim_enabled=y
        elif [[ ! -f "$ENVFILE" ]]; then
          ask_yes_no kim_enabled "Auch KIM einrichten?" n
        fi
        break ;;
      2) QUEUE_ONLY=y; break ;;
      3) QUEUE_ONLY=y; kim_enabled=y; kim_only=y; break ;;
      4) QUEUE_ONLY=n; kim_enabled=y; break ;;
      5) QUEUE_ONLY=y; kim_enabled=y; break ;;
      *) echo "Bitte 1 bis 5 wählen." ;;
    esac
  done
fi
# Die vorhandenen Asterisk-Generatoren nutzen QUEUE_ONLY für einen Betrieb ohne Fax.
if [[ "$QUEUE_ONLY" == y ]]; then
  fax_enabled=n
  echo "[INFO] Vorhandene Faxkomponenten bleiben installiert."
fi
if [[ "$kim_enabled" == y ]]; then
  echo "[OK] KIM-Versand aktiviert."
elif [[ "$QUEUE_ONLY" == y ]]; then
  echo "[OK] Betriebsart: Nur Telefoniewarteschlange."
else
  echo "[OK] Betriebsart: Vollständiges Kienzlefax."
fi

if [[ "$setup_mode" == edit-kim ]]; then
  RESET_OPTS=y
  if [[ "$kim_only" == y ]]; then upsert_env_line KFX_QUEUE_ONLY n; fi
  collect_kim_options
  write_kim_options "$ENVFILE"
  exit 0
fi
# Beim Ergänzen von KIM bleiben alle anderen Fachoptionen unverändert.
if [[ "$setup_mode" == add-kim ]]; then
  RESET_OPTS=n
  collect_kim_options
  write_kim_options "$ENVFILE"
  exit 0
fi
RESET_OPTS=y
if [[ -f "$ENVFILE" ]]; then
  if [[ "$setup_mode" == protected ]]; then
    [[ "$kim_only" != y && "${KFX_QUEUE_ONLY:-n}" == "$QUEUE_ONLY" ]] ||
      die "KienzleFon ist eingerichtet. Neue Rollen über den Rollenplan ergänzen. Die Praxisqueue bleibt aktiv."
    echo "[INFO] KienzleFon ist eingerichtet. Rufnummern und Warteschlange separat im Fachmenü ändern."
    RESET_OPTS=n
  elif [[ "$setup_mode" == add-* ]]; then
    RESET_OPTS=n
  else
    ask_yes_no RESET_OPTS "Vorhandene Optionen gefunden (/etc/kienzlefax-installer.env). Neu setzen?" "n"
  fi
  if [[ "$RESET_OPTS" == n && "$kim_only" != y && "${KFX_QUEUE_ONLY:-n}" != "$QUEUE_ONLY" ]]; then
    log "[INFO] Die Betriebsart wechselt. Die Grunddaten der gewählten Betriebsart werden erfasst."
    RESET_OPTS=y
  fi
fi
if [[ "${KFX_FAX_ENABLED:-y}" == n && "${KFX_PHONE_QUEUE_ENABLED:-n}" == n && "$kim_only" != y ]]; then
  RESET_OPTS=y
fi
KFX_QUEUE_ONLY="$QUEUE_ONLY"
collect_kim_options

if [[ "$kim_only" == y ]]; then
  if [[ "$RESET_OPTS" == y || -z "${KFX_HOSTNAME:-}" ]]; then
    configure_hostname
  fi
  ask_file_refresh WEB_REFRESH /var/www/html/kienzlefax.php "Weboberflaeche neu herunterladen/aktualisieren?"
  env_tmp="$(mktemp "${ENVFILE}.XXXXXX")"
  trap 'rm -f -- "$env_tmp"' EXIT
  if [[ -f "$ENVFILE" ]]; then cat "$ENVFILE" > "$env_tmp"; fi
  sed -i -E '/^KFX_HOSTNAME=/d' "$env_tmp"
  printf 'KFX_HOSTNAME=%s\n' "$(quote_env_value "$KFX_HOSTNAME")" >>"$env_tmp"
  upsert_env_line KFX_QUEUE_ONLY n "$env_tmp"
  upsert_env_line KFX_PHONE_QUEUE_ENABLED n "$env_tmp"
  AST_REBUILD=n
  INSTALL_REPORT=n
  ENVFILE="$env_tmp" write_run_options_to_env
  write_kim_options "$env_tmp"
  bash -n "$env_tmp"
  mv -f -- "$env_tmp" "$ENVFILE"
  trap - EXIT
  exit 0
fi

if [[ "$setup_mode" == protected ]]; then
  write_kim_options "$ENVFILE"
  exit 0
fi
if [[ "$RESET_OPTS" == "n" ]]; then
  if [[ "${KFX_QUEUE_ONLY:-n}" != "y" && ( -z "${KFX_ADMIN_PASSWORD:-}" || -z "${KFX_PROVIDER:-}" || -z "${KFX_SIP_USER:-}" || -z "${KFX_FAX_PRINTER_COUNT:-}" || -z "${KFX_PDF_INPUT_COUNT:-}" ) ]]; then
    log "[INFO] Vorhandene Optionen sind aelter als 3.3.8; Eingaben werden neu gesammelt."
    RESET_OPTS="y"
  elif [[ "${KFX_QUEUE_ONLY:-n}" == "y" && ( -z "${KFX_PHONE_QUEUE_ENABLED:-}" || -z "${KFX_PHONE_IN_SIP_USER:-}" ) ]]; then
    log "[INFO] Queue-only-Grundoptionen fehlen; Eingaben werden neu gesammelt."
    RESET_OPTS="y"
  else
    log "[OK] Verwende vorhandene Grundkonfiguration aus ${ENVFILE}"
    # Rollenwahl und zugehörige Optionen gemeinsam veröffentlichen.
    env_tmp="$(mktemp "${ENVFILE}.XXXXXX")"
    trap 'rm -f -- "$env_tmp"' EXIT
    cat "$ENVFILE" > "$env_tmp"
    upsert_env_line KFX_QUEUE_ONLY "$QUEUE_ONLY" "$env_tmp"
    if [[ "$plan_phone_queue" == n && "${KFX_PHONE_QUEUE_ENABLED:-n}" == y ]]; then
      # Gespeicherte Telefoniezugänge für eine spätere Reaktivierung erhalten.
      upsert_env_line KFX_PHONE_QUEUE_ENABLED n "$env_tmp"
      KFX_PHONE_QUEUE_ENABLED=n
    fi
    if [[ ( "$plan_phone_queue" == y || "$QUEUE_ONLY" == y ) && ( "${KFX_PHONE_QUEUE_ENABLED:-n}" != y || -z "${KFX_PHONE_IN_SIP_USER:-}" ) ]] ||
       [[ -z "${KFX_PHONE_QUEUE_ENABLED+x}" || -z "${KFX_PHONE_REMOTE_ACCESS_ENABLED+x}" || -z "${KFX_PHONE_ALLOWED_CIDR+x}" || -z "${KFX_PROVIDER_CHANNEL_LIMIT+x}" || -z "${KFX_PROVIDER_PHONE_LIMIT+x}" || -z "${KFX_PROVIDER_FAX_LIMIT+x}" || -z "${KFX_QUEUE_MAX_WAITING+x}" || -z "${KFX_PHONE_OUT_COUNTS_PROVIDER_LIMIT+x}" || -z "${KFX_SIPGATE_OVERFLOW_ENABLED+x}" ]]; then
      sep "Neue Grundoptionen: Telefoniewarteschlange und Kanalgrenzen"
      collect_phone_options
      write_phone_options_to_env "$env_tmp"
      # shellcheck disable=SC1090
      source "$env_tmp"
      log "[OK] Telefonie-Grundoptionen ergänzt."
    fi
    sep "Laufoptionen fuer diese Installation"
    collect_run_options
    ENVFILE="$env_tmp" write_run_options_to_env
    write_kim_options "$env_tmp"
    bash -n "$env_tmp"
    mv -f -- "$env_tmp" "$ENVFILE"
    trap - EXIT
    log "[OK] Laufoptionen aktualisiert in ${ENVFILE}"
    exit 0
  fi
fi

configure_hostname

if [[ "$QUEUE_ONLY" != "y" ]]; then
# Bisher wirksame Legacy-Werte beim Neuschreiben in die KFX-Felder uebernehmen.
KFX_SIP_USER="${PJSIP_USER:-${KFX_SIP_USER:-${KFX_SIP_NUMBER:-}}}"
KFX_SIP_PASSWORD="${PJSIP_PASS:-${KFX_SIP_PASSWORD:-}}"
KFX_PJSIP_CLIENT_URI="${PJSIP_CLIENT_URI:-${KFX_PJSIP_CLIENT_URI:-}}"
[[ -z "${PJSIP_OUTBOUND_PROXY:-}" ]] || KFX_SIP_OUTBOUND_PROXY="$PJSIP_OUTBOUND_PROXY"
[[ -z "${PJSIP_IDENTIFY_MATCH:-}" ]] || KFX_SIP_IDENTIFY_MATCH="$PJSIP_IDENTIFY_MATCH"
[[ -z "${PJSIP_EXPIRATION:-}" ]] || KFX_SIP_EXPIRATION="$PJSIP_EXPIRATION"
previous_fax_number="${KFX_SIP_NUMBER:-}"
collect_provider_config KFX "die Faxleitung" KFX
SIP_USER="$KFX_SIP_USER"
SIP_NUMBER="$KFX_SIP_NUMBER"
SIP_PASSWORD="$KFX_SIP_PASSWORD"

echo
echo "==== Admin-Passwort (Linux admin + Samba admin) ===="
ADMIN_PASSWORD="${KFX_ADMIN_PASSWORD:-}"
CHANGE_ADMIN_PASSWORD="y"
if [[ -n "$ADMIN_PASSWORD" ]]; then
  ask_yes_no CHANGE_ADMIN_PASSWORD "Gespeichertes Admin-Passwort aendern?" "n"
fi
if [[ "$CHANGE_ADMIN_PASSWORD" == "y" ]]; then
  ask_yes_no ADMIN_PASSWORD_GENERATE "Sicheres Admin-Passwort automatisch generieren?" "y"
  if [[ "$ADMIN_PASSWORD_GENERATE" == "y" ]]; then
    ADMIN_PASSWORD="$(generate_secure_password)"
    echo "[OK] Admin-Passwort wurde generiert. Es steht im Installationsbericht und root-only in ${ENVFILE}."
  else
    echo "Admin-Passwort manuell eingeben (sichtbar aus = nein)."
    read_secret_twice ADMIN_PASSWORD "Admin-Passwort"
  fi
fi

suggested_did="${KFX_FAX_DID:-$SIP_NUMBER}"
if [[ "$suggested_did" == "$previous_fax_number" ]]; then suggested_did="$SIP_NUMBER"; fi
ask_default FAX_DID_IN "FAX DID" "$suggested_did"
FAX_DID="$(sanitize_digits "${FAX_DID_IN:-$SIP_NUMBER}")"
[[ -n "${FAX_DID}" ]] || die "FAX_DID darf nicht leer sein."
unset FAX_DID_IN
if [[ -z "${KFX_FAX_DID:-}" || "${KFX_FAX_ENABLED:-y}" == n || "$setup_mode" == add-fax ]]; then
  ask_yes_no more_faxes "Weitere Faxnummern oder Empfang und Standardabsender einrichten?" n
  if [[ "$more_faxes" == y ]]; then touch "$candidate.fax"; fi
fi

ask_default KFX_PRACTICE_NAME "Praxis-Kopfzeile fuer ausgehende Faxe" "KienzleFax"

ask_int_range FAX_PRINTER_COUNT "Anzahl Faxdrucker fax1..faxN" "5" "1" "100"
ask_int_range PDF_INPUT_COUNT "Anzahl PDF-zu-Fax-Eingaenge" "1" "1" "100"
else
  KFX_PROVIDER="none"
  KFX_PROVIDER_LABEL="Nicht verwendet (Queue-only)"
  echo "DynDNS / Public FQDN ist optional, zur optimalen Provider-Stabilitaet aber empfohlen."
  ask_optional PUBLIC_FQDN "DynDNS / Public FQDN" "${KFX_PUBLIC_FQDN:-}"
  SIP_USER=""
  SIP_NUMBER=""
  SIP_PASSWORD=""
  KFX_SIP_DOMAIN=""
  KFX_SIP_OUTBOUND_PROXY=""
  KFX_SIP_IDENTIFY_MATCH=""
  KFX_SIP_EXPIRATION="300"
  KFX_PJSIP_CLIENT_URI=""
  KFX_PJSIP_FROM_USER=""
  ADMIN_PASSWORD=""
  FAX_DID=""
  KFX_PRACTICE_NAME=""
  FAX_PRINTER_COUNT="0"
  PDF_INPUT_COUNT="0"
fi

ask_default SIP_BIND_PORT "SIP Bind Port (PJSIP extern; Provider-Config)" "${KFX_SIP_BIND_PORT:-$DEFAULT_SIP_BIND_PORT}"
[[ "$SIP_BIND_PORT" =~ ^[0-9]+$ ]] || die "SIP_BIND_PORT ungültig"

ask_default RTP_START "RTP Start-Port" "${KFX_RTP_START:-$DEFAULT_RTP_START}"
ask_default RTP_END   "RTP End-Port"   "${KFX_RTP_END:-$DEFAULT_RTP_END}"
[[ "$RTP_START" =~ ^[0-9]+$ ]] || die "RTP_START ungültig"
[[ "$RTP_END" =~ ^[0-9]+$ ]] || die "RTP_END ungültig"
[ "$RTP_START" -lt "$RTP_END" ] || die "RTP_START muss < RTP_END sein"

echo
sep "Telefoniewarteschlange"
if [[ "$setup_mode" == add-fax ]]; then
  PHONE_QUEUE_ENABLED=y
  [[ "$FAX_DID" != "${KFX_PHONE_IN_SIP_NUMBER:-}" ]] || die "Fax und Telefonie benötigen unterschiedliche Rufnummern."
else
  collect_phone_options
fi

echo
if [[ "$QUEUE_ONLY" == "y" ]]; then
  echo "Hinweis Telefonie-Netzwerk:"
  echo "  Externe Provider-Erreichbarkeit und NAT richten sich nach dem gewaehlten Telefonieprovider."
else
  echo "Hinweis Portweiterleitung nur fuer Fax-Kommunikation:"
  echo "  UDP ${SIP_BIND_PORT} -> dieses System (SIP)"
  echo "  UDP ${RTP_START}-${RTP_END} -> dieses System (RTP)"
fi
echo "Eine feste IP per DHCP-Reservierung im Router wird empfohlen."

sep "Laufoptionen fuer diese Installation"
collect_run_options

KFX_HOSTNAME_ENV="$(quote_env_value "$KFX_HOSTNAME")"
PUBLIC_FQDN_ENV="$(quote_env_value "$PUBLIC_FQDN")"
KFX_PROVIDER_ENV="$(quote_env_value "$KFX_PROVIDER")"
KFX_PROVIDER_LABEL_ENV="$(quote_env_value "$KFX_PROVIDER_LABEL")"
SIP_USER_ENV="$(quote_env_value "$SIP_USER")"
KFX_SIP_DOMAIN_ENV="$(quote_env_value "$KFX_SIP_DOMAIN")"
KFX_SIP_OUTBOUND_PROXY_ENV="$(quote_env_value "$KFX_SIP_OUTBOUND_PROXY")"
KFX_SIP_IDENTIFY_MATCH_ENV="$(quote_env_value "$KFX_SIP_IDENTIFY_MATCH")"
SIP_PASSWORD_ENV="$(quote_env_value "$SIP_PASSWORD")"
ADMIN_PASSWORD_ENV="$(quote_env_value "$ADMIN_PASSWORD")"
KFX_PRACTICE_NAME_ENV="$(quote_env_value "$KFX_PRACTICE_NAME")"
KFX_CALLERID_NAME_ENV="$(quote_env_value "${KFX_CALLERID_NAME:-Fax}")"
REMOVE_USER_NAME_ENV="$(quote_env_value "$REMOVE_USER_NAME")"

# AMI Secret NICHT interaktiv (lokal). Konfigurierbar via DEFAULT_AMI_SECRET oder später in ENVFILE.
AMI_SECRET="${KFX_AMI_SECRET:-$DEFAULT_AMI_SECRET}"
AMI_SECRET_ENV="$(quote_env_value "$AMI_SECRET")"

ask_default AST_REF "Asterisk Git-Ref (Branch/Tag/Commit) für Build" "${ASTERISK_GIT_REF_DEFAULT}"
AST_REF_ENV="$(quote_env_value "$AST_REF")"

env_tmp="$(mktemp "${ENVFILE}.XXXXXX")"
trap 'rm -f -- "$env_tmp"' EXIT
cat >"$env_tmp" <<EENV
# generated by kienzlefax installer
KFX_QUEUE_ONLY=${QUEUE_ONLY}
KFX_HOSTNAME=${KFX_HOSTNAME_ENV}
KFX_PUBLIC_FQDN=${PUBLIC_FQDN_ENV}
KFX_PROVIDER=${KFX_PROVIDER_ENV}
KFX_PROVIDER_LABEL=${KFX_PROVIDER_LABEL_ENV}
KFX_SIP_USER=${SIP_USER_ENV}
KFX_SIP_DOMAIN=${KFX_SIP_DOMAIN_ENV}
KFX_SIP_OUTBOUND_PROXY=${KFX_SIP_OUTBOUND_PROXY_ENV}
KFX_SIP_IDENTIFY_MATCH=${KFX_SIP_IDENTIFY_MATCH_ENV}
KFX_SIP_EXPIRATION=${KFX_SIP_EXPIRATION}
KFX_PJSIP_CLIENT_URI=$(quote_env_value "${KFX_PJSIP_CLIENT_URI:-}")
KFX_PJSIP_FROM_USER=$(quote_env_value "${KFX_PJSIP_FROM_USER:-}")
KFX_PJSIP_ENDPOINT=$(quote_env_value "${KFX_PJSIP_ENDPOINT:-kfx-provider-endpoint}")
KFX_SIP_NUMBER=${SIP_NUMBER}
KFX_SIP_PASSWORD=${SIP_PASSWORD_ENV}
KFX_ADMIN_PASSWORD=${ADMIN_PASSWORD_ENV}
KFX_FAX_DID=${FAX_DID}
KFX_AMI_SECRET=${AMI_SECRET_ENV}
KFX_SIP_BIND_PORT=${SIP_BIND_PORT}
KFX_RTP_START=${RTP_START}
KFX_RTP_END=${RTP_END}
KFX_FAX_PRINTER_COUNT=${FAX_PRINTER_COUNT}
KFX_PDF_INPUT_COUNT=${PDF_INPUT_COUNT}
KFX_AST_REF=${AST_REF_ENV}
KFX_REMOTE_REFRESH=per-file
KFX_REMOTE_REFRESH_EXTENSIONS=${REMOTE_REFRESH_EXTENSIONS}
KFX_REMOTE_REFRESH_PJSIP_PROVIDER=${REMOTE_REFRESH_PJSIP_PROVIDER}
KFX_REMOTE_REFRESH_PJSIP_1UND1=${REMOTE_REFRESH_PJSIP_1UND1}
KFX_REMOTE_REFRESH_TELEFONIE_QUEUE=${REMOTE_REFRESH_TELEFONIE_QUEUE}
KFX_RUN_WIREGUARD_INSTALLER=${RUN_WIREGUARD_INSTALLER}
KFX_REMOTE_REFRESH_WIREGUARD_INSTALLER=${REMOTE_REFRESH_WIREGUARD_INSTALLER}
KFX_REMOTE_REFRESH_WORKER=${REMOTE_REFRESH_WORKER}
KFX_REMOTE_REFRESH_AGI=${REMOTE_REFRESH_AGI}
KFX_REMOTE_REFRESH_PDF_WITH_HEADER=${REMOTE_REFRESH_PDF_WITH_HEADER}
KFX_REMOTE_REFRESH_SCAN_OCR=${REMOTE_REFRESH_SCAN_OCR}
KFX_WEB_REFRESH=${WEB_REFRESH}
KFX_ASTERISK_MANUAL_MENUSELECT=${AST_MANUAL_MENUSELECT}
KFX_REBUILD_ASTERISK=${AST_REBUILD}
KFX_INSTALL_REPORT_WITH_PASSWORDS=${INSTALL_REPORT}
KFX_REMOVE_USER_NAME=${REMOVE_USER_NAME_ENV}
KFX_REMOVE_USER_HOME=${REMOVE_USER_HOME}

# defaults used by dialplan module
KFX_CALLERID_NAME=${KFX_CALLERID_NAME_ENV}

# PDF header used by /usr/local/bin/pdf_with_header.sh
KFX_PRACTICE_NAME=${KFX_PRACTICE_NAME_ENV}
EENV
for key in KFX_PJSIP_REGISTRATION KFX_PJSIP_AUTH KFX_PJSIP_AOR KFX_PJSIP_IDENTIFY KFX_CALLERID_NUM; do
  if [[ -n "${!key-}" ]]; then
    printf '%s=%s\n' "$key" "$(quote_env_value "${!key}")" >>"$env_tmp"
  fi
done
if [[ "$setup_mode" == add-fax ]]; then
  grep -E '^KFX_(PHONE_|SIPGATE_OVERFLOW_|PROVIDER_(PHONE|CHANNEL)_LIMIT=|QUEUE_MAX_WAITING=)' "$ENVFILE" >>"$env_tmp"
  printf 'KFX_PROVIDER_FAX_LIMIT=%s\n' "$(( KFX_PROVIDER_CHANNEL_LIMIT < 3 ? KFX_PROVIDER_CHANNEL_LIMIT : 3 ))" >>"$env_tmp"
else
  write_phone_options_to_env "$env_tmp"
fi
# Nummernverwaltung bleibt auch beim erneuten Schreiben der Grunddaten erhalten.
if [[ -f "$ENVFILE" ]]; then
  grep -E '^KFX_FAX_(LINE_COUNT|DEFAULT|[0-9]+_[A-Z_]+)=' "$ENVFILE" >>"$env_tmp" || [[ $? == 1 ]]
fi
write_kim_options "$env_tmp"
bash -n "$env_tmp"
mv -f -- "$env_tmp" "$ENVFILE"
trap - EXIT

log "[OK] Optionen neu gesetzt in ${ENVFILE}"
EOF
  chmod +x "${MOD_DIR}/00-base.sh"

  # 10-packages
  cat >"${MOD_DIR}/10-packages.sh" <<'EOF'
#!/usr/bin/env bash
set -euo pipefail
die(){ echo "ERROR: $*" >&2; exit 1; }
log(){ echo "[$(date -Is)] $*"; }
sep(){ echo; echo "======================================================================"; echo "== $*"; echo "======================================================================"; }

export DEBIAN_FRONTEND=noninteractive

ENVFILE="/etc/kienzlefax-installer.env"
if [[ -f "$ENVFILE" ]]; then
  # shellcheck disable=SC1090
  source "$ENVFILE"
fi

sep "APT: Update/Upgrade + Pakete"
apt-get update
if [[ "${KFX_ADD_KIM:-n}" != y ]]; then apt-get -y upgrade; fi

NCURSES_DEV_PACKAGE="libncurses5-dev"
if ! apt-cache show "$NCURSES_DEV_PACKAGE" >/dev/null 2>&1; then
  NCURSES_DEV_PACKAGE="libncurses-dev"
fi

COMMON_PACKAGES=(
  ca-certificates curl wget jq
  lsof coreutils iproute2 psmisc
  python3
  build-essential git pkg-config autoconf automake libtool
  libxml2-dev "$NCURSES_DEV_PACKAGE" libedit-dev uuid-dev
  libssl-dev libsqlite3-dev libsrtp2-dev libjansson-dev
  libtiff-dev libspandsp-dev
)
FAX_PACKAGES=(
  acl apache2 libapache2-mod-php
  php php-cli php-sqlite3 php-mbstring sqlite3
  qpdf ghostscript poppler-utils libtiff-tools
  ocrmypdf tesseract-ocr tesseract-ocr-deu tesseract-ocr-eng
  inotify-tools img2pdf python3-pikepdf unpaper
  cups cups-client avahi-daemon avahi-utils
  samba smbclient sudo
  python3-venv python3-pip python3-reportlab sox lame
)
if [[ "${KFX_KIM_ENABLED:-n}" == y ]]; then
  apt-get install -y --no-install-recommends ca-certificates curl openssl python3 python3-reportlab python3-ldap3 \
    apache2 libapache2-mod-php php php-cli php-sqlite3 php-mbstring ghostscript cups cups-client \
    avahi-daemon avahi-utils samba smbclient fonts-dejavu-core
  apt-get install -y --no-install-recommends python3-pypdf || apt-get install -y --no-install-recommends python3-pypdf2
  if [[ "$KFX_FAX_ENABLED" == n && "$KFX_PHONE_QUEUE_ENABLED" == n ]]; then exit 0; fi
fi
if [[ "${KFX_ADD_KIM:-n}" == y ]]; then exit 0; fi
if [[ "${KFX_QUEUE_ONLY:-n}" == "y" ]]; then
  apt-get install -y --no-install-recommends "${COMMON_PACKAGES[@]}"
else
  apt-get install -y --no-install-recommends "${COMMON_PACKAGES[@]}" "${FAX_PACKAGES[@]}"
fi

install_german_asterisk_prompts(){
  local target="/usr/share/asterisk/sounds/de"
  local tmp source
  local -a packages
  local fallback_url="https://deb.debian.org/debian/pool/main/a/asterisk-prompt-de/asterisk-prompt-de_2.0-1.3_all.deb"
  local fallback_sha256="08ba6e284c2fd325b04adff884a269851b9d914ba6f8d671886e92432b8d292d"

  if [[ -s "${target}/queue-thankyou.gsm" && -s "${target}/queue-youarenext.gsm" && -s "${target}/queue-thereare.gsm" && -s "${target}/queue-callswaiting.gsm" ]]; then
    log "[OK] Deutsche Asterisk-Ansagen bereits vorhanden."
    return 0
  fi

  tmp="$(mktemp -d)"
  if ! (
    cd "$tmp"
    if ! apt-get download asterisk-prompt-de; then
      log "[WARN] asterisk-prompt-de ist ueber APT nicht verfuegbar; nutze offizielles Debian-Paketarchiv."
      rm -f asterisk-prompt-de_*.deb
      curl -fsSL "$fallback_url" -o "asterisk-prompt-de_2.0-1.3_all.deb"
      printf '%s  %s\n' "$fallback_sha256" "asterisk-prompt-de_2.0-1.3_all.deb" | sha256sum -c -
    fi
    mapfile -t packages < <(find "$tmp" -maxdepth 1 -type f -name 'asterisk-prompt-de_*.deb' -print)
    (( ${#packages[@]} == 1 )) || exit 1
    dpkg-deb -x "${packages[0]}" "$tmp/extracted"
    source="${tmp}/extracted/usr/share/asterisk/sounds/de"
    [[ -s "${source}/queue-thankyou.gsm" ]] || exit 1
    [[ -s "${source}/queue-youarenext.gsm" ]] || exit 1
    [[ -s "${source}/queue-thereare.gsm" ]] || exit 1
    [[ -s "${source}/queue-callswaiting.gsm" ]] || exit 1
    install -d -m 0755 "$target"
    cp -a "${source}/." "${target}/"
  ); then
    rm -rf "$tmp"
    die "Deutsche Asterisk-Ansagen konnten nicht ohne Installation des Paket-Asterisk extrahiert werden."
  fi
  rm -rf "$tmp"
  log "[OK] Deutsche Asterisk-Ansagen ohne Paket-Asterisk extrahiert."
}

if [[ "${KFX_PHONE_QUEUE_ENABLED:-n}" == "y" ]]; then
  install_german_asterisk_prompts
fi

if [[ "${KFX_QUEUE_ONLY:-n}" != "y" ]]; then
  set +e
  apt-get install -y --no-install-recommends python3-pypdf >/dev/null 2>&1
  rc1=$?
  apt-get install -y --no-install-recommends python3-pypdf2 >/dev/null 2>&1
  rc2=$?
  set -e
  if [[ $rc1 -ne 0 && $rc2 -ne 0 ]]; then
    die "Konnte weder python3-pypdf noch python3-pypdf2 installieren. Bitte Paketname prüfen."
  fi
fi

log "[OK] Pakete installiert."
EOF
  chmod +x "${MOD_DIR}/10-packages.sh"

  # 20-dirs-acl
  cat >"${MOD_DIR}/20-dirs-acl.sh" <<'EOF'
#!/usr/bin/env bash
set -euo pipefail
log(){ echo "[$(date -Is)] $*"; }
sep(){ echo; echo "======================================================================"; echo "== $*"; echo "======================================================================"; }

KZ_BASE="/srv/kienzlefax"
SPOOL_TIFF_DIR="/var/spool/asterisk/fax1"
SPOOL_PDF_DIR="/var/spool/asterisk/fax"
ENVFILE="/etc/kienzlefax-installer.env"

if [[ -f "$ENVFILE" ]]; then
  # shellcheck disable=SC1090
  source "$ENVFILE"
fi

FAX_PRINTER_COUNT="${KFX_FAX_PRINTER_COUNT:-5}"
PDF_INPUT_COUNT="${KFX_PDF_INPUT_COUNT:-1}"
KIM_COUNT=0
KIM_PDF_COUNT=0
if [[ "${KFX_KIM_ENABLED:-n}" == y ]]; then
  KIM_COUNT="$KFX_KIM_PRINTER_COUNT"
  KIM_PDF_COUNT="$KFX_KIM_PDF_COUNT"
  for count in "$KIM_COUNT" "$KIM_PDF_COUNT"; do
    [[ "$count" =~ ^([1-9][0-9]?|100)$ ]] || exit 1
  done
fi
if ! [[ "$FAX_PRINTER_COUNT" =~ ^[0-9]+$ ]] || (( FAX_PRINTER_COUNT < 1 || FAX_PRINTER_COUNT > 100 )); then
  FAX_PRINTER_COUNT=5
fi
if ! [[ "$PDF_INPUT_COUNT" =~ ^[0-9]+$ ]] || (( PDF_INPUT_COUNT < 1 || PDF_INPUT_COUNT > 100 )); then
  PDF_INPUT_COUNT=1
fi

sep "Verzeichnisse + Rechte (kienzlefax)"
mkdir -p "${KZ_BASE}/config"
if [[ "${KFX_FAX_ENABLED:-y}" == y && "${KFX_ADD_KIM:-n}" != y ]]; then
  for i in $(seq 1 "$FAX_PRINTER_COUNT"); do mkdir -p "${KZ_BASE}/incoming/fax${i}"; done
  if (( PDF_INPUT_COUNT <= 1 )); then
    mkdir -p "${KZ_BASE}/pdf-zu-fax"
  else
    for i in $(seq 1 "$PDF_INPUT_COUNT"); do mkdir -p "${KZ_BASE}/pdf-zu-fax${i}"; done
  fi
  mkdir -p "${KZ_BASE}/sendefehler/eingang" "${KZ_BASE}/sendefehler/berichte"
  mkdir -p "${KZ_BASE}/staging" "${KZ_BASE}/queue" "${KZ_BASE}/processing"
  mkdir -p "${KZ_BASE}/sendeberichte"
  touch "${KZ_BASE}/phonebook.sqlite"

  mkdir -p "${SPOOL_TIFF_DIR}" "${SPOOL_PDF_DIR}"
  chmod 0777 "${SPOOL_TIFF_DIR}" "${SPOOL_PDF_DIR}" || true
  chmod 0777 "${KZ_BASE}" "${KZ_BASE}"/* || true
  for i in $(seq 1 "$FAX_PRINTER_COUNT"); do chmod 0777 "${KZ_BASE}/incoming/fax${i}" || true; done
  if (( PDF_INPUT_COUNT <= 1 )); then
    chmod 0777 "${KZ_BASE}/pdf-zu-fax" || true
  else
    for i in $(seq 1 "$PDF_INPUT_COUNT"); do chmod 0777 "${KZ_BASE}/pdf-zu-fax${i}" || true; done
  fi
  chmod 0777 "${KZ_BASE}/sendefehler" "${KZ_BASE}/sendefehler"/* || true
elif [[ "${KFX_FAX_ENABLED:-y}" != y ]]; then
  FAX_PRINTER_COUNT=0
  PDF_INPUT_COUNT=0
fi
chmod 0755 "${KZ_BASE}/config" || true
for ((i=1; i<=KIM_COUNT; i++)); do
  install -d -m 0777 "$KZ_BASE/incoming/kim$i"
done
for ((i=1; i<=KIM_PDF_COUNT; i++)); do
  suffix=""
  if (( KIM_PDF_COUNT > 1 )); then suffix="$i"; fi
  install -d -m 0777 "$KZ_BASE/pdf-zu-kim$suffix"
done

python3 - "$KZ_BASE" "$FAX_PRINTER_COUNT" "$PDF_INPUT_COUNT" "$KIM_COUNT" "$KIM_PDF_COUNT" <<'PY'
import json
import os
import sys
from pathlib import Path

base = Path(sys.argv[1])
fax_count, pdf_count, kim_count, kim_pdf_count = map(int, sys.argv[2:])
sources = []

def add(identifier, label, kind, path, order):
    sources.append(dict(id=identifier, label=label, kind=kind, path=str(base / path),
                        enabled=True, sendable=True, order=order))

for channel, printers, folders, offset in (("fax", fax_count, pdf_count, 0),
                                            ("kim", kim_count, kim_pdf_count, 2000)):
    title = "Fax" if channel == "fax" else "KIM"
    for i in range(1, printers + 1):
        name = f"{channel}{i}"
        label = "Faxdrucker" if channel == "fax" else "KIM-Drucker"
        add(name, f"{label} {i}", f"{channel}_printer", f"incoming/{name}", offset + i * 10)
    for i in range(1, folders + 1):
        suffix = str(i) if folders > 1 else ""
        name = f"pdf-zu-{channel}{suffix}"
        add(name, f"PDF zu {title} {suffix}".strip(), "dropin" if channel == "fax" else "kim_dropin",
            name, offset + 1000 + i)
if fax_count:
    add("sendefehler", "Sendefehler Fax", "failed_inbox", "sendefehler/eingang", 9000)

out = base / "config" / "sources.json"
data = dict(schema_version=1, default_source=sources[0]["id"], sources=sources)
if fax_count and os.getenv("KFX_ADD_KIM") == "y" and out.exists():
    data = json.loads(out.read_text())
    kinds = ("kim_printer", "kim_dropin")
    data["sources"] = [s for s in data["sources"] if s["kind"] not in kinds]
    data["sources"].extend(s for s in sources if s["kind"] in kinds)
    if data["default_source"] not in {s["id"] for s in data["sources"]}:
        data["default_source"] = data["sources"][0]["id"]
tmp = out.with_suffix(".json.tmp")
tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
tmp.replace(out)
PY

chown root:www-data "${KZ_BASE}/config/sources.json" 2>/dev/null || chown root:root "${KZ_BASE}/config/sources.json" || true
chmod 0644 "${KZ_BASE}/config/sources.json" || true

log "[OK] Verzeichnisse/Rechte erstellt."
EOF
  chmod +x "${MOD_DIR}/20-dirs-acl.sh"

  # 30-admin-user
  cat >"${MOD_DIR}/30-admin-user.sh" <<'EOF'
#!/usr/bin/env bash
set -euo pipefail
die(){ echo "ERROR: $*" >&2; exit 1; }
log(){ echo "[$(date -Is)] $*"; }
sep(){ echo; echo "======================================================================"; echo "== $*"; echo "======================================================================"; }

ENVFILE="/etc/kienzlefax-installer.env"
[[ -f "$ENVFILE" ]] || die "ENV fehlt: $ENVFILE"
# shellcheck disable=SC1090
set -a
source "$ENVFILE"
set +a

[[ -n "${KFX_ADMIN_PASSWORD:-}" ]] || die "KFX_ADMIN_PASSWORD fehlt in ${ENVFILE}; Optionen bitte neu setzen."

detect_source_ssh_user(){
  local cand=""
  cand="${SUDO_USER:-}"
  if [[ -z "$cand" || "$cand" == "root" || "$cand" == "admin" ]]; then
    cand="$(logname 2>/dev/null || true)"
  fi
  if [[ -n "$cand" && "$cand" != "root" && "$cand" != "admin" ]] && id "$cand" >/dev/null 2>&1; then
    printf '%s\n' "$cand"
  fi
}

copy_authorized_keys_to_admin(){
  local src_user src_home admin_home src_keys dst_keys
  src_user="$(detect_source_ssh_user || true)"
  [[ -n "$src_user" ]] || return 0

  src_home="$(getent passwd "$src_user" | cut -d: -f6 || true)"
  admin_home="$(getent passwd admin | cut -d: -f6 || true)"
  [[ -n "$src_home" && -n "$admin_home" ]] || return 0

  src_keys="${src_home}/.ssh/authorized_keys"
  dst_keys="${admin_home}/.ssh/authorized_keys"
  [[ -s "$src_keys" ]] || return 0

  install -d -m 0700 -o admin -g admin "${admin_home}/.ssh"
  touch "$dst_keys"
  chmod 0600 "$dst_keys"
  chown admin:admin "$dst_keys"

  while IFS= read -r key; do
    [[ -n "$key" ]] || continue
    grep -Fxq "$key" "$dst_keys" 2>/dev/null || printf '%s\n' "$key" >>"$dst_keys"
  done <"$src_keys"

  chmod 0600 "$dst_keys"
  chown admin:admin "$dst_keys"
  log "[OK] SSH authorized_keys von '${src_user}' fuer admin uebernommen."
}

copy_authorized_keys_to_root(){
  local src_user src_home src_keys dst_keys
  src_user="$(detect_source_ssh_user || true)"
  [[ -n "$src_user" ]] || return 0

  src_home="$(getent passwd "$src_user" | cut -d: -f6 || true)"
  [[ -n "$src_home" ]] || return 0

  src_keys="${src_home}/.ssh/authorized_keys"
  dst_keys="/root/.ssh/authorized_keys"
  [[ -s "$src_keys" ]] || return 0

  install -d -m 0700 -o root -g root /root/.ssh
  touch "$dst_keys"
  chmod 0600 "$dst_keys"
  chown root:root "$dst_keys"

  while IFS= read -r key; do
    [[ -n "$key" ]] || continue
    grep -Fxq "$key" "$dst_keys" 2>/dev/null || printf '%s\n' "$key" >>"$dst_keys"
  done <"$src_keys"

  chmod 0600 "$dst_keys"
  chown root:root "$dst_keys"
  log "[OK] SSH authorized_keys von '${src_user}' fuer root uebernommen."
}

sep "Admin-Account anlegen + sudo + Samba"
if ! id admin >/dev/null 2>&1; then
  useradd -m -s /bin/bash admin
  log "[OK] User 'admin' angelegt."
fi

usermod -aG sudo admin
printf 'admin:%s\n' "$KFX_ADMIN_PASSWORD" | chpasswd

if ! id -nG admin | tr ' ' '\n' | grep -qx sudo; then
  die "User admin ist nicht in der Gruppe sudo."
fi

if command -v smbpasswd >/dev/null 2>&1; then
  if command -v pdbedit >/dev/null 2>&1 && pdbedit -L -u admin >/dev/null 2>&1; then
    printf '%s\n%s\n' "$KFX_ADMIN_PASSWORD" "$KFX_ADMIN_PASSWORD" | smbpasswd -s admin
  else
    printf '%s\n%s\n' "$KFX_ADMIN_PASSWORD" "$KFX_ADMIN_PASSWORD" | smbpasswd -a -s admin
  fi
  smbpasswd -e admin || true
else
  die "smbpasswd fehlt; Samba-Paketinstallation pruefen."
fi

copy_authorized_keys_to_admin
copy_authorized_keys_to_root

log "[OK] admin: Passwort, sudo und Samba gesetzt."
EOF
  chmod +x "${MOD_DIR}/30-admin-user.sh"

  # 40-web-ssl (kienzlefax.php optional reload)
  cat >"${MOD_DIR}/40-web-ssl.sh" <<'EOF'
#!/usr/bin/env bash
set -euo pipefail
die(){ echo "ERROR: $*" >&2; exit 1; }
log(){ echo "[$(date -Is)] $*"; }
sep(){ echo; echo "======================================================================"; echo "== $*"; echo "======================================================================"; }

readonly package_root="${1:-}"

ENVFILE="/etc/kienzlefax-installer.env"
[[ -f "$ENVFILE" ]] || die "ENV fehlt: $ENVFILE"
# shellcheck disable=SC1090
source "$ENVFILE"

WEBROOT="/var/www/html"
WEB_URL_RAW="https://raw.githubusercontent.com/thomaskien/kienzlefax-fuer-linux/main/kienzlefax.php"
FAXTON_URL="https://github.com/thomaskien/kienzlefax-fuer-linux/raw/refs/heads/main/faxton.mp3"

sep "Webroot bootstrappen (kienzlefax.php + faxton.mp3) + index redirect"
mkdir -p "${WEBROOT}"

KFXPHP="${WEBROOT}/kienzlefax.php"
if [[ -n "$package_root" ]]; then
  php -n -l "$package_root/kienzlefax.php" >/dev/null
  install -m 0644 "$package_root/kienzlefax.php" "$KFXPHP"
  install -m 0644 "$package_root/faxton.mp3" "$WEBROOT/faxton.mp3"
  log "[OK] kienzlefax.php und faxton.mp3 aus dem lokalen Paket installiert."
else
  DO_PHP="${KFX_WEB_REFRESH:-y}"
  [[ -s "$KFXPHP" ]] || DO_PHP="y"
  if [[ "$DO_PHP" == "y" ]]; then
    web_tmp="$(mktemp)"
    trap 'rm -f -- "$web_tmp"' EXIT
    curl -fsSL -o "$web_tmp" "${WEB_URL_RAW}"
    php -n -l "$web_tmp" >/dev/null
    install -m 0644 "$web_tmp" "$KFXPHP"
    log "[OK] kienzlefax.php geladen."
  else
    [[ -s "$KFXPHP" ]] || die "kienzlefax.php fehlt, kann nicht übersprungen werden."
    log "[OK] kienzlefax.php unverändert."
  fi

  # faxton.mp3 konservativ: immer sicherstellen
  curl -fsSL -o "${WEBROOT}/faxton.mp3" "${FAXTON_URL}"
fi

cat > "${WEBROOT}/index.html" <<'HTML'
<!doctype html>
<html lang="de">
<head>
  <meta charset="utf-8">
  <meta http-equiv="refresh" content="0; url=/kienzlefax.php">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>KienzleFax</title>
</head>
<body>
  <p>Weiterleitung… <a href="/kienzlefax.php">kienzlefax.php</a></p>
</body>
</html>
HTML

chown www-data:www-data "${WEBROOT}/kienzlefax.php" "${WEBROOT}/faxton.mp3" "${WEBROOT}/index.html" || true
chmod 0644 "${WEBROOT}/kienzlefax.php" "${WEBROOT}/faxton.mp3" "${WEBROOT}/index.html"

sep "Apache SSL: self-signed 50 Jahre (CN+SAN=Hostname) + aktivieren"
CERT_DIR="/etc/ssl/kienzlefax"
CERT_KEY="${CERT_DIR}/kienzlefax.key"
CERT_CRT="${CERT_DIR}/kienzlefax.crt"
mkdir -p "$CERT_DIR"
chmod 0700 "$CERT_DIR"

OPENSSL_CNF="$(mktemp)"
cat >"$OPENSSL_CNF" <<EOCNF
[ req ]
default_bits       = 4096
prompt             = no
default_md         = sha256
distinguished_name = dn
x509_extensions    = v3_req

[ dn ]
CN = ${KFX_HOSTNAME}

[ v3_req ]
subjectAltName = @alt_names
keyUsage = critical, digitalSignature, keyEncipherment
extendedKeyUsage = serverAuth

[ alt_names ]
DNS.1 = ${KFX_HOSTNAME}
EOCNF

if [[ ! -s "$CERT_KEY" || ! -s "$CERT_CRT" ]]; then
  openssl req -x509 -nodes -newkey rsa:4096 \
    -days 18250 \
    -keyout "$CERT_KEY" \
    -out "$CERT_CRT" \
    -config "$OPENSSL_CNF"
  chmod 0600 "$CERT_KEY"
  chmod 0644 "$CERT_CRT"
  log "[OK] Zertifikat erstellt: $CERT_CRT (50 Jahre)"
else
  log "[OK] Zertifikat existiert bereits, skip."
fi
rm -f "$OPENSSL_CNF" || true

a2enmod ssl >/dev/null 2>&1 || true

SSL_SITE="/etc/apache2/sites-available/default-ssl.conf"
[[ -f "$SSL_SITE" ]] && cp -a "$SSL_SITE" "${SSL_SITE}.old.kienzlefax.$(date +%Y%m%d-%H%M%S)" || true

if [[ ! -f "$SSL_SITE" ]]; then
  cat >"$SSL_SITE" <<EOFSSL
<IfModule mod_ssl.c>
<VirtualHost _default_:443>
    ServerName ${KFX_HOSTNAME}
    DocumentRoot ${WEBROOT}
    ErrorLog \${APACHE_LOG_DIR}/error.log
    CustomLog \${APACHE_LOG_DIR}/access.log combined
    SSLEngine on
    SSLCertificateFile      ${CERT_CRT}
    SSLCertificateKeyFile   ${CERT_KEY}
    <Directory ${WEBROOT}>
        Options FollowSymLinks
        AllowOverride None
        Require all granted
    </Directory>
</VirtualHost>
</IfModule>
EOFSSL
else
  sed -i -E "s|^\s*SSLCertificateFile\s+.*|SSLCertificateFile      ${CERT_CRT}|" "$SSL_SITE" || true
  sed -i -E "s|^\s*SSLCertificateKeyFile\s+.*|SSLCertificateKeyFile   ${CERT_KEY}|" "$SSL_SITE" || true
  if ! grep -qE '^\s*ServerName\s+' "$SSL_SITE"; then
    sed -i -E "s|<VirtualHost[^>]*>|&\n    ServerName ${KFX_HOSTNAME}|" "$SSL_SITE" || true
  fi
fi

a2ensite default-ssl >/dev/null 2>&1 || true
systemctl enable --now apache2
systemctl restart apache2

log "[OK] Web+SSL: https://${KFX_HOSTNAME}/"
EOF
  chmod +x "${MOD_DIR}/40-web-ssl.sh"

  # 50-cups-samba (Bonjour/DNS-SD Freigabe)
  cat >"${MOD_DIR}/50-cups-samba.sh" <<'EOF'
#!/usr/bin/env bash
# IMMER verwenden wenn CUPS-Drucker und Samba-Shares eingerichtet oder erneuert werden.
set -euo pipefail
die(){ echo "ERROR: $*" >&2; exit 1; }
log(){ echo "[$(date -Is)] $*"; }
sep(){ echo; echo "======================================================================"; echo "== $*"; echo "======================================================================"; }

KZ_BASE="/srv/kienzlefax"
ENVFILE="/etc/kienzlefax-installer.env"

if [[ -f "$ENVFILE" ]]; then
  # shellcheck disable=SC1090
  source "$ENVFILE"
fi

FAX_PRINTER_COUNT="${KFX_FAX_PRINTER_COUNT:-5}"
PDF_INPUT_COUNT="${KFX_PDF_INPUT_COUNT:-1}"
KIM_COUNT=0
KIM_PDF_COUNT=0
if [[ "${KFX_KIM_ENABLED:-n}" == y ]]; then
  KIM_COUNT="$KFX_KIM_PRINTER_COUNT"
  KIM_PDF_COUNT="$KFX_KIM_PDF_COUNT"
  for count in "$KIM_COUNT" "$KIM_PDF_COUNT"; do
    [[ "$count" =~ ^([1-9][0-9]?|100)$ ]] || exit 1
  done
fi
if ! [[ "$FAX_PRINTER_COUNT" =~ ^[0-9]+$ ]] || (( FAX_PRINTER_COUNT < 1 || FAX_PRINTER_COUNT > 100 )); then
  FAX_PRINTER_COUNT=5
fi
if ! [[ "$PDF_INPUT_COUNT" =~ ^[0-9]+$ ]] || (( PDF_INPUT_COUNT < 1 || PDF_INPUT_COUNT > 100 )); then
  PDF_INPUT_COUNT=1
fi

if [[ "${KFX_FAX_ENABLED:-y}" == n ]]; then
  FAX_PRINTER_COUNT=0
  PDF_INPUT_COUNT=0
fi
sep "CUPS und Samba für $FAX_PRINTER_COUNT Fax- und $KIM_COUNT KIM-Drucker"

if systemctl list-unit-files --no-legend 2>/dev/null | awk '{print $1}' | grep -qx "cups-browsed.service"; then
  systemctl stop cups-browsed || true
  systemctl disable cups-browsed || true
fi

if systemctl list-unit-files --no-legend 2>/dev/null | awk '{print $1}' | grep -qx "avahi-daemon.service"; then
  systemctl enable --now avahi-daemon || true
fi

BACKEND="/usr/lib/cups/backend/kienzlefaxpdf"
BACKEND_LOG="/var/log/kienzlefaxpdf-backend.log"

cat > "$BACKEND" <<'BACKEND_EOF'
#!/bin/bash
set -u
DESTBASE="/srv/kienzlefax/incoming"
FAX_COUNT="__KFX_FAX_PRINTER_COUNT__"
KIM_COUNT="__KFX_KIM_PRINTER_COUNT__"
LOG="/var/log/kienzlefaxpdf-backend.log"
TIMEOUT="/usr/bin/timeout"
GS="/usr/bin/gs"
MKTEMP="/usr/bin/mktemp"
STAT="/usr/bin/stat"
MV="/bin/mv"
CHMOD="/bin/chmod"
MKDIR="/bin/mkdir"
DATE="/usr/bin/date"
TR="/usr/bin/tr"
SED="/usr/bin/sed"
CUPSTMP="/var/spool/cups/tmp"
TMPBASE="/tmp"
if [[ -d "$CUPSTMP" && -w "$CUPSTMP" ]]; then TMPBASE="$CUPSTMP"; fi
log() { echo "[$($DATE -Is)] $*" >> "$LOG"; }

if [[ $# -eq 0 ]]; then
  for ((i=1; i<=FAX_COUNT; i++)); do
    echo "direct kienzlefaxpdf \"KienzleFax PDF Drop\" \"kienzlefaxpdf:/fax$i\""
  done
  for ((i=1; i<=KIM_COUNT; i++)); do
    echo "direct kienzlefaxpdf \"KIM PDF Drop\" \"kienzlefaxpdf:/kim$i\""
  done
  exit 0
fi

JOBID="${1:-}"
USER="${2:-unknown}"
TITLE="${3:-job}"
FILE="${6:-}"
URI="${DEVICE_URI:-}"
PRN="${URI#kienzlefaxpdf:/}"
PRN="${PRN%%/*}"
log "START jobid=$JOBID prn='$PRN'"
[[ -n "$JOBID" ]] || { log "ERROR: missing jobid"; exit 1; }
[[ "$PRN" =~ ^(fax|kim)([1-9][0-9]{0,2})$ ]] || exit 1
PRN_NUM="${BASH_REMATCH[2]}"
limit="$FAX_COUNT"
if [[ "$PRN" == kim* ]]; then limit="$KIM_COUNT"; fi
(( PRN_NUM <= limit )) || { log "ERROR: prn outside configured range"; exit 1; }
USER="$(echo "$USER" | $TR -cd 'A-Za-z0-9._-')"

OUTDIR="$DESTBASE/$PRN"
$MKDIR -p "$OUTDIR" || { log "ERROR: mkdir '$OUTDIR' failed"; exit 1; }

ts="$($DATE +%Y%m%d-%H%M%S)"
base="$(echo "$TITLE" | $TR -c 'A-Za-z0-9._-' '_' | $SED 's/^_//;s/_$//')"
base="${base:-print}"
out="$OUTDIR/${ts}__${PRN}__${USER}__${base}__${JOBID}.pdf"

tmp_in=""
if [[ -n "${FILE:-}" && -f "$FILE" ]]; then
  infile="$FILE"
else
  tmp_in="$($MKTEMP --tmpdir="$TMPBASE" "kienzlefaxpdf.${JOBID}.XXXXXX" 2>/dev/null)"
  [[ -n "$tmp_in" ]] || { log "ERROR: mktemp stdin failed"; exit 1; }
  cat > "$tmp_in"
  infile="$tmp_in"
fi

tmp_pdf="$($MKTEMP --tmpdir="$TMPBASE" "kienzlefaxpdf.${JOBID}.XXXXXX.pdf" 2>/dev/null)"
[[ -n "$tmp_pdf" ]] || { log "ERROR: mktemp pdf failed"; [[ -n "$tmp_in" ]] && rm -f "$tmp_in"; exit 1; }

export TMPDIR="$TMPBASE"
if ! $TIMEOUT 60s $GS -q -dSAFER -dBATCH -dNOPAUSE \
  -sDEVICE=pdfwrite -sPAPERSIZE=a4 -dFIXEDMEDIA -dPDFFitPage \
  -sOutputFile="$tmp_pdf" "$infile" >>"$LOG" 2>&1; then
  rc=$?
  log "ERROR: gs failed rc=$rc"
  rm -f "$tmp_pdf"
  [[ -n "$tmp_in" ]] && rm -f "$tmp_in"
  exit 1
fi

$MV -f "$tmp_pdf" "$out" || { log "ERROR: mv failed"; rm -f "$tmp_pdf"; [[ -n "$tmp_in" ]] && rm -f "$tmp_in"; exit 1; }
$CHMOD 0666 "$out" || true
[[ -n "$tmp_in" ]] && rm -f "$tmp_in" || true
log "OK jobid=$JOBID prn='$PRN'"
exit 0
BACKEND_EOF

chmod 0755 "$BACKEND"
chown root:root "$BACKEND"
sed -i "s/__KFX_FAX_PRINTER_COUNT__/${FAX_PRINTER_COUNT}/g" "$BACKEND"

sed -i "s/__KFX_KIM_PRINTER_COUNT__/${KIM_COUNT}/g" "$BACKEND"

touch "$BACKEND_LOG"
chown lp:lp "$BACKEND_LOG" || true
chmod 0664 "$BACKEND_LOG"

systemctl enable --now cups
systemctl restart cups
for attempt in {1..10}; do
  cupsctl --share-printers && break
  (( attempt < 10 )) || die "CUPS-Druckerfreigabe konnte nicht aktiviert werden."
  sleep 1
done

if ! cupsctl Browsing=Yes BrowseLocalProtocols=dnssd BrowseDNSSDSubTypes=_cups,_print DefaultShared=Yes IdleExitTimeout=0; then
  log "[WARN] CUPS-Bonjour-Optionen konnten nicht vollstaendig gesetzt werden."
fi

MODEL="drv:///sample.drv/generic.ppd"
if ! lpinfo -m 2>/dev/null | awk '{print $1}' | grep -qx "$MODEL"; then
  MODEL="raw"
  log "[WARN] CUPS generic.ppd nicht gefunden; verwende raw als Fallback."
fi

devices="$(LC_ALL=C lpstat -v 2>/dev/null || true)"
for channel in fax kim; do
  if [[ "$channel" == fax && "${KFX_ADD_KIM:-n}" == y ]]; then continue; fi
  count="$FAX_PRINTER_COUNT"
  if [[ "$channel" == kim ]]; then count="$KIM_COUNT"; fi
  (( count > 0 )) || continue
  # Nur von diesem Backend verwaltete Drucker bei verringerter Anzahl entfernen.
  while read -r device for_word queue uri; do
    [[ "$device $for_word" == "device for" && "$queue" =~ ^${channel}([1-9][0-9]{0,2}):$ ]] || continue
    i="${BASH_REMATCH[1]}"
    if [[ "$uri" != "kienzlefaxpdf:/$channel$i" ]]; then
      (( i > count )) || die "Drucker $channel$i wird bereits von einem anderen Backend verwendet."
    elif (( i > count )); then
      lpadmin -x "$channel$i"
    fi
  done <<<"$devices"
  for ((i=1; i<=count; i++)); do
    PRN="$channel$i"
    lpadmin -p "$PRN" -E -v "kienzlefaxpdf:/$PRN" -m "$MODEL"
    lpadmin -p "$PRN" -o printer-is-shared=true
    lpadmin -p "$PRN" -o media=A4
    lpadmin -p "$PRN" -o PageSize=A4
    cupsenable "$PRN"
    cupsaccept "$PRN"
  done
done

# Nur die Adressregeln für den Druckzugriff ändern. Die separaten Regeln für
# Administration, einzelne IPP-Operationen und Authentifizierung beibehalten.
python3 - /etc/cups/cupsd.conf <<'PY'
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

path = Path(sys.argv[1]).resolve(strict=True)
original = path.read_bytes()
lines = []
in_root = False
in_limit = False
found_root = False
for line in original.splitlines(keepends=True):
    directive = line.split(b"#", 1)[0].strip().lower()
    if re.fullmatch(rb"<location\s+/\s*>", directive):
        in_root = found_root = True
        lines.extend([line, b"  Order allow,deny\n", b"  Allow all\n"])
        continue
    elif in_root:
        if directive == b"</location>":
            in_root = False
        elif re.match(rb"<limit(?:except)?\s", directive):
            in_limit = True
        elif directive in (b"</limit>", b"</limitexcept>"):
            in_limit = False
        elif not in_limit and re.match(rb"(order|allow|deny)\s", directive):
            continue
    lines.append(line)
if not found_root:
    lines.append(b"\n<Location />\n  Order allow,deny\n  Allow all\n</Location>\n")
updated = b"".join(lines)
if updated != original:
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as handle:
        staged = Path(handle.name)
    try:
        staged.write_bytes(updated)
        stat = path.stat()
        os.chown(staged, stat.st_uid, stat.st_gid)
        shutil.copymode(path, staged)
        subprocess.run(["cupsd", "-t", "-c", str(staged)], check=True)
        os.replace(staged, path)
    finally:
        staged.unlink(missing_ok=True)
PY
systemctl restart cups || die "CUPS konnte mit der Druckerfreigabe nicht starten."
if systemctl list-unit-files --no-legend 2>/dev/null | awk '{print $1}' | grep -qx "avahi-daemon.service"; then
  systemctl restart avahi-daemon || true
fi


SMB_DRAFT="$1/smb.conf"
keep_shares=n
if [[ "${KFX_ADD_KIM:-n}" == y && "$FAX_PRINTER_COUNT" != 0 && -s /etc/samba/smb.conf ]]; then
  # Beim Ergänzen von KIM insbesondere die OCR- und Praxisfreigaben erhalten.
  keep_shares=y
  cp /etc/samba/smb.conf "$SMB_DRAFT"
  python3 - "$SMB_DRAFT" <<'PY'
from pathlib import Path
import re, sys
p = Path(sys.argv[1])
p.write_text(re.sub(r"(?ims)^[ \t]*\[pdf-zu-kim[0-9]*\].*?(?=^[ \t]*\[|\Z)", "", p.read_text()))
PY
else
cat > "$SMB_DRAFT" <<EOFSMB
[global]
   workgroup = WORKGROUP
   server string = kienzlefax samba
   security = user
   map to guest = Bad User
   guest account = nobody
   server min protocol = SMB2
   smb ports = 445
   printing = cups
   printcap name = cups
   load printers = yes
   disable spoolss = yes

[printers]
   comment = All Printers
   path = /var/spool/samba
   printable = yes
   browseable = yes
   guest ok = yes
   read only = yes
   create mask = 0700
EOFSMB
fi

append_pdf_share(){
  local share="$1"
  local path="$2"
  cat >> "$SMB_DRAFT" <<EOFSMB

[${share}]
   path = ${path}
   browseable = yes
   read only = no
   guest ok = yes
   force user = nobody
   force group = nogroup
   create mask = 0666
   directory mask = 2777
EOFSMB
}

for ((i=1; i<=KIM_PDF_COUNT; i++)); do
  suffix=""
  if (( KIM_PDF_COUNT > 1 )); then suffix="$i"; fi
  append_pdf_share "pdf-zu-kim$suffix" "$KZ_BASE/pdf-zu-kim$suffix"
done

if [[ "$keep_shares" == n ]] && (( FAX_PRINTER_COUNT > 0 )); then
  if (( PDF_INPUT_COUNT <= 1 )); then
    append_pdf_share "pdf-zu-fax" "/srv/kienzlefax/pdf-zu-fax"
  else
    for i in $(seq 1 "$PDF_INPUT_COUNT"); do
      append_pdf_share "pdf-zu-fax${i}" "/srv/kienzlefax/pdf-zu-fax${i}"
    done
  fi

cat >> "$SMB_DRAFT" <<EOFSMB

[sendefehler-eingang]
   path = /srv/kienzlefax/sendefehler/eingang
   browseable = yes
   read only = no
   guest ok = yes
   force user = nobody
   force group = nogroup
   create mask = 0666
   directory mask = 2777

[sendefehler-berichte]
   path = /srv/kienzlefax/sendefehler/berichte
   browseable = yes
   read only = yes
   guest ok = yes
   force user = nobody
   force group = nogroup
   create mask = 0444
   directory mask = 2777

[sendeberichte]
   path = /srv/kienzlefax/sendeberichte
   browseable = yes
   read only = yes
   guest ok = no
   valid users = admin
   create mask = 0640
   directory mask = 2750

[hierhin-scannen-fuer-ocr]
   path = /srv/scan/eingang
   browseable = yes
   read only = no
   guest ok = yes
   force user = scanocr
   force group = scanocr
   create mask = 0666
   directory mask = 2777

[scan-eingang]
   path = /srv/scan/ocr
   browseable = yes
   read only = no
   guest ok = yes
   force user = scanocr
   force group = scanocr
   create mask = 0666
   directory mask = 2777

[fax-eingang]
   path = /var/spool/asterisk/fax
   browseable = yes
   writable = yes
   read only = no
   guest ok = yes
   public = yes
   create mask = 0777
   directory mask = 0777
   force user = nobody
   force group = nogroup
EOFSMB
fi

# Alle Datenordner gemeinsam vor der ersten Aktivierung absichern.
python3 -IB "$KFX_INTERFACE" --samba-intern "$SMB_DRAFT"
testparm -s >/dev/null 2>&1 || die "Samba-Konfiguration ist ungueltig: /etc/samba/smb.conf"
systemctl enable --now smbd nmbd
systemctl restart smbd nmbd
smbclient -L localhost -N >/dev/null 2>&1 || die "Samba antwortet lokal nicht auf eine Share-Liste."

log "[OK] CUPS+Samba bereit."
EOF
  chmod +x "${MOD_DIR}/50-cups-samba.sh"

  cat >"${MOD_DIR}/55-kim.sh" <<'EOF'
#!/usr/bin/env bash
# IMMER verwenden wenn KIM-Versand, TI-Suche und Berichte eingerichtet werden.
set -euo pipefail
source /etc/kienzlefax-installer.env
grep -Fq 'kim_printer' /var/www/html/kienzlefax.php || {
  echo "Bitte die Weboberfläche für KIM aktualisieren." >&2
  exit 1
}
if ! id kienzlekim >/dev/null 2>&1; then
  useradd --system --user-group --home-dir /var/lib/kienzlekim --shell /usr/sbin/nologin kienzlekim
fi
install -d -m 0755 /etc/kienzlekim
install -d -m 2770 -o kienzlekim -g www-data /var/lib/kienzlekim
install -m 0755 "$1" /usr/local/bin/kienzlekim.py
export KFX_KIM_SMTP_HOST KFX_KIM_SMTP_PORT KFX_KIM_SMTP_PIN KFX_KIM_SENDER
export KFX_KIM_LDAP_HOST KFX_KIM_LDAP_PORT KFX_KIM_LDAP_PIN
export KFX_KIM_SMTP_USER KFX_KIM_SMTP_PASSWORD
python3 - <<'PY'
import os, json, grp, tempfile
from pathlib import Path

def write_config(name, service, group):
    config = {field.lower(): os.environ["KFX_KIM_" + service + "_" + field]
              for field in ("HOST", "PORT", "PIN")}
    config["port"] = int(config["port"])
    config["sender"] = os.environ["KFX_KIM_SENDER"]
    if service == "SMTP":
        config.update(user=os.environ["KFX_KIM_SMTP_USER"], password=os.environ["KFX_KIM_SMTP_PASSWORD"])
    root = Path("/etc/kienzlekim")
    with tempfile.NamedTemporaryFile(dir=root, mode="w", delete=False) as f:
        json.dump(config, f)
        os.fchown(f.fileno(), 0, grp.getgrnam(group).gr_gid)
        os.fchmod(f.fileno(), 0o640)
    os.replace(f.name, root / name)

write_config("smtp.json", "SMTP", "kienzlekim")
write_config("directory.json", "LDAP", "www-data")
PY
unset KFX_KIM_SMTP_PASSWORD KFX_KIM_SMTP_USER
runuser -u kienzlekim -g www-data -- /usr/bin/python3 -I /usr/local/bin/kienzlekim.py init
cat >/etc/systemd/system/kienzlekim.service <<'UNIT'
[Unit]
Description=KienzleKIM Versand und Sendeberichte
After=network-online.target
Wants=network-online.target

[Service]
User=kienzlekim
Group=www-data
SupplementaryGroups=kienzlekim
ExecStart=/usr/bin/python3 -I /usr/local/bin/kienzlekim.py worker
UMask=0007
PrivateTmp=true
NoNewPrivileges=true
ProtectSystem=strict
ReadWritePaths=/var/lib/kienzlekim
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
UNIT
systemctl daemon-reload
systemctl enable kienzlekim.service
systemctl restart kienzlekim.service
systemctl is-active --quiet kienzlekim.service
EOF
  chmod +x "${MOD_DIR}/55-kim.sh"

  # 60-asterisk-build (unverändert)
  cat >"${MOD_DIR}/60-asterisk-build.sh" <<'EOF'
#!/usr/bin/env bash
set -euo pipefail
die(){ echo "ERROR: $*" >&2; exit 1; }
log(){ echo "[$(date -Is)] $*"; }
sep(){ echo; echo "======================================================================"; echo "== $*"; echo "======================================================================"; }

wait_for_asterisk_cli(){
  local timeout="${1:-90}"
  local waited=0
  command -v asterisk >/dev/null 2>&1 || return 1
  while (( waited < timeout )); do
    if asterisk -rx "core show version" >/dev/null 2>&1; then
      return 0
    fi
    sleep 1
    waited=$((waited + 1))
  done
  return 1
}

install_asterisk_systemd_unit(){
  install -d -m 0755 /usr/local/sbin
  cat >/usr/local/sbin/kienzlefax-wait-asterisk-network <<'SCRIPT'
#!/usr/bin/env bash
set -u

ENVFILE="/etc/kienzlefax-installer.env"
[[ -r "$ENVFILE" ]] || exit 0
# shellcheck disable=SC1090
source "$ENVFILE"

[[ "${KFX_PHONE_QUEUE_ENABLED:-n}" == "y" ]] || exit 0
BIND_IP="${KFX_PHONE_BIND_IP:-}"
[[ -n "$BIND_IP" ]] || exit 0

for (( waited=0; waited<90; waited++ )); do
  while IFS= read -r line; do
    case "$line" in
      *" ${BIND_IP}/"*) exit 0 ;;
    esac
  done < <(ip -o -4 addr show 2>/dev/null || true)
  sleep 1
done

echo "KienzleFax: interne Asterisk-Bind-Adresse ${BIND_IP} nach 90 Sekunden nicht vorhanden." >&2
exit 1
SCRIPT
  chmod 0755 /usr/local/sbin/kienzlefax-wait-asterisk-network
  chown root:root /usr/local/sbin/kienzlefax-wait-asterisk-network

  cat >/etc/systemd/system/asterisk.service <<'UNIT'
[Unit]
Description=Asterisk PBX
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
Environment=LD_LIBRARY_PATH=/usr/lib
ExecStartPre=/usr/local/sbin/kienzlefax-wait-asterisk-network
ExecStart=/usr/sbin/asterisk -f -C /etc/asterisk/asterisk.conf
ExecReload=/usr/sbin/asterisk -rx "core reload"
ExecStop=/usr/sbin/asterisk -rx "core stop now"
Restart=on-failure
RestartSec=3
LimitNOFILE=65536

[Install]
WantedBy=multi-user.target
UNIT
  chmod 0644 /etc/systemd/system/asterisk.service
  systemctl daemon-reload
}

asterisk_build_jobs(){
  local n jobs
  n="$(nproc 2>/dev/null || echo 2)"
  jobs="${KFX_ASTERISK_BUILD_JOBS:-}"
  if [[ -z "$jobs" ]]; then
    jobs="$n"
    if (( jobs > 2 )); then
      jobs=2
    fi
  fi
  if ! [[ "$jobs" =~ ^[0-9]+$ ]] || (( jobs < 1 )); then
    jobs=1
  fi
  printf '%s\n' "$jobs"
}

make_asterisk_with_retry(){
  local jobs="$1"
  log "[INFO] Asterisk Build startet mit make -j${jobs}."
  if make -j"$jobs"; then
    return 0
  fi

  log "[WARN] Asterisk Build mit -j${jobs} fehlgeschlagen. Retry konservativ mit make -j1."
  journalctl -k -n 80 --no-pager 2>/dev/null | grep -Ei 'out of memory|oom|killed process|cc1' || true
  make -j1
}

FAX_MODULES=(res_fax res_fax_spandsp)
configure_asterisk_modules(){
  local ms="./menuselect/menuselect"
  local failed=0 mod
  local required_modules=("${FAX_MODULES[@]}")
  make menuselect.makeopts
  [[ -x "$ms" ]] || die "menuselect CLI fehlt: $ms"

  if [[ "${KFX_PHONE_QUEUE_ENABLED:-n}" == "y" ]]; then
    required_modules+=(app_queue res_musiconhold)
  fi

  for mod in "${required_modules[@]}"; do
    if ! "$ms" --enable "$mod" menuselect.makeopts; then
      log "[WARN] Asterisk-Pflichtmodul konnte nicht automatisch aktiviert werden: $mod"
      failed=1
    fi
  done

  for mod in app_fax format_tiff; do
    if ! "$ms" --enable "$mod" menuselect.makeopts; then
      log "[INFO] Asterisk-Option ist in diesem Source-Tree nicht vorhanden oder nicht separat waehlbar: $mod"
    fi
  done

  if ! "$ms" --check-deps menuselect.makeopts; then
    log "[WARN] Asterisk-menuselect meldet fehlende Abhaengigkeiten."
    failed=1
  fi

  if [[ "${KFX_ASTERISK_MANUAL_MENUSELECT:-n}" == "y" ]]; then
    echo
    echo "Manuelle Asterisk-Modulpruefung. Beenden/Speichern im Menue mit X."
    make menuselect
    for mod in "${required_modules[@]}"; do
      "$ms" --enable "$mod" menuselect.makeopts || die "Asterisk-Pflichtmodul fehlt nach der Menüauswahl: $mod"
    done
    "$ms" --check-deps menuselect.makeopts
    failed=0
  fi

  if [[ "$failed" != "0" ]]; then
    die "Asterisk-Pflichtmodule konnten nicht automatisch aktiviert werden. Installer erneut starten und manuelle Asterisk-Modulpruefung mit y waehlen."
  fi
}

ENVFILE="/etc/kienzlefax-installer.env"
[[ -f "$ENVFILE" ]] || die "ENV fehlt: $ENVFILE"
# shellcheck disable=SC1090
source "$ENVFILE"

ASTERISK_SRC_DIR="/usr/src/asterisk"
ASTERISK_GIT_URL="https://github.com/asterisk/asterisk.git"

sep "Asterisk: Source holen + Build mit Faxunterstützung"
mkdir -p "$(dirname "$ASTERISK_SRC_DIR")"
if [[ ! -d "$ASTERISK_SRC_DIR/.git" ]]; then
  rm -rf "$ASTERISK_SRC_DIR"
  git clone "$ASTERISK_GIT_URL" "$ASTERISK_SRC_DIR"
fi

cd "$ASTERISK_SRC_DIR"
git fetch --all --tags
git checkout -f "$KFX_AST_REF"

make distclean >/dev/null 2>&1 || true
./configure --with-pjproject-bundled

configure_asterisk_modules

BUILD_JOBS="$(asterisk_build_jobs)"
make_asterisk_with_retry "$BUILD_JOBS"
for mod in "${FAX_MODULES[@]}"; do
  [[ -s "res/$mod.so" ]] || die "Asterisk-Neubau unvollständig: ${ASTERISK_SRC_DIR}/res/$mod.so fehlt."
done
make install
make samples || true
if command -v timeout >/dev/null 2>&1; then
  timeout 30s make config || log "[WARN] make config nicht erfolgreich/Timeout; native systemd-Unit wird verwendet."
else
  make config || true
fi
install_asterisk_systemd_unit
ldconfig

log "[WARN] Neustart nach dem Asterisk-Build. Aktive Verbindungen werden getrennt."
systemctl reset-failed asterisk || true
systemctl enable asterisk
declare -F kfx_check_idle >/dev/null || die "Kanalprüfung fehlt. Build über den Hauptinstaller aufrufen."
kfx_check_idle
systemctl restart asterisk
wait_for_asterisk_cli 90 || die "Asterisk wurde gestartet, aber die CLI/der Control-Socket ist nicht bereit."
log "[OK] Asterisk installiert und mit dem neuen Source-Build neu gestartet."
EOF
  chmod +x "${MOD_DIR}/60-asterisk-build.sh"

  # 70-rtp-ami
  cat >"${MOD_DIR}/70-rtp-ami.sh" <<'EOF'
#!/usr/bin/env bash
set -euo pipefail
die(){ echo "ERROR: $*" >&2; exit 1; }
log(){ echo "[$(date -Is)] $*"; }
sep(){ echo; echo "======================================================================"; echo "== $*"; echo "======================================================================"; }

wait_for_asterisk_cli(){
  local timeout="${1:-60}"
  local waited=0
  command -v asterisk >/dev/null 2>&1 || return 1
  while (( waited < timeout )); do
    if asterisk -rx "core show version" >/dev/null 2>&1; then
      return 0
    fi
    sleep 1
    waited=$((waited + 1))
  done
  return 1
}

ENVFILE="/etc/kienzlefax-installer.env"
[[ -f "$ENVFILE" ]] || die "ENV fehlt: $ENVFILE"
# shellcheck disable=SC1090
source "$ENVFILE"

RTP_CONF="/etc/asterisk/rtp.conf"
MANAGER_CONF="/etc/asterisk/manager.conf"
MODULES_CONF="/etc/asterisk/modules.conf"

ini_set_kv_py(){
  local file="$1" section="$2" key="$3" value="$4"
  python3 - "$file" "$section" "$key" "$value" <<'PY'
import sys, re, pathlib
file, section, key, value = sys.argv[1:5]
path = pathlib.Path(file)
text = path.read_text(encoding="utf-8") if path.exists() else ""
lines = text.splitlines()
sec_re = re.compile(r'^\s*\[' + re.escape(section) + r'\]\s*$')
any_sec_re = re.compile(r'^\s*\[[^\]]+\]\s*$')
key_re = re.compile(r'^\s*' + re.escape(key) + r'\s*=')
out=[]
i=0
found=False
while i < len(lines):
    line = lines[i]
    if sec_re.match(line):
        found=True
        out.append(line); i += 1
        wrote=False
        while i < len(lines) and not any_sec_re.match(lines[i]):
            if key_re.match(lines[i]) and not wrote:
                out.append(f"{key} = {value}"); wrote=True; i += 1; continue
            out.append(lines[i]); i += 1
        if not wrote:
            out.append(f"{key} = {value}")
        continue
    out.append(line); i += 1
if not found:
    if out and out[-1].strip() != "":
        out.append("")
    out.append(f"[{section}]")
    out.append(f"{key} = {value}")
path.write_text("\n".join(out) + "\n", encoding="utf-8")
PY
}

ensure_line_in_file(){
  local file="$1" line="$2"
  touch "$file"
  grep -Fxq "$line" "$file" || echo "$line" >>"$file"
}

ensure_capacity_modules_in_modules_conf(){
  mkdir -p /etc/asterisk
  if [[ -f "$MODULES_CONF" ]]; then
    cp -a "$MODULES_CONF" "${MODULES_CONF}.old.kienzlefax.$(date +%Y%m%d-%H%M%S)" || true
  fi
  touch "$MODULES_CONF"

  python3 - "$MODULES_CONF" <<'PY'
from pathlib import Path
import re
import sys

path = Path(sys.argv[1])
text = path.read_text(encoding="utf-8") if path.exists() else ""
lines = text.splitlines()
wanted = ["func_groupcount.so", "func_lock.so"]
section_re = re.compile(r"^\s*\[([^\]]+)\]\s*$")
module_re = re.compile(r"^\s*(?:load|noload)\s*=>\s*(\S+)\s*$", re.I)

modules_idx = None
for i, line in enumerate(lines):
    m = section_re.match(line)
    if m and m.group(1).strip().lower() == "modules":
        modules_idx = i
        break

if modules_idx is None:
    if lines and lines[-1].strip():
        lines.append("")
    lines.extend(["[modules]"])
    modules_idx = len(lines) - 1

end = len(lines)
for i in range(modules_idx + 1, len(lines)):
    if section_re.match(lines[i]):
        end = i
        break

kept = []
seen = set()
for line in lines[modules_idx + 1:end]:
    m = module_re.match(line)
    if m and m.group(1) in wanted:
        mod = m.group(1)
        if mod not in seen:
            kept.append(f"load => {mod}")
            seen.add(mod)
        continue
    kept.append(line)

insert = [f"load => {mod}" for mod in wanted if mod not in seen]
insert_at = 0
for idx, line in enumerate(kept):
    if re.match(r"^\s*autoload\s*=", line, re.I):
        insert_at = idx + 1
lines = (
    lines[:modules_idx + 1]
    + kept[:insert_at]
    + insert
    + kept[insert_at:]
    + lines[end:]
)
path.write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8")
PY
}

ensure_capacity_modules_running(){
  ensure_capacity_modules_in_modules_conf

  wait_for_asterisk_cli 60 || die "Asterisk CLI ist nicht bereit; Kapazitaetsmodule koennen nicht geprueft werden."
  asterisk -rx "module load func_groupcount.so" >/dev/null 2>&1 || true
  asterisk -rx "module load func_lock.so" >/dev/null 2>&1 || true

  local group_out lock_out
  group_out="$(asterisk -rx "module show like func_groupcount" || true)"
  lock_out="$(asterisk -rx "module show like func_lock" || true)"

  [[ "$group_out" == *"func_groupcount.so"* && "$group_out" == *"Running"* ]] \
    || die "func_groupcount.so ist nicht geladen."
  [[ "$lock_out" == *"func_lock.so"* && "$lock_out" == *"Running"* ]] \
    || die "func_lock.so ist nicht geladen."
}

sep "Asterisk: Kapazitaetsmodule dauerhaft laden"
ensure_capacity_modules_running

sep "Asterisk: RTP Range setzen"
[[ -f "$RTP_CONF" ]] && cp -a "$RTP_CONF" "${RTP_CONF}.old.kienzlefax.$(date +%Y%m%d-%H%M%S)" || true
touch "$RTP_CONF"
ini_set_kv_py "$RTP_CONF" "general" "rtpstart" "$KFX_RTP_START"
ini_set_kv_py "$RTP_CONF" "general" "rtpend"   "$KFX_RTP_END"

if [[ "${KFX_QUEUE_ONLY:-n}" == "y" ]]; then
  log "[OK] Queue-only: RTP konfiguriert; AMI/Manager wird nicht eingerichtet."
  exit 0
fi

sep "Asterisk AMI/Manager aktivieren + nur localhost"
[[ -f "$MANAGER_CONF" ]] && cp -a "$MANAGER_CONF" "${MANAGER_CONF}.old.kienzlefax.$(date +%Y%m%d-%H%M%S)" || true
touch "$MANAGER_CONF"

ensure_line_in_file "$MANAGER_CONF" '#include "/etc/asterisk/manager.d/*.conf"'
mkdir -p /etc/asterisk/manager.d

ini_set_kv_py "$MANAGER_CONF" "general" "enabled"    "yes"
ini_set_kv_py "$MANAGER_CONF" "general" "webenabled" "no"
ini_set_kv_py "$MANAGER_CONF" "general" "bindaddr"   "127.0.0.1"
ini_set_kv_py "$MANAGER_CONF" "general" "port"       "5038"

cat >/etc/asterisk/manager.d/kfx.conf <<EOFCONF
[kfx]
secret = ${KFX_AMI_SECRET}
deny=0.0.0.0/0.0.0.0
permit=127.0.0.1/255.255.255.255
read = system,call,log,command,reporting
write = system,call,command,reporting,originate
EOFCONF
chmod 0644 /etc/asterisk/manager.d/kfx.conf
chown root:root /etc/asterisk/manager.d/kfx.conf

if wait_for_asterisk_cli 60; then
  asterisk -rx "manager reload" || true
  asterisk -rx "manager show settings" | sed -n '1,200p' || true
  asterisk -rx "manager show user kfx" || true
else
  log "[WARN] Asterisk CLI nicht bereit; Manager-Reload/Checks übersprungen."
fi

log "[OK] RTP+AMI konfiguriert."
EOF
  chmod +x "${MOD_DIR}/70-rtp-ami.sh"

  # 80-samba-access-check (nach Asterisk-Build ausfuehren)
  cat >"${MOD_DIR}/80-samba-access-check.sh" <<'EOF'
#!/usr/bin/env bash
# IMMER verwenden wenn Asterisk installiert oder neu gebaut wurde und die Samba-Shares danach erreichbar bleiben muessen.
set -euo pipefail
die(){ echo "ERROR: $*" >&2; exit 1; }
log(){ echo "[$(date -Is)] $*"; }
sep(){ echo; echo "======================================================================"; echo "== $*"; echo "======================================================================"; }

ENVFILE="/etc/kienzlefax-installer.env"
[[ -f "$ENVFILE" ]] || die "ENV fehlt: $ENVFILE"
# shellcheck disable=SC1090
source "$ENVFILE"

sep "Samba-Zugriff nach Asterisk-Build absichern und pruefen"

if [[ "${KFX_FAX_ENABLED:-y}" == y ]]; then
  install -d -m 0777 /var/spool/asterisk/fax
  chmod o+x /var/spool/asterisk
  chmod 0777 /var/spool/asterisk/fax
fi

testparm -s >/dev/null 2>&1 || die "Samba-Konfiguration ist ungueltig: /etc/samba/smb.conf"
systemctl enable --now smbd nmbd
systemctl restart smbd nmbd

python3 -IB "$KFX_INTERFACE" --samba-pruefen-intern
log "[OK] Alle KienzleFax-Samba-Shares sind lokal erreichbar."
EOF
  chmod +x "${MOD_DIR}/80-samba-access-check.sh"

  # 90-worker-unit (NEU)
  cat >"${MOD_DIR}/90-worker-unit.sh" <<'EOF'
#!/usr/bin/env bash
set -euo pipefail
die(){ echo "ERROR: $*" >&2; exit 1; }
log(){ echo "[$(date -Is)] $*"; }
sep(){ echo; echo "======================================================================"; echo "== $*"; echo "======================================================================"; }

ENVFILE="/etc/kienzlefax-installer.env"
[[ -f "$ENVFILE" ]] || die "ENV fehlt: $ENVFILE"
# shellcheck disable=SC1090
source "$ENVFILE"

sep "Worker: /etc/default + systemd Unit (EnvironmentFile)"
install -d /etc/default

quote_env_value(){
  local s="${1-}"
  s="${s//\\/\\\\}"
  s="${s//\"/\\\"}"
  s="${s//\$/\\$}"
  s="${s//\`/\\\`}"
  printf '"%s"' "$s"
}

PRACTICE_NAME_ENV="$(quote_env_value "${KFX_PRACTICE_NAME:-KienzleFax}")"

cat >/etc/default/kienzlefax-worker <<EOFENV
# kienzlefax-worker env
KFX_BASE=/srv/kienzlefax

KFX_AMI_HOST=127.0.0.1
KFX_AMI_PORT=5038
KFX_AMI_USER=kfx
KFX_AMI_PASS=${KFX_AMI_SECRET}

KFX_DIAL_CONTEXT=fax-out
PRACTICE_NAME=${PRACTICE_NAME_ENV}

# optional tuning
KFX_MAX_INFLIGHT=2
KFX_POST_CALL_COOLDOWN_SEC=20
EOFENV
chmod 0600 /etc/default/kienzlefax-worker
chown root:root /etc/default/kienzlefax-worker

cat >/etc/systemd/system/kienzlefax-worker.service <<'EOFSVC'
[Unit]
Description=kienzlefax worker (Asterisk SendFAX via AMI)
After=network.target asterisk.service
Requires=asterisk.service

[Service]
Type=simple
EnvironmentFile=/etc/default/kienzlefax-worker
ExecStart=/usr/bin/python3 -u /usr/local/bin/kienzlefax-worker.py
Restart=always
RestartSec=2
WorkingDirectory=/root

[Install]
WantedBy=multi-user.target
EOFSVC

chmod 0644 /etc/systemd/system/kienzlefax-worker.service
chown root:root /etc/systemd/system/kienzlefax-worker.service

systemctl daemon-reload
systemctl enable --now kienzlefax-worker

log "[OK] Worker Unit aktiv."
EOF
  chmod +x "${MOD_DIR}/90-worker-unit.sh"

  # 95-install-report
  cat >"${MOD_DIR}/95-install-report.sh" <<'EOF'
#!/usr/bin/env bash
set -euo pipefail
die(){ echo "ERROR: $*" >&2; exit 1; }
log(){ echo "[$(date -Is)] $*"; }
sep(){ echo; echo "======================================================================"; echo "== $*"; echo "======================================================================"; }

ENVFILE="/etc/kienzlefax-installer.env"
[[ -f "$ENVFILE" ]] || die "ENV fehlt: $ENVFILE"
# shellcheck disable=SC1090
set -a
source "$ENVFILE"
set +a

if [[ "${KFX_INSTALL_REPORT_WITH_PASSWORDS:-y}" != "y" ]]; then
  log "[OK] Installationsbericht mit Passwoertern wurde abgewählt."
  exit 0
fi

OUT_DIR="/var/spool/asterisk/fax"
install -d -m 0777 "$OUT_DIR"
STAMP="$(date +%Y%m%d-%H%M%S)"
OUT="${OUT_DIR}/installationsbericht_kienzlefax_${STAMP}_bitte_loeschen_mit_passwoertern.pdf"
HOST="$(hostname 2>/dev/null || echo "${KFX_HOSTNAME:-kienzlefax}")"
IPS="$(hostname -I 2>/dev/null | xargs || true)"
[[ -n "$IPS" ]] || IPS="nicht ermittelt"

if ! HOST="$HOST" IPS="$IPS" python3 - "$OUT" <<'PY'
import os
import sys
import textwrap
from datetime import datetime

from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas

out = sys.argv[1]
env = os.environ

def e(name, default=""):
    return env.get(name, default)

generated = datetime.now().astimezone().replace(microsecond=0).isoformat()
hostname = env.get("HOST", "")
ips = env.get("IPS", "")

capacity_lines = [
    "Kanalbegrenzung Haupt-SIP-Leitung:",
    f"- Gesamt: maximal {e('KFX_PROVIDER_CHANNEL_LIMIT', '4')} gleichzeitige externe Kanaele",
    f"- Telefonie: maximal {e('KFX_PROVIDER_PHONE_LIMIT', '3')} gleichzeitige Kanaele",
    f"- Fax: maximal {e('KFX_PROVIDER_FAX_LIMIT', '3')} gleichzeitig, eingehend und ausgehend",
    "- Gesamt- und jeweilige Teilgrenze gelten gleichzeitig.",
    "- Interne Telefonate zaehlen nicht.",
    "- Ausgehende Faxe warten bei voller Kapazitaet ohne Verbrauch eines Sendeversuchs.",
    "- Zu hohe oder abweichende Werte koennen massive Stabilitaets-, RTP-, Fax- und Providerprobleme verursachen.",
    "",
]

phone_lines = []
if e("KFX_PHONE_QUEUE_ENABLED", "n") == "y":
    first = int(e("KFX_PHONE_FIRST_EXTENSION", "201"))
    count = int(e("KFX_PHONE_COUNT", "0"))
    last = first + count - 1
    phone_lines = [
        "Telefoniewarteschlange:",
        f"- Nebenstellen: {first} bis {last} ({count} Telefone)",
        f"- Haupt-SIP-Leitung: maximal {e('KFX_PROVIDER_CHANNEL_LIMIT', '4')} Kanaele insgesamt",
        f"- Haupt-SIP-Leitung: maximal {e('KFX_PROVIDER_PHONE_LIMIT', '3')} Telefoniekanaele",
        f"- Haupt-SIP-Leitung: maximal {e('KFX_PROVIDER_FAX_LIMIT', '3')} Faxkanaele (ein- und ausgehend)",
        f"- Warteschlange: maximal {e('KFX_QUEUE_MAX_WAITING', '5')} wartende Anrufer",
        f"- Interne SIP-Adresse/Registrar: {e('KFX_PHONE_BIND_IP')}:{e('KFX_PHONE_INTERNAL_PORT', '5060')}",
        f"- Erkannte Schnittstelle: {e('KFX_PHONE_BIND_IFACE', '-')}",
        f"- Erkanntes internes Netz: {e('KFX_PHONE_LOCAL_CIDR', '-')}",
        f"- SIP-Endgeraete aus anderen Netzen/Internet: {'ja' if e('KFX_PHONE_REMOTE_ACCESS_ENABLED', 'n') == 'y' else 'nein'}",
        f"- Erlaubtes Quellnetz fuer SIP-Endgeraete: {e('KFX_PHONE_ALLOWED_CIDR', e('KFX_PHONE_LOCAL_CIDR', '-'))}",
        "- Keine Firewallregeln wurden eingerichtet; Routing und Firewall bleiben Aufgabe des Betreibers.",
        "- Lokale Telefonkonten sind per PJSIP-ACL auf das erkannte interne Netz beschraenkt.",
        "- Alle externen ein- und ausgehenden Telefonate muessen fuer verlaessliche Grenzen ueber Asterisk laufen.",
        "- Interne Telefonate zwischen lokalen Nebenstellen zaehlen nicht zur Providergrenze.",
        "- Direkte FRITZ!Box-Gespraeche sind fuer den Queue-Belegtstatus nicht sichtbar.",
        "- Wartesignal: Klingelzeichen; deutsche Positionsansage sofort beim Eintritt und danach minuetlich.",
        f"- Eingangsprovider: {e('KFX_PHONE_IN_PROVIDER_LABEL', e('KFX_PHONE_IN_PROVIDER', '-'))}",
        f"- Eingangs-SIP-Benutzer/Auth-ID: {e('KFX_PHONE_IN_SIP_USER')}",
        f"- Eingangs-SIP-Nummer: {e('KFX_PHONE_IN_SIP_NUMBER')}",
        f"- Eingangs-SIP-Passwort: {e('KFX_PHONE_IN_SIP_PASSWORD')}",
        f"- Eingangs-SIP-Registrar: {e('KFX_PHONE_IN_SIP_DOMAIN', '-')}",
    ]
    if e("KFX_PHONE_SEPARATE_OUTBOUND", "n") == "y":
        phone_lines.extend([
            f"- Ausgangsprovider: {e('KFX_PHONE_OUT_PROVIDER_LABEL', e('KFX_PHONE_OUT_PROVIDER', '-'))}",
            f"- Ausgangs-SIP-Benutzer/Auth-ID: {e('KFX_PHONE_OUT_SIP_USER')}",
            f"- Ausgangs-SIP-Nummer: {e('KFX_PHONE_OUT_SIP_NUMBER')}",
            f"- Ausgangs-SIP-Passwort: {e('KFX_PHONE_OUT_SIP_PASSWORD')}",
            f"- Ausgangs-SIP-Registrar: {e('KFX_PHONE_OUT_SIP_DOMAIN', '-')}",
            f"- Ausgangsleitung zaehlt zur Haupt-Kanalgrenze: {'ja' if e('KFX_PHONE_OUT_COUNTS_PROVIDER_LIMIT', 'y') == 'y' else 'nein'}",
        ])
    else:
        phone_lines.append("- Ausgehende Telefonate verwenden dieselbe SIP-Leitung wie eingehende Telefonate.")
    if e("KFX_SIPGATE_OVERFLOW_ENABLED", "n") == "y":
        phone_lines.extend([
            "Sipgate-Ueberlauf (EXPERIMENTELL):",
            "- Vor produktivem Einsatz Registrierung, Audio, Kanalgrenze und Busy-Verhalten pruefen.",
            f"- Registrar: {e('KFX_SIPGATE_OVERFLOW_DOMAIN', 'sipconnect.sipgate.de')}",
            f"- SIP-ID: {e('KFX_SIPGATE_OVERFLOW_SIP_ID')}",
            f"- SIP-Passwort: {e('KFX_SIPGATE_OVERFLOW_SIP_PASSWORD')}",
            f"- Ueberlauf-DID: {e('KFX_SIPGATE_OVERFLOW_DID')}",
            f"- Separate additive Kanalgrenze: {e('KFX_SIPGATE_OVERFLOW_CHANNEL_LIMIT', '2')}",
        ])
    phone_lines.append("Lokale PJSIP-Konten fuer die FRITZ!Box:")
    for index, extension in enumerate(range(first, last + 1), start=1):
        phone_lines.append(
            f"- Empfang {index}: Benutzer {extension}, Passwort {e(f'KFX_PHONE_ENDPOINT_{extension}_PASSWORD')}"
        )
    phone_lines.extend([
        "- Jede lokale Rufnummer in der FRITZ!Box genau einem Empfangstelefon zuordnen.",
        "- Alte Asterisk-Systeme und direkte Provider-Registrierungen derselben Rufnummern deaktivieren; sonst stellt der Provider Anrufe parallel oder am falschen System zu.",
        "- Volle Telefonkapazitaet wird vor Annahme mit SIP Busy abgewiesen.",
        "- Providerseitige Busy-Umleitung z.B. mit #67*Zielrufnummer# einrichten; Steuercode provider-/anschlussabhaengig pruefen.",
        "- Abweichende oder zu hohe Kanalwerte koennen massive Stabilitaets-, RTP-, Fax- und Providerprobleme verursachen.",
        "",
    ])

lines = [
    "KienzleFax Installationsbericht",
    "BITTE LOESCHEN: Dieses Dokument enthaelt Passwoerter im Klartext.",
    "",
    f"Erzeugt: {generated}",
    f"Hostname: {hostname}",
    f"Aktuelle lokale IP-Adresse(n): {ips}",
    "",
    "Empfehlung Netzwerk:",
    "- Fuer stabile Portweiterleitungen im Router eine feste IP per DHCP-Reservierung setzen.",
    "- Die Portweiterleitungen sollen auf diese reservierte IP zeigen.",
    "- DynDNS/Public FQDN ist optional, zur optimalen Stabilitaet aber unbedingt empfohlen.",
    "",
    "Provider-Hinweis:",
    f"- Ausgewaehlter Provider: {e('KFX_PROVIDER_LABEL', e('KFX_PROVIDER', '1&1 Deutschland'))}",
    f"- SIP Registrar/Domain: {e('KFX_SIP_DOMAIN', '-')}",
    "- Providerabhaengige Dateien: /etc/asterisk/pjsip.conf und /etc/asterisk/extensions.conf.",
    "- Installer-Module dazu: installer-modular/pjsip-provider.sh und installer-modular/extensions.sh.",
    "- Bei Provider 'manuell' wird pjsip.conf nicht automatisch geschrieben.",
    "",
    "Zugangsdaten:",
    f"- SIP Benutzer/Auth-ID: {e('KFX_SIP_USER', e('KFX_SIP_NUMBER'))}",
    f"- SIP Nummer / CallerID: {e('KFX_SIP_NUMBER')}",
    f"- Faxleitungen: {e('KFX_FAX_LINE_COUNT', '1')}, Standardabsender: Leitung {e('KFX_FAX_DEFAULT', '1')}",
    *[f"  {n}. {e('KFX_FAX_DID' if n == 1 else f'KFX_FAX_{n}_DID')} · Empfang {e(f'KFX_FAX_{n}_RECEIVE', 'y')} · Versand {e(f'KFX_FAX_{n}_SEND', 'y')}"
      for n in range(1, int(e('KFX_FAX_LINE_COUNT', '1')) + 1)],
    f"- SIP Passwort: {e('KFX_SIP_PASSWORD')}",
    "- Linux Benutzer: admin",
    f"- Admin Passwort: {e('KFX_ADMIN_PASSWORD')}",
    "- Samba-Adminfreigabe sendeberichte: admin mit dem Admin-Passwort",
    f"- SMB-Datenordner: {'geschuetzt' if e('KFX_SMB_PROTECTED') == 'y' else 'bisherige Zugriffsregeln'}",
    f"- Weboberflaeche: {'HTTPS mit Anmeldung' if e('KFX_WEB_PROTECTED') == 'y' else 'ohne Anmeldung'}",
    "",
    *capacity_lines,
    *phone_lines,
    "Fax-Portweiterleitungen im Router, nur fuer Fax-Kommunikation:",
    f"- UDP {e('KFX_SIP_BIND_PORT', '5070')} -> KienzleFax-System (SIP/PJSIP)",
    f"- UDP {e('KFX_RTP_START', '12000')}-{e('KFX_RTP_END', '12049')} -> KienzleFax-System (RTP)",
    "- Web-Ports 80/443 NIEMALS ins Internet weiterleiten: Das wuerde Patientendaten exponieren.",
    "",
    "Wichtige Dateien:",
    "- /etc/kienzlefax-installer.env",
    "- /etc/asterisk/pjsip.conf",
    "- /etc/asterisk/pjsip-kfx-telefonie.conf",
    "- /etc/asterisk/extensions.conf",
    "- /etc/asterisk/extensions-kfx-telefonie.conf",
    "- /etc/asterisk/queues-kfx.conf",
    "- /etc/asterisk/queuerules-kfx.conf",
    "- /etc/asterisk/manager.conf",
    "- /etc/default/kienzlefax-worker",
    "- /etc/samba/smb.conf",
    "- /etc/cups/cupsd.conf",
    "- /usr/local/bin/kienzlefax-worker.py",
    "- /usr/local/bin/pdf_with_header.sh",
    "- /usr/local/bin/scan-ocr-watch.sh",
    "- /srv/kienzlefax/config/sources.json",
    "",
    "Samba-Shares und Verzeichnisse:",
    f"- Faxdrucker: fax1..fax{e('KFX_FAX_PRINTER_COUNT', '5')} -> /srv/kienzlefax/incoming/fax1..faxN",
    f"- PDF-zu-Fax-Eingaenge: {e('KFX_PDF_INPUT_COUNT', '1')} (Standard bei 1: pdf-zu-fax)",
    "- fax-eingang -> /var/spool/asterisk/fax",
    "- hierhin-scannen-fuer-ocr -> /srv/scan/eingang",
    "- scan-eingang -> /srv/scan/ocr",
    "",
    "Weitere Verzeichnisse:",
    "- Sendeberichte: /srv/kienzlefax/sendeberichte",
    "- Sendefehler Eingang: /srv/kienzlefax/sendefehler/eingang",
    "- Sendefehler Berichte: /srv/kienzlefax/sendefehler/berichte",
    "- Interne Queue: /srv/kienzlefax/queue",
    "- Interne Verarbeitung: /srv/kienzlefax/processing",
    "- Fax-OCR Eingang intern: /srv/scan/fax-eingang",
    "- Fax-OCR Archiv intern: /srv/scan/fax-archiv",
]

c = canvas.Canvas(out, pagesize=A4)
w, h = A4
left = 18 * mm
top = h - 18 * mm
bottom = 16 * mm
y = top

def draw_line(text, bold=False):
    global y
    if y < bottom:
        c.showPage()
        y = top
    c.setFont("Helvetica-Bold" if bold else "Helvetica", 11 if bold else 9)
    c.drawString(left, y, text)
    y -= 5.2 * mm

for idx, line in enumerate(lines):
    if line == "":
        y -= 2.5 * mm
        continue
    wrapped = textwrap.wrap(line, width=95) or [line]
    for part_idx, part in enumerate(wrapped):
        draw_line(part, bold=(idx == 0 or line.startswith("BITTE LOESCHEN")))

c.save()
PY
then
  log "[WARN] Installationsbericht konnte nicht als PDF erzeugt werden."
  exit 0
fi

chmod 0666 "$OUT" || true
log "[OK] Installationsbericht erzeugt: $OUT"
log "[WARN] Dieser Bericht enthaelt Passwoerter im Klartext und sollte nach der Dokumentation geloescht werden."
EOF
  chmod +x "${MOD_DIR}/95-install-report.sh"

  # 96-remove-initial-user
  cat >"${MOD_DIR}/96-remove-initial-user.sh" <<'EOF'
#!/usr/bin/env bash
set -euo pipefail
die(){ echo "ERROR: $*" >&2; exit 1; }
log(){ echo "[$(date -Is)] $*"; }
sep(){ echo; echo "======================================================================"; echo "== $*"; echo "======================================================================"; }

ENVFILE="/etc/kienzlefax-installer.env"
[[ -f "$ENVFILE" ]] || die "ENV fehlt: $ENVFILE"
# shellcheck disable=SC1090
source "$ENVFILE"

[[ -n "${KFX_REMOVE_USER_NAME:-}" ]] || exit 0

sep "Optionaler Benutzer-Abschluss"
case "$KFX_REMOVE_USER_NAME" in
  root|admin) die "Sicherheitsabbruch: Benutzer '${KFX_REMOVE_USER_NAME}' darf nicht entfernt werden.";;
esac

disable_user_login(){
  local user="$1" home shell stamp
  stamp="$(date +%Y%m%d-%H%M%S)"
  log "[WARN] Deaktiviere Login fuer Benutzer '${user}', weil vollstaendiges Loeschen momentan nicht moeglich ist."

  passwd -l "$user" >/dev/null 2>&1 || true
  chage -E 0 "$user" >/dev/null 2>&1 || true
  gpasswd -d "$user" sudo >/dev/null 2>&1 || true

  shell="/usr/sbin/nologin"
  [[ -x "$shell" ]] || shell="$(command -v nologin 2>/dev/null || true)"
  if [[ -n "$shell" && -x "$shell" ]]; then
    usermod -s "$shell" "$user" >/dev/null 2>&1 || true
  fi

  home="$(getent passwd "$user" | cut -d: -f6 || true)"
  if [[ -n "$home" && -f "${home}/.ssh/authorized_keys" ]]; then
    mv "${home}/.ssh/authorized_keys" "${home}/.ssh/authorized_keys.disabled-kienzlefax.${stamp}" 2>/dev/null || true
  fi
}

id admin >/dev/null 2>&1 || die "admin existiert nicht; Benutzer '${KFX_REMOVE_USER_NAME}' wird nicht entfernt."
if ! id -nG admin | tr ' ' '\n' | grep -qx sudo; then
  die "admin ist nicht in sudo; Benutzer '${KFX_REMOVE_USER_NAME}' wird nicht entfernt."
fi

if id "$KFX_REMOVE_USER_NAME" >/dev/null 2>&1; then
  if [[ "${KFX_REMOVE_USER_HOME:-n}" == "y" ]]; then
    if ! userdel -r "$KFX_REMOVE_USER_NAME"; then
      log "[WARN] Benutzer '${KFX_REMOVE_USER_NAME}' konnte nicht entfernt werden. Vermutlich laufen noch Prozesse dieses Benutzers."
      disable_user_login "$KFX_REMOVE_USER_NAME"
    fi
  else
    if ! userdel "$KFX_REMOVE_USER_NAME"; then
      log "[WARN] Benutzer '${KFX_REMOVE_USER_NAME}' konnte nicht entfernt werden. Vermutlich laufen noch Prozesse dieses Benutzers."
      disable_user_login "$KFX_REMOVE_USER_NAME"
    fi
  fi
else
  log "[OK] Benutzer '${KFX_REMOVE_USER_NAME}' existiert nicht mehr."
fi
EOF
  chmod +x "${MOD_DIR}/96-remove-initial-user.sh"
}

# ------------------------------------------------------------------------------
# Main
# ------------------------------------------------------------------------------
# Der Koordinator sammelt die Antworten zunächst in einem privaten Entwurf.
kfx_phase(){
local phase="$1" work="$2" setup_mode="$3"
shift 3
package_root=""
project_module_dir="$MOD_CACHE"
plan_queue_only=""
plan_phone_queue=""
plan_kim=n
if (( $# )); then
  if [[ $# == 1 && "$1" == --kombi ]]; then
    set -- --rollenplan fax-fon
  fi
  [[ $# == 2 && "$1" == --rollenplan ]] || die "Aufruf: bash ${0##*/} [--kombi | --rollenplan fax|fon|fax-fon|kim|kim-fon|fax-kim|fax-kim-fon]"
  case "$2" in
    kim)     plan_queue_only=y; plan_phone_queue=n; plan_kim=y ;;
    kim-fon) plan_queue_only=y; plan_phone_queue=y; plan_kim=y ;;
    fax-kim) plan_queue_only=n; plan_phone_queue=n; plan_kim=y ;;
    fax-kim-fon|fax-fon-kim) plan_queue_only=n; plan_phone_queue=y; plan_kim=y ;;
    fax)     plan_queue_only=n; plan_phone_queue=n ;;
    fon)     plan_queue_only=y; plan_phone_queue=y ;;
    fax-fon) plan_queue_only=n; plan_phone_queue=y ;;
    *) die "Unbekannter Rollenplan: $2 (erlaubt: fax, fon, fax-fon, kim, kim-fon, fax-kim, fax-kim-fon)" ;;
  esac
  log "[INFO] Übernommener Rollenplan: $2"
fi
installer_path="$(readlink -f -- "${BASH_SOURCE[0]}")" || die "Installerpfad nicht auflösbar: ${BASH_SOURCE[0]}"
installer_dir="${installer_path%/*}"
if [[ "${installer_dir##*/}" == installer-modular || ( -n "$plan_queue_only" && "$setup_mode" != edit-kim && "$setup_mode" != add-kim ) ]]; then
  package_root="$(dirname -- "$installer_dir")"
  project_module_dir="$package_root/installer-modular"
  check_package "$package_root"
  cd -- "$package_root"
  log "[INFO] Lokaler Paketstand: $package_root"
fi
readonly plan_queue_only plan_phone_queue plan_kim package_root project_module_dir
require_root
package_wireguard=n
if [[ "$phase" == collect && "$plan_phone_queue" == y && "$setup_mode" != add-kim && "$setup_mode" != edit-kim ]]; then
  log "[INFO] Die Praxisqueue wird für Kienzlefon eingerichtet."
  ask_yes_no package_wireguard "WireGuard-Telefonie-Installer nach Abschluss separat ausführen?" "n"
  if [[ "$package_wireguard" == "y" ]]; then
    require_package_file "$project_module_dir/wireguard-installer.sh"
  fi
fi
export DEBIAN_FRONTEND=noninteractive

if [[ "$phase" == collect ]]; then
  MOD_DIR="$work/modules"
  STATE_DIR="$work"
  bootstrap_local_modules
  sep "Optionen sammeln"
  run_module "${MOD_DIR}/00-base.sh" "$package_root" "$package_wireguard" "$plan_queue_only" "$plan_phone_queue" "$plan_kim" "$work/options" "$setup_mode"
  return 0
fi
bootstrap_local_modules
if [[ -f "$work/options.hostname" ]]; then
  source "$ENVFILE"
  hostnamectl set-hostname "${KFX_HOSTNAME}"

  cp -a /etc/hosts "/etc/hosts.old.kienzlefax.$(date +%Y%m%d-%H%M%S)"
  if grep -qE '^\s*127\.0\.1\.1\s+' /etc/hosts; then
    sed -i -E "s/^\s*127\.0\.1\.1\s+.*/127.0.1.1\t${KFX_HOSTNAME}/" /etc/hosts
  else
    echo -e "127.0.1.1\t${KFX_HOSTNAME}" >> /etc/hosts
  fi

fi

# Load ENV early so the remaining installation can run without further prompts.
# shellcheck disable=SC1090
source "$ENVFILE"
kim_only=n
if [[ "$KFX_KIM_ENABLED" == y && "$KFX_FAX_ENABLED" == n && "${KFX_PHONE_QUEUE_ENABLED:-n}" == n ]]; then
  kim_only=y
fi
if [[ -n "$plan_queue_only" && ( "$KFX_KIM_ENABLED" != "$plan_kim" || "$KFX_FAX_ENABLED" == "$plan_queue_only" ||
    "${KFX_PHONE_QUEUE_ENABLED:-n}" != "$plan_phone_queue" || ( "$kim_only" == n && "${KFX_QUEUE_ONLY:-}" != "$plan_queue_only" ) ) ]]; then
  die "Die gespeicherte Betriebsart oder Praxisqueue weicht vom übergebenen Rollenplan ab."
fi
if [[ -z "$package_root" && "$KFX_KIM_ENABLED" == y ]]; then
  if [[ "${KFX_WEB_REFRESH:-y}" == n ]] && ! grep -Fq 'kim_printer' /var/www/html/kienzlefax.php; then
    die "Bitte die Weboberfläche für KIM aktualisieren."
  fi
  if [[ ! -f "$work/options.keep-kim" ]]; then
    maybe_fetch_one "kienzlekim.py" "$URL_KIM" "${MOD_CACHE}/kienzlekim.py" "$KFX_REMOTE_REFRESH_KIM"
  fi
fi

if [[ -z "$package_root" && "$kim_only" == n ]]; then
  sep "Remote Module holen/aktualisieren"
  maybe_fetch_one "extensions.sh"       "$URL_EXTENSIONS"       "${MOD_CACHE}/extensions.sh"       "${KFX_REMOTE_REFRESH_EXTENSIONS:-n}"
  maybe_fetch_one "pjsip-provider.sh"   "$URL_PJSIP_PROVIDER"   "${MOD_CACHE}/pjsip-provider.sh"   "${KFX_REMOTE_REFRESH_PJSIP_PROVIDER:-n}"
  maybe_fetch_one "telefonie-queue.sh"  "$URL_TELEFONIE_QUEUE"  "${MOD_CACHE}/telefonie-queue.sh"  "${KFX_REMOTE_REFRESH_TELEFONIE_QUEUE:-n}"
  if [[ "${KFX_RUN_WIREGUARD_INSTALLER:-n}" == "y" ]]; then
    maybe_fetch_one "wireguard-installer.sh" "$URL_WIREGUARD_INSTALLER" "${MOD_CACHE}/wireguard-installer.sh" "${KFX_REMOTE_REFRESH_WIREGUARD_INSTALLER:-n}"
  fi
  if [[ "${KFX_QUEUE_ONLY:-n}" != "y" ]]; then
    maybe_fetch_one "pjsip-1und1.sh"      "$URL_PJSIP_1UND1"      "${MOD_CACHE}/pjsip-1und1.sh"      "${KFX_REMOTE_REFRESH_PJSIP_1UND1:-n}"
    maybe_fetch_one "worker.sh"           "$URL_WORKER"           "${MOD_CACHE}/worker.sh"           "${KFX_REMOTE_REFRESH_WORKER:-n}"
    maybe_fetch_one "agi.sh"              "$URL_AGI"              "${MOD_CACHE}/agi.sh"              "${KFX_REMOTE_REFRESH_AGI:-n}"
    maybe_fetch_one "pdf_with_header.sh"  "$URL_PDF_WITH_HEADER"  "${MOD_CACHE}/pdf_with_header.sh"  "${KFX_REMOTE_REFRESH_PDF_WITH_HEADER:-n}"
    maybe_fetch_one "scan_ocr.sh"         "$URL_SCAN_OCR"         "${MOD_CACHE}/scan_ocr.sh"         "${KFX_REMOTE_REFRESH_SCAN_OCR:-n}"
  fi
  if [[ "|${KFX_PROVIDER:-}|${KFX_PHONE_IN_PROVIDER:-}|${KFX_PHONE_OUT_PROVIDER:-}|" == *'|telekom|'* ]]; then
    for module in extensions.sh pjsip-provider.sh telefonie-queue.sh; do
      grep -Fxq '# KFX_TELEKOM_PROFILE=1' "${MOD_CACHE}/$module" ||
        die "Bitte $module für das Telekom-Profil aktualisieren."
    done
  fi
  case "|${KFX_PROVIDER:-}|${KFX_PHONE_IN_PROVIDER:-}|${KFX_PHONE_OUT_PROVIDER:-}|" in
    *'|fonial|'*|*'|voip2gsm|'*)
      for module in extensions.sh pjsip-provider.sh telefonie-queue.sh; do
        grep -Fxq '# KFX_PROVIDER_PROFILES=fonial-voip2gsm-v1' "${MOD_CACHE}/$module" ||
          die "Modulcache: $module unterstuetzt diesen Providerstand nicht. Installer erneut starten und diese Datei aktualisieren."
      done ;;
  esac
elif [[ "${KFX_RUN_WIREGUARD_INSTALLER:-n}" == y ]]; then
  require_package_file "$project_module_dir/wireguard-installer.sh"
fi

if [[ "${KFX_PHONE_QUEUE_ENABLED:-n}" == y && "$setup_mode" != add-kim && "$setup_mode" != keep-fon ]]; then
  grep -Fxq '# KFX_PHONE_FORMATS=1' "$project_module_dir/telefonie-queue.sh" ||
    die "Modulcache: telefonie-queue.sh für die Wahlregeln aktualisieren."
fi
if [[ "${KFX_FAX_ENABLED:-y}" == y && "$setup_mode" != add-kim && "$setup_mode" != keep-fon ]]; then
  grep -Fxq '# KFX_FAX_FORMATS=1' "$project_module_dir/extensions.sh" ||
    die "Modulcache: extensions.sh für die Faxwahlregeln aktualisieren."
fi
if [[ "${KFX_FAX_ENABLED:-y}" == y && ( "${KFX_FAX_LINE_COUNT:-1}" != 1 || "${KFX_FAX_1_RECEIVE:-y}" != y ) ]]; then
  for module in extensions.sh pjsip-provider.sh; do
    grep -Fxq '# KFX_FAX_LINES=1' "$project_module_dir/$module" ||
      die "Modulcache: $module für die Faxnummernverwaltung aktualisieren."
  done
fi
if [[ "${KFX_FAX_ENABLED:-y}" == y && "$setup_mode" != add-kim && "$setup_mode" != keep-fon ]] &&
   [[ "${KFX_SMB_PROTECTED:-n}" == y || -s /etc/samba/smb.conf ]]; then
  grep -Fxq '# KFX_MANAGED_SHARES=1' "$project_module_dir/scan_ocr.sh" ||
    die "Bitte scan_ocr.sh für die gemeinsame Freigabeverwaltung aktualisieren."
fi
sep "Module ausführen (feste Reihenfolge)"
if [[ ( "$setup_mode" == keep-fon || "$setup_mode" == add-kim ) && "$KFX_FAX_ENABLED" == n && "$KFX_KIM_ENABLED" == n ]]; then
  return 0
fi
if [[ "$setup_mode" == add-kim || "$setup_mode" == keep-fon ]]; then
  export KFX_ADD_KIM=y
fi
run_module "${MOD_DIR}/10-packages.sh"
if [[ "$KFX_FAX_ENABLED" == y || "$KFX_KIM_ENABLED" == y ]]; then
  run_module "${MOD_DIR}/20-dirs-acl.sh"
  if [[ "$KFX_FAX_ENABLED" == y && "$setup_mode" != add-kim && "$setup_mode" != keep-fon ]]; then run_module "${MOD_DIR}/30-admin-user.sh"; fi
  if [[ "${KFX_WEB_PROTECTED:-n}" == y ]]; then
    python3 -IB "$KFX_INTERFACE" --web-intern
  fi
  run_module "${MOD_DIR}/40-web-ssl.sh" "$package_root"
  run_module "${MOD_DIR}/50-cups-samba.sh" "$work"

  if [[ "$KFX_KIM_ENABLED" == y && ! -f "$work/options.keep-kim" ]]; then
    run_module "${MOD_DIR}/55-kim.sh" "$project_module_dir/kienzlekim.py"
  fi
  if [[ "$setup_mode" == add-kim || "$setup_mode" == keep-fon ]]; then
    run_module "${MOD_DIR}/80-samba-access-check.sh"
    return 0
  fi
  if [[ "$KFX_FAX_ENABLED" == y ]]; then
    sep "Scan-OCR installieren"
    KFX_MANAGED_SHARES=y run_project_script "${project_module_dir}/scan_ocr.sh"
  fi
  if [[ "$kim_only" == y ]]; then
    run_module "${MOD_DIR}/80-samba-access-check.sh"
    log "[OK] Nur KIM eingerichtet. Weboberfläche https://$(hostname)/kienzlefax.php"
    exit 0
  fi
else
  log "[OK] Queue-only: Faxverzeichnisse, Admin/Samba, Web, CUPS und OCR uebersprungen."
fi

DO_ASTERISK_BUILD="${KFX_REBUILD_ASTERISK:-y}"
if [[ "$DO_ASTERISK_BUILD" == "y" ]]; then
  run_module "${MOD_DIR}/60-asterisk-build.sh"
else
  sep "Asterisk Build übersprungen (bestehende Installation wird genutzt)"
  install_native_asterisk_unit
  systemctl reset-failed asterisk || true
  systemctl enable asterisk
  if [[ "${ASTERISK_UNIT_CHANGED:-n}" == "y" ]]; then
    log "[WARN] Neustart für die geänderte Asterisk-Unit. Aktive Verbindungen werden getrennt."
    kfx_check_idle
    systemctl restart asterisk
  else
    systemctl start asterisk
  fi
fi

require_asterisk_cli 90
require_asterisk_pjsip_runtime
if [[ "$KFX_FAX_ENABLED" == y || "$KFX_KIM_ENABLED" == y ]]; then
  run_module "${MOD_DIR}/80-samba-access-check.sh"
fi
run_module "${MOD_DIR}/70-rtp-ami.sh"

# Load ENV
# shellcheck disable=SC1090
source "$ENVFILE"

# ------------------------------------------------------------------------------
# Export variables for remote scripts (compatibility layer)
# ------------------------------------------------------------------------------
export KFX_HOSTNAME KFX_PUBLIC_FQDN KFX_PROVIDER KFX_PROVIDER_LABEL
export KFX_QUEUE_ONLY
export KFX_SIP_USER KFX_SIP_NUMBER KFX_SIP_PASSWORD KFX_SIP_DOMAIN KFX_SIP_OUTBOUND_PROXY KFX_SIP_IDENTIFY_MATCH KFX_SIP_EXPIRATION
export KFX_FAX_DID KFX_SIP_BIND_PORT KFX_PJSIP_ENDPOINT
export KFX_RTP_START KFX_RTP_END KFX_AST_REF KFX_AMI_SECRET
export KFX_PHONE_QUEUE_ENABLED KFX_PHONE_COUNT KFX_PHONE_FIRST_EXTENSION KFX_PHONE_INTERNAL_PORT
export KFX_PHONE_BIND_IFACE KFX_PHONE_BIND_IP KFX_PHONE_LOCAL_CIDR KFX_PHONE_REMOTE_ACCESS_ENABLED KFX_PHONE_ALLOWED_CIDR KFX_PHONE_SEPARATE_OUTBOUND
export KFX_PHONE_OUT_COUNTS_PROVIDER_LIMIT KFX_PROVIDER_CHANNEL_LIMIT KFX_PROVIDER_PHONE_LIMIT KFX_PROVIDER_FAX_LIMIT KFX_QUEUE_MAX_WAITING
export KFX_SIPGATE_OVERFLOW_ENABLED KFX_SIPGATE_OVERFLOW_CHANNEL_LIMIT KFX_SIPGATE_OVERFLOW_SIP_ID
export KFX_SIPGATE_OVERFLOW_SIP_PASSWORD KFX_SIPGATE_OVERFLOW_DID KFX_SIPGATE_OVERFLOW_DOMAIN KFX_SIPGATE_OVERFLOW_IDENTIFY_MATCH
export KFX_PHONE_IN_PROVIDER KFX_PHONE_IN_PROVIDER_LABEL KFX_PHONE_IN_SIP_USER KFX_PHONE_IN_SIP_NUMBER
export KFX_PHONE_IN_SIP_PASSWORD KFX_PHONE_IN_SIP_DOMAIN KFX_PHONE_IN_SIP_OUTBOUND_PROXY KFX_PHONE_IN_SIP_IDENTIFY_MATCH KFX_PHONE_IN_SIP_EXPIRATION
export KFX_PHONE_OUT_PROVIDER KFX_PHONE_OUT_PROVIDER_LABEL KFX_PHONE_OUT_SIP_USER KFX_PHONE_OUT_SIP_NUMBER
export KFX_PHONE_OUT_SIP_PASSWORD KFX_PHONE_OUT_SIP_DOMAIN KFX_PHONE_OUT_SIP_OUTBOUND_PROXY KFX_PHONE_OUT_SIP_IDENTIFY_MATCH KFX_PHONE_OUT_SIP_EXPIRATION

# Common legacy names (remote scripts may still use these)
export PJSIP_USER="${PJSIP_USER:-${KFX_SIP_USER:-$KFX_SIP_NUMBER}}"
export PJSIP_PASS="${PJSIP_PASS:-$KFX_SIP_PASSWORD}"
export PJSIP_EXPIRATION="${PJSIP_EXPIRATION:-${KFX_SIP_EXPIRATION:-300}}"
export PJSIP_OUTBOUND_PROXY="${PJSIP_OUTBOUND_PROXY:-${KFX_SIP_OUTBOUND_PROXY:-}}"
export PJSIP_IDENTIFY_MATCH="${PJSIP_IDENTIFY_MATCH:-${KFX_SIP_IDENTIFY_MATCH:-}}"
export SIP_BIND_PORT="${SIP_BIND_PORT:-$KFX_SIP_BIND_PORT}"
export SIP_PORT="${SIP_PORT:-$KFX_SIP_BIND_PORT}"
export FAX_DID="${FAX_DID:-$KFX_FAX_DID}"
export PUBLIC_FQDN="${PUBLIC_FQDN:-$KFX_PUBLIC_FQDN}"

# AMI env for worker scripts (remote scripts might still look for these)
export KFX_AMI_HOST="127.0.0.1"
export KFX_AMI_PORT="5038"
export KFX_AMI_USER="kfx"
export KFX_AMI_PASS="${KFX_AMI_SECRET}"

export AMI_HOST="${AMI_HOST:-$KFX_AMI_HOST}"
export AMI_PORT="${AMI_PORT:-$KFX_AMI_PORT}"
export AMI_USER="${AMI_USER:-$KFX_AMI_USER}"
export AMI_SECRET="${AMI_SECRET:-$KFX_AMI_PASS}"

# ------------------------------------------------------------------------------
# Remote scripts execution
# ------------------------------------------------------------------------------
KFX_RESTART_WORKER_ON_EXIT="n"
restart_worker_after_failed_update(){
  if [[ "$KFX_RESTART_WORKER_ON_EXIT" == "y" ]]; then
    systemctl start kienzlefax-worker >/dev/null 2>&1 || true
  fi
}
trap restart_worker_after_failed_update EXIT
if [[ "${KFX_QUEUE_ONLY:-n}" != "y" ]]; then
  # Während RestartSec meldet systemd nach einem Worker-Absturz "activating".
  case "$(systemctl is-active kienzlefax-worker 2>/dev/null || true)" in
    active|activating|reloading)
      KFX_RESTART_WORKER_ON_EXIT="y"
      log "[INFO] Stoppe kienzlefax-worker kurz fuer die atomare AGI-/Dialplan-/Worker-Aktualisierung."
      systemctl stop kienzlefax-worker
      ;;
  esac
fi

if [[ "${KFX_QUEUE_ONLY:-n}" == "y" ]]; then
  log "[INFO] Queue-only: PJSIP, Dialplan und Queue werden jetzt aus ${ENVFILE} neu erzeugt."
fi

sep "Provider-PJSIP (befüllt pjsip.conf)"
manage_public_dns=n
public_address="$PUBLIC_FQDN"
if [[ "${KFX_QUEUE_ONLY:-n}" == y ]]; then public_address="${KFX_PUBLIC_FQDN:-}"; fi
if [[ "${KFX_QUEUE_ONLY:-n}" == y || "${KFX_PROVIDER:-1und1}" != manual ]] &&
   [[ -n "$public_address" && "$public_address" != *:* && ! "$public_address" =~ ^[0-9]+(\.[0-9]+){3}$ ]]; then
  manage_public_dns=y
  prepare_public_dns
fi
if [[ "$setup_mode" == add-fax ]]; then
  export KFX_KEEP_PHONE=y
fi
KFX_INSTALLER_FINAL_REG_CHECK=y run_project_script "${project_module_dir}/pjsip-provider.sh"
asterisk_rx "pjsip reload"
if [[ "$manage_public_dns" == y ]]; then verify_public_dns; fi

sep "Dialplan (befüllt extensions.conf)"
if [[ "$setup_mode" == add-fax ]]; then
  # Beim Übergang von Queue-only übernimmt extensions.conf die gemeinsame
  # Kapazitätskontrolle. Die übrigen Kontexte bleiben unverändert.
  python3 - /etc/asterisk/extensions-kfx-telefonie.conf <<'PY'
from pathlib import Path
import re, sys
phone = Path(sys.argv[1])
text = phone.read_text()
clean = re.sub(r"(?ms)^\[kfx_external_capacity\]\s*?\n.*?(?=^\[|\Z)", "", text)
if clean != text:
    phone.write_text(clean)
PY
fi
run_project_script "${project_module_dir}/extensions.sh"
asterisk_rx "dialplan reload"

sep "Telefoniewarteschlange installieren/aktualisieren"
if [[ "$setup_mode" != add-fax ]]; then
  run_project_script "${project_module_dir}/telefonie-queue.sh"
else
  log "[OK] Bestehende Praxisqueue, Nebenstellen und Netzfreigaben beibehalten."
fi

if [[ "${KFX_QUEUE_ONLY:-n}" != "y" ]]; then
  sep "AGI installieren"
  run_project_script "${project_module_dir}/agi.sh"

  sep "Worker installieren (nur Datei/Code)"
  run_project_script "${project_module_dir}/worker.sh"

  sep "Worker: /etc/default + systemd Unit (EnvironmentFile)"
  run_module "${MOD_DIR}/90-worker-unit.sh"
  KFX_RESTART_WORKER_ON_EXIT="n"
  trap - EXIT

  sep "pdf_with_header.sh installieren"
  run_project_script "${project_module_dir}/pdf_with_header.sh"

  sep "Installationsbericht"
  run_module "${MOD_DIR}/95-install-report.sh"
  run_module "${MOD_DIR}/96-remove-initial-user.sh"
else
  KFX_RESTART_WORKER_ON_EXIT="n"
  trap - EXIT
  log "[OK] Queue-only: AGI, Faxworker, PDF-Header und Installations-PDF uebersprungen."
fi

sep "Reloads + Status"
asterisk_rx "core reload"
asterisk_rx "module show like func_groupcount"
asterisk_rx "module show like func_lock"
asterisk_rx "pjsip reload"
asterisk_rx "dialplan reload"
asterisk_rx "module show like app_queue"
asterisk_rx "module show like res_musiconhold"
asterisk_rx "module show like res_pjproject"
asterisk_rx "module show like res_pjsip.so"
asterisk_rx "pjsip show transports"
asterisk_rx "pjsip show registrations"
asterisk_rx "queue show"
asterisk_rx "group show channels"
if [[ "${KFX_PHONE_QUEUE_ENABLED:-n}" == "y" ]]; then
  asterisk_rx "pjsip show transport transport-kfx-phone"
fi

systemctl status asterisk --no-pager -l || true
if [[ "${KFX_QUEUE_ONLY:-n}" != "y" ]]; then
  systemctl status apache2 --no-pager -l || true
  systemctl status cups --no-pager -l || true
  systemctl status smbd --no-pager -l || true
  systemctl status scan-ocr --no-pager -l || true
  systemctl status scan-ocr-fax --no-pager -l || true
  systemctl status kienzlefax-worker --no-pager -l || true
fi

sep "Fertig: Kurzinfo"
echo "Hostname: $(hostname)"
if [[ "$KFX_KIM_ENABLED" == y ]]; then
  echo "KIM-Versand aktiv, Weboberfläche https://$(hostname)/kienzlefax.php"
elif [[ "${KFX_QUEUE_ONLY:-n}" == "y" ]]; then
  echo "Installationsmodus: NUR TELEFONIEWARTESCHLANGE"
  echo "Fax, Faxdrucker, OCR, Web, Samba, AMI, Worker und Installations-PDF: nicht installiert"
else
  if [[ "${KFX_WEB_PROTECTED:-n}" == y ]]; then
    echo "Web mit Anmeldung: https://$(hostname)/kienzlefax.php"
  else
    echo "Web: http://$(hostname)/ -> /kienzlefax.php"
  fi
  echo "Web SSL (self-signed 50y): https://$(hostname)/"
fi
echo "SIP Bind Port (Provider): ${KFX_SIP_BIND_PORT}"
echo "RTP: ${KFX_RTP_START}-${KFX_RTP_END}"
if [[ "${KFX_PHONE_QUEUE_ENABLED:-n}" == "y" ]]; then
  echo "Telefoniewarteschlange: aktiv"
  echo "Interner SIP-Registrar: ${KFX_PHONE_BIND_IP}:${KFX_PHONE_INTERNAL_PORT}"
  echo "Internes SIP-Netz: ${KFX_PHONE_LOCAL_CIDR}"
  if [[ "${KFX_PHONE_REMOTE_ACCESS_ENABLED:-n}" == "y" ]]; then
    echo "Externe SIP-Endgeraete: erlaubt aus ${KFX_PHONE_ALLOWED_CIDR} (Firewall/Schutz nicht durch Installer)"
  else
    echo "Externe SIP-Endgeraete: nicht erlaubt"
  fi
  echo "Nebenstellen: ${KFX_PHONE_FIRST_EXTENSION}-$((KFX_PHONE_FIRST_EXTENSION + KFX_PHONE_COUNT - 1))"
  if [[ "${KFX_QUEUE_ONLY:-n}" == "y" ]]; then
    echo "Hauptleitung: max. ${KFX_PROVIDER_CHANNEL_LIMIT} insgesamt / ${KFX_PROVIDER_PHONE_LIMIT} Telefonie"
  else
    echo "Hauptleitung: max. ${KFX_PROVIDER_CHANNEL_LIMIT} insgesamt / ${KFX_PROVIDER_PHONE_LIMIT} Telefonie / ${KFX_PROVIDER_FAX_LIMIT} Fax"
  fi
  echo "Warteschlange: max. ${KFX_QUEUE_MAX_WAITING} wartende Anrufer"
  if [[ "${KFX_SIPGATE_OVERFLOW_ENABLED:-n}" == "y" ]]; then
    echo "Sipgate-Ueberlauf: EXPERIMENTELL aktiv, separate additive Grenze ${KFX_SIPGATE_OVERFLOW_CHANNEL_LIMIT}"
  fi
  echo "Busy-Umleitung netzseitig z.B. #67*Zielrufnummer#; Steuercode beim Provider pruefen"
  echo "Externe Registrierung der lokalen Endpunkte: per PJSIP-Netzbeschraenkung gesperrt"
  echo "Firewall: unveraendert (keine Regeln durch Installer)"
  echo "WICHTIG: Alte Asterisk-Systeme und direkte Provider-Registrierungen derselben Rufnummern muessen deaktiviert sein."
else
  echo "Telefoniewarteschlange: deaktiviert"
fi
if [[ "${KFX_QUEUE_ONLY:-n}" != "y" ]]; then
  echo "AMI: 127.0.0.1:5038 user=kfx (secret in /etc/default/kienzlefax-worker)"
  if [[ "${KFX_INSTALL_REPORT_WITH_PASSWORDS:-y}" == "y" ]]; then
    echo "Installationsbericht: /var/spool/asterisk/fax/installationsbericht_kienzlefax_*_bitte_loeschen_mit_passwoertern.pdf"
  fi
else
  echo "Konfiguration und Passwoerter: /etc/kienzlefax-installer.env (0600)"
fi
echo "Modulquelle: ${project_module_dir}"

if [[ "${KFX_RUN_WIREGUARD_INSTALLER:-n}" == "y" ]]; then
  sep "Optionaler Folgeinstaller: WireGuard-Telefonie"
  echo "[INFO] Die Hauptinstallation ist abgeschlossen. Jetzt startet der separate interaktive WireGuard-Installer."
  run_project_script "${project_module_dir}/wireguard-installer.sh"
fi

if [[ "${KFX_PHONE_QUEUE_ENABLED:-n}" == y ]]; then
  verify_kombi_telephony
fi

# Alle vom Installer eingerichteten Leitungen gemeinsam prüfen, auch nach einem
# gewählten WireGuard-Neustart. Manuell verwaltete Registrierungen auslassen.
registrations=()
if [[ "${KFX_QUEUE_ONLY:-n}" != y && "${KFX_PROVIDER:-1und1}" != manual ]]; then
  registrations+=("${KFX_PJSIP_REGISTRATION:-kfx-provider}")
  for ((i=2; i<=${KFX_FAX_LINE_COUNT:-1}; i++)); do registrations+=("kfx-fax-$i"); done
fi
if [[ "${KFX_PHONE_QUEUE_ENABLED:-n}" == y ]]; then
  if [[ "${KFX_PHONE_IN_PROVIDER:-1und1}" != manual ]]; then registrations+=(kfx-phone-in-registration); fi
  if [[ "${KFX_PHONE_SEPARATE_OUTBOUND:-n}" == y && "${KFX_PHONE_OUT_PROVIDER:-1und1}" != manual ]]; then
    registrations+=(kfx-phone-out-registration)
  fi
  if [[ "${KFX_SIPGATE_OVERFLOW_ENABLED:-n}" == y ]]; then registrations+=(kfx-sipgate-overflow-registration); fi
fi
if (( ${#registrations[@]} )); then
  if grep -Fxq '# KFX_REGISTRATION_CHECK=1' "${project_module_dir}/pjsip-provider.sh"; then
    run_project_script "${project_module_dir}/pjsip-provider.sh" --check-registrations "${registrations[@]}"
    log "[OK] SIP-Registrierung aller eingerichteten Providerleitungen bestätigt."
  else
    log "[WARN] Das beibehaltene Provider-Modul unterstützt die abschließende Registrierungsprüfung erst ab 3.5.2."
  fi
fi

}

# Beim Einlesen durch die beiden internen Phasen nur die Funktionen definieren.
if [[ "${BASH_SOURCE[0]}" != "$0" ]]; then return 0; fi
installer_path="$(readlink -f -- "${BASH_SOURCE[0]}")"
interface="${installer_path%/*}/modulschnittstelle.py"
if [[ ! -s "$interface" || -L "$interface" ]]; then
  if [[ "${installer_path%/*}" == */installer-modular ]]; then
    echo "Fehler: Modulschnittstelle im Paket fehlt." >&2
    exit 3
  fi
  # Eigenständiger GitHub-Bootstrap. Lesende Aufrufe laden nichts herunter.
  if (( $# )); then
    interface="$MOD_BASE/release/installer-modular/modulschnittstelle.py"
    [[ -s "$interface" ]] || { echo "Bitte das lokale Modulverzeichnis verwenden." >&2; exit 3; }
  else
    interface="$(mktemp)"
    trap 'rm -f -- "$interface"' EXIT
    interface_url="https://raw.githubusercontent.com/thomaskien/kienzlefax-fuer-linux/refs/heads/main/installer-modular/modulschnittstelle.py"
    if command -v curl >/dev/null; then
      curl -fsSL "$interface_url" -o "$interface"
    else
      wget "$interface_url" -O "$interface"
    fi
  fi
fi
command -v python3 >/dev/null || { echo "Python 3 fehlt." >&2; exit 3; }
python3 -IBu "$interface" "$installer_path" "$@"
