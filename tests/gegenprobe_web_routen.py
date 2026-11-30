"""Gegenprobe: den Modul-Routen-Abgleich wirklich brechen.

Zwei Verfälschungen an einer **Kopie** des Repo-Ausschnitts:

1. Ein Weg wird im Gateway umbenannt (`"bild"` → `"bild_neu"`) — genau der
   Fehler, der am 13.11. die Erinnerung stumm gemacht hat (`freigaben_lesen`
   gegen `freigabe_lesen`).
2. Der Verteiler verliert den Zweig für ein Modul — dann landet jeder Aufruf
   des Moduls bei „nicht gefunden".

Beide müssen `tests/test_web_routen.py` rot machen. Sonst prüft der Test nur
sich selbst.

Aufruf: python3 tests/gegenprobe_web_routen.py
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
TEST = HIER / "test_web_routen.py"

def weg_mutieren(text: str) -> tuple[str, str] | None:
    """Einen Wegnamen suchen, der im Gateway **genau einmal** steht.

    Warum berechnet und nicht fest geschrieben: der alte Anker
    `("GET", "bild") =>` hat die Umstellung des Verteilers auf `(post, was)`
    nicht mitgemacht — die Gegenprobe meldete seitdem "Stelle nicht gefunden"
    und bewies nichts (30.11.2026). Ein Name, der genau einmal vorkommt, ist
    dagegen unabhaengig davon, wie die Route gebaut wird: wird er umbenannt,
    findet der Test ihn nirgends mehr und wird rot.
    """
    import re
    from pathlib import Path
    js = sorted((ROOT / "rust/crates/gateway/web/module").rglob("*.js"))
    namen = set()
    for f in js:
        for m in re.finditer(r"/api/([a-z]+)/([a-z_-]+)", f.read_text(errors="replace")):
            namen.add(m.group(2))
    for n in sorted(namen):
        if text.count('"%s"' % n) == 1:
            return ('"%s"' % n, '"%s_umbenannt"' % n)
    return None


MUTATIONEN = [
    # (Name, alt, neu) — der erste Eintrag wird zur Laufzeit berechnet, siehe
    # `weg_mutieren`. Hier steht nur der Platzhalter.
    ("verteiler-verliert-zweig",
     '        (_, p) if p.starts_with("/api/anzeige/") => anzeige_api(z, a, &p["/api/anzeige/".len()..]),\n',
     ''),
]


def lauf(wurzel: Path) -> int:
    env = dict(os.environ, CHIMERA_ROOT_TEST=str(wurzel))
    p = subprocess.run([sys.executable, str(TEST)], capture_output=True,
                       text=True, env=env, timeout=300)
    return p.returncode


def kopiere(ziel: Path) -> None:
    """Nur, was der Test liest — der ganze Baum waere unnoetig teuer."""
    (ziel / "rust/crates/gateway").mkdir(parents=True, exist_ok=True)
    shutil.copytree(ROOT / "rust/crates/gateway/web/module",
                    ziel / "rust/crates/gateway/web/module")
    (ziel / "rust/crates/gateway/src").mkdir(parents=True, exist_ok=True)
    shutil.copy2(ROOT / "rust/crates/gateway/src/web.rs",
                 ziel / "rust/crates/gateway/src/web.rs")


def main() -> int:
    print("== Grundlauf (unverändert, muss grün sein)")
    with tempfile.TemporaryDirectory() as tmp:
        w = Path(tmp)
        kopiere(w)
        if lauf(w) != 0:
            print("GEGENPROBE UNBRAUCHBAR: schon der unveränderte Baum ist rot")
            return 2
        print("  ok    unverändert grün")

    # Die erste Verfaelschung wird aus dem heutigen Code abgeleitet.
    with tempfile.TemporaryDirectory() as tmp:
        w = Path(tmp)
        kopiere(w)
        beispiel = (w / "rust/crates/gateway/src/web.rs").read_text()
    berechnet = weg_mutieren(beispiel)
    if berechnet is None:
        print("  FEHLT weg-umbenannt-im-gateway: kein Wegename mit genau einem Vorkommen")
        return 2
    mutationen = [("weg-umbenannt-im-gateway", *berechnet)] + list(MUTATIONEN)

    rot = 0
    for name, alt, neu in mutationen:
        with tempfile.TemporaryDirectory() as tmp:
            w = Path(tmp)
            kopiere(w)
            ziel = w / "rust/crates/gateway/src/web.rs"
            text = ziel.read_text()
            if alt not in text:
                print(f"  FEHLT {name}: Stelle nicht gefunden")
                return 2
            ziel.write_text(text.replace(alt, neu, 1))
            if lauf(w) == 0:
                print(f"  GRUEN (schlecht): {name}")
            else:
                rot += 1
                print(f"  rot (gut): {name}")

    print(f"\n== {rot} von {len(mutationen)} Verfälschungen machen den Test rot")
    return 0 if rot == len(mutationen) else 1


if __name__ == "__main__":
    sys.exit(main())
