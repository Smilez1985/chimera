"""Gegenprobe: Das Gesicht rechnet weiter, obwohl es niemand sieht.

Drei Verfälschungen an einer Kopie von `anzeige.js`
(`CHIMERA_ANZEIGE_JS`):

1. **Die Sichtbarkeit wird in `_runde` nicht mehr geprüft** — dann holt der
   Takt weiter Bilder, auch wenn das Gesicht aus dem Bild gescrollt oder der
   Reiter versteckt ist. Das ist der Zustand vor dem 25.11.2026.
2. **Der Beobachter hält den Takt nicht an** — `_imBild` wird zwar gesetzt,
   der laufende Zeitgeber aber weiterlaufen gelassen. Die Anzeige sähe
   richtig aus, der Pi rechnete trotzdem.
3. **`disconnectedCallback` meldet den Beobachter nicht ab** — nach einem
   Reiterwechsel bliebe ein Beobachter auf einem Element, das niemand mehr
   sieht, und der Abruf liefe in einem versteckten Reiter weiter.

Aufruf: python3 tests/gegenprobe_anzeige_sichtbarkeit.py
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
JS = HIER / "js" / "anzeige_sichtbarkeit.mjs"
QUELLE = ROOT / "rust/crates/gateway/web/module/anzeige/anzeige.js"

VERFAELSCHUNGEN = [
    (
        "Sichtbarkeit wird in _runde nicht geprueft",
        "    if (!this.laeuft || document.hidden || this._imBild === false) return;",
        "    if (!this.laeuft) return;",
    ),
    (
        "Beobachter haelt den Takt nicht an",
        "          if (sichtbar) this._weiter(0); else clearTimeout(this._takt);",
        "          if (sichtbar) this._weiter(0);",
    ),
    (
        "Beobachter wird beim Abmelden nicht getrennt",
        "    if (this._beobachter) { this._beobachter.disconnect(); this._beobachter = null; }",
        "    this._beobachter = null;",
    ),
]


def lauf(datei: Path) -> int:
    env = dict(os.environ, CHIMERA_ANZEIGE_JS=str(datei))
    p = subprocess.run([os.environ.get("NODE", "node"), str(JS)],
                       capture_output=True, text=True, env=env, timeout=120)
    return p.returncode


def main() -> int:
    if not shutil.which(os.environ.get("NODE", "node")):
        print("uebersprungen: node fehlt -- nicht geprueft")
        return 0
    print("== Grundlauf (unveraendert, muss gruen sein)")
    if lauf(QUELLE) != 0:
        print("GEGENPROBE UNBRAUCHBAR: schon die echte Datei ist rot")
        return 2
    print("  ok    unveraendert gruen")

    text = QUELLE.read_text(encoding="utf-8")
    rot = 0
    with tempfile.TemporaryDirectory() as tmp:
        for i, (name, alt, neu) in enumerate(VERFAELSCHUNGEN, 1):
            if text.count(alt) != 1:
                print(f"  FAIL  Stelle {i} nicht eindeutig ({text.count(alt)}x): {name}")
                return 1
            ziel = Path(tmp) / f"anzeige-{i}.js"
            ziel.write_text(text.replace(alt, neu, 1), encoding="utf-8")
            if lauf(ziel) != 0:
                rot += 1
                print(f"  ok    {i}/{len(VERFAELSCHUNGEN)} {name} -- Test wurde rot")
            else:
                print(f"  FAIL  {i}/{len(VERFAELSCHUNGEN)} {name} -- Test blieb gruen")
    print(f"\n{rot}/{len(VERFAELSCHUNGEN)} Verfaelschungen rot")
    return 0 if rot == len(VERFAELSCHUNGEN) else 1


if __name__ == "__main__":
    sys.exit(main())
