#!/bin/sh
# Gegenprobe zu test-gateway.sh (Regel 9): je eine Zusage von lib/gateway.sh
# verfaelschen, der Test muss an der erwarteten Stelle rot werden.

set -eu

HERE="$(cd "$(dirname "$0")/.." && pwd)"
LIB="$HERE/lib/gateway.sh"
TEST="$HERE/tests/test-gateway.sh"
PASS=0; FAIL=0

: "${CHIMERA_TESTDIR:=${TMPDIR:-/tmp}}"
[ -d "$CHIMERA_TESTDIR" ] || CHIMERA_TESTDIR="$HERE/.testtmp"
mkdir -p "$CHIMERA_TESTDIR" || { echo "kein brauchbares Testverzeichnis"; exit 1; }
G="$(mktemp -d "$CHIMERA_TESTDIR/chimera-gateway-gp.XXXXXX" 2>/dev/null)" || G=""
if [ -z "$G" ] || [ ! -d "$G" ]; then
	printf 'mktemp lieferte kein Testverzeichnis in %s\n' "$CHIMERA_TESTDIR"
	exit 2
fi
trap 'rm -rf "$G"' EXIT INT TERM

ok()  { PASS=$((PASS+1)); printf '  ok    %s\n' "$1"; }
bad() { FAIL=$((FAIL+1)); printf '  FAIL  %s\n' "$1"; }

printf '=== Gegenprobe Gateway ===\n'

if CHIMERA_GATEWAY_LIB="$LIB" sh "$TEST" >"$G/basis.txt" 2>&1; then
	ok "unveraendert gruen"
else
	bad "unveraendert schon rot -- Gegenprobe nicht aussagekraeftig"
fi

mutation() {
	_m="$G/$1.sh"
	sed "$2" "$LIB" >"$_m"
	if cmp -s "$LIB" "$_m"; then bad "$1: Mutation griff nicht"; return; fi
	if CHIMERA_GATEWAY_LIB="$_m" sh "$TEST" >"$G/$1.txt" 2>&1; then
		bad "$1: Test blieb gruen"
	elif grep -q "FAIL  $3" "$G/$1.txt"; then
		ok "$1: rot bei '$3'"
	else
		bad "$1: rot, aber nicht bei '$3'"; grep 'FAIL' "$G/$1.txt" | head -3
	fi
}

# M-S1: Sitzungs-Socket fuer alle offen.
mutation sitzung-offen \
	'/^gateway_sitzung_socket_text/,/^}/ s|SocketMode=0660|SocketMode=0666|' \
	"Sitzungs-Socket: Modus 0660"

# M-S2: Sitzungs-Socket mit dem falschen Besitzer (das Gateway bedient ihn).
mutation sitzung-besitzer \
	'/^gateway_sitzung_socket_text/,/^}/ s|SocketUser=\$CHIMERA_DIENSTNUTZER|SocketUser=$CHIMERA_GATEWAY_NUTZER|' \
	"Sitzungs-Socket: gehoert dem Agent-Dienst"

# M-S3: Sitzungs-Socket ohne Weiterreichen an den Dienst.
mutation sitzung-dienst \
	'/^gateway_sitzung_socket_text/,/^}/ s|^Service=.*$||' \
	"Sitzungs-Socket: reicht an den Agent-Dienst weiter"

# M-S4: Das Gateway kennt den Sitzungs-Socket nicht (Telegram-Tuer bliebe zu).
mutation ohne-sitzungs-socket \
	's|^Environment=CHIMERA_SITZUNG_SOCKET=.*$||' \
	"Dienst: kennt den Sitzungs-Socket"

# M-K1: Die Klammer wird ignoriert -- der Sitzungs-Socket startet den
# Agenten mitten im Lauf (am Pi 15.11.2026: Leitung belegt, Gesicht blind).
mutation klammer-ignoriert \
	's|if \[ "${CHIMERA_KLAMMER:-0}" = 1 \]; then|if false; then|' \
	"Klammer, neue Unit: Grund steht da"

# M-W1: Klartext-Passwort landet in der .env statt des Hashs.
mutation web-klartext \
	's|printf .CHIMERA_WEB_PASSWORT_HASH=%s\\n. "$_wp_hash"|printf "CHIMERA_WEB_PASSWORT_HASH=%s\\n" "$CHIMERA_WEB_PASSWORT"|;s|HASH="$_wp_hash" awk|HASH="$CHIMERA_WEB_PASSWORT" awk|' \
	"Web mit Passwort: rc 0"

# M-W2: Ein vorhandener Hash wird ueberschrieben.
mutation web-ueberschreibt \
	's|grep -Eq .\^CHIMERA_WEB_PASSWORT_HASH=\.+. "$_wp_env"|false|' \
	"Web: vorhandener Hash bleibt"

# M-W3: Leerer Hash wird nicht erkannt.
mutation web-leer-ok \
	's|\*) err "Web-Passwort: kein Hash erhalten (mindestens 8 Zeichen?)."; return 2 ;;|*) : ;;|' \
	"Web: leerer Hash -> Abbruch rc 2"

# M-W4: Das Passwort geht als Argument ans Binary (Prozessliste!).
mutation web-argument \
	's|"$_wp_prog" --passwort-hash 2>/dev/null|"$_wp_prog" --passwort-hash "$CHIMERA_WEB_PASSWORT" 2>/dev/null|' \
	"Web mit Passwort: nicht als Argument"

# M-W5: Nach neuem Hash wird das Gateway nicht neu gestartet.
mutation web-ohne-neustart \
	's|if \[ "$CHIMERA_WEB_NEU" = 1 \] \&\& |if false \&\& |' \
	"Web: neuer Hash -> Gateway wird neu gestartet"

# M-D1: Der laufende Dienst wird nicht angehalten (systemd weigert sich am Pi).
mutation dienst-nicht-anhalten \
	's|systemctl stop "$CHIMERA_DIENST" >/dev/null 2>&1 \|\| {|true \|\| {|' \
	"Dienst lief: erst stop, dann enable, dann start"

# M-D2: Der Dienst bleibt nach dem Socket aus.
mutation dienst-bleibt-aus \
	's|systemctl start "$CHIMERA_DIENST" >/dev/null 2>&1 \|\| {|true \|\| {|' \
	"Dienst lief: erst stop, dann enable, dann start"

# M-D3: Nur das Manifest entscheidet, ob der Socket eingeschaltet wird.
mutation nur-manifest \
	's|   ! systemctl is-enabled --quiet "\$CHIMERA_GATEWAY_SOCKETUNIT" 2>/dev/null \|\| \\|   false \|\| \\|;s|   ! systemctl is-active --quiet "\$CHIMERA_GATEWAY_SOCKETUNIT" 2>/dev/null; then|   false; then|' \
	"Socket aus trotz Manifest: wird neu eingeschaltet"

# M1: Socket fuer alle offen.
mutation socket-offen \
	's|SocketMode=0660|SocketMode=0666|' \
	"Socket: Modus 0660"

# M1b: Socket-Datei bleibt nach dem Stoppen liegen (am Pi gefunden).
mutation socket-bleibt-liegen \
	's|^RemoveOnStop=yes$|RemoveOnStop=no|' \
	"Socket: Datei verschwindet beim Stoppen"

# M1c: Gateway bekommt die Anbieteradressen nicht.
mutation ohne-umgebung \
	's|^EnvironmentFile=-\$CHIMERA_CONFIG/.env$|# keine Umgebung|' \
	"Dienst: Umgebung aus der .env"

# M2: Speichergrenze weg.
mutation ohne-speichergrenze \
	's|^MemoryMax=\$CHIMERA_GATEWAY_SPEICHER$|# MemoryMax entfallen|' \
	"Dienst: Speichergrenze"

# M3: Fehlkonfiguration startet in Schleife.
mutation neustartschleife-erlaubt \
	's|^RestartPreventExitStatus=2$|# nichts|' \
	"Dienst: Fehlkonfiguration"

# M4: Nachweis ueber den Exitcode von systemctl statt ueber einen Aufruf.
mutation nachweis-ohne-aufruf \
	's|if ! "\$_ge_prog" --ping "\$(rootpath "\$CHIMERA_GATEWAY_SOCKET")" >/dev/null 2>\&1; then|if false; then|' \
	"antwortet nicht -> rc 1"

# M5: Schleife nicht erkannt.
mutation schleife-uebersehen \
	's|err "Gateway aktiv, aber schon \$_ge_nr Mal neu gestartet -- Schleife."|info "ok"|; s|^\t\t\treturn 1 ;;$|\t\t\t: ;;|' \
	"Neustartschleife -> rc 1"

# M6: Nutzer mit Home (Gateway braucht keins).
mutation nutzer-mit-home \
	's|--no-create-home|--create-home|' \
	"Systemnutzer ohne Home angelegt"

# M7: Fremder Nutzer wird beim Rueckbau geloescht.
mutation fremden-nutzer-loeschen \
	's|manifest_has_exact nutzer "\$CHIMERA_GATEWAY_NUTZER" neu|manifest_has nutzer "$CHIMERA_GATEWAY_NUTZER"|' \
	"Rueckbau: fremder Nutzer bleibt"

# M8: Zweitlauf schaltet den Socket erneut ein.
mutation nicht-idempotent \
	's|if ! manifest_has dienst "\$CHIMERA_GATEWAY_SOCKETUNIT" \|\| \\|if true \|\| \\|' \
	"Zweitlauf schaltet nicht erneut ein"

# M9: Trockenlauf schreibt trotzdem.
mutation trockenlauf-schreibt \
	's|^	if is_dry_run; then$|	if false; then|' \
	"Trockenlauf"

# M10: Schritt 99 haengt den Agent-Dienst ans Gateway (Regel 5n verletzt).
mutation agent-haengt-am-gateway \
	's|^	log "Gateway-Nutzer"$|	echo "Requires=chimera-gateway.socket" >>"$_ge_dir/chimera.service"; log "Gateway-Nutzer"|' \
	"Agent-Dienst-Unit bleibt unberuehrt"

# M11: ReadWritePaths nennt config/ als Ganzes (Regel 5t: nur die Ablagen).
mutation config-ganz-schreibbar \
	's|^ReadWritePaths=-\$CHIMERA_CONFIG/anbieter|ReadWritePaths=-$CHIMERA_CONFIG -$CHIMERA_CONFIG/anbieter|' \
	"Dienst: config/ oder state/ als Ganzes schreibbar"

# M12: Katalog fehlt in ReadWritePaths.
mutation katalog-nicht-schreibbar \
	's| -\$CHIMERA_STATE/katalog||' \
	"Dienst: state/katalog fehlt in ReadWritePaths"

# M12b: Die Ablage der Freigaben fehlt (am Geraet 12.11. als "Read-only file
# system" aufgefallen, weil die Datei direkt in config/ lag).
mutation freigaben-nicht-schreibbar \
	's|-\$CHIMERA_CONFIG/freigaben ||' \
	"Dienst: config/freigaben fehlt in ReadWritePaths"

# M13: Schluesselordner offen statt 700.
mutation geheim-offen \
	's|chmod 700 "\$_ga_p"|chmod 755 "$_ga_p"|' \
	"Ablage config/geheim: Modus 700"

# M14: state/ fuer alle offen (Agent koennte das Manifest lesen, Regel 10r).
mutation state-offen \
	's|chmod 710 "\$(rootpath "\$CHIMERA_STATE")"|chmod 755 "$(rootpath "$CHIMERA_STATE")"|' \
	"state/ nur fuer das Gateway durchgaengig (710), Agent bleibt draussen (10r)"

# M15: Ablagen werden nicht ins Manifest geschrieben (Rueckbau fuende sie nicht).
mutation ablagen-nicht-im-manifest \
	's|manifest_has verzeich "\$_ga_d" \|\| manifest_record verzeich "\$_ga_d" ""|true|' \
	"Ablage config/anbieter im Manifest"

# M16: Ablagen werden gar nicht angelegt.
mutation ablagen-fehlen \
	's|^	gateway_ablagen \|\| return 2$|	true|' \
	"Ablage fehlt: config/anbieter"

printf '\nErgebnis: %s ok, %s fehlgeschlagen\n' "$PASS" "$FAIL"
[ "$FAIL" -eq 0 ]
