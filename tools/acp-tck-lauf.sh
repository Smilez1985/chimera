#!/bin/sh
# Den offiziellen ACP-Test-Compatibility-Kit gegen `chimera-gateway --acp-stdio`
# fahren (ROADMAP, Phase ACP: "Test gegen die Pruefwerkzeuge der Spezifikation").
#
#   tools/acp-tck-lauf.sh [--tag v0.6.0] [--verzoegerung 2.5] [--bericht DATEI]
#
# Was er tut:
#   1. startet die Sitzungs-Attrappe (tests/acp_tck_attrappe.py) auf einem
#      eigenen `sitzung.sock` -- kein Modell, kein Provider;
#   2. faehrt `acp-tck` (uvx, aus GitHub) gegen `chimera-gateway --acp-stdio`
#      mit `CHIMERA_SITZUNG_SOCKET` auf die Attrappe;
#   3. raeumt die Attrappe wieder ab.
#
# `--verzoegerung` ist die Antwortzeit der Attrappe in Sekunden. Ohne sie
# antwortet sie sofort, und die Abbruch-Tests (ACP-CANCEL-*) berichten
# "cancellation not exercised" (SKIPPED) -- mit 2,5 s landet `session/cancel`
# waehrend des Zuges und die Pflicht-Anforderungen werden wirklich geuebt.
#
# Gebraucht werden `uv`/`uvx` (holt sich Python selbst) und ein gebautes
# Debug-Binary (`cargo build -p chimera-gateway`). Kein CI-Lauf: das Netz und
# uv fehlen dort; der Beleg steht in docs/messungen/2026-12-30-acp-tck.md.
set -u
HIER="$(cd "$(dirname "$0")" && pwd)"
REPO="$(cd "$HIER/.." && pwd)"
TAG="v0.6.0"
VERZOEGERUNG="0"
BERICHT=""
while [ $# -gt 0 ]; do
	case "$1" in
	--tag) TAG="$2"; shift 2 ;;
	--verzoegerung) VERZOEGERUNG="$2"; shift 2 ;;
	--bericht) BERICHT="$2"; shift 2 ;;
	*) echo "unbekannte Option: $1" >&2; exit 2 ;;
	esac
done
BIN="${CHIMERA_GATEWAY_BIN:-$REPO/rust/target/debug/chimera-gateway}"
[ -x "$BIN" ] || { echo "kein Binary: $BIN (erst: cargo build -p chimera-gateway)" >&2; exit 2; }
command -v uvx >/dev/null 2>&1 || { echo "uvx fehlt (uv installieren)" >&2; exit 2; }

ORDNER="$(mktemp -d "${TMPDIR:-/var/tmp}/acp-tck.XXXXXX")" || exit 2
SOCK="$ORDNER/sitzung.sock"
[ -n "$BERICHT" ] || BERICHT="$PWD/acp-tck-report.json"
python3 "$REPO/tests/acp_tck_attrappe.py" "$SOCK" --verzoegerung "$VERZOEGERUNG" \
	> "$ORDNER/attrappe.log" 2>&1 &
ATT="$!"
trap 'kill "$ATT" 2>/dev/null; rm -rf "$ORDNER"' EXIT INT TERM
i=0
while [ ! -S "$SOCK" ] && [ "$i" -lt 50 ]; do sleep 0.1; i=$((i + 1)); done
[ -S "$SOCK" ] || { echo "Attrappe hat keinen Socket angelegt" >&2; cat "$ORDNER/attrappe.log" >&2; exit 1; }

echo "ACP-TCK $TAG gegen $BIN (Attrappe: $SOCK, Verzoegerung ${VERZOEGERUNG}s)"
uvx --from "git+https://github.com/agentclientprotocol/acp-tck@$TAG" acp-tck \
	--agent-cwd "$REPO" \
	--agent-env CHIMERA_ACP_ERLAUBT=zed \
	--agent-env "CHIMERA_SITZUNG_SOCKET=$SOCK" \
	--report-json "$BERICHT" \
	-- "$BIN" --acp-stdio
rc=$?
echo "Bericht: $BERICHT"
exit $rc
