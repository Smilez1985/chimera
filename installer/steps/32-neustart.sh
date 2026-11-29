#!/bin/sh
# Chimera installer -- Modul 32: der Neustart-Knopf als Kapsel.
#
# Je Dienst ein eigener Socket unter /run/chimera/neustart/. Ein
# Verbindungsaufbau IST der Befehl; es wird nichts gesendet. Der Befehl steht
# in der root-eigenen Unit und im einkompilierten Binary (chimera-neustart).
#
# Warum so (smilez, 29.11.2026): der Knopf soll per Dienst genau eine Sache
# tun und im Betrieb nicht ummappbar sein -- kein Skript, keine Datei mit
# Inhalt, kein freier Text. Naeheres im Kopf von lib/neustart_knopf.sh.
#
# Exitcode:
#   0  Knoepfe stehen (oder standen schon)
#   1  Befund: geschrieben, aber nicht alle Sockets aktiv
#   2  abgebrochen: Programm fehlt oder Pfad nicht schreibbar

set -eu

_HERE="$(cd "$(dirname "$0")/.." && pwd)"
. "$_HERE/lib/common.sh"
. "$_HERE/lib/manifest.sh"
. "$_HERE/lib/network.sh"
. "$_HERE/lib/binary.sh"
. "$_HERE/lib/neustart_knopf.sh"

CHIMERA_STEP="32-neustart"; export CHIMERA_STEP

[ -n "${CHIMERA_LOGFILE:-}" ] || log_open "neustart" || \
	warn "Kein Protokoll moeglich -- Lauf wird nicht festgehalten."

log "Neustart-Knopf (Kapsel)"
log ""

if ! is_dry_run && [ -z "${CHIMERA_ROOT:-}" ] && [ "$(id -u)" != 0 ]; then
	err "systemd-Einheiten anzulegen geht nur als Verwalter."
	err "  sudo sh $0"
	log_close 2; exit 2
fi

# **Nicht eingeschaltet, bis smilez entschieden hat** (29.11.2026): Der Knopf
# laeuft ueber die vorhandenen Sockets; diese Kapsel deckt nur den HAENGENDEN
# Dienst ab und braucht dafuer eine eigene root-Einheit je Dienst. Solange die
# Entscheidung offen ist, tut das Modul nichts -- und sagt das, statt still zu
# schweigen (Regel 8a). Einschalten: CHIMERA_NEUSTART_KAPSEL=an
if [ "${CHIMERA_NEUSTART_KAPSEL:-aus}" != "an" ]; then
	info "Neustart-Kapsel nicht eingeschaltet (CHIMERA_NEUSTART_KAPSEL=an setzt sie)."
	info "Der Knopf im Reiter Status laeuft ueber die vorhandenen Sockets."
	log_close 0; exit 0
fi

# Das Programm zuerst: ohne es braucht der Knopf gar nicht angelegt zu werden.
BINARY_REPO="$(cd "$_HERE/.." && pwd)"
export BINARY_REPO
set +e
binary_aus_baum neustart 32-neustart
_brc=$?
set -e
case "$_brc" in
	0) : ;;
	1) # Kein Binary im Startbaum (z. B. ein Baum ohne Rust-Teil): es gibt
	   # nichts anzulegen, und das ist kein Fehler des Laufs -- der Rest des
	   # Installers soll weiterlaufen. Benannt wird es trotzdem.
	   info "Kein chimera-neustart im Startbaum -- der Neustart-Knopf entfaellt."
	   log_close 0; exit 0 ;;
	*) err "Binary nicht ablegbar -- der Knopf wird nicht angelegt."
	   log_close 2; exit 2 ;;
esac

set +e
neustart_knopf_einrichten
rc=$?
set -e

log ""
case "$rc" in
	0) log "Ergebnis: die Neustart-Knoepfe stehen." ;;
	1) warn "Ergebnis: geschrieben, aber nicht alle Sockets aktiv -- siehe oben." ;;
	*) err "Ergebnis: abgebrochen." ;;
esac
log_close "$rc"
exit "$rc"
