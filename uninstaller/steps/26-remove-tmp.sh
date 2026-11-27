#!/bin/sh
# Gegenstueck zu installer/steps/26-tmp.sh (Regel "Jeder Installationsschritt
# hat sein Gegenstueck").
#
# Was Schritt 26 hinterlaesst, steht im Manifest:
#   fstab  /etc/fstab <die alte Zeile fuer /tmp>
#
# Zurueckgestellt wird die Zeile **wie sie war** samt Groesse; danach wird /tmp
# neu einghaengt. Ohne Manifest-Eintrag bleibt alles, wie es ist -- und das
# wird gesagt (ein Rueckbau, der raet, ist schlimmer als keiner).
#
# Exitcode: 0 in Ordnung, 1 Befund, 2 abgebrochen.

set -eu

_HERE="$(cd "$(dirname "$0")/../.." && pwd)"
. "$_HERE/installer/lib/common.sh"
. "$_HERE/installer/lib/manifest.sh"
. "$_HERE/installer/lib/tmp.sh"

# Der Manifest-Eintrag traegt den Modulnamen des Einbaus (26-tmp), nicht den
# des Rueckbaus.
CHIMERA_STEP="26-tmp"; export CHIMERA_STEP

[ -n "${CHIMERA_LOGFILE:-}" ] || log_open "remove-tmp" || \
	warn "Kein Protokoll moeglich -- Lauf wird nicht festgehalten."

log "/tmp-Deckel zuruecknehmen"

# Im Trockenlauf und mit gesetzter Wurzel (Tests) wird nichts am echten
# System geaendert -- dann braucht es auch keine Verwalterrechte.
if ! is_dry_run && [ -z "${CHIMERA_ROOT:-}" ] && [ "$(id -u)" != 0 ]; then
	err "Die fstab zu aendern geht nur als Verwalter."
	err "  sudo sh $0"
	log_close 2; exit 2
fi

set +e
tmp_deckel_rueckbau
rc=$?
set -e
log_close "$rc"
exit "$rc"
