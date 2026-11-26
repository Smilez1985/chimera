"""LED-Muster als Daten, inklusive Morse und SOS (smilez, 26.11.2026).

Bestellung: *„Display/led.py muss alle Farben kennen die diese Led anzeigen
kann! und alle denkbaren Muster. auch sos und das Morsealphabet"*.

Geprüft wird das echte Modul, nicht ein Nachbau: Morse-Tafel, Übersetzung in
Schritte, Musterauswertung, Länge, und die Ablehnung von Unbekanntem.

Aufruf: python3 tests/test_led_muster.py
Gegenprobe: python3 tests/gegenprobe_led_muster.py
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(os.environ.get("CHIMERA_SRC") or ROOT / "src")))

from chimera.display import led_muster as lm  # noqa: E402

PASS = FAIL = 0


def ok(m):
    global PASS
    PASS += 1
    print(f"  ok    {m}")


def bad(m):
    global FAIL
    FAIL += 1
    print(f"  FAIL  {m}")


def pruefe(ist, soll, was):
    if ist == soll:
        ok(f"{was}: {ist!r}")
    else:
        bad(f"{was}: {ist!r} (erwartet {soll!r})")


ROT = (255, 0, 0)

print("=== Morse-Tafel vollständig ===")
pruefe(len(lm.MORSE), 36, "A-Z und 0-9")
pruefe(lm.MORSE["S"], "...", "S")
pruefe(lm.MORSE["O"], "---", "O")
pruefe(lm.MORSE["E"], ".", "E (kürzestes Zeichen)")
pruefe(lm.MORSE["Q"], "--.-", "Q")
pruefe(lm.MORSE["5"], ".....", "5")

print("=== Übersetzung: Zeichen, Pausen, Wort ===")
e = lm.EINHEIT_MS
pruefe(lm.morse("E")[0], (e, 3 * e), "ein Punkt, dann Zeichenpause")
pruefe(lm.morse("I"), ((e, e), (e, 3 * e)), "zwei Punkte: 1 Pause innen, 3 danach")
pruefe(lm.morse("T")[0], (3 * e, 3 * e), "Strich ist drei Einheiten")
# Zwei Zeichen: die Zeichenpause bleibt 3 Einheiten, kein Wortende.
pruefe(lm.morse("EE"), ((e, 3 * e), (e, 3 * e)), "zwei Zeichen ohne Wortende")
# Zwei Wörter: das letzte Zeichen bekommt die Wortpause (7 Einheiten).
schritte = lm.morse("E E")
pruefe(schritte[0][1], 7 * e, "zwischen zwei Wörtern sieben Einheiten")
pruefe(schritte[-1][1], 3 * e, "am Satzende bleibt die Zeichenpause")
try:
    lm.morse("%")
    bad("unbekanntes Zeichen wurde verschluckt")
except KeyError as exc:
    pruefe("%" in str(exc), True, "unbekanntes Zeichen wird benannt")

print("=== SOS ist Morse, nicht ein eigener Rhythmus ===")
pruefe(lm.MUSTER["sos"], lm.morse("SOS"), "SOS == Morse('SOS')")

print("=== Muster laufen und enden ===")
d = lm.laenge_ms("sos")
pruefe(d > 0, True, f"SOS ist {d} ms lang")
pruefe(lm.laenge_ms("doppelblitz"), 120 + 120 + 120 + 900, "Doppelblitz: 1260 ms")
# Am Anfang an, nach dem ersten Schritt dunkel.
pruefe(lm.muster("doppelblitz", 0, ROT), ROT, "Anfang: an")
pruefe(lm.muster("doppelblitz", 200, ROT), (0, 0, 0), "in der Pause: aus")
pruefe(lm.muster("doppelblitz", 1260, ROT), ROT, "nach einem Durchgang beginnt es neu")
pruefe(lm.muster("dauerlicht", 10**9, ROT), ROT, "Dauerlicht bleibt an")
# Atmen wird nie ganz dunkel, wenn ein Mindestfaktor gesetzt ist.
pruefe(lm.muster("blinken", 700, ROT, min_faktor=0.2), (51, 0, 0),
       "Mindestfaktor 0,2 in der Pause")
try:
    lm.muster("gibtsnicht", 0, ROT)
    bad("unbekanntes Muster wurde still ersetzt")
except KeyError as exc:
    pruefe("gibtsnicht" in str(exc), True, "unbekanntes Muster wird benannt")

print("=== Farben: was die Hardware kann ===")
pruefe(lm.farben_pruefen((255, 128, 0))[0], True, "RGB ist darstellbar")
pruefe(lm.farben_pruefen((0, 0, 0), einfarbig=True)[0], True, "einfarbig: aus")
pruefe(lm.farben_pruefen((255, 255, 255), einfarbig=True)[0], True, "einfarbig: an")
ok1, grund = lm.farben_pruefen((255, 128, 0), einfarbig=True)
pruefe((ok1, "einfarbig" in grund), (False, True), "einfarbig: Farbe wird abgelehnt")
pruefe(lm.farben_pruefen((300, 0, 0))[0], False, "300 ist keine Farbe")

print(f"\n  {PASS} ok, {FAIL} FAIL")
sys.exit(0 if FAIL == 0 else 1)
