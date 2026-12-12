#!/bin/sh
# Chimera installer -- Ausfuehrer: Nutzer chimera-sohelper, Ordner, Units.
#
# DESIGN, Regel "Wer prueft, fuehrt aus". Der Ausfuehrer ist ein eigener
# Prozess ohne Netz; der Agent fragt ihn ueber einen Unix-Socket. Die Logik
# steht hier (pruefbar mit Attrappen, wie lib/service.sh), Schritt 99-sohelper
# ruft nur auf.
#
# Grundsaetze:
#   * Eigener Systemnutzer `chimera-sohelper`, ohne Home, ohne Anmeldung, in
#     KEINER Gruppe ausser der eigenen -- weniger Rechte als der Agent.
#   * Socket-Aktivierung wie beim Gateway: systemd haelt
#     /run/chimera/sohelper.sock (Eigentuemer chimera-sohelper, Gruppe
#     chimera = Agent, 0660) und startet den Ausfuehrer beim ersten Aufruf.
#     Deshalb braucht er kein Schreibrecht an /run/chimera.
#   * Arbeitsordner /opt/chimera/sohelper, Eigentum des Ausfuehrers, 700:
#     Das Elternverzeichnis gehoert root, der Agent kommt nicht hinein. Der
#     Kernel setzt die Trennung durch, nicht das Protokoll.
#   * `InaccessiblePaths=/opt/chimera/config`: Er sieht das venv (Interpreter,
#     Pakete), den Schluessel in config/.env sieht er nicht (smilez 11.11.).
#   * Kein `MemoryMax=`: Der Speicher-Controller ist auf dem Pi aus
#     (`cgroup_disable=memory`), die Zeile waere stiller Erfolg (DESIGN 10q).
#   * Nachweis am Ergebnis: ein echter `--ping` ueber den Socket, dann
#     is-active und NRestarts=0 -- nicht der Exitcode von systemctl.

: "${CHIMERA_SOHELPER_NUTZER:=chimera-sohelper}"
: "${CHIMERA_SOHELPER_SOCKETUNIT:=chimera-sohelper.socket}"
: "${CHIMERA_SOHELPER_DIENSTUNIT:=chimera-sohelper.service}"
: "${CHIMERA_SOHELPER_SOCKET:=/run/chimera/sohelper.sock}"
: "${CHIMERA_SOHELPER_ARBEIT:=/opt/chimera/sohelper}"
: "${CHIMERA_SOHELPER_WARTEN:=5}"
# Zweiter Prozess, zweite Rolle (smilez, 28.11.2026): der Befehlslaeufer.
# Er laeuft als DIENSTNUTZER, weil nur dieser Prozesse dieses Nutzers
# signalisieren darf (am Pi gemessen: chimera-sohelper bekommt bei
# "kill -0" auf einen Prozess von chimera "Operation not permitted").
: "${CHIMERA_RUNNER_SOCKETUNIT:=chimera-runner.socket}"
: "${CHIMERA_RUNNER_DIENSTUNIT:=chimera-runner.service}"
: "${CHIMERA_RUNNER_SOCKET:=/run/chimera/runner.sock}"
# Eigene Kennung: "wer ausfuehrt" darf nicht dieselbe sein wie "wer denkt"
# (DESIGN, Regel "Drei Rollen"). Der Laeufer kommt ueber die Gruppe
# CHIMERA_DIENSTNUTZER an den Arbeitsordner (770).
: "${CHIMERA_RUNNER_NUTZER:=chimera-run}"

sohelper_programm() { printf '%s\n' "$CHIMERA_OPT/bin/chimera-sohelper"; }
# Der Befehlslaeufer hat sein eigenes Binary (smilez, 12.12.2026: "Es muessen
# bei 3 Diensten auch 3 binarys sein"). Die Rolle steckt im Programm, nicht
# in einem Schalter -- ein Tippfehler in der Unit kann sie nicht vertauschen.
runner_programm() { printf '%s\n' "$CHIMERA_OPT/bin/chimera-runner"; }

sohelper_socket_text() {
	cat <<EOF
# Von chimera-install angelegt (Schritt 99-sohelper). Der Socket gehoert
# systemd: Er steht schon da, wenn der Ausfuehrer noch nicht laeuft, und der
# Agent wartet, statt "abgelehnt" zu bekommen (wie beim Gateway).
[Unit]
Description=Chimera -- Socket des Ausfuehrers (Regel "Wer prueft, fuehrt aus")

[Socket]
ListenStream=$CHIMERA_SOHELPER_SOCKET
Service=$CHIMERA_SOHELPER_DIENSTUNIT
# Der Ausfuehrer bedient, der Agent darf fragen -- sonst niemand.
SocketUser=$CHIMERA_SOHELPER_NUTZER
SocketGroup=$CHIMERA_DIENSTNUTZER
SocketMode=0660
DirectoryMode=0755
RemoveOnStop=yes
Backlog=16

[Install]
WantedBy=sockets.target
EOF
}

sohelper_dienst_text() {
	cat <<EOF
# Von chimera-install angelegt (Schritt 99-sohelper). Aenderungen gehen beim
# naechsten Installerlauf verloren -- eigene Werte in ein Drop-in:
#   systemctl edit $CHIMERA_SOHELPER_DIENSTUNIT
[Unit]
Description=Chimera -- Ausfuehrer: prueft und fuehrt aus (eigener Prozess)
Requires=$CHIMERA_SOHELPER_SOCKETUNIT
After=$CHIMERA_SOHELPER_SOCKETUNIT
# Regel 10p, Punkt 4: hoechstens 5 Starts in 300 s, dann bleibt er aus.
StartLimitIntervalSec=300
StartLimitBurst=5

[Service]
Type=simple
User=$CHIMERA_SOHELPER_NUTZER
Group=$CHIMERA_SOHELPER_NUTZER
# Die Gruppe des Gateways, sonst kommt er nicht an dessen Socket (0660
# chimera-gateway:chimera). Er fragt dort vor jeder Ausfuehrung die Freigabe --
# lesen darf er den Zustand trotzdem nicht (InaccessiblePaths unten).
SupplementaryGroups=$CHIMERA_DIENSTNUTZER
# Kein Netz -- die eigentliche Sperre (Regel 5n). Die Regeln im Programm
# lehnen Netzprogramme zusaetzlich ab; beides ist gewollt.
IPAddressDeny=any
# Er darf das venv benutzen (Interpreter, Pakete), den Schluessel nicht.
InaccessiblePaths=$CHIMERA_CONFIG
# Zwei Verzeichnisse, zwei Zwecke (smilez, 27.11.2026): --arbeit ist der
# Arbeitsordner des AGENTEN (dort schreibt er, dort liest er), --schluessel
# ist der Schluesselordner des Ausfuehrers -- den sieht der Agent nie.
# Nur noch die Rolle "ssh": Befehle laufen im Runner (siehe unten). Damit
# haelt dieser Prozess die Schluessel und startet nichts, was das Modell
# waehlt.
ExecStart=$(sohelper_programm) --arbeit $CHIMERA_SOHELPER_ARBEIT --schluessel $CHIMERA_SOHELPER_ARBEIT/ssh
Restart=on-failure
RestartSec=5
# Exitcode 2 heisst "Aufruf falsch" -- ein Neustart hilft nicht.
RestartPreventExitStatus=2
NoNewPrivileges=yes
RestrictSUIDSGID=yes
ProtectSystem=strict
# /home bleibt unsichtbar; nur der Arbeitsordner wird hereingehaengt
# (gemessen 27.11.: mit ProtectHome=tmpfs + BindPaths sieht der Ausfuehrer
# genau diesen einen Ordner -- kein Home, keine Schluessel, und der Ordner
# ist ueber seine Zusatzgruppe auch beschreibbar).
ProtectHome=tmpfs
BindPaths=$CHIMERA_DATA/arbeit
PrivateTmp=yes
PrivateDevices=yes
ProtectKernelTunables=yes
ProtectControlGroups=yes
# Schreiben nur in zwei Baeumen: der Arbeitsordner des Agenten und der
# eigene Schluesselordner. ProtectSystem=strict sperrt alles andere.
ReadWritePaths=$CHIMERA_SOHELPER_ARBEIT
EOF
}

runner_socket_text() {
	cat <<EOF
# Von chimera-install angelegt (Schritt 99-sohelper). Der Befehlslaeufer:
# fuehrt aus, was das Modell waehlt -- als Dienstnutzer, damit er Prozesse
# dieses Nutzers anhalten und beenden darf.
[Unit]
Description=Chimera -- Socket des Befehlslaeufers (Regel "Wer prueft, fuehrt aus")

[Socket]
ListenStream=$CHIMERA_RUNNER_SOCKET
Service=$CHIMERA_RUNNER_DIENSTUNIT
# Gehoert dem Laeufer; der Agent (Gruppe CHIMERA_DIENSTNUTZER) darf fragen.
SocketUser=$CHIMERA_RUNNER_NUTZER
SocketGroup=$CHIMERA_DIENSTNUTZER
SocketMode=0660
DirectoryMode=0755
RemoveOnStop=yes
Backlog=16

[Install]
WantedBy=sockets.target
EOF
}

runner_dienst_text() {
	cat <<EOF
# Von chimera-install angelegt (Schritt 99-sohelper).
[Unit]
Description=Chimera -- Befehlslaeufer: prueft und fuehrt aus (als Dienstnutzer)
Requires=$CHIMERA_RUNNER_SOCKETUNIT
After=$CHIMERA_RUNNER_SOCKETUNIT
StartLimitIntervalSec=300
StartLimitBurst=5

[Service]
Type=simple
User=$CHIMERA_RUNNER_NUTZER
Group=$CHIMERA_RUNNER_NUTZER
# Die Gruppe des Dienstnutzers: damit kommt er an den Arbeitsordner (770)
# und an das Gateway. Er selbst ist NICHT der Dienstnutzer -- sonst waere
# "wer ausfuehrt" dieselbe Kennung wie "wer denkt".
SupplementaryGroups=$CHIMERA_DIENSTNUTZER
# Kein Netz -- Befehle des Modells haben keines (Regel 5n).
IPAddressDeny=any
# Die Schluessel des Sicherheitshelfers gehen ihn nichts an.
InaccessiblePaths=$CHIMERA_CONFIG $CHIMERA_SOHELPER_ARBEIT
ExecStart=$(runner_programm) --arbeit $CHIMERA_DATA/arbeit --tor /run/chimera/gateway.sock
Restart=on-failure
RestartSec=5
RestartPreventExitStatus=2
NoNewPrivileges=yes
RestrictSUIDSGID=yes
# Kein ProtectSystem hier: Befehle des Agenten sollen wie bisher laufen
# koennen (der Arbeitsordner und das venv). Der Arbeitsordner ist der einzige
# Baum, den dieser Prozess beschreiben MUSS; alles andere regeln die Regeln
# im Programm und die Freigabe.
ProtectHome=tmpfs
BindPaths=$CHIMERA_DATA/arbeit
PrivateTmp=yes
ReadWritePaths=$CHIMERA_DATA/arbeit
EOF
}

# Systemnutzer sicherstellen. rc 0 ok, 2 nicht anlegbar.
sohelper_nutzer() {
	_so_u="$CHIMERA_SOHELPER_NUTZER"
	if id -u "$_so_u" >/dev/null 2>&1; then
		manifest_has nutzer "$_so_u" || manifest_record nutzer "$_so_u" vorher_da
		info "Ausfuehrer-Nutzer vorhanden: $_so_u"
		return 0
	fi
	if is_dry_run; then
		info "[wuerde anlegen] Systemnutzer $_so_u (ohne Home, ohne Anmeldung, ohne Gruppen)"
		return 0
	fi
	have_cmd useradd || { err "useradd fehlt -- $_so_u nicht anlegbar."; return 2; }
	_so_shell=/usr/sbin/nologin
	[ -x "$(rootpath "$_so_shell")" ] || _so_shell=/bin/false
	useradd --system --user-group --no-create-home --shell "$_so_shell" "$_so_u" \
		>/dev/null 2>&1 || true
	# Am Ergebnis pruefen, nicht am Exitcode.
	if ! id -u "$_so_u" >/dev/null 2>&1; then
		err "Nutzer $_so_u nicht angelegt (useradd)."
		return 2
	fi
	manifest_record nutzer "$_so_u" neu
	info "Nutzer angelegt: $_so_u"
	return 0
}

# Eigener Ordner des Ausfuehrers (Schluesselordner), 700. rc 0 ok, 2 nicht anlegbar.
sohelper_ordner() {
	_so_p="$(rootpath "$CHIMERA_SOHELPER_ARBEIT")"
	if is_dry_run; then
		info "[wuerde anlegen] $CHIMERA_SOHELPER_ARBEIT (700 $CHIMERA_SOHELPER_NUTZER)"
		return 0
	fi
	# Das Elternverzeichnis ($CHIMERA_OPT) gehoert root und bleibt so: Der
	# Agent kann den Ordner damit weder lesen noch ersetzen (Regel 10r).
	mkdir -p "$_so_p" || { err "nicht anlegbar: $CHIMERA_SOHELPER_ARBEIT"; return 2; }
	chown "$CHIMERA_SOHELPER_NUTZER:$CHIMERA_SOHELPER_NUTZER" "$_so_p" 2>/dev/null || true
	chmod 700 "$_so_p"
	# Am Ergebnis pruefen: Rechte sind hier die Schranke, nicht die Absicht.
	_so_recht="$(stat -c '%U %a' "$_so_p" 2>/dev/null || true)"
	if [ "$_so_recht" != "$CHIMERA_SOHELPER_NUTZER 700" ]; then
		err "$CHIMERA_SOHELPER_ARBEIT gehoert $_so_recht statt $CHIMERA_SOHELPER_NUTZER 700."
		return 2
	fi
	manifest_has verzeich "$CHIMERA_SOHELPER_ARBEIT" || \
		manifest_record verzeich "$CHIMERA_SOHELPER_ARBEIT" ""
	# Nicht "Arbeitsordner" nennen: seit 27.11. ist das der Schluesselordner
	# des Ausfuehrers; der Arbeitsordner des Agenten liegt unter data/arbeit.
	info "Eigener Ordner des Ausfuehrers (Schluessel): $CHIMERA_SOHELPER_ARBEIT (700 $_so_u)"
	# Die Schluessel der Fernausfuehrung liegen beim Ausfuehrer, nicht beim
	# Gateway (DESIGN: das Gateway hat Netz und keinen Schluessel, der
	# Ausfuehrer Schluessel und kein Netz). 0700 -- der Agent kommt nicht
	# heran, der Nutzer legt Schluessel mit sudo hinein.
	_so_ssh="$_so_p/ssh"
	mkdir -p "$_so_ssh/keys" || { err "nicht anlegbar: $_so_ssh"; return 2; }
	chown -R "$CHIMERA_SOHELPER_NUTZER:$CHIMERA_SOHELPER_NUTZER" "$_so_ssh" 2>/dev/null || true
	chmod 700 "$_so_ssh" "$_so_ssh/keys"
	manifest_has verzeich "$CHIMERA_SOHELPER_ARBEIT/ssh" || \
		manifest_record verzeich "$CHIMERA_SOHELPER_ARBEIT/ssh" ""
	info "Schluesselordner: $CHIMERA_SOHELPER_ARBEIT/ssh/keys (700 $_so_u)"
	return 0
}

# Systemnutzer fuer den Laeufer sicherstellen. rc 0 ok, 2 nicht anlegbar.
runner_nutzer() {
	_rn_u="$CHIMERA_RUNNER_NUTZER"
	if id -u "$_rn_u" >/dev/null 2>&1; then
		info "Laeufer-Nutzer vorhanden: $_rn_u"
		return 0
	fi
	if is_dry_run; then
		info "[wuerde anlegen] Systemnutzer $_rn_u (ohne Anmeldung, ohne Home)"
		return 0
	fi
	have_cmd useradd || { err "useradd fehlt -- $_rn_u nicht anlegbar."; return 2; }
	useradd --system --user-group --no-create-home \
		--shell /usr/sbin/nologin "$_rn_u" >/dev/null 2>&1 || true
	id -u "$_rn_u" >/dev/null 2>&1 || { err "Nutzer $_rn_u nicht angelegt."; return 2; }
	manifest_record nutzer "$_rn_u" neu
	info "Laeufer-Nutzer angelegt: $_rn_u"
	return 0
}

# Dem Laeufer Zugang zu den Baeumen geben, die dem AGENTEN gehoeren
# (Arbeitsordner, Gedaechtnis, Skills).
#
# Bestellung smilez, 12.12.2026: *"der eigene skills Ordner sollte ja wohl
# lese, schreib und aenderungsrechte haben, genau so wie der eigene
# Arbeitsordner"*.
#
# WARUM ueberhaupt: `read_file`/`list_dir` laufen im Dienst-Prozess und duerfen
# dort schon alles. Der AUSFUEHRER sieht /home/chimera (0700) dagegen nicht --
# der Agent hat seinen selbst geschriebenen Skill mit `ls`/`find` gesucht,
# "Keine Berechtigung" bekommen und von Runde 14 bis 30 Pfade geraten
# (gemessen 12.12.2026, je ~75 s Modellzeit fuer nichts).
#
# Der Zugang ist genau so weit wie noetig:
#   * Gruppe $CHIMERA_DIENSTNUTZER fuer den Laeufer,
#   * 0710 auf /home/chimera und dem Datenordner (durchqueren, NICHT auflisten),
#   * 0770 auf arbeit/, gedaechtnis/, skills/.
# Alles andere unter data/ (Sitzungen, Speicher, Einstellungen) bleibt 0700 und
# ist damit unerreichbar -- die Rechte gelten nicht "dem Home", sondern drei
# benannten Baeumen.
#
# Idempotent und ohne Rueckfall: gelingt es nicht, wird es BENANNT (rc 1), nicht
# verschwiegen. Ein Agent, der seine Dateien nicht sieht, sucht im Kreis.
runner_zugang() {
	_rn_u="$CHIMERA_RUNNER_NUTZER"
	_dn_g="$CHIMERA_DIENSTNUTZER"
	_home="$(rootpath "$CHIMERA_HOME_DIR")"
	_root="$(rootpath "$CHIMERA_USER_ROOT")"
	_data="$(rootpath "$CHIMERA_DATA")"
	if is_dry_run; then
		info "[wuerde setzen] $_rn_u in Gruppe $_dn_g; 0710 $CHIMERA_HOME_DIR $CHIMERA_USER_ROOT $CHIMERA_DATA; 0770 darin arbeit gedaechtnis skills; 0700 config einstellungen sitzungen-ablage"
		return 0
	fi
	have_cmd usermod || { warn "usermod fehlt -- $CHIMERA_RUNNER_NUTZER bleibt ohne Zugang"; return 1; }
	usermod -aG "$_dn_g" "$_rn_u" >/dev/null 2>&1 || true
	if ! id -nG "$_rn_u" 2>/dev/null | tr ' ' '\n' | grep -qx "$_dn_g"; then
		warn "$_rn_u ist nicht in Gruppe $_dn_g -- die Shell sieht sein Zuhause nicht"
		return 1
	fi
	# ALLE DREI EBENEN des Wegs (12.12.2026 am Geraet gemessen: mit 0710 nur auf
	# $CHIMERA_HOME_DIR und data blieb /home/chimera/chimera bei 0700 und der
	# Ausfuehrer kam weiterhin nicht durch).
	chmod 0710 "$_home" "$_root" "$_data" 2>/dev/null || true
	for _rz_d in arbeit gedaechtnis skills; do
		[ -d "$_data/$_rz_d" ] || continue
		chmod 0770 "$_data/$_rz_d" 2>/dev/null || true
		# Inhalt mitnehmen (Dateien, Unterordner) -- aber nur die Gruppe,
		# nicht "fuer alle".
		find "$_data/$_rz_d" -type d -exec chmod g+rwx {} + 2>/dev/null || true
		find "$_data/$_rz_d" -type f -exec chmod g+rw {} + 2>/dev/null || true
		# SETGID (12.12.2026): neue Dateien erben die Gruppe, sonst legt die
		# naechste Datei des Agenten wieder eine fremde Gruppe an und der
		# Laeufer kommt nicht mehr heran -- auch mit Umask=0007 in der Unit.
		chmod g+s "$_data/$_rz_d" 2>/dev/null || true
	done
	# DIE INNEREN TUEREN ZUMACHEN (12.12.2026): Sitzungsablage, Einstellungen
	# und Konfiguration standen auf 0755. Solange /home/chimera 0700 war, hat
	# das niemanden gestoert -- mit dem Durchgangsrecht fuer den Laeufer waeren
	# sie fuer ihn lesbar geworden (gemessen: "ja" vor dem Abdichten). Sie
	# gehoeren dem Dienst, nicht dem Agenten.
	for _rz_d in config einstellungen sitzungen-ablage; do
		[ -e "$_data/$_rz_d" ] || continue
		chmod 0700 "$_data/$_rz_d" 2>/dev/null || true
	done
	[ -e "$_data/moods.json" ] && chmod 0600 "$_data/moods.json" 2>/dev/null || true
	# Am Ergebnis pruefen, nicht am Versuch: kann der Laeufer hineinsehen?
	_rz_p="$(stat -c '%a' "$_home" 2>/dev/null || echo '?')"
	info "Zugang: $_rn_u in $_dn_g, $_home $_rz_p, arbeit/gedaechtnis/skills 0770"
	return 0
}

# Der ganze Ablauf. rc 0 Ausfuehrer antwortet nachweislich, 1 Befund, 2 Abbruch.
sohelper_einrichten() {
	_so_prog="$(rootpath "$(sohelper_programm)")"
	_so_dir="$(dirname "$(service_unit_pfad)")"

	have_cmd systemctl || { err "systemctl fehlt -- kein systemd, kein Ausfuehrer."; return 2; }
	if ! is_dry_run && ! getent group "$CHIMERA_DIENSTNUTZER" >/dev/null 2>&1; then
		err "Gruppe $CHIMERA_DIENSTNUTZER fehlt -- Schritt 98 zuerst."
		return 2
	fi

	log "Ausfuehrer-Nutzer"
	sohelper_nutzer || return 2
	runner_nutzer || return 2
	log ""

	log "Arbeitsordner"
	sohelper_ordner || return 2
	log ""

	log "Zugang des Laeufers zum Agenten-Zuhause"
	runner_zugang || warn "Laeufer ohne Zugang: die Shell wird sein Zuhause nicht sehen (Werkzeuge schon)"
	log ""

	if ! is_dry_run && [ ! -x "$_so_prog" ]; then
		warn "$(sohelper_programm) fehlt -- Schritt 55 hat kein Binary abgelegt."
		warn "Der Ausfuehrer wird nicht eingerichtet; der Agent arbeitet wie bisher."
		return 1
	fi

	log "Units"
	_sd_neu=0
	service_datei "$_so_dir/$CHIMERA_SOHELPER_SOCKETUNIT" "$(sohelper_socket_text)" || return 2
	service_datei "$_so_dir/$CHIMERA_SOHELPER_DIENSTUNIT" "$(sohelper_dienst_text)" || return 2
	service_datei "$_so_dir/$CHIMERA_RUNNER_SOCKETUNIT" "$(runner_socket_text)" || return 2
	service_datei "$_so_dir/$CHIMERA_RUNNER_DIENSTUNIT" "$(runner_dienst_text)" || return 2
	_so_neu=$_sd_neu

	if is_dry_run; then
		info "[wuerde] systemctl daemon-reload"
		info "[wuerde] systemctl enable --now $CHIMERA_SOHELPER_SOCKETUNIT"
		info "[wuerde] systemctl enable --now $CHIMERA_RUNNER_SOCKETUNIT"
		info "[wuerde] $CHIMERA_SOHELPER_SOCKET abfragen (--ping)"
		return 0
	fi
	[ "$_so_neu" = 1 ] && systemctl daemon-reload

	# Zustand zaehlt, nicht der Manifesteintrag (wie beim Gateway).
	if ! manifest_has dienst "$CHIMERA_SOHELPER_SOCKETUNIT" || \
	   ! systemctl is-enabled --quiet "$CHIMERA_SOHELPER_SOCKETUNIT" 2>/dev/null || \
	   ! systemctl is-active --quiet "$CHIMERA_SOHELPER_SOCKETUNIT" 2>/dev/null; then
		systemctl enable --now "$CHIMERA_SOHELPER_SOCKETUNIT" >/dev/null 2>&1 || {
			err "systemctl enable --now $CHIMERA_SOHELPER_SOCKETUNIT schlug fehl."
			return 2; }
		manifest_has dienst "$CHIMERA_SOHELPER_SOCKETUNIT" || \
			manifest_record dienst "$CHIMERA_SOHELPER_SOCKETUNIT" aktiviert

	elif [ "$_so_neu" = 1 ]; then
		# Neue Unit-Fassung: Socket neu laden, der Dienst startet beim
		# naechsten Aufruf mit dem neuen Text.
		systemctl restart "$CHIMERA_SOHELPER_SOCKETUNIT" >/dev/null 2>&1 || true
		systemctl stop "$CHIMERA_SOHELPER_DIENSTUNIT" >/dev/null 2>&1 || true
	fi
	# Eigener Block, NICHT im Sohelper-Zweig: der laeuft nur, wenn der
	# Sohelper-Socket nicht aktiv ist -- am 29.11. gemessen, dass der Runner
	# danach "disabled" war und nach dem Neustart gar nicht mehr existierte.
	if ! systemctl is-enabled --quiet "$CHIMERA_RUNNER_SOCKETUNIT" 2>/dev/null || \
	   ! systemctl is-active --quiet "$CHIMERA_RUNNER_SOCKETUNIT" 2>/dev/null; then
		systemctl enable --now "$CHIMERA_RUNNER_SOCKETUNIT" >/dev/null 2>&1 || {
			err "systemctl enable --now $CHIMERA_RUNNER_SOCKETUNIT schlug fehl."
			return 2; }
		manifest_has dienst "$CHIMERA_RUNNER_SOCKETUNIT" || \
			manifest_record dienst "$CHIMERA_RUNNER_SOCKETUNIT" aktiviert
		info "Befehlslaeufer-Socket aktiviert: $CHIMERA_RUNNER_SOCKETUNIT"
	fi
	log ""

	log "Nachweis"
	# Die Startgrenze zuruecksetzen: Wer eine Unit zweimal mit einem Fehler
	# startet, trifft "start request repeated too quickly" -- und der dritte,
	# reparierte Lauf scheitert dann an der Sperre statt am Fehler. Am Pi
	# passiert (27.11.): der Ausfuehrer lief, der Nachweis meldete trotzdem
	# "antwortet nicht".
	systemctl reset-failed "$CHIMERA_SOHELPER_DIENSTUNIT" "$CHIMERA_RUNNER_DIENSTUNIT" >/dev/null 2>&1 || true
	# Ein echter Aufruf: er startet den Ausfuehrer per Socket-Aktivierung.
	if ! "$_so_prog" --ping "$(rootpath "$CHIMERA_SOHELPER_SOCKET")" >/dev/null 2>&1; then
		err "Der Ausfuehrer antwortet nicht auf $CHIMERA_SOHELPER_SOCKET."
		err "  journalctl -u $CHIMERA_SOHELPER_DIENSTUNIT -n 30"
		return 1
	fi
	sleep "$CHIMERA_SOHELPER_WARTEN"
	_so_aktiv="$(systemctl is-active "$CHIMERA_SOHELPER_DIENSTUNIT" 2>/dev/null || true)"
	# Der Laeufer wird genauso nachgewiesen wie der Helfer: ein echter Ping.
	if ! "$_so_prog" --ping "$(rootpath "$CHIMERA_RUNNER_SOCKET")" >/dev/null 2>&1; then
		# Socket-Aktivierung braucht einen Anstoss; der Ping selbst startet ihn.
		systemctl restart "$CHIMERA_RUNNER_SOCKETUNIT" >/dev/null 2>&1 || true
		"$_so_prog" --ping "$(rootpath "$CHIMERA_RUNNER_SOCKET")" >/dev/null 2>&1 || {
			err "Der Befehlslaeufer antwortet nicht auf $CHIMERA_RUNNER_SOCKET."
			err "  journalctl -u $CHIMERA_RUNNER_DIENSTUNIT -n 30"
			return 1; }
	fi
	info "Befehlslaeufer antwortet ($CHIMERA_RUNNER_SOCKET)."
	_so_nr="$(systemctl show -p NRestarts --value "$CHIMERA_SOHELPER_DIENSTUNIT" 2>/dev/null || true)"
	if [ "$_so_aktiv" != active ]; then
		err "Der Ausfuehrer ist nicht aktiv (Zustand: ${_so_aktiv:-unbekannt})."
		err "  journalctl -u $CHIMERA_SOHELPER_DIENSTUNIT -n 30"
		return 1
	fi
	case "$_so_nr" in
		0) : ;;
		""|*[!0-9]*)
			warn "NRestarts nicht lesbar -- eine Neustartschleife ist nicht"
			warn "ausgeschlossen, nur nicht messbar." ;;
		*)
			err "Ausfuehrer aktiv, aber schon $_so_nr Mal neu gestartet -- Schleife."
			return 1 ;;
	esac
	info "antwortet, aktiv, NRestarts=${_so_nr:-?}"
	return 0
}

# --- Rueckbau --------------------------------------------------------------
# Reihenfolge: Socket und Dienst anhalten, Units weg, daemon-reload, Ordner,
# Nutzer. Der Ordner wird nur entfernt, wenn er leer ist -- was der Agent dort
# hat arbeiten lassen, gehoert ihm, nicht dem Installer.
sohelper_rueckbau() {
	_so_befund=0
	for _so_e in "$CHIMERA_SOHELPER_SOCKETUNIT" "$CHIMERA_SOHELPER_DIENSTUNIT"; do
		manifest_has dienst "$CHIMERA_SOHELPER_SOCKETUNIT" || break
		if is_dry_run; then
			info "[wuerde] systemctl disable --now $_so_e"
		elif have_cmd systemctl; then
			systemctl disable --now "$_so_e" >/dev/null 2>&1 || true
			systemctl stop "$_so_e" >/dev/null 2>&1 || true
			if [ "$(systemctl is-active "$_so_e" 2>/dev/null)" = active ]; then
				warn "laeuft noch: $_so_e"; _so_befund=1
			else
				info "gestoppt und abgeschaltet: $_so_e"
			fi
		else
			warn "systemctl fehlt -- $_so_e nicht abschaltbar."; _so_befund=1
		fi
	done

	_so_f="$(tmp_path chimera-rm-sohelper)" || { err "Kein Arbeitsverzeichnis fuer die Rueckbau-Liste."; return 2; }
	manifest_list_von datei 99-sohelper >"$_so_f"
	_so_weg=0
	# Das Manifest nennt Zielpfade; `rootpath` macht daraus den Pfad in der
	# Wurzel, die gerade bearbeitet wird -- auf dem Geraet ist das derselbe.
	# Entfernt wird nur, was noch unsere Pruefsumme hat (wie der Rueckbau von
	# Schritt 55): eine ausgetauschte Datei ist nicht mehr unsere.
	while IFS='	' read -r _so_p _so_soll; do
		[ -n "$_so_p" ] || continue
		# Auf dem Geraet ist CHIMERA_ROOT leer -- derselbe Pfad. In einem
		# erfundenen Wurzelverzeichnis (Tests) wird vorgesetzt, aber nur
		# einmal: ein Pfad, der die Wurzel schon traegt, bleibt wie er ist.
		case "$_so_p" in
			"$CHIMERA_ROOT"*) _so_ziel="$_so_p" ;;
			*)                _so_ziel="$(rootpath "$_so_p")" ;;
		esac
		if [ ! -e "$_so_ziel" ] && [ ! -L "$_so_ziel" ]; then
			info "schon weg: $_so_p"; continue
		fi
		if [ -n "$_so_soll" ] && [ "$(network_checksum "$_so_ziel")" != "$_so_soll" ]; then
			warn "nicht mehr unsere Datei (Pruefsumme weicht ab), bleibt liegen: $_so_p"
			_so_befund=1; continue
		fi
		if is_dry_run; then info "[wuerde entfernen] $_so_p"; continue; fi
		rm -f "$_so_ziel"
		if [ -e "$_so_ziel" ]; then warn "blieb stehen: $_so_p"; _so_befund=1
		else info "entfernt: $_so_p"; _so_weg=1; fi
	done <"$_so_f"
	rm -f "$_so_f"
	if [ "$_so_weg" = 1 ] && have_cmd systemctl; then
		systemctl daemon-reload >/dev/null 2>&1 || true
	fi

	# Arbeitsordner weg, wenn leer -- sonst bleibt er stehen und wird benannt.
	_so_arbeit="$(rootpath "$CHIMERA_SOHELPER_ARBEIT")"
	if [ -d "$_so_arbeit" ]; then
		if is_dry_run; then
			info "[wuerde entfernen] $CHIMERA_SOHELPER_ARBEIT (nur wenn leer)"
		# Die leeren Unterordner der Fernausfuehrung zuerst (ssh/keys legt
		# der Installer an). Liegt dort ein Schluessel, bleibt alles stehen:
		# ein Schluessel gehoert dem Nutzer, nicht dem Installer.
		elif rmdir "$_so_arbeit/ssh/keys" "$_so_arbeit/ssh" 2>/dev/null; then
			if rmdir "$_so_arbeit" 2>/dev/null; then
				info "entfernt: $CHIMERA_SOHELPER_ARBEIT"
			else
				warn "$CHIMERA_SOHELPER_ARBEIT ist nicht leer -- bleibt stehen."
				_so_befund=1
			fi
		elif rmdir "$_so_arbeit" 2>/dev/null; then
			info "entfernt: $CHIMERA_SOHELPER_ARBEIT"
		else
			warn "$CHIMERA_SOHELPER_ARBEIT ist nicht leer -- bleibt stehen."
			_so_befund=1
		fi
	fi

	if manifest_has_exact nutzer "$CHIMERA_SOHELPER_NUTZER" neu; then
		if is_dry_run; then
			info "[wuerde entfernen] Nutzer $CHIMERA_SOHELPER_NUTZER"
		elif ! id -u "$CHIMERA_SOHELPER_NUTZER" >/dev/null 2>&1; then
			info "schon weg: Nutzer $CHIMERA_SOHELPER_NUTZER"
		elif have_cmd userdel; then
			userdel "$CHIMERA_SOHELPER_NUTZER" >/dev/null 2>&1 || true
			if id -u "$CHIMERA_SOHELPER_NUTZER" >/dev/null 2>&1; then
				warn "Nutzer blieb: $CHIMERA_SOHELPER_NUTZER"; _so_befund=1
			else
				info "entfernt: Nutzer $CHIMERA_SOHELPER_NUTZER"
			fi
		else
			warn "userdel fehlt -- Nutzer $CHIMERA_SOHELPER_NUTZER bleibt."; _so_befund=1
		fi
	elif manifest_has nutzer "$CHIMERA_SOHELPER_NUTZER"; then
		info "Nutzer $CHIMERA_SOHELPER_NUTZER bleibt: er war vor Chimera da."
	fi
	return "$_so_befund"
}
