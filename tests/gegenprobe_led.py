#!/usr/bin/env python3
"""Gegenprobe zu test_led.py (Regel 9): Je eine Zusage wird in einer KOPIE
des Quellbaums verfaelscht; der Test muss rot werden, am erwarteten Punkt.

Besonders M1: der alte Zustand -- Statuszeile wird nicht an den Renderer
gegeben. Genau so lief Chimera bis 11.10.2026, und kein Test sah es.
"""

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
TEST = REPO / "tests" / "test_led.py"
#: Die Morse-Zusagen stehen in einer eigenen Datei — die Gegenprobe muss BEIDE
#: fahren, sonst bleiben Mutationen an der Morse gruen (26.11. gesehen).
TESTS = (REPO / "tests" / "test_led.py", REPO / "tests" / "test_led_morse.py")
PASS = FAIL = 0


def ok(m):
    global PASS
    PASS += 1
    print(f"  ok    {m}")


def bad(m):
    global FAIL
    FAIL += 1
    print(f"  FAIL  {m}")


def lauf(src: Path) -> tuple[int, str]:
    env = dict(os.environ, PYTHONPATH=str(src), CHIMERA_SRC=str(src))
    rc, aus = 0, ""
    for datei in TESTS:
        r = subprocess.run([sys.executable, str(datei)], env=env,
                           capture_output=True, text=True)
        rc = rc or r.returncode
        aus += r.stdout + r.stderr
    return rc, aus


def mutation(name: str, datei: str, alt: str, neu: str, erwartet: str) -> None:
    with tempfile.TemporaryDirectory() as d:
        src = Path(d) / "src"
        shutil.copytree(REPO / "src", src)
        ziel = src / datei
        text = ziel.read_text(encoding="utf-8")
        if text.count(alt) != 1:
            bad(f"{name}: Muster {text.count(alt)}x in {datei} (erwartet genau 1)")
            return
        ziel.write_text(text.replace(alt, neu), encoding="utf-8")
        rc, aus = lauf(src)
        if rc == 0:
            bad(f"{name}: Test blieb gruen")
        elif f"FAIL  {erwartet}" in aus:
            ok(f"{name}: rot bei '{erwartet}'")
        else:
            bad(f"{name}: rot, aber nicht bei '{erwartet}'")
            for z in aus.splitlines():
                if "FAIL" in z or "Error" in z:
                    print("        " + z.strip())


print("=== Gegenprobe LED und Verdrahtung ===")
rc, aus = lauf(REPO / "src")
if rc == 0:
    ok("unveraendert gruen")
else:
    bad("unveraendert schon rot -- Gegenprobe nicht aussagekraeftig")
    print(aus[-600:])

# M1: Statuszeile entsteht, wird aber nicht an den Renderer gegeben (alter Zustand).
mutation("zeile-nicht-angeschlossen", "chimera/app.py",
         "            renderer.statusline = statusline\n", "",
         "Statuszeile haengt am Renderer (dasselbe Exemplar)")

# M2: Renderer setzt die LED nicht.
mutation("renderer-ohne-led", "chimera/render/avatar.py",
         "                self.led.anwenden(self.panel, jetzt_ms,\n                                  glow=tuple(self.current_glow_color))",
         "                pass",
         "renderer.show(): LED gesetzt (hoert = blau)")

# M3: Zustand erreicht nur das Gesicht, nicht Zeile/LED.
mutation("zustand-nur-gesicht", "chimera/app.py",
         "    if statusline is not None:\n        statusline.melden(\"agentenstatus\", text, jetzt_ms=jetzt, laufzeit_ms=30_000)",
         "    if False:\n        pass",
         "hoert: Zeile")

# M4: kein Netz -- Zustand ohne Laufzeit leuchtet ewig.
mutation("zustand-ohne-laufzeit", "chimera/app.py",
         "        led.melden(led_quelle, jetzt_ms=jetzt, laufzeit_ms=30_000)",
         "        led.melden(led_quelle, jetzt_ms=jetzt, laufzeit_ms=None)",
         "Netz: Zustand verfaellt nach 30 s")

# M5: Muster mit eigener Uhr (Regel 7d verletzt): puls liest time.time().
mutation("muster-eigene-uhr", "chimera/display/led.py",
         "    phase = (t_ms % periode_ms) / periode_ms",
         "    import time as _tt; phase = ((int(_tt.time() * 1000)) % periode_ms) / periode_ms",
         "agentenstatus nutzt den Glow (Pulsspitze = Glow)")

# M6: anwenden setzt bei jedem Bild, auch ohne Aenderung.
mutation("led-jedes-bild", "chimera/display/led.py",
         "        if f != self._letzte:",
         "        if True:",
         "gleiche Farbe zweimal: ein led()-Aufruf")

# M7: Taste quittiert nicht.
mutation("taste-stumm", "chimera/app.py",
         "            self.led.melden(\"taste\", jetzt_ms=int(_t.monotonic() * 1000),\n"
         "                            laufzeit_ms=TASTE_QUITTUNG_MS)",
         "            pass",
         "Tastendruck: LED-Quelle taste")

# --- Morse (smilez, 26.11.2026) -----------------------------------------
# M8: ein unbekanntes Zeichen wird verschluckt -> ein Tippfehler saehe wie ein
# anderes Signal aus.
mutation("morse-verschluckt", "chimera/display/led.py",
         "                raise KeyError(f\"kein Morsezeichen für {bu!r}\")",
         "                continue",
         "unbekanntes Zeichen")

# M9: der Unterstrich trennt keine Woerter mehr -> L und P kleben aneinander.
mutation("morse-unterstrich", "chimera/display/led.py",
         '    woerter = str(text).upper().replace("_", " ").split()',
         '    woerter = str(text).upper().replace("_", "").split()',
         "Unterstrich und Leerzeichen wirken gleich")

# M10: der Renderpfad fragt wieder nur die Tabelle -> 'morse:OOM' faellt still
# auf Dauerlicht zurueck (am Pi genau so gemessen).
mutation("morse-im-renderpfad", "chimera/display/led.py",
         "            zeichnen = _muster_aufloesen(g.muster)",
         "            zeichnen = MUSTER.get(g.muster, fest)",
         "im Morse-Namen wechselt die Farbe")

print()
print(f"Ergebnis: {PASS} ok, {FAIL} fehlgeschlagen")
sys.exit(1 if FAIL else 0)
