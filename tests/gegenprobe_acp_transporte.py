"""Gegenprobe zum gemeinsamen ACP-Kern-Test (29.12.2026).

`rust/crates/gateway/tests/acp_transporte.rs` belegt zwei Zusagen aus
DESIGN, Regel „ACP" (Punkt 9): **jeder Transport besteht denselben Kern-Test**
und eine kaputte Zeile beendet keinen Transport. Beide wurden beim ersten
Lauf rot und deckten zwei echte Fehler auf (behoben in derselben Aenderung):

  * `bedienen_nebenlaeufig` brach bei einer Zeile ohne JSON die Verbindung ab
    (der synchrone Weg antwortet -32700 und macht weiter),
  * `TorAgent` schickte `session/update` ohne JSON-RPC-Umschlag.

Die Verfaelschungen stellen genau diese Fehler wieder her. Bliebe der Test
gruen, bewiese er nichts.

Gebaut wird mit eigenem CARGO_TARGET_DIR (der gute Quellbaum wird im finally
zurueckgeschrieben; beide Faelle teilen sich das Ziel, der zweite Bau ist
damit inkrementell). Ohne cargo uebersprungen (rc 0, nicht gruen).

Aufruf: python3 tests/gegenprobe_acp_transporte.py
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RUST = ROOT / "rust"
CARGO = os.environ.get("CARGO") or str(Path.home() / ".cargo" / "bin" / "cargo")

# Fall 1: der Lesefaden bricht bei einer kaputten Zeile wieder ab.
TRANSPORT = RUST / "crates" / "acp" / "src" / "transport.rs"
ALT1 = '''            Ok(Ereignis::Zeile(Err(gemein::zeile::Fehler::KeinObjekt(grund)))) => {
                if laeuft {
                    wartend.push_back(Arbeit::ParseFehler(grund));
                } else {
                    laeuft = true;
                    starte_zug(Arbeit::ParseFehler(grund), &kern, &schreiber, &tx);
                }
            }
'''
NEU1 = '''            Ok(Ereignis::Zeile(Err(gemein::zeile::Fehler::KeinObjekt(grund)))) => {
                return Ende::Fehler(format!("verfaelscht: kein JSON: {grund}"));
            }
'''

# Fall 2: die Aktualisierung geht ohne JSON-RPC-Umschlag raus.
TOR = RUST / "crates" / "gateway" / "src" / "acp_tor.rs"
ALT2 = '''        let mut fortschritt = |t: &str| {
            bericht(chimera_acp::rpc::meldung(
                "session/update",
                serde_json::json!({
                    "sessionId": sitzung,
                    "update": {
                        "sessionUpdate": "agent_message_chunk",
                        "content": {"type": "text", "text": t},
                    },
                }),
            ));
        };
'''
NEU2 = '''        let mut fortschritt = |t: &str| {
            bericht(serde_json::json!({
                "sessionUpdate": "agent_message_chunk",
                "content": {"type": "text", "text": t},
            }));
        };
'''

FAELLE = [
    ("transport.rs: kaputte Zeile bricht wieder ab", TRANSPORT, ALT1, NEU1,
     "kaputte_zeile_beendet_keinen_transport"),
    ("acp_tor.rs: session/update ohne Umschlag", TOR, ALT2, NEU2,
     "gemeinsamer_kern_test_ueber_alle_transporte"),
]


def main() -> int:
    if not Path(CARGO).exists():
        print("uebersprungen: kein cargo")
        return 0
    # Kein TemporaryDirectory: sein Aufraeumen bricht auf diesem Dateisystem
    # gern ab (Bau-Ziel noch beschaeftigt). Von Hand, ohne Fehlerpflicht.
    tmp = tempfile.mkdtemp(prefix="gp-acptrans-")
    env = dict(os.environ)
    env["CARGO_TARGET_DIR"] = str(Path(tmp) / "ziel")
    env["PATH"] = f"{Path(CARGO).parent}:{env.get('PATH', '')}"
    rot = 0
    try:
        for name, quelle, alt, neu, test in FAELLE:
            text = quelle.read_text(encoding="utf-8")
            if text.count(alt) != 1:
                print("ROT  %s -- Anker nicht eindeutig (%d)" % (name, text.count(alt)))
                rot += 1
                continue
            try:
                quelle.write_text(text.replace(alt, neu, 1), encoding="utf-8")
                p = subprocess.run(
                    [CARGO, "test", "--locked", "-p", "chimera-gateway",
                     "--test", "acp_transporte", test],
                    cwd=RUST, env=env, capture_output=True, text=True, timeout=1800,
                )
            finally:
                quelle.write_text(text, encoding="utf-8")
            aus = (p.stdout or "") + (p.stderr or "")
            if p.returncode != 0 and test in aus and "FAILED" in aus:
                print("ok   %s -> %s rot an der erwarteten Stelle" % (name, test))
            else:
                print("ROT  %s -> Test blieb gruen (rc=%d)" % (name, p.returncode))
                for z in aus.splitlines():
                    if "panicked" in z or "FAILED" in z:
                        print("       " + z.strip())
                rot += 1
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print("Gegenprobe: %d/%d rot" % (len(FAELLE) - rot, len(FAELLE)))
    return 0 if rot == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
