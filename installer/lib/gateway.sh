#!/bin/sh
# Chimera installer -- Gateway: Nutzer chimera-gateway, Socket- und Dienst-Unit.
#
# DESIGN Regel 5n. Das Gateway ist der einzige Prozess mit Netzzugang, der
# Agent-Dienst (chimera.service) spricht nur ueber /run/chimera/gateway.sock mit
# ihm. Die Logik steht hier (pruefbar mit Attrappen, wie lib/service.sh);
# der Schritt 99 ruft nur auf.
#
# Grundsaetze:
#   * Eigener Systemnutzer `chimera-gateway`, ohne Home und ohne Anmeldung.
#   * Socket-Aktivierung: systemd haelt /run/chimera/gateway.sock (Besitzer
#     chimera-gateway, Gruppe chimera, Modus 660) und startet das Gateway beim
#     ersten Aufruf. Der Dienst haengt NICHT per Requires= am Gateway
#     (Regel 5n: ein abstuerzendes Gateway nimmt das Gesicht nicht mit).
#   * MemoryMax=10M (Regel 5n/10q), gemessen am Geraet, nicht angenommen.
#   * Exitcode 2 des Programms heisst "Konfiguration falsch" -- ein Neustart
#     hilft nicht (RestartPreventExitStatus=2, Regel 10p).
#   * Nachweis am Ergebnis: ein echter Aufruf des Sockets (`--ping`), dann
#     is-active UND NRestarts=0 -- nicht der Exitcode von systemctl.
#   * NICHT in diesem Schritt: IPAddressDeny=any fuer chimera.service. Der
#     Python-Dienst haelt bis Phase 4d Schritt 3 noch selbst die Anbieter;
#     die Sperre jetzt zoege ihm den Ollama-Server weg.

: "${CHIMERA_GATEWAY_NUTZER:=chimera-gateway}"
: "${CHIMERA_GATEWAY_SOCKETUNIT:=chimera-gateway.socket}"
: "${CHIMERA_GATEWAY_DIENSTUNIT:=chimera-gateway.service}"
: "${CHIMERA_GATEWAY_SOCKET:=/run/chimera/gateway.sock}"
: "${CHIMERA_SITZUNG_SOCKETUNIT:=chimera-sitzung.socket}"
: "${CHIMERA_SITZUNG_SOCKET:=/run/chimera/sitzung.sock}"
: "${CHIMERA_GATEWAY_SPEICHER:=10M}"
: "${CHIMERA_GATEWAY_WARTEN:=5}"
# Die ACP-Tuer (Regel 5j, ACP): eigener Socket wie der des Gateways.
: "${CHIMERA_ACP_SOCKETUNIT:=chimera-acp.socket}"
: "${CHIMERA_ACP_DIENSTUNIT:=chimera-acp.service}"
: "${CHIMERA_ACP_SOCKET:=/run/chimera/acp.sock}"

# Der Sitzungs-Socket (Regel 5s): der eine Weg in die Hauptsitzung. Er gehoert
# dem AGENT-Dienst (der bedient ihn), das Gateway ist Mitglied der Gruppe
# und der einzige Client. systemd haelt ihn und reicht ihn an chimera.service
# weiter (LISTEN_FDS), er ueberlebt also einen Neustart des Dienstes.
gateway_sitzung_socket_text() {
	cat <<EOF
# Von chimera-install angelegt (Schritt 99). Regel 5s.
[Unit]
Description=Chimera -- Sitzungs-Socket, der eine Weg in die Hauptsitzung (Regel 5s)

[Socket]
ListenStream=$CHIMERA_SITZUNG_SOCKET
Service=$CHIMERA_DIENST
SocketUser=$CHIMERA_DIENSTNUTZER
SocketGroup=$CHIMERA_GATEWAY_NUTZER
SocketMode=0660
DirectoryMode=0755
RemoveOnStop=yes
Backlog=16

[Install]
WantedBy=sockets.target
EOF
}

gateway_programm() { printf '%s\n' "$CHIMERA_OPT/bin/chimera-gateway"; }

gateway_socket_text() {
	cat <<EOF
# Von chimera-install angelegt (Schritt 99). Der Socket gehoert systemd:
# Er steht schon da, wenn das Gateway noch nicht (oder nicht mehr) laeuft,
# und der Aufrufer wartet, statt "abgelehnt" zu bekommen.
[Unit]
Description=Chimera -- Socket des Gateways (Regel 5n)

[Socket]
ListenStream=$CHIMERA_GATEWAY_SOCKET
SocketUser=$CHIMERA_GATEWAY_NUTZER
SocketGroup=$CHIMERA_DIENSTNUTZER
SocketMode=0660
DirectoryMode=0755
# Beim Stoppen verschwindet die Datei, sonst bliebe ein toter Socket liegen.
RemoveOnStop=yes
# Hoechstens so viele wartende Verbindungen; mehr bedient das Gateway nicht.
Backlog=16

[Install]
WantedBy=sockets.target
EOF
}

gateway_acp_socket_text() {
	cat <<EOF
# Von chimera-install angelegt (Schritt 99). Die ACP-Tuer (Regel 5j, ACP):
# Socket-Aktivierung wie beim Gateway. Ohne Positivliste (CHIMERA_ACP_ERLAUBT
# in der .env) bleibt die Tuer zu -- der Dienst beendet sich dann benannt.
[Unit]
Description=Chimera -- ACP-Tuer am Unix-Socket (Regel 5j)

[Socket]
ListenStream=$CHIMERA_ACP_SOCKET
SocketUser=$CHIMERA_GATEWAY_NUTZER
SocketGroup=$CHIMERA_DIENSTNUTZER
SocketMode=0660
DirectoryMode=0755
RemoveOnStop=yes
Backlog=16

[Install]
WantedBy=sockets.target
EOF
}

gateway_acp_dienst_text() {
	cat <<EOF
# Von chimera-install angelegt (Schritt 99). Aenderungen gehen beim
# naechsten Installerlauf verloren -- eigene Werte in ein Drop-in:
#   systemctl edit $CHIMERA_ACP_DIENSTUNIT
[Unit]
Description=Chimera -- ACP-Tuer (Start per Socket-Aktivierung, Regel 5j)
Requires=$CHIMERA_ACP_SOCKETUNIT
After=$CHIMERA_ACP_SOCKETUNIT network-online.target
Wants=network-online.target
StartLimitIntervalSec=300
StartLimitBurst=5

[Service]
Type=simple
User=$CHIMERA_GATEWAY_NUTZER
Group=$CHIMERA_GATEWAY_NUTZER
# Dieselbe Gruppe wie am Gateway: der Sitzungs-Socket gehoert chimera:chimera-gateway.
SupplementaryGroups=$CHIMERA_DIENSTNUTZER
EnvironmentFile=-$CHIMERA_CONFIG/.env
Environment=CHIMERA_SITZUNG_SOCKET=$CHIMERA_SITZUNG_SOCKET
ExecStart=$(gateway_programm) --acp-socket
Restart=on-failure
RestartSec=5
# Exitcode 1 = Tuer zu (CHIMERA_ACP_ERLAUBT fehlt), 2 = Konfiguration falsch:
# beide sind kein Neustartgrund (Regel 5j, 10p).
RestartPreventExitStatus=1 2
MemoryMax=$CHIMERA_GATEWAY_SPEICHER
NoNewPrivileges=yes
ProtectSystem=strict
ProtectHome=tmpfs
PrivateTmp=yes
PrivateDevices=yes
ProtectKernelTunables=yes
ProtectControlGroups=yes
RestrictSUIDSGID=yes
EOF
}

gateway_dienst_text() {
	cat <<EOF
# Von chimera-install angelegt (Schritt 99). Aenderungen gehen beim
# naechsten Installerlauf verloren -- eigene Werte in ein Drop-in:
#   systemctl edit $CHIMERA_GATEWAY_DIENSTUNIT
[Unit]
Description=Chimera -- Gateway, der einzige Weg nach draussen (Regel 5n)
Requires=$CHIMERA_GATEWAY_SOCKETUNIT
After=$CHIMERA_GATEWAY_SOCKETUNIT network-online.target
Wants=network-online.target
# Regel 10p, Punkt 4: hoechstens 5 Starts in 300 s, dann bleibt es aus.
StartLimitIntervalSec=300
StartLimitBurst=5

[Service]
Type=simple
User=$CHIMERA_GATEWAY_NUTZER
Group=$CHIMERA_GATEWAY_NUTZER
# Der Ausfuehrer-Socket gehoert chimera-sohelper:chimera (0660). Ohne diese
# Gruppe kommt das Gateway nicht an ihn -- am Geraet aufgefallen (13.11.),
# als op: ssh zum ersten Mal lief: "Permission denied". Dieselbe Gruppe, ueber
# die der Ausfuehrer den Gateway-Socket erreicht, nur in die andere Richtung.
SupplementaryGroups=$CHIMERA_DIENSTNUTZER
# Die .env liest systemd als root; der Prozess bekommt nur die Werte.
# So braucht chimera-gateway kein Leserecht auf die Datei (Regel 5l).
EnvironmentFile=-$CHIMERA_CONFIG/.env
# Der eine Weg in die Hauptsitzung (Regel 5s). Die Telegram-Tuer im Gateway
# spricht ueber diesen Socket; er gehoert dem Agent-Dienst, die Gruppe des
# Sockets ist die des Gateways (SocketGroup in chimera-sitzung.socket).
Environment=CHIMERA_SITZUNG_SOCKET=$CHIMERA_SITZUNG_SOCKET
ExecStart=$(gateway_programm) --dienst
Restart=on-failure
RestartSec=5
RestartPreventExitStatus=2
# Regel 5n/10q: Obergrenze fuer den Prozess, vom Kernel durchgesetzt.
MemoryMax=$CHIMERA_GATEWAY_SPEICHER
NoNewPrivileges=yes
ProtectSystem=strict
# /home bleibt unsichtbar; nur der Arbeitsbaum fuer git wird hereingehaengt
# (gemessen 27.11. beim Ausfuehrer: mit ProtectHome=yes kommt der Bind nicht an).
ProtectHome=tmpfs
# Das fuehrende "-" ist Pflicht: fehlt der Ordner (vor dem ersten Klon),
# scheitert sonst der GANZE Dienst am Namespace (status=226/NAMESPACE) --
# am Pi passiert, 28.11. 04:44.
BindPaths=-$CHIMERA_DATA/arbeit/repo
PrivateTmp=yes
PrivateDevices=yes
ProtectKernelTunables=yes
ProtectControlGroups=yes
RestrictSUIDSGID=yes
# Regel 5t: schreiben darf das Gateway nur in die Ablagen, nie in
# config/ oder state/ als Ganzes. Das "-" vor dem Pfad: fehlt ein Ordner,
# startet die Unit trotzdem (der Installer legt sie vorher an).
ReadWritePaths=-$CHIMERA_CONFIG/anbieter -$CHIMERA_CONFIG/geheim -$CHIMERA_CONFIG/wahl \
	-$CHIMERA_CONFIG/freigaben -$CHIMERA_CONFIG/ssh -$CHIMERA_STATE/katalog -$CHIMERA_STATE/log \
	-$CHIMERA_STATE/quota -$CHIMERA_STATE/web -$CHIMERA_STATE/verbrauch \
	-$CHIMERA_DATA/arbeit/repo
# Der Arbeitsbaum fuer git liegt im Arbeitsordner des Agenten (DESIGN, Regel
# "GitHub"): git laeuft hier, weil nur das Gateway Netz hat. Der Ordner gehoert
# dem Agenten (770 chimera:chimera) -- das Gateway kommt ueber seine
# Zusatzgruppe hinein, nicht ueber root. Existiert er noch nicht (erster
# Klon), ist das fuehrende "-" noetig, sonst startet die Unit nicht.
EOF
}

# Die Ablagen aus Regel 5t. config/ und state/ selbst bekommen nur ein
# Durchgangsrecht (x), kein Lese- oder Schreibrecht: chimera-gateway erreicht
# seine Unterordner, listen darf er dort nichts (die .env bleibt 640).
# Seit 12.11. dabei: config/freigaben (Freigabe je Werkzeug auf Zeit),
# config/ssh (Host-Tabelle der Fernausfuehrung) und state/log (das Protokoll
# der Freigaben) -- ohne sie meldet der Dienst am Geraet
# "Read-only file system" und die Freigabe bleibt eine Anzeige ohne Wirkung.
# rc 0 ok, 2 nicht anlegbar.
gateway_ablagen() {
	for _ga_d in "$CHIMERA_CONFIG/anbieter" "$CHIMERA_CONFIG/geheim" "$CHIMERA_CONFIG/wahl" "$CHIMERA_CONFIG/freigaben" "$CHIMERA_CONFIG/ssh" "$CHIMERA_STATE/katalog" "$CHIMERA_STATE/log" "$CHIMERA_STATE/quota" "$CHIMERA_STATE/web" "$CHIMERA_STATE/verbrauch"; do
		if is_dry_run; then info "[wuerde anlegen] $_ga_d"; continue; fi
		_ga_p="$(rootpath "$_ga_d")"
		mkdir -p "$_ga_p" || { err "nicht anlegbar: $_ga_d"; return 2; }
		chown "$CHIMERA_GATEWAY_NUTZER:$CHIMERA_GATEWAY_NUTZER" "$_ga_p" 2>/dev/null || true
		chmod 700 "$_ga_p"
		manifest_has verzeich "$_ga_d" || manifest_record verzeich "$_ga_d" ""
		info "Ablage: $_ga_d (700 $CHIMERA_GATEWAY_NUTZER)"
	done
	if ! is_dry_run; then
		# config/: Agent liest dort die .env (root:chimera 750); fuer das
		# Gateway kommt nur das Durchgangsrecht dazu. state/ bleibt dem
		# Agent verschlossen (Regel 10r): 710 root:chimera-gateway, nur das
		# Gateway darf hindurch, ein Agent kommt nicht einmal ans Manifest.
		# Die .env gehoert dem Gateway (Regel 5l): Der Agent-Dienst liest sie
		# nicht mehr, er hat seine eigene dienst.env (Schritt 98).
		_ga_env="$(rootpath "$CHIMERA_CONFIG")/.env"
		if [ -f "$_ga_env" ]; then
			chown "root:$CHIMERA_GATEWAY_NUTZER" "$_ga_env" 2>/dev/null
			chmod 640 "$_ga_env"
			if [ "$(stat -c '%G %a' "$_ga_env" 2>/dev/null)" != "$CHIMERA_GATEWAY_NUTZER 640" ]; then
				warn "Rechte der .env nicht gesetzt (ist: $(stat -c '%G %a' "$_ga_env" 2>/dev/null))"
			fi
		fi
		chmod 751 "$(rootpath "$CHIMERA_CONFIG")" 2>/dev/null || true
		chown "root:$CHIMERA_GATEWAY_NUTZER" "$(rootpath "$CHIMERA_STATE")" 2>/dev/null || true
		chmod 710 "$(rootpath "$CHIMERA_STATE")" 2>/dev/null || true
		info "Durchgang: $CHIMERA_CONFIG 751; $CHIMERA_STATE 710 root:$CHIMERA_GATEWAY_NUTZER"
	fi
	return 0
}

# --- Umzug von "chimera-tor" auf "chimera-gateway" (30.11.2026) ----------
#
# Der Dienst hiess seit jeher `chimera-tor` ("Tor" = Zugang zur Welt, DESIGN
# Regel 5n). smilez hat ihn am 30.11. umbenannt, weil "tor" im Betrieb wie das
# Anonymisierungsnetz klingt und nicht wie das, was der Prozess tut.
#
# **Der Umzug ist umkehrbar und zerstoert nichts:**
#   - Nutzer und Gruppe bleiben ANGELEGT (der alte wird nicht geloescht).
#   - Die alten Einheiten werden nur angehalten und abgemeldet; ihre Dateien
#     bleiben liegen. Rueckweg: `systemctl start chimera-tor.socket
#     chimera-tor.service` -- und die Dateien gehoeren zurueck (siehe unten).
#   - Besitz wird mit `chown --from=` umgehaengt, also genau so zurueck.
#
# Warum ueberhaupt umhaengen: Der Gateway-Nutzer besitzt die Ablagen
# (config/geheim, state/...). Laeuft der Dienst unter dem neuen Namen, muessen
# die Dateien ihm gehoeren -- sonst startet er und kann nichts lesen.
GATEWAY_ALT_NUTZER="chimera-tor"

gateway_umzug_von_tor() {
	[ "$CHIMERA_GATEWAY_NUTZER" = "$GATEWAY_ALT_NUTZER" ] && return 0     # schon neu
	id -u "$GATEWAY_ALT_NUTZER" >/dev/null 2>&1 || return 0               # nichts umzuziehen
	if id -u "$CHIMERA_GATEWAY_NUTZER" >/dev/null 2>&1 && \
	   [ "$(stat -c %u "$(rootpath "$CHIMERA_CONFIG")/geheim" 2>/dev/null)" = \
	     "$(id -u "$CHIMERA_GATEWAY_NUTZER")" ]; then
		return 0                                                          # schon umgezogen
	fi

	if is_dry_run; then
		info "[wuerde] Nutzer/Dienst von $GATEWAY_ALT_NUTZER auf $CHIMERA_GATEWAY_NUTZER umziehen"
		info "[wuerde] Besitz von config/ und state/ umhaengen (chown --from)"
		info "[wuerde] chimera-tor.service/.socket anhalten und abmelden (Dateien bleiben)"
		return 0
	fi

	log "Umzug $GATEWAY_ALT_NUTZER -> $CHIMERA_GATEWAY_NUTZER"
	# 1. Alten Dienst anhalten, BEVOR die Dateien umgehaengt werden: ein
	#    laufender Prozess mit falschen Rechten protokolliert sonst Fehler.
	for _u in chimera-tor.service chimera-tor.socket; do
		systemctl stop "$_u" >/dev/null 2>&1 || true
		systemctl disable "$_u" >/dev/null 2>&1 || true
	done
	info "chimera-tor.service/.socket angehalten und abgemeldet (Dateien bleiben als Rueckweg)."

	# 2. Besitz umhaengen -- nur die Baeume, die dem Dienst gehoeren.
	_um_n=0
	for _um_p in "$CHIMERA_CONFIG" "$CHIMERA_STATE" "$CHIMERA_LOGS_PRODUCTIVE" \
	              "$CHIMERA_HOME_DIR/data" "$CHIMERA_SOURCE/../sohelper"; do
		_um_r="$(rootpath "$_um_p")"
		[ -d "$_um_r" ] || continue
		_um_c="$(find "$_um_r" \( -user "$GATEWAY_ALT_NUTZER" -o -group "$GATEWAY_ALT_NUTZER" \) -print 2>/dev/null | wc -l)"
		[ "${_um_c:-0}" -gt 0 ] || continue
		chown -R --from="$GATEWAY_ALT_NUTZER:$GATEWAY_ALT_NUTZER" \
		      "$CHIMERA_GATEWAY_NUTZER:$CHIMERA_GATEWAY_NUTZER" "$_um_r" 2>/dev/null || true
		_um_n=$((_um_n + _um_c))
	done
	info "Besitz umgehaengt: $_um_n Pfad(e) gehoerten $GATEWAY_ALT_NUTZER."
	manifest_record nutzer "$GATEWAY_ALT_NUTZER" "umgezogen_nach:$CHIMERA_GATEWAY_NUTZER" 2>/dev/null || true
	return 0
}

# Systemnutzer sicherstellen. rc 0 ok, 2 nicht anlegbar.
gateway_nutzer() {
	_gn_u="$CHIMERA_GATEWAY_NUTZER"
	if id -u "$_gn_u" >/dev/null 2>&1; then
		manifest_has nutzer "$_gn_u" || manifest_record nutzer "$_gn_u" vorher_da
		info "Gateway-Nutzer vorhanden: $_gn_u"
		return 0
	fi
	if is_dry_run; then
		info "[wuerde anlegen] Systemnutzer $_gn_u (ohne Home, ohne Anmeldung)"
		return 0
	fi
	have_cmd useradd || { err "useradd fehlt -- $_gn_u nicht anlegbar."; return 2; }
	_gn_shell=/usr/sbin/nologin
	[ -x "$(rootpath "$_gn_shell")" ] || _gn_shell=/bin/false
	useradd --system --user-group --no-create-home --shell "$_gn_shell" "$_gn_u" \
		>/dev/null 2>&1 || true
	# Am Ergebnis pruefen, nicht am Exitcode.
	if ! id -u "$_gn_u" >/dev/null 2>&1; then
		err "Gateway-Nutzer $_gn_u nicht angelegt (useradd)."
		return 2
	fi
	manifest_record nutzer "$_gn_u" neu
	info "Gateway-Nutzer angelegt: $_gn_u"
	return 0
}

# Web-Passwort (Regel 5m, 5j): Der Installer fragt nicht, er liest
# CHIMERA_WEB_PASSWORT aus der Umgebung des Laufs, hasht es mit dem Binary
# (Eingabe nur ueber stdin, nie als Argument) und traegt NUR den Hash in die
# .env ein. Ein vorhandener Hash wird nie ueberschrieben. Ohne Passwort bleibt
# die Oberflaeche zu -- das ist gewollt, kein Fehler.
# rc 0 nichts zu tun oder eingetragen (CHIMERA_WEB_NEU=1 bei neu), 2 Abbruch.
gateway_web_passwort() {
	CHIMERA_WEB_NEU=0
	_wp_env="$(rootpath "$CHIMERA_CONFIG")/.env"
	_wp_prog="$(rootpath "$(gateway_programm)")"
	if is_dry_run; then
		[ -n "${CHIMERA_WEB_PASSWORT:-}" ] && info "[wuerde] Web-Passwort hashen und in die .env eintragen"
		return 0
	fi
	[ -f "$_wp_env" ] || { info "Web-Oberflaeche: keine .env -- uebersprungen."; return 0; }
	if grep -Eq '^CHIMERA_WEB_PASSWORT_HASH=.+' "$_wp_env"; then
		info "Web-Oberflaeche: Passwort-Hash vorhanden (bleibt unangetastet)."
		return 0
	fi
	if [ -z "${CHIMERA_WEB_PASSWORT:-}" ]; then
		info "Web-Oberflaeche bleibt zu (kein Passwort). Einschalten:"
		info "  echo 'MeinPasswort' | $(gateway_programm) --passwort-hash"
		info "  und den Hash als CHIMERA_WEB_PASSWORT_HASH in $CHIMERA_CONFIG/.env eintragen."
		return 0
	fi
	_wp_hash="$(printf '%s\n' "$CHIMERA_WEB_PASSWORT" | "$_wp_prog" --passwort-hash 2>/dev/null)" || _wp_hash=""
	# Ergebnis pruefen, nicht den Exitcode: leer oder falsche Form = Abbruch.
	case "$_wp_hash" in
		pbkdf2-sha256\$*\$*\$*) : ;;
		*) err "Web-Passwort: kein Hash erhalten (mindestens 8 Zeichen?)."; return 2 ;;
	esac
	_wp_tmp="$_wp_env.neu"
	if grep -q '^CHIMERA_WEB_PASSWORT_HASH=' "$_wp_env"; then
		HASH="$_wp_hash" awk '/^CHIMERA_WEB_PASSWORT_HASH=/ { print "CHIMERA_WEB_PASSWORT_HASH=" ENVIRON["HASH"]; next } { print }' "$_wp_env" >"$_wp_tmp" || { rm -f "$_wp_tmp"; return 2; }
	else
		{ cat "$_wp_env"; printf 'CHIMERA_WEB_PASSWORT_HASH=%s\n' "$_wp_hash"; } >"$_wp_tmp" || { rm -f "$_wp_tmp"; return 2; }
	fi
	chmod --reference="$_wp_env" "$_wp_tmp" 2>/dev/null || chmod 640 "$_wp_tmp"
	chown --reference="$_wp_env" "$_wp_tmp" 2>/dev/null || true
	if ! grep -qxF "CHIMERA_WEB_PASSWORT_HASH=$_wp_hash" "$_wp_tmp"; then
		rm -f "$_wp_tmp"; err "Web-Passwort: Eintrag nicht geschrieben."; return 2
	fi
	mv "$_wp_tmp" "$_wp_env" || { rm -f "$_wp_tmp"; return 2; }
	CHIMERA_WEB_NEU=1
	info "Web-Oberflaeche: Passwort-Hash eingetragen (Port ${CHIMERA_WEB_PORT:-8080})."
	return 0
}

# Der ganze Ablauf. rc 0 Gateway antwortet nachweislich, 1 Befund, 2 Abbruch.
# Das Skript, mit dem ein neues Web-Passwort gesetzt wird (14.11.2026).
#
# Anlass war kein Wunsch, sondern ein Loch: Der Installer setzt den Hash
# **einmal** aus CHIMERA_WEB_PASSWORT und ruehrt ihn danach nicht mehr an.
# Wer das Passwort nicht mehr weiss -- oder nie eines gesetzt hat, weil es
# eine fruehere Sitzung tat --, kommt sonst gar nicht hinein: der Hash ist
# nicht rueckrechenbar. Das Skript liest ohne Echo, schreibt atomar und
# startet das Gateway neu.
# Wo das Skript im Quellbaum liegt. Zwei Orte, weil der Installer sowohl aus
# /opt/chimera/productive/code als auch aus einem entpackten Startbaum laeuft;
# neben dem aufrufenden Schritt liegt es in beiden Faellen.
gateway_web_quelle() {
	for _gq in "$CHIMERA_CODE/installer/bin/web-passwort" \
	           "$(dirname "$0")/../bin/web-passwort"; do
		[ -f "$_gq" ] && { printf '%s' "$_gq"; return 0; }
	done
	return 1
}

gateway_web_hilfe() {
	_wh_quelle="$(gateway_web_quelle)" || _wh_quelle=""
	_wh_ziel="$(rootpath "$CHIMERA_OPT/bin/web-passwort")"
	if is_dry_run; then
		info "[wuerde] $CHIMERA_OPT/bin/web-passwort ablegen"
		return 0
	fi
	[ -n "$_wh_quelle" ] || { err "web-passwort fehlt im Quellbaum."; return 2; }
	mkdir -p "$(dirname "$_wh_ziel")" || { err "bin/ nicht anlegbar."; return 2; }
	install -m 0755 "$_wh_quelle" "$_wh_ziel" || { err "web-passwort nicht ablegbar."; return 2; }
	# Ergebnis pruefen, nicht den Exitcode.
	[ -x "$_wh_ziel" ] || { err "web-passwort nicht ausfuehrbar abgelegt."; return 2; }
	manifest_has datei "$CHIMERA_OPT/bin/web-passwort" || \
		manifest_record datei "$CHIMERA_OPT/bin/web-passwort" "$(sha256sum "$_wh_ziel" | cut -d' ' -f1)"
	info "Web-Passwort neu setzen: sudo $CHIMERA_OPT/bin/web-passwort"
	return 0
}

#: Die Module der Web-Oberflaeche liegen im Repo unter diesem Pfad und
#: werden **kopiert**, nicht eingepflegt (smilez, 09.12.2026: *"er muss einfach
#: den Modulordner aus dem repo kopieren, dann muessen wir den Inhalt nicht
#: jedes Mal im Installer einpflegen, sondern nur im repo in den modules Ordner
#: schieben"*).
#:
#: Vorher steckten die Module als `include_str!` **im Binary**: eine Aenderung
#: an `chat.js` verlangte einen Rust-Build. Jetzt legt der Installer sie ab --
#: idempotent (nur was sich aendert wird kopiert), mit Pruefsumme im Manifest
#: und damit rueckbaubar.
gateway_module_quelle() {
	# Unter CHIMERA_ROOT pruefen (Tests und fremde Wurzeln): CHIMERA_CODE ist
	# ein ZIELPFAD ohne Wurzel, genau wie CHIMERA_OPT.
	_gm_wurzel="$(rootpath "$CHIMERA_CODE")"
	_gm_rel="rust/crates/gateway/web/module"
	if [ -d "$_gm_wurzel/$_gm_rel" ]; then
		printf '%s' "$_gm_wurzel/$_gm_rel"
		return 0
	fi
	return 1
}

gateway_module() {
	_gm_quelle="$(gateway_module_quelle)" || {
		warn "Web-Module nicht im Quellbaum ($CHIMERA_CODE) -- uebersprungen."
		return 0
	}
	_gm_ziel="$(rootpath "$CHIMERA_OPT/web/module")"
	if is_dry_run; then
		info "[wuerde] Web-Module aus $_gm_quelle nach $CHIMERA_OPT/web/module legen"
		return 0
	fi
	mkdir -p "$_gm_ziel" || { err "web/module nicht anlegbar."; return 2; }
	# Die gemeinsame Gestaltung (SSOT) liegt NEBEN den Modulen, nicht in
	# ihnen: /opt/chimera/web/basis.css. Sie wird genauso geprueft und im
	# Manifest vermerkt wie jede Moduldatei.
	_gm_basis="$(dirname "$_gm_quelle")/basis.css"
	if [ -f "$_gm_basis" ]; then
		_gm_bz="$(dirname "$_gm_ziel")/basis.css"
		_gm_bsoll="$(sha256sum "$_gm_basis" | cut -d' ' -f1)"
		if ! { [ -f "$_gm_bz" ] && [ "$(sha256sum "$_gm_bz" | cut -d' ' -f1)" = "$_gm_bsoll" ]; }; then
			cp -f "$_gm_basis" "$_gm_bz" || { err "basis.css nicht kopiert."; return 2; }
			chmod 0644 "$_gm_bz" 2>/dev/null || true
			[ "$(sha256sum "$_gm_bz" | cut -d' ' -f1)" = "$_gm_bsoll" ] || {
				err "basis.css nach dem Kopieren falsch."; return 2; }
			manifest_record datei "$CHIMERA_OPT/web/basis.css" "$_gm_bsoll"
			info "Gestaltung: basis.css gelegt"
		fi
	fi
	_gm_n=0
	_gm_gleich=0
	for _gm_verz in "$_gm_quelle"/*; do
		[ -d "$_gm_verz" ] || continue
		_gm_name="$(basename "$_gm_verz")"
		mkdir -p "$_gm_ziel/$_gm_name"
		for _gm_f in "$_gm_verz"/*; do
			[ -f "$_gm_f" ] || continue
			_gm_bn="$(basename "$_gm_f")"
			_gm_p="$_gm_ziel/$_gm_name/$_gm_bn"
			_gm_soll="$(sha256sum "$_gm_f" | cut -d' ' -f1)"
			if [ -f "$_gm_p" ] && [ "$(sha256sum "$_gm_p" | cut -d' ' -f1)" = "$_gm_soll" ]; then
				_gm_gleich=$((_gm_gleich + 1))
				continue
			fi
			cp -f "$_gm_f" "$_gm_p" || { err "$_gm_name/$_gm_bn nicht kopiert."; return 2; }
			chmod 0644 "$_gm_p" 2>/dev/null || true
			# Ergebnis pruefen, nicht den Exitcode: die Kopie muss stimmen.
			[ "$(sha256sum "$_gm_p" | cut -d' ' -f1)" = "$_gm_soll" ] || {
				err "$_gm_name/$_gm_bn nach dem Kopieren falsch."; return 2; }
			manifest_record datei "$CHIMERA_OPT/web/module/$_gm_name/$_gm_bn" "$_gm_soll"
			_gm_n=$((_gm_n + 1))
		done
	done
	if [ "$_gm_n" -eq 0 ]; then
		info "Web-Module: unveraendert ($_gm_gleich Dateien)"
	else
		info "Web-Module: $_gm_n Datei(en) gelegt, $_gm_gleich unveraendert"
	fi
	return 0
}

gateway_einrichten() {
	_ge_prog="$(rootpath "$(gateway_programm)")"
	_ge_dir="$(dirname "$(service_unit_pfad)")"

	have_cmd systemctl || { err "systemctl fehlt -- kein systemd, kein Gateway."; return 2; }
	if ! is_dry_run && [ ! -x "$_ge_prog" ]; then
		warn "$(gateway_programm) fehlt -- Schritt 55 hat kein Binary abgelegt."
		warn "Das Gateway wird nicht eingerichtet; der Dienst laeuft ohne."
		return 1
	fi
	# Der Socket gehoert der Gruppe des Agent-Dienstes -- die muss es geben.
	if ! is_dry_run && ! getent group "$CHIMERA_DIENSTNUTZER" >/dev/null 2>&1; then
		err "Gruppe $CHIMERA_DIENSTNUTZER fehlt -- Schritt 98 zuerst."
		return 2
	fi

	log "Gateway-Nutzer"
	gateway_nutzer || return 2
	gateway_umzug_von_tor || return 2
	log ""

	log "Ablagen (Regel 5t)"
	gateway_ablagen || return 2
	log ""

	log "Web-Oberflaeche"
	gateway_web_passwort || return 2
	log ""

	log "Web-Passwort aendern"
	gateway_web_hilfe || return 2
	log ""

	log "Web-Module"
	gateway_module || return 2
	log ""

	log "Units"
	_sd_neu=0
	service_datei "$_ge_dir/$CHIMERA_GATEWAY_SOCKETUNIT" "$(gateway_socket_text)" || return 2
	service_datei "$_ge_dir/$CHIMERA_GATEWAY_DIENSTUNIT" "$(gateway_dienst_text)" || return 2
	service_datei "$_ge_dir/$CHIMERA_SITZUNG_SOCKETUNIT" "$(gateway_sitzung_socket_text)" || return 2
	service_datei "$_ge_dir/$CHIMERA_ACP_SOCKETUNIT" "$(gateway_acp_socket_text)" || return 2
	service_datei "$_ge_dir/$CHIMERA_ACP_DIENSTUNIT" "$(gateway_acp_dienst_text)" || return 2
	_ge_neu=$_sd_neu

	if is_dry_run; then
		info "[wuerde] systemctl daemon-reload"
		info "[wuerde] systemctl enable --now $CHIMERA_GATEWAY_SOCKETUNIT"
		info "[wuerde] systemctl enable --now $CHIMERA_SITZUNG_SOCKETUNIT"
		info "[wuerde] systemctl enable --now $CHIMERA_ACP_SOCKETUNIT"
		return 0
	fi
	[ "$_ge_neu" = 1 ] && systemctl daemon-reload

	# Das Manifest sagt, was der Installer einmal tat, nicht was jetzt gilt:
	# Ein von Hand abgeschalteter Socket stuende dort weiter als "aktiviert".
	# Darum zaehlt der Zustand (is-enabled UND is-active), nicht der Eintrag.
	_ge_tor_neu=0
	if ! manifest_has dienst "$CHIMERA_GATEWAY_SOCKETUNIT" || \
	   ! systemctl is-enabled --quiet "$CHIMERA_GATEWAY_SOCKETUNIT" 2>/dev/null || \
	   ! systemctl is-active --quiet "$CHIMERA_GATEWAY_SOCKETUNIT" 2>/dev/null; then
		systemctl enable --now "$CHIMERA_GATEWAY_SOCKETUNIT" >/dev/null 2>&1 || {
			err "systemctl enable --now $CHIMERA_GATEWAY_SOCKETUNIT schlug fehl."; return 2; }
		manifest_has dienst "$CHIMERA_GATEWAY_SOCKETUNIT" || manifest_record dienst "$CHIMERA_GATEWAY_SOCKETUNIT" aktiviert
		_ge_tor_neu=1
	fi
	# Der Sitzungs-Socket hat einen eigenen Manifesteintrag: Er kam spaeter
	# dazu, gilt also auch fuer Geraete, die das Gateway schon haben.
	if ! manifest_has dienst "$CHIMERA_SITZUNG_SOCKETUNIT"; then
		# systemd weigert sich, einen Socket zu starten, dessen Dienst schon
		# laeuft ("already active, refusing"; am Pi gefunden). Der Dienst muss
		# kurz aus und danach wieder an -- diesmal mit dem Socket von systemd.
		_ge_dienst_lief=0
		if systemctl is-active --quiet "$CHIMERA_DIENST" 2>/dev/null; then
			_ge_dienst_lief=1
			info "Dienst wird kurz angehalten, damit systemd den Sitzungs-Socket halten kann."
			systemctl stop "$CHIMERA_DIENST" >/dev/null 2>&1 || {
				err "systemctl stop $CHIMERA_DIENST schlug fehl."; return 2; }
		fi
		if [ "${CHIMERA_KLAMMER:-0}" = 1 ]; then
			info "Klammer laeuft -- Socket wird am Ende gestartet, nicht jetzt."
			systemctl enable "$CHIMERA_SITZUNG_SOCKETUNIT" >/dev/null 2>&1 || true
			manifest_record dienst "$CHIMERA_SITZUNG_SOCKETUNIT" aktiviert
		else
		systemctl enable --now "$CHIMERA_SITZUNG_SOCKETUNIT" >/dev/null 2>&1 || {
			err "systemctl enable --now $CHIMERA_SITZUNG_SOCKETUNIT schlug fehl."
			[ "$_ge_dienst_lief" = 1 ] && systemctl start "$CHIMERA_DIENST" >/dev/null 2>&1
			return 2; }
		manifest_record dienst "$CHIMERA_SITZUNG_SOCKETUNIT" aktiviert
		if [ "$_ge_dienst_lief" = 1 ]; then
			systemctl start "$CHIMERA_DIENST" >/dev/null 2>&1 || {
				err "systemctl start $CHIMERA_DIENST schlug fehl."; return 2; }
		fi
		fi
	elif [ "$_ge_neu" = 1 ]; then
		if [ "${CHIMERA_KLAMMER:-0}" = 1 ]; then
			# Der Sitzungs-Socket traegt `Service=chimera.service`: Ein Start
			# hier startet den AGENTEN -- mitten im Lauf, waehrend der
			# Fortschrittsbalken die Anzeige haelt. Am Pi 15.11.2026 genau so
			# passiert: "Leitung belegt auf /dev/gpiochip0: [27, 4]", Gesicht
			# blind (nachgeholt wird es seit demselben Tag, aber die Ursache
			# bleibt). Die Klammer startet die Sockets am Ende, wenn der
			# Zeichner fertig ist.
			info "Klammer laeuft -- Sitzungs-Socket wird am Ende gestartet, nicht jetzt."
		else
			systemctl restart "$CHIMERA_SITZUNG_SOCKETUNIT" >/dev/null 2>&1 || true
		fi
	fi
	# Die ACP-Tuer (24.12.2026): eigener Socket, startet per Aktivierung.
	# Ein Klammer-Lauf startet ihn nicht (kein Zug waehrend der Anzeige).
	if ! manifest_has dienst "$CHIMERA_ACP_SOCKETUNIT"; then
		if [ "${CHIMERA_KLAMMER:-0}" = 1 ]; then
			systemctl enable "$CHIMERA_ACP_SOCKETUNIT" >/dev/null 2>&1 || true
		else
			systemctl enable --now "$CHIMERA_ACP_SOCKETUNIT" >/dev/null 2>&1 || {
				err "systemctl enable --now $CHIMERA_ACP_SOCKETUNIT schlug fehl."; return 2; }
		fi
		manifest_record dienst "$CHIMERA_ACP_SOCKETUNIT" aktiviert
	elif [ "$_ge_neu" = 1 ]; then
		systemctl restart "$CHIMERA_ACP_SOCKETUNIT" >/dev/null 2>&1 || true
	fi
	if [ "$CHIMERA_WEB_NEU" = 1 ] && [ "$_ge_neu" = 0 ] && [ "$_ge_tor_neu" = 0 ]; then
		# Neuer Hash: das Gateway liest die .env nur beim Start.
		systemctl stop "$CHIMERA_GATEWAY_DIENSTUNIT" >/dev/null 2>&1 || true
	fi
	if [ "$_ge_neu" = 1 ] && [ "$_ge_tor_neu" = 0 ]; then
		# Neue Unit-Fassung: Socket und Dienst neu laden. Der Socket-Neustart
		# schliesst Verbindungen -- das Gateway hat noch keine Sitzungen.
		systemctl reset-failed "$CHIMERA_GATEWAY_DIENSTUNIT" >/dev/null 2>&1 || true
		systemctl restart "$CHIMERA_GATEWAY_SOCKETUNIT" || {
			err "systemctl restart $CHIMERA_GATEWAY_SOCKETUNIT schlug fehl."; return 1; }
		systemctl stop "$CHIMERA_GATEWAY_DIENSTUNIT" >/dev/null 2>&1 || true
	fi
	log ""

	log "Nachweis"
	# Ein echter Aufruf: er startet das Gateway per Socket-Aktivierung.
	if ! "$_ge_prog" --ping "$(rootpath "$CHIMERA_GATEWAY_SOCKET")" >/dev/null 2>&1; then
		err "Das Gateway antwortet nicht auf $CHIMERA_GATEWAY_SOCKET."
		err "  journalctl -u $CHIMERA_GATEWAY_DIENSTUNIT -n 30"
		return 1
	fi
	sleep "$CHIMERA_GATEWAY_WARTEN"
	_ge_aktiv="$(systemctl is-active "$CHIMERA_GATEWAY_DIENSTUNIT" 2>/dev/null || true)"
	_ge_nr="$(systemctl show -p NRestarts --value "$CHIMERA_GATEWAY_DIENSTUNIT" 2>/dev/null || true)"
	if [ "$_ge_aktiv" != active ]; then
		err "Das Gateway ist nicht aktiv (Zustand: ${_ge_aktiv:-unbekannt})."
		err "  journalctl -u $CHIMERA_GATEWAY_DIENSTUNIT -n 30"
		return 1
	fi
	case "$_ge_nr" in
		0) : ;;
		""|*[!0-9]*)
			warn "NRestarts nicht lesbar -- eine Neustartschleife ist nicht"
			warn "ausgeschlossen, nur nicht messbar." ;;
		*)
			err "Gateway aktiv, aber schon $_ge_nr Mal neu gestartet -- Schleife."
			return 1 ;;
	esac
	info "antwortet, aktiv, NRestarts=${_ge_nr:-?}"
	return 0
}

# --- Rueckbau --------------------------------------------------------------
# Reihenfolge: Socket und Dienst anhalten, Units weg, daemon-reload, Nutzer.
gateway_rueckbau() {
	_gr_befund=0
	for _gr_e in "$CHIMERA_SITZUNG_SOCKETUNIT" "$CHIMERA_ACP_SOCKETUNIT" "$CHIMERA_ACP_DIENSTUNIT" "$CHIMERA_GATEWAY_SOCKETUNIT" "$CHIMERA_GATEWAY_DIENSTUNIT"; do
		# Den Dienst gibt es nie im Manifest (er startet per Socket); beide
		# immer anhalten, wenn der Socket unser ist.
		manifest_has dienst "$CHIMERA_GATEWAY_SOCKETUNIT" || continue
		if is_dry_run; then
			info "[wuerde] systemctl disable --now $_gr_e"
		elif have_cmd systemctl; then
			systemctl disable --now "$_gr_e" >/dev/null 2>&1 || true
			systemctl stop "$_gr_e" >/dev/null 2>&1 || true
			if [ "$(systemctl is-active "$_gr_e" 2>/dev/null)" = active ]; then
				warn "laeuft noch: $_gr_e"; _gr_befund=1
			else
				info "gestoppt und abgeschaltet: $_gr_e"
			fi
		else
			warn "systemctl fehlt -- $_gr_e nicht abschaltbar."; _gr_befund=1
		fi
	done

	_gr_f="$(tmp_path chimera-rm-tor)" || { err "Kein Arbeitsverzeichnis fuer die Rueckbau-Liste."; return 2; }
	manifest_list_von datei 99-gateway | cut -f1 >"$_gr_f"
	_gr_weg=0
	while IFS= read -r _gr_p; do
		[ -n "$_gr_p" ] || continue
		if is_dry_run; then info "[wuerde entfernen] $_gr_p"; continue; fi
		rm -f "$_gr_p"
		if [ -e "$_gr_p" ]; then warn "blieb stehen: $_gr_p"; _gr_befund=1
		else info "entfernt: $_gr_p"; _gr_weg=1; fi
	done <"$_gr_f"
	rm -f "$_gr_f"
	if [ "$_gr_weg" = 1 ] && have_cmd systemctl; then
		systemctl daemon-reload >/dev/null 2>&1 || true
	fi

	# Was uebrig bleibt, wird BENANNT: Eine Unit, die nicht im Manifest steht,
	# wird absichtlich nicht geloescht (sie kann von jemand anderem sein) --
	# aber still stehenlassen ist die Sorte Erfolg, die spaeter niemand
	# erklaeren kann. Gefunden 01.12.2026 durch pi500: `service_datei`
	# vermerkt eine byte-gleiche Datei NICHT, also bleibt sie nach einem
	# Manifestverlust liegen.
	for _gr_e in "$CHIMERA_SITZUNG_SOCKETUNIT" "$CHIMERA_ACP_SOCKETUNIT" "$CHIMERA_ACP_DIENSTUNIT" "$CHIMERA_GATEWAY_SOCKETUNIT" "$CHIMERA_GATEWAY_DIENSTUNIT"; do
		_gr_up="$(rootpath "/etc/systemd/system/$_gr_e")"
		[ -e "$_gr_up" ] || continue
		# BENANNT, aber NICHT als Befund gezaehlt (gemessen 01.12.): die Datei
		# kann von jemand anderem stammen -- nicht zu loeschen ist dann richtig.
		# Ein rc != 0 wuerde eine korrekte Deinstallation als gescheitert
		# melden. Der Hinweis bleibt sichtbar, die Bewertung nicht.
		warn "steht nicht im Manifest und bleibt: $_gr_e (fremd oder Manifest verloren)"
	done

	# Der Gateway-Nutzer hat keine Daten; nur entfernen, was wir anlegten.
	if manifest_has_exact nutzer "$CHIMERA_GATEWAY_NUTZER" neu; then
		if is_dry_run; then
			info "[wuerde entfernen] Nutzer $CHIMERA_GATEWAY_NUTZER"
		elif ! id -u "$CHIMERA_GATEWAY_NUTZER" >/dev/null 2>&1; then
			info "schon weg: Nutzer $CHIMERA_GATEWAY_NUTZER"
		elif have_cmd userdel; then
			userdel "$CHIMERA_GATEWAY_NUTZER" >/dev/null 2>&1 || true
			if id -u "$CHIMERA_GATEWAY_NUTZER" >/dev/null 2>&1; then
				warn "Nutzer blieb: $CHIMERA_GATEWAY_NUTZER"; _gr_befund=1
			else
				info "entfernt: Nutzer $CHIMERA_GATEWAY_NUTZER"
			fi
		else
			warn "userdel fehlt -- Nutzer $CHIMERA_GATEWAY_NUTZER bleibt."; _gr_befund=1
		fi
	elif manifest_has nutzer "$CHIMERA_GATEWAY_NUTZER"; then
		info "Nutzer $CHIMERA_GATEWAY_NUTZER bleibt: er war vor Chimera da."
	fi
	return "$_gr_befund"
}
