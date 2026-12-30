"""Gegenprobe zu den ACP-Fixes aus dem TCK-Lauf (30.12.2026).

`docs/messungen/2026-12-30-acp-tck.md` beschreibt fuenf Korrekturen am
ACP-Kern. Die Tests dazu (`kern::tests::anfrage_vor_initialize_ist_ungueltig`,
`kern::tests::session_new_ohne_cwd_ist_parameterfehler`,
`acp_tor::tests::zwei_sitzungen_bekommen_verschiedene_namen`) duerfen nicht
gruen bleiben, wenn die Korrektur fehlt. Drei Mutationen stellen den alten
Zustand wieder her:

  kern.rs     Waechter vor `initialize` entfernt      -> anfrage_vor_initialize_... rot
  kern.rs     cwd-Pruefung bei session/new entfernt   -> session_new_ohne_cwd_... rot
  acp_tor.rs  fester Sitzungsname "acp" (wie vorher)  -> zwei_sitzungen_... rot

Gebaut mit eigenem CARGO_TARGET_DIR; der gute Quellbaum wird im finally
zurueckgeschrieben. Ohne cargo uebersprungen (rc 0, nicht gruen).

Aufruf: python3 tests/gegenprobe_acp_tck.py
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

KERN = RUST / "crates" / "acp" / "src" / "kern.rs"
TOR = RUST / "crates" / "gateway" / "src" / "acp_tor.rs"

ALT_INIT = '''        if !self.initialisiert && methode != "initialize" {
            return Err(Fehler::neu(
                rpc::code::UNGUELTIGE_ANFRAGE,
                format!("Anfrage vor initialize: {methode}"),
            ));
        }
'''
NEU_INIT = '''        // VERFAELSCHT: kein Waechter vor initialize.
'''

ALT_CWD = '''                if params
                    .get("cwd")
                    .and_then(Value::as_str)
                    .filter(|s| !s.is_empty())
                    .is_none()
                {
                    return Err(Fehler::parameter("cwd fehlt oder ist leer"));
                }
'''
NEU_CWD = '''                // VERFAELSCHT: cwd-Pruefung ausgebaut.
'''

ALT_NAME = '''        let name = match params.get("sessionId").and_then(Value::as_str) {
            Some(n) if !n.is_empty() => n.to_string(),
            _ => (1..)
                .map(|i| format!("acp-{i}"))
                .find(|n| !self.sitzungen.contains(n))
                .expect("freier Name"),
        };'''
NEU_NAME = '''        let name = match params.get("sessionId").and_then(Value::as_str) {
            Some(n) if !n.is_empty() => n.to_string(),
            _ => "acp".to_string(),  // VERFAELSCHT: fester Name wie bis 29.12.
        };'''

FAELLE = [
    ("kern.rs: Waechter vor initialize weg", KERN, ALT_INIT, NEU_INIT,
     ["-p", "chimera-acp", "--lib", "anfrage_vor_initialize_ist_ungueltig"],
     "anfrage_vor_initialize_ist_ungueltig"),
    ("kern.rs: cwd-Pruefung weg", KERN, ALT_CWD, NEU_CWD,
     ["-p", "chimera-acp", "--lib", "session_new_ohne_cwd_ist_parameterfehler"],
     "session_new_ohne_cwd_ist_parameterfehler"),
    ("acp_tor.rs: fester Sitzungsname", TOR, ALT_NAME, NEU_NAME,
     ["-p", "chimera-gateway", "--bin", "chimera-gateway",
      "zwei_sitzungen_bekommen_verschiedene_namen"],
     "zwei_sitzungen_bekommen_verschiedene_namen"),
]


def main() -> int:
    if not Path(CARGO).exists():
        print("uebersprungen: kein cargo")
        return 0
    tmp = tempfile.mkdtemp(prefix="gp-acptck-")
    env = dict(os.environ)
    env["CARGO_TARGET_DIR"] = str(Path(tmp) / "ziel")
    env["PATH"] = f"{Path(CARGO).parent}:{env.get('PATH', '')}"
    rot = 0
    try:
        for name, quelle, alt, neu, args, test in FAELLE:
            text = quelle.read_text(encoding="utf-8")
            if text.count(alt) != 1:
                print("ROT  %s -- Anker nicht eindeutig (%d)" % (name, text.count(alt)))
                rot += 1
                continue
            try:
                quelle.write_text(text.replace(alt, neu, 1), encoding="utf-8")
                p = subprocess.run(
                    [CARGO, "test", "--locked", *args],
                    cwd=RUST, env=env, capture_output=True, text=True, timeout=1800,
                )
            finally:
                quelle.write_text(text, encoding="utf-8")
            aus = (p.stdout or "") + (p.stderr or "")
            if p.returncode != 0 and test in aus and ("FAILED" in aus or "panicked" in aus):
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
