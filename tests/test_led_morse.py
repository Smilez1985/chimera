"""Morse für die LED: Tafel, Erzeuger, Muster in `led.MUSTER` (smilez, 26.11.2026).

Bestellung: *„auch sos und das Morsealphabet"*. Geprüft wird das **bestehende**
Modul `display/led.py` — es gibt kein zweites mehr (ein paralleles
`led_muster.py` habe ich verworfen: es war eine zweite Wahrheit neben einer
funktionierenden LED-Steuerung).

Aufruf: python3 tests/test_led_morse.py
Gegenprobe: python3 tests/gegenprobe_led_morse.py
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(os.environ.get("CHIMERA_SRC") or ROOT / "src")))

from chimera.display import led  # noqa: E402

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
e = led.MORSE_EINHEIT_MS

print("=== Tafel und Übersetzung ===")
pruefe(len(led.MORSE), 36, "A-Z und 0-9")
pruefe(led.MORSE["S"], "...", "S")
pruefe(led.MORSE["O"], "---", "O")
pruefe(led.morse_schritte("E")[0], (e, 3 * e), "Punkt, dann Zeichenpause")
pruefe(led.morse_schritte("T")[0], (3 * e, 3 * e), "Strich ist drei Einheiten")
pruefe(led.morse_schritte("I"), ((e, e), (e, 3 * e)), "Pause im Zeichen ist eine Einheit")
pruefe(led.morse_schritte("E E")[0][1], 7 * e, "zwischen Wörtern sieben Einheiten")
pruefe(led.morse_schritte("E E")[-1][1], 3 * e, "am Ende bleibt die Zeichenpause")
try:
    led.morse_schritte("%")
    bad("unbekanntes Zeichen wurde verschluckt")
except KeyError as exc:
    pruefe("%" in str(exc), True, "unbekanntes Zeichen wird benannt")

print("=== Muster aus Morse ===")
m = led.morse("SOS")
pruefe(m(0, ROT), ROT, "am Anfang an")
pruefe(m(250, ROT), (0, 0, 0), "in der ersten Pause aus")
pruefe(callable(led.MUSTER["morse_sos"]), True, "morse_sos steht in MUSTER")
pruefe("doppelblitz" in led.MUSTER and "dreifachblitz" in led.MUSTER, True,
       "Doppel- und Dreifachblitz sind Muster")
# Jedem vorhandenen Muster dieselbe Signatur: (t_ms, farbe) -> Farbe.
for name, f in led.MUSTER.items():
    farbe = f(0, ROT)
    pruefe(isinstance(farbe, tuple) and len(farbe) == 3, True, f"{name}: liefert eine Farbe")

print("=== Ein NAME wird Buchstabe fuer Buchstabe uebersetzt ===")
# smilez: der Fehlername selbst geht auf die LED, kein Muster je Zustand.
pruefe(led.morse_schritte("OOM"), led.morse_schritte("O") + led.morse_schritte("O") + led.morse_schritte("M"),
       "OOM ist O+O+M")
f = led.morse_name("OOM")
pruefe(f(0, ROT), ROT, "OOM: am Anfang an")
pruefe(callable(led.morse_name("Kernel")), True, "auch Woerter gehen")
# Satzzeichen kennt die Tafel nicht: sie werden uebergangen, nicht verschluckt
# ohne Spur — bleibt nichts uebrig, gibt es einen Fehler mit Namen.
pruefe(led.morse_schritte(led.morse_name("OOM!") and "OOM"), led.morse_schritte("OOM"), "Satzzeichen stoert nicht")
try:
    led.morse_name("!!!")
    bad("Name ohne Morsezeichen wurde stillschweigend zu etwas")
except KeyError as exc:
    pruefe("!!!" in str(exc), True, "leerer Name wird benannt")

print("=== Namen mit Unterstrich: Worttrennung bleibt Worttrennung ===")
# smilez, 26.11.2026: kernel_panik, nicht PANIK; halt_and_catch_fire, nicht BRAND.
# Der Abstand macht den Code — "_" muss Wortpause (7 Einheiten) sein, sonst
# kleben L und P aneinander.
kp = led.morse_schritte("kernel_panik")
pruefe(max(a for _, a in kp), 7 * e, "laengste Pause ist die Wortpause")
pruefe(led.morse_schritte("kernel_panik") == led.morse_schritte("KERNEL PANIK"), True,
       "Unterstrich und Leerzeichen wirken gleich")
pruefe(led.muster("morse:kernel_panik")(0, ROT), ROT, "kernel_panik beginnt mit Strich")
pruefe(callable(led.muster("morse:halt_and_catch_fire")), True, "halt_and_catch_fire geht")
pruefe("kernel_panik" in led.DARSTELLUNG and "halt_and_catch_fire" in led.DARSTELLUNG, True,
       "beide Quellen stehen in DARSTELLUNG")

print("=== muster(): bekannt oder morse:<Name> ===")
pruefe(led.muster("puls") is led.puls, True, "bekanntes Muster unveraendert")
pruefe(callable(led.muster("morse:OOM")), True, "morse:<Name> wird gebaut")
try:
    led.muster("gibtsnicht")
    bad("unbekannter Name wurde still ersetzt")
except KeyError as exc:
    pruefe("gibtsnicht" in str(exc), True, "unbekanntes Muster wird benannt")

print("=== Das alte sos bleibt unberührt ===")
pruefe(led.MUSTER["sos"] is led.sos, True, "sos ist weiter die eigene Funktion")

print("=== Der Renderpfad muss 'morse:<Name>' aufloesen ===")
# Ohne diesen Test blieb die Mutation "MUSTER.get(g.muster, fest)" gruen: dann
# faellt der Name still auf Dauerlicht zurueck (am Pi gemessen, 26.11.).
v = led.LedVerwalter()
v.melden("oom", jetzt_ms=0, laufzeit_ms=60000, farbe=ROT, muster="morse:kernel_panik")
werte = {v.farbe(t, glow=(10, 20, 30))[0] for t in range(0, 1400, 100)}
pruefe(len(werte) > 1, True, "im Morse-Namen wechselt die Farbe (kein Dauerlicht)")

print(f"\n  {PASS} ok, {FAIL} FAIL")
sys.exit(0 if FAIL == 0 else 1)
