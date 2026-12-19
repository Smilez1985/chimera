"""Gegenprobe zum Auslagern (Action.OFFLOAD) in `tests/test_agent.py` (19.12.2026).

Zusage: Grosse Werkzeugmeldungen wandern in eine Datei neben `verlauf.jsonl`,
im Fenster bleibt ein Verweis; nichts wird geloescht. Verfaelschung: `_offload`
gibt 0 zurueck und tut nichts -> der Test muss an der erwarteten Stelle rot
werden. Geprüft in einer Kopie von `src/` (CHIMERA_SRC).

Aufruf: python3 tests/gegenprobe_auslagern.py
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
LOOP = "chimera/agent/loop.py"
ANKER = "        if anzahl:\n            log.info(\"Auslagern: %d Werkzeugmeldungen nach %s\", anzahl, ziel)\n        return anzahl\n"


def lauf(src: Path) -> tuple[int, str]:
    env = dict(os.environ, CHIMERA_SRC=str(src))
    p = subprocess.run([sys.executable, str(TEST)], capture_output=True,
                       text=True, env=env, timeout=600)
    return p.returncode, (p.stdout or "") + (p.stderr or "")


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="gp-auslagern-") as tmp:
        kopie = Path(tmp) / "src"
        shutil.copytree(SRC, kopie)
        rc, aus = lauf(kopie)
        if rc != 0:
            print("ROT  Grundlauf schon rot — Gegenprobe nicht aussagekräftig")
            print(aus[-600:])
            return 1
        print("ok   unverändert grün")

        p = kopie / LOOP
        s = p.read_text(encoding="utf-8")
        if s.count(ANKER) != 1:
            print("ROT  Anker nicht eindeutig (%d Treffer)" % s.count(ANKER))
            return 1
        p.write_text(s.replace(ANKER, "        return 0\n", 1), encoding="utf-8")
        rc, aus = lauf(kopie)
        if rc == 0:
            print("ROT  Verfälschte Fassung blieb grün — Zusage nicht geprüft")
            return 1
        if "eine Meldung ausgelagert" in aus:
            print("ok   rot an der erwarteten Stelle: eine Meldung ausgelagert")
            return 0
        print("ROT  rot, aber nicht an der erwarteten Stelle:")
        for z in aus.splitlines():
            if "FAIL" in z:
                print("      ", z.strip())
                break
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
