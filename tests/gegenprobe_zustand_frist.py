"""Gegenprobe zu `tests/test_zustand_frist.py` (Zustands-Frist, 21.12.2026).

Zwei Verfälschungen in einer Kopie von `src/` (CHIMERA_SRC zeigt darauf):

1. `zustand_stufe` gibt immer `None` zurück — die Frist greift nie, der
   letzte Ausdruck bliebe für immer stehen.
2. `Agent._state` schreibt den Fortschritt nicht fort — die Uhr stünde,
   und nach der Frist wäre jeder Zustand „hängt".

Aufruf: python3 tests/gegenprobe_zustand_frist.py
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
TEST = HIER / "test_zustand_frist.py"
APP = "chimera/app.py"
LOOP = "chimera/agent/loop.py"

MUTATIONEN = [
    (
        "frist-wirkt-nie",
        '''    if jetzt - letzter_fortschritt <= ZUSTAND_FRIST_S:
        return None
    return "wartet"''',
        '''    if jetzt - letzter_fortschritt <= ZUSTAND_FRIST_S:
        return None
    return None''',
        "einen Schritt über der Frist: wartet",
    ),
    (
        "fortschritt-bleibt-stehen",
        '''        self._fortschritt = _t.monotonic()
        if self.on_state:''',
        '''        if self.on_state:''',
        "kein Fortschritt gesetzt",
    ),
]


def lauf(src: Path) -> tuple[int, str]:
    env = dict(os.environ, CHIMERA_SRC=str(src), PYTHONDONTWRITEBYTECODE="1")
    p = subprocess.run([sys.executable, str(TEST)], capture_output=True,
                       text=True, env=env, timeout=300)
    return p.returncode, (p.stdout or "") + (p.stderr or "")


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="gp-frist-") as tmp:
        kopie = Path(tmp) / "src"
        shutil.copytree(SRC, kopie)
        rc, aus = lauf(kopie)
        if rc != 0:
            print("ROT  Grundlauf schon rot — Gegenprobe nicht aussagekräftig")
            print(aus[-800:])
            return 1
        print("ok   unverändert grün")

        gut = schlecht = 0
        for name, alt, neu, punkt in MUTATIONEN:
            datei = kopie / (APP if "frist" in name else LOOP)
            s = datei.read_text(encoding="utf-8")
            if s.count(alt) != 1:
                print("ROT  %s: Anker nicht eindeutig (%d)" % (name, s.count(alt)))
                schlecht += 1
                continue
            datei.write_text(s.replace(alt, neu, 1), encoding="utf-8")
            rc, aus = lauf(kopie)
            datei.write_text(s, encoding="utf-8")
            if rc != 0 and ("FAIL" in aus) and punkt in aus:
                print("ok   %s → rot an „%s“" % (name, punkt))
                gut += 1
            else:
                print("ROT  %s: nicht rot an „%s“ (rc=%d)" % (name, punkt, rc))
                for z in aus.splitlines():
                    if "FAIL" in z:
                        print("       " + z.strip())
                schlecht += 1
        print("Gegenprobe: %d/%d rot, %d grün geblieben"
              % (gut, len(MUTATIONEN), schlecht))
        return 0 if schlecht == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
