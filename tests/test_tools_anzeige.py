"""Das Werkzeug ``anzeige_bild`` — der Agent liest, was gezeichnet ist.

Auftrag smilez (05.12.2026): *„Anzeige-lesen muss für das llm von chimera aus
erreichbar sein"*. Vorher nannte der Agent nur den Mood-Namen; das Bild selbst
war für ihn nicht erreichbar (die Route gehört Web-Modulen, `safe_path` nagelt
ihn auf sein Zuhause fest).

Geprüft wird:
1. Ein gültiger Spiegel liefert Maße, Zähler und legt ein PNG ab.
2. Fehlende Datei, kaputter Kopf und abgeschnittene Pixel werden **benannt**
   abgelehnt — kein stiller Erfolg (Regel 8a).
3. Das Werkzeug steht im Katalog (sonst kann das Modell es nicht rufen).

Aufruf: python3 tests/test_tools_anzeige.py
"""
from __future__ import annotations

import struct
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from chimera.agent import tools as T  # noqa: E402
from chimera.agent.tools import Toolbox  # noqa: E402

PASS = FAIL = 0


def ok(m):
    global PASS
    PASS += 1
    print(f"  ok    {m}")


def bad(m):
    global FAIL
    FAIL += 1
    print(f"  FAIL  {m}")


def kopf(breite, hoehe, zaehler):
    return struct.pack(">4sBBHHHQ12x", b"CHSP", 1, 1, breite, hoehe, 0, zaehler)


def main() -> int:
    print("=== Werkzeug anzeige_bild ===")
    with tempfile.TemporaryDirectory(prefix="anzeige-") as tmp:
        arbeit = Path(tmp) / "arbeit"
        arbeit.mkdir()
        pfad = Path(tmp) / "bild"
        alt = T.SPIEGEL_PFAD
        T.SPIEGEL_PFAD = pfad
        try:
            box = Toolbox(arbeit)

            # 1. gültig
            pfad.write_bytes(kopf(4, 2, 7) + b"\x00" * (4 * 2 * 2))
            a = box._anzeige_bild()
            if "4x2" in a and "Zähler 7" in a and "PNG" in a:
                ok("gültiger Spiegel: Maße, Zähler und PNG genannt")
            else:
                bad(f"gültiger Spiegel falsch beantwortet: {a!r}")
            if (arbeit / "anzeige.png").is_file():
                ok("PNG liegt im Arbeitsordner")
            else:
                bad("PNG fehlt")

            # 2. fehlend
            pfad.unlink()
            a = box._anzeige_bild()
            if a.startswith("Abgelehnt") and "kein Anzeigespiegel" in a:
                ok("fehlender Spiegel: benannt abgelehnt")
            else:
                bad(f"fehlender Spiegel: {a!r}")

            # 3. kaputter Kopf
            pfad.write_bytes(b"XXXX" + b"\x00" * 40)
            a = box._anzeige_bild()
            if a.startswith("Abgelehnt") and "keinen gültigen Kopf" in a:
                ok("kaputter Kopf: benannt abgelehnt")
            else:
                bad(f"kaputter Kopf: {a!r}")

            # 4. abgeschnittene Pixel
            pfad.write_bytes(kopf(4, 2, 1) + b"\x00" * 10)
            a = box._anzeige_bild()
            if "unvollständig" in a:
                ok("abgeschnittene Pixel: als Defekt benannt")
            else:
                bad(f"abgeschnittene Pixel: {a!r}")

            # 5. im Katalog
            namen = [s.name for s in box.specs()]
            if "anzeige_bild" in namen:
                ok("Werkzeug steht im Katalog")
            else:
                bad(f"nicht im Katalog: {namen}")
        finally:
            T.SPIEGEL_PFAD = alt

    print(f"\nErgebnis: {PASS} ok, {FAIL} fehlgeschlagen")
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
