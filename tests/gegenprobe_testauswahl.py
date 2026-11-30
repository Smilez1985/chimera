#!/usr/bin/env python3
"""Gegenprobe zu tools/testauswahl.py.

Das Werkzeug ist gefaehrlich, wenn es zu WENIG auswaehlt: die CI ist dann
gruen, und niemand hat gemessen. Jede Verfaelschung hier nimmt dem Werkzeug
eine Faehigkeit weg -- der Selbsttest muss an der erwarteten Stelle rot werden.

Aufruf: python3 tests/gegenprobe_testauswahl.py
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HIER = Path(__file__).resolve().parent
ROOT = HIER.parent
TOOL = ROOT / "tools" / "testauswahl.py"
TEST = HIER / "test_testauswahl.py"

MUTATIONEN = [
    # 1. Der indirekte Import faellt weg: eine Aenderung an tools.py zieht den
    #    Agenten-Test dann nicht mehr mit -- und das faellt niemandem auf.
    ("kein-importgraph",
     "    while offen:\n        jetzt = offen.pop()\n        for ziel in graph.get(jetzt, ()):",
     "    while offen and False:\n        jetzt = offen.pop()\n        for ziel in graph.get(jetzt, ()):",
     "Aenderung an agent/tools.py zieht den Agenten-Test"),
    # 2. Tests ohne Zuordnung laufen NICHT immer -- dann verschwinden sie
    #    stillschweigend aus jeder Auswahl.
    ("unzuordenbar-nicht-immer",
     "        if not ziele:                       # nicht zuordenbar -> immer\n            treffer.append(test)\n            continue",
     "        if not ziele:\n            continue",
     "die immer laufenden sind es genau"),
    # 3. Praefix-Vergleich kaputt: Aenderungen an einem Ordner ziehen nichts mehr.
    ("praefix-aus",
     "    return g == z or z.is_relative_to(g) or g.is_relative_to(z)",
     "    return g == z",
     "Aenderung an lib/common.sh zieht einen Test, der sie laedt"),
    # 3b. Die Testdatei zaehlt nicht zu sich selbst -- eine geaenderte
    #     Gegenprobe waehlt dann nichts aus (der Fehler vom 30.11.).
    ("test-ist-nicht-selbst-abhaengigkeit",
     "    gesehen: set[Path] = set(direkt) | {test.resolve()}",
     "    gesehen: set[Path] = set(direkt)",
     "geaenderte Gegenprobe waehlt sich selbst"),
    # 4. Shell-Ziele weg: die Installer-Tests verlieren ihre Zuordnung und
    #    laufen dann zwar immer -- aber die Auswahl ist blind fuer sie.
    ("shell-ziele-aus",
     "    direkt.update(shell_ziele(test))",
     "    pass",
     "die immer laufenden sind es genau"),
]


def lauf(mutation: Path) -> int:
    umg = dict(os.environ)
    umg["PYTHONPATH"] = "src"
    umg["CHIMERA_TESTAUSWAHL_TOOL"] = str(mutation)
    return subprocess.run([sys.executable, str(TEST)], cwd=str(ROOT),
                          capture_output=True, text=True, env=umg).returncode


def main() -> int:
    print("=== Gegenprobe Testauswahl ===")
    if lauf(TOOL) != 0:
        print("  FAIL  schon der unveraenderte Stand ist rot -- Gegenprobe misst nichts")
        return 1
    print("  ok    unveraendert gruen")

    # Der Selbsttest muss das veraenderte Werkzeug laden. Er liest den Pfad aus
    # der Umgebung -- dafuer braucht er eine Zeile, die es noch nicht gibt.
    quelle = TEST.read_text(encoding="utf-8")
    if "CHIMERA_TESTAUSWAHL_TOOL" not in quelle:
        neu = quelle.replace(
            'TOOL = ROOT / "tools" / "testauswahl.py"',
            'TOOL = Path(os.environ.get("CHIMERA_TESTAUSWAHL_TOOL")\n'
            '            or ROOT / "tools" / "testauswahl.py")')
        neu = neu.replace("import importlib.util", "import importlib.util\nimport os")
        TEST.write_text(neu, encoding="utf-8")
        print("  ok    Selbsttest auf CHIMERA_TESTAUSWAHL_TOOL vorbereitet")

    rot = 0
    with tempfile.TemporaryDirectory() as td:
        for name, alt, neu, erwartet in MUTATIONEN:
            text = TOOL.read_text(encoding="utf-8")
            if alt not in text:
                print(f"  FAIL  {name}: Muster steht nicht im Werkzeug")
                rot += 1
                continue
            mut = Path(td) / f"{name}.py"
            mut.write_text(text.replace(alt, neu, 1), encoding="utf-8")
            p = subprocess.run([sys.executable, str(TEST)], cwd=str(ROOT),
                               capture_output=True, text=True,
                               env={**os.environ, "PYTHONPATH": "src",
                                    "CHIMERA_TESTAUSWAHL_TOOL": str(mut)})
            if p.returncode != 0 and erwartet in p.stdout:
                print(f"  ok    {name} -> rot an \"{erwartet}\"")
            else:
                print(f"  FAIL  {name}: nicht rot an \"{erwartet}\" (rc={p.returncode})")
                for z in p.stdout.splitlines():
                    if "FAIL" in z:
                        print("        " + z.strip())
                rot += 1
    print(f"\nGegenprobe: {len(MUTATIONEN) - rot}/{len(MUTATIONEN)} rot")
    return 0 if rot == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
