"""Die Brücke zwischen Agent und Gesicht.

Damit `set_face` nicht ins Leere greift und der Agentzustand sichtbar wird
(`docs/DESIGN.md`, Abschnitt „Zustand sichtbar machen"). Ohne diese Brücke wären Werkzeug und Renderer zwei
Bausteine ohne Verbindung — gebaut, aber nicht verdrahtet (Regel 10h).

Zwei Richtungen:

* **Der Agent setzt einen Ausdruck** — über einen Namen aus der
  Bibliothek oder eine Mischung (``CHILL+ROCK``).
* **Der Zustand setzt einen Ausdruck** — denkt, arbeitet, spricht,
  verwirrt. Das ist die ehrliche Anzeige: Ein Agent, der sich verrennt,
  sieht man das an.
"""

from __future__ import annotations

import logging
import time

from ..mood import ablage as moodablage
from ..mood import blend
from ..mood.ablage import AblageFehler
from .ambiente import FILLER_SEKUNDEN

log = logging.getLogger(__name__)

#: Welcher Ausdruck zu welchem Zustand passt. Die Namen sind Vorschläge —
#: fehlt einer in der Bibliothek, wird der Zustand einfach nicht angezeigt,
#: statt dass etwas abstürzt.
STATE_MOODS = {
    "wartet": ("IDLE",),
    "hoert": ("LISTEN",),
    # `THINKING` ist der Denk-Ausdruck mit den Zahnrädern (smilez,
    # 25.11.2026). `CURIOUS` bleibt als Rückfall, falls eine eigene Bibliothek
    # ihn nicht hat — ein Zustand darf nie ohne Ausdruck dastehen.
    "denkt": ("THINKING", "CURIOUS", "IDLE"),
    "arbeitet": ("WORK", "CURIOUS"),
    # Werkzeugarbeit (Skills, MCP, ACP, Befehle, Netz) — der Presslufthammer
    # mit Gehoerschutz. Bestellung smilez, 12.12.2026: Work (Dateien) und
    # Tool_use (Werkzeuge) sind ZWEI Zustaende; bis dahin trug auch die
    # Werkzeugarbeit die Tastatur, und `TOOLS` wurde von niemandem benutzt.
    "werkzeug": ("TOOLS", "WORK", "CURIOUS"),
    "spricht": ("SPEAK",),
    "verwirrt": ("CHAOS", "SCARED"),
    "fehler": ("SAD", "SCARED"),
    # RAM knapp / OOM-Gefahr (smilez, 25.11.2026). Ein Zustand, kein Beiwerk:
    # wer den Speicher zufaehrt, soll das am Geraet sehen, bevor der
    # OOM-Killer zuschlaegt.
    "speicher": ("SPEICHER", "SAD"),
    # Hitze **kritisch** (smilez, 25.11.2026: „bleibt als Vorstufe, wenn es
    # problematisch wird muss eigener mood gezeigt werden"). Bis dahin ist es
    # eine Überlagerung (Lider, Schweiß) und kein Zustand.
    "heiss": ("HITZE", "SPEICHER", "SCARED"),
}

#: Ausdrücke, die eine **Tätigkeit behaupten**. Sie gehören einem Zustand,
#: nicht dem Agenten: „WORK" heißt „ich arbeite gerade". Steht der Agent
#: still, darf das Gesicht das nicht weiter sagen (smilez, 15.11.2026:
#: *„aktuell zeigt er Work … aber da das llm momentan nicht arbeitet ist der
#: Zustand gelogen"*). Deshalb nimmt die Ruhe diese Ausdrücke zurück, auch
#: wenn der Agent sie selbst gesetzt hat — ein ``set_face WORK`` von Hand ist
#: kein Dauerzustand, sondern eine Aussage über einen Moment.
#:
#: Ausdrücke, die **keine** Tätigkeit behaupten (BONG, ROCK, COFFEE, eigene
#: Moods), bleiben davon unberührt: sie sind Stimmung, nicht Arbeitsbericht.
STATE_ANSPRUCH = frozenset(
    name for zustand, namen in STATE_MOODS.items() if zustand != "wartet"
    for name in namen
)

#: Zustandsnamen, die ein selbst gebauter Ausdruck tragen darf („Name =
#: Zustand", Entscheidung smilez 02.01.2027): Heisst ein eigener Ausdruck
#: `DENKT`, zeigt ihn der Zustand `denkt` VOR den eingebauten Kandidaten.
#: `wartet` zaehlt nicht dazu -- es ist kein Taetigkeitsausdruck.
ZUSTAND_NAMEN = frozenset(z.upper() for z in STATE_MOODS if z != "wartet")

#: Zustände, die hart umschalten sollen — ein Schreck blendet nicht ein
#: (Regel 6b).
HARD_STATES = {"verwirrt", "fehler", "speicher", "heiss"}

#: Zustaende, die am Koerper haengen (Mund, Ohr) statt an der Stimmung.
#: Ein Agentenausdruck darf sie nicht ueberdecken -- sie brechen ihn wie ein
#: Reflex (smilez, 09.12.2026: ueberdeckbar sind denken/arbeiten/tooluse).
SPRECH_ZUSTAENDE = {"spricht", "hoert"}

#: Veraltet: Die Standzeit kommt aus dem Aufruf oder aus dem Ausdruck.
#: Ohne beides gilt ein Ausdruck **bis zur Ablösung** (smilez, 15.11.2026:
#: „muss das mood … oder das llm entscheiden — bis Ablösung oder x
#: Sekunden"). Die Zahl bleibt als benannter Wert stehen, damit niemand
#: eine alte 5 aus dem Code fischen muss.
#:
#: Fund am Gerät (15.11.2026, smilez): *„wird das so schnell abgespielt … das
#: es kaum zu sehen und sofort vorbei ist"*. Nachgemessen: Die Bewegung eines
#: Moods ist in Ordnung (eingebaute Ausdrücke schwingen zwischen 0,5 s und
#: 21 s je Periode), aber der Ausdruck war nur **0,45 s** zu sehen — die
#: Übergangsdauer. Danach meldete die Schleife ``arbeitet`` und blendete ihn
#: weg. Ein Befehl, dessen Ergebnis man nicht sieht, ist kein Befehl.
#:
#: Seit derselben Nacht entscheidet die Dauer der Aufruf selbst (smilez:
#: „muss das mood … oder das llm entscheiden — bis Ablösung oder x
#: Sekunden"): ``dauer`` am Werkzeug, sonst ``dauer_s`` des Ausdrucks,
#: sonst diese Zahl.
HALT_S = 5.0

#: Wie lange der Agent den **Zustand** ueberdecken darf (smilez, 09.12.2026:
#: *„Wenn er es im Turn setzt soll es denken/arbeiten/tooluse fuer 30 Sekunden
#: ueberschreiben. Er darf eigene ausdruecke nur max 10 bis 60 Sekunden
#: anzeigen, dann greift wieder das System"*).
#:
#: Das Problem davor: Ohne `dauer` galt ein Ausdruck **bis zur Ablösung** --
#: ein Modell, das einmal ROCK setzte, liess das Gesicht stehen, bis jemand
#: anderes es ueberschrieb. Umgekehrt ueberdeckte der Zustand den Wunsch
#: sofort, sodass ein liebevoll gebautes Gesicht nie zu sehen war. Beides ist
#: eine Form von Verschwendung: Tokens fuer ein Gesicht, das niemand sieht,
#: oder ein System, dessen Zustand dauerhaft ausser Kraft ist.
#:
#: Der Mittelweg: **Der Agent ueberdeckt den Zustand, aber begrenzt.** Ein
#: Ausdruck, der dem Zustand ohnehin entspricht, steht kuerzer (er sagt nichts
#: Neues); einer, der ihm widerspricht, darf die volle Zeit (das ist eine
#: Aussage). Danach gilt wieder der Zustand.
AGENT_STAND_S = 30.0   # ohne Angabe im Turn
AGENT_MIN_S = 10.0     # kuerzer sieht niemand -- und laenger braucht ein
                       # Ausdruck, der zum Zustand passt, nicht
AGENT_MAX_S = 60.0     # laenger gehoert das Gesicht dem System


def signatur(zustand: str | None, mood: str | None, quelle: str = "") -> str:
    """Die Signatur fuer das Entscheidungsprotokoll (21.12.2026).

    Noisy-Recon: eine Zeile je **Wechsel**, nicht je Takt. Die Signatur
    besteht aus dem, was den sichtbaren Zustand ausmacht: dem
    Agentenzustand (``None`` = wartet), dem Ausdruck, der jetzt steht, und
    wer ihn gesetzt hat (``zustand``, ``agent``, ``filler``, ``ablauf``).
    Bleibt die Signatur gleich, gibt es keine neue Zeile.
    """
    return "%s|%s|%s" % (zustand or "wartet", mood or "-", quelle or "-")


class Face:
    """Setzt Ausdrücke auf dem Renderer-Zustand."""

    def __init__(self, registry, state, *, ablage=None, clock=time.monotonic):
        """``registry`` ist die Mood-Bibliothek, ``state`` der Renderer-Zustand.

        ``ablage`` ist die Datei der eigenen Ausdrücke (DESIGN 3.3b). Fehlt
        sie, kann der Agent nichts ablegen — er sagt das dann, statt still
        zu verlieren, was er gerade erfunden hat.
        """
        self.moods = registry
        self.state = state
        self.ablage = ablage
        #: Standzeit eines Fillers ohne eigene Laenge. Ein Feld der Instanz,
        #: nicht der Konstante: der Dienst setzt sie bei jedem Takt aus der
        #: Ablage (03.12.2026), eine Aenderung wirkt also ohne Neustart.
        self.filler_sekunden: float = FILLER_SEKUNDEN
        self._last_state: str | None = None
        #: Ein Zustand, der waehrend eines laufenden Ausdrucks aquiess und
        #: nach dessen Ende nachgeholt wird. Ohne ihn ginge er verloren: der
        #: Dienst meldet "denkt" je Runde, nicht je Sekunde (am Pi 28.11.).
        self._wartender_zustand: str | None = None
        #: Was der Agent GERADE tut ("denkt", "arbeitet", ...). Ein Zustand ist
        #: eine Behauptung ueber die Gegenwart, kein Ausdruck auf Zeit: er gilt,
        #: bis er durch den naechsten ersetzt oder mit "wartet" zurueckgenommen
        #: wird. Alles andere (set_face, Filler, Ablauf) hat sich danach zu
        #: richten -- sonst zeigt das Gesicht nicht, was los ist (smilez,
        #: 28.11.2026: "das Versprechen der readme ist ein ehrliches Gesicht").
        self._zustand: str | None = None
        #: Der Ausdruck, den der **Agent** zuletzt bewusst gesetzt hat
        #: (DESIGN, Regel „Sprechgesicht" 6). `wartet` kehrt dorthin zurück,
        #: statt auf IDLE — sonst radiert jeder Turn das Gesicht aus.
        self._agent_mood: str = ""
        #: Läuft gerade ein **Idle-Filler** (Kaffee, Joint, Bong)?
        #: Er gehört dem Zufall, nicht dem Agenten: er setzt ``_agent_mood``
        #: nicht und sperrt keine Zustände (smilez, 25.11.2026: „system
        #: überschreibt filler"). Ohne dieses Kennzeichen blieb `JOINT` am
        #: Gerät stehen, als `denkt` hereinkam — gemessen am 25.11.
        self._filler: bool = False
        #: Bis wann der Agentenausdruck steht: ``None`` = bis zur Ablösung
        #: (niemand übernimmt ihn), eine Zahl = Zeitpunkt auf der Uhr.
        self._haelt_bis: float | None = None
        #: Einsetzbare Uhr — die Haltezeit wird ohne Warten geprüft.
        self._uhr = clock

    # --- eigene Ausdrücke -----------------------------------------------

    #: Letzte protokollierte Signatur (`_protokoll`, 21.12.2026)
    _letzte_signatur: str = ""

    def _protokoll(self, quelle: str) -> None:
        """Eine Zeile ins Journal -- nur wenn sich die Signatur aendert.

        Die verstreuten ``log.debug``-Zeilen in diesem Modul sieht niemand
        (DEBUG ist im Dienst aus; gemessen 21.12.: 0 face-Zeilen in 24 h
        Journal). Diese Zeile steht auf INFO und nennt in einem Satz, was
        jetzt gilt und wer es entschieden hat (Noisy-Recon: „Entscheidungs-
        protokoll nur bei Wechsel"). Kein Takt, kein Faden.
        """
        sig = signatur(self._zustand, self.state.mood_name, quelle)
        if sig == self._letzte_signatur:
            return
        self._letzte_signatur = sig
        log.info("Gesicht: Entscheidung %s", sig)

    def anlegen(self, name: str, *, von: str = "", felder: dict | None = None):
        """Einen Ausdruck erfinden und behalten (DESIGN 3.3b)."""
        if self.ablage is None:
            raise AblageFehler("Keine Ablage für eigene Ausdrücke gesetzt — "
                              "es wird nichts gespeichert.")
        return moodablage.anlegen(self.moods, self.ablage, name,
                                  von=von, felder=felder)

    def entfernen(self, name: str) -> str:
        """Einen selbst angelegten Ausdruck löschen. Eingebaute nie."""
        if self.ablage is None:
            raise AblageFehler("Keine Ablage für eigene Ausdrücke gesetzt.")
        return moodablage.entfernen(self.moods, self.ablage, name)

    # --- Idle-Filler (Zufall, nicht der Agent) -----------------------------

    def set_filler(self, name: str, *, dauer: float | None = None) -> dict:
        """Einen Filler zeigen: einmal ganz, dann zurück auf `IDLE`.

        Unterschied zu ``set_by_name`` (und der Grund, warum es das gibt):

        * Er wird **nicht** zum Agentengesicht — im Idle steht `IDLE`,
          nicht der Zufall (smilez, 25.11.2026: „bei idle muss idle mood
          sein, bis auf nach einer random Ruhezeit … Filler").
        * Er **sperrt keine Zustände**: kommt `denkt` oder `spricht`
          herein, bricht der Filler ab (W1 A). Vorher blieb `JOINT` 13 s
          lang stehen, obwohl der Agent längst dachte — am 25.11. gemessen.
        """
        if self.zustand_aktiv:
            # Zufall hat gegen die Gegenwart nichts zu bestellen.
            log.debug("Filler %r uebersprungen: Zustand %r laeuft", name, self._zustand)
            return {}
        mood = self._resolve(name)
        vorher = self.state.mood
        sekunden = self._dauer_von(mood, dauer, agent=False)
        if sekunden <= 0:
            sekunden = self.filler_sekunden
        self.state.set_mood(mood, hard=False)
        self._filler = True
        self._protokoll("filler")
        self._last_state = ""
        self._haelt_bis = self._uhr() + sekunden
        self.state.mood_bis = self._uhr() + sekunden
        self.state.mood_zurueck = vorher
        self.state.mood_ablauf = self._filler_ablauf
        return mood

    def _filler_ablauf(self, zurueck: dict | None = None) -> None:
        """Der Filler ist durch: zurück auf das Ruhegesicht (`IDLE`).

        ``zurueck`` wird absichtlich nicht benutzt: nach einem Filler gehört
        das Gesicht dem Zustand, nicht dem vorherigen Ausdruck. Sonst bliebe
        ein zufällig gesetzter Ausdruck als Ruhegesicht stehen — genau der
        Befund vom 25.11.
        """
        zustand_zeigt = self._zustand_zeigt()
        self._filler = False
        self._haelt_bis = 0.0
        if not zustand_zeigt:
            self._last_state = ""
        self.state.mood_bis = None
        self.state.mood_ablauf = None
        self.state.mood_zurueck = None
        # Derselbe Grund wie in `_ablauf`: ein endender Filler darf einen
        # laufenden Zustand nicht ueberholen (am Pi 28.11. gesehen).
        ruhe = self._ruhemood()
        if ruhe is not None and not zustand_zeigt:
            self.state.set_mood(ruhe)
        self._protokoll("filler-ablauf")

    def _filler_beenden(self) -> None:
        """Einen laufenden Filler abbrechen (ein Zustand kommt herein)."""
        if not self._filler:
            return
        log.debug("Filler abgebrochen: ein Zustand kommt herein")
        self._filler = False
        self._haelt_bis = 0.0
        self._last_state = ""
        self.state.mood_bis = None
        self.state.mood_ablauf = None
        self.state.mood_zurueck = None

    # --- vom Agenten ------------------------------------------------------

    def set_by_name(self, name: str, *, hard: bool = False,
                    dauer: float | None = None) -> dict:
        """Einen Ausdruck setzen. ``A+B`` mischt, ``A+B:0.3`` gewichtet.

        ``dauer`` (Sekunden) entscheidet, wie lange er steht — smilez,
        15.11.2026: *„muss das mood (bei Animationen mit festem Ablauf) oder
        das llm entscheiden (bis Ablösung, oder x Sekunden/Minuten)"*.

        **Gebremst seit 09.12.2026** (smilez: *„Er darf eigene ausdruecke nur
        max 10 bis 60 Sekunden anzeigen, dann greift wieder das System"*):
        Ohne Angabe steht er ``AGENT_STAND_S`` (30 s), nie laenger als
        ``AGENT_MAX_S`` (60 s) und nie kuerzer als ``AGENT_MIN_S`` (10 s).
        ``0`` heisst **nicht mehr** bis zur Ablösung -- damit liess ein
        Modell das Gesicht stehen, bis jemand anderes es ueberschrieb, und
        der Zustand des Systems war ausser Kraft.

        Waehrend ein Zustand laeuft, ueberdeckt der Ausdruck ihn **begrenzt**;
        passt er zum Zustand (WORK bei ``arbeitet``), gilt die kurze Frist --
        er sagt dann nichts Neues.
        """
        mood = self._resolve(name)
        vorher = self.state.mood
        eigenname = str(mood.get("name") or "")
        kurz = False
        # Welche Zustaende darf ein Agentenausdruck ueberdecken? Nicht alle:
        # * `spricht` haengt am Mund (Regel Sprechgesicht) -- ein fremdes
        #   Gesicht dazu waere falsch.
        # * Die harten Zustaende (verwirrt, fehler, speicher, heiss) sind
        #   Alarme, keine Stimmung; sie gehoeren dem System.
        ueberdeckbar = (self.zustand_aktiv
                        and self._zustand not in HARD_STATES
                        and self._zustand != "spricht")
        if ueberdeckbar:
            # Waehrend der Agent denkt oder arbeitet, ist der Zustand die
            # Wahrheit ueber die Gegenwart. Trotzdem soll sein Ausdruck zu
            # sehen sein (smilez, 09.12.2026) -- aber **begrenzt**: er
            # ueberdeckt den Zustand fuer AGENT_STAND_S, dann gilt wieder der
            # Zustand (siehe _ablauf: nach dem Ablauf setzt der naechste Takt
            # den Zustand).
            zeigt = str(self.state.mood_name or "").upper()
            passend = eigenname in self._zustandskandidaten(self._zustand or "")
            self._agent_mood = eigenname
            if eigenname == zeigt:
                # Genau dieses Bild steht schon -- ein zweites Setzen waere
                # ein Wechsel auf dasselbe Bild.
                log.debug("Zustand %r laeuft, Ausdruck %r steht schon",
                          self._zustand, eigenname)
                return mood
            if passend:
                # Er behauptet dasselbe wie der Zustand -- sichtbar machen,
                # aber kurz: er sagt nichts Neues.
                kurz = True
                log.debug("Zustand %r laeuft, Ausdruck %r passt -- kurz",
                          self._zustand, eigenname)
            else:
                kurz = False
                log.debug("Zustand %r laeuft -- Ausdruck %r ueberdeckt ihn",
                          self._zustand, eigenname)
        self.state.set_mood(mood, hard=hard)
        self._protokoll("agent")
        # Der Agent hat hier bewusst gewählt — das ist der Ausdruck, zu dem
        # `wartet` zurückkehrt (Regel „Sprechgesicht" 6).
        self._agent_mood = eigenname
        self._last_state = ""
        # … und er bleibt stehen, sonst sieht niemand das Ergebnis des
        # Werkzeugaufrufs. Wie lange, entscheidet `_dauer_von` -- begrenzt
        # zwischen AGENT_MIN_S und AGENT_MAX_S (smilez, 09.12.2026).
        sekunden = self._dauer_von(mood, dauer)
        if kurz:
            # Er sagt dasselbe wie der Zustand -- niemand muss ihn lange sehen.
            sekunden = min(sekunden, AGENT_MIN_S)
        if sekunden <= 0:
            self._haelt_bis = None                 # bis zur Ablösung
            self.state.mood_bis = None
            self.state.mood_zurueck = None
            self.state.mood_ablauf = None
            return mood
        self._haelt_bis = self._uhr() + sekunden
        self.state.mood_bis = self._uhr() + sekunden
        self.state.mood_zurueck = vorher
        # Der Renderer ruft das nach Ablauf auf — er läuft ohnehin im Takt,
        # ein zweiter Faden wäre teurer als der Nutzen.
        self.state.mood_ablauf = self._ablauf
        return mood

    def _dauer_von(self, mood: dict, dauer: float | None,
                   *, agent: bool = True) -> float:
        """Die Standzeit in Sekunden: Modell → Ausdruck → Untergrenze.

        **Ein Ausdruck mit eigener Länge läuft ganz** (smilez, 15.11.2026:
        *„bong friert mitten in der mood Animation ein, das muss ganz laufen,
        von Anfang bis Ende"*). Am Pi gesehen: das Modell rief
        ``set_face BONG dauer=4``, die Zug-Animation dauert aber
        ``TOKE_PERIOD`` = 13 s — nach 4 s wurde mitten im Zug zurückgenommen.
        Deshalb gilt für einen Ausdruck mit ``dauer_s``:

        - ``dauer`` **verlängert** (größerer Wert), kürzt aber nie.
        - ``dauer`` 0/leer heißt bei einem endlichen Ausdruck **einmal ganz**,
          nicht „endlos": ein Zug ist eine Handlung mit Anfang und Ende, kein
          Dauerzustand. Endlose Ausdrücke (etwa ``ROCK``) haben keine
          ``dauer_s`` und bleiben bis zur Ablösung.
        """
        eigene = 0.0
        try:
            eigene = max(0.0, float(mood.get("dauer_s") or 0))
        except (TypeError, ValueError):
            eigene = 0.0
        if not agent:
            # Der Idle-Filler geht seine eigenen Wege (``filler_sekunden``):
            # er gehoert dem Zufall, nicht dem Agenten, und wird von der
            # Einstellung im Reiter gesteuert -- die Grenzen unten wuerden
            # sie ausser Kraft setzen.
            if dauer is None:
                return eigene
            try:
                wert = max(0.0, float(dauer))
            except (TypeError, ValueError):
                wert = 0.0
            return max(wert, eigene) if eigene > 0 else wert
        # Ohne Angabe gilt die Turn-Standzeit, nicht mehr "bis zur Ablösung"
        # (smilez, 09.12.2026). `0` heisst ebenfalls **nicht** endlos: ein
        # Ausdruck, der nie zurueckgenommen wird, laesst das Gesicht stehen,
        # bis jemand anderes es ueberschreibt -- dann ist der Zustand des
        # Systems ausser Kraft.
        try:
            wert = AGENT_STAND_S if dauer is None else max(0.0, float(dauer))
        except (TypeError, ValueError):
            wert = AGENT_STAND_S
        if eigene > 0:
            # Ein Ausdruck mit eigener Laenge laeuft **ganz** (smilez,
            # 15.11.2026: ein Zug ist eine Handlung mit Anfang und Ende).
            # Ein Modell, das 4 s fuer einen 13-s-Zug nennt, kuerzt ihn nicht.
            # Ohne Angabe gilt die Laenge des Ausdrucks -- nicht die
            # Turn-Standzeit (sonst zoege ein 3-s-Ausdruck 30 s).
            basis = eigene if (dauer is None or wert <= 0) else max(wert, eigene)
            return min(AGENT_MAX_S, basis)
        if dauer is not None and wert > 0:
            # Eine ausdrueckliche Angabe gilt -- nach oben gedeckelt, aber
            # nicht angehoben: wer 9 s sagt, bekommt 9 s (er hat sich etwas
            # dabei gedacht), wer 300 s sagt, bekommt 60.
            return min(AGENT_MAX_S, max(HALT_S, wert))
        # Ohne Angabe (oder 0): die Turn-Standzeit. Kuerzer als AGENT_MIN_S
        # sieht niemand, laenger als AGENT_MAX_S gehoert es dem System.
        return AGENT_STAND_S

    def _zustand_zeigt(self) -> bool:
        """Zeigt das Gesicht gerade einen Zustand (und nicht das Ruhegesicht)?

        Gebraucht, wenn ein Ausdruck mit Dauer ablaeuft: Der Ablauf gehoert
        dem Ausdruck, nicht dem Zustand. Am Pi gemessen (28.11.2026): der
        Agent dachte (THINKING), waehrend ein frueherer Ausdruck ablief --
        danach stand IDLE auf dem Panel, bis zur naechsten Runde. Die
        Reihenfolge war falsch: der Ablauf ueberholte den Zustand.
        """
        return self.zustand_aktiv

    def _ablauf(self, zurueck: dict | None = None) -> None:
        """Ein Ausdruck mit fester Dauer ist vorbei (gerufen vom Renderer).

        ``zurueck`` ist der Ausdruck, der vor dem gesetzten galt — der
        Renderer übergibt ihn, damit das Zurücknehmen nicht davon abhängt,
        in welcher Reihenfolge die Felder geräumt werden.

        Seit 15.11.2026 ist der Ablauf **kein Löschen der Wahl** (smilez, am
        Pi gesehen: das Modell sagte „das Gesicht bleibt WORK", auf dem
        Display stand `IDLE`). Vorher setzte diese Stelle `_agent_mood = ""`;
        damit fand `wartet` kein Agentengesicht mehr und fiel auf `IDLE`
        zurück, obwohl der vorherige Ausdruck weiter in der Bibliothek stand.
        Jetzt wird der vorherige zum Agentengesicht: `IDLE` bleibt genau der
        Fall „der Agent hat noch nichts gewählt".
        """
        if zurueck is None:
            zurueck = self.state.mood_zurueck
        name = str((zurueck or {}).get("name") or "").strip()
        # Kein Tätigkeitsausdruck als stehendes Gesicht (15.11.2026, zweiter
        # Fund am Pi): set_face WORK -> set_face BONG 13 s -> nach dem Zug
        # stand wieder WORK, und niemand meldete je wieder ``wartet``. Das
        # Display behauptete stundenlang Arbeit, die nicht lief. Der
        # vorherige Ausdruck darf zurückkommen, wenn er eine Stimmung ist;
        # behauptet er eine Tätigkeit, gehört das Gesicht dem Ruhezustand.
        if name and self.moods.find(name) and name not in STATE_ANSPRUCH:
            self._agent_mood = name
            zurueck_mood = zurueck
        else:
            self._agent_mood = ""
            zurueck_mood = self._ruhemood()
        zustand_zeigt = self._zustand_zeigt()
        nachholen = self._wartender_zustand
        self._wartender_zustand = None
        self._haelt_bis = 0.0
        if not zustand_zeigt:
            self._last_state = ""
        self.state.mood_bis = None
        self.state.mood_ablauf = None
        self.state.mood_zurueck = None
        # Reihenfolge: erst der Zustand, der waehrend des Ausdrucks warten
        # musste; dann ein laufender Zustand (der gewinnt ohnehin); zuletzt
        # das Ruhegesicht.
        if nachholen:
            self._last_state = ""
            self.show_state(nachholen)
            return
        if zustand_zeigt:
            # Der Zustand laeuft weiter: ihn SOFORT wieder zeigen, nicht erst
            # beim naechsten Takt. Sonst bleibt das abgelaufene Gesicht
            # stehen, obwohl seine Frist vorbei ist (09.12.2026, im Test
            # aufgefallen: "nach seiner Dauer kommt der Zustand zurueck"
            # blieb auf dem alten Ausdruck).
            self.show_state(str(self._zustand or ""))
            return
        if zurueck_mood is not None:
            self.state.set_mood(zurueck_mood)
        self._protokoll("ablauf")

    def _ruhemood(self) -> dict | None:
        """Der Ausdruck des Ruhezustands (``IDLE``), oder ``None``."""
        for candidate in self._zustandskandidaten("wartet"):
            mood = self.moods.find(candidate)
            if mood is not None:
                return self.moods.get(candidate)
        return None

    def _zustandskandidaten(self, what: str) -> tuple[str, ...]:
        """Die Namen, die einen Zustand zeigen duerfen -- in der Reihenfolge.

        Zuerst ein **selbst gebauter** Ausdruck, der wie der Zustand heisst
        (Entscheidung smilez, 02.01.2027: „Name = Zustand" -- `DENKT` fuer
        `denkt`), dann die eingebaute Tabelle `STATE_MOODS`. Ein eingebauter
        Name ist nie „eigen" (`protected`), ein Zustand verliert seinen
        eingebauten Kandidaten also nicht.
        """
        namen: list[str] = []
        eigen = (what or "").upper()
        if eigen:
            e = self.moods.find(eigen)
            if e is not None and not e.protected:
                namen.append(eigen)
        namen.extend(STATE_MOODS.get(what, ()))
        return tuple(namen)

    def _resolve(self, name: str) -> dict:
        text = str(name).strip()
        if not text:
            raise KeyError("leerer Name")

        if "+" in text:
            spec, _, weight = text.partition(":")
            a_name, _, b_name = spec.partition("+")
            try:
                t = float(weight) if weight.strip() else 0.5
            except ValueError:
                t = 0.5
            a = self._one(a_name)
            b = self._one(b_name)
            return blend.mix(a, b, t, name=text.upper())

        return self._one(text)

    def _one(self, name: str) -> dict:
        key = name.strip().upper()
        if not key:
            raise KeyError("leerer Name")
        found = self.moods.find(key)
        if found is None:
            raise KeyError(
                f"{key!r} — die ganze Liste gibt das Werkzeug 'moods' "
                f"({len(self.moods)} Ausdrücke, z. B. "
                f"{', '.join(sorted(self.moods.names())[:6])} …)"
            )
        return self.moods.get(key)

    # --- vom Zustand ------------------------------------------------------

    def show_state(self, what: str) -> None:
        """Den Agentzustand anzeigen, wenn ein passender Ausdruck da ist.

        Kein Fehler, wenn nicht: Das Gesicht ist Beiwerk des Zustands,
        nicht umgekehrt.

        ``wartet`` ist die Ausnahme (Regel „Sprechgesicht" 6): Der Ruhezustand
        ist das **Agentengesicht**, nicht IDLE. Sonst wäre jedes `set_face`
        am Turn-Ende vergessen — genau das war am Display zu sehen.
        """
        # Kein Merker-Vergleich mehr: das Gesicht prueft, was WIRKLICH auf dem
        # Panel steht, und setzt nach, wenn es nicht stimmt. Ein Merker kann
        # veralten, das Panel nicht.
        self._zustand = None if what == "wartet" else what
        if what != "wartet":
            # Ein Zustand hat Vorrang vor dem Zufall (smilez, 25.11.2026:
            # „system überschreibt filler"). Der Filler wird abgebrochen,
            # bevor der Zustandsausdruck gesetzt wird — sonst hinge seine
            # geplante Rückkehr über dem Zustand.
            self._filler_beenden()
        if what in HARD_STATES or what in SPRECH_ZUSTAENDE:
            # Ein Schreck ist ein Reflex und bricht die Haltezeit -- und das
            # Sprechen haengt am Mund (Regel Sprechgesicht): ein fremdes
            # Gesicht dazu waere falsch. Beide gehoeren dem System, nicht dem
            # Wunsch des Agenten (smilez, 09.12.2026: ueberdeckbar sind
            # denken/arbeiten, nicht die Sprache).
            self._haelt_bis = 0.0
        elif what != "wartet" and self._haelt():
            # Der Agent hat gerade ein Gesicht gesetzt: Es bleibt stehen,
            # statt im nächsten Zustand zu verschwinden. ``_last_state``
            # wird absichtlich NICHT gesetzt — derselbe Zustand darf es
            # nach Ablauf der Frist erneut versuchen. ``wartet`` ist
            # ausgenommen: Es zeigt ohnehin den Agentenausdruck, und ein
            # inzwischen gelöschter muss auf IDLE zurückfallen können.
            rest = ("bis zur Ablösung" if self._haelt_bis is None
                    else f"{self._haelt_bis - self._uhr():.1f} s")
            log.debug("Zustand %r wartet: Ausdruck %r hält noch (%s)",
                      what, self._agent_mood, rest)
            self._wartender_zustand = what
            return
        self._last_state = what

        if what == "wartet" and self._ruhegesicht():
            self._protokoll("zustand")
            return

        for candidate in self._zustandskandidaten(what):
            mood = self.moods.find(candidate)
            if mood is not None:
                if (self.state.mood is not None
                        and self.state.mood_name == candidate
                        and not self._haelt()):
                    self._protokoll("zustand")
                    return                      # steht schon — nichts zu tun
                self.state.set_mood(self.moods.get(candidate),
                                    hard=(what in HARD_STATES))
                self._protokoll("zustand")
                return
        log.debug("Kein Ausdruck für Zustand %r", what)
        self._protokoll("zustand")

    @property
    def zustand_aktiv(self) -> bool:
        """Laeuft gerade ein Zustand? (Fuer alle Setzer ausser `show_state`.)"""
        return bool(self._zustand) and self._zustand != "wartet"

    @property
    def laeuft(self) -> bool:
        """Laeuft gerade ein endlicher Ausdruck, der Zustände sperrt?

        Fuer aussen (Dienst, Ambiente): Wer etwas zeigen will, muss wissen,
        ob es gerade blockiert (DESIGN, Regel „Sprechgesicht" Punkt 9).
        """
        return self._haelt()

    def _haelt(self) -> bool:
        """Steht ein gesetzter Ausdruck und **blockiert** er andere Zustände?

        Seit 15.11.2026 (smilez) gilt die Trennung nach Länge:

        - **Endlicher Ausdruck** (``dauer`` am Aufruf oder ``dauer_s`` am
          Ausdruck): Er läuft ganz und blockiert jeden Zustandswechsel bis zu
          seinem Ende. Nur ein Reflex (``verwirrt``, ``fehler``) bricht ihn.
          Grund: *„bong friert mitten in der mood Animation ein, das muss
          ganz laufen, von Anfang bis Ende"*.
        - **Endloser Ausdruck** (keine Dauer, etwa ``ROCK``): *„moods wie
          Rock ohne feste länge weil endlos Loop brauchen keine harte
          Laufzeit"* — er ist das **stehende Gesicht** und wird von
          Zuständen ohne Sperre abgelöst; nach dem Zustand kommt er zurück.

        ``_haelt_bis is None`` heißt also nicht mehr „für immer sperren",
        sondern „kein Lauf, keine Sperre".
        """
        if not self._agent_mood:
            return False
        if self._filler:
            # Ein Filler sperrt nichts — er ist Beiwerk des Idle.
            return False
        if self._haelt_bis is None:
            return False
        return self._uhr() < self._haelt_bis

    def _ruhegesicht(self) -> bool:
        """Das vom Agenten gewählte Gesicht zeigen, wenn es noch existiert.

        **Kein Tätigkeitsausdruck** (siehe ``STATE_ANSPRUCH``): „WORK" in der
        Ruhe wäre eine Lüge über den Zustand. Der Merker wird dabei geräumt,
        damit die Ruhe nicht bei jedem Aufruf neu prüft.

        Rückgabe False, wenn es keines gibt — dann zeigt der Zustand wie
        bisher `IDLE`.
        """
        name = self._agent_mood.strip().upper()
        if not name or self.moods.find(name) is None:
            return False
        if name in STATE_ANSPRUCH or name in ZUSTAND_NAMEN:
            # Der Ausdruck behauptet Arbeit, Zuhören, Denken oder Sprechen.
            # Steht der Agent still, gehört das Gesicht dem Zustand.
            log.debug("Ruhe: Ausdruck %r behauptet einen Zustand — "
                      "zurück auf das Ruhegesicht", name)
            self._agent_mood = ""
            return False
        self.state.set_mood(self.moods.get(name), hard=False)
        return True
