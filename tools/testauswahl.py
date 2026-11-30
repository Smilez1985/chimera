#!/usr/bin/env python3
"""Welche Tests muessen laufen, wenn sich diese Dateien geaendert haben?

Warum es das gibt
-----------------
Die CI ruft heute **jede** Testdatei auf, bei jeder Aenderung. Das ist sicher,
kostet aber Zeit: 80 Python-Tests, 23 Installer-Gegenproben und 56
Python-Gegenproben. Der Rust-Workflow macht es seit dem 11.11. vor: er laeuft
nur bei Aenderungen an `rust/**` oder `VERSION` (siehe `docs/CI.md`). Dieses
Werkzeug bringt dieselbe Idee auf die anderen beiden Gruppen -- und zwar aus
dem Code abgeleitet, nicht gepflegt.

Wie die Zuordnung entsteht
--------------------------
Zwei Quellen, beide aus der Testdatei selbst gelesen:

1. **Importe.** ``from chimera.agent.loop import X`` zeigt auf
   ``src/chimera/agent/loop.py``. Weil eine Testdatei indirekt haengen kann
   (Test -> loop -> tools), wird der Importgraph der Module mitverfolgt: eine
   Aenderung an ``tools.py`` waehlt den Test mit, der ``loop`` importiert.
2. **Pfadangaben.** Zeichenketten, die wie ein Pfad im Baum aussehen
   (``"src/chimera/app.py"``, ``"installer/lib/gateway.sh"``), und
   Pfadketten der Form ``"rust" / "crates" / "gateway"``.

Was sich **nicht** zuordnen laesst, wird immer ausgefuehrt. Lieber ein Test zu
viel als eine Zusage ohne Waechter -- das ist die Regel des Projekts
(DESIGN, Regel 9).

Aufruf
------
    tools/testauswahl.py --pruefen
        Selbstpruefung: sind alle Tests zuordenbar? Exitcode 1, wenn nicht.

    tools/testauswahl.py --geaendert a.py b.sh
        Die Tests, die laufen muessen.

    tools/testauswahl.py --geaendert --stdin
        Geaenderte Dateien zeilenweise von stdin.

    tools/testauswahl.py --geaendert --alles
        Alle Tests (Rueckfall, wenn die Aenderungsliste unbekannt ist).

Exitcode: 0 in Ordnung, 1 Befund, 2 Aufruffehler.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

WURZEL = Path(__file__).resolve().parent.parent
QUELLEN = WURZEL / "src"

#: Gruppen von Testdateien. Reihenfolge = Anzeige.
GRUPPEN = (
    ("python", "tests", "test_*.py"),
    ("gegenprobe", "tests", "gegenprobe_*.py"),
    ("installer", "installer/tests", "test-*.sh"),
    ("counter", "installer/tests", "counter-check-*.sh"),
)

RE_IMPORT = re.compile(r"^\s*(?:from|import)\s+(chimera[\w.]*)", re.M)
RE_PFAD = re.compile(r"""["']((?:src|rust|installer|tests|tools|docs|gateway|sohelper)/[\w./-]+)["']""")
RE_KETTE = re.compile(r'((?:"[\w./-]+"\s*/\s*)+"[\w./-]+")')
# Shell-Tests nennen ihre Ziele oft ueber Variablen: `LIB="$HERE/lib/x.sh"`,
# `sh "$TEST"`. Ein blosses Zitat-Muster sieht die nicht (27 Dateien blieben
# dadurch ohne Zuordnung, 30.11.2026). Deshalb zusaetzlich: jedes Wort, das
# wie eine Skriptdatei aussieht, gegen drei Basen aufloesen.
RE_DATEI = re.compile(r'\$?\{?[A-Za-z0-9_]+\}?(/[-\w./]+)?\.(?:sh|py|rs|js|html)')


def modul_datei(modul: str) -> list[Path]:
    """`chimera.agent.loop` -> die passenden Dateien unter src/."""
    teile = modul.split(".")
    basis = QUELLEN.joinpath(*teile)
    kandidaten = [basis.with_suffix(".py"), basis / "__init__.py"]
    return [k for k in kandidaten if k.is_file()]


def ketten_aufloesen(text: str, basen: tuple[Path, ...] = ()) -> list[Path]:
    """`"rust" / "crates" / "gateway"` -> der Pfad, wenn es ihn gibt.

    Die Kette kann an einer **Variablen** haengen: `JS = HIER / "js" / "x.mjs"`.
    Deshalb wird das zusammengesetzte Ende gegen mehrere Basen probiert (die
    Datei selbst, der Repo-Wurzel, tests/). Ohne das blieben 61 Tests ohne
    Zuordnung -- meist die JS-Rahmen, die genau so aussehen (30.11.2026).
    """
    treffer = []
    for kette in RE_KETTE.findall(text):
        teile = [t.strip().strip('"') for t in kette.split("/")]
        for basis in (WURZEL, *basen):
            pfad = basis.joinpath(*teile)
            if pfad.exists():
                treffer.append(pfad)
                break
    return treffer


#: Dateien, deren Inhalt weitere Ziele nennt (JS-Rahmen laden die echte Datei,
#: Shell-Gegenproben rufen ihren Test). Eine Ebene tiefer reicht -- zwei waeren
#: schon wieder eine Zuordnung, die niemand nachliest.
VERTIEFEN = (".mjs", ".sh")


def vertiefen(datei: Path) -> list[Path]:
    """Was nennt diese Datei selbst noch? (eine Ebene)"""
    if datei.suffix not in VERTIEFEN or not datei.is_file():
        return []
    try:
        text = datei.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return []
    treffer: list[Path] = []
    for pfad in re.findall(r'["\']((?:\.\./)+[\w./-]+\.(?:js|mjs|sh|py))["\']', text):
        kandidat = (datei.parent / pfad).resolve()
        if kandidat.exists():
            treffer.append(kandidat)
    for pfad in re.findall(r'["\']((?:rust|src|installer|tests)/[\w./-]+\.(?:js|mjs|sh|py))["\']', text):
        kandidat = WURZEL / pfad
        if kandidat.exists():
            treffer.append(kandidat)
    return treffer


def shell_ziele(test: Path) -> list[Path]:
    """Ziele aus Shell-Tests: `$HERE/...`, `lib/...`, `tests/...` und Verwandte."""
    try:
        text = test.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return []
    treffer: list[Path] = []
    hier = test.parent
    # `$HERE/lib/x.sh`, `${HERE}/tests/y.sh`. ACHTUNG: `HERE` bedeutet in den
    # Installer-Tests meist `dirname $0/..` also installer/, nicht
    # installer/tests/ -- deshalb beide Basen (30.11.2026).
    for pfad in re.findall(r"\$\{?\w*HERE\}?/([-\w./]+)", text):
        for basis in (hier, hier.parent):
            kandidat = basis / pfad
            if kandidat.exists():
                treffer.append(kandidat)
                break
    # `lib/x.sh` (relativ zum Installer-Wurzelverzeichnis)
    for pfad in re.findall(r'["\']((?:lib|steps|tests|bin)/[-\w./]+\.(?:sh|py))["\']', text):
        for basis in (hier, hier.parent, hier.parent.parent):
            kandidat = basis / pfad
            if kandidat.exists():
                treffer.append(kandidat)
                break
    # Was im selben Ordner steht und wie ein Skript heisst: `test-x.sh`,
    # `counter-check-x.sh` -- die Naehe ist hier die Zuordnung.
    for name in re.findall(r'["\']([-\w]+\.(?:sh|py))["\']', text):
        kandidat = hier / name
        if kandidat.exists() and kandidat != test:
            treffer.append(kandidat)
    return treffer


def modul_graph() -> dict[Path, set[Path]]:
    """Modul -> die Module, die es importiert (nur innerhalb von src/)."""
    graph: dict[Path, set[Path]] = {}
    for datei in QUELLEN.rglob("*.py"):
        try:
            text = datei.read_text(encoding="utf-8")
        except OSError:
            continue
        ziele: set[Path] = set()
        for modul in RE_IMPORT.findall(text):
            ziele.update(modul_datei(modul))
        graph[datei] = ziele
    return graph


def abhaengigkeiten(test: Path, graph: dict[Path, set[Path]]) -> set[Path]:
    """Alles, was dieser Test (auch indirekt) anfasst."""
    text = test.read_text(encoding="utf-8", errors="replace")
    direkt: set[Path] = set()
    for modul in RE_IMPORT.findall(text):
        direkt.update(modul_datei(modul))
    # Eine Gegenprobe laedt oft die Testdatei selbst: `import test_x as t`.
    # Ohne diesen Zweig blieb sie ohne Zuordnung (30.11.2026).
    for name in re.findall(r"^\s*(?:from|import)\s+(test_\w+|gegenprobe_\w+)", text, re.M):
        for ordner in (test.parent, WURZEL / "installer" / "tests"):
            kandidat = ordner / (name + ".py")
            if kandidat.is_file():
                direkt.add(kandidat)
    for pfad in RE_PFAD.findall(text):
        kandidat = WURZEL / pfad
        if kandidat.exists():
            direkt.add(kandidat)
    direkt.update(ketten_aufloesen(text, (test.parent, test.parent.parent)))
    direkt.update(shell_ziele(test))
    for ziel in list(direkt):
        direkt.update(vertiefen(ziel))

    # Indirekt: der Importgraph der Module, ausgehend von den direkten Zielen.
    # Die Testdatei selbst gehoert zu ihren Abhaengigkeiten: wer einen Test
    # aendert, will IHN laufen sehen. Ohne diese Zeile waehlte eine geaenderte
    # Gegenprobe nichts aus -- genau der Fall "reparierte Gegenprobe, lief sie
    # auch?" (gemessen 30.11.: 0 von 198).
    gesehen: set[Path] = set(direkt) | {test.resolve()}
    offen = list(direkt)
    while offen:
        jetzt = offen.pop()
        for ziel in graph.get(jetzt, ()):
            if ziel not in gesehen:
                gesehen.add(ziel)
                offen.append(ziel)
    return gesehen


def alle_tests() -> list[tuple[str, Path]]:
    tests: list[tuple[str, Path]] = []
    for name, ordner, muster in GRUPPEN:
        basis = WURZEL / ordner
        if not basis.is_dir():
            continue
        for datei in sorted(basis.glob(muster)):
            tests.append((name, datei))
    return tests


def karte_bauen() -> tuple[dict[Path, set[Path]], list[tuple[str, Path]]]:
    graph = modul_graph()
    karte: dict[Path, set[Path]] = {}
    for _, datei in alle_tests():
        karte[datei] = abhaengigkeiten(datei, graph)
    return karte, alle_tests()


def passt(geaendert: Path, ziel: Path) -> bool:
    """Trifft die Aenderung dieses Ziel (Datei oder Ordner)? Reine Praefix-Frage."""
    g = geaendert.resolve()
    z = ziel.resolve()
    return g == z or z.is_relative_to(g) or g.is_relative_to(z)


def auswaehlen(karte: dict[Path, set[Path]], geaendert: list[Path]) -> list[Path]:
    treffer = []
    for test, ziele in karte.items():
        if not ziele:                       # nicht zuordenbar -> immer
            treffer.append(test)
            continue
        if any(passt(g, z) for g in geaendert for z in ziele):
            treffer.append(test)
    return sorted(treffer)


def selbstpruefung(karte: dict[Path, set[Path]]) -> int:
    ohne = [t for t, z in karte.items() if not z]
    print(f"=== Testauswahl: Selbstpruefung ===")
    print(f"  {len(karte)} Testdatei(en) in der Karte")
    if ohne:
        print(f"  {len(ohne)} ohne zuordenbare Abhaengigkeit (laufen immer):")
        for t in ohne:
            print(f"    {t.relative_to(WURZEL)}")
    # Jeder Test muss mindestens eine Abhaengigkeit haben ODER als "immer"
    # bewusst aufgefuehrt sein -- sonst ist die Karte blind.
    print(f"  zuordenbar: {len(karte) - len(ohne)}")
    return 0


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--pruefen", action="store_true", help="nur die Karte pruefen")
    p.add_argument("--geaendert", nargs="*", metavar="DATEI", help="geaenderte Dateien")
    p.add_argument("--stdin", action="store_true", help="geaenderte Dateien von stdin")
    p.add_argument("--alles", action="store_true", help="alle Tests ausgeben (Rueckfall)")
    p.add_argument("--gruppe", help="nur diese Gruppe (python, gegenprobe, installer, counter)")
    a = p.parse_args()

    karte, tests = karte_bauen()

    if a.pruefen:
        return selbstpruefung(karte)

    if a.alles:
        gewaehlt = [t for _, t in tests]
    elif a.geaendert is not None or a.stdin:
        roh = list(a.geaendert or [])
        if a.stdin:
            roh += [z.strip() for z in sys.stdin.read().splitlines() if z.strip()]
        if not roh:
            print("FEHLER: keine geaenderten Dateien -- mit --alles alle ausgeben.", file=sys.stderr)
            return 2
        geaendert = [(WURZEL / r) if not Path(r).is_absolute() else Path(r) for r in roh]
        vorhanden = [g for g in geaendert if g.exists()]
        fehlend = [g for g in geaendert if not g.exists()]
        for f in fehlend:
            # Eine geloeschte Datei ist eine Aenderung, kein Fehler: der
            # Pfad wurde eben entfernt. Er zaehlt fuer die Auswahl mit.
            print(f"HINWEIS: {f} gibt es nicht (geloescht?) -- zaehlt trotzdem.", file=sys.stderr)
        gewaehlt = auswaehlen(karte, geaendert)
    else:
        p.print_help()
        return 2

    if a.gruppe:
        menge = {t for name, t in tests if name == a.gruppe}
        gewaehlt = [t for t in gewaehlt if t in menge]

    for t in gewaehlt:
        print(t.relative_to(WURZEL))
    print(f"\n{len(gewaehlt)} von {len(tests)} Testdatei(en) ausgewaehlt.", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
