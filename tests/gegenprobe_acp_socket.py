"""Gegenprobe zur Socket-Tuer des ACP-Kerns (24.12.2026).

Belegt: `chimera-gateway --acp-socket` haengt am Riegel der Regel 5j
(`CHIMERA_ACP_ERLAUBT`) -- ohne Positivliste bleibt die Tuer zu, und es
entsteht kein Socket. Bliebe der Test gruen, wenn der Riegel fehlt,
bewiese er nichts.

Verfaelschung in einer Kopie des Gateway-Baums? Nein -- hier am Quellbaum
ausnahmsweise NICHT: die Mutation steht in main.rs und wird im finally
zurueckgeschrieben (siehe unten), gebaut mit eigenem CARGO_TARGET_DIR.

  Riegel im --acp-socket-Zweig ausgebaut: acp_tor_offen(...) -> Ok(vec!["x"])
  → `socket_tuer_ohne_positivliste_bleibt_zu` muss rot werden.

Aufruf: python3 tests/gegenprobe_acp_socket.py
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
QUELLE = RUST / "crates" / "gateway" / "src" / "main.rs"
CARGO = os.environ.get("CARGO") or str(Path.home() / ".cargo" / "bin" / "cargo")

ALT = '''        Some("--acp-socket") => {
            // Dieselbe Tuer ueber einen Unix-Socket (Socket-Einheit am
            // Gateway, 24.12.2026). Derselbe Riegel wie stdio (Regel 5j):
            // ohne Positivliste bleibt sie zu.
            match acp_tor_offen(std::env::var("CHIMERA_ACP_ERLAUBT").ok().as_deref()) {'''
NEU = '''        Some("--acp-socket") => {
            // VERFAELSCHT: Riegel ausgebaut.
            match Ok::<Vec<String>, String>(vec!["x".into()]) {'''


def main() -> int:
    if not Path(CARGO).exists():
        print("uebersprungen: kein cargo")
        return 0
    text = QUELLE.read_text(encoding="utf-8")
    if text.count(ALT) != 1:
        print("ROT  Anker nicht eindeutig (%d)" % text.count(ALT))
        return 1
    tmp = tempfile.mkdtemp(prefix="gp-acpsock-")
    try:
        env = dict(os.environ)
        env["CARGO_TARGET_DIR"] = str(Path(tmp) / "ziel")
        env["PATH"] = f"{Path(CARGO).parent}:{env.get('PATH', '')}"
        try:
            QUELLE.write_text(text.replace(ALT, NEU, 1), encoding="utf-8")
            p = subprocess.run(
                [CARGO, "test", "--locked", "-p", "chimera-gateway",
                 "--test", "acp_aufruf", "socket_tuer_ohne_positivliste_bleibt_zu"],
                cwd=RUST, env=env, capture_output=True, text=True, timeout=1800,
            )
        finally:
            QUELLE.write_text(text, encoding="utf-8")
        aus = (p.stdout or "") + (p.stderr or "")
        if p.returncode != 0 and "socket_tuer_ohne_positivliste_bleibt_zu" in aus:
            print("ok   Riegel ausgebaut -> Test rot an der erwarteten Stelle")
            print("Gegenprobe: 1/1 rot")
            return 0
        print("ROT  Verfaelschung nicht erkannt (rc=%d)" % p.returncode)
        for z in aus.splitlines():
            if "panicked" in z or "FAILED" in z:
                print("       " + z.strip())
        return 1
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
