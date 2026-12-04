#!/bin/sh
# Gegenprobe fuer web.rs (DESIGN Regel 5m): jede Mutation verfaelscht eine
# Sicherheitsentscheidung; die Tests muessen dann ROT werden. Danach wird die
# Quelle zurueckgelegt und per cmp geprueft (GLOBAL: Ergebnis pruefen).
# Dauer einige Minuten: abgekoppelt starten.
set -u
cd "$(dirname "$0")" || exit 2
. "$HOME/.cargo/env"
export CARGO_TARGET_DIR="${CARGO_TARGET_DIR:-/root/chimera-target}"
F=crates/gateway/src/web.rs
SICH=$(mktemp) || exit 2
[ -s "$SICH" ] || true
cp "$F" "$SICH" || exit 2
trap 'cp "$SICH" "$F"' EXIT INT TERM

ROT=0; GRUEN=0; FEHL=0

# Ausgang der eben gesetzten Mutation werten und zaehlen.
pruefe() {  # name
    if cargo test --offline -p chimera-gateway web >/tmp/gp-web.log 2>&1; then
        echo "  GRUEN (schlecht)  $1 -- Test merkt es nicht"; GRUEN=$((GRUEN+1))
    else
        if rg -q 'test result: FAILED|panicked' /tmp/gp-web.log; then
            echo "  rot (gut)  $1"; ROT=$((ROT+1))
        else
            echo "  BAUFEHLER  $1"; rg 'error' /tmp/gp-web.log | head -3; GRUEN=$((GRUEN+1))
        fi
    fi
}

mutiere() {  # name, alt, neu
    cp "$SICH" "$F"
    python3 - "$F" "$2" "$3" <<'EOF'
import sys
p, alt, neu = sys.argv[1:4]
s = open(p).read()
if s.count(alt) != 1:
    print("MUSTER NICHT EINDEUTIG:", s.count(alt)); sys.exit(3)
open(p, "w").write(s.replace(alt, neu))
EOF
    [ $? -eq 0 ] || { echo "  FEHLER  $1: Mutation nicht anwendbar"; FEHL=$((FEHL+1)); return; }
    pruefe "$1"
}

# Zwei Ersetzungen in einem Gang -- fuer Umbauten, die sich nicht in einem
# Paar ausdruecken lassen (z.B. ein Element an eine andere Stelle schieben).
mutiere2() {  # name, alt1, neu1, alt2, neu2
    cp "$SICH" "$F"
    python3 - "$F" "$2" "$3" "$4" "$5" <<'EOF'
import sys
p, a1, n1, a2, n2 = sys.argv[1:6]
s = open(p).read()
for a in (a1, a2):
    if s.count(a) != 1:
        print("MUSTER NICHT EINDEUTIG:", s.count(a), a[:50]); sys.exit(3)
open(p, "w").write(s.replace(a1, n1).replace(a2, n2))
EOF
    [ $? -eq 0 ] || { echo "  FEHLER  $1: Mutation nicht anwendbar"; FEHL=$((FEHL+1)); return; }
    pruefe "$1"
}

mutiere "Anmeldung nicht geprueft" \
  'if !angemeldet {' 'if false {'
mutiere "Passwort immer richtig" \
  'if !pw.is_empty() && hash_pruefen(&z.hash_kopie(), pw) {' 'if true {'
mutiere "leeres Passwort erlaubt" \
  'if !pw.is_empty() && hash_pruefen' 'if hash_pruefen'
mutiere "Bremse aus" \
  'q.len() < MAX_FEHLVERSUCHE' 'true'
mutiere "Marke nicht verlangt" \
  'if ist_post && a.marke != "1" {' 'if false {'
mutiere "Pfadschutz: '..' erlaubt" \
  '&& !s.contains("..")' ''
mutiere "Endungsliste: alles ausliefern" \
  '_ => return None, // unbekannte Endung: nicht ausliefern' '_ => "application/octet-stream",'
mutiere "Chat ohne Recht" \
  'x.name == name && x.rechte.iter().any(|r| r == recht)' 'x.name == name'
mutiere "Cookie ohne HttpOnly" \
  '"{COOKIE}={t}; HttpOnly; SameSite=Strict' '"{COOKIE}={t}; SameSite=Strict'
mutiere "nachgelegtes Modul ersetzt eingebautes" \
  'Ok(m) if ok.contains_key(&m.name) => {' 'Ok(m) if false => {'
mutiere "Sitzungs-ID ungeprueft" \
  "if sid.is_empty() || !sid.bytes().all(|b| b.is_ascii_alphanumeric() || b == b'-' || b == b'_' || b == b'.') {" 'if false {'
mutiere "Hash: Form nicht geprueft" \
  't.len() == 4
        && t[0] == KOPF' 't.len() == 4
        && true'

mutiere "LAN: private Adressen nicht erkannt" \
  'IpAddr::V4(a) => a.is_loopback() || a.is_private() || a.is_link_local(),' 'IpAddr::V4(a) => a.is_loopback() || a.is_link_local(),'
mutiere "LAN: alles gilt als LAN" \
  'IpAddr::V4(a) => a.is_loopback() || a.is_private() || a.is_link_local(),' 'IpAddr::V4(_) => true,'
mutiere "LAN-Sperre nicht Vorgabe" \
  '            nur_lan: true,' '            nur_lan: false,'

mutiere "Unbekanntes Recht wird angenommen" \
  'if let Some(r) = rechte.iter().find(|r| !RECHTE.contains(&r.as_str())) {' 'if let Some(r) = rechte.iter().find(|_| false) {'

# --- CSP der Modulseite (DESIGN 5v, Punkt 3) -------------------------------
# Drei Zusagen, drei Gegenproben: Netz zu, kein eval, und die Richtlinie muss
# VOR dem Modulcode stehen (eine <meta>-CSP gilt nur fuer das, was folgt).
mutiere "CSP: Netz im Modul offen" \
  "; connect-src 'none';" ";"
mutiere "CSP: eval im Modul erlaubt" \
  "script-src 'unsafe-inline'" "script-src 'unsafe-inline' 'unsafe-eval'"
mutiere2 "CSP hinter den Modulcode geschoben" \
  "<meta http-equiv=\"Content-Security-Policy\" content=\"default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data:; font-src data:; connect-src 'none'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'\">" "" \
  "<script>{code}</script>" "<script>{code}</script><meta http-equiv=\"Content-Security-Policy\" content=\"default-src 'none'; connect-src 'none'\">"
mutiere "Ausbruch aus dem Inline-Block nicht entschaerft" \
  "let code = entschaerfe(code);" "let code = code.to_string();"

# Der Wert einer Einstellung darf eine Liste sein (Zeittabelle). Ohne das
# kommt `filler_fenster` nie beim Dienst an.
mutiere "Einstellung: nur Skalare als Wert" \
  "|| w.is_array() => w.clone()," "=> w.clone(),"

cp "$SICH" "$F"
if cmp -s "$SICH" "$F"; then echo "Quelle zurueckgelegt (cmp ok)"; else echo "QUELLE NICHT ZURUECK"; exit 2; fi
echo "rot: $ROT  gruen (schlecht): $GRUEN  nicht anwendbar: $FEHL"
[ "$FEHL" -eq 0 ] && [ "$GRUEN" -eq 0 ] && [ "$ROT" -gt 0 ]
