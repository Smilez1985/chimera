"""Idle-Filler: harte Zustände, weicher Zufall (DESIGN, Regel „Ambiente").

Bestellung smilez 25.11.2026, wörtlich: *„das random wechseln des Gesichts
abschalten … bei idle muss idle mood sein, bis auf nach einer random Ruhezeit
… immer wieder random Kaffee, Joint oder Bong als idle filler Animation einmal
abgespielt werden … system überschreibt filler … zufall nicht ganz raus, aber
abschwächen"*.

Geprüft wird die echte Entscheidung (`agent/ambiente.py`) und das echte
Gesicht (`agent/face.py`) — mit eingesetzter Uhr und eingesetztem Zufall,
kein Nachbau der Regel.

Aufruf: python3 tests/test_ambiente.py
Gegenprobe: python3 tests/gegenprobe_ambiente.py
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(os.environ.get("CHIMERA_SRC") or ROOT / "src")))

from chimera.agent.ambiente import (  # noqa: E402
    FENSTER, FILLER_SEKUNDEN, KEIN_FILLER, RUHE_MAX_S, RUHE_MIN_S, Ambiente,
    gewicht, kandidaten)
from chimera.agent.face import Face  # noqa: E402
from chimera.mood.registry import Registry  # noqa: E402
from chimera.render.avatar import State  # noqa: E402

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


class Uhr:
    def __init__(self, start=0.0):
        self.t = start

    def __call__(self):
        return self.t

    def vor(self, s):
        self.t += s


class Zufall:
    """Feste Folge von Werten; danach immer der letzte."""

    def __init__(self, werte):
        self.werte = list(werte)

    def __call__(self):
        return self.werte.pop(0) if len(self.werte) > 1 else self.werte[0]


def bibliothek():
    reg = Registry()
    for m in json.loads((ROOT / "data" / "moods-builtin.json").read_text("utf-8"))["moods"]:
        reg.add(m)
    return reg


print("=== Fenster: wann darf was kommen (smilez, 25.11.2026) ===")

pruefe(kandidaten(7), ("COFFEE", "JOINT"), "morgens 07 Uhr")
pruefe(kandidaten(19), ("JOINT", "BONG"), "abends 19 Uhr")
pruefe(kandidaten(2), (), "nachts 02 Uhr")
pruefe("MUSIC" in kandidaten(14), True, "tagsüber 14 Uhr darf Musik")
pruefe("COFFEE" in kandidaten(14), True, "tagsüber ist Kaffee Gast")
pruefe(gewicht("COFFEE", 7) > gewicht("JOINT", 7), True,
       "morgens: Kaffee häufiger als Joint")
# Die Kernzusage: morgens und abends **nur** die Handlungen.
pruefe([n for n in kandidaten(7) if n.startswith("MUS")], [], "morgens keine Musik")
pruefe([n for n in kandidaten(20) if n not in ("JOINT", "BONG")], [],
       "abends nur Joint und Bong")

print("=== Ruhezeit: Vorgabe 5 bis 15 Minuten, einstellbar ===")
a = Ambiente(uhr=Uhr(), zufall=Zufall([0.0]))
pruefe(a.ruhezeit, (RUHE_MIN_S, RUHE_MAX_S), "Vorgabe")
pruefe(a.einstellen(1800, 600), (600, 1800), "20 und 10 wird geordnet")
pruefe(a.einstellen(30, 60), (60, 60), "unter der Untergrenze wird angehoben")

print("=== Filler: erst nach der Ruhezeit, dann genau einer ===")
uhr = Uhr()
a = Ambiente(uhr=uhr, zufall=Zufall([0.0]))          # Spanne = 5 min
vorhanden = set(bibliothek().names())
pruefe(a.tick(stunde=7, frei=True, haelt=False, vorhanden=vorhanden), None,
       "erster Takt zieht nur die Frist")
uhr.vor(4 * 60)
pruefe(a.tick(stunde=7, frei=True, haelt=False, vorhanden=vorhanden), None,
       "nach 4 min noch nichts")
uhr.vor(2 * 60)
wahl = a.tick(stunde=7, frei=True, haelt=False, vorhanden=vorhanden)
pruefe(wahl in ("COFFEE", "JOINT"), True, "nach 6 min kommt ein Filler")
uhr.vor(1)
pruefe(a.tick(stunde=7, frei=True, haelt=False, vorhanden=vorhanden), None,
       "danach ist wieder Ruhe")

print("=== Während der Arbeit und bei laufendem Ausdruck: kein Filler ===")
uhr = Uhr()
a = Ambiente(uhr=uhr, zufall=Zufall([0.0]))
a.tick(stunde=7, frei=True, haelt=False, vorhanden=vorhanden)
uhr.vor(20 * 60)
pruefe(a.tick(stunde=7, frei=False, haelt=False, vorhanden=vorhanden), None,
       "beschäftigt -> kein Filler")
pruefe(a.tick(stunde=7, frei=True, haelt=True, vorhanden=vorhanden), None,
       "Ausdruck läuft -> kein Filler")

print("=== Nie zweimal derselbe, und nie ein Zustandsausdruck ===")
uhr = Uhr()
a = Ambiente(uhr=uhr, zufall=Zufall([0.0]))
a.tick(stunde=7, frei=True, haelt=False, vorhanden=vorhanden)  # Frist ziehen
gesehen = []
for _ in range(4):
    uhr.vor(30 * 60)
    gesehen.append(a.tick(stunde=7, frei=True, haelt=False, vorhanden=vorhanden))
pruefe(None in gesehen, False, "jeder Takt nach der Ruhezeit liefert einen Filler")
pruefe(all(x in ("COFFEE", "JOINT") for x in gesehen), True, "nur Fenster-Namen")
pruefe(all(a != b for a, b in zip(gesehen, gesehen[1:])), True,
       "nie zweimal hintereinander")
pruefe(KEIN_FILLER & set(gesehen), set(), "kein Zustandsausdruck als Filler")

print("=== Nur was es gibt, wird gewählt ===")
uhr = Uhr()
a = Ambiente(uhr=uhr, zufall=Zufall([0.0]))
a.tick(stunde=7, frei=True, haelt=False, vorhanden={"JOINT"})
uhr.vor(20 * 60)
pruefe(a.tick(stunde=7, frei=True, haelt=False, vorhanden={"JOINT"}), "JOINT",
       "fehlt der Kaffee, kommt der Joint")

print("=== Gesicht: Filler sperrt nicht, Zustand gewinnt, danach IDLE ===")
reg = bibliothek()
st = State()
f = Face(reg, st)

f.show_state("wartet")
pruefe((st.mood or {}).get("name"), "IDLE", "Idle zeigt IDLE")

f.set_filler("JOINT")
pruefe((st.mood or {}).get("name"), "JOINT", "Filler steht")
pruefe(f.laeuft, False, "Filler sperrt keine Zustände")
pruefe(f._agent_mood, "", "Filler wird nicht zum Agentengesicht")

f.show_state("denkt")
pruefe((st.mood or {}).get("name") in ("THINKING", "CURIOUS"), True,
       "Zustand überschreibt den Filler")
pruefe(f._filler, False, "Filler ist beendet")

# Seit 28.11.2026 hat ein laufender Zustand Vorrang: ein Filler kommt gar
# nicht erst durch (smilez: "idle soll nur ein fueller zwischen den Phasen
# sein"). Danach nimmt `wartet` den Zustand zurueck.
f.set_filler("COFFEE")
pruefe((st.mood or {}).get("name"), "THINKING",
       "kein Filler, solange der Zustand laeuft")
pruefe(f.zustand_aktiv, True, "der Zustand gilt weiter")
f.show_state("wartet")
pruefe((st.mood or {}).get("name"), "IDLE", "nach dem Zustand wieder IDLE")

print("=== Der Denk-Ausdruck hat Vorrang vor dem Zufall ===")
st2 = State()
f2 = Face(reg, st2)
f2.set_filler("BONG")
f2.show_state("denkt")
pruefe((st2.mood or {}).get("name") in ("THINKING", "CURIOUS"), True,
       "denkt bricht den Bong ab")

print("=== Sperre je Ausdruck ist einstellbar (03.12.2026) ===")
# Vorher stand sie als Konstante im Modul -- der Nutzer konnte sie nirgends
# einstellen. Jetzt kommt sie aus der Ablage; geprueft wird hier der Kern:
# der Wert wirkt, hat eine Untergrenze, und die Sperre greift wirklich.
from chimera.agent.ambiente import Ambiente, SPERRE_JE_AUSDRUCK_S
a1 = Ambiente()
pruefe(a1.sperre, SPERRE_JE_AUSDRUCK_S, "Vorgabe ist die bisherige Konstante")
pruefe(a1.einstellen_sperre(300), 300, "fuenf Minuten gesetzt")
pruefe(a1.sperre, 300, "und sie gilt")
pruefe(a1.einstellen_sperre(0), 60, "0 wird auf die Untergrenze gehoben")

# Wirkung: mit kurzer Sperre darf derselbe Ausdruck frueher wieder kommen.
import itertools
uhr = itertools.count()
zeit = lambda: float(next(uhr))  # noqa: E731
a2 = Ambiente(uhr=zeit, zufall=lambda: 0.5)
a2.einstellen(60, 60)
a2.einstellen_sperre(120)
vorhanden = {"COFFEE", "JOINT", "BONG", "MUSIC"}
erster = None
for _ in range(400):
    w = a2.tick(stunde=12, frei=True, haelt=False, vorhanden=vorhanden)
    if w:
        erster = w
        break
pruefe(erster is not None, True, "irgendwann kommt ein Filler")
# Nach der Sperre muss ein anderer kommen -- nie derselbe sofort.
zweiter = None
for _ in range(400):
    w = a2.tick(stunde=12, frei=True, haelt=False, vorhanden=vorhanden)
    if w:
        zweiter = w
        break
pruefe(zweiter != erster, True, f"nicht derselbe zweimal hintereinander ({erster} -> {zweiter})")

print("=== Zeittabelle ist einstellbar (03.12.2026) ===")
# Vorher war FENSTER eine Modulkonstante: welcher Ausdruck zu welcher Stunde
# kommt, liess sich nirgends aendern.
from chimera.agent.ambiente import FENSTER as VORGABE, kandidaten
a3 = Ambiente()
pruefe(kandidaten(3, a3.fenster), (), "Vorgabe: um 3 Uhr ruht es")
pruefe(a3.einstellen_fenster([[0, 24, {"COFFEE": 1.0}]]), True, "eigene Tabelle angenommen")
pruefe(kandidaten(3, a3.fenster), ("COFFEE",), "jetzt kommt Kaffee auch um 3")
# Ungueltiges aendert nichts -- sonst waere die Tabelle still verfaelscht.
pruefe(a3.einstellen_fenster([[25, 26, {"A": 1.0}]]), False, "Stunde 25 abgelehnt")
pruefe(a3.einstellen_fenster([[1, 2, {"A": 0}]]), False, "Gewicht 0 abgelehnt")
pruefe(a3.einstellen_fenster([[5, 5, {"A": 1.0}]]), False, "leeres Fenster abgelehnt")
pruefe(kandidaten(3, a3.fenster), ("COFFEE",), "nach den Fehlversuchen gilt weiter die eigene Tabelle")
pruefe(a3.einstellen_fenster(VORGABE), True, "die Vorgabe ist selbst gueltig")

print(f"\n  {PASS} ok, {FAIL} FAIL")
sys.exit(0 if FAIL == 0 else 1)
