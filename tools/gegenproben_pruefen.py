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


_BASEN = ("", "src", "tests", "rust", "rust/crates/gateway/src")


def loese(pfad: str) -> Path | None:
    """Eine Datei finden, egal ob sie ab Repo-Wurzel, `src/` oder `tests/` steht.

    Die Skripte sind hier nicht einheitlich: die einen nennen
    `chimera/provider/gateway.py` (relativ zu `src/`), die anderen
    `src/chimera/...`, die Rust-Gegenproben `crates/gateway/src/web.rs`
    (relativ zu `rust/`). Alles muss aufgehen, sonst meldet das Werkzeug
    einen toten Anker, der in Wahrheit lebt.
    """
    # Ein Anker kann mehrzeilig und lang sein -- `Path.is_file` wirft dann
    # OSError("Filename too long"). Was offensichtlich kein Pfad ist, wird
    # nicht gefragt.
    if len(pfad) > 300 or "\n" in pfad:
        return None
    for basis in _BASEN:
        kandidat = (ROOT / basis / pfad) if basis else (ROOT / pfad)
        try:
            if kandidat.is_file():
                return kandidat
        except OSError:
            continue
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
# Die Skripte nennen ihre Verfaelschung nicht einheitlich: `mutiere` (45x),
# `mut` (189x) und `mutation` (21x). Der erste Anlauf kannte nur `mutiere` --
# damit waren rund zwei Drittel aller Verfaelschungen ungeprueft, und das
# Werkzeug meldete trotzdem "0 Befunde" (am 04.12. erlebt: der Lauf von
# gegenprobe-daten.sh fand einen toten Anker, den das Werkzeug uebersah).
_AUFRUF = re.compile(r"^\s*(mutiere2?|mut|mutation)\s+(.*)$")


def shell_variablen(datei: Path) -> dict[str, str]:
    """Einfache Zuweisungen `NAME=wert` aus einem Shell-Skript.

    Die Skripte nennen ihre Zieldatei oft über eine Variable (`D=…`, dann
    `mut rest-verworfen "$D" 'alt' 'neu'`). Ohne diese Auflösung hielte das
    Werkzeug `$D` für den Anker und meldete ihn als tot.
    """
    aus: dict[str, str] = {}
    for m in re.finditer(r"^([A-Za-z_][A-Za-z0-9_]*)=(\S+)\s*$",
                         datei.read_text(encoding="utf-8", errors="replace"), re.M):
        aus[m.group(1)] = m.group(2).strip('"\'')
    return aus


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
        stueck = m.group(2)      # nur die Angaben, nicht das Wort davor
        funktion = m.group(1)    # mut / mutiere / mutiere2 / mutation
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
        # Manche Skripte uebergeben einen **sed-Ausdruck** statt (alt, neu):
        #   mutation stand-zeigt-token "$DATEI3" 's#"erlaubt": erlaubt,#...#'
        # Dann ist der Anker der Teil zwischen den Trennern.
        # **Ohne Regex**: `s(.)(.*?)\1(.*)` mit Backreference braucht bei
        # langen Zeilen exponentiell Zeit (am 04.12. lief das Werkzeug damit
        # in einen Timeout). Teilen am Trennzeichen ist linear.
        def sed_anker(t: str) -> str:
            if len(t) > 3 and t[0] == "s":
                stuecke = t[2:].split(t[1])
                if len(stuecke) >= 2:
                    anker = stuecke[0]
                    # Ein sed-Muster darf Regex sein. Fuer den Vergleich mit
                    # dem Quelltext zaehlt der Text: `^` heisst Zeilenanfang,
                    # `\|` heisst Alternative (dann genuegt ein Teil).
                    anker = anker.lstrip("^")
                    if "\\|" in anker:
                        anker = anker.split("\\|")[0]
                    return anker
            return t

        roh = list(teile)
        # Nur die Argumente, nie den Namen (er wird sonst zu "decar-n").
        teile = [teile[0]] + [sed_anker(t) for t in teile[1:]]
        # Wurde ein sed-Muster uebergeben, ist der "Anker" nur der Text davor:
        # Regex-Bedeutung (`^`, `\|`, `\(\|\\)`) laesst sich nicht
        # vollstaendig nachbilden. Solche Eintraege werden als **nicht
        # statisch pruefbar** gezaehlt, nicht als Befund -- ein falscher Alarm
        # kostet Vertrauen, eine benannte Luecke nicht.
        # **Nur die Argumente** pruefen, nicht den Namen: ein Name wie
        # "sidecar-nicht-ersetzt" beginnt mit "s" und wurde als sed-Muster
        # gelesen -- der Anker verschwand damit in "nicht pruefbar"
        # (am 04.12. aufgefallen: der Lauf von daten.sh meldete ihn, das
        # Werkzeug nicht).
        sed_form = any(t != r and len(r) > 3 and r[0] == "s"
                       for t, r in zip(teile[1:], roh[1:]))
        if sed_form:
            aus.append((teile[0], "sed", ""))
            i += 1          # ohne diesen Schritt lief die Schleife endlos
            continue
        vars_ = shell_variablen(datei)
        teile = [vars_.get(t[1:], t) if t.startswith("$") else t for t in teile]
        # Drei Formen sind im Umlauf:
        #   mut <name> '<alt>' '<neu>'                        (daten.sh)
        #   mut <name> "$D" '<alt>' '<neu>' '<testfilter>'    (wahl.sh)
        #   mutiere2 <name> '<alt1>' '<neu1>' '<alt2>' '<neu2>'
        # Unterschieden wird wie bei den Python-Eintraegen am Inhalt: ist das
        # zweite Feld ein existierender Pfad, gehoert es als Zieldatei dazu.
        if len(teile) >= 4 and loese(teile[1]) is not None:
            aus.append((teile[0], teile[1], teile[2]))
        elif len(teile) >= 3 and loese(teile[1]) is None and "$" not in teile[1]:
            # Name, Anker, Ersatz -- ohne Datei im Aufruf.
            aus.append((teile[0], None, teile[1]))
            if funktion == "mutiere2" and len(teile) >= 5:
                aus.append((teile[0] + " (2. Stelle)", None, teile[3]))
        else:
            aus.append((teile[0], None, teile[1]))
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
        if "gegenprobe" in roh:
            # Die Skripte nennen sich selbst (Beispiele, Doku-Zeilen). Die
            # eigene Datei ist nie das Ziel einer Verfaelschung; ohne diesen
            # Filter meldete das Werkzeug jeden Anker als "mehrdeutig", weil
            # er ja im Skript steht (04.12. erlebt: 8x in gegenprobe-wahl.sh).
            continue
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


BASELINE = "tools/gegenproben-befunde.txt"


def baseline_lesen() -> set[str]:
    """Bekannte offene Befunde (eine Zeile je Befund, wie `ty-befunde.txt`).

    **Warum es das gibt:** Ein Werkzeug, das plötzlich zehn offene Befunde
    meldet, macht die CI auf einen Schlag rot — und dann schaltet sie jemand
    ab. Bekannte Befunde stehen deshalb in einer Datei; der Wächter ist nur
    rot, wenn ein **neuer** dazukommt. Wer einen repariert, streicht ihn.
    """
    pfad = ROOT / BASELINE
    if not pfad.is_file():
        return set()
    return {z.strip() for z in pfad.read_text(encoding="utf-8").splitlines()
            if z.strip() and not z.startswith("#")}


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
    mehrdeutig = 0
    unpruefbar = 0
    geprueft = 0
    befunde: list[str] = []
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
                        befunde.append(f"{rel}: {name}")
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
                    befunde.append(f"{rel}: {name}")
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
                befunde.append(f"{rel}: {name}")
                befund += 1
            elif n > 1:
                print(f"  MEHRDEUTIG {rel}: '{name}' — {n}x in {ziel}")
                befunde.append(f"{rel}: {name}")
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
            if _unbenutzt == "sed" or not anker or "$" in anker:
                # Eine Variable, die das Skript erst zur Laufzeit fuellt
                # (`"$DATEI3"`): statisch nicht auflösbar. Das ist eine
                # Luecke, kein Befund -- als "tot" gemeldet waere es ein
                # falscher Alarm, und falsche Alarme kosten Vertrauen.
                unpruefbar += 1
                continue
            # Statt die vom Skript genannte(n) Datei(en) zu raten, wird im
            # Quellbaum gesucht: genau EINE .rs-Datei darf den Anker enthalten.
            # Die Heuristik "welche Variable zeigt auf welche Datei" war zu
            # fehleranfaellig (ssh.rs wurde nicht gefunden, obwohl der Anker
            # dort steht) -- und ein falscher TOT-Alarm ist schlimmer als eine
            # benannte Luecke.
            wo = [p for p, t in index().items() if anker in t]
            zahlen = {str(p.relative_to(ROOT)): 1 for p in wo}
            gesamt = len(wo)
            if gesamt == 0:
                print(f"  TOT     {rel}: '{name}' — Anker steht in keiner "
                      f"Quelldatei ({len(index())} durchsucht)")
                befunde.append(f"{rel}: {name}")
                befund += 1
            elif gesamt > 1:
                # Mehrere Zieldateien nennen den Anker: welcher Aufruf welche
                # meint, weiss nur das Skript. Ein Befund waere hier eine
                # Behauptung ueber etwas, das dieses Werkzeug nicht sehen kann.
                mehrdeutig += 1
            else:
                # Derselbe Anker mehrfach IN dieser Datei: die Skripte ersetzen
                # mit `s.replace(a, b, 1)` -- also die erste Fundstelle. Steht
                # das Muster mehrfach, ist nicht gesagt, dass es die gemeinte
                # Stelle ist (quota: ausgeschaltet-gefragt traf guthaben_verlauf
                # statt op_lesen, der Test blieb gruen). Das ist ein Befund,
                # kein Schoenheitsfehler: DESIGN, Regel "Ein Anker muss eindeutig sein".
                stelle = wo[0]
                n_im = index()[stelle].count(anker)
                if n_im > 1:
                    print(f"  MEHRDEUTIG {rel}: '{name}' — {n_im}x in "
                          f"{stelle.relative_to(ROOT)} (die Ersetzung trifft die erste)")
                    befunde.append(f"{rel}: {name}:{n_im}x")
                    befund += 1

    if not still:
        print(f"\n{geprueft} Anker geprueft, {befund} Befund(e)"
              + (f", {mehrdeutig} nicht eindeutig zuordenbar" if mehrdeutig else "")
              + (f", {unpruefbar} statisch nicht pruefbar" if unpruefbar else ""))
        print("Hinweis: geprueft wird nur der ANKER. Ob die Mutation rot macht, "
              "zeigt allein der Lauf der Gegenprobe.")
    bekannt = baseline_lesen()
    neu = [b for b in befunde if b not in bekannt]
    if befunde and not still:
        print(f"  davon bekannt (Baseline): {len(befunde) - len(neu)}, neu: {len(neu)}")
    if neu:
        for n in neu:
            print(f"  NEU     {n}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
