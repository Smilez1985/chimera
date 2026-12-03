"""Kostenpause: Fenster, Ablage und die Sperre in Registry.call.

DESIGN: „Kostenpause: kostenpflichtige Anbieter ruhen im Nachtfenster".
Der letzte Block ist die Zusage, um die es geht: liegt die Pause im Fenster,
wird ein METERED-Ziel **nicht** angesprochen -- und ein freies daneben darf
weiterlaufen.
"""
import json
import sys
import tempfile
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from chimera.provider.base import Access, Connector, CostClass, LLMError  # noqa: E402
from chimera.provider.kostenpause import (  # noqa: E402
    STANDARD_TAGE, Kostenpause, im_fenster, tage_lesen, uhrzeit_minuten)
from chimera.provider.registry import NoProvider, Registry  # noqa: E402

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


class Fake(Connector):
    """Anbieter zum Pruefen -- antwortet oder faellt aus, wie bestellt."""

    def __init__(self, name, *, cost=CostClass.METERED, access=Access.API_KEY,
                 model="m1"):
        self.name = name
        self.access = access
        self.cost = cost
        self.default_model = model
        self.calls = 0

    def is_available(self):
        return True

    def models(self):
        return [self.default_model]

    def call(self, prompt, history, system=None, *, model=None, **kw):
        self.calls += 1
        return f"{self.name}:{model or self.default_model}"


print("== Uhrzeit lesen ==")
check("01:45", uhrzeit_minuten("01:45"), 105)
check("11:00", uhrzeit_minuten("11:00"), 660)
check("einstellig abgelehnt", uhrzeit_minuten("1:45"), None)
check("Stunde 25 abgelehnt", uhrzeit_minuten("25:00"), None)
check("Minute 60 abgelehnt", uhrzeit_minuten("01:60"), None)
check("leer abgelehnt", uhrzeit_minuten(None), None)
check("Wort abgelehnt", uhrzeit_minuten("früh"), None)

print("== Tage lesen ==")
check("Liste", tage_lesen([1, 2, 3]), (1, 2, 3))
check("Zeichenkette", tage_lesen("5,1"), (1, 5))
check("Tag 0 abgelehnt", tage_lesen([0, 1]), None)
check("Tag 8 abgelehnt", tage_lesen([8]), None)
check("leer -> None", tage_lesen([]), None)

print("== Fenster innerhalb eines Tages (01:45-11:00, Mo-Fr) ==")
# 2026-12-07 ist ein Montag.
mo = lambda h, m=0: datetime(2026, 12, 7, h, m)   # noqa: E731
check("01:44 noch frei", im_fenster(mo(1, 44), "01:45", "11:00"), False)
check("01:45 Pause beginnt", im_fenster(mo(1, 45), "01:45", "11:00"), True)
check("03:00 mitten drin", im_fenster(mo(3, 0), "01:45", "11:00"), True)
check("10:59 noch drin", im_fenster(mo(10, 59), "01:45", "11:00"), True)
check("11:00 wieder frei", im_fenster(mo(11, 0), "01:45", "11:00"), False)
sa = datetime(2026, 12, 5, 5, 0)                  # Samstag
check("Samstag 05:00 frei", im_fenster(sa, "01:45", "11:00"), False)
check("alle Tage: Samstag drin",
      im_fenster(sa, "01:45", "11:00", tage=range(1, 8)), True)
check("gleiche Zeiten sind kein Fenster",
      im_fenster(mo(5, 0), "05:00", "05:00"), False)

print("== Fenster ueber Mitternacht (22:00-06:00) ==")
check("Montag 23:00 drin", im_fenster(mo(23, 0), "22:00", "06:00"), True)
check("Dienstag 03:00 drin (Nacht des Montags)",
      im_fenster(datetime(2026, 12, 8, 3, 0), "22:00", "06:00"), True)
check("Montag 03:00 frei (Nacht des Sonntags)",
      im_fenster(mo(3, 0), "22:00", "06:00"), False)
check("Samstag 03:00 drin (Nacht des Freitags)",
      im_fenster(datetime(2026, 12, 5, 3, 0), "22:00", "06:00"), True)
check("Montag 12:00 frei", im_fenster(mo(12, 0), "22:00", "06:00"), False)

print("== Ablage: Vorgabe, kaputt, abgeschaltet ==")
tmp = Path(tempfile.mkdtemp(prefix="kostenpause."))
k = Kostenpause(tmp / "fehlt.json")
check("fehlende Datei -> aktiv (Vorgabe)", k.aktiv, True)
check("fehlende Datei -> Fenster", k.fenster, "01:45–11:00")
check("fehlende Datei -> Tage", k.tage, (1, 2, 3, 4, 5))
check("fehlende Datei -> kein Hinweis (Vorgabe ist gueltig)", k.hinweise, [])

kaputt = tmp / "kaputt.json"
kaputt.write_text("{ kein json", encoding="utf-8")
k = Kostenpause(kaputt)
check("kaputte Datei -> aktiv bleibt", k.aktiv, True)
check("kaputte Datei -> Hinweis", len(k.hinweise), 1)

aus = tmp / "aus.json"
aus.write_text(json.dumps({"aktiv": False}), encoding="utf-8")
k = Kostenpause(aus)
check("abgeschaltet gelesen", k.aktiv, False)
check("abgeschaltet schaltet nichts ab, was es nicht gibt",
      k.pausiert(mo(3, 0)), False)

schief = tmp / "schief.json"
schief.write_text(json.dumps({"aktiv": "ja", "von": "25:00", "tage": [9]}),
                  encoding="utf-8")
k = Kostenpause(schief)
check("Schalter 'ja' ist kein Schalter -> Vorgabe an", k.aktiv, True)
check("ungueltige Uhrzeit -> Vorgabe", k.von, "01:45")
check("ungueltige Tage -> Vorgabe", k.tage, (1, 2, 3, 4, 5))
check("drei Hinweise", len(k.hinweise), 3)

print("== Schreiben: streng, atomar, neu gelesen ==")
schreib = tmp / "schreib.json"
k = Kostenpause(schreib)
ok_, meldung = k.setzen("aktiv", False)
check("aus schalten erlaubt", ok_, True)
check("Datei angelegt", schreib.is_file(), True)
check("nach dem Schreiben aus", k.aktiv, False)
k2 = Kostenpause(schreib)
check("frisch gelesen: aus bleibt aus", k2.aktiv, False)

ok_, meldung = k.setzen("von", "23:00")
check("Uhrzeit setzen", ok_, True)
check("Uhrzeit steht", k.von, "23:00")

ok_, meldung = k.setzen("von", "25:99")
check("ungueltige Uhrzeit abgelehnt", ok_, False)
check("Grund genannt", "keine Uhrzeit" in meldung, True)
check("Wert unveraendert", k.von, "23:00")

ok_, meldung = k.setzen("bis", "23:00")
check("gleiche Zeiten abgelehnt", ok_, False)
check("Grund: kein Fenster", "kein Fenster" in meldung, True)

ok_, meldung = k.setzen("quatsch", 1)
check("unbekanntes Feld abgelehnt", ok_, False)

ok_, meldung = k.setzen("tage", [6, 7])
check("Tage setzen", ok_, True)
check("Tage stehen", k.tage, (6, 7))

ok_, meldung = k.setzen("aktiv", "ja")
check("Text ist kein Schalter", ok_, False)
check("aktiv unveraendert", k.aktiv, False)

print("== Registry: die Sperre wirkt ==")


def reg_mit(pause_aktiv: bool | None, *, nur_teuer: bool = False):
    reg = Registry()
    ollama = Fake("ollama", cost=CostClass.FREE, access=Access.LOCAL, model="qwen")
    deep = Fake("deepseek", cost=CostClass.METERED, model="deepseek-flash")
    reg.register(ollama)
    reg.register(deep)
    gruppe = (["deepseek/deepseek-flash"] if nur_teuer
              else ["deepseek/deepseek-flash", "ollama/qwen"])
    reg.assign("denken", gruppe)
    if pause_aktiv is not None:
        p = Kostenpause(tmp / "p_sperre.json",
                        vorgabe={"aktiv": pause_aktiv,
                                 "von": "01:45", "bis": "11:00"})
        # Zeit festnageln: die Sperre muss im Fenster liegen.
        p.pausiert = lambda jetzt=None: pause_aktiv      # noqa: ARG005
        reg.pause = p
    return reg, deep, ollama


reg, deep, ollama = reg_mit(True, nur_teuer=True)
try:
    reg.call("denken", "hallo")
except NoProvider as exc:
    check("Pause: Klartext genannt", "Kostenpause" in str(exc), True)
    check("Pause: Anbieter benannt", "deepseek" in str(exc), True)
else:
    bad("Pause: Aufruf ging trotzdem durch")
check("Pause: METERED wurde nicht angesprochen", deep.calls, 0)

reg, deep, ollama = reg_mit(False)
r = reg.call("denken", "hallo")
check("ohne Pause: METERED antwortet", r.provider, "deepseek")
check("ohne Pause: pausiert=False", r.pausiert, False)

# Beide Ziele in einer Gruppe, Pause an: das freie gewinnt, das teure ruht.
reg, deep, ollama = reg_mit(True)
reg.assign("denken", ["ollama/qwen", "deepseek/deepseek-flash"])
r = reg.call("denken", "hallo")
check("Pause: freies Ziel antwortet", r.provider, "ollama")
check("Pause: als pausiert gemeldet", r.pausiert, True)
check("Pause: METERED blieb unberuehrt", deep.calls, 0)

print()
print(f"Ergebnis: {PASS} ok, {FAIL} FAIL")
sys.exit(1 if FAIL else 0)
