#!/usr/bin/env python3
"""Hält die Pausenzeiten von Chimera und dem Waechter gegeneinander.

**Warum es das gibt:** Die Vereinbarung „01:45–11:00, Mo–Fr" steht an zwei
Orten. Der Waechter laeuft auf den Handys (`/data/local/tmp/waechter/
waechter.conf`, Variablen `WAECHTER_PAUSE_NACHT`, `_BIS`, `_TAGE`), Chimera
auf dem Pi (`src/chimera/provider/kostenpause.py`, `STANDARD_VON/BIS/TAGE`).
Gemeinsam ist der **Wert**, nicht die Datei — und niemand merkt es, wenn sie
auseinanderlaufen: dann ruht DeepSeek zu anderen Zeiten, als der Waechter
Pause macht, und beide Seiten halten sich fuer richtig.

Aufruf::

    python3 tools/pausenabgleich.py [--waechter PFAD] [--json]

Ohne ``--waechter`` und ohne ``$WAECHTER_CONF`` gilt
``/data/local/tmp/waechter/waechter.conf``. Ist die Datei nicht da, ist das
Ergebnis **nicht pruefbar** (Rueckgabe 2) — nicht „gleich".

Rueckgabe: 0 = gleich, 1 = abweichend, 2 = nicht pruefbar.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

HIER = Path(__file__).resolve().parent
sys.path.insert(0, str(HIER.parent / "src"))

from chimera.provider.kostenpause import (  # noqa: E402
    STANDARD_BIS, STANDARD_TAGE, STANDARD_VON, tage_lesen, uhrzeit_minuten)

STANDARD_CONF = Path("/data/local/tmp/waechter/waechter.conf")


def conf_lesen(pfad: Path) -> dict[str, str]:
    """``SCHLUESSEL=wert`` aus der Waechter-Konfiguration, Kommentare ignoriert.

    Nicht ``source``-faehig ausgewertet: die Datei gehoert einem anderen
    Programm, und ein Abgleich soll lesen, nicht ausfuehren.
    """
    out: dict[str, str] = {}
    for zeile in pfad.read_text(encoding="utf-8").splitlines():
        z = zeile.strip()
        if not z or z.startswith("#") or "=" not in z:
            continue
        schluessel, _, wert = z.partition("=")
        out[schluessel.strip()] = wert.strip().strip('"').strip("'")
    return out


def vergleichen(chimera: dict, waechter: dict) -> list[dict]:
    """Die Unterschiede als Liste von Befunden (leer = gleich)."""
    befunde: list[dict] = []

    w_von = waechter.get("WAECHTER_PAUSE_NACHT")
    w_bis = waechter.get("WAECHTER_PAUSE_BIS")
    w_tage = waechter.get("WAECHTER_PAUSE_TAGE")
    w_aktiv = waechter.get("WAECHTER_PAUSE_AKTIV")

    if uhrzeit_minuten(w_von) is None:
        befunde.append({"feld": "von", "grund": f"Waechter hat keine Uhrzeit ({w_von!r})"})
    elif str(chimera["von"]) != str(w_von).strip():
        befunde.append({"feld": "von", "chimera": chimera["von"], "waechter": w_von})

    if uhrzeit_minuten(w_bis) is None:
        befunde.append({"feld": "bis", "grund": f"Waechter hat keine Uhrzeit ({w_bis!r})"})
    elif str(chimera["bis"]) != str(w_bis).strip():
        befunde.append({"feld": "bis", "chimera": chimera["bis"], "waechter": w_bis})

    w_tage_liste = tage_lesen(w_tage)
    if w_tage_liste is None:
        befunde.append({"feld": "tage", "grund": f"Waechter hat keine gueltigen Tage ({w_tage!r})"})
    elif tuple(chimera["tage"]) != tuple(w_tage_liste):
        befunde.append({"feld": "tage", "chimera": list(chimera["tage"]),
                        "waechter": list(w_tage_liste)})

    # Der Schalter selbst ist NICHT verglichen: er darf je Geraet verschieden
    # sein (auf dem Pi will man die Pause, auf einem Testgeraet nicht). Nur
    # die Zeitvereinbarung muss gleich sein -- und wenn der Waechter gar
    # keine Pause macht, wird das gesagt, damit niemand "gleich" liest,
    # wo eine Seite nichts tut.
    if w_aktiv and w_aktiv.lower() not in ("ja", "an", "true", "1"):
        befunde.append({"feld": "aktiv", "hinweis":
                        f"Waechter-Pause ist aus ({w_aktiv!r}) — der Zeitvergleich gilt nur auf dem Papier"})
    return befunde


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--waechter", default=os.environ.get("WAECHTER_CONF"),
                    help=f"Pfad zur waechter.conf (Vorgabe: {STANDARD_CONF})")
    ap.add_argument("--json", action="store_true", help="maschinenlesbar")
    args = ap.parse_args(argv)

    pfad = Path(args.waechter) if args.waechter else STANDARD_CONF
    chimera = {"von": STANDARD_VON, "bis": STANDARD_BIS,
               "tage": list(STANDARD_TAGE)}

    if not pfad.is_file():
        aus = {"pruefbar": False, "grund": f"keine Waechter-Konfiguration: {pfad}",
               "chimera": chimera}
        print(json.dumps(aus, ensure_ascii=False) if args.json else
              f"nicht prüfbar: {pfad} fehlt\n  Chimera: {chimera['von']}–{chimera['bis']}, "
              f"Tage {chimera['tage']}")
        return 2

    try:
        waechter = conf_lesen(pfad)
    except OSError as exc:
        print(f"nicht prüfbar: {pfad} ({exc})", file=sys.stderr)
        return 2

    befunde = vergleichen(chimera, waechter)
    if args.json:
        print(json.dumps({"pruefbar": True, "gleich": not befunde,
                          "chimera": chimera,
                          "waechter": {k: waechter.get(k) for k in
                                       ("WAECHTER_PAUSE_NACHT", "WAECHTER_PAUSE_BIS",
                                        "WAECHTER_PAUSE_TAGE", "WAECHTER_PAUSE_AKTIV")},
                          "befunde": befunde}, ensure_ascii=False))
    else:
        print(f"Chimera: {chimera['von']}–{chimera['bis']}, Tage {chimera['tage']}")
        print(f"Wächter: {waechter.get('WAECHTER_PAUSE_NACHT')}–"
              f"{waechter.get('WAECHTER_PAUSE_BIS')}, "
              f"Tage {waechter.get('WAECHTER_PAUSE_TAGE')}  ({pfad})")
        if befunde:
            print("\nABWEICHUNG:")
            for b in befunde:
                print(f"  {b}")
        else:
            print("\ngleich — die Vereinbarung gilt auf beiden Seiten.")

    if any("grund" in b for b in befunde):
        return 2
    return 1 if befunde else 0


if __name__ == "__main__":
    sys.exit(main())
