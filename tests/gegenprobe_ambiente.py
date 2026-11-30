"""Gegenprobe: Der Zufall nimmt sich wieder die Systemzustände.

Vier Verfälschungen an einer **Kopie** des Quellbaums (`CHIMERA_SRC`). Jede
stellt einen Zustand wieder her, den smilez am 25.11.2026 ausdrücklich
abgeschafft hat:

1. **Der Filler sperrt wieder** (`Face._haelt` ignoriert das Kennzeichen) —
   dann bleibt `JOINT` stehen, wenn `denkt` hereinkommt.
2. **Nach dem Filler bleibt er stehen** (kein Rücksprung auf `IDLE`).
3. **Morgens darf wieder Musik kommen** (Fenster verbreitert) — die Bestellung
   sagt: morgens Kaffee und Joint, abends Joint und Bong.
4. **Die Ruhezeit wird ignoriert** (jeder Takt dürfte) — dann raucht das Gerät
   im 30-s-Takt.

Aufruf: python3 tests/gegenprobe_ambiente.py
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
TEST = HIER / "test_ambiente.py"

VERFAELSCHUNGEN = [
    # Vorher sperrte der Filler, weil er zum **Agentengesicht** wurde
    # (`set_by_name`). Genau das stellt diese Verfälschung wieder her — und
    # die Prüfung „Filler wird nicht zum Agentengesicht" muss fallen.
    (
        "der Filler wird wieder zum Agentengesicht",
        "src/chimera/agent/face.py",
        "        self.state.set_mood(mood, hard=False)\n        self._filler = True",
        "        self.state.set_mood(mood, hard=False)\n        self._agent_mood = str(mood.get(\"name\") or \"\")\n        self._filler = True",
    ),
    # Die Zusage heisst im Test heute "nach dem Zustand wieder IDLE": der
    # Filler wird beendet, der Ruhezustand kommt zurueck. Bleibt die
    # Wiederherstellung weg, faellt genau diese Pruefung -- nicht mehr
    # "nach dem Filler bleibt er stehen", das war die alte Formulierung.
    (
        "wartet zeigt nicht mehr den Ruhezustand [Pruefung: nach dem Zustand wieder IDLE]",
        "src/chimera/agent/face.py",
        # Anker 30.11.: die Bedingung hat einen zweiten Teil bekommen
        # (`and not zustand_zeigt`) -- die alte Zeichenkette passte nicht mehr,
        # die Verfaelschung griff nicht und die Gegenprobe meldete "Stelle
        # fehlt" statt zu pruefen.
        # GEMESSEN 30.11.: die Wiederherstellung gibt es zweimal
        # (`_filler_beenden` und `_ablauf`), und "wartet" ist seit dem
        # Sprechgesicht eine eigene Ausnahme -- beide Anker zu entfernen
        # brach keine Zusage, die Verfaelschung blieb gruen. Eine
        # Verfaelschung, die nichts kaputt macht, ist keine Gegenprobe.
        # Geprueft wird die Zusage dort, wo der Test sie sieht: die
        # wartet-Ausnahme selbst.
        '    "wartet": ("IDLE",),',
        '    "wartet": ("WORK",),',
    ),
    (
        "morgens kommt wieder Musik",
        "src/chimera/agent/ambiente.py",
        '    (5, 11, {"COFFEE": 1.0, "JOINT": 0.5}),',
        '    (5, 11, {"COFFEE": 1.0, "JOINT": 0.5, "MUSIC": 0.3}),',
    ),
    (
        "die Ruhezeit wird ignoriert",
        "src/chimera/agent/ambiente.py",
        "        if jetzt < self._faellig:\n            return None",
        "        if False:\n            return None",
    ),
]


def lauf(src: Path) -> int:
    env = dict(os.environ, CHIMERA_SRC=str(src))
    p = subprocess.run([sys.executable, str(TEST)], capture_output=True,
                       text=True, env=env, timeout=300)
    return p.returncode


def main() -> int:
    print("=== Gegenprobe: Zustände haben Vorrang, Zufall nur im Idle ===")
    if lauf(ROOT / "src") != 0:
        print("  FAIL  schon der unveränderte Baum fällt durch — Gegenprobe misst nichts")
        return 1
    gescheitert = 0
    with tempfile.TemporaryDirectory(prefix="gp-amb-") as tmp:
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
