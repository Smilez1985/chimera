"""Von selbst etwas tun: Idle-Filler nach Ruhezeit (DESIGN, Regel „Ambiente").

**Was sich am 25.11.2026 geändert hat** (Bestellung smilez): Der Zufall hat
vorher die **Systemzustände überschrieben** — endlose Ausdrücke wie `ROCK`
blieben als Ruhegesicht stehen, endliche wie `JOINT` sperrten sogar einen
hereinkommenden Zustand (`denkt` blieb `JOINT`, am Gerät nachgemessen). Neu:

- Der Zufall darf **nur das Idle** besetzen und läuft **einmal** durch
  (feste Länge, sonst `FILLER_SEKUNDEN` = 20 s), danach steht wieder `IDLE`.
- Ein Systemzustand bricht den Filler **jederzeit** ab (W1 A).
- Kandidaten sind nur noch **COFFEE**, **JOINT** und **BONG**; alles andere
  (Musik-Ausdrücke) kommt **seltener** und **nie morgens oder abends**.
- Die Ruhezeit ist **einstellbar** (Vorgabe 5–15 Minuten, zufällig in diesem
  Bereich); sie ist die einzige Zahl, an der der Zufall noch hängt.

Die Entscheidung bleibt eine **reine Funktion** mit eingesetzter Uhr und
eingesetztem Zufall — kein Faden, kein Timer. Der Dienst ruft sie in seinem
30-s-Takt.
"""

from __future__ import annotations

import logging
import random
import time

log = logging.getLogger(__name__)

#: Ausdrücke, die **nie** als Filler kommen — sie behaupten einen Zustand
#: (Regel „Sprechgesicht"). Ein Idle-Filler darf nicht „ich arbeite" sagen.
KEIN_FILLER = frozenset({"WORK", "SPEAK", "LISTEN", "IDLE"})

#: Standzeit eines Fillers ohne eigene Länge (smilez, 25.11.2026: „läuft aber
#: nur einmal durch (oder wenn keine feste Länge für 20 Sekunden)").
FILLER_SEKUNDEN = 20.0

#: Ruhezeit vor einem Filler: Vorgabe **5 bis 15 Minuten**, zufällig in diesem
#: Bereich (smilez, 25.11.2026). Der Nutzer aendert sie im Reiter
#: Einstellungen (seit 15.11. dort, vorher im Avatar-Reiter).
RUHE_MIN_S = 5 * 60
RUHE_MAX_S = 15 * 60

#: Untergrenze, damit eine unsinnige Einstellung den Dienst nicht im
#: 30-s-Takt würfeln laesst.
RUHE_HART_MIN_S = 60

#: Sperre je Ausdruck: derselbe Filler kommt fruehestens nach 20 Minuten
#: wieder — **weich**: ist keiner mehr frei, kommt der am laengsten nicht
#: gezeigte. Eine harte Mauer machte aus dem Wurf wieder eine Reihenfolge
#: (Lehre vom 15.11.2026: „jetzt steht da seit Stunden das face chill").
SPERRE_JE_AUSDRUCK_S = 20 * 60

#: Die Fenster. `von <= Stunde < bis`; der Wert ist das **Gewicht** (1.0 =
#: normal, kleiner = seltener). Was nicht im Fenster steht, kommt zu dieser
#: Stunde nicht vor.
#:
#: smilez, 25.11.2026: *„alles andere (als Coffee Joint und Bing) seltener,
#: nie morgends oder abends (da immer Coffee und Joint morgends, Joint und
#: Bong abends)"* — deshalb steht tagsüber Musik drin, morgens und abends
#: aber **nur** die Handlungen.
FENSTER = (
    (5, 11, {"COFFEE": 1.0, "JOINT": 0.5}),
    (11, 18, {
        "MUSIC": 0.25, "ROCK": 0.25, "JAZZ": 0.25, "HIPHOP": 0.25,
        "REGGAE": 0.25, "CLASSIC": 0.25, "HOUSE": 0.25, "CHILL": 0.25,
        "COFFEE": 0.15, "JOINT": 0.15, "BONG": 0.15,
    }),
    (18, 24, {"JOINT": 1.0, "BONG": 1.0}),
    (0, 5, {}),
)


def _fenster(stunde: int, tabelle=None):
    """Die Namens-Gewichte zur Stunde. `tabelle` leer = die Konstante FENSTER."""
    h = int(stunde) % 24
    for von, bis, namen in (tabelle or FENSTER):
        if von <= h < bis:
            return namen
    return {}


def fenster_pruefen(wert):
    """Eine Zeittabelle pruefen. Rueckgabe: normalisierte Tabelle oder None.

    Erwartet ``[[von, bis, {"NAME": gewicht}], ...]`` mit ``0 <= von < bis <=
    24`` und Gewichten > 0. Ein Gewicht von 0 waere dasselbe wie "nicht
    eintragen" -- es still zu erlauben hiesse, eine Tabelle anzunehmen, die
    etwas anderes bedeutet, als sie sagt.
    """
    if not isinstance(wert, (list, tuple)) or not wert:
        return None
    out: list[tuple[int, int, dict]] = []
    for e in wert:
        if not isinstance(e, (list, tuple)) or len(e) != 3:
            return None
        von, bis, namen = e
        if isinstance(von, bool) or isinstance(bis, bool):
            return None
        if not (isinstance(von, int) and isinstance(bis, int)):
            return None
        if not (0 <= von < 24 and 0 < bis <= 24 and von < bis):
            return None
        if not isinstance(namen, dict):
            return None
        gewichte: dict[str, float] = {}
        for name, g in namen.items():
            if not isinstance(name, str) or not name:
                return None
            if isinstance(g, bool) or not isinstance(g, (int, float)):
                return None
            if g <= 0:
                return None
            gewichte[name] = float(g)
        out.append((von, bis, gewichte))
    return tuple(out)


def kandidaten(stunde: int, tabelle=None) -> tuple[str, ...]:
    """Die Ausdruecke, die zu dieser Stunde vorkommen duerfen (leer = Ruhe)."""
    return tuple(_fenster(stunde, tabelle))


def gewicht(name: str, stunde: int, tabelle=None) -> float:
    """Wie gern dieser Ausdruck zu dieser Stunde kommt (0 = nie)."""
    return float(_fenster(stunde, tabelle).get(name, 0.0))


class Ambiente:
    """Waehlt nach einer Ruhezeit EINEN Filler -- und merkt sich, wann.

    ``uhr`` ist die monotone Uhr (fuer Tests einsetzbar), ``zufall`` liefert
    Werte in ``[0, 1)``. Beides ist austauschbar, damit die Entscheidung ohne
    Warten und ohne Wuerfelglueck pruefbar bleibt.
    """

    def __init__(self, *, uhr=time.monotonic, zufall=random.random,
                 ruhe_min_s: float = RUHE_MIN_S, ruhe_max_s: float = RUHE_MAX_S):
        self._uhr = uhr
        self._zufall = zufall
        self.einstellen(ruhe_min_s, ruhe_max_s)
        self._sperre_s: int = SPERRE_JE_AUSDRUCK_S
        #: Die Zeittabelle: welche Ausdruecke zu welcher Stunde und mit
        #: welchem Gewicht. Vorgabe ist die Konstante; der Dienst kann sie
        #: aus der Ablage ersetzen (03.12.2026).
        self._fenster = FENSTER
        self._letzter: float | None = None
        self._letzter_name: str | None = None
        self._je: dict[str, float] = {}
        self._faellig: float | None = None

    # --- Einstellung (Reiter Einstellungen / Zuruf) -----------------------

    def einstellen(self, ruhe_min_s: float, ruhe_max_s: float) -> tuple[int, int]:
        """Ruhezeit setzen. Rueckgabe: was wirklich gilt (Sekunden).

        Die beiden Werte werden **geordnet**: hat jemand 20 und 5 eingetragen,
        gilt 5–20. Ohne das waere die Spanne negativ und der Zufall zoege
        immer denselben Wert (am 25.11. beim Bauen aufgefallen).
        """
        a = max(RUHE_HART_MIN_S, int(ruhe_min_s))
        b = max(RUHE_HART_MIN_S, int(ruhe_max_s))
        lo, hi = (a, b) if a <= b else (b, a)
        self._ruhe_min = lo
        self._ruhe_max = hi
        # Eine laufende Frist wird neu gezogen, sonst gaelte eine alte Zahl.
        self._faellig = None
        return lo, hi

    @property
    def ruhezeit(self) -> tuple[int, int]:
        return self._ruhe_min, self._ruhe_max

    def einstellen_sperre(self, sekunden: float) -> int:
        """Sperre je Ausdruck setzen. Rueckgabe: was wirklich gilt.

        Untergrenze `RUHE_HART_MIN_S`: eine Sperre von 0 hiesse, dass derselbe
        Ausdruck sofort wieder kommen darf -- dann waere die Weiche sinnlos.
        """
        self._sperre_s = max(RUHE_HART_MIN_S, int(sekunden))
        return self._sperre_s

    @property
    def sperre(self) -> int:
        return self._sperre_s

    def einstellen_fenster(self, tabelle) -> bool:
        """Die Zeittabelle setzen. Ungueltiges aendert **nichts**.

        Geprueft wird hier, nicht im Aufrufer: eine Tabelle mit Stunde 25
        oder einem Gewicht von 0 wuerde die Auswahl still verfaelschen --
        ein Ausdruck kaeme nie oder immer.
        """
        geprueft = fenster_pruefen(tabelle)
        if geprueft is None:
            return False
        self._fenster = geprueft
        return True

    @property
    def fenster(self):
        return self._fenster

    # --- Entscheidung -----------------------------------------------------

    def tick(self, *, stunde: int, frei: bool, haelt: bool,
             vorhanden) -> str | None:
        """Ein Takt. Rueckgabe: der Filler, der jetzt laufen soll -- oder None.

        ``frei``      -- der Agent tut gerade nichts (kein laufender Auftrag).
        ``haelt``     -- ein Ausdruck laeuft und sperrt.
        ``vorhanden`` -- die Namen der Bibliothek (was es wirklich gibt).
        """
        jetzt = self._uhr()
        if self._faellig is None:
            self._faellig = jetzt + self._zufall_spanne()
        # Die Frist laeuft auch, waehrend gearbeitet wird: sonst waere nach
        # einem langen Auftrag sofort ein Filler faellig.
        if not frei or haelt:
            return None
        if jetzt < self._faellig:
            return None
        namen = [n for n in kandidaten(stunde, self._fenster)
                 if n in vorhanden and n not in KEIN_FILLER]
        if not namen:
            # Fenster ohne Kandidaten (Nacht): Frist neu ziehen, nicht jeden
            # Takt erneut pruefen.
            self._faellig = jetzt + self._zufall_spanne()
            return None
        # Nie zweimal dasselbe hintereinander (15.11.2026).
        if len(namen) > 1 and self._letzter_name in namen:
            namen = [n for n in namen if n != self._letzter_name]
        alter = {n: jetzt - self._je.get(n, float("-inf")) for n in namen}
        erlaubt = [n for n in namen if alter[n] >= self._sperre_s]
        if not erlaubt:
            # Weiche Sperre: der am laengsten nicht gezeigte darf doch.
            erlaubt = sorted(namen, key=lambda n: alter[n], reverse=True)[:1]
        gewichte = [gewicht(n, stunde, self._fenster) for n in erlaubt]
        rest = self._zufall() * sum(gewichte)
        wahl = erlaubt[-1]
        for name, g in zip(erlaubt, gewichte):
            rest -= g
            if rest <= 0:
                wahl = name
                break
        self._letzter = jetzt
        self._letzter_name = wahl
        self._je[wahl] = jetzt
        self._faellig = jetzt + self._zufall_spanne()
        log.info("Ambiente: %s als Filler (Stunde %d, %d von %d moeglich)",
                 wahl, stunde, len(erlaubt), len(namen))
        return wahl

    def _zufall_spanne(self) -> float:
        return self._zufall() * (self._ruhe_max - self._ruhe_min) + self._ruhe_min

    def vergessen(self) -> None:
        """Alles zuruecksetzen (Neustart, Test)."""
        self._letzter = None
        self._letzter_name = None
        self._je.clear()
        self._faellig = None
