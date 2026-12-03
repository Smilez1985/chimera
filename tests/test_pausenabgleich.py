"""Abgleich der Pausenzeiten: Chimera gegen den Waechter.

DESIGN „Kostenpause": die Vereinbarung steht an zwei Orten. Dieses Werkzeug
ist der einzige Ort, der beide liest — ohne es merkt niemand, wenn sie
auseinanderlaufen.
"""
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))

import pausenabgleich as pa  # noqa: E402

PASS = 0
FAIL = 0


def ok(m):
    global PASS
    PASS += 1
    print(f"  ok    {m}")


def bad(m):
    global FAIL
    FAIL += 1
    print(f"  FAIL  {m}")


def check(m, got, want):
    ok(m) if got == want else bad(f"{m} — erwartet {want!r}, bekam {got!r}")


def conf_schreiben(text: str) -> Path:
    d = Path(tempfile.mkdtemp(prefix="pausenabgleich."))
    p = d / "waechter.conf"
    p.write_text(text, encoding="utf-8")
    return p


GLEICH = """WAECHTER_PAUSE_NACHT=01:45
WAECHTER_PAUSE_BIS=11:00
WAECHTER_PAUSE_TAGE="1,2,3,4,5"
WAECHTER_PAUSE_AKTIV=ja
"""

print("== gleich ==")
p = conf_schreiben(GLEICH)
check("Rueckgabe 0", pa.main(["--waechter", str(p)]), 0)
befunde = pa.vergleichen(pa.chimera_werte() if hasattr(pa, "chimera_werte")
                         else {"von": pa.STANDARD_VON, "bis": pa.STANDARD_BIS,
                               "tage": list(pa.STANDARD_TAGE)},
                         pa.conf_lesen(p))
check("keine Befunde", befunde, [])

print("== abweichende Zeiten werden benannt ==")
p = conf_schreiben(GLEICH.replace("WAECHTER_PAUSE_BIS=11:00", "WAECHTER_PAUSE_BIS=09:30"))
b = pa.vergleichen({"von": pa.STANDARD_VON, "bis": pa.STANDARD_BIS,
                    "tage": list(pa.STANDARD_TAGE)}, pa.conf_lesen(p))
check("ein Befund", len(b), 1)
check("Feld benannt", b[0]["feld"] if b else None, "bis")
check("beide Werte stehen drin",
      (b[0]["chimera"], b[0]["waechter"]) if b else None,
      ("11:00", "09:30"))
check("Rueckgabe 1", pa.main(["--waechter", str(p)]), 1)

print("== abweichende Tage ==")
p = conf_schreiben(GLEICH.replace('"1,2,3,4,5"', "1,2,3,4,5,6,7"))
b = pa.vergleichen({"von": pa.STANDARD_VON, "bis": pa.STANDARD_BIS,
                    "tage": list(pa.STANDARD_TAGE)}, pa.conf_lesen(p))
check("Tage benannt", [x["feld"] for x in b], ["tage"])

print("== unbrauchbare Werte sind nicht 'gleich' ==")
p = conf_schreiben(GLEICH.replace("01:45", "01:45:00"))
b = pa.vergleichen({"von": pa.STANDARD_VON, "bis": pa.STANDARD_BIS,
                    "tage": list(pa.STANDARD_TAGE)}, pa.conf_lesen(p))
check("Grund statt Vergleich", bool(b) and "grund" in b[0], True)
check("Rueckgabe 2 (nicht pruefbar)", pa.main(["--waechter", str(p)]), 2)

print("== fehlende Datei ist nicht 'gleich' ==")
fehlt = Path(tempfile.mkdtemp(prefix="leer.")) / "nichts.conf"
check("Rueckgabe 2", pa.main(["--waechter", str(fehlt)]), 2)

print("== Lesen: Kommentare, Anfuehrungszeichen, Leerraum ==")
p = conf_schreiben("""# Kommentar
WAECHTER_PAUSE_NACHT = 01:45
WAECHTER_PAUSE_BIS='11:00'
WAECHTER_PAUSE_TAGE=1,2,3,4,5
WAECHTER_PAUSE_AKTIV=ja
""")
c = pa.conf_lesen(p)
check("Anfuehrungszeichen weg", c["WAECHTER_PAUSE_BIS"], "11:00")
check("Leerraum weg", c["WAECHTER_PAUSE_NACHT"], "01:45")
check("gleich trotz Schreibweise", pa.main(["--waechter", str(p)]), 0)

print("== Waechter-Pause aus: Hinweis, aber Vergleich gilt ==")
p = conf_schreiben(GLEICH.replace("WAECHTER_PAUSE_AKTIV=ja", "WAECHTER_PAUSE_AKTIV=nein"))
b = pa.vergleichen({"von": pa.STANDARD_VON, "bis": pa.STANDARD_BIS,
                    "tage": list(pa.STANDARD_TAGE)}, pa.conf_lesen(p))
check("Hinweis genannt", [x["feld"] for x in b], ["aktiv"])
check("kein Abbruch (Rueckgabe 1, nicht 2)", pa.main(["--waechter", str(p)]), 1)

print()
print(f"Ergebnis: {PASS} ok, {FAIL} FAIL")
sys.exit(1 if FAIL else 0)
