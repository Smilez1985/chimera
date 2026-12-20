"""Gegenprobe zu `tests/test_agent.py` — Kontextfüllstand und Zwangs-Verdichten
(20.12.2026).

Zusage: Bei einem vollen Kontext wird verdichtet; hilft das nicht (zu kurzer
Verlauf, eine einzelne Nachricht größer als das Fenster), wird gesagt statt
gesendet — kein Modellaufruf über das Fenster. Und `_belegte_tokens` zählt
Systemtext und Werkzeugschemas mit.

Jede Verfälschung läuft in einer **Kopie** von `src/` (CHIMERA_SRC zeigt
darauf); der Test muss an der erwarteten Stelle rot werden.

Aufruf: python3 tests/gegenprobe_kontextvoll.py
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

MUTATIONEN = [
    (
        "zwang-entfernt",
        '''                    action = self._check_context(_conn, system)
                    if action is Action.COMPACT:
                        action = Action.EXHAUSTED''',
        "                    action = Action.OK",
        "erzwungen: kein Modellaufruf bei Überlauf",
    ),
    (
        "systemtext-faellt-raus",
        '''        if system:
            n += estimate_tokens([{"role": "system", "content": system}])''',
        '''        if False:
            n += estimate_tokens([{"role": "system", "content": system}])''',
        "Systemtext fehlt",
    ),
    (
        "woerterbuch-nicht-gespeichert",
        """                abl.woerterbuch_schreiben(tabelle, getattr(self.history, "sid", None))""",
        """                pass""",
        "Datei fehlt/leer",
    ),
    (
        "schemas-fallen-raus",
        '''        if getattr(self, "_nativ", False):
            try:
                n += len(json.dumps(self.tools.schemas(), ensure_ascii=False)) // 3''',
        '''        if False:
            try:
                n += len(json.dumps(self.tools.schemas(), ensure_ascii=False)) // 3''',
        "Schemas fehlen",
    ),
]


def lauf(src: Path) -> tuple[int, str]:
    env = dict(os.environ, CHIMERA_SRC=str(src), PYTHONDONTWRITEBYTECODE="1")
    p = subprocess.run([sys.executable, str(TEST)], capture_output=True,
                       text=True, env=env, timeout=600)
    return p.returncode, (p.stdout or "") + (p.stderr or "")


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="gp-kontextvoll-") as tmp:
        kopie = Path(tmp) / "src"
        shutil.copytree(SRC, kopie)
        rc, aus = lauf(kopie)
        if rc != 0:
            print("ROT  Grundlauf schon rot — Gegenprobe nicht aussagekräftig")
            print(aus[-600:])
            return 1
        print("ok   unverändert grün")

        gut = schlecht = 0
        for name, alt, neu, punkt in MUTATIONEN:
            p = kopie / LOOP
            s = p.read_text(encoding="utf-8")
            if s.count(alt) != 1:
                print("ROT  %s: Anker nicht eindeutig (%d)" % (name, s.count(alt)))
                schlecht += 1
                continue
            p.write_text(s.replace(alt, neu, 1), encoding="utf-8")
            rc, aus = lauf(kopie)
            p.write_text(s, encoding="utf-8")           # zurücksetzen
            if rc != 0 and punkt in aus and ("FAIL" in aus):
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
