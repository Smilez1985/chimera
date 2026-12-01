#!/bin/sh
# Gegenprobe: Ein unbrauchbares TMPDIR darf keinen Rueckbau stilllegen.
#
# WARUM (gemessen von pi500, 01.12.2026): Der Rueckbau des Gateways schrieb die
# Liste der zu loeschenden Dateien nach "${TMPDIR:-/tmp}/.chimera-rm-tor.$$".
# Ist TMPDIR gesetzt, aber das Verzeichnis nicht vorhanden (bei ihm
# /data/user/0/com.openminis.app/cache INNERHALB der Sandbox), dann landet die
# Liste nirgends: die Schleife liest eine leere Datei, `rm -f` laeuft nie,
# rc bleibt 0 -- und die Unit-Dateien bleiben stehen. Am Geraet heisst das:
# die Deinstallation raeumt nicht auf und sagt nichts.
#
# `tmp_path()` in lib/common.sh kann das seit jeher (Ausweichen auf /tmp, mit
# Warnung). Diese Gegenprobe haelt fest, dass die Rueckbauten es BENUTZEN.

set -eu
HERE="$(cd "$(dirname "$0")/.." && pwd)"
PASS=0; FAIL=0
ok()  { PASS=$((PASS + 1)); printf '  ok    %s\n' "$1"; }
bad() { FAIL=$((FAIL + 1)); printf '  FAIL  %s\n' "$1"; }

printf '=== Unbrauchbares TMPDIR (Rueckbau bleibt wirksam) ===\n'

W="$(mktemp -d "${CHIMERA_TESTDIR:-/tmp}/tmpfb.XXXXXX")"
trap 'rm -rf "$W"' EXIT INT TERM

# 1. tmp_path weicht aus und sagt es.
(
	CHIMERA_TMPDIR=/gibt/es/nicht; export CHIMERA_TMPDIR
	. "$HERE/lib/common.sh" 2>/dev/null || . "$HERE/lib/common.sh"
	p="$(tmp_path probe)"
	printf '%s\n' "$p" >"$W/pfad"
) >"$W/aus" 2>&1
p="$(cat "$W/pfad" 2>/dev/null)"
case "$p" in
	/tmp/*) ok "tmp_path weicht auf /tmp aus" ;;
	*) bad "tmp_path liefert '$p' -- nicht unter /tmp" ;;
esac
if grep -q 'TMPDIR unbrauchbar' "$W/aus"; then
	ok "das Ausweichen wird benannt"
else
	bad "das Ausweichen geschieht still"
fi

# 2. Kein Rueckbau nimmt TMPDIR mehr ungeprueft (`${TMPDIR:-/tmp}`).
#    Ausnahme: tmp_path selbst und Stellen, die mktemp mit Rueckfall nutzen.
# Nur die Rueckbauten, die eine LISTE in eine Datei schreiben -- dort fuehrt
# ein unbrauchbarer Pfad zu einer stillen Leerzeile. Anzeige- und
# Zwischendateien pruefen ihre Ablage selbst (_display_cache_dir, tmp_path).
rest=""
for f in gateway sohelper service mojo; do
	grep -q '\${TMPDIR:-/tmp}' "$HERE/lib/$f.sh" 2>/dev/null && rest="$rest $f.sh"
done
if [ -z "$rest" ]; then
	ok "kein Rueckbau nimmt TMPDIR ungeprueft"
else
	bad "nimmt TMPDIR noch ungeprueft: $(printf '%s' "$rest" | tr '\n' ' ')"
fi

printf '\nErgebnis: %s ok, %s fehlgeschlagen\n' "$PASS" "$FAIL"
[ "$FAIL" -eq 0 ]
