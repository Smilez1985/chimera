"""Das Werkzeug ``gesicht`` — der Agent sieht, was das Gesicht zeigt.

Auftrag smilez (05.12.2026): *„er muss den Zustand des Gesichts sehen,
ob in einem Spiegel oder im Display ist egal"*. Vorher kannte der Agent nur
seinen Wunsch (`set_face`), nicht das, was wirklich steht.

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
    print("=== Werkzeug gesicht ===")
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
            a = box._gesicht()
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
            a = box._gesicht()
            if "keins unter" in a:
                ok("fehlender Spiegel: benannt abgelehnt")
            else:
                bad(f"fehlender Spiegel: {a!r}")

            # 3. kaputter Kopf
            pfad.write_bytes(b"XXXX" + b"\x00" * 40)
            a = box._gesicht()
            if "keinen gültigen Kopf" in a:
                ok("kaputter Kopf: benannt abgelehnt")
            else:
                bad(f"kaputter Kopf: {a!r}")

            # 4. abgeschnittene Pixel
            pfad.write_bytes(kopf(4, 2, 1) + b"\x00" * 10)
            a = box._gesicht()
            if "unvollständig" in a:
                ok("abgeschnittene Pixel: als Defekt benannt")
            else:
                bad(f"abgeschnittene Pixel: {a!r}")

            # 5. der Zustand des Gesichts (Kern des Auftrags)
            from types import SimpleNamespace
            zustand = SimpleNamespace(mood_name="DENKT")
            box.face = SimpleNamespace(state=zustand, _zustand="denkt",
                                       laeuft=True, _filler=True,
                                       _agent_mood="WORK")
            pfad.write_bytes(kopf(4, 2, 3) + b"\x00" * (4 * 2 * 2))
            a = box._gesicht()
            fehlt = [w for w in ("DENKT", "denkt", "Sperre", "Idle-Filler", "WORK") if w not in a]
            if not fehlt:
                ok("Zustand des Gesichts vollständig: Ausdruck, Zustand, Sperre, Filler, eigener Ausdruck")
            else:
                bad(f"Zustand unvollständig, es fehlt {fehlt}: {a!r}")

            # 6. im Katalog
            namen = [s.name for s in box.specs()]
            if "gesicht" in namen:
                ok("Werkzeug steht im Katalog")
            else:
                bad(f"nicht im Katalog: {namen}")
        finally:
            T.SPIEGEL_PFAD = alt

    print(f"\nErgebnis: {PASS} ok, {FAIL} fehlgeschlagen")
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
