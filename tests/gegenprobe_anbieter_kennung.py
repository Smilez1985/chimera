"""Gegenprobe zu `tests/js/anbieter_kennung.mjs` (Regel 9).

Fuenf Zusagen der Kennungs-Ableitung werden in einer Kopie des Moduls
verfaelscht; der JS-Test muss an der erwarteten Stelle rot werden. Die echte
Datei bleibt unberuehrt (`CHIMERA_ANBIETER_JS` zeigt auf die Kopie).

Die Zusagen, die hier wirklich brechen muessen:

1. Umlaute werden ausgeschrieben, nicht verschluckt ("Änderung" darf nicht
   zu "nderung" werden).
2. Ein Trenner am Ende bleibt nichts stehen ("Test-" und "Test " ergeben
   dieselbe Kennung).
3. Hoechstens 32 Zeichen — `daten::id_gueltig` laesst nichts Laengeres durch.
4. Kein Trenner vorn.
5. Leerzeichen trennt, statt eine ungueltige Kennung mit Leerzeichen zu
   erzeugen.

Ohne `node` ist die Gegenprobe **uebersprungen**, nicht gruen.

Aufruf: python3 tests/gegenprobe_anbieter_kennung.py
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HIER = Path(__file__).resolve().parent
JS_MODUL = HIER.parent / "rust" / "crates" / "gateway" / "web" / "module" / "anbieter" / "anbieter.js"
HARNESS = HIER / "js" / "anbieter_kennung.mjs"

# Je Mutation: Name, Muster, Ersatz, Pruefpunkt im JS-Test (der `warum`-Text).
MUTATIONEN = [
    (
        "umlaut-verschluckt",
        '.replace(/\u00e4/g, "ae")',
        '.replace(/\u00e4/g, "")',
        "Umlaute werden ausgeschrieben",
    ),
    (
        "trenner-am-ende-bleibt",
        'return s.replace(/-+$/, "");',
        "return s;",
        "Trenner am Ende faellt weg",
    ),
    (
        "keine-kuerzung",
        "if (s.length > 32) s = s.slice(0, 32);",
        "if (false) s = s.slice(0, 32);",
        "hoechstens 32 Zeichen",
    ),
    (
        "fuehrender-trenner-bleibt",
        '.replace(/^-+/, "")',
        '.replace(/^/, "")',
        "kein Trenner vorn",
    ),
    (
        "leerzeichen-bleibt",
        '.replace(/[^a-z0-9]+/g, "-")',
        '.replace(/[^a-z0-9 ]+/g, "-")',
        "Leerzeichen wird zum Trenner",
    ),
]


def lauf(quelle: Path | None) -> subprocess.CompletedProcess:
    env = dict(os.environ)
    if quelle is not None:
        env["CHIMERA_ANBIETER_JS"] = str(quelle)
    return subprocess.run(
        ["node", str(HARNESS)], capture_output=True, text=True, timeout=120, env=env
    )


def main() -> int:
    if not shutil.which("node"):
        print("=== Gegenprobe Kennungs-Ableitung ===")
        print("  uebersprungen: node nicht vorhanden -- nicht geprueft")
        return 0

    pass_ = fail = 0

    def ok(m: str) -> None:
        nonlocal pass_
        pass_ += 1
        print(f"  ok    {m}")

    def bad(m: str) -> None:
        nonlocal fail
        fail += 1
        print(f"  FAIL  {m}")

    print("=== Gegenprobe Kennungs-Ableitung ===")

    basis = lauf(None)
    if basis.returncode == 0:
        ok("unveraendert gruen")
    else:
        bad("unveraendert schon rot -- Gegenprobe nicht aussagekraeftig")
        print(basis.stdout[-800:])

    original = JS_MODUL.read_text(encoding="utf-8")
    with tempfile.TemporaryDirectory() as tmp:
        for name, muster, ersatz, pruefpunkt in MUTATIONEN:
            if muster not in original:
                bad(f"{name}: Muster nicht gefunden")
                continue
            kopie = Path(tmp) / f"{name}.js"
            kopie.write_text(original.replace(muster, ersatz, 1), encoding="utf-8")
            p = lauf(kopie)
            if p.returncode == 0:
                bad(f"{name}: Test blieb gruen")
                continue
            treffer = [z for z in p.stdout.splitlines() if z.strip().startswith("FAIL")]
            if any(pruefpunkt in z for z in treffer):
                ok(f"{name}: rot bei '{pruefpunkt}'")
            else:
                bad(f"{name}: rot, aber nicht bei '{pruefpunkt}'")
                print("\n".join(treffer[:4]))

    print(f"\nErgebnis: {pass_} ok, {fail} FAIL")
    return 1 if fail else 0


if __name__ == "__main__":
    sys.exit(main())
