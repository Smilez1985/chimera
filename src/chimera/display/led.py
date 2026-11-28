"""Die RGB-LED -- was sie zeigt, entscheidet derselbe Verwalter wie bei der
Statuszeile (DESIGN Regel 7c), und die Zeit bekommt sie gesagt (Regel 7d).

Quellen, Prioritäten, Abstände: wie bei :mod:`chimera.display.statusline`,
nur dass der Inhalt eine Farbe ist und die Darstellung ein **Muster** --
eine reine Funktion ``f(t_ms, farbe) -> farbe`` ohne eigene Uhr.

Die LED hängt am Panel (``panel.led(r, g, b)``), nicht an einem eigenen
Treiber: Auf der Whisplay teilen sich LCD, LED und Taste den GPIO-Satz,
und ein Panel ohne LED (``NullPanel``, E-Paper) nimmt den Aufruf still
entgegen. Deshalb ruft der Renderer ``LedVerwalter.anwenden(panel, jetzt)``
im selben Takt, in dem er zeichnet -- nicht öfter: Die LED-Treiber sind
Software-PWM mit 100 Hz, 15 Farbwechsel je Sekunde reichen.

Grundzustand ohne Meldung: die **Glow-Farbe des Gesichts** (Quelle
``mood``), gedimmt -- die LED sitzt neben dem Panel und soll dessen
Stimmung tragen, nicht mit ihr konkurrieren.
"""

from __future__ import annotations

import math
from typing import Callable

from ..arbiter import Arbiter, Slot

__all__ = ["QUELLEN", "REIHENFOLGE", "MUSTER", "LedVerwalter", "Farbe"]

Farbe = tuple[int, int, int]

# --- Quellenkatalog ---------------------------------------------------------
#
# Abstände ≥ 10 (Regel 7c), geführt in Zehnern: so bleibt zwischen zwei
# benachbarten Quellen Platz für eine neue, ohne den ganzen Katalog zu
# verschieben (am 28.11. gelernt, als "speicher" zwischen 90 und 100 sollte). Dieselben Namen wie in der Statuszeile, wo
# dieselbe Sache gemeint ist: Wer ``hitze`` auf die Zeile legt, legt es
# auch auf die LED -- ein Katalog, zwei Darstellungen.
QUELLEN: dict[str, int] = {
    "kernel_panik":  1300,  # Kernel Panic: rot, Namen morse
    "halt_and_catch_fire": 1200,  # Halt and Catch Fire: rot, Namen morse
    "oom":           1100,  # OOM-Killer hat getoetet: rot, Namen morse
    "abschaltung":   1000,  # geordnetes Herunterfahren: rot, fest
    "speicher":       950,  # Arbeitsspeicher knapp: rot, pulsierend (DESIGN, "Speicherwacht")
    "hitze":          900,  # Temperaturwarnung: orange, pulsierend
    "anbieter_weg":   800,  # Sprachmodell nicht erreichbar: orange, blinkend
    "spricht":        700,  # Sprachausgabe läuft: Glow, atmend (Pegel kommt später)
    "hoert":          600,  # Mikrofon offen / Wake-Word: blau, fest (DESIGN `docs/DESIGN.md`, Abschnitt „Umgebungshören im Ruhezustand")
    "taste":          500,  # Tastendruck quittiert: weiß, schnell blinkend
    "agentenstatus":  400,  # denkt: Glow, pulsierend
    "akku":           300,  # Akku unter Schwelle: gelb, langsam blinkend
    "installer":      200,  # Installer-Lauf beendet: Farbe und Muster je Ausgang
    "mood":           100,  # Grundzustand: Glow des Gesichts, gedimmt
}

REIHENFOLGE: tuple[str, ...] = tuple(sorted(QUELLEN, key=lambda q: (-QUELLEN[q], q)))

# --- Muster: reine Funktionen f(t_ms, farbe) -> farbe (Regel 7d) --------------

def _skaliere(farbe: Farbe, faktor: float) -> Farbe:
    f = max(0.0, min(1.0, faktor))
    return (int(round(farbe[0] * f)), int(round(farbe[1] * f)), int(round(farbe[2] * f)))

def fest(t_ms: int, farbe: Farbe) -> Farbe:
    return farbe

def gedimmt(t_ms: int, farbe: Farbe) -> Farbe:
    return _skaliere(farbe, 0.35)

def puls(t_ms: int, farbe: Farbe, *, periode_ms: int = 1600, min_f: float = 0.15) -> Farbe:
    """Weiches Auf und Ab, nie ganz aus."""
    phase = (t_ms % periode_ms) / periode_ms
    f = min_f + (1.0 - min_f) * (0.5 - 0.5 * math.cos(2 * math.pi * phase))
    return _skaliere(farbe, f)

def blink(t_ms: int, farbe: Farbe, *, periode_ms: int = 800) -> Farbe:
    return farbe if (t_ms % periode_ms) < periode_ms // 2 else (0, 0, 0)

def blink_langsam(t_ms: int, farbe: Farbe) -> Farbe:
    return blink(t_ms, farbe, periode_ms=2400)

def blink_schnell(t_ms: int, farbe: Farbe) -> Farbe:
    """Quittung: 120 ms an, 120 ms dunkel.

    Der Kontrast liegt im Wechsel hell/dunkel, nicht in der Farbe. Ein
    fester Weisston hob sich am Geraet nicht vom blauen Grundglow ab --
    smilez sah beim Tastendruck nur "heller, bleibt blau" (11.10.2026).
    """
    return blink(t_ms, farbe, periode_ms=240)

def atmen(t_ms: int, farbe: Farbe) -> Farbe:
    return puls(t_ms, farbe, periode_ms=2400, min_f=0.3)

def sos(t_ms: int, farbe: Farbe) -> Farbe:
    """Notzeichen: kurz-kurz-kurz, lang-lang-lang, kurz-kurz-kurz.

    Eigener Code statt schnellem Blinken: Ein Fehler soll am Gerät erkennbar
    sein, ohne dass jemand die Farbe im Kopf mit einer Bedeutung belegt
    (Vorgabe smilez, 3.11.: jeder Ausgang seine eigene Farbe **und** sein
    eigenes Muster). Zyklus 6,3 s -- ein Durchgang, dann Pause.
    """
    t = t_ms % 6300
    # (an, pause) in ms, wie im Installer: 200/200, 600/200.
    for an, pause in ((200, 200),) * 3 + ((600, 200),) * 3 + ((200, 200),) * 3:
        if t < an:
            return farbe
        t -= an + pause
        if t < 0:
            return (0, 0, 0)
    return (0, 0, 0)

#: Morse-Tafel (A-Z, 0-9). smilez, 26.11.2026: *„auch sos und das
#: Morsealphabet"*. Die Tafel steht hier und nicht in einem zweiten Modul --
#: `sos` war bisher von Hand ausgeschrieben, jetzt ist es ein Morsezeichen
#: wie jedes andere.
MORSE: dict[str, str] = {
    "A": ".-", "B": "-...", "C": "-.-.", "D": "-..", "E": ".", "F": "..-.",
    "G": "--.", "H": "....", "I": "..", "J": ".---", "K": "-.-", "L": ".-..",
    "M": "--", "N": "-.", "O": "---", "P": ".--.", "Q": "--.-", "R": ".-.",
    "S": "...", "T": "-", "U": "..-", "V": "...-", "W": ".--", "X": "-..-",
    "Y": "-.--", "Z": "--..",
    "0": "-----", "1": ".----", "2": "..---", "3": "...--", "4": "....-",
    "5": ".....", "6": "-....", "7": "--...", "8": "---..", "9": "----.",
}

#: Eine Morse-Einheit in Millisekunden (Punkt). Strich = 3, Pause im Zeichen
#: = 1, zwischen Zeichen = 3, zwischen Wörtern = 7.
MORSE_EINHEIT_MS = 200


def morse_schritte(text: str, *, einheit_ms: int = MORSE_EINHEIT_MS):
    """Morsezeichen als Folge ``(an_ms, aus_ms)``. Unbekanntes wirft KeyError.

    Ein Zeichen, das nicht in der Tafel steht, ist ein **Fehler** und kein
    Grund, es zu verschlucken — sonst sähe ein Tippfehler wie ein anderes
    Signal aus. Die Wortpause (7 Einheiten) gilt nur **zwischen** Wörtern.
    """
    schritte: list[tuple[int, int]] = []
    # Unterstrich trennt Woerter, nicht Buchstaben (Namen wie
    # "kernel_panik"): sonst waere er ein unbekanntes Zeichen.
    woerter = str(text).upper().replace("_", " ").split()
    for wi, wort in enumerate(woerter):
        for bu in wort:
            if bu not in MORSE:
                raise KeyError(f"kein Morsezeichen für {bu!r}")
            zeichen = MORSE[bu]
            for j, punkt in enumerate(zeichen):
                an = einheit_ms if punkt == "." else 3 * einheit_ms
                aus = einheit_ms if j + 1 < len(zeichen) else 3 * einheit_ms
                schritte.append((an, aus))
        if schritte and wi + 1 < len(woerter):
            an, _ = schritte[-1]
            schritte[-1] = (an, 7 * einheit_ms)
    return tuple(schritte)


def morse_name(name: str, *, einheit_ms: int = MORSE_EINHEIT_MS):
    """Den **Namen** eines Zustands in Morse auf die LED bringen.

    smilez, 26.11.2026: *„der Code soll den Namen des Fehlers, zB oom oder
    Kernel Error, in morse auf der Led ausgeben, dazu muss er den Namen des
    moods nehmen und die Buchstaben einzeln in Aufrufe übersetzen … nicht
    hard Codes"*.

    Deshalb wird hier **kein** Muster je Zustand eingetragen: der Name selbst
    wird buchstabenweise übersetzt (``OOM`` → ``--- --- --``). Ein neuer
    Zustand braucht damit keine Zeile Code — er braucht nur einen Namen.
    Zeichen, die die Tafel nicht kennt (Satzzeichen), werden **übergangen**;
    bleibt nichts übrig, ist das ein Fehler mit Namen.
    """
    roh = str(name or "").strip().upper()
    # Den Unterstrich behandelt morse_schritte (eine Stelle) — hier nicht
    # noch einmal, sonst haette die Zusage zwei Waechter und eine Mutation
    # an einem von beiden bliebe gruen (am 26.11. genau so passiert).
    buchstaben = "".join(b for b in roh if b in MORSE or b == " ")
    if not buchstaben.strip():
        raise KeyError(f"{name!r} enthält kein Morsezeichen")
    return morse(buchstaben, einheit_ms=einheit_ms)


def muster(name: str, *, einheit_ms: int = MORSE_EINHEIT_MS):
    """Ein Muster zu einem Namen: bekannt aus ``MUSTER`` oder ``morse:<Name>``.

    ``muster("hitze")`` holt den vorhandenen Eintrag, ``muster("morse:OOM")``
    buchstabiert ``OOM``. Damit kann jede Quelle ihren Zustandsnamen
    anzeigen, ohne dass für jeden Zustand ein Muster eingetragen wird.
    """
    if name in MUSTER:
        return MUSTER[name]
    if str(name).startswith("morse:"):
        return morse_name(str(name)[len("morse:"):], einheit_ms=einheit_ms)
    raise KeyError(f"unbekanntes Muster {name!r}")


def morse(text: str, *, einheit_ms: int = MORSE_EINHEIT_MS) -> Callable[[int, Farbe], Farbe]:
    """Ein Muster aus einem Text bauen: ``morse("SOS")`` ist das Notzeichen."""
    schritte = morse_schritte(text, einheit_ms=einheit_ms)
    gesamt = sum(an + aus for an, aus in schritte) or 1

    def zeichnen(t_ms: int, farbe: Farbe) -> Farbe:
        t = int(t_ms) % gesamt
        for an, aus in schritte:
            if t < an:
                return farbe
            t -= an
            if t < aus:
                return (0, 0, 0)
            t -= aus
        return (0, 0, 0)

    return zeichnen


MUSTER: dict[str, Callable[[int, Farbe], Farbe]] = {
    "fest": fest,
    "gedimmt": gedimmt,
    "puls": puls,
    "blink": blink,
    "blink_langsam": blink_langsam,
    "blink_schnell": blink_schnell,
    "atmen": atmen,
    # `sos` bleibt **unveraendert** (eigene Funktion mit 1,5 s Nachlauf, der
    # Installer und tests/test_led.py haengen daran). Das Morsezeichen steht
    # daneben als eigener Name -- gleiche Folge, anderer Takt am Ende.
    "sos": sos,
    "morse_sos": morse("SOS"),
    "doppelblitz": morse("I"),
    "dreifachblitz": morse("S"),
    "lauflicht": morse("E E"),
}

# Darstellung je Quelle: (Farbe oder None = Glow des Gesichts, Muster).
DARSTELLUNG: dict[str, tuple[Farbe | None, str]] = {
    # Die drei kritischen Zustaende buchstabieren ihren NAMEN (smilez,
    # 26.11.2026) — kein Muster je Zustand, der Name ist das Muster.
    "kernel_panik": ((255, 0, 0), "morse:kernel_panik"),
    "halt_and_catch_fire": ((255, 40, 0), "morse:halt_and_catch_fire"),
    "oom":          ((255, 0, 0), "morse:OOM"),
    "abschaltung":  ((255, 0, 0), "fest"),
    "speicher":     ((255, 0, 0), "puls"),
    "hitze":        ((255, 120, 0), "puls"),
    "anbieter_weg": ((255, 120, 0), "blink"),
    "spricht":      (None, "atmen"),
    "hoert":        ((0, 90, 255), "fest"),
    "taste":        ((255, 255, 255), "blink_schnell"),
    "agentenstatus": (None, "puls"),
    "akku":         ((255, 200, 0), "blink_langsam"),
    # Der Installer meldet seinen Ausgang ueber den Sitzungs-Socket; Farbe
    # und Muster kommen aus ZUSTAENDE (unten) und ueberschreiben diese Vorgabe.
    "installer":    ((0, 210, 70), "fest"),
    "mood":         (None, "gedimmt"),
}


#: Ausgaenge eines Installer-Laufs -> (Farbe, Muster). Ein Ausgang, eine
#: Anzeige: „nichts zu tun" ist ein Erfolg und darf nicht wie ein Fehler
#: aussehen -- und nicht wie ein frisches Update (Vorgabe smilez, 3.11.).
INSTALLER_ZUSTAENDE: dict[str, tuple[Farbe, str]] = {
    "ok":       ((0, 210, 70), "fest"),            # eingerichtet, alles neu
    "nichts":   ((0, 210, 70), "blink_langsam"),   # geprueft, nichts zu tun
    "befund":   ((255, 180, 0), "fest"),           # geschafft, etwas fehlt
    "neustart": ((0, 120, 255), "blink"),          # eingerichtet, wirkt nach Start
    "fehler":   ((230, 30, 30), "sos"),            # abgebrochen
}

#: Alias: der Parameter von `LedVerwalter.melden` heisst ebenfalls `muster` und
#: verdeckt die Funktion gleichen Namens (TypeError am 26.11.).
_muster_aufloesen = muster


class LedVerwalter:
    """Hält die LED-Wünsche und setzt den Gewinner auf das Panel.

    Aufruf (im Renderer-Takt):

        led = LedVerwalter()
        led.melden("hoert", jetzt_ms=t, laufzeit_ms=None)
        led.anwenden(panel, jetzt_ms=t, glow=renderer.current_glow_color)
    """

    def __init__(self) -> None:
        self._arbiter = Arbiter(reihenfolge=REIHENFOLGE)
        beanstandungen = Arbiter.abstaende_pruefen(QUELLEN)
        if beanstandungen:
            raise ValueError("LED-Quellenkatalog verletzt die Abstandsregel:\n  "
                             + "\n  ".join(beanstandungen))
        self._letzte: Farbe | None = None
        self._letzte_quelle: str | None = None

    # --- Eintragen --------------------------------------------------------

    def melden(self, quelle: str, *, jetzt_ms: int, laufzeit_ms: int | None = None,
               farbe: Farbe | None = None, muster: str | None = None, erneuern=None) -> None:
        """Einen LED-Wunsch setzen. Verdrängt den vorherigen derselben Quelle.

        ``farbe``/``muster`` überschreiben die Vorgabe der Quelle -- sonst
        gilt :data:`DARSTELLUNG`. Unbekannte Quellen und Muster werden
        abgelehnt, nicht geraten.
        """
        if quelle not in QUELLEN:
            raise KeyError(f"unbekannte LED-Quelle: {quelle!r} -- bekannt: {', '.join(sorted(QUELLEN))}")
        vorgabe_farbe, vorgabe_muster = DARSTELLUNG[quelle]
        m = muster or vorgabe_muster
        # Ein Muster ist entweder ein Name aus MUSTER oder "morse:<Name>"
        # (smilez, 26.11.2026): dann buchstabiert die LED den Zustandsnamen.
        try:
            _muster_aufloesen(m)
        except KeyError:
            raise KeyError(
                f"unbekanntes LED-Muster: {m!r} -- bekannt: "
                f"{', '.join(sorted(MUSTER))} oder 'morse:<Name>'") from None
        self._arbiter.setzen(
            Slot(quelle=quelle, prioritaet=QUELLEN[quelle],
                 inhalt=farbe if farbe is not None else vorgabe_farbe,
                 muster=m, laufzeit_ms=laufzeit_ms, erneuern=erneuern),
            jetzt_ms)

    def zuruecknehmen(self, quelle: str) -> bool:
        return self._arbiter.loeschen(quelle)

    # --- Abfragen ---------------------------------------------------------

    def quelle(self, jetzt_ms: int) -> str | None:
        g = self._arbiter.gewinner(jetzt_ms)
        return None if g is None else g.quelle

    def farbe(self, jetzt_ms: int, *, glow: Farbe) -> Farbe:
        """Die Farbe, die jetzt leuchten soll -- ohne Nebenwirkung.

        Ohne Meldung gilt der Grundzustand ``mood`` (gedimmter Glow).
        ``None`` als Slot-Farbe heißt „Glow des Gesichts".
        """
        g = self._arbiter.gewinner(jetzt_ms)
        if g is None:
            return MUSTER["gedimmt"](jetzt_ms, glow)
        basis = g.inhalt if g.inhalt is not None else glow
        # **Ueber muster() aufloesen**, nicht ueber MUSTER.get: sonst faellt
        # "morse:OOM" still auf Dauerlicht zurueck. Am Pi gemessen (26.11.):
        # die LED blieb 30 Abfragen lang konstant rot, weil hier nur die
        # Tabelle gefragt wurde.
        try:
            zeichnen = _muster_aufloesen(g.muster)
        except KeyError:
            zeichnen = fest
        return zeichnen(jetzt_ms, tuple(basis))

    # --- Anwenden ---------------------------------------------------------

    def anwenden(self, panel, jetzt_ms: int, *, glow: Farbe) -> Farbe:
        """Gewinnerfarbe auf das Panel setzen -- nur bei Änderung.

        Ein ``led()``-Aufruf je Bild bei unveränderter Farbe wäre 15
        PWM-Umstellungen je Sekunde für nichts. Gibt die gesetzte (oder
        unverändert geltende) Farbe zurück, damit Tests sie prüfen können.
        """
        f = self.farbe(jetzt_ms, glow=glow)
        if f != self._letzte:
            try:
                panel.led(*f)
            except Exception:
                # Eine LED, die nicht geht, hält kein Bild auf (Regel 8a:
                # gemeldet wird es vom Panel beim Öffnen, nicht bei jedem Bild).
                pass
            self._letzte = f
        self._letzte_quelle = self.quelle(jetzt_ms)
        return f

    def aus(self, panel) -> None:
        """Beim Beenden: LED dunkel, Zustand vergessen."""
        try:
            panel.led(0, 0, 0)
        except Exception:
            pass
        self._letzte = None
