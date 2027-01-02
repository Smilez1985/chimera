"""Der Agent baut sein Gesicht selbst (DESIGN 3.3b, Nachtrag; 02.01.2027).

Bestellung smilez 15.11.2026, Entscheidungen 02.01.2027: beim Dienststart,
wenn `moods.json` fehlt oder leer ist, EIN Auftrag ans Modell auf dem Kanal
`gesicht`, hoechstens fuenf Ausdruecke, ueber `mood_anlegen` abgelegt. Ein
Fehlschlag wird beim naechsten Start erneut versucht. Und: ein eigener
Ausdruck, der wie ein Zustand heisst (`DENKT`), wird fuer diesen Zustand vor
den eingebauten genommen („Name = Zustand").

Geprueft wird der echte Code — `gesichtbau`, `Chimera.gesicht_bauen` und
`Face` an der echten Bibliothek; die Sitzung ist eine Attrappe, die den
Bau-Auftrag aufzeichnet und die Datei schreibt.

Aufruf: python3 tests/test_gesicht_bau.py
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(os.environ.get("CHIMERA_SRC") or ROOT / "src")))

from chimera import gesichtbau  # noqa: E402
from chimera.agent.face import Face  # noqa: E402
from chimera.app import Chimera  # noqa: E402
from chimera.mood import ablage as moodablage  # noqa: E402
from chimera.mood.registry import Registry  # noqa: E402
from chimera.render.avatar import State  # noqa: E402

BIB = ROOT / "data" / "moods-builtin.json"
PASS = FAIL = 0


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


print("== braucht_bau: fehlt oder leer? ==")
with tempfile.TemporaryDirectory() as td:
    home = Path(td)
    check("ohne moods.json: ja", gesichtbau.braucht_bau(home), True)
    (home / "moods.json").write_text("{}", encoding="utf-8")
    check("leeres Objekt: ja", gesichtbau.braucht_bau(home), True)
    (home / "moods.json").write_text('{"moods": []}', encoding="utf-8")
    check("leere Liste: ja", gesichtbau.braucht_bau(home), True)
    (home / "moods.json").write_text(
        '{"moods": [{"id": 1, "origin": "generated", "mood": {"name": "A"}}]}',
        encoding="utf-8")
    check("ein Eintrag: nein", gesichtbau.braucht_bau(home), False)
    (home / "moods.json").write_text("kaputt", encoding="utf-8")
    check("kaputte Datei: ja (neu bauen)", gesichtbau.braucht_bau(home), True)


class Sitzung:
    """Sitzungs-Attrappe: zeichnet den Auftrag auf, schreibt auf Wunsch."""

    def __init__(self, schreibt=False, bricht=False):
        self.aufrufe = []
        self.schreibt = schreibt
        self.bricht = bricht

    def ask(self, prompt, channel=None):
        self.aufrufe.append((prompt, channel))
        if self.bricht:
            raise RuntimeError("Modell weg")
        if self.schreibt:
            home = Path(self.home)
            reg = Registry.load(BIB)
            moodablage.anlegen(reg, home / "moods.json", "DENKT",
                               von="IDLE", felder={})


print("== bauen: ein Auftrag auf Kanal gesicht ==")
import logging  # noqa: E402

class _Schweiger(logging.Handler):
    def emit(self, record):
        pass

logging.getLogger("chimera.gesichtbau").addHandler(_Schweiger())

with tempfile.TemporaryDirectory() as td:
    home = Path(td)
    s = Sitzung()
    gebaut = gesichtbau.bauen(s, home)
    check("nichts angelegt -> False", gebaut, False)
    check("genau ein Auftrag", len(s.aufrufe), 1)
    prompt, kanal = s.aufrufe[0]
    check("Kanal heisst gesicht", kanal.name, "gesicht")
    check("Auftrag nennt das Werkzeug mood_anlegen",
          "mood_anlegen" in prompt, True)
    check("Auftrag nennt die Zustandsnamen (DENKT)", "DENKT" in prompt, True)
    check("Auftrag nennt die Obergrenze 5",
          str(gesichtbau.MAX_AUSDRUECKE) in prompt, True)

with tempfile.TemporaryDirectory() as td:
    home = Path(td)
    s = Sitzung(schreibt=True)
    s.home = home
    gebaut = gesichtbau.bauen(s, home)
    check("nach dem Bau steht die Ablage -> True", gebaut, True)
    check("moods.json ist da", (home / "moods.json").exists(), True)

print("== Chimera.gesicht_bauen ==")
with tempfile.TemporaryDirectory() as td:
    home = Path(td)
    s = Sitzung()
    ns = SimpleNamespace(home=home, face=object(), session=s)
    check("ohne Ablage: baut (False, weil nichts geschrieben wurde)",
          Chimera.gesicht_bauen(ns), False)
    check("Auftrag ergangen", len(s.aufrufe), 1)
    # Jetzt liegt eine Ablage da: kein zweiter Bau.
    s.home = home
    s.schreibt = True
    gesichtbau.bauen(s, home)          # schreibt moods.json
    s2 = Sitzung()
    ns2 = SimpleNamespace(home=home, face=object(), session=s2)
    check("mit eigener Ablage: nichts zu tun", Chimera.gesicht_bauen(ns2), False)
    check("und kein weiterer Auftrag", len(s2.aufrufe), 0)
    ns3 = SimpleNamespace(home=home, face=None, session=s2)
    check("ohne Gesicht: nichts", Chimera.gesicht_bauen(ns3), False)

print("== Name = Zustand: eigener Ausdruck vor den eingebauten ==")
with tempfile.TemporaryDirectory() as td:
    reg = Registry.load(BIB)
    st = State()
    f = Face(reg, st)
    f.show_state("denkt")
    check("ohne eigenen: denkt -> THINKING (eingebaut)", st.mood_name, "THINKING")
    pfad = Path(td) / "moods.json"
    moodablage.anlegen(reg, pfad, "DENKT", von="IDLE", felder={})
    f2 = Face(reg, st)
    f2.show_state("denkt")
    check("eigener DENKT wird fuer denkt genommen", st.mood_name, "DENKT")
    f2.show_state("spricht")
    check("Zustand ohne eigenen Namen bleibt eingebaut", st.mood_name, "SPEAK")
    moodablage.anlegen(reg, pfad, "WARTET", von="IDLE", felder={})
    f3 = Face(reg, st)
    f3.show_state("wartet")
    check("eigener WARTET zeigt die Ruhe", st.mood_name, "WARTET")


printed = "ok" if FAIL == 0 else "FAIL"
print(f"\nErgebnis: {PASS} ok, {FAIL} fehlgeschlagen")
raise SystemExit(0 if FAIL == 0 else 1)
