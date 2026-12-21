"""Gegenprobe zu `rust/crates/gateway/tests/neustart_subprozess.rs` (21.12.2026).

Der Subprozess-Test belegt: `POST /api/status/neustart` mit `chimera-gateway`
beendet das Gateway mit **Exitcode 3** (systemd `Restart=on-failure`).
Bliebe er grün, wenn der Thread den falschen Code nimmt, bewiese er nichts.

Verfälschung in einer Kopie des Gateway-Baums (eigenes `CARGO_TARGET_DIR`,
die gute Quelle wird im finally zurückgeschrieben):

  exit(3) → exit(0): der Knopf beendet den Prozess mit "Erfolg" -- systemd
  wuerde NICHT neu starten (`Restart=on-failure`).

Nur ein Fall, weil ein Bau je Mutante ~1 Minute kostet. Ohne cargo
uebersprungen (rc 0, nicht grün).

Aufruf: python3 tests/gegenprobe_neustart_subprozess.py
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
QUELLE = RUST / "crates" / "gateway" / "src" / "web.rs"
CARGO = os.environ.get("CARGO") or str(Path.home() / ".cargo" / "bin" / "cargo")

ALT = "        std::process::exit(3);\n"
NEU = "        std::process::exit(0);  // verfaelscht: Erfolg statt Neustart\n"


def main() -> int:
    if not Path(CARGO).exists():
        print("uebersprungen: kein cargo")
        return 0
    text = QUELLE.read_text(encoding="utf-8")
    if text.count(ALT) != 1:
        print("ROT  Anker nicht eindeutig (%d)" % text.count(ALT))
        return 1
    # Kein TemporaryDirectory: dessen Aufraeumen bricht auf diesem Dateisystem
    # gern ab ("Directory not empty" -- das Bau-Ziel ist noch beschaeftigt).
    # Aufgeraeumt wird von Hand und ohne Fehlerpflicht; ein Rest in /tmp ist
    # harmloser als ein Abbruch vor dem Urteil.
    tmp = tempfile.mkdtemp(prefix="gp-neustart-")
    try:
        env = dict(os.environ)
        env["CARGO_TARGET_DIR"] = str(Path(tmp) / "ziel")
        env["PATH"] = f"{Path(CARGO).parent}:{env.get('PATH', '')}"
        try:
            QUELLE.write_text(text.replace(ALT, NEU, 1), encoding="utf-8")
            p = subprocess.run(
                [CARGO, "test", "--locked", "-p", "chimera-gateway",
                 "--test", "neustart_subprozess"],
                cwd=RUST, env=env, capture_output=True, text=True, timeout=1800,
            )
        finally:
            QUELLE.write_text(text, encoding="utf-8")
        aus = (p.stdout or "") + (p.stderr or "")
        if p.returncode != 0 and "Exitcode 3" in aus:
            print("ok   exit(3)→exit(0): Test rot an der erwarteten Stelle (Exitcode 3)")
            print("Gegenprobe: 1/1 rot")
            return 0
        print("ROT  Verfaelschung nicht erkannt (rc=%d)" % p.returncode)
        for z in aus.splitlines():
            if "panicked" in z or "Exitcode" in z:
                print("       " + z.strip())
        return 1
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
