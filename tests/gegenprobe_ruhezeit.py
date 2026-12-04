"""Gegenprobe: Die Ruhezeit nimmt jeden Wert an.

Zwei Verfälschungen an einer **Kopie** des Quellbaums (`CHIMERA_SRC`):

1. **Die Grenze 1–120 fällt weg** (`minuten_pruefen` nimmt alles, was sich in
   eine Zahl wandeln lässt) — dann liesse sich die Ruhezeit auf 0 oder 5000
   Minuten stellen, und der Filler käme nie oder im Sekundentakt.
2. **Das Werkzeug ordnet nicht** bzw. schreibt gar nicht — hier: es setzt nur
   die erste Grenze und ignoriert `bis`; dann bleibt die Spanne auf dem alten
   Wert stehen, obwohl das Werkzeug Erfolg meldet.

Aufruf: python3 tests/gegenprobe_ruhezeit.py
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
TEST = HIER / "test_ruhezeit.py"

VERFAELSCHUNGEN = [
    (
        "die Grenze 1–120 fällt weg",
        "src/chimera/render/einstellungen.py",
        "    if not (FILLER_MIN_GRENZE <= n <= FILLER_MAX_GRENZE):\n        return None",
        "    if False:\n        return None",
    ),
    # Der Anker ist nach dem Umbau vom 04.12. (Sperre und Standzeit im selben
    # Werkzeug) der Aufruf in der Schleife: der alte Anker
    # ('ok2, meldung = ...') traf nichts mehr, die Verfaelschung lief ins Leere.
    (
        "das Werkzeug ignoriert die Sperre je Ausdruck",
        "src/chimera/agent/tools.py",
        "            ok, meldung = rt.setzen(feld, zahl)",
        "            ok, meldung = (True, 'uebersprungen')",
    ),
    (
        "ohne Angabe nennt das Werkzeug nur die Ruhezeit",
        "src/chimera/agent/tools.py",
        "        if not (str(von).strip() or str(sperre).strip() or str(sekunden).strip()):",
        "        if not str(von).strip():",
    ),
]


def lauf(src: Path) -> int:
    env = dict(os.environ, CHIMERA_SRC=str(src))
    p = subprocess.run([sys.executable, str(TEST)], capture_output=True,
                       text=True, env=env, timeout=300)
    return p.returncode


def main() -> int:
    print("=== Gegenprobe: Ruhezeit bleibt in ihren Grenzen ===")
    if lauf(ROOT / "src") != 0:
        print("  FAIL  schon der unveränderte Baum fällt durch — Gegenprobe misst nichts")
        return 1
    gescheitert = 0
    with tempfile.TemporaryDirectory(prefix="gp-ruhe-") as tmp:
        for i, (name, datei, alt, neu) in enumerate(VERFAELSCHUNGEN):
            ziel = Path(tmp) / f"src{i}"
            shutil.copytree(ROOT / "src", ziel)
            pfad = ziel / Path(datei).relative_to("src")
            text = pfad.read_text()
            if alt not in text:
                print(f"  FAIL  Verfälschung {i + 1} greift nicht ({name}): Stelle fehlt")
                gescheitert += 1
                continue
            pfad.write_text(text.replace(alt, neu, 1))
            rc = lauf(ziel)
            if rc == 0:
                print(f"  FAIL  Verfälschung {i + 1} blieb grün ({name})")
                gescheitert += 1
            else:
                print(f"  ok    Verfälschung {i + 1} wird erkannt ({name})")
    if gescheitert:
        print(f"  FAIL  {gescheitert} Verfälschung(en) wurden nicht erkannt")
        return 1
    print("  0 FAIL")
    return 0


if __name__ == "__main__":
    sys.exit(main())
