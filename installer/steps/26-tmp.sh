#!/bin/sh
# Chimera installer -- Modul 26: /tmp-Deckel.
#
# DESIGN, Regel "Speicherwacht": /tmp ist auf dem Pi eine tmpfs mit 8,2 GiB
# Obergrenze auf 462 MiB RAM. Ein einzelner Fehlgriff fuellt damit RAM und
# Auslagerung, und der OOM-Killer trifft irgendwen. **Entscheidung smilez,
# 27.11.2026: hart 128 MiB** -- gemessen: eine tmpfs mit size=128M nimmt genau
# 128 MiB auf, danach ENOSPC; `size=` begrenzt die Dateigroesse, nicht die Lage
# der Seiten.
#
# Die Arbeit steht in lib/tmp.sh (pruefbar ohne Hardware, tests/test-tmp.sh).
# Nach 25-speicher, weil es dieselbe Frage betrifft, und vor allem, was /tmp
# benutzt (Treiberbau 40, venv 50).
#
# Was dieser Schritt hinterlaesst:
#   fstab  /etc/fstab mit size=<N>M fuer /tmp (nur wenn /tmp eine tmpfs ist)
#   manifest  fstab /etc/fstab "alte Zeile" (fuer den Rueckbau)
# Er startet nichts und legt keinen tmpfs an, wenn keiner da ist.
#
# Exitcode:
#   0  Deckel steht (oder es gab nichts zu deckeln)
#   1  Befund: remount oder Nachweis gescheitert -- der Lauf geht weiter
#   2  abgebrochen: fstab nicht lesbar/schreibbar

set -eu

_HERE="$(cd "$(dirname "$0")/.." && pwd)"
. "$_HERE/lib/common.sh"
. "$_HERE/lib/manifest.sh"
. "$_HERE/lib/network.sh"
. "$_HERE/lib/tmp.sh"

CHIMERA_STEP="26-tmp"; export CHIMERA_STEP

[ -n "${CHIMERA_LOGFILE:-}" ] || log_open "tmp" || \
	warn "Kein Protokoll moeglich -- Lauf wird nicht festgehalten."

log "/tmp-Deckel (${CHIMERA_TMP_MB} MiB)"
log ""

# Im Trockenlauf und mit gesetzter Wurzel (Tests) wird nichts am echten
# System geaendert -- dann braucht es auch keine Verwalterrechte.
if ! is_dry_run && [ -z "${CHIMERA_ROOT:-}" ] && [ "$(id -u)" != 0 ]; then
	err "Die fstab zu aendern geht nur als Verwalter."
	err "  sudo sh $0"
	log_close 2; exit 2
fi

set +e
tmp_deckel_einrichten
rc=$?
set -e

log ""
case "$rc" in
	0) log "Ergebnis: /tmp-Deckel steht." ;;
	1) warn "Ergebnis: Deckel nicht nachgewiesen -- siehe oben." ;;
	*) err "Ergebnis: abgebrochen." ;;
esac
log_close "$rc"
exit "$rc"
