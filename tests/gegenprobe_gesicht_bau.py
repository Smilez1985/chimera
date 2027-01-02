"""Gegenprobe zu tests/test_gesicht_bau.py (02.01.2027).

Vier Zusagen des Gesichts-Baus, je eine Verfaelschung in einer Kopie von
`src/` (CHIMERA_SRC zeigt darauf); der Test muss an der ERWARTETEN Stelle rot
werden:

  gesichtbau.py  aus „fehlt/leer" wird „nie bauen"        -> „ohne moods.json: ja"
  gesichtbau.py  falscher Kanal (`haupt` statt `gesicht`) -> „Kanal heisst gesicht"
  face.py        eigene Zustandsnamen fallen weg          -> „eigener DENKT ..."
  app.py         Ablage-Pruefung vor dem Bau weg          -> „mit eigener Ablage: nichts zu tun"

Aufruf: python3 tests/gegenprobe_gesicht_bau.py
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
TEST = HIER / "test_gesicht_bau.py"

BAU = "chimera/gesichtbau.py"
FACE = "chimera/agent/face.py"
APP = "chimera/app.py"

MUTATIONEN = [
    ("braucht-bau-immer-nein", BAU,
     '''    try:
        if not p.exists():
            return True''',
     '''    try:
        if not p.exists():
            return False''',
     "ohne moods.json: ja"),
    ("falscher-kanal", BAU,
     '''session.ask(_auftrag(), Channel(KANALNAME, mode="text"))''',
     '''session.ask(_auftrag(), Channel("haupt", mode="text"))''',
     "Kanal heisst gesicht"),
    ("eigene-zustandsnamen-weg", FACE,
     '''        eigen = (what or "").upper()
        if eigen:
            e = self.moods.find(eigen)
            if e is not None and not e.protected:
                namen.append(eigen)''',
     '''        eigen = ""''',
     "eigener DENKT wird fuer denkt genommen"),
    ("ablage-pruefung-weg", APP,
     '''        if not gesichtbau.braucht_bau(self.home):
            log.info("Gesicht bauen: eigene Ausdruecke schon da — nichts zu tun")
            return False
''',
     "",
     "mit eigener Ablage: nichts zu tun"),
]


def kopiere(ziel: Path) -> None:
    shutil.copytree(SRC, ziel, dirs_exist_ok=True)


def lauf(cwd: Path) -> tuple[int, str]:
    env = dict(os.environ, CHIMERA_SRC=str(cwd), PYTHONDONTWRITEBYTECODE="1")
    r = subprocess.run([sys.executable, str(TEST)], cwd=str(HIER),
                       env=env, capture_output=True, text=True, timeout=300)
    return r.returncode, r.stdout + r.stderr


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="gp-gesicht-") as tmp:
        kopie = Path(tmp) / "src"
        kopiere(kopie)
        rc, aus = lauf(kopie)
        if rc != 0:
            print("ROT  Grundlauf schon rot — Gegenprobe nicht aussagekraeftig")
            print(aus[-800:])
            return 1
        print("ok   unveraendert gruen")

        gut = schlecht = 0
        for name, datei, alt, neu, punkt in MUTATIONEN:
            p = kopie / datei
            s = p.read_text(encoding="utf-8")
            if s.count(alt) != 1:
                print(f"ROT  {name}: Anker nicht eindeutig ({s.count(alt)})")
                schlecht += 1
                continue
            p.write_text(s.replace(alt, neu, 1), encoding="utf-8")
            try:
                rc, aus = lauf(kopie)
            finally:
                p.write_text(s, encoding="utf-8")
            if rc != 0 and f"FAIL  {punkt}" in aus:
                print(f"ok   {name} -> rot an {punkt!r}")
                gut += 1
            else:
                print(f"ROT  {name}: nicht rot an {punkt!r} (rc={rc})")
                for z in aus.splitlines():
                    if "FAIL" in z:
                        print("       " + z.strip())
                schlecht += 1
        print(f"\nGegenprobe: {gut}/{len(MUTATIONEN)} rot, {schlecht} offen")
        return 0 if schlecht == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
