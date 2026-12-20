"""Tests für das In-Context-Wörterbuch (LTSC, verlustfreie Textkompression).

Papier „Kontext aus Chathistorie" (14.11.2026), Stufe 1; DESIGN: übernehmbar.
Was hier am echten Code (nicht nachgebaut) gemessen wird:

1. Eine wiederkehrende Phrase wird gefunden und durch ein Makro ersetzt.
2. **Verlustfrei:** aufloesen(ersetzen(text)) == text (Gegenprobe inklusive).
3. Die Ersetzung senkt die geschätzte Tokenzahl (estimate_tokens).
4. Steht die Makro-Form schon im Text ([wN]), bleibt die Tabelle leer —
   lieber keine Kompression als eine mehrdeutige Rückübersetzung.
5. Leerer/kurzer Text: keine Tabelle, kein Absturz.
6. Kopf nennt jedes Makro und seine Phrase.

Gegenprobe: ``python3 tests/gegenprobe_woerterbuch.py``.
"""
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = Path(os.environ.get("CHIMERA_SRC") or (ROOT / "src"))
sys.path.insert(0, str(SRC))

from chimera.agent import woerterbuch as w  # noqa: E402
from chimera.agent.context import estimate_tokens  # noqa: E402

PASS = FAIL = 0


def ok(m):
    global PASS
    PASS += 1
    print(f"  ok    {m}")


def check(m, ist, soll):
    global PASS, FAIL
    if ist == soll:
        ok(m)
    else:
        FAIL += 1
        print(f"  FAIL  {m} -- erwartet {soll!r}, bekam {ist!r}")


def main():
    phrase = "Der Wächter prüft alle fünf Minuten, ob die Klingel antwortet. "
    texte = [(f"Runde {i}: " + phrase * 3) for i in range(8)]

    tab = w.tabelle_bauen(texte)
    check("wiederkehrende Phrase gefunden", bool(tab), True)
    check("Ersatzzahl > 0", len(tab) > 0, True)

    neu = [w.ersetzen(t, tab) for t in texte]
    check("Makro steht im Text", any("[w1]" in t for t in neu), True)
    check("Phrase ist verschwunden", any(phrase in t for t in neu), False)

    zurueck = [w.aufloesen(t, tab) for t in neu]
    check("verlustfrei: aufloesen(ersetzen(t)) == t", zurueck == texte, True)

    # Geschätzte Tokens: kürzer mit Wörterbuch (Kopf mitgezählt).
    kopf = w.kopf(tab)
    vor = estimate_tokens([{"role": "user", "content": t} for t in texte])
    nach = estimate_tokens(
        [{"role": "user", "content": t} for t in neu]
        + [{"role": "system", "content": kopf}])
    check("geschätzte Tokens sinken (inkl. Kopf)", nach < vor, True)

    # Kollision: steht [w1] schon im Text, wird nicht komprimiert.
    koll = texte + ["schon da: [w1]"]
    check("Kollision: keine Tabelle", w.tabelle_bauen(koll), [])
    check("Kollision: ersetzen ändert nichts",
          w.ersetzen("a [w1] b", []), "a [w1] b")

    # Leer / zu kurz.
    check("leer: keine Tabelle", w.tabelle_bauen([]), [])
    check("kurz: keine Tabelle", w.tabelle_bauen(["hallo", "hallo"]), [])
    check("leerer Kopf", w.kopf([]), "")

    # Kopf nennt Makros und Phrasen.
    check("Kopf hat [w1]", "[w1]" in kopf, True)
    check("Kopf nennt die Phrase (Anfang)", phrase.strip()[:20] in kopf, True)

    # Verlaufskopie: Original bleibt unberührt.
    verlauf = [{"role": "user", "content": texte[0]},
               {"role": "assistant", "content": texte[1]}]
    kopie = w.verlauf_ersetzen(verlauf, tab)
    check("Original unverändert", verlauf[0]["content"], texte[0])
    check("Kopie ersetzt", kopie[0]["content"] != texte[0], True)

    # Mehrere Phrasen: jede einzeln wiederherstellbar.
    t2 = ["alpha " * 20 + "beta " * 20 + "gamma " * 20] * 5
    tab2 = w.tabelle_bauen(t2)
    neu2 = [w.ersetzen(t, tab2) for t in t2]
    check("mehrere Ersetzungen roundtrip",
          [w.aufloesen(t, tab2) for t in neu2] == t2, True)

    print()
    print(f"Ergebnis: {PASS} ok, {FAIL} fehlgeschlagen")
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
