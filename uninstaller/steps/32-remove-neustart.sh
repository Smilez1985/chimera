#!/bin/sh
# Gegenstueck zu installer/steps/32-neustart.sh: Sockets stoppen, abmelden,
# Einheiten entfernen.
#
# Exitcode: 0 in Ordnung, 1 Befund, 2 abgebrochen.

set -eu

_HERE="$(cd "$(dirname "$0")/../.." && pwd)"
. "$_HERE/installer/lib/common.sh"
. "$_HERE/installer/lib/manifest.sh"
. "$_HERE/installer/lib/neustart_knopf.sh"

CHIMERA_STEP="32-neustart"; export CHIMERA_STEP

[ -n "${CHIMERA_LOGFILE:-}" ] || log_open "remove-neustart" || \
	warn "Kein Protokoll moeglich -- Lauf wird nicht festgehalten."

log "Neustart-Knopf zuruecknehmen"

if ! is_dry_run && [ -z "${CHIMERA_ROOT:-}" ] && [ "$(id -u)" != 0 ]; then
	err "systemd-Einheiten zu entfernen geht nur als Verwalter."
	log_close 2; exit 2
fi

set +e
neustart_knopf_rueckbau
rc=$?
set -e
log_close "$rc"
exit "$rc"
