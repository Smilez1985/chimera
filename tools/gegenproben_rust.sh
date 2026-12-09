#!/bin/sh
# Mehrere Rust-Gegenproben nacheinander laufen lassen und eine Bilanz ziehen.
#
# Warum es das gibt: Die Gegenproben in `rust/` laufen **nie** in der CI (sie
# kosten je 5-15 Minuten und bauen jeweils neu). Sie laufen nur, wenn jemand
# daran denkt - und genau das ist der Fehler, den sie finden sollen: heute
# waren vier Verfaelschungen tot, ohne dass es jemandem auffiel.
#
# Aufruf:
#   tools/gegenproben_rust.sh                 # alle in rust/
#   tools/gegenproben_rust.sh web status      # nur die genannten
#
# Ausgabe: je Skript eine Zeile mit Rueckgabecode und der letzten Bilanzzeile
# ("rot: N  gruen (schlecht): M"), am Ende eine Zusammenfassung.
# Rueckgabe: 0 = alle gruen, 1 = mindestens eine rot, 2 = Aufruffehler.
set -u
HIER="$(cd "$(dirname "$0")" && pwd)"
RUST="$(cd "$HIER/../rust" && pwd)"
cd "$RUST" || exit 2
. "$HOME/.cargo/env" 2>/dev/null || true
export CARGO_TARGET_DIR="${CARGO_TARGET_DIR:-/root/chimera-target}"

if [ $# -gt 0 ]; then
  liste=""
  for n in "$@"; do
    fall="gegenprobe-$n.sh"
    [ -f "$fall" ] && liste="$liste $fall" || echo "FEHLT: $fall"
  done
else
  liste=$(ls gegenprobe-*.sh 2>/dev/null)
fi

[ -n "$liste" ] || { echo "keine Gegenprobe gefunden"; exit 2; }

schlecht=0
gesamt=0
for f in $liste; do
  gesamt=$((gesamt + 1))
  echo "=== $f"
  sh "./$f" > "/tmp/gp-$(basename "$f" .sh).log" 2>&1
  rc=$?
  bilanz=$(grep -E '^rot: ' "/tmp/gp-$(basename "$f" .sh).log" | tail -1)
  [ -n "$bilanz" ] || bilanz=$(tail -1 "/tmp/gp-$(basename "$f" .sh).log")
  echo "  rc=$rc  $bilanz"
  [ "$rc" -eq 0 ] || schlecht=$((schlecht + 1))
done

echo
echo "Bilanz: $gesamt Laeufe, $schlecht nicht gruen"
[ "$schlecht" -eq 0 ]
