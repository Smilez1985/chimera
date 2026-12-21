#!/bin/sh
# Chimera installer -- Dienst: Dienstbenutzer und systemd-Unit.
#
# Die Logik steht hier, nicht im Schritt: So laesst sie sich in einem Test
# laden, in dem `systemctl`, `useradd` und Co. als Shell-Funktionen
# bereitstehen (wie bei lib/module.sh). Der Schritt 98 ruft nur auf.
#
# Grundsaetze (docs/INSTALLER.md, 'Modul 98 -- Dienst'):
#   * Eigener Systemnutzer `chimera`, kein root. Der Agent hat ein
#     Werkzeug, das Programme startet -- das soll nicht als root laufen.
#   * Hardwaregruppen stehen in der Unit (SupplementaryGroups=), nicht per
#     usermod am Nutzer. Dann gibt es nichts zurueckzunehmen ausser der
#     Unit selbst. Fest: audio spi gpio (belegt, DESIGN 10r). Opt-in:
#     i2c video ueber --mit (CHIMERA_MIT).
#   * Pfade aus common.sh (Regel 10r): Code und venv unter
#     /opt/chimera/productive (root), Daten und Dienstprotokolle im Home
#     des Nutzers. Das Manifest in /opt/chimera/state ist fuer den Dienst
#     nicht lesbar.
#   * StartLimit* steht in [Unit], nicht in [Service]: Dort ignoriert
#     systemd die Werte mit einer Warnung im Journal, und die Unit startet
#     scheinbar richtig (Regel 10p, Punkt 4).
#   * Exitcode 2 heisst "Konfiguration falsch" -- ein Neustart hilft dann
#     nicht (RestartPreventExitStatus=2).
#   * Nachweis: nach dem Start warten, dann `is-active` UND NRestarts=0.
#     `is-active` allein sieht eine Neustartschleife als gesund, wenn man
#     im richtigen Moment fragt.

: "${CHIMERA_DIENST:=chimera.service}"
: "${CHIMERA_DIENSTNUTZER:=chimera}"
: "${CHIMERA_DIENST_WARTEN:=10}"

SERVICE_GRUPPEN_FEST="audio spi gpio"

# Protokollabgleich RAM -> Karte (DESIGN 10r). Das Skript liegt im Code,
# den Schritt 50 nach productive/code kopiert (root-eigen, lesbar).
SERVICE_LOG_RAM=/run/chimera/logs/productive
SERVICE_ABGLEICH="$CHIMERA_CODE/installer/bin/log-abgleich.sh"
SERVICE_TIMER=chimera-logabgleich.timer
SERVICE_TIMER_DIENST=chimera-logabgleich.service
# Boot-Abgleich (DESIGN 6e-Ergaenzung 11.10.2026): VOR dem Dienst, als
# root, laeuft `chimera-install --hardware` -- erkennt die Anzeige (freie
# Leitungen!), zieht bei Abweichung die Hardware-Module nach, laedt den
# Ton zur Laufzeit. Der Dienst wartet darauf (After/Wants).
SERVICE_HARDWARE=chimera-hardware.service
# Der eine Weg in die Hauptsitzung (Regel 5s). Der Dienst haengt daran; die
# Unit legt Schritt 99 an, hier wird nur der Name gebraucht.
: "${CHIMERA_SITZUNG_SOCKETUNIT:=chimera-sitzung.socket}"
SERVICE_INSTALLER="$CHIMERA_SOURCE/installer/chimera-install"
# Schutz der SSH-Sitzung: Sie soll einen Speicherengpass ueberleben (Regel
# "Installerhelfer"). Welche Unit das ist, steht nicht fest (ssh oder sshd).
SERVICE_SSH_UNITS="ssh.service sshd.service"
#: Wie weit die Sitzung vor dem Speicherkiller geschuetzt wird. -1000 hat sshd
#: selbst; fuer die Sitzungsprozesse ist -900 genug und laesst dem Kernel Luft.
SERVICE_SSH_OOM=-900
#: Watchdog-Frist. Der BCM2835 kann 1 s bis unbegrenzt; 15 s ist die Vorgabe
#: des Kerneltreibers. systemd fuettert alle Frist/2.
: "${SERVICE_WATCHDOG_SEK:=15s}"

service_unit_pfad()  { rootpath "/etc/systemd/system/$CHIMERA_DIENST"; }
service_stand_pfad() { rootpath "$CHIMERA_STATE/dienst-stand"; }

# Ein Dienst je Anzeigeart (DESIGN 6e, Ergaenzung 11.10.2026).
# Fuer JEDEN bekannten Typ steht eine Unit-Datei chimera-<typ>.service da
# (whisplay, gamepi13, <e-paper-modell>, keine) -- enabled und gestartet
# ist nur die der erkannten Anzeige. Der alte Name chimera.service bleibt
# als ALIAS-SYMLINK auf die erkannte Unit bestehen -- Socket (Service=),
# Gateway-Neustart und Rueckbau nennen ihn weiter.
#
# Kein systemd-Template chimera@<typ>.service: systemd 257 loest einen
# Alias-Symlink auf eine TEMPLATE-INSTANZ nicht auf ("Unit chimera.service
# not found", am Pi 21.12.2026 gemessen); auf eine regulaere Unit wie
# chimera-whisplay.service schon.
service_typen_pfad()    { rootpath "/etc/systemd/system/chimera-$1.service"; }
service_alias_pfad()    { rootpath "/etc/systemd/system/$CHIMERA_DIENST"; }
service_instanz_name()  { printf 'chimera-%s.service' "$1"; }

# Die bekannten Typen kommen aus display.json -- derselben Quelle, die
# display_list auch nennt. Keine zweite Liste im Installer.
service_typen() {
	for _st_d in "$(rootpath "$CHIMERA_SOURCE")"/src/chimera/displays/*/display.json; do
		[ -f "$_st_d" ] || continue
		_st_t="$(sed -n 's/.*"typ"[[:space:]]*:[[:space:]]*"\([^"]*\)".*/\1/p' "$_st_d" | head -1)"
		[ -n "$_st_t" ] && printf '%s\n' "$_st_t"
	done
}

# Welche Anzeige: was der Boot-Abgleich (Schritt 40) in state/anzeige
# festgehalten hat, sonst CHIMERA_ANZEIGE, sonst "keine" (blind, mit
# benanntem Grund -- Regel 8a). Geraten wird nie (Regel 10g).
service_anzeige_typ() {
	_sa_t="${CHIMERA_ANZEIGE:-}"
	if [ -z "$_sa_t" ]; then
		_sa_f="$(rootpath "$CHIMERA_STATE")/anzeige"
		[ -f "$_sa_f" ] && _sa_t="$(head -1 "$_sa_f" 2>/dev/null | tr -d ' \r\n')"
	fi
	[ -n "$_sa_t" ] || _sa_t=keine
	printf '%s' "$_sa_t"
}

# Alias chimera.service auf die Instanz der Anzeige umhaengen (idempotent).
# Ein alter REGULAERER chimera.service wird vorher abgeschaltet und
# entfernt -- sonst bliebe die alte Unit neben dem Alias stehen.
service_alias_setzen() {
	_sas_typ="$1"
	_sas_ziel="$(service_instanz_name "$_sas_typ")"
	_sas_alias="$(service_alias_pfad)"
	if is_dry_run; then
		info "[wuerde] chimera.service -> $_sas_ziel"
		return 0
	fi
	mkdir -p "$(dirname "$_sas_alias")" || return 2
	if [ -e "$_sas_alias" ] && [ ! -L "$_sas_alias" ]; then
		have_cmd systemctl && systemctl disable --now "$CHIMERA_DIENST" >/dev/null 2>&1 || true
		rm -f "$_sas_alias"
	fi
	if [ -L "$_sas_alias" ] && [ "$(readlink "$_sas_alias")" = "$_sas_ziel" ]; then
		return 0
	fi
	ln -sfn "$_sas_ziel" "$_sas_alias" || return 2
	manifest_has datei "$_sas_alias" || manifest_record datei "$_sas_alias" ""
	info "Alias: $CHIMERA_DIENST -> $_sas_ziel"
	return 0
}

# Welche Hardwaregruppen gibt es auf diesem System? systemd verweigert den
# Start, wenn SupplementaryGroups= eine fehlende Gruppe nennt -- also nur
# die vorhandenen eintragen.
service_gruppen() {
	_sg_l=""
	for _sg_g in $SERVICE_GRUPPEN_FEST ${CHIMERA_MIT:-}; do
		case " $_sg_l " in *" $_sg_g "*) continue ;; esac
		if getent group "$_sg_g" >/dev/null 2>&1; then
			_sg_l="$_sg_l $_sg_g"
		else
			# Benannt, nicht verschwiegen (DESIGN 10r).
			warn "Gruppe $_sg_g gibt es auf diesem System nicht -- uebersprungen." >&2
		fi
	done
	printf '%s\n' "${_sg_l# }"
}

# Der Unit-Text. $1 Python des venv, $2 Gruppenliste (Leerzeichen).
# Pfade sind Zielpfade (ohne CHIMERA_ROOT), denn systemd liest sie am Ziel.
service_unit_text() {
	_su_py="$1"
	# Pfade aus common.sh (Zielpfade).
	_su_gr="$2"
	_su_typ="${3:-keine}"
	cat <<EOF
# Von chimera-install angelegt (Schritt 98). Aenderungen gehen beim
# naechsten Installerlauf verloren -- eigene Werte in ein Drop-in:
#   systemctl edit $CHIMERA_DIENST
[Unit]
Description=Chimera -- ein Agent, der ein Gesicht macht
After=network-online.target $SERVICE_HARDWARE
Wants=network-online.target
# Der Sitzungs-Socket ist der eine Weg in die Hauptsitzung. Ohne ihn ist der
# Dienst nicht erreichbar, und systemd verweigert spaeter den Socket, wenn der
# Dienst schon laeuft ("Socket service already active, refusing"; am 31.10. und
# 2.11. so passiert). Requires zieht ihn beim Start immer zuerst hoch,
# After legt die Reihenfolge fest. Wird der Socket gestoppt, endet der Dienst.
Requires=$CHIMERA_SITZUNG_SOCKETUNIT
After=$CHIMERA_SITZUNG_SOCKETUNIT
# Erst der Boot-Abgleich (Erkennung, Ton), dann das Gesicht. Scheitert der
# Abgleich, startet der Dienst trotzdem (Wants, nicht Requires): blind mit
# benanntem Grund ist besser als gar nicht (Regel 8a) -- und der Abgleich
# selbst endet bei fehlendem Netz mit 0 und einem Befund, nicht mit Fehler.
Wants=$SERVICE_HARDWARE
# Regel 10p, Punkt 4: hoechstens 5 Starts in 300 s, dann bleibt er aus.
StartLimitIntervalSec=300
StartLimitBurst=5

[Service]
# Type=notify, weil der Dienst sein Lebenszeichen selbst meldet (DESIGN,
# Regel "Lebenszeichen", 14.11.): Der Faden "lebenszeichen" schickt
# WATCHDOG=1, solange der Hauptfaden Fortschritt macht. Bleibt er haengen
# (kein Absturz), startet systemd ihn nach WatchdogSec neu -- Mojo braucht
# dafuer sonst bis zu einer Stunde.
Type=notify
NotifyAccess=all
WatchdogSec=30
User=$CHIMERA_DIENSTNUTZER
Group=$CHIMERA_DIENSTNUTZER
# UMASK 0007 (notes, 12.12.2026): Der Agent schreibt seine Dateien selbst --
# Skills, Arbeitsdateien, Gedaechtnis. Der Laeufer (chimera-run) soll sie
# lesen UND aendern koennen (Bestellung smilez: "der eigene skills Ordner
# sollte lese, schreib und aenderungsrechte haben"). Mit der Vorgabe 0022
# entstuenden Dateien 0644 -- Gruppe nur lesend, also koennte die Shell sie
# nicht mehr anfassen, sobald der Agent sie neu geschrieben hat.
# 0007 heisst: Eigentuemer alles, Gruppe alles, sonst nichts.
Umask=0007
EOF
	[ -n "$_su_gr" ] && printf 'SupplementaryGroups=%s\n' "$_su_gr"
	cat <<EOF
# KEINE .env (DESIGN Regel 5n, Verschaerfung): systemd liest EnvironmentFile=
# als root und gibt die Werte an den Prozess -- eine fuer den Dienst
# unlesbare .env stuende trotzdem in seiner Umgebung. Was er an
# Einstellungen braucht (kein Geheimnis), steht in dienst.env.
EnvironmentFile=-$CHIMERA_CONFIG/dienst.env
# Der Dienst kommt nicht ins Netz: Internet und LAN sind zu, nur der
# Unix-Socket zum Gateway bleibt (Regel 5n). Am Pi gemessen: mit diesem
# Profil antwortet der Socket, 127.0.0.1:8080 und 1.1.1.1 sind zu.
IPAddressDeny=any
# Welche Anzeige steckt: steht in der Unit dieser Anzeigeart
# (chimera-<typ>.service, $3). Welche enabled ist, entscheidet der
# Boot-Abgleich (Schritt 40) nach der Erkennung (DESIGN 6e). Der Alias
# chimera.service zeigt dorthin.
Environment=CHIMERA_ANZEIGE=$_su_typ
Environment=CHIMERA_HOME=$CHIMERA_DATA
Environment=HOME=$CHIMERA_HOME_DIR
Environment=LANG=C.UTF-8
Environment=PYTHONUNBUFFERED=1
# Protokolle erst in den Arbeitsspeicher (Regel 10r) ...
# Zwei Blaetter, keins davon `chimera` selbst: systemd uebergibt jedes
# genannte Verzeichnis an den Dienstnutzer, und ein RuntimeDirectory wird
# beim Stoppen **geloescht**. Mit `chimera` in der Liste raeumte ein
# Neustart des Dienstes /run/chimera samt `gateway.sock` und `sitzung.sock` weg
# (15.11.2026 am Pi gesehen) -- die Sockets gehoeren anderen Einheiten.
# Deshalb eigene Blaetter fuer Lebenszeichen und Anzeigespiegel.
#
# `chimera/anzeige` gehoert dazu, weil der Spiegel dort seine Bilddatei
# ablegt (DESIGN, Regel "Anzeigespiegel"). Ohne dieses Blatt gehoerte
# /run/chimera `root:root` 0755, und der Dienst koennte sein eigenes
# Unterverzeichnis nicht anlegen -- der Spiegel waere still aus.
# Ein Muster dafuer gibt es: `state/` wird genauso vom Dienst beschrieben.
RuntimeDirectory=chimera/logs/productive chimera/state chimera/anzeige
Environment=CHIMERA_LOG_RAM=$SERVICE_LOG_RAM
Environment=CHIMERA_LOG_KARTE=$CHIMERA_LOGS_PRODUCTIVE
WorkingDirectory=$CHIMERA_DATA
ExecStart=$_su_py -m chimera --dienst
# ... und gesammelt auf den Datentraeger: beim Stoppen hier, in Ruhezeiten
# ueber $SERVICE_TIMER. Ein Weg (log_sync). ExecStopPost laeuft, bevor
# systemd das RuntimeDirectory entfernt (innerstes Verzeichnis).
ExecStopPost=-/bin/sh $SERVICE_ABGLEICH
Restart=on-failure
RestartSec=5
RestartPreventExitStatus=2
# Wo das Lebenszeichen seine laufende Frist notiert (nur zur Ansicht --
# entschieden wird auf der monotonen Uhr, siehe lebenszeichen.py).
#
# **Seit 15.11.2026 unter /run, nicht unter $CHIMERA_STATE.** Der Dienst
# laeuft als Nutzer `chimera`; `$CHIMERA_STATE` gehoert `root:chimera-gateway`
# mit 0710, also schrieb er bei jedem Takt einen Fehlschlag ins Journal
# ("[Errno 13] Permission denied", 24-mal in zehn Minuten am Pi). Unter dem
# RuntimeDirectory gehoert das Verzeichnis dem Dienst selbst, und der Inhalt
# ist ohnehin fluechtig: Er beschreibt eine laufende Frist dieser Instanz.
Environment=CHIMERA_LEBENSZEICHEN=%t/chimera/state/lebenszeichen.json
NoNewPrivileges=yes
ProtectSystem=strict
ProtectHome=read-only
# Schreiben nur im eigenen Bereich (ProtectHome=read-only sperrt /home).
ReadWritePaths=$CHIMERA_USER_ROOT
PrivateTmp=yes

[Install]
WantedBy=multi-user.target
EOF
}

# Boot-Abgleich. Oneshot als root, RemainAfterExit, damit After= des
# Dienstes wirkt. Netzgrenze kurz: Ohne Netz startet der Dienst mit dem,
# was da ist; Nachholen beim naechsten Boot mit Netz (DESIGN 6e).
# CHIMERA_ANZEIGE aus der Dienstumgebung gilt auch hier (EnvironmentFile):
# wer eine Anzeige vorgibt, bekommt sie auch beim Boot-Abgleich.
service_hardware_text() {
	cat <<EOF
# Von chimera-install angelegt (Schritt 98). Boot-Abgleich der Hardware.
[Unit]
Description=Chimera -- Hardware erkennen und nachziehen (vor dem Dienst)
After=local-fs.target sysinit.target
Before=$CHIMERA_DIENST
ConditionPathExists=$SERVICE_INSTALLER

[Service]
Type=oneshot
RemainAfterExit=yes
EnvironmentFile=-$CHIMERA_CONFIG/.env
Environment=CHIMERA_NETWORK_LIMIT=20
Environment=CHIMERA_LOG_DIR=$CHIMERA_RUNLOG/installer
Environment=LANG=C.UTF-8
# Der Installer laeuft NICHT in dieser Unit, sondern abgekoppelt als
# chimera-installhelper (Regel "Installerhelfer"): Gemessen am Pi brach ein
# Dienst ab, der aus seiner eigenen Unit heraus einen Dienst mit Before= auf
# sich selbst startet ("Job canceled"). Diese Unit ruft nur und wartet.
ExecStart=/bin/sh $SERVICE_INSTALLER --hardware
# rc 1 = Befund (z. B. nichts erkannt), rc 3 = Neustart gewuenscht: beides
# kein Grund, den Dienst zu verhindern. Erst ab 2 ist etwas kaputt.
SuccessExitStatus=1 3
TimeoutStartSec=300

[Install]
WantedBy=multi-user.target
EOF
}

# Ruhezeit-Abgleich: ein kurzer Dienst plus Timer. KEIN RuntimeDirectory=
# hier -- systemd loeschte es beim Ende dieses Kurzdienstes, und mit ihm die
# Protokolle des laufenden Hauptdienstes. Fehlt der RAM-Ordner (Dienst
# aus), endet das Skript mit 0.
service_timer_dienst_text() {
	cat <<EOF
# Von chimera-install angelegt (Schritt 98). Protokolle RAM -> Karte.
[Unit]
Description=Chimera -- Protokolle in Ruhezeiten auf den Datentraeger

[Service]
Type=oneshot
User=$CHIMERA_DIENSTNUTZER
Group=$CHIMERA_DIENSTNUTZER
Environment=CHIMERA_LOG_RAM=$SERVICE_LOG_RAM
Environment=CHIMERA_LOG_KARTE=$CHIMERA_LOGS_PRODUCTIVE
ExecStart=/bin/sh $SERVICE_ABGLEICH --ruhig
NoNewPrivileges=yes
ProtectSystem=strict
ProtectHome=read-only
ReadWritePaths=$CHIMERA_USER_ROOT
PrivateTmp=yes
EOF
}

service_timer_text() {
	cat <<EOF
# Von chimera-install angelegt (Schritt 98).
[Unit]
Description=Chimera -- Protokollabgleich alle 5 Minuten pruefen

[Timer]
OnBootSec=5min
OnUnitActiveSec=5min

[Install]
WantedBy=timers.target
EOF
}

# Eine Unit-Datei idempotent schreiben. $1 Pfad, $2 Text.
# Setzt _sd_neu=1, wenn geschrieben (oder im Trockenlauf: wuerde).
# rc 0 ok, 2 Fehler.
service_datei() {
	if [ -f "$1" ] && [ "$(cat "$1")" = "$2" ]; then
		info "unveraendert: $1"
		return 0
	fi
	_sd_neu=1
	if is_dry_run; then info "[wuerde schreiben] $1"; return 0; fi
	mkdir -p "$(dirname "$1")" || { err "Verzeichnis fehlt: $(dirname "$1")"; return 2; }
	printf '%s\n' "$2" | write_atomic "$1" || return 2
	manifest_has datei "$1" || manifest_record datei "$1" ""
	info "geschrieben: $1"
	return 0
}

# Stand des Programms, den der laufende Dienst geladen hat. Aendert er
# sich (git pull), muss der Dienst neu starten -- sonst laeuft nach
# "git pull + Installerlauf" weiter der alte Code (Regel 10).
service_code_stand() {
	_sc_repo="$1"
	( cd "$_sc_repo" 2>/dev/null || exit 1
	  find src requirements.txt -type f ! -name '*.pyc' 2>/dev/null | sort |
	  while IFS= read -r _sc_f; do sha256sum "$_sc_f"; done | sha256sum |
	  cut -d' ' -f1 )
}

# Dienstnutzer sicherstellen. rc 0 ok, 2 nicht anlegbar.
service_nutzer() {
	_sn_u="$CHIMERA_DIENSTNUTZER"
	if id -u "$_sn_u" >/dev/null 2>&1; then
		if ! manifest_has nutzer "$_sn_u"; then
			# Gab es vor Chimera -- darf ein Rueckbau nie loeschen.
			info "Nutzer $_sn_u gab es schon -- wird uebernommen, nicht angelegt."
			manifest_record nutzer "$_sn_u" vorher_da
		else
			info "Dienstnutzer vorhanden: $_sn_u"
		fi
		return 0
	fi
	if is_dry_run; then
		info "[wuerde anlegen] Systemnutzer $_sn_u (ohne Anmeldung)"
		return 0
	fi
	have_cmd useradd || { err "useradd fehlt -- Dienstnutzer nicht anlegbar."; return 2; }
	_sn_shell=/usr/sbin/nologin
	[ -x "$(rootpath "$_sn_shell")" ] || _sn_shell=/bin/false
	useradd --system --user-group --create-home \
		--home-dir "$CHIMERA_HOME_DIR" --shell "$_sn_shell" "$_sn_u" \
		>/dev/null 2>&1 || true
	# Am Ergebnis pruefen, nicht am Exitcode.
	if ! id -u "$_sn_u" >/dev/null 2>&1; then
		err "Dienstnutzer $_sn_u nicht angelegt (useradd)."
		return 2
	fi
	manifest_record nutzer "$_sn_u" neu
	info "Dienstnutzer angelegt: $_sn_u"
	return 0
}

# Die Umgebung des Dienstes: eine eigene Datei OHNE Geheimnisse
# (DESIGN 5n, Verschaerfung). Quelle ist die .env; uebernommen wird nur, was
# in dieser Liste steht -- eine zweite Liste von Geheimnissen entsteht damit
# nicht, es ist eine Erlaubnisliste fuer Namen, die der Dienst ohnehin
# braucht. Kommt ein Name dazu, gehoert er hierher UND in die Doku.
#
# Was der Dienst sieht, waehlt der Installer; was er nicht sieht (Schluessel,
# Telegram-Token), bleibt in der .env und damit beim Gateway.
# Leer seit 11.11.2026: Das Modell kommt aus der Serverliste, gewaehlt vom
# Gateway nach dem gemessenen `tools` (DESIGN 5n, "Das Modell kommt vom
# Server"). `OLLAMA_MODEL` liest niemand mehr -- eine Einstellung, die aussieht
# wie ein Schalter und keiner ist, gehoert nicht in die Umgebung des Dienstes.
SERVICE_ENV_NAMEN=""

service_dienst_env() {
	_sde_c="$(rootpath "$CHIMERA_CONFIG")"
	_sde_z="$_sde_c/dienst.env"
	if is_dry_run; then
		info "[wuerde schreiben] $_sde_z (nur: $SERVICE_ENV_NAMEN)"
		return 0
	fi
	: >"$_sde_z.neu" || { err "dienst.env nicht schreibbar: $_sde_z"; return 2; }
	if [ -f "$_sde_c/.env" ]; then
		for _sde_n in $SERVICE_ENV_NAMEN; do
			_sde_w="$(sed -n "s/^$_sde_n=//p" "$_sde_c/.env" | head -1)"
			[ -n "$_sde_w" ] && printf '%s=%s\n' "$_sde_n" "$_sde_w" >>"$_sde_z.neu"
		done
	fi
	chmod 640 "$_sde_z.neu" 2>/dev/null || true
	chown "root:$CHIMERA_DIENSTNUTZER" "$_sde_z.neu" 2>/dev/null || true
	mv -f "$_sde_z.neu" "$_sde_z" || { rm -f "$_sde_z.neu"; return 2; }
	# Nach dem Ablegen: es gibt keine Geheimnisse darin. Beleg statt Annahme.
	if grep -qE '^(ANTHROPIC|CHIMERA_TELEGRAM|CHIMERA_WEB)' "$_sde_z" 2>/dev/null; then
		err "dienst.env enthaelt einen Namen, der dort nicht hingehoert."
		return 2
	fi
	info "Dienstumgebung: $_sde_z (nur $SERVICE_ENV_NAMEN)"
	return 0
}

# Die schreibbaren Orte des Agenten -- Ordner UND Startinhalt.
#
# Entscheidung des Nutzers (27.11.2026): GRUNDLAGEN.md und alles, was der
# Agent selbst schreiben koennen soll, legt der INSTALLER an -- mit den Rechten
# des Dienstnutzers, nicht des Verwalters. Dasselbe gilt fuer den
# Arbeitsordner (Scratchpad) und fuer skills/.
#
# Angelegt wird hier nur, was FEHLT:
#   <.v>/gedaechtnis/            700 Dienstnutzer -- Tagesnotizen und GRUNDLAGEN.md
#   <.v>/gedaechtnis/GRUNDLAGEN.md  600 Dienstnutzer, aus installer/vorlagen/
#   <.v>/arbeit/                 700 Dienstnutzer -- Arbeitsordner (Scratchpad)
#   <.v>/skills/                 700 Dienstnutzer -- eigene Skills (SKILL.md/<name>/)
#
# **Eine vorhandene GRUNDLAGEN.md wird nie ueberschrieben.** Sie ist das
# Gedaechtnis des Agenten und wird von ihm und dem Nutzer gepflegt; ein
# Installer, der sie zuruecksetzt, loescht genau das, was er schuetzen soll.
# Der Startinhalt kommt aus installer/vorlagen/GRUNDLAGEN.md -- im Repo, damit
# er versioniert ist und nicht im Skript steht (Regel 10g).
service_agent_basis() {
	_sab_u="$CHIMERA_DIENSTNUTZER"
	_sab_datei="$(rootpath "$CHIMERA_DATA/gedaechtnis/GRUNDLAGEN.md")"
	# Die Vorlage liegt neben diesem Baum (installer/vorlagen/). Ueber $0
	# aufgeloest: Schritt und Test liegen beide eine Ebene unter installer/;
	# CHIMERA_VORLAGEN uebersteuert das (fuer Tests mit eigener Vorlage).
	: "${CHIMERA_VORLAGEN:=$(cd "$(dirname "$0")/.." 2>/dev/null && pwd)/vorlagen}"
	_sab_vorlage="$CHIMERA_VORLAGEN/GRUNDLAGEN.md"

	if is_dry_run; then
		# Der Arbeitsbaum fuer git liegt IM Arbeitsordner (DESIGN, Regel "GitHub").
	# Er wird hier leer angelegt: der Bind der Gateway-Unit zeigt darauf, und
	# ein fehlender Ordner liesse den Dienst am Namespace scheitern.
	mkdir -p "$(rootpath "$CHIMERA_DATA/arbeit/repo")" 2>/dev/null || true
	chown "$_sab_u:$_sab_u" "$(rootpath "$CHIMERA_DATA/arbeit/repo")" 2>/dev/null || true
	chmod 770 "$(rootpath "$CHIMERA_DATA/arbeit/repo")" 2>/dev/null || true

	for _sab_d in gedaechtnis arbeit skills; do
			info "[wuerde anlegen] $CHIMERA_DATA/$_sab_d (770 $_sab_u)"
		done
		if [ -f "$_sab_datei" ]; then
			info "[wuerde lassen] GRUNDLAGEN.md (liegt schon)"
		elif [ -f "$_sab_vorlage" ]; then
			info "[wuerde anlegen] GRUNDLAGEN.md aus installer/vorlagen/ (660 $_sab_u)"
		else
			warn "Vorlage fehlt: $_sab_vorlage -- GRUNDLAGEN.md bliebe leer."
		fi
		return 0
	fi

	# Mitgelieferte Skills (installer/vorlagen/skills/<name>/): nur wenn der
	# Name am Ziel FEHLT (smilez, 11.12.2026: "einen brauchbaren, chimera
	# eigenen Skill creator"). Ein vorhandener Skill gehoert dem Agenten --
	# er entwickelt ihn weiter, der Installer ueberschreibt ihn nicht.
	_sab_sv="$CHIMERA_VORLAGEN/skills"
	if [ -d "$_sab_sv" ]; then
		for _sab_e in "$_sab_sv"/*/; do
			[ -d "$_sab_e" ] || continue
			_sab_n="$(basename "$_sab_e")"
			_sab_z="$(rootpath "$CHIMERA_DATA/skills/$_sab_n")"
			[ -d "$_sab_z" ] && continue
			mkdir -p "$_sab_z" || { err "Skill-Ordner nicht anlegbar: $_sab_n"; return 2; }
			cp -R "$_sab_e"/* "$_sab_z"/ 2>/dev/null || \
				{ err "Skill nicht kopierbar: $_sab_n"; return 2; }
			# Ergebnis pruefen, nicht den Exitcode.
			[ -f "$_sab_z/SKILL.md" ] || { err "Skill ohne SKILL.md: $_sab_n"; return 2; }
			chown -R "$_sab_u:$_sab_u" "$_sab_z" 2>/dev/null
			chmod -R u+rwX,g+rwX,o-rwx "$_sab_z" 2>/dev/null
			info "Skill mitgeliefert: $_sab_n"
		done
	fi

	for _sab_d in gedaechtnis arbeit skills; do
		_sab_p="$(rootpath "$CHIMERA_DATA/$_sab_d")"
		mkdir -p "$_sab_p" || { err "nicht anlegbar: $CHIMERA_DATA/$_sab_d"; return 2; }
		chown "$_sab_u:$_sab_u" "$_sab_p" 2>/dev/null
		# 770, nicht 700: Der Ausfuehrer laeuft als eigener Nutzer und schreibt
		# im Auftrag des Agenten (write_file). Er erreicht den Ordner ueber
		# seine Zusatzgruppe (SupplementaryGroups=$CHIMERA_DIENSTNUTZER) und
		# einen BindPaths in seinen Namensraum -- siehe lib/sohelper.sh.
		# chmod auf ein Verzeichnis loescht das setgid-Bit nicht (Linux);
		# stand einmal 2770 da, blieb der Installer am Vergleich haengen
		# (21.12.2026 am Pi). g-s ausdruecklich davor.
		chmod g-s "$_sab_p" 2>/dev/null || true
		chmod 770 "$_sab_p"
		if [ "$(stat -c '%U %a' "$_sab_p" 2>/dev/null)" != "$_sab_u 770" ]; then
			err "Rechte nicht gesetzt: $CHIMERA_DATA/$_sab_d (ist: $(stat -c '%U %a' "$_sab_p" 2>/dev/null))"
			return 2
		fi
	done

	# Ein Vermerk, welche Vorlagenfassung zuletzt eingesetzt wurde. Damit ist
	# "unangetastet" messbar: stimmt der Inhalt noch mit dem Vermerk ueberein,
	# darf eine neue Starterfassung ihn ersetzen; hat der Agent oder der
	# Besitzer daran geschrieben, bleibt sie stehen. Ohne Vermerk gilt sie als
	# angefasst -- nie ueberschreiben, was jemand gepflegt hat.
	_sab_vermerk="$(rootpath "$CHIMERA_STATE/grundlagen-vorlage.sha")"
	# Eigene Summenfunktion: lib/network.sh wird von diesem Modul nicht
	# geladen (und eine Abhaengigkeit nur fuer sha256 waere Umweg).
	_sab_summe() { [ -r "$1" ] || return 1; sha256sum "$1" 2>/dev/null | cut -d' ' -f1; }
	_sab_vsha="$(_sab_summe "$_sab_vorlage" || true)"

	if [ -f "$_sab_datei" ]; then
		_sab_ist="$(_sab_summe "$_sab_datei" || true)"
		_sab_alt="$(cat "$_sab_vermerk" 2>/dev/null || true)"
		if [ -n "$_sab_vsha" ] && [ -n "$_sab_alt" ] && \
		   [ "$_sab_ist" = "$_sab_alt" ] && [ "$_sab_ist" != "$_sab_vsha" ]; then
			info "GRUNDLAGEN.md ist unangetastet -- neue Starterfassung wird eingesetzt."
			_sab_neu=1
		else
			info "GRUNDLAGEN.md liegt schon -- bleibt, wie sie ist."
			_sab_neu=0
		fi
	else
		_sab_neu=1
	fi

	if [ "$_sab_neu" = 1 ] && [ -f "$_sab_vorlage" ]; then
		# Der Name des Besitzers steht NICHT im Repo (es ist oeffentlich) --
		# die Vorlage traegt den Platzhalter @BESITZER@, hier wird er
		# ersetzt. Ohne Angabe bleibt es eine neutrale Umschreibung; ein
		# Installer, der einen Namen erraet, waere schlimmer als keiner.
		: "${CHIMERA_BESITZER:=Der Besitzer dieses Geraets}"
		# Ueber eine Nebendatei: ein Abbruch mittendrin hinterlaesst keine
		# halbe Grundlage, die der Agent dann als Wahrheit liest.
		awk -v b="$CHIMERA_BESITZER" '{ gsub(/@BESITZER@/, b); print }' \
			"$_sab_vorlage" >"$_sab_datei.neu" || {
			err "GRUNDLAGEN.md nicht schreibbar"; return 2; }
		chmod 660 "$_sab_datei.neu"
		mv -f "$_sab_datei.neu" "$_sab_datei" || { err "GRUNDLAGEN.md nicht anlegbar"; return 2; }
		info "GRUNDLAGEN.md geschrieben (Startinhalt aus installer/vorlagen/)."
		# Vermerk erst nach dem Schreiben: stimmt er nicht, gilt die Datei
		# beim naechsten Lauf als angefasst und wird in Ruhe gelassen.
		# Der Vermerk haelt die Summe der GESCHRIEBENEN Datei (die Vorlage
		# wird beim Einsetzen veraendert -- der Platzhalter faellt weg).
		_sab_geschrieben="$(_sab_summe "$_sab_datei" || true)"
		if [ -n "$_sab_geschrieben" ]; then
			mkdir -p "$(dirname "$_sab_vermerk")" 2>/dev/null
			printf '%s\n' "$_sab_geschrieben" >"$_sab_vermerk" 2>/dev/null || \
				warn "Vorlagen-Vermerk nicht schreibbar ($CHIMERA_STATE)."
		fi
	elif [ ! -f "$_sab_datei" ]; then
		warn "Vorlage fehlt ($_sab_vorlage) -- GRUNDLAGEN.md bleibt aus."
		return 1
	fi
	chown "$_sab_u:$_sab_u" "$_sab_datei" 2>/dev/null
	chmod 660 "$_sab_datei"
	if [ "$(stat -c '%U %a' "$_sab_datei" 2>/dev/null)" != "$_sab_u 660" ]; then
		err "Rechte nicht gesetzt: GRUNDLAGEN.md (ist: $(stat -c '%U %a' "$_sab_datei" 2>/dev/null))"
		return 2
	fi
	# **Nicht** ins Manifest (bewusst): GRUNDLAGEN.md ist Inhalt, kein
	# Installationsartefakt. Ein Rueckbau, der `datei`-Eintraege loescht,
	# wuerde sonst das Gedaechtnis des Agenten mitnehmen -- auch bei einem
	# Rueckbau, der die Daten behalten soll.
	return 0
}

# Bereiche und Rechte herstellen (DESIGN 10r): Home 700 dem Nutzer, darin
# data/ und logs/productive; config/ root:chimera 750, .env 640. Am
# Ergebnis geprueft (stat), nicht am Exitcode von chown.
service_bereiche() {
	_sb_u="$CHIMERA_DIENSTNUTZER"
	if is_dry_run; then
		info "[wuerde einrichten] $CHIMERA_USER_ROOT/{data,logs/productive} ($_sb_u, 700)"
		info "[wuerde setzen] $CHIMERA_CONFIG root:$_sb_u 750, .env 640"
		return 0
	fi
	for _sb_d in "$CHIMERA_HOME_DIR" "$CHIMERA_USER_ROOT" "$CHIMERA_DATA" \
	             "$(dirname "$CHIMERA_LOGS_PRODUCTIVE")" "$CHIMERA_LOGS_PRODUCTIVE"; do
		_sb_p="$(rootpath "$_sb_d")"
		mkdir -p "$_sb_p" || { err "nicht anlegbar: $_sb_d"; return 2; }
		chown "$_sb_u:$_sb_u" "$_sb_p" 2>/dev/null
		chmod 700 "$_sb_p"
		if [ "$(stat -c '%U %a' "$_sb_p" 2>/dev/null)" != "$_sb_u 700" ]; then
			err "Rechte nicht gesetzt: $_sb_d (ist: $(stat -c '%U %a' "$_sb_p" 2>/dev/null))"
			return 2
		fi
	done
	# Was der Agent als Grundausstattung braucht (smilez, 27.11.2026): Die
	# Dateien, in die er selbst schreibt, legt der INSTALLER an -- mit den
	# Rechten des Dienstnutzers, nicht des Verwalters. Sonst schreibt der
	# Agent als root (falsch) oder gar nicht (auch falsch).
	service_agent_basis || return 2

	_sb_c="$(rootpath "$CHIMERA_CONFIG")"
	if [ -d "$_sb_c" ]; then
		chown "root:$_sb_u" "$_sb_c" 2>/dev/null; chmod 750 "$_sb_c"
		# Die .env selbst ruehrt dieser Schritt nicht an: Sie gehoert dem
		# Gateway-Nutzer (Regel 5l), und den legt erst Schritt 99 an. Ein
		# chown hier waere ein stiller Fehlschlag. Der Dienst bekommt aus
		# dienst.env nur, was kein Geheimnis ist.
		if [ "$(stat -c '%G %a' "$_sb_c" 2>/dev/null)" != "$_sb_u 750" ]; then
			err "config/ nicht fuer $_sb_u lesbar gemacht (ist: $(stat -c '%G %a' "$_sb_c" 2>/dev/null))"
			return 2
		fi
		service_dienst_env || return 2
	else
		warn "config/ fehlt -- Schritt 50 legt sie an; der Dienst startet ohne .env nicht."
		return 2
	fi
	return 0
}

# Kann der Dienstnutzer das Programm lesen? Die .pth zeigt ins Repo; liegt
# das unter /root (700), startet der Dienst nie. Das vorher sagen, nicht
# erst im Journal finden lassen. rc 0 lesbar/unpruefbar, 2 nicht lesbar.
service_lesbar() {
	_sl_repo="$1"
	if ! have_cmd runuser; then
		warn "runuser fehlt -- nicht pruefbar, ob $CHIMERA_DIENSTNUTZER das Repo lesen kann."
		return 0
	fi
	is_dry_run && ! id -u "$CHIMERA_DIENSTNUTZER" >/dev/null 2>&1 && return 0
	if runuser -u "$CHIMERA_DIENSTNUTZER" -- \
		test -r "$_sl_repo/src/chimera/__main__.py" >/dev/null 2>&1; then
		return 0
	fi
	err "Der Dienstnutzer $CHIMERA_DIENSTNUTZER kann das Programm nicht lesen:"
	err "  $_sl_repo/src/chimera/__main__.py"
	err "Die Rechte unter $CHIMERA_PRODUCTIVE sind zu eng (go+rX fehlt)."
	err "Schritt 50 erneut laufen lassen, dann diesen Schritt."
	return 2
}

# Der ganze Ablauf. $1 venv-Python (Zielpfad), $2 Repo.
# rc 0 Dienst laeuft nachweislich, 1 Befund, 2 Abbruch.
# Drop-in fuer die SSH-Unit: nur OOMScoreAdjust, die Unit selbst bleibt
# unberuehrt (Regel "Was nicht im Manifest steht, gehoert nicht uns" gilt fuer
# die Unit; das Drop-in ist unsere Datei und steht im Manifest).
service_ssh_text() {
	cat <<EOF
# Von chimera-install angelegt (Schritt 98). Die SSH-Sitzung soll einen
# Speicherengpass ueberleben; am Pi gemessen hatte nur der sshd-Hauptprozess
# -1000, die Sitzungsprozesse 0 (DESIGN, Regel "Installerhelfer").
[Service]
OOMScoreAdjust=$SERVICE_SSH_OOM
EOF
}

# rc 0 ok, 2 Fehler. Fehlt die SSH-Unit, wird das gesagt und nicht geraten.
service_ssh_schutz() {
	_ss_unit=""
	for _ss_k in $SERVICE_SSH_UNITS; do
		if [ -f "$(rootpath "/etc/systemd/system/$_ss_k")" ] || 		   [ -f "$(rootpath "/lib/systemd/system/$_ss_k")" ]; then
			_ss_unit="$_ss_k"
			break
		fi
	done
	if [ -z "$_ss_unit" ]; then
		warn "Keine SSH-Unit gefunden ($SERVICE_SSH_UNITS) -- kein Schutz eingetragen."
		return 1
	fi
	_ss_dir="$(dirname "$(service_unit_pfad)")"
	service_datei "$_ss_dir/$_ss_unit.d/10-chimera-oom.conf" "$(service_ssh_text)" || return 2
	info "SSH-Schutz: $_ss_unit.d/10-chimera-oom.conf (OOMScoreAdjust=$SERVICE_SSH_OOM)"
	return 0
}

# --- Watchdog (28.11.2026) ---------------------------------------------------
# Warum systemd und nicht ein eigener Prozess: /dev/watchdog laesst genau EINEN
# Oeffner zu, und der Dienst, der ihn haelt, darf nicht neu gestartet werden --
# der Installer stoppt aber bei jedem Lauf unsere Dienste. systemd (PID 1)
# laeuft immer und wird nie von uns angefasst. Kosten: ein write je Frist/2.
#
# Deckt: das System haengt (PID 1 kommt nicht mehr zum Zug).
# Deckt NICHT: einen einzelnen haengenden Dienst -- dafuer braucht es
# WatchdogSec + sd_notify in der Unit (steht als eigener Punkt in der ROADMAP).
service_watchdog_text() {
	cat <<EOF
# Von chimera-install angelegt (Schritt 98). Der Kernel-Watchdog (Broadcom
# BCM2835) wird von systemd gefuettert -- nicht von einem Dienst, der beim
# naechsten Installerlauf neu startet.
[Manager]
RuntimeWatchdogSec=$SERVICE_WATCHDOG_SEK
EOF
}

service_watchdog() {
	_sw_dir="$(rootpath "/etc/systemd/system.conf.d")"
	_sw_datei="$_sw_dir/10-chimera-watchdog.conf"
	if is_dry_run; then
		info "[wuerde anlegen] /etc/systemd/system.conf.d/10-chimera-watchdog.conf (RuntimeWatchdogSec=$SERVICE_WATCHDOG_SEK)"
		return 0
	fi
	_sd_neu=0
	service_datei "$_sw_datei" "$(service_watchdog_text)" || return 2
	# Nur bei echter Aenderung neu laden: ein daemon-reload bei jedem Lauf
	# waere Last ohne Wirkung (und der Test "Zweitlauf aendert nichts" hat
	# genau das angemahnt).
	[ "$_sd_neu" = 1 ] && systemctl daemon-reload >/dev/null 2>&1 || true
	_sw_ist="$(systemctl show -p RuntimeWatchdogUSec --value 2>/dev/null || true)"
	case "$_sw_ist" in
		""|"0"|"0s")
			warn "Watchdog nicht scharf (RuntimeWatchdogUSec=$_sw_ist) -- Kernel-Watchdog vorhanden?"
			return 1 ;;
	esac
	info "Watchdog: RuntimeWatchdogSec=$SERVICE_WATCHDOG_SEK (systemd meldet $_sw_ist)"
	return 0
}

# --- OOM-Schutz fuer die eigenen Dienste -------------------------------------
# Der OOM-Killer sucht sich den groessten Verbraucher. Unsere kleinen Dienste
# (Gateway, Laeufer, Schluesselhelfer) sollen dabei NICHT das Opfer sein: sie
# sind klein, aber ohne sie ist das Geraet blind. Der Agent selbst bleibt bei 0
# -- er ist der wahrscheinliche Verursacher und wird von systemd neu gestartet.
service_oom_schutz() {
	for _so_u in chimera-gateway.service chimera-runner.service chimera-sohelper.service; do
		_so_d="$(service_unit_pfad)"
		_so_z="$(dirname "$_so_d")/$_so_u.d/10-chimera-oom.conf"
		if is_dry_run; then
			info "[wuerde setzen] $_so_u: OOMScoreAdjust=-900"
			continue
		fi
		# Kein Existenztest: die drei Units legt dieser Installer selbst an
		# (Schritt 98/99, teils NACH diesem hier). Ein Drop-in fuer eine Unit,
		# die erst spaeter kommt, ist harmlos -- systemd liest .d/ erst mit der
		# Unit. Der Eintrag steht im Manifest und geht beim Rueckbau mit.
		service_datei "$_so_z" "# Von chimera-install angelegt (Schritt 98).
[Service]
OOMScoreAdjust=-900
" || return 2
	done
	info "OOM-Schutz: chimera-gateway, chimera-runner, chimera-sohelper (-900)"
	return 0
}

service_einrichten() {
	_se_py="$1"
	_se_repo="$2"
	_se_unit="$(service_unit_pfad)"
	_se_stand="$(service_stand_pfad)"

	have_cmd systemctl || { err "systemctl fehlt -- kein systemd, kein Dienst."; return 2; }

	log "Dienstnutzer"
	service_nutzer || return 2
	service_bereiche || return 2
	service_lesbar "$_se_repo" || return 2
	log ""

	log "Unit"
	_sd_neu=0
	# Ein Dienst je Anzeigeart: fuer jeden Typ eine eigene Unit-Datei, nur
	# die der erkannten Anzeige ist enabled; der Alias chimera.service zeigt
	# auf sie.
	for _se_t in $(service_typen); do
		service_datei "$(service_typen_pfad "$_se_t")" \
			"$(service_unit_text "$_se_py" "$(service_gruppen)" "$_se_t")" || return 2
	done
	_se_typ="$(service_anzeige_typ)"
	_se_inst="$(service_instanz_name "$_se_typ")"
	if [ ! -f "$(service_typen_pfad "$_se_typ")" ]; then
		err "Unbekannter Anzeigetyp: $_se_typ (bekannt: $(service_typen | tr '\n' ' '))"
		return 2
	fi
	service_alias_setzen "$_se_typ" || return 2
	_se_neu=$_sd_neu
	_sd_neu=0
	service_datei "$(dirname "$_se_unit")/$SERVICE_TIMER_DIENST" "$(service_timer_dienst_text)" || return 2
	service_datei "$(dirname "$_se_unit")/$SERVICE_TIMER" "$(service_timer_text)" || return 2
	service_datei "$(dirname "$_se_unit")/$SERVICE_HARDWARE" "$(service_hardware_text)" || return 2
	# Der SSH-Schutz ist ein Befund, wenn er nicht geht, kein Abbruch: Der
	# Installer soll deswegen nicht stehen bleiben.
	service_ssh_schutz || warn "SSH-Schutz nicht eingerichtet."
	_se_timer_neu=$_sd_neu

	_se_code="$(service_code_stand "$_se_repo")"
	_se_alt="$(cat "$_se_stand" 2>/dev/null || true)"

	if is_dry_run; then
		[ "$_se_neu" = 1 ] && info "[wuerde] systemctl daemon-reload"
		info "[wuerde] systemctl enable --now $CHIMERA_DIENST (bzw. restart)"
		return 0
	fi

	{ [ "$_se_neu" = 1 ] || [ "$_se_timer_neu" = 1 ]; } && systemctl daemon-reload

	if ! manifest_has dienst "$SERVICE_TIMER"; then
		systemctl enable --now "$SERVICE_TIMER" >/dev/null 2>&1 || {
			err "systemctl enable --now $SERVICE_TIMER schlug fehl."; return 2; }
		manifest_record dienst "$SERVICE_TIMER" aktiviert
	fi
	# Boot-Abgleich: nur enable, nicht --now -- der Installer laeuft gerade
	# selbst (Schritt 40 hat eben erkannt und geladen).
	if ! manifest_has dienst "$SERVICE_HARDWARE"; then
		systemctl enable "$SERVICE_HARDWARE" >/dev/null 2>&1 || {
			err "systemctl enable $SERVICE_HARDWARE schlug fehl."; return 2; }
		manifest_record dienst "$SERVICE_HARDWARE" aktiviert
	fi

	if ! manifest_has dienst "$_se_inst"; then
		systemctl enable "$_se_inst" >/dev/null 2>&1 || {
			err "systemctl enable $_se_inst schlug fehl."; return 2; }
		manifest_record dienst "$_se_inst" aktiviert
	fi

	_se_aktiv="$(systemctl is-active "$CHIMERA_DIENST" 2>/dev/null || true)"
	if [ "$_se_aktiv" = active ] && [ "$_se_neu" = 0 ] && [ "$_se_code" = "$_se_alt" ]; then
		info "Dienst laeuft mit diesem Stand -- kein Neustart."
		_se_gestartet=0
	else
		if [ "$_se_aktiv" = active ]; then
			info "Neuer Stand -- Dienst wird neu gestartet."
		fi
		# reset-failed: Eine fruehere Schleife hat sonst das Startlimit
		# schon verbraucht, und der Start wird abgelehnt.
		systemctl reset-failed "$CHIMERA_DIENST" >/dev/null 2>&1 || true
		if [ "${CHIMERA_KLAMMER:-0}" = 1 ]; then
			# Die Klammer haelt den Dienst angehalten und startet ihn am Ende
			# in der richtigen Reihenfolge (Sockets zuerst). Ein Start hier
			# wuerde das verhindern: systemd verweigert dann den Socket
			# ("Socket service already active, refusing"; am Pi 2.11. gesehen).
			info "Klammer laeuft -- Dienst wird am Ende gestartet, nicht jetzt."
		elif systemctl restart "$CHIMERA_DIENST"; then
			_se_gestartet=1
		else
			err "systemctl restart $CHIMERA_DIENST schlug fehl."
			err "  journalctl -u $CHIMERA_DIENST -n 30"
			return 1
		fi
	fi
	log ""

	log "Watchdog und OOM-Schutz"
	service_watchdog || _se_befund=1
	service_oom_schutz || _se_befund=1
	log ""
	log "Nachweis"
	if [ "${CHIMERA_KLAMMER:-0}" = 1 ]; then
		# Die Klammer haelt den Dienst absichtlich angehalten und startet ihn
		# nach dem Lauf in der richtigen Reihenfolge (Sockets zuerst). Ein
		# Nachweis jetzt wuerde nur das Anhalten messen -- und der Lauf brach
		# hier am Pi mit Exitcode 2 ab (2.11.). Den Nachweis fuehrt die Klammer.
		info "Klammer laeuft -- Nachweis folgt nach dem Start am Ende des Laufs."
		return 0
	fi
	if [ "$_se_gestartet" = 1 ]; then
		info "warte ${CHIMERA_DIENST_WARTEN} s ..."
		sleep "$CHIMERA_DIENST_WARTEN"
	fi
	_se_aktiv="$(systemctl is-active "$CHIMERA_DIENST" 2>/dev/null || true)"
	_se_nr="$(systemctl show -p NRestarts --value "$CHIMERA_DIENST" 2>/dev/null || true)"
	if [ "$_se_aktiv" != active ]; then
		err "Dienst ist nicht aktiv (Zustand: ${_se_aktiv:-unbekannt})."
		err "  journalctl -u $CHIMERA_DIENST -n 30"
		return 1
	fi
	case "$_se_nr" in
		0) : ;;
		""|*[!0-9]*)
			warn "NRestarts nicht lesbar -- eine Neustartschleife ist nicht"
			warn "ausgeschlossen, nur nicht messbar." ;;
		*)
			err "Dienst aktiv, aber schon $_se_nr Mal neu gestartet -- Schleife."
			err "  journalctl -u $CHIMERA_DIENST -n 30"
			return 1 ;;
	esac

	# Stand erst nach dem Nachweis festhalten: Ein gescheiterter Start
	# soll beim naechsten Lauf erneut versucht werden.
	if [ "$_se_code" != "$_se_alt" ]; then
		printf '%s\n' "$_se_code" | write_atomic "$_se_stand" || \
			warn "Stand nicht festgehalten -- naechster Lauf startet neu."
		manifest_has datei "$_se_stand" || manifest_record datei "$_se_stand" ""
	fi
	info "aktiv, NRestarts=${_se_nr:-?}"
	return 0
}

# --- Rueckbau --------------------------------------------------------------
#
# Reihenfolge: stoppen, abschalten, Unit weg, daemon-reload, Nutzer weg.
# Den Nutzer zuletzt -- ein laufender Prozess unter einem geloeschten
# Nutzer haelt die UID fest, und userdel verweigert.
#
# Was bleibt (DESIGN 10r): Daten und Protokolle im Home, config/. Geloescht
# nur auf ausdrueckliche Anforderung:
#   CHIMERA_DATEN_LOESCHEN=1  data/ (Gedaechtnis, Moods)
#   CHIMERA_LOGS_LOESCHEN=1   logs/ (Installer und Dienst)
# Den Nutzer entfernt der Rueckbau nur, wenn sein Home dabei mitgeht --
# sonst bliebe ein Home ohne Eigentuemer, und eine spaeter vergebene UID
# erbte es.
service_rueckbau() {
	_sr_befund=0
	# Timer zuerst: er soll nicht mitten im Rueckbau einen Abgleich starten.
	# Die Instanz der Anzeige steht im Manifest (chimera@<typ>), der Alias
	# chimera.service selbst nicht -- er soll trotzdem abgeschaltet werden,
	# sonst bliebe ein Alias auf eine abgeschaltete Instanz stehen.
	_sr_inst="$(service_instanz_name "$(service_anzeige_typ)")"
	for _sr_e in $SERVICE_TIMER $SERVICE_HARDWARE $CHIMERA_DIENST "$_sr_inst"; do
		manifest_has dienst "$_sr_e" || \
			{ [ "$_sr_e" = "$CHIMERA_DIENST" ] && manifest_has dienst "$_sr_inst"; } || continue
		if is_dry_run; then
			info "[wuerde] systemctl disable --now $_sr_e"
		elif have_cmd systemctl; then
			systemctl disable --now "$_sr_e" >/dev/null 2>&1 || true
			if [ "$(systemctl is-active "$_sr_e" 2>/dev/null)" = active ]; then
				warn "laeuft noch: $_sr_e"; _sr_befund=1
			else
				info "gestoppt und abgeschaltet: $_sr_e"
			fi
		else
			warn "systemctl fehlt -- $_sr_e nicht abschaltbar."; _sr_befund=1
		fi
	done

	_sr_f="$(tmp_path chimera-rm-dienst)" || { err "Kein Arbeitsverzeichnis fuer die Rueckbau-Liste."; return 2; }
	manifest_list_von datei 98-service | cut -f1 >"$_sr_f"
	_sr_unit_weg=0
	while IFS= read -r _sr_p; do
		[ -n "$_sr_p" ] || continue
		if is_dry_run; then info "[wuerde entfernen] $_sr_p"; continue; fi
		rm -f "$_sr_p"
		if [ -e "$_sr_p" ]; then warn "blieb stehen: $_sr_p"; _sr_befund=1
		else info "entfernt: $_sr_p"; _sr_unit_weg=1; fi
	done <"$_sr_f"
	rm -f "$_sr_f"
	if [ "$_sr_unit_weg" = 1 ] && have_cmd systemctl; then
		systemctl daemon-reload >/dev/null 2>&1 || true
	fi

	# Opt-in: Daten und Protokolle.
	_sr_ur="$(rootpath "$CHIMERA_USER_ROOT")"
	_sr_weg=""
	[ "${CHIMERA_DATEN_LOESCHEN:-0}" = 1 ] && _sr_weg="$_sr_weg $(rootpath "$CHIMERA_DATA")"
	[ "${CHIMERA_LOGS_LOESCHEN:-0}" = 1 ] && _sr_weg="$_sr_weg $_sr_ur/logs"
	for _sr_p in $_sr_weg; do
		[ -e "$_sr_p" ] || continue
		if is_dry_run; then info "[wuerde entfernen] $_sr_p (angefordert)"; continue; fi
		rm -rf "$_sr_p"
		if [ -e "$_sr_p" ]; then warn "blieb stehen: $_sr_p"; _sr_befund=1
		else info "entfernt (angefordert): $_sr_p"; fi
	done
	# Leerer Bereich nach angeforderter Loeschung: mitnehmen.
	if ! is_dry_run && [ -d "$_sr_ur" ] && [ -z "$(ls -A "$_sr_ur" 2>/dev/null)" ]; then
		rmdir "$_sr_ur" 2>/dev/null || true
	fi

	if manifest_has_exact nutzer "$CHIMERA_DIENSTNUTZER" neu; then
		if [ -d "$_sr_ur" ]; then
			info "Nutzer $CHIMERA_DIENSTNUTZER bleibt: sein Bereich $CHIMERA_USER_ROOT"
			info "  (Daten/Protokolle) bleibt. Loeschen nur mit --daten-loeschen --logs-loeschen."
		elif is_dry_run; then
			info "[wuerde entfernen] Nutzer $CHIMERA_DIENSTNUTZER samt Home"
		elif ! id -u "$CHIMERA_DIENSTNUTZER" >/dev/null 2>&1; then
			info "schon weg: Nutzer $CHIMERA_DIENSTNUTZER"
		elif have_cmd userdel; then
			userdel --remove "$CHIMERA_DIENSTNUTZER" >/dev/null 2>&1 || true
			if id -u "$CHIMERA_DIENSTNUTZER" >/dev/null 2>&1; then
				warn "Nutzer blieb: $CHIMERA_DIENSTNUTZER"; _sr_befund=1
			else
				info "entfernt: Nutzer $CHIMERA_DIENSTNUTZER samt Home"
			fi
		else
			warn "userdel fehlt -- Nutzer $CHIMERA_DIENSTNUTZER bleibt."; _sr_befund=1
		fi
	elif manifest_has nutzer "$CHIMERA_DIENSTNUTZER"; then
		info "Nutzer $CHIMERA_DIENSTNUTZER bleibt: er war vor Chimera da."
	fi
	return "$_sr_befund"
}
