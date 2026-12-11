"""Gegenprobe zu `tests/js/konten_anzeige.mjs` (Regel 9).

Jede Zusage der Guthaben- und Verbrauchsanzeige wird in einer **Kopie** des
Moduls verfaelscht; der JS-Test muss an der erwarteten Stelle rot werden. Die
echte Datei bleibt unberuehrt (`CHIMERA_KONTEN_JS` zeigt auf die Kopie).

Gelesen wird die **Meldung**, nicht nur der Rueckgabecode: Ein Test, der aus
zwei Gruenden rot ist, belegt keinen von beiden (GLOBAL, 05.12.2026).

Ohne `node` ist die Gegenprobe **uebersprungen**, nicht gruen.

Aufruf: python3 tests/gegenprobe_konten_anzeige.py
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HIER = Path(__file__).resolve().parent
JS_MODUL = (HIER.parent / "rust" / "crates" / "gateway" / "web" / "module"
            / "konten" / "konten.js")
HARNESS = HIER / "js" / "konten_anzeige.mjs"

# Je Mutation: Name, Muster, Ersatz, Pruefpunkt im JS-Test.
# Die Muster kommen je genau **einmal** im Modul vor (vor dem Schreiben
# gezaehlt) -- ein Muster, das mehrfach steht, trifft sonst eine zufaellige
# Stelle und der Test bleibt gruen (Architekturregel 9a).
MUTATIONEN = [
    (
        "euro-in-klammern-verschwindet",
        'return e === "—" ? roh : roh + " (" + e + ")";',
        "return roh;",
        "Original vorn, Euro in Klammern",
    ),
    (
        "gesamt-ohne-kurs-erfunden",
        "if (a.summe_euro !== undefined && a.summe_euro !== null) {",
        "if (true) {",
        "fehlender Kurs wird benannt",
    ),
    (
        "kein-guthaben-mit-tabelle",
        "const pools = a.pools || [];",
        'const pools = a.pools || [{ waehrung: "?", gesamt: 0 }];',
        "keine Tabelle ohne Pools",
    ),
    (
        "fehlergrund-verschluckt",
        'const h = a.hinweis || (a.fehler && a.fehler.text) || "";',
        'const h = a.hinweis || "";',
        "der Grund wird gezeigt",
    ),
    (
        "balken-immer-voll",
        'f.style.width = Math.max(2, Math.round((menge / groesste) * 100)) + "%";',
        'f.style.width = "100%";',
        "kleinerer Tag mit kleinerem Balken",
    ),
    (
        "kurszeile-ohne-grund",
        'ziel.textContent = "Kurse: keine (" + grund + "). Betraege stehen ohne Euro-Wert da.";',
        'ziel.textContent = "Kurse: keine.";',
        "ohne Tabelle steht der Grund",
    ),
    (
        # Erste Fassung mutierte `r.tag || []` -- das greift nicht, weil der
        # Test `tag: []` liefert (leere Liste ist truthy). Der Befund stand
        # als "Test blieb gruen"; die Mutation war tot, nicht der Test.
        "verbrauch-ohne-daten-leer",
        "if (!tage.length) {",
        "if (false) {",
        "ohne Daten steht 'noch kein Verbrauch'",
    ),
    (
        "veraltet-als-neu",
        "      marke.className = a.veraltet ? \"alt\" : \"klein\";",
        '      marke.className = "klein";',
        "Marke ist als alt gezeichnet",
    ),
    (
        "unbekannt-als-gut",
        '    } else if (zustand === "kein_guthaben_noetig") {',
        '    } else if (false) {',
        "Ollama: Zustand wird benannt",
    ),
]


def lauf(quelle: Path | None) -> subprocess.CompletedProcess:
    env = dict(os.environ)
    if quelle is not None:
        env["CHIMERA_KONTEN_JS"] = str(quelle)
    return subprocess.run(
        ["node", str(HARNESS)], capture_output=True, text=True, timeout=180, env=env
    )


def main() -> int:
    if not shutil.which("node"):
        print("=== Gegenprobe Konten-Anzeige ===")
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

    print("=== Gegenprobe Konten-Anzeige ===")

    basis = lauf(None)
    if basis.returncode == 0:
        ok("unveraendert gruen")
    else:
        bad("unveraendert schon rot -- Gegenprobe nicht aussagekraeftig")
        print(basis.stdout[-800:])

    original = JS_MODUL.read_text(encoding="utf-8")
    with tempfile.TemporaryDirectory() as tmp:
        for name, muster, ersatz, pruefpunkt in MUTATIONEN:
            # Trefferzahl zaehlen: mehr als einer hiesse, die Ersetzung trifft
            # eine beliebige Stelle und der Test bliebe aus dem falschen Grund
            # gruen.
            treffer_zahl = original.count(muster)
            if treffer_zahl == 0:
                bad(f"{name}: Muster nicht gefunden (Umbau? neu fassen)")
                continue
            if treffer_zahl > 1:
                bad(f"{name}: Muster steht {treffer_zahl}x -- nicht eindeutig")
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
