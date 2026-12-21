"""Eine Sitzung, mehrere Türen.

Der Agent hält seinen Verlauf in ``self.history`` — pro Instanz. Solange
es nur eine Bedienschnittstelle gibt, fällt das nicht auf. Sobald eine
zweite dazukommt (Telegram neben der Sprache), entscheidet sich hier, ob
das Gerät **ein** Gegenüber ist oder zwei.

`docs/DESIGN.md` Regel 5d verlangt das Erste: Wer morgens per Telegram
etwas bespricht und abends davorsteht und nachfragt, redet mit demselben
Gegenüber. Diese Datei setzt das um, statt es zu hoffen.

Der Aufbau:

* **Kanal** — beschreibt eine Tür: wie lang darf die Antwort sein, wird
  sie gelesen oder gehört. Kein eigener Zustand, nur Eigenschaften.
* **Sitzung** — besitzt **einen** Agenten und serialisiert den Zugriff.
  Jede Tür ruft dieselbe ``ask()``, der Verlauf ist gemeinsam.

Warum die Sperre: Der Agent ist nicht wiedereintrittsfähig. Zwei
gleichzeitige Läufe würden sich in ``history`` und im Schleifenwächter
gegenseitig überschreiben — ein Fehler, der sich erst unter Last zeigt
und dann nicht reproduzierbar ist. Deshalb wird nicht parallel gedacht,
sondern angestellt.
"""

from __future__ import annotations

import logging
import os
import re
import threading
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import TYPE_CHECKING, Callable

if TYPE_CHECKING:                      # nur fuer ty, kein Import zur Laufzeit
    from ..ablage import Ablage
    from .loop import Agent

log = logging.getLogger(__name__)

#: Ein Hinweis an das Modell, wie die Antwort ankommt. Kein Befehl an die
#: Technik — das Kürzen erledigt der Kanal selbst (siehe ``Channel.trim``),
#: weil ein Modell sich an Längenvorgaben nur ungefähr hält.
_STYLE = {
    "text": "Du antwortest im Chat. Absätze sind erlaubt, bleib trotzdem knapp.",
    "voice": ("Deine Antwort wird vorgelesen. Zwei bis drei Sätze, keine "
              "Aufzählungen, keine Sonderzeichen, keine Formatierung."),
}

@dataclass(frozen=True)
class Channel:
    """Eine Tür in die Sitzung.

    ``name``    — wie der Kanal im Protokoll und gegenüber dem Modell heißt.
    ``mode``    — ``"text"`` oder ``"voice"``; bestimmt den Stilhinweis.
    ``limit``   — harte Obergrenze in Zeichen, 0 heißt unbegrenzt.
    """

    name: str
    mode: str = "text"
    limit: int = 0

    def __post_init__(self) -> None:
        if not str(self.name).strip():
            raise ValueError("Ein Kanal braucht einen Namen")
        if self.mode not in _STYLE:
            raise ValueError(
                f"Unbekannte Betriebsart {self.mode!r} — bekannt: "
                + ", ".join(sorted(_STYLE))
            )
        if self.limit < 0:
            raise ValueError("Die Obergrenze kann nicht negativ sein")

    # --- was der Agent erfährt -------------------------------------------

    def hint(self) -> str:
        """Der Satz, der dem Modell den Kanal mitteilt."""
        return f"[Kanal: {self.name}] {_STYLE[self.mode]}"

    # --- was beim Nutzer ankommt -----------------------------------------

    def trim(self, text: str) -> str:
        """Auf die Obergrenze kürzen — an einer Satzgrenze, wenn möglich.

        Ein Modell hält sich an „zwei Sätze" nur ungefähr. Wer sich darauf
        verlässt, bekommt irgendwann eine vorgelesene Bildschirmseite.
        Deshalb wird hier gemessen, nicht gebeten.
        """
        text = (text or "").strip()
        if not self.limit or len(text) <= self.limit:
            return text

        cut = text[: self.limit]
        # Rückwärts bis zum letzten Satzende suchen, aber nur im hinteren
        # Drittel — sonst bleibt von einer langen Antwort ein Wortfetzen.
        floor = int(self.limit * 0.6)
        best = max(cut.rfind(z) for z in (". ", "! ", "? ", ".\n", "\n"))
        if best >= floor:
            return cut[: best + 1].strip()
        if cut.endswith((".", "!", "?")):
            return cut.strip()

        # Abbruchzeichen anhängen, ohne die Grenze zu reißen: Es muss in
        # die Grenze hineinpassen, nicht obendrauf. Wer eine Obergrenze
        # zusagt und sie beim Kürzen überschreitet, hat sie nicht.
        mark = " …"
        return cut[: max(self.limit - len(mark), 0)].rstrip() + mark

#: Die Tür, die immer existiert: der Standardweg ohne Besonderheiten.
#: Wie lange ein Turn höchstens dauern darf, ohne dass das Lebenszeichen
#: unruhig wird. Der Gateway-Aufruf hat 300 s Zeitgrenze; die Frist deckt ihn
#: und ist die **Obergrenze** für `busy` (DESIGN, Regel „Lebenszeichen"): Ein
#: hängender Turn verlängert sich nicht selbst.
TURN_FRIST_S = 300.0

DIRECT = Channel("direkt", mode="text")

def _werkzeugschritte(steps) -> list[dict]:
    """Die Werkzeugschritte eines Umlaufs, schlank fuer den Chat-Strom.

    Aus ``Result.steps`` (``Step(kind="tool", tool=…, detail=…, dauer_ms=…,
    weg=…)``) wird ``[{werkzeug, text, dauer_ms, weg}]`` (21.12.2026) —
    nur ``tool``-Schritte, nur die vier Felder. Andere Schritte (warn, error,
    blocked) sind nichts für die Anzeige.
    """
    out: list[dict] = []
    for s in steps or ():
        if getattr(s, "kind", "") != "tool":
            continue
        out.append({"werkzeug": str(getattr(s, "tool", "") or ""),
                    "text": str(getattr(s, "detail", "") or ""),
                    "dauer_ms": int(getattr(s, "dauer_ms", 0) or 0),
                    "weg": str(getattr(s, "weg", "") or "")})
    return out

@dataclass
class Turn:
    """Was ein Umlauf gekostet und gebracht hat — fürs Protokoll."""

    channel: str
    prompt: str
    text: str
    provider: str = ""
    model: str = ""
    tool_calls: int = 0
    fell_back: bool = False
    error: str = ""
    #: Was dieser Umlauf laut Anbieter gekostet hat (DESIGN „Verbrauch"
    #: 15.11.2026). Leer heisst: der Anbieter hat nichts gemeldet.
    verbrauch: dict = field(default_factory=dict)
    #: Werkzeugaufrufe des Umlaufs für die ausklappbare Zeile im Chat
    #: (21.12.2026): [{"werkzeug", "text", "dauer_ms", "weg"}].
    schritte: list[dict] = field(default_factory=list)

@dataclass
class Session:
    """Ein Agent, ein Verlauf, beliebig viele Türen.

    Die Sitzung besitzt den Agenten. Wer sie benutzt, ruft ``ask()`` mit
    einem Kanal — der Verlauf ist für alle derselbe.
    """

    agent: "Agent"
    log_size: int = 50
    _lock: threading.RLock = field(default_factory=threading.RLock, repr=False)
    _turns: list[Turn] = field(default_factory=list, repr=False)
    #: Letzter Modell-/Anbietername -- **ohne Schloss** lesbar (28.11.2026).
    #: Der Renderer fragte `turns()` je Bild; das nimmt `self._lock`, und das
    #: haelt ein laufender Zug fest: die Anzeige stand 80 s still, waehrend
    #: der Agent dachte (am Pi gemessen). Zwei Zeichenketten brauchen kein
    #: Schloss.
    letzter_kennwert: tuple[str, str] = ("", "")
    _busy_channel: str | None = field(default=None, repr=False)
    #: Ereignisstrom (Regel 5s): laufende Nummer, Ringpuffer, Abonnenten.
    strom_size: int = 500
    _strom: list[dict] = field(default_factory=list, repr=False)
    _nr: int = field(default=0, repr=False)
    _subs: list = field(default_factory=list, repr=False)
    _strom_lock: threading.Lock = field(default_factory=threading.Lock, repr=False)
    #: Die Sitzungsablage (Regel 8d); ohne sie lebt der Verlauf nur im RAM.
    ablage: "Ablage | None" = None
    #: Wie das Gesicht gesetzt wird (Regel 5s). Der Dienst reicht hier seine
    #: Face-Bruecke ein; ohne sie kann die Anzeige nicht angesprochen werden,
    #: und das wird gemeldet statt verschwiegen (Regel 10h).
    gesicht_setzen: "Callable[[str], bool] | None" = None
    #: Wohin der Verbrauch eines Umlaufs gemeldet wird (DESIGN „Verbrauch"
    #: 15.11.2026). Der Dienst haengt hier den Weg zum Gateway ein; ohne sie
    #: wird nichts gezaehlt -- und das ist im Protokoll zu sehen, nicht still.
    verbrauch_melden: "Callable[[Turn], None] | None" = None
    #: Die Avatar-Einstellungen samt Vorschau (DESIGN, Regel
    #: „Avatar-Einstellungen"). Der Dienst haengt hier seine Bruecke ein; sie
    #: ist der **einzige** Schreiber der Ablage. Ohne sie antworten die
    #: Operationen `avatar_*` mit einem benannten Grund, nicht mit Vorgaben.
    avatar_bruecke: object = None
    #: Die Bruecken zu den Einstellungs-Seiten (Audio, Kostenpause). Sie
    #: werden beim Aufbau gesetzt -- ohne Deklaration hier haette ty sie in
    #: app.py als "unbekanntes Attribut" gemeldet, und ein Tippfehler waere
    #: erst zur Laufzeit aufgefallen.
    audio_bruecke: object = None
    kostenpause_bruecke: object = None
    #: Die LED (Operation "led"): der Installer meldet damit seinen Ausgang,
    #: auch wenn er den Dienst nicht angehalten hat.
    led_melden: object = None
    led_stand: object = None

    def gesicht(self, name: str) -> bool:
        """Einen Ausdruck setzen, etwa aus dem Installer (Update-Anzeige).

        Rueckgabe False, wenn keine Bruecke eingehaengt ist oder der Name
        unbekannt ist. Der Aufrufer meldet das -- stilles Nichtstun waere
        die Fehlerklasse "es hat ja funktioniert".
        """
        setzen = self.gesicht_setzen
        if setzen is None:
            return False
        return bool(setzen(name))

    # --- Ereignisstrom (Regel 5s) -----------------------------------------

    def emit(self, art: str, tuer: str, text: str = "", ref: str = "",
             gedacht: str = "",
             schritte: list[dict] | None = None) -> dict:
        """Ein Ereignis mit laufender Nummer an alle Abonnenten verteilen.

        Ein Abonnent ist eine Funktion ``f(ereignis) -> bool``; gibt sie
        False zurück (oder wirft), wird er abgemeldet — ein langsamer Leser
        darf die Sitzung nie aufhalten, er holt sich den Rest mit ``seit``.
        """
        import time as _t
        with self._strom_lock:
            self._nr += 1
            ev = {"nr": self._nr, "art": art, "tuer": tuer, "text": text,
                  "ref": ref, "zeit": round(_t.time(), 3)}
            # Denktext nur mitschicken, wenn es einen gibt: das Ereignis bleibt
            # sonst so schlank wie bisher (Strom, Spiegel, Tests).
            if gedacht:
                ev["gedacht"] = gedacht
            # Werkzeugaufrufe nur mitschicken, wenn es welche gab — der Strom
            # bleibt sonst so schlank wie bisher (wie beim Denktext).
            if schritte:
                ev["schritte"] = schritte
            self._strom.append(ev)
            if len(self._strom) > self.strom_size:
                del self._strom[: len(self._strom) - self.strom_size]
            subs = list(self._subs)
        for f in subs:
            try:
                alive = f(ev)
            except Exception:                         # noqa: BLE001
                log.exception("Abonnent des Stroms wirft — abgemeldet")
                alive = False
            if not alive:
                self.unsubscribe(f)
        return ev

    def subscribe(self, f, seit: int = 0) -> list[dict]:
        """Anmelden und den Rest nach Nummer ``seit`` zurückbekommen.

        Anmelden und Nachlieferung geschehen unter derselben Sperre: Was
        zwischen beidem entsteht, geht weder verloren noch doppelt raus.
        """
        with self._strom_lock:
            rest = [e for e in self._strom if e["nr"] > seit]
            self._subs.append(f)
        return rest

    def unsubscribe(self, f) -> None:
        with self._strom_lock:
            if f in self._subs:
                self._subs.remove(f)

    def neu(self, tuer: str, titel: str = "") -> str:
        """Einen neuen Chat anfangen (Regel „Sitzungen sind Themen", 09.12.2026).

        Drei Schritte, in dieser Reihenfolge, damit nichts verloren geht:

        1. Die **neue** Sitzung anlegen (mit Titel, bevor irgendetwas
           hineingeschrieben wird -- die Suche soll sie benennen können).
        2. Den Zeiger umsetzen (``ablage.wechseln``: erst auf die Platte,
           dann ``haupt``).
        3. Die **alte** ins Archiv schieben.

        Ohne Ablage (Tests, Türen ohne Sitzung) bleibt es beim Leeren des
        Verlaufs im Speicher -- das ist der alte Weg und heisst dann auch so.

        Der Nutzer entscheidet, wann ein Thema durch ist; der Agent darf es
        vorschlagen, ruft das hier aber nicht selbst auf (smilez, 09.12.2026).
        """
        titel = " ".join(str(titel or "").split())[:80]
        if self.ablage is None:
            with self._lock:
                self.agent.history.clear()
                self.agent.woerterbuch = []
            self.emit("neu", tuer, "Verlauf geleert")
            return ""
        alte = self.ablage.aktiv()
        with self._lock:
            # Erst die neue Sitzung samt Titel, dann der Zeiger, dann das
            # Archiv: bricht es dazwischen ab, zeigt ``haupt`` auf eine
            # vollständige Sitzung (dieselbe Reihenfolge wie ``wechseln``).
            sid = self.ablage.wechseln("")
            if titel:
                self.ablage.titel_setzen(sid, titel)
            self.agent.history.clear()
            self.agent.woerterbuch = []       # neue Sitzung: kein Wörterbuch
        if alte and alte != sid:
            self.ablage.archivieren(alte)
        self.emit("neu", tuer, "Neuer Chat" + (f": {titel}" if titel else ""))
        return sid

    def archivieren(self, tuer: str) -> str:
        """Den laufenden Chat ins Archiv schieben, ohne einen neuen zu oeffnen.

        Danach ist ``haupt`` leer; der naechste Zugriff legt eine leere
        Sitzung an (``ablage.aktiv``). Auch das ist eine Handlung des
        Nutzers, nicht des Agenten.
        """
        if self.ablage is None:
            return ""
        alte = self.ablage.aktiv()
        with self._lock:
            ok = self.ablage.archivieren(alte)
            self.agent.history.clear()
            self.agent.woerterbuch = []
        if ok:
            self.emit("neu", tuer, "Chat ins Archiv geschoben")
        return alte if ok else ""

    #: Wie viele Zeichen einer @-Datei höchstens als Kontext mitgehen.
    DATEI_MAX = 40_000
    #: Welche Ordner die Dateiliste überspringt (Verlauf, Protokolle, Cache).
    DATEI_SKIP = ("sitzungen-ablage", "logs", "__pycache__", ".git")

    @staticmethod
    def at_pfade(text: str) -> list[str]:
        """Die mit ``@`` genannten Pfade in einer Nachricht (20.12.2026).

        ``@`` am Wortanfang (Anfang oder nach Leerraum), bis zum nächsten
        Leerraum; ohne führendes ``@``. Mehrfach genannte nur einmal.
        """
        out: list[str] = []
        for m in re.finditer(r"(?:^|\s)@([^\s@]+)", str(text or "")):
            p = m.group(1).strip()
            if p and p not in out:
                out.append(p)
        return out

    def dateien(self, q: str = "", max: int = 200) -> list[str]:
        """Datei-Vorschläge für die @-Referenz im Chat (20.12.2026).

        Dateien unter dem Heim des Agenten (``Toolbox.heim``), relativ und
        sortiert. Ohne Verstecktes, ohne Verlauf/Protokolle (``DATEI_SKIP``),
        ohne den Papierkorb. ``q`` filtert als Teilstring (ohne Groß/Klein).
        Höchstens ``max`` Einträge — der Chat filtert weiter.
        """
        heim_roh = getattr(getattr(self.agent, "tools", None), "heim", None)
        if not heim_roh:
            return []                      # kein Heim (Attrappe, Tür ohne Werkzeuge)
        heim = Path(heim_roh)
        muster = (q or "").strip().lower()
        treffer: list[str] = []
        for ordner, dirs, dateien in os.walk(heim):
            dirs[:] = sorted(d for d in dirs
                             if not d.startswith(".") and d not in self.DATEI_SKIP)
            for name in sorted(dateien):
                if name.startswith("."):
                    continue
                rel = os.path.relpath(os.path.join(ordner, name), heim)
                rel = rel.replace(os.sep, "/")
                if muster and muster not in rel.lower():
                    continue
                treffer.append(rel)
                if len(treffer) >= max:
                    return treffer
        return treffer

    def dateien_lesen(self, text: str) -> list[tuple[str, str]]:
        """Die mit @ genannten Dateien lesen — (relativer Pfad, Inhalt).

        Nur innerhalb des Heims (kein ``..``, keine absoluten Pfade nach
        außen); Textdateien als UTF-8, bei ``DATEI_MAX`` Zeichen gekürzt mit
        Hinweis. Was fehlt oder nicht lesbar ist, wird ausgelassen — der
        Agent sieht dann nur den @-Namen im Text und kann selbst nachsehen.
        """
        heim_roh = getattr(getattr(self.agent, "tools", None), "heim", None)
        if not heim_roh:
            return []
        heim = Path(heim_roh).resolve()
        out: list[tuple[str, str]] = []
        for p in self.at_pfade(text):
            if os.path.isabs(p):
                continue
            ziel = (heim / p).resolve()
            try:
                ziel.relative_to(heim)
            except ValueError:
                continue
            if not ziel.is_file():
                continue
            try:
                inhalt = ziel.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            if len(inhalt) > self.DATEI_MAX:
                inhalt = (inhalt[: self.DATEI_MAX]
                          + f"\n… (gekürzt: {len(inhalt)} Zeichen insgesamt)")
            out.append((p, inhalt))
        return out

    BEFEHL_ORDNER = "befehle"

    def _befehl_lesen(self, pfad: Path) -> tuple[str, str]:
        """(beschreibung, text) aus einer Befehlsdatei (Markdown, 21.12.2026).

        Optional ein Frontmatter-Block oben: ``---``, ``description: ...``
        (auch ``beschreibung:``), ``---``. Der Rest ist der Prompt-Text.
        """
        roh = pfad.read_text(encoding="utf-8", errors="replace")
        beschreibung = ""
        text = roh
        if roh.startswith("---"):
            teile = roh.split("---", 2)
            if len(teile) == 3:
                for zeile in teile[1].splitlines():
                    k, _, v = zeile.partition(":")
                    if k.strip().lower() in ("description", "beschreibung"):
                        beschreibung = v.strip().strip('"').strip("'")
                text = teile[2].lstrip("\n")
        return beschreibung, text

    def befehle(self) -> list[dict]:
        """Eigene Befehle als Dateien: ``<heim>/befehle/*.md`` (21.12.2026).

        Muster wie bei Claude Code/Codex: Dateiname = Befehlsname, oben
        optional ``description:``, darunter der Prompt-Text. Platzhalter
        (``$ARGUMENTS``, ``$1`` …) setzt der Chat beim Ausführen ein.
        Rückgabe: ``[{name, beschreibung, text}]``, nach Namen sortiert.
        """
        heim_roh = getattr(getattr(self.agent, "tools", None), "heim", None)
        if not heim_roh:
            return []
        ordner = Path(heim_roh) / self.BEFEHL_ORDNER
        out: list[dict] = []
        if not ordner.is_dir():
            return out
        for pfad in sorted(ordner.glob("*.md")):
            if not pfad.is_file() or pfad.name.startswith("."):
                continue
            try:
                beschreibung, text = self._befehl_lesen(pfad)
            except OSError:
                continue
            out.append({"name": pfad.stem[:40],
                        "beschreibung": beschreibung[:120],
                        "text": text})
        return out

    def shell(self, befehl: str) -> dict:
        """Ein Shell-Befehl aus der Eingabe (OpenCode-Muster: ``!cmd``, 21.12.2026).

        Läuft über das Werkzeug ``run_command`` — dieselbe Prüfung (keine
        Pipes, keine Umlenkung) und derselbe Ausführer wie beim Agenten;
        keine eigene Shell. Die Ausgabe geht als eigene Nachricht in den
        Verlauf (``[Shell] $ …``), damit das Modell sie im nächsten Turn
        sieht; der Chat zeigt sie sofort.

        Rückgabe: ``{ausgabe}`` oder ``{fehler}``.
        """
        befehl = str(befehl or "").strip()
        if not befehl:
            return {"ausgabe": "", "fehler": "leerer Befehl"}
        with self._lock:
            aus = self.agent.tools.call("run_command", {"command": befehl})
            self.agent.history.append(
                {"role": "user",
                 "content": f"[Shell] $ {befehl}\n{str(aus).strip()}"})
        return {"ausgabe": str(aus)}

    def kontext(self) -> dict:
        """Wie voll ist das Kontextfenster? — die Anzeige im Chat (20.12.2026).

        ``genutzt`` ist die Schätzung dessen, was beim nächsten Aufruf
        mitgeht (Verlauf + Systemtext + Werkzeugschemas; ``Agent.
        _belegte_tokens``), ``fenster`` das Kontextfenster des Anbieters,
        der zuerst bedienen würde (``policy_for`` — nicht die Vorgabe aus
        der Konfiguration; bei Rückfall gilt das andere Fenster).
        Ohne Anbieter bleibt ``fenster`` 0: die Anzeige sagt dann „unbekannt"
        statt eine Zahl zu erfinden.
        """
        from .context import policy_for

        ag = self.agent
        try:
            system = ag._system()
        except Exception:                      # noqa: BLE001 — Anzeige, kein Abbruch
            system = ""
        genutzt = ag._belegte_tokens(system)
        fenster = 0
        verdichtet_bei = 0
        ausgelagert_bei = 0
        try:
            targets = ag.registry.resolve(ag.task) if ag.registry else []
            if targets:
                pol = policy_for(targets[0][0])
                fenster = pol.window
                verdichtet_bei = pol.compact_at
                ausgelagert_bei = pol.offload_at
        except Exception:                      # noqa: BLE001
            pass
        prozent = round(100 * genutzt / fenster) if fenster else 0
        return {"genutzt": genutzt, "fenster": fenster, "prozent": prozent,
                "verdichtet_bei": verdichtet_bei,
                "ausgelagert_bei": ausgelagert_bei,
                "eintraege": len(ag.history)}

    def verdichten_verlauf(self) -> dict:
        """Den Verlauf **mechanisch** verdichten (Befehl /verdichten).

        Das ist ``Agent._compact`` auf Zuruf: alte Runden werden durch den
        Bericht mit Verweis auf ``verlauf.jsonl`` ersetzt, die offenen Punkte,
        Entscheidungen und die letzten Runden bleiben wörtlich (Regel 8d;
        DESIGN „Verdichten im Lauf"). Kein Modell. Rückgabe: die Zahl der
        Nachrichten vorher/nachher.
        """
        with self._lock:
            vorher = len(self.agent.history)
            self.agent._compact()
            nachher = len(self.agent.history)
        return {"vorher": vorher, "nachher": nachher}

    def verdichten(self) -> dict:
        """Verlauf verdichten (Befehl /compact) — In-Context-Wörterbuch (LTSC).

        Papier „Kontext aus Chathistorie" (14.11.2026), Stufe 1: wiederkehrende
        Phrasen durch Makros ersetzen, Wörterbuch vorn im Prompt; verlustfrei
        (der Originaltext bleibt in ``verlauf.jsonl``). Die Tabelle gilt fuer
        die folgenden Aufrufe. Rueckgabe: Zahlen fuer die Anzeige.
        """
        with self._lock:
            return self.agent.verdichten_jetzt()

    def _verbrauch_melden(self, turn: "Turn") -> None:
        """Den Verbrauch des Umlaufs nach draussen geben (Gateway-Ablage).

        Best effort und **nie** im Weg eines Turns: ein Fehler hier ist ein
        Protokolleintrag, keine kaputte Antwort. Ohne Verbrauch wird nichts
        gemeldet -- eine Null waere eine erfundene Zahl.
        """
        melden = self.verbrauch_melden
        if not turn.verbrauch or melden is None:
            return
        try:
            melden(turn)
        except Exception:                             # noqa: BLE001
            log.exception("Verbrauch nicht gemeldet (%s/%s)",
                          turn.provider, turn.model)

    def hauptsitzung(self) -> str:
        """Name der Sitzung hinter ``haupt`` (ohne Ablage: ``haupt``)."""
        abl = self.ablage
        return abl.aktiv() if abl is not None else "haupt"

    def wechseln(self, uebergabe: str, tuer: str) -> str:
        """Neue Hauptsitzung beginnen (Regel 8d, 5s).

        Die Sperre wird erst frei, wenn der laufende Turn zu Ende ist; danach
        zeigt ``haupt`` atomar auf die neue Sitzung. Die alte bleibt lesbar.
        """
        abl = self.ablage
        if abl is None:
            raise RuntimeError("keine Ablage -- kein Wechsel")
        from ..ablage import Verlauf
        with self._lock:
            alt = abl.aktiv()
            neu = abl.wechseln(uebergabe)
            self.agent.history = Verlauf(abl, abl.laden())
            self.agent.woerterbuch = abl.woerterbuch_lesen()
        self.emit("wechsel", tuer, f"{alt} -> {neu}")
        return neu

    @property
    def nr(self) -> int:
        """Nummer des jüngsten Ereignisses (0 = noch keines)."""
        return self._nr

    # --- Zustand ----------------------------------------------------------

    @property
    def busy(self) -> bool:
        """Läuft gerade ein Umlauf?"""
        return self._busy_channel is not None

    @property
    def busy_channel(self) -> str | None:
        """Welcher Kanal beschäftigt den Agenten gerade."""
        return self._busy_channel

    def turns(self, limit: int = 0) -> list[Turn]:
        """Die letzten Umläufe, jüngster zuletzt."""
        with self._lock:
            return list(self._turns[-limit:] if limit else self._turns)

    # --- der Weg hinein ---------------------------------------------------

    def ask(self, prompt: str, channel: Channel = DIRECT,
            ref: str = "", *, anbieter: str = "", modell: str = "",
            denken: str = "") -> Turn:
        """Eine Frage stellen — egal durch welche Tür.

        Der Kanalhinweis geht als **eigene Systemmeldung** mit dem Auftrag
        an den Agenten, nicht in den Text: Der Systemtext gilt für die ganze
        Sitzung, der Kanal wechselt von Umlauf zu Umlauf, und im Verlauf
        gehört Beiwerk nicht in die Nutzernachricht (smilez, 16.11.2026).

        Fehler des Agenten werden hier abgefangen und als Text beantwortet.
        Ein Bot, der bei einem Modellfehler stirbt, ist schlechter als
        einer, der sagt, dass etwas nicht ging.
        """
        text = (prompt or "").strip()
        if not text:
            raise ValueError("Leerer Auftrag")

        # Eingabe sofort sichtbar machen, auch wenn sie noch warten muss.
        self.emit("eingabe", channel.name, text, ref)
        # Ein Turn ist die Stelle, an der der Dienst legitim lange still ist
        # (Modellaufruf bis 300 s, gemessen 31 s). Das Lebenszeichen bekommt
        # die Frist vorher -- sonst startet der Watchdog mitten im Denken neu
        # (DESIGN, Regel „Lebenszeichen", 14.11.).
        from .. import lebenszeichen
        lebenszeichen.busy(f"Turn ({channel.name})", TURN_FRIST_S)
        with self._lock:
            self._busy_channel = channel.name
            self.emit("zustand", channel.name, "denkt", ref)
            try:
                kwargs = {}
                if anbieter:
                    kwargs["anbieter"] = anbieter
                if modell:
                    kwargs["modell"] = modell
                if denken:
                    kwargs["denken"] = denken
                # Der Kanalhinweis geht als eigene Systemmeldung mit, nicht
                # in den Text (smilez, 16.11.2026). `text` bleibt das, was
                # der Nutzer geschrieben hat -- die Ablage und die Oberflaeche
                # zeigen keine Mischung mehr.
                dateien = self.dateien_lesen(text)
                # Nicht in `kwargs` (dort sind nur str-Wahlfelder — ty sieht
                # sonst `str | list[...]`): eigener Parameter.
                result = self.agent.run(text, kanal=channel.hint(),
                                        dateien=dateien or None, **kwargs)
                turn = Turn(
                    channel=channel.name,
                    prompt=text,
                    text=channel.trim(result.text),
                    provider=getattr(result, "provider", ""),
                    model=getattr(result, "model", ""),
                    tool_calls=getattr(result, "tool_calls", 0),
                    fell_back=getattr(result, "fell_back", False),
                    verbrauch=dict(getattr(result, "verbrauch", {}) or {}),
                    schritte=_werkzeugschritte(getattr(result, "steps", None)),
                )
            except Exception as exc:                  # noqa: BLE001
                log.exception("Umlauf auf Kanal %s gescheitert", channel.name)
                turn = Turn(
                    channel=channel.name,
                    prompt=text,
                    text="Da ging gerade etwas schief. Versuch es nochmal.",
                    error=f"{type(exc).__name__}: {exc}",
                )
            finally:
                self._busy_channel = None
                lebenszeichen.fortschritt()

            self._verbrauch_melden(turn)
            self.emit("fehler" if turn.error else "antwort",
                      channel.name, turn.text, ref,
                      gedacht=getattr(turn, "gedacht", ""),
                      schritte=turn.schritte)
            self.letzter_kennwert = (turn.provider or "", turn.model or "")
            self._turns.append(turn)
            if len(self._turns) > self.log_size:
                del self._turns[: len(self._turns) - self.log_size]
            return turn

    # --- Bequemlichkeit ---------------------------------------------------

    def door(self, channel: Channel) -> Callable[[str], Turn]:
        """Eine an einen Kanal gebundene ``ask``-Funktion.

        Damit eine Bedienschnittstelle nur eine Funktion kennen muss und
        nicht die ganze Sitzung — und den Kanal nicht vergessen kann.
        """
        return lambda prompt: self.ask(prompt, channel)

    def with_limit(self, channel: Channel, limit: int) -> Channel:
        """Denselben Kanal mit anderer Obergrenze (etwa je Endgerät)."""
        return replace(channel, limit=limit)
