#!/usr/bin/env python3
"""ty-Baseline: verhindert, dass neue Typbefunde unbemerkt dazukommen.

**Warum eine Baseline und nicht „alles auf null":** `ty check` findet im
Altbestand ueber hundert Befunde. Sie alle in einem Zug zu beheben hiesse,
die halbe Codebasis anzufassen — und dabei mehr kaputtzumachen als zu
reparieren. Genauso falsch waere, ty gar nicht laufen zu lassen: dann kommt
mit jeder Aenderung ein neuer Befund dazu, und niemand merkt es.

Der Mittelweg ist eine **eingefrorene Liste** der bekannten Befunde:

* ein Befund, der **neu** ist → Fehler (Rueckgabe 1)
* ein Befund, der **weg** ist → Hinweis (die Liste darf schrumpfen)
* gleiche Menge → Rueckgabe 0

**Der Schluessel ist Datei + Regel, nicht die Zeile.** Zeilennummern
verschieben sich bei der ersten Einfuegung darueber; eine Baseline, die
darauf steht, waere nach jedem Commit falsch und wuerde abgeschaltet.
Die Regel bleibt dieselbe, auch wenn die Zeile wandert.

Aufruf::

    python3 tools/ty_baseline.py --festhalten   # Liste neu schreiben
    python3 tools/ty_baseline.py                # pruefen (CI)
"""
from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

HIER = Path(__file__).resolve().parent
BASIS = HIER / "ty-befunde.txt"
STANDARD_PFADE = ("src/chimera",)


def befund_key(datei: str, regel: str) -> str:
    """Der stabile Schluessel: Datei und Regel, ohne Zeile."""
    return f"{datei}|{regel}"


def ty_aufrufen(pfade: tuple[str, ...]) -> tuple[bool, str]:
    """ty laufen lassen. Rueckgabe: (geklappt, Ausgabe)."""
    try:
        lauf = subprocess.run(
            # `import-not-found` ist UMGEBUNGSABHAENGIG: lokal sind PIL und
            # die Display-Pakete installiert, in der CI nicht. Eine Baseline,
            # die davon abhaengt, ist auf dem Entwicklungsrechner gruen und
            # in der CI rot -- genau das ist am 03.12. passiert. Die Pruefung
            # soll Codefehler finden, nicht fehlende Pakete; dafuer gibt es
            # Installer und Install-Tests.
            ["ty", "check", "--output-format", "concise",
             "--ignore", "import-not-found", *pfade],
            capture_output=True, text=True, timeout=900, check=False)
    except FileNotFoundError:
        return False, "ty ist nicht installiert"
    except subprocess.TimeoutExpired:
        return False, "ty hat die Frist ueberschritten"
    # auch bei Befunden ist der Exitcode != 0 — die Ausgabe ist das Ergebnis
    return True, (lauf.stdout or "") + (lauf.stderr or "")


def befunde_lesen(text: str) -> set[str]:
    """`pfad:zeile:spalte: error[regel] …` → Menge der Schluessel.

    Zeilen, die nicht in dieses Muster passen, werden uebersprungen —
    ty schreibt bei einem Abbruch auch andere Zeilen, und die gehoeren
    nicht in die Baseline.
    """
    out: set[str] = set()
    for zeile in text.splitlines():
        teile = zeile.split(":", 3)
        if len(teile) < 4:
            continue
        rest = teile[3].strip()
        if not (rest.startswith("error[") or rest.startswith("warning[")):
            continue
        regel = rest.split("]", 1)[0].rsplit("[", 1)[-1]
        out.add(befund_key(teile[0], regel))
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--festhalten", action="store_true",
                    help="die aktuelle Befundmenge als Baseline schreiben")
    ap.add_argument("--pfad", action="append", default=None,
                    help=f"zu pruefen (Vorgabe: {', '.join(STANDARD_PFADE)})")
    args = ap.parse_args(argv)

    pfade = tuple(args.pfad) if args.pfad else STANDARD_PFADE
    if args.festhalten:
        import shutil
        if shutil.which("ty") is None:
            print("ty ist nicht installiert — Baseline nicht geschrieben", file=sys.stderr)
            return 2
        ok, text = ty_aufrufen(pfade)
        if not ok:
            print(text, file=sys.stderr)
            return 2
        befunde = befunde_lesen(text)
        BASIS.write_text("\n".join(sorted(befunde)) + "\n", encoding="utf-8")
        print(f"Baseline geschrieben: {len(befunde)} Befunde in {BASIS}")
        return 0

    if not BASIS.is_file():
        print(f"keine Baseline ({BASIS}) — mit --festhalten anlegen", file=sys.stderr)
        return 2
    bekannt = {z.strip() for z in BASIS.read_text(encoding="utf-8").splitlines()
               if z.strip() and not z.startswith("#")}

    ok, text = ty_aufrufen(pfade)
    if not ok:
        print(text, file=sys.stderr)
        return 2
    jetzt = befunde_lesen(text)

    neu = sorted(jetzt - bekannt)
    weg = sorted(bekannt - jetzt)

    if weg:
        print(f"verschwunden: {len(weg)} (gut — die Baseline darf schrumpfen)")
        for k in weg[:10]:
            print(f"  - {k}")
    if neu:
        print(f"NEU: {len(neu)} Befund(e) — bitte beheben oder bewusst aufnehmen:")
        for k in neu:
            print(f"  + {k}")
        return 1
    print(f"ty: keine neuen Befunde ({len(jetzt)} bekannte)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
