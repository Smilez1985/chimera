#!/bin/sh
# Tests fuer lib/service.sh -- Dienstnutzer und systemd-Unit (Schritt 98).
#
# Geprueft wird die echte Bibliothek (Regel 9), in einer erfundenen Wurzel.
# `systemctl`, `useradd`, `userdel`, `runuser`, `getent`, `id` und `sleep`
# stehen als SHELL-FUNKTIONEN bereit (wie in test-module-state.sh): unter
# jeder Shell gleich, unabhaengig vom PATH des Runners, und ohne dass der
# Test einen echten Nutzer anlegt.
#
# CHIMERA_SERVICE_LIB ueberstimmt die geladene Bibliothek -- damit faehrt
# counter-check-service.sh denselben Test gegen verfaelschte Fassungen.

set -eu

HERE="$(cd "$(dirname "$0")/.." && pwd)"
export HERE
LIB="${CHIMERA_SERVICE_LIB:-$HERE/lib/service.sh}"
PASS=0; FAIL=0

: "${CHIMERA_TESTDIR:=${TMPDIR:-/tmp}}"
[ -d "$CHIMERA_TESTDIR" ] || CHIMERA_TESTDIR="$HERE/.testtmp"
mkdir -p "$CHIMERA_TESTDIR" || { echo "kein brauchbares Testverzeichnis"; exit 1; }
W="$(mktemp -d "$CHIMERA_TESTDIR/chimera-dienst.XXXXXX" 2>/dev/null)" || W=""
if [ -z "$W" ] || [ ! -d "$W" ]; then
	printf 'mktemp lieferte kein Testverzeichnis in %s\n' "$CHIMERA_TESTDIR"
	exit 2
fi
trap 'rm -rf "$W"' EXIT INT TERM

ok()  { PASS=$((PASS+1)); printf '  ok    %s\n' "$1"; }
bad() { FAIL=$((FAIL+1)); printf '  FAIL  %s\n' "$1"; }
check() {
	if [ "$2" = "$3" ]; then ok "$1"
	else bad "$1 -- erwartet '$3', bekam '$2'"; fi
}
hat() {   # $1 Name, $2 Datei, $3 Muster (fest)
	if grep -qF -- "$3" "$2" 2>/dev/null; then ok "$1"
	else bad "$1 -- '$3' fehlt"; fi
}
hat_nicht() {
	if grep -qF -- "$3" "$2" 2>/dev/null; then bad "$1 -- '$3' kam vor"
	else ok "$1"; fi
}

printf '=== Dienst (lib/service.sh) ===\n'

# --- Spielfeld ------------------------------------------------------------
# $1 Name. Legt Wurzel, Repo-Attrappe und Zustandsdateien der Attrappen an.
feld() {
	F="$W/$1"
	R="$F/root"
	REPO="$F/repo"
	mkdir -p "$R/etc/systemd/system" "$R/etc/sudoers.d" "$R/opt/chimera/state" \
		"$R/opt/chimera/config" "$R/logs" \
		"$REPO/src/chimera"
	printf 'print(1)\n' >"$REPO/src/chimera/__main__.py"
	printf 'pillow\n' >"$REPO/requirements.txt"
	# Die bekannten Anzeigetypen stehen in display.json (Quelle: display_list).
	mkdir -p "$R/opt/chimera/source/src/chimera/displays/keine" \
		"$R/opt/chimera/source/src/chimera/displays/whisplay"
	printf '{\n  "typ": "keine",\n  "w": 1, "h": 1\n}\n' \
		>"$R/opt/chimera/source/src/chimera/displays/keine/display.json"
	printf '{\n  "typ": "whisplay",\n  "w": 240, "h": 280\n}\n' \
		>"$R/opt/chimera/source/src/chimera/displays/whisplay/display.json"
	: >"$F/nutzer"; : >"$F/spur"
	printf 'audio\ngpio\n' >"$F/gruppen"
	printf 'active\n' >"$F/aktiv"
	printf '0\n' >"$F/nrestarts"
	printf '0\n' >"$F/runuser-rc"
}

# Ein Lauf in einer Unterschale: Attrappen + Bibliothek laden, Befehl
# ausfuehren. $1 Befehl (service_einrichten / service_rueckbau), Ausgabe
# nach $F/aus, rc nach $F/rc.
lauf() {
	(
		set +e
		CHIMERA_ROOT="$R"; export CHIMERA_ROOT
		CHIMERA_MANIFEST="$R/opt/chimera/state/manifest.tsv"
		CHIMERA_LOG_DIR="$R/logs"; CHIMERA_LOGFILE=""
		CHIMERA_MODE=run; CHIMERA_STEP=98-service
		. "$HERE/lib/common.sh"
		. "$HERE/lib/manifest.sh"
		. "$LIB"

		systemctl() {
			printf 'systemctl %s\n' "$*" >>"$F/spur"
			case "$1" in
				is-active) cat "$F/aktiv"; [ "$(cat "$F/aktiv")" = active ] ;;
				show)      cat "$F/nrestarts" ;;
				# Wie in echt: --now stoppt. Ein Dienst, der danach noch
				# laeuft, ist ein Befund (Test haelt ihn per Datei fest).
				disable)   [ "${2:-}" = --now ] && [ ! -e "$F/haelt" ] && \
				               printf 'inactive\n' >"$F/aktiv"; return 0 ;;
				*)         return 0 ;;
			esac
		}
		useradd() {
			printf 'useradd %s\n' "$*" >>"$F/spur"
			eval "_u=\${$#}"; printf '%s\n' "$_u" >>"$F/nutzer"
		}
		userdel() {
			printf 'userdel %s\n' "$*" >>"$F/spur"
			grep -vx "$1" "$F/nutzer" >"$F/nutzer.neu" || true
			mv "$F/nutzer.neu" "$F/nutzer"
		}
		runuser() { return "$(cat "$F/runuser-rc")"; }
		getent()  { [ "$1" = group ] && grep -qx "$2" "$F/gruppen"; }
		id() {
			if [ "$1" = -u ] && [ -n "${2:-}" ]; then grep -qx "$2" "$F/nutzer"
			else echo 0; fi
		}
		sleep() { printf 'sleep %s\n' "$*" >>"$F/spur"; }
		# Eigentuemer in einer Spurdatei statt echtem chown (Test laeuft
		# nicht als root); stat liest sie zurueck.
		chown() { printf '%s %s\n' "$1" "$2" >>"$F/chown"; }
		stat() {
			_p="$3"; _o="$(grep " $_p\$" "$F/chown" 2>/dev/null | tail -1 | cut -d' ' -f1)"
			_m="$(command stat -c %a "$_p")"
			case "$2" in
				'%U %a') printf '%s %s\n' "${_o%%:*}" "$_m" ;;
				'%G %a') printf '%s %s\n' "${_o#*:}" "$_m" ;;
				*) command stat "$@" ;;
			esac
		}

		"$@" >"$F/aus" 2>&1
		echo $? >"$F/rc"
	)
}

PY=/opt/chimera/productive/venv/bin/python
# Bereich des Dienstnutzers -- aus dem Pfadschema, nicht getippt.
NUTZERBEREICH="$(CHIMERA_ROOT= . "$HERE/lib/common.sh"; printf %s "$CHIMERA_USER_ROOT")"
UNIT_REL=etc/systemd/system/chimera-keine.service

# --- 1. Unit-Text ---------------------------------------------------------
feld text
lauf service_einrichten "$PY" "$REPO"
U="$R/$UNIT_REL"
check "Erstlauf rc 0" "$(cat "$F/rc")" 0
# StartLimit* muss in [Unit] stehen: dort, und nur dort, wirkt es.
_abschnitt="$(awk '/^\[/{s=$0} /^StartLimitBurst=/{print s}' "$U")"
check "StartLimitBurst steht in [Unit]" "$_abschnitt" "[Unit]"
_abschnitt="$(awk '/^\[/{s=$0} /^StartLimitIntervalSec=/{print s}' "$U")"
check "StartLimitIntervalSec steht in [Unit]" "$_abschnitt" "[Unit]"

# Boot-Abgleich (DESIGN 6e): eigene Unit vor dem Dienst, der Dienst wartet.
HW="$R/etc/systemd/system/chimera-hardware.service"
if [ -f "$HW" ]; then ok "Boot-Abgleich-Unit geschrieben"; else bad "Boot-Abgleich-Unit fehlt"; fi
hat "Boot-Abgleich ruft nur die Hardware-Module" "$HW" "ExecStart=/bin/sh /opt/chimera/source/installer/chimera-install --hardware"
hat "Boot-Abgleich laeuft vor dem Dienst (Before=)" "$HW" "Before=chimera.service"
hat "Boot-Abgleich: Befund und Neustartwunsch sind kein Fehler" "$HW" "SuccessExitStatus=1 3"
hat "Boot-Abgleich: kurze Netzgrenze" "$HW" "Environment=CHIMERA_NETWORK_LIMIT=20"
hat "Dienst wartet auf den Boot-Abgleich (After=)" "$U" "After=network-online.target chimera-hardware.service"
hat_nicht "Dienst haengt nicht hart am Abgleich (kein Requires)" "$U" "Requires=chimera-hardware.service"
hat "Dienst: haengt am Sitzungs-Socket" "$U" "Requires=chimera-sitzung.socket"
hat "Dienst: Sitzungs-Socket kommt vor dem Dienst" "$U" "After=chimera-sitzung.socket"
hat "Unit je Anzeigeart: Anzeige steht in der Unit" "$U" "Environment=CHIMERA_ANZEIGE=keine"
if grep -q "systemctl enable chimera-hardware.service" "$F/spur"; then ok "Boot-Abgleich aktiviert (enable, nicht --now)"
else bad "Boot-Abgleich nicht aktiviert"; fi
if grep -q "systemctl enable --now chimera-hardware.service" "$F/spur"; then bad "Boot-Abgleich wurde mit --now gestartet (laeuft parallel zum Installer)"
else ok "Boot-Abgleich nicht sofort gestartet"; fi
hat "Konfigurationsfehler (2) startet nicht neu" "$U" "RestartPreventExitStatus=2"
hat "ExecStart im Dienstmodus" "$U" "ExecStart=$PY -m chimera --dienst"
hat "laeuft als eigener Nutzer" "$U" "User=chimera"
hat "nur vorhandene Gruppen" "$U" "SupplementaryGroups=audio gpio"
# Wortgrenze, nicht Teilzeichenkette: seit dem Anzeigespiegel enthaelt die
# Einheit das Wort "AnzeigespIegel" -- ein festes "spi" traf es mit (15.11.2026
# rot, ohne dass eine Gruppe dazukam). Geprueft wird die Gruppenzeile.
if grep -qE '^SupplementaryGroups=.*(^| )spi( |$)' "$U"; then
	bad "keine fehlende Gruppe (spi) -- 'spi' steht in SupplementaryGroups"
else ok "keine fehlende Gruppe (spi)"; fi
hat_nicht "i2c nicht ohne --mit" "$U" "i2c"
hat "schreibt nur im eigenen Bereich" "$U" "ReadWritePaths=$NUTZERBEREICH"
hat "Dienstprotokoll erst im RAM" "$U" "RuntimeDirectory=chimera/logs/productive"
hat "Protokoll beim Stoppen auf die Karte" "$U" \
	"ExecStopPost=-/bin/sh /opt/chimera/productive/code/installer/bin/log-abgleich.sh"
hat "Abgleich kennt sein Ziel" "$U" "Environment=CHIMERA_LOG_KARTE=$NUTZERBEREICH/logs/productive"
TD="$R/etc/systemd/system/chimera-logabgleich.service"
TT="$R/etc/systemd/system/chimera-logabgleich.timer"
hat "Ruhezeit-Abgleich: Dienst mit --ruhig" "$TD" "log-abgleich.sh --ruhig"
hat "Ruhezeit-Abgleich laeuft als Dienstnutzer" "$TD" "User=chimera"
# Kein RuntimeDirectory im Kurzdienst: systemd loeschte es an dessen Ende
# -- und mit ihm die Protokolle des laufenden Hauptdienstes.
hat_nicht "Ruhezeit-Abgleich loescht den RAM-Ordner nicht" "$TD" "RuntimeDirectory"
hat "Timer alle 5 Minuten" "$TT" "OnUnitActiveSec=5min"
# Regel 5n, Verschaerfung: Die Unit laedt die .env NICHT mehr -- systemd
# liest sie als root und gaebe die Werte an den Prozess weiter, auch wenn die
# Datei fuer ihn unlesbar ist. Sie bekommt eine eigene Datei ohne Geheimnisse.
hat_nicht "laedt die .env nicht" "$U" "EnvironmentFile=/opt/chimera/config/.env"
hat "Dienstumgebung ohne Geheimnisse (dienst.env)" "$U" "EnvironmentFile=-/opt/chimera/config/dienst.env"
hat "kein Netz im Dienst (IPAddressDeny=any)" "$U" "IPAddressDeny=any"

# Ein Dienst je Anzeigeart (DESIGN 6e, 21.12.2026): Template + Alias.
if [ -f "$R/etc/systemd/system/chimera-keine.service" ] && [ -f "$R/etc/systemd/system/chimera-whisplay.service" ]; then
	ok "eine Unit je Anzeigeart geschrieben (keine, whisplay)"
else bad "Unit je Anzeigeart fehlt"; fi
if [ -L "$R/etc/systemd/system/chimera.service" ]; then ok "chimera.service ist ein Alias-Symlink"
else bad "chimera.service ist kein Symlink (Ein-Dienst-je-Anzeigeart nicht aktiv)"; fi
check "Alias zeigt auf die Instanz der erkannten Anzeige" \
	"$(readlink "$R/etc/systemd/system/chimera.service" 2>/dev/null || true)" "chimera-keine.service"
# Eine Anzeige aus state/anzeige waehlt die Instanz (kein festes whisplay).
# In einer Unterschale, damit $F/$R der folgenden Pruefungen unberuehrt bleiben.
(
	feld typwahl
	mkdir -p "$R/opt/chimera/state"
	printf 'whisplay\n' >"$R/opt/chimera/state/anzeige"
	lauf service_einrichten "$PY" "$REPO"
	check "Anzeige aus state/anzeige: rc 0" "$(cat "$F/rc")" 0
	check "Alias folgt der Anzeige" "$(readlink "$R/etc/systemd/system/chimera.service" 2>/dev/null || true)" "chimera-whisplay.service"
	hat "Instanz der Anzeige aktiviert" "$F/spur" "systemctl enable chimera-whisplay.service"
)

# --- 2. Erstlauf: Nutzer, Manifest, Start, Nachweis -----------------------
M="$R/opt/chimera/state/manifest.tsv"
hat "Nutzer angelegt" "$F/nutzer" "chimera"
hat "Manifest: nutzer neu" "$M" "nutzer	chimera	neu"
hat "Manifest: dienst aktiviert" "$M" "dienst	chimera-keine.service	aktiviert"
hat "Manifest: Unit als datei" "$M" "datei	$R/$UNIT_REL"
hat "Manifest: Timer als datei" "$M" "datei	$TT"
hat "Manifest: Timer aktiviert" "$M" "dienst	chimera-logabgleich.timer	aktiviert"
hat "Timer eingeschaltet" "$F/spur" "systemctl enable --now chimera-logabgleich.timer"
hat "daemon-reload" "$F/spur" "systemctl daemon-reload"
hat "enable" "$F/spur" "systemctl enable chimera-keine.service"
hat "gestartet" "$F/spur" "systemctl restart chimera.service"
hat "gewartet vor dem Nachweis" "$F/spur" "sleep 10"
if [ -s "$R/opt/chimera/state/dienst-stand" ]; then ok "Stand festgehalten"
else bad "Stand nicht festgehalten"; fi

# --- 3. Zweitlauf aendert nichts -------------------------------------------
_m1="$(sha256sum "$M" | cut -d' ' -f1)"
: >"$F/spur"
lauf service_einrichten "$PY" "$REPO"
check "Zweitlauf rc 0" "$(cat "$F/rc")" 0
hat_nicht "Zweitlauf: kein Neustart" "$F/spur" "restart"
hat_nicht "Zweitlauf: kein daemon-reload" "$F/spur" "daemon-reload"
check "Zweitlauf: Manifest unveraendert" "$(sha256sum "$M" | cut -d' ' -f1)" "$_m1"

# --- 4. Neuer Code (git pull) -> Neustart ----------------------------------
printf 'print(2)\n' >"$REPO/src/chimera/__main__.py"
: >"$F/spur"
lauf service_einrichten "$PY" "$REPO"
check "neuer Stand rc 0" "$(cat "$F/rc")" 0
hat "neuer Stand: Dienst neu gestartet" "$F/spur" "systemctl restart chimera.service"

# --- 5. Neustartschleife wird erkannt --------------------------------------
feld schleife
printf '3\n' >"$F/nrestarts"
lauf service_einrichten "$PY" "$REPO"
check "Schleife: rc 1" "$(cat "$F/rc")" 1
hat "Schleife benannt" "$F/aus" "Schleife"
if [ -e "$R/opt/chimera/state/dienst-stand" ]; then
	bad "Schleife: Stand trotzdem festgehalten (naechster Lauf versucht nicht neu)"
else ok "Schleife: kein Stand festgehalten"; fi

# --- 6. Nicht aktiv --------------------------------------------------------
feld tot
printf 'failed\n' >"$F/aktiv"
lauf service_einrichten "$PY" "$REPO"
check "nicht aktiv: rc 1" "$(cat "$F/rc")" 1

# --- 7. Repo fuer den Dienstnutzer unlesbar --------------------------------
feld unlesbar
printf '1\n' >"$F/runuser-rc"
lauf service_einrichten "$PY" "$REPO"
check "unlesbares Repo: rc 2" "$(cat "$F/rc")" 2
if [ -e "$R/$UNIT_REL" ]; then bad "unlesbares Repo: Unit trotzdem geschrieben"
else ok "unlesbares Repo: keine Unit"; fi

# --- 8. Rueckbau -----------------------------------------------------------
feld rueckbau
lauf service_einrichten "$PY" "$REPO"
: >"$F/spur"
lauf service_rueckbau
check "Rueckbau rc 0" "$(cat "$F/rc")" 0
hat "Rueckbau: abgeschaltet" "$F/spur" "systemctl disable --now chimera.service"
hat "Rueckbau: Timer abgeschaltet" "$F/spur" "systemctl disable --now chimera-logabgleich.timer"
_t="$(grep -n 'disable --now chimera-logabgleich.timer' "$F/spur" | cut -d: -f1)"
_d="$(grep -n 'disable --now chimera.service' "$F/spur" | cut -d: -f1)"
if [ -n "$_t" ] && [ -n "$_d" ] && [ "$_t" -lt "$_d" ]; then ok "Rueckbau: Timer vor dem Dienst"
else bad "Rueckbau: Timer nicht vor dem Dienst abgeschaltet"; fi
if [ -e "$R/$UNIT_REL" ]; then bad "Rueckbau: Unit blieb"; else ok "Rueckbau: Unit weg"; fi
if [ -e "$R/etc/systemd/system/chimera-logabgleich.timer" ] || \
   [ -e "$R/etc/systemd/system/chimera-logabgleich.service" ]; then
	bad "Rueckbau: Timer-Units blieben"
else ok "Rueckbau: Timer-Units weg"; fi
hat "Rueckbau: daemon-reload" "$F/spur" "systemctl daemon-reload"
# Regel 10r: Daten/Protokolle bleiben ohne Anforderung -- und mit ihnen
# der Nutzer (kein Home ohne Eigentuemer).
hat_nicht "Rueckbau ohne Anforderung: Nutzer bleibt" "$F/spur" "userdel"
if [ -d "$R$NUTZERBEREICH/data" ]; then ok "Rueckbau ohne Anforderung: Daten bleiben"
else bad "Rueckbau ohne Anforderung: Daten geloescht"; fi
: >"$F/spur"
CHIMERA_DATEN_LOESCHEN=1 CHIMERA_LOGS_LOESCHEN=1 lauf service_rueckbau
hat "Rueckbau mit Anforderung: Nutzer samt Home entfernt" "$F/spur" "userdel --remove chimera"
if [ -e "$R$NUTZERBEREICH" ]; then bad "Rueckbau mit Anforderung: Bereich blieb"
else ok "Rueckbau mit Anforderung: Bereich entfernt"; fi

# --- 8b. Dienst laesst sich nicht stoppen -> Befund, nicht Erfolg ----------
feld haelt
lauf service_einrichten "$PY" "$REPO"
: >"$F/haelt"
lauf service_rueckbau
check "Dienst laeuft weiter: Rueckbau rc 1" "$(cat "$F/rc")" 1
hat "Dienst laeuft weiter: benannt" "$F/aus" "laeuft noch: chimera.service"

# --- 9. Ein vorher vorhandener Nutzer bleibt -------------------------------
feld vorher
printf 'chimera\n' >"$F/nutzer"
lauf service_einrichten "$PY" "$REPO"
hat "vorher da: Manifest vorher_da" "$R/opt/chimera/state/manifest.tsv" "nutzer	chimera	vorher_da"
hat_nicht "vorher da: kein useradd" "$F/spur" "useradd"
: >"$F/spur"
# Auch mit angeforderter Loeschung: ein fremder Nutzer bleibt.
CHIMERA_DATEN_LOESCHEN=1 CHIMERA_LOGS_LOESCHEN=1 lauf service_rueckbau
hat_nicht "vorher da: kein userdel" "$F/spur" "userdel"
hat "vorher da: Nutzer existiert noch" "$F/nutzer" "chimera"


# --- 9. Die schreibbaren Orte des Agenten (27.11.2026) -------------------
# Der Installer legt an, was der Agent selbst schreiben soll -- und nur, was
# fehlt: eine vorhandene GRUNDLAGEN.md ist sein Gedaechtnis und bleibt.
printf '\n=== Schreibbare Orte des Agenten ===\n'
feld orte
lauf service_einrichten "$PY" "$REPO"
check "Orte: rc 0" "$(cat "$F/rc")" 0
# Watchdog und OOM-Schutz (28.11.2026): systemd fuehrt den Kernel-Watchdog,
# nicht ein Dienst -- der Installer startet unsere Dienste bei jedem Lauf neu.
WCFG="$R/etc/systemd/system.conf.d/10-chimera-watchdog.conf"
if [ -f "$WCFG" ]; then ok "Watchdog-Drop-in angelegt"; else bad "Watchdog-Drop-in fehlt"; fi
hat "Watchdog: Frist steht drin" "$WCFG" "RuntimeWatchdogSec=15s"
hat "Watchdog: gehoert dem Manager" "$WCFG" "[Manager]"
OOMU="$R/etc/systemd/system/chimera-gateway.service.d/10-chimera-oom.conf"
if [ -f "$OOMU" ]; then ok "OOM-Schutz fuer chimera-gateway"; else bad "OOM-Schutz fehlt"; fi
hat "OOM-Schutz: -900" "$OOMU" "OOMScoreAdjust=-900"
# Neustart-Recht (29.11.2026): genau EIN Befehl, keine Argumente.
# Hinweis fuer den naechsten Bearbeiter: in Shell-Dateien keine Umlaute --
# test-portability.sh prueft jeden Schritt und jedes Pruefwerkzeug darauf.
for _d in gedaechtnis arbeit skills; do
	_p="$R$NUTZERBEREICH/data/$_d"
	if [ -d "$_p" ]; then ok "Ort angelegt: $_d"; else bad "Ort fehlt: $_d"; fi
	check "Ort $_d: Rechte 770" "$(command stat -c %a "$_p")" 770
	check "Ort $_d: Besitzer aus der Spur" \
		"$(grep " $_p\$" "$F/chown" | tail -1 | cut -d' ' -f1)" "chimera:chimera"
done
GL="$R$NUTZERBEREICH/data/gedaechtnis/GRUNDLAGEN.md"
if [ -f "$GL" ]; then ok "GRUNDLAGEN.md angelegt"; else bad "GRUNDLAGEN.md fehlt"; fi
check "GRUNDLAGEN.md: Rechte 660" "$(command stat -c %a "$GL")" 660
hat "GRUNDLAGEN.md: Startinhalt aus der Vorlage" "$GL" "# Grundlagen"
# Der Name des Besitzers steht NICHT im oeffentlichen Repo: die Vorlage traegt
# einen Platzhalter, der Installer setzt ihn ein.
hat_nicht "GRUNDLAGEN.md: kein Platzhalter mehr" "$GL" "@BESITZER@"
hat "GRUNDLAGEN.md: neutraler Besitzer ohne Namen" "$GL" "Der Besitzer dieses Geraets entscheidet"

# Zweiter Lauf darf sie NICHT ueberschreiben -- sie ist Gedaechtnis.
printf '\n/* eigene Notiz des Agenten */\n' >>"$GL"
cp "$GL" "$F/gl-vorher"
lauf service_einrichten "$PY" "$REPO"
check "zweiter Lauf: rc 0" "$(cat "$F/rc")" 0
if cmp -s "$F/gl-vorher" "$GL"; then ok "zweiter Lauf: GRUNDLAGEN.md unveraendert"
else bad "zweiter Lauf: GRUNDLAGEN.md wurde ueberschrieben"; fi
hat "zweiter Lauf: sagt, dass sie bleibt" "$F/aus" "liegt schon"

# Der Unterschied, auf den es ankommt: eine UNANGETASTETE Datei darf durch
# eine neue Starterfassung ersetzt werden -- eine gepflegte nie.
# (Der Test oben hat angehaengt, also gilt sie als gepflegt.)
feld frisch
lauf service_einrichten "$PY" "$REPO"
GLF="$R$NUTZERBEREICH/data/gedaechtnis/GRUNDLAGEN.md"
check "frisch: rc 0" "$(cat "$F/rc")" 0
printf '# Grundlagen\n\nNeue Starterfassung (Test).\n' >"$F/vorlage2.md"
CHIMERA_BESITZER_TEST=1
lauf service_einrichten "$PY" "$REPO"
hat "unangetastet: erkennt den Zustand" "$F/aus" "unangetastet"
printf '# Grundlagen\n\nVom Agenten ergaenzt.\n' >"$GLF"
lauf service_einrichten "$PY" "$REPO"
hat "gepflegt: laesst sie stehen" "$F/aus" "liegt schon"
hat "gepflegt: Inhalt bleibt" "$GLF" "Vom Agenten ergaenzt."

# --- x. Mitgelieferte Skills (smilez, 11.12.2026) ------------------------
# Ein Skill aus installer/vorlagen/skills/ wird gelegt, wenn er fehlt; ein
# vorhandener bleibt unberuehrt (er gehoert dem Agenten).
feld skills
# Eigene Vorlagen-Wurzel fuer diesen Fall: der Test setzt CHIMERA_VORLAGEN,
# damit er nicht von installer/vorlagen/ abhaengt (die waechst).
_sv="$F/vorlagen"
mkdir -p "$_sv/skills/skill-creator"
printf -- '---\nname: skill-creator\ndescription: "x"\n---\nRumpf\n' >"$_sv/skills/skill-creator/SKILL.md"
CHIMERA_VORLAGEN="$_sv"
export CHIMERA_VORLAGEN
lauf service_einrichten "$PY" "$REPO"
# Das Feld legt seinen Datenbaum unter $R; dort muss der Skill liegen.
_sk="$R$NUTZERBEREICH/data/skills"
if [ -n "$_sk" ] && [ -f "$_sk/skill-creator/SKILL.md" ]; then
	ok "mitgelieferter Skill liegt am Ziel"
else
	bad "mitgelieferter Skill fehlt (gesucht unter: ${_sk:-nichts})"
fi
# Zweiter Lauf: der Agent hat ihn geaendert -- er bleibt.
if [ -n "$_sk" ]; then
	printf -- '---\nname: skill-creator\ndescription: "vom Agenten"\n---\n' >"$_sk/skill-creator/SKILL.md"
	lauf service_einrichten "$PY" "$REPO"
	hat "vorhandener Skill bleibt" "$_sk/skill-creator/SKILL.md" "vom Agenten"
fi

printf '\nErgebnis: %d ok, %d fehlgeschlagen\n' "$PASS" "$FAIL"
[ "$FAIL" -eq 0 ]
