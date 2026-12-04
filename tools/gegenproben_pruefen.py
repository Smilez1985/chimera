#!/usr/bin/env python3
"""Prüft, ob die Anker der Gegenproben noch im Quelltext stehen.

Warum es das gibt: Eine Gegenprobe verfälscht eine Stelle im Quelltext und
erwartet, dass ein Test rot wird. Findet sie ihre Stelle nicht mehr — nach
einem Umbau, einer Umbenennung, einer verschobenen Zeile —, dann läuft sie
**ins Leere**. Sie meldet dann entweder „Stelle nicht gefunden" (noch gut)
oder, wenn sie es verschluckt, stillen Erfolg. Am 04.12.2026 waren es vier
solche Fälle an einem Tag; gefunden wurden sie alle zufällig.

Dieses Werkzeug prüft **nur die Anker**, nicht die Wirkung: es sagt, ob jede
Verfälschung ihre Stelle im heutigen Quelltext genau einmal trifft. Ob die
Mutation danach wirklich rot macht, kann nur der Lauf zeigen — dafür gibt es
die Gegenproben selbst.

Aufruf:
    python3 tools/gegenproben_pruefen.py            # Bericht
    python3 tools/gegenproben_pruefen.py --still    # nur Befunde, rc 1
    python3 tools/gegenproben_pruefen.py --wurzel <dir>   # anderer Baum

Rückgabe: 0 = alle Anker eindeutig, 1 = mindestens ein Befund,
          2 = Werkzeug selbst unbrauchbar (nichts gefunden).

**Nicht laufen lassen, während eine Shell-Gegenprobe läuft.** Die mutiert den
echten Quelltext; dieses Werkzeug meldet den gerade verfälschten Anker dann
als tot (am 04.12.2026 erlebt: „CPU: Rueckwaertszaehler erlaubt" — der Lauf
war noch unterwegs). In der CI ist das kein Problem: dort laufen nur die
Python-Tests, und die arbeiten auf Kopien.
"""

from __future__ import annotations

import ast
import re
import shlex
import sys
from pathlib import Path

HIER = Path(__file__).resolve().parent
ROOT = HIER.parent


_BASEN = ("", "src", "tests")


def loese(pfad: str) -> Path | None:
    """Eine Datei finden, egal ob sie ab Repo-Wurzel, `src/` oder `tests/` steht.

    Die Skripte sind hier nicht einheitlich: die einen nennen
    `chimera/provider/gateway.py` (relativ zu `src/`), die anderen
    `src/chimera/...`. Beides muss aufgehen, sonst meldet das Werkzeug
    einen toten Anker, der in Wahrheit lebt.
    """
    for basis in _BASEN:
        kandidat = (ROOT / basis / pfad) if basis else (ROOT / pfad)
        if kandidat.is_file():
            return kandidat
    return None


def quelle(pfad: str) -> str | None:
    """Der Text einer Zieldatei, oder None, wenn es sie nicht gibt."""
    ziel = loese(pfad)
    if ziel is None:
        return None
    return ziel.read_text(encoding="utf-8", errors="replace")


def treffer(text: str, anker: str) -> int:
    return text.count(anker)


# --- Python-Gegenproben ---------------------------------------------------
def eintraege_python(datei: Path) -> list[tuple[str, str | None, str]]:
    """(name, zieldatei, anker) aus den Verfälschungs-Listen eines Skripts.

    Gesucht wird jede Zuweisung auf Modulebene, deren Wert eine Liste von
    Tupeln aus String-Literalen ist — die Namen der Listen sind historisch
    gewachsen (VERFAELSCHUNGEN, MUTATIONEN, …), deshalb nicht festgenagelt.
    """
    baum = ast.parse(datei.read_text(encoding="utf-8", errors="replace"))
    aus: list[tuple[str, str | None, str]] = []
    for knoten in baum.body:
        if not isinstance(knoten, (ast.Assign, ast.AnnAssign)):
            continue
        wert = knoten.value
        if not isinstance(wert, (ast.List, ast.Tuple)):
            continue
        for element in wert.elts:
            if not isinstance(element, (ast.Tuple, ast.List)):
                continue
            teile = element.elts
            if len(teile) < 3 or not all(isinstance(t, ast.Constant) for t in teile):
                continue
            texte = [t.value for t in teile]
            if not all(isinstance(t, str) for t in texte):
                continue
            # Die Formen sind gewachsen, nicht vereinbart:
            #   (name, datei, anker, ersatz)   -- 4 Felder mit Pfad
            #   (name, anker, ersatz)          -- 3 Felder ohne Pfad
            #   (name, anker, ersatz, zweck)   -- 4 Felder, aber Feld 2 ist
            #                                     Quelltext, kein Pfad
            # Unterschieden wird deshalb am Inhalt, nicht an der Anzahl:
            # ein existierender Pfad in Feld 2 heisst "Datei", alles andere
            # heisst "hier steht der Anker".
            if loese(texte[1]) is not None:
                aus.append((texte[0], texte[1], texte[2]))
            else:
                aus.append((texte[0], None, texte[1]))
    return aus


# --- Shell-Gegenproben ----------------------------------------------------
_AUFRUF = re.compile(r"^\s*mutiere2?\s+(.*)$")


def eintraege_shell(datei: Path) -> list[tuple[str, str | None, str]]:
    """(name, None, anker) aus `mutiere "name" '<alt>' '<neu>'`-Aufrufen.

    Ein Argument kann **über mehrere Zeilen** stehen (ein Literal mit
    Zeilenumbruch). Deshalb wird ein Aufruf so lange verlängert, bis
    `shlex.split` ihn lesen kann — Zeile für Zeile zu schneiden hat beim
    ersten Anlauf genau daran gescheitert ("nicht lesbar").
    """
    zeilen = datei.read_text(encoding="utf-8", errors="replace").splitlines()
    aus: list[tuple[str, str | None, str]] = []
    i = 0
    while i < len(zeilen):
        m = _AUFRUF.match(zeilen[i])
        if not m:
            i += 1
            continue
        stueck = m.group(1)      # nur die Angaben, nicht das Wort "mutiere"
        teile = None
        for _extra in range(0, 12):
            try:
                teile = shlex.split(stueck)
                break
            except ValueError:
                if i + 1 >= len(zeilen):
                    break
                i += 1
                naechste = zeilen[i]
                # Zwei verschiedene Fortsetzungen:
                #   Zeile endet auf "\\"  -> Shell-Fortsetzung, wird zu Leerraum
                #   sonst                 -> offenes Anfuehrungszeichen, der
                #                            echte Zeilenumbruch gehoert INS
                #                            Literal (erster Anlauf: hier wurde
                #                            ein Leerzeichen eingesetzt und
                #                            damit jeder mehrzeilige Anker
                #                            "tot" gemeldet).
                if stueck.rstrip().endswith("\\"):
                    stueck = stueck.rstrip()[:-1].rstrip() + " " + naechste.strip()
                else:
                    stueck = stueck + "\n" + naechste
        if teile is None or len(teile) < 3:
            aus.append((f"Zeile {i + 1}: nicht lesbar", None, ""))
            i += 1
            continue
        # mutiere2 hat zwei Anker-Paare: (name, alt1, neu1, alt2, neu2).
        aus.append((teile[0], None, teile[1]))
        if len(teile) >= 5:
            aus.append((teile[0] + " (2. Stelle)", None, teile[3]))
        i += 1
    return aus


_PFAD = re.compile(r"[\w./-]+\.(?:rs|py|mjs|js|html|sh)\b")


def zieldateien_shell(datei: Path) -> list[Path]:
    """Alle Quelldateien, die ein Shell-Skript nennt.

    Die Skripte nennen ihre Zieldatei je nach Alter `F=…`, `DATEI=…`,
    `D=`/`W=` oder lokal in einer Funktion (`f="…rs"`). Deshalb gilt: jedes
    Pfad-Literal mit Quelltext-Endung, das relativ zum Skript oder zur
    Repo-Wurzel als Datei existiert, ist ein Kandidat. Geprüft wird dann,
    ob der Anker in **genau einer** dieser Dateien steht — das ist die
    Aussage, die zählt.
    """
    aus: list[Path] = []
    text = datei.read_text(encoding="utf-8", errors="replace")
    for m in _PFAD.finditer(text):
        roh = m.group(0)
        for basis in (datei.parent, ROOT):
            kandidat = (basis / roh).resolve()
            if kandidat.is_file() and kandidat not in aus:
                aus.append(kandidat)
                break
    return aus


_ENDUNGEN = (".py", ".rs", ".js", ".mjs", ".html")
_index: dict[Path, str] | None = None


def index() -> dict[Path, str]:
    """Alle Quelldateien unter `src/` und `rust/crates/` — einmal gelesen."""
    global _index
    if _index is not None:
        return _index
    _index = {}
    for basis in (ROOT / "src", ROOT / "rust" / "crates", ROOT / "tools"):
        for pfad in basis.rglob("*"):
            if pfad.is_file() and pfad.suffix in _ENDUNGEN and "target" not in pfad.parts:
                _index[pfad] = pfad.read_text(encoding="utf-8", errors="replace")
    return _index


def skript_dateien(datei: Path) -> list[Path]:
    """Quelldateien, die ein Python-Skript selbst nennt (JS=, DATEI=, …)."""
    aus: list[Path] = []
    text = datei.read_text(encoding="utf-8", errors="replace")
    for m in re.finditer(r"[\w./-]+\.(?:rs|py|mjs|js|html)\b", text):
        roh = m.group(0)
        for basis in (ROOT, ROOT / "tests"):
            kandidat = (basis / roh).resolve()
            if kandidat.is_file() and kandidat not in aus:
                aus.append(kandidat)
                break
    return aus


def main() -> int:
    global ROOT
    still = "--still" in sys.argv
    if "--wurzel" in sys.argv:
        # Fuer die Gegenprobe dieses Werkzeugs: ein kleiner Baum, der nur aus
        # einer Gegenprobe und ihrer Zieldatei besteht.
        ROOT = Path(sys.argv[sys.argv.index("--wurzel") + 1]).resolve()

    pythons = sorted((ROOT / "tests").glob("gegenprobe_*.py"))
    shells = sorted((ROOT / "rust").glob("gegenprobe-*.sh"))
    if not pythons and not shells:
        print("FEHLER: keine Gegenproben gefunden — Werkzeug unbrauchbar")
        return 2

    befund = 0
    geprueft = 0
    for datei in pythons:
        rel = datei.relative_to(ROOT)
        try:
            eintraege = eintraege_python(datei)
        except SyntaxError as exc:
            print(f"  BEFUND  {rel}: nicht lesbar ({exc})")
            befund += 1
            continue
        for name, ziel, anker in eintraege:
            geprueft += 1
            if ziel is None:
                # Erst die Datei, die das Skript selbst nennt — das ist die
                # Aussage, die gemeint ist. Nur wenn es keine gibt, im Baum
                # suchen (und dann muss es genau eine sein).
                eigene = skript_dateien(datei)
                if len(eigene) == 1:
                    n = treffer(eigene[0].read_text(encoding="utf-8", errors="replace"), anker)
                    if n == 0:
                        print(f"  TOT     {rel}: '{name}' — Anker steht nicht in "
                              f"{eigene[0].relative_to(ROOT)}")
                        befund += 1
                    elif n > 1:
                        print(f"  MEHRDEUTIG {rel}: '{name}' — {n}x in "
                              f"{eigene[0].relative_to(ROOT)}")
                        befund += 1
                    continue
                wo = [str(p.relative_to(ROOT)) for p, t in index().items() if anker in t]
                if not wo:
                    print(f"  TOT     {rel}: '{name}' — Anker steht in keiner "
                          f"Quelldatei ({len(index())} durchsucht)")
                    befund += 1
                elif len(wo) > 1:
                    print(f"  MEHRDEUTIG {rel}: '{name}' — in {len(wo)} Dateien: "
                          + ", ".join(wo[:3]))
                    befund += 1
                continue
            text = quelle(ziel)
            if text is None:
                print(f"  BEFUND  {rel}: '{name}' zielt auf fehlende Datei {ziel}")
                befund += 1
                continue
            n = treffer(text, anker)
            if n == 0:
                print(f"  TOT     {rel}: '{name}' — Anker steht nicht mehr in {ziel}")
                befund += 1
            elif n > 1:
                print(f"  MEHRDEUTIG {rel}: '{name}' — {n}x in {ziel}")
                befund += 1

    for datei in shells:
        rel = datei.relative_to(ROOT)
        eintraege = eintraege_shell(datei)
        ziele = zieldateien_shell(datei)
        if not ziele:
            print(f"  BEFUND  {rel}: keine Zieldatei (F=…) gefunden")
            befund += 1
            continue
        for name, _unbenutzt, anker in eintraege:
            geprueft += 1
            if not anker:
                print(f"  BEFUND  {rel}: '{name}'")
                befund += 1
                continue
            zahlen = {z.name: treffer(z.read_text(encoding="utf-8", errors="replace"), anker)
                      for z in ziele if z.is_file()}
            gesamt = sum(zahlen.values())
            if not zahlen:
                print(f"  BEFUND  {rel}: Zieldatei(en) fehlen: "
                      + ", ".join(str(z) for z in ziele))
                befund += 1
                continue
            if gesamt == 0:
                print(f"  TOT     {rel}: '{name}' — Anker steht in keiner der "
                      f"{len(zahlen)} Zieldateien")
                befund += 1
            elif gesamt > 1:
                wo = ", ".join(f"{z}: {n}" for z, n in zahlen.items() if n)
                print(f"  MEHRDEUTIG {rel}: '{name}' — {gesamt}x ({wo})")
                befund += 1

    if not still:
        print(f"\n{geprueft} Anker geprueft, {befund} Befund(e)")
        print("Hinweis: geprueft wird nur der ANKER. Ob die Mutation rot macht, "
              "zeigt allein der Lauf der Gegenprobe.")
    if befund:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
