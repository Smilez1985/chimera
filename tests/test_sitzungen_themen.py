"""Sitzungen sind Themen (DESIGN, Regel „Sitzungen sind Themen", 09.12.2026).

Auftrag smilez: neuer leerer Chat, Chat ins Archiv, Archiv durchsuchen, auf
einen Chat verweisen und dort nachsehen — damit der laufende Kontext ein
Thema bleibt statt „alles, was je gesagt wurde".

Geprüft wird, was die Regel zusagt:

1. **Titel**: der Nutzer setzt ihn; tut er es nicht, setzt der Agent ihn
   einmal — ein späterer Aufruf ändert nichts.
2. **Neuer Chat**: neue Sitzung, alte im Archiv, ``haupt`` zeigt auf die neue.
3. **Archivieren**: die Sitzung verlässt ``sitzungen/``, der Zeiger leert
   sich, das Verzeichnis liegt entpackt im Archiv.
4. **Suchen** findet in aktiver Sitzung, entpacktem Archiv und gepackter
   ``.tgz`` — und liefert Fundstellen, keinen Verlauf.
5. **chat_lesen** liefert den Wortlaut, höchstens 60 Zeilen.
6. **Die Ablage bleibt jung**: mehr als zehn Archive werden gepackt.

Aufruf: python3 tests/test_sitzungen_themen.py
"""
from __future__ import annotations

import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from chimera import ablage as A  # noqa: E402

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
        ok(f"{was}: {soll!r}")
    else:
        bad(f"{was}: {ist!r} (erwartet {soll!r})")


def main() -> int:
    print("=== Sitzungen sind Themen ===")
    with tempfile.TemporaryDirectory(prefix="sitz-") as tmp:
        wurzel = Path(tmp)
        ab = A.Ablage(wurzel)

        # --- 1. Titel ---------------------------------------------------
        sid = ab.aktiv()
        pruefe(ab.titel(sid).startswith("ohne Titel"), True, "ohne Titel ehrlich benannt")
        ab.titel_setzen(sid, "  Thema   Eins  ")
        pruefe(ab.titel(sid), "Thema Eins", "Titel wird gesetzt und geglaettet")
        ab.titel_setzen(sid, "Zweiter Versuch")
        pruefe(ab.titel(sid), "Thema Eins", "ein gesetzter Titel bleibt (kein Umbenennen)")

        # --- 1b. Titel aus dem ersten Satz (09.12.2026) ----------------
        # smilez: "Darf Agent selbst setzen wenn ich keinen Titel setze".
        # Es passiert im Harness, ohne Modell: der erste Satz, gekuerzt.
        a2 = A.Ablage(wurzel / "titel")
        s2 = a2.aktiv()
        pruefe(a2.titel(s2).startswith("ohne Titel"), True, "neue Sitzung ohne Titel")
        a2.anhaengen({"art": "nachricht", "rolle": "user",
                      "inhalt": "Wie baue ich den Chat um? Zweiter Satz."})
        pruefe(a2.titel(s2), "Wie baue ich den Chat um",
               "Titel entsteht aus dem ersten Satz")
        a2.anhaengen({"art": "nachricht", "rolle": "user", "inhalt": "Noch was."})
        pruefe(a2.titel(s2), "Wie baue ich den Chat um",
               "der erste Satz bleibt (kein Umbenennen)")
        s3 = a2.wechseln("")
        a2.titel_setzen(s3, "Handgesetzt")
        a2.anhaengen({"art": "nachricht", "rolle": "user", "inhalt": "Anderer Anfang"})
        pruefe(a2.titel(s3), "Handgesetzt", "ein gesetzter Titel bleibt")

        # --- 2. Neuer Chat ---------------------------------------------
        ab.anhaengen({"art": "nachricht", "rolle": "user", "inhalt": "erste Frage"})
        neu = ab.wechseln("")
        ab.titel_setzen(neu, "Thema Zwei")
        pruefe(ab.aktiv(), neu, "nach dem Wechsel zeigt haupt auf die neue Sitzung")
        pruefe((wurzel / "sitzungen" / sid).is_dir(), True, "alte Sitzung noch da")

        # --- 3. Archivieren --------------------------------------------
        alte = ab.aktiv()
        ab.anhaengen({"art": "nachricht", "rolle": "user", "inhalt": "zweite Frage"})
        vorher = ab.aktiv()
        okarch = ab.archivieren(vorher)
        pruefe(okarch, True, "archivieren meldet Erfolg")
        pruefe((wurzel / "sitzungen" / vorher).exists(), False,
               "die Sitzung verlaesst sitzungen/")
        pruefe((wurzel / "archiv" / vorher).is_dir(), True,
               "sie liegt ENTPACKT im Archiv (durchsuchbar)")
        pruefe((wurzel / "haupt").exists(), False, "der Zeiger ist geraeumt")

        # --- 4./5. Suchen und Lesen ------------------------------------
        # Gearbeitet wird mit der Sitzung, die WIRKLICH im Archiv liegt --
        # die gerade archivierte. (Beim ersten Anlauf pruefte der Test eine
        # Sitzung, die noch in sitzungen/ lag; die Mutation "nur aktive
        # Sitzung" blieb dadurch gruen.)
        treffer = ab.suchen("zweite Frage")
        pruefe(len(treffer) >= 1, True, "Suchen findet die archivierte Sitzung")
        if treffer:
            pruefe(treffer[0]["sitzung"], vorher, "Treffer nennt die richtige Sitzung")
            pruefe("zweite Frage" in treffer[0]["ausschnitt"], True,
                   "Treffer enthaelt den Ausschnitt")
            zeilen = ab.lesen_zeilen(vorher, 1, 60)
            pruefe(len(zeilen) >= 1, True, "chat_lesen findet die Zeile im Archiv")
        # Und die AELTERE (in sitzungen/ liegengebliebene) findet die Suche auch.
        pruefe(len(ab.suchen("erste Frage")) >= 1, True,
               "Suchen findet auch die vorige Sitzung in sitzungen/")

        # --- 6. Mehr als zehn Archive werden gepackt -------------------
        erste_id = ""
        for i in range(A.ARCHIV_ENTPACKT + 2):
            s = ab.wechseln("")
            ab.titel_setzen(s, f"Chat {i}")
            if i == 0:
                erste_id = s            # die aelteste -- sie wird gepackt
            ab.anhaengen({"art": "nachricht", "rolle": "user",
                          "inhalt": f"marker-{i}"})
            ab.archivieren(s)
        entpackt = [p for p in (wurzel / "archiv").glob("*") if p.is_dir()]
        gepackt = [p for p in (wurzel / "archiv").glob("*.tgz")]
        pruefe(len(entpackt), A.ARCHIV_ENTPACKT,
               "hoechstens zehn Archive liegen entpackt")
        pruefe(len(gepackt) >= 1, True, "aeltere Archive sind gepackt (.tgz)")
        # … und auch die gepackte ist durchsuchbar (ohne Auspacken).
        # Das Archiv im Fenster: Titel und Zeit, nicht nur Kennungen
        # (smilez, 09.12.2026: "kann keinen Chat aus dem Archiv mehr laden").
        stand = ab.sitzungen()
        pruefe(isinstance(stand["archiv"], list) and len(stand["archiv"]) >= 1, True,
               "sitzungen() listet das Archiv")
        eintrag = stand["archiv"][0]
        pruefe(sorted(eintrag.keys()), ["id", "titel", "zeit"],
               "je Archiveintrag Kennung, Titel und Zeit")
        pruefe(all(isinstance(x["titel"], str) and x["titel"] for x in stand["archiv"]),
               True, "jeder Eintrag hat einen Titel (nie leer)")
        # Neueste zuerst.
        zeiten = [x["zeit"] for x in stand["archiv"]]
        pruefe(zeiten == sorted(zeiten, reverse=True), True,
               "das Archiv ist nach Zeit sortiert (neueste zuerst)")

        # Gezielt: der Treffer muss AUS der gepackten Sitzung kommen -- sonst
        # beweist eine Handvoll entpackter Treffer nichts ueber die .tgz.
        # "marker-0" steht nur in der aeltesten, und die ist gepackt.
        pruefe(any(p.name == f"{erste_id}.tgz" for p in gepackt), True,
               "die aelteste Sitzung ist die gepackte")
        gefunden = ab.suchen("marker-0")
        pruefe([t["sitzung"] for t in gefunden], [erste_id],
               "Suchen liest auch die gepackte .tgz")

    print(f"\nErgebnis: {PASS} ok, {FAIL} fehlgeschlagen")
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
