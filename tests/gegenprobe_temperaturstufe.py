"""Gegenprobe zu `tests/test_temperaturstufe.py` (Temperaturkopplung, 21.12.2026).

Drei Verfälschungen in einer Kopie von `src/` (CHIMERA_SRC zeigt darauf):

1. `temperatur_stufe` liefert immer `ok` — die Stufe greift nie.
2. `temperatur_bremse` gibt den Bildabstand unverändert zurück — keine
   Drosselung (alles läuft weiter mit voller Bildrate).
3. `_show_intern` zeichnet auch bei `critical` ein neues Gesicht.

Aufruf: python3 tests/gegenprobe_temperaturstufe.py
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
TEST = HIER / "test_temperaturstufe.py"
AVATAR = "chimera/render/avatar.py"

MUTATIONEN = [
    (
        "stufe-immer-ok",
        '''    if celsius >= TEMP_CRIT_C:
        return "critical"
    if celsius >= TEMP_WARN_C:
        return "warn"
    return "ok"''',
        '''    return "ok"''',
        "genau an warn: warn",
    ),
    (
        "keine-bremse",
        '''    if stufe == "critical":
        return max(frame_time, TEMP_CRIT_S)
    if stufe == "warn":
        return max(frame_time, TEMP_WARN_S)
    return frame_time''',
        '''    return frame_time''',
        "warn: gedeckelt auf 0.25 s",
    ),
    (
        "critical-zeichnet-doch",
        '''            if (temperatur_stufe(self.cpu_temp) == "critical"
                    and self._letztes_gesicht is not None):''',
        '''            if (False and temperatur_stufe(self.cpu_temp) == "critical"
                    and self._letztes_gesicht is not None):''',
        "critical: KEIN neues Gesicht",
    ),
]


def lauf(src: Path) -> tuple[int, str]:
    env = dict(os.environ, CHIMERA_SRC=str(src), PYTHONDONTWRITEBYTECODE="1")
    p = subprocess.run([sys.executable, str(TEST)], capture_output=True,
                       text=True, env=env, timeout=300)
    return p.returncode, (p.stdout or "") + (p.stderr or "")


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="gp-tempstufe-") as tmp:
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
            datei = kopie / AVATAR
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
