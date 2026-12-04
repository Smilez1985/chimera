"""Wächter: Die Anker der Gegenproben müssen im heutigen Quelltext stehen.

Eine Gegenprobe verfälscht eine Stelle im Quelltext und erwartet, dass ein
Test rot wird. Findet sie ihre Stelle nicht mehr — nach einem Umbau, einer
Umbenennung —, läuft sie ins Leere. Am 04.12.2026 waren es vier solche Fälle
an einem Tag, alle zufällig gefunden: einmal ein Anker, der nach einer
Umbenennung `&z.hash` → `&z.hash_kopie()` nichts mehr traf, einmal einer, der
nach dem Wechsel auf `saturating_sub` veraltet war.

Dieser Test ruft `tools/gegenproben_pruefen.py` über den echten Repo-Baum auf.
Er prüft **nur die Anker**, nicht die Wirkung: ob eine Mutation wirklich rot
macht, kann nur der Lauf der Gegenprobe zeigen. Was er verhindert, ist die
stille Variante — eine Verfälschung, die nichts verfälscht und trotzdem als
„nicht gefunden" durchgeht, weil niemand hinsieht.

Gegenprobe: `tests/gegenprobe_gegenproben_anker.py`.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

HIER = Path(__file__).resolve().parent
ROOT = HIER.parent
WERKZEUG = ROOT / "tools" / "gegenproben_pruefen.py"

#: Unter so vielen geprüften Ankern ist der Lauf verdächtig: entweder findet
#: das Werkzeug die Gegenproben nicht (falscher Ordner) oder es liest sie
#: nicht. Ein leeres Ergebnis wäre sonst dasselbe wie „alles gut".
MINDESTENS = 100


def main() -> int:
    print("=== Anker der Gegenproben ===")
    if not WERKZEUG.is_file():
        print(f"  FAIL  Werkzeug fehlt: {WERKZEUG}")
        return 1
    p = subprocess.run([sys.executable, str(WERKZEUG)],
                       capture_output=True, text=True, timeout=300)
    sys.stdout.write(p.stdout)
    sys.stdout.write(p.stderr)
    if p.returncode not in (0, 1):
        print(f"  FAIL  Werkzeug unbrauchbar (rc {p.returncode})")
        return 1
    geprueft = 0
    for zeile in p.stdout.splitlines():
        if " Anker geprueft" in zeile:
            try:
                geprueft = int(zeile.split()[0])
            except ValueError:
                geprueft = 0
    if geprueft < MINDESTENS:
        print(f"  FAIL  nur {geprueft} Anker geprueft -- das Werkzeug sieht "
              f"den Baum nicht (erwartet mindestens {MINDESTENS})")
        return 1
    if p.returncode != 0:
        print("  FAIL  ein NEUER Anker steht nicht mehr im Quelltext -- die "
              "betroffene Verfaelschung laeuft ins Leere. Ist der Befund "
              "beabsichtigt (Umbau), gehoert er in tools/gegenproben-befunde.txt; "
              "ist er es nicht, wird die Verfaelschung repariert.")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
