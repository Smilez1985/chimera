"""Gegenprobe zu den Kontextschwellen in `tests/test_agent.py` (17.12.2026).

Zusage: Ein 32-K-Fenster (Ollama) verdichtet ab Rest 10 K — vorher stand dort
compact_at = 0, und Action.OFFLOAD ist nicht gebaut; der Verlauf wuchs bis
30.885 von 32.768 Token, ohne dass etwas griff.

Verfälschung (in einer Kopie von `src/`, CHIMERA_SRC zeigt darauf): für 32–64 K
gilt wieder compact_at = 0. Der Test muss an der erwarteten Stelle rot werden.

Aufruf: python3 tests/gegenprobe_kontextschwellen.py
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HIER = Path(__file__).resolve().parent
ROOT = HIER.parent
SRC = ROOT / "src"
TEST = HIER / "test_agent.py"
CTX = "chimera/agent/context.py"
ANKER = "            return cls(window, window - 10_000, window - 10_000, True)\n"


def lauf(src: Path) -> tuple[int, str]:
    env = dict(os.environ, CHIMERA_SRC=str(src))
    p = subprocess.run([sys.executable, str(TEST)], capture_output=True,
                       text=True, env=env, timeout=600)
    return p.returncode, (p.stdout or "") + (p.stderr or "")


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="gp-kontext-") as tmp:
        kopie = Path(tmp) / "src"
        shutil.copytree(SRC, kopie)
        rc, aus = lauf(kopie)
        if rc != 0:
            print("ROT  Grundlauf schon rot — Gegenprobe nicht aussagekräftig")
            print(aus[-600:])
            return 1
        print("ok   unverändert grün")

        p = kopie / CTX
        s = p.read_text(encoding="utf-8")
        if s.count(ANKER) != 1:
            print("ROT  Anker nicht eindeutig (%d Treffer)" % s.count(ANKER))
            return 1
        p.write_text(s.replace(ANKER, "            return cls(window, window - 10_000, 0, True)\n", 1),
                     encoding="utf-8")
        rc, aus = lauf(kopie)
        if rc == 0:
            print("ROT  Verfälschte Fassung blieb grün — Zusage nicht geprüft")
            return 1
        for punkt in ("32-K-Fenster verdichtet bei Rest 10 K",
                      "32-K-Fenster: ab 22 K wird verdichtet"):
            if punkt in aus:
                print("ok   rot an der erwarteten Stelle:", punkt)
                return 0
        print("ROT  rot, aber nicht an der erwarteten Stelle:")
        for z in aus.splitlines():
            if "FAIL" in z:
                print("      ", z.strip())
                break
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
