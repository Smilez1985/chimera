"""Die Sitzungsablage (Regel 8d): der Verlauf liegt auf der Platte.

Aufbau unter ``<wurzel>``::

    haupt                    Zeiger: Name der aktiven Sitzung (atomar ersetzt)
    sitzungen/<id>/verlauf.jsonl
    archiv/<id>.tar.gz

Ein Satz an Sitzungen: ``aktiv`` und ``alt``. Beim Wechsel wird ``alt`` zu
einem Archiv, ``aktiv`` wird ``alt``, die neue wird ``aktiv``. Archive über
3 Tage werden gelöscht. Gelöscht wird erst, was sich wieder auspacken lässt.

``verlauf.jsonl`` ist nur-anhängend. Ein Eintrag ist eine Nachricht
(``{"art":"nachricht","rolle":..,"inhalt":..}``), eine Verdichtung
(``{"art":"verdichtet","zusammenfassung":..,"behalte":N}``) oder ein Leeren
(``{"art":"leer"}``). Nichts wird überschrieben; das Fenster entsteht beim
Laden durch Abspielen. So bleibt der volle Verlauf erhalten, auch wenn das
Fenster des Modells längst verdichtet ist.

Hinweis: Regel 14 sieht für die Ablage Rust vor. Die Schnittstelle
(``anhaengen``, ``laden``, ``wechseln``, ``aufraeumen``, ``lesen``) ist so
klein gehalten, dass sie dorthin umziehen kann.
"""

from __future__ import annotations

import json
import logging
import os
import re
import shutil
import tarfile
import threading
import time
import uuid
from pathlib import Path

log = logging.getLogger(__name__)

#: Archive werden nach so vielen Sekunden gelöscht (3 Tage).
ARCHIV_TTL = 3 * 24 * 3600
#: Wie viele Chats entpackt im Archiv liegen (smilez, 09.12.2026: *„Entpackt
#: Historie von 10 Chats, ab da wird gepackt (.tgz)"*). Entpackt heisst
#: durchsuchbar ohne Auspacken; zehn reichen fuer die Faelle, in denen man
#: etwas wiederfinden will.
ARCHIV_ENTPACKT = 10

#: Blockgröße beim Rückwärtslesen der ``verlauf.jsonl``. Klein genug, dass
#: eine Seite selten mehr als einen Block liest, groß genug, dass ein langer
#: Verlauf nicht in 1000 Aufrufen gelesen wird.
LESE_BLOCK = 64 * 1024
_ID = re.compile(r"^[A-Za-z0-9._-]{1,64}$")
MARKE = "[Bisheriges Gespräch]"

def _mit_marke(z: str) -> str:
    """Die Marke vor den Text — aber nicht doppelt.

    Seit dem 14.11.2026 bringt der Verdichtungstext seine eigene Marke mit
    (``verdichten.MARKE``, mit Fundstelle). Ein zweites "[Bisheriges
    Gespräch]" davor wäre Lärm und würde beim Nachlesen stören.
    """
    return z if z.startswith("[Bisheriges Gespräch") else f"{MARKE}\n{z}"

class AblageFehler(Exception):
    pass

def _atomar(pfad: Path, text: str) -> None:
    """Über eine Nebendatei schreiben und umbenennen (GLOBAL: nie in place)."""
    tmp = pfad.with_name(pfad.name + ".neu")
    tmp.write_text(text, encoding="utf-8")
    with open(tmp, "rb") as f:
        os.fsync(f.fileno())
    os.replace(tmp, pfad)

def abspielen(eintraege: list[dict]) -> list[dict]:
    """Aus dem Protokoll das Fenster bauen, wie der Agent es zuletzt hatte."""
    fenster: list[dict] = []
    for e in eintraege:
        art = e.get("art")
        if art == "nachricht":
            m = {"role": e["rolle"], "content": e["inhalt"]}
            # Werkzeugkennung und Denktext gehoeren zum Verlauf, nicht nur
            # ins Protokoll (15.11.2026): Ohne sie verliert ein Neustart die
            # Verbindung zwischen Aufruf und Ergebnis — und DeepSeek im
            # Denkmodus verlangt den Denktext frueherer Runden zurueck.
            if e.get("werkzeug"):
                m["tool_name"] = e["werkzeug"]
            if e.get("gedacht"):
                m["gedacht"] = e["gedacht"]
            if e.get("werkzeuge"):
                m["tool_calls"] = [
                    {"function": {"name": str(w.get("name") or ""),
                                  "arguments": w.get("argumente") or {}}}
                    for w in e["werkzeuge"] if isinstance(w, dict)]
            fenster.append(m)
        elif art == "system":
            # Kanalhinweis / Gesichtsausdruck: als Systemmeldung zurueck, wie
            # sie geschrieben wurde (16.11.2026). Ohne `_quelle` -- die
            # Herkunft steht in der Ablage, gehoert aber nicht in die Anfrage
            # an den Anbieter.
            fenster.append({"role": "system", "content": e.get("inhalt") or ""})
        elif art == "leer":
            fenster = []
        elif art == "verdichtet":
            n = int(e.get("behalte", 0))
            rest = fenster[-n:] if n > 0 else []
            z = e.get("zusammenfassung") or ""
            fenster = ([{"role": "user", "content": _mit_marke(z)}] if z else []) + rest
    return fenster_bereinigen(_aufrufe_paaren(fenster))

#: Ein Textaufruf, wie ihn der Textweg schrieb (``TOOL: name {json}``). Er
#: wird im Fenster entfernt: ein Verlauf aus der Textzeit lehrt genau den Weg,
#: den die Schnittstelle verbietet (DESIGN, Regel „Aufrufe, nicht Text",
#: Nachtrag 15.11.2026).
TEXT_AUFRUF = re.compile(r"^\s*TOOL:\s*[a-z_]+\s*\{.*$", re.MULTILINE | re.DOTALL)

#: Das Ergebnis, das der Textweg zu einem Aufruf zurückgab.
TEXT_ERGEBNIS = re.compile(r"^\s*Ergebnis von\s+[A-Za-z0-9_.]+\s*:", re.UNICODE)

def _aufrufe_paaren(fenster: list[dict]) -> list[dict]:
    """Nur Aufrufe behalten, deren Ergebnisse **alle** im Fenster stehen.

    Ein Turn kann mitten im Werkzeugaufruf geendet haben (Absturz, Neustart);
    dann fehlt zu einem Aufruf das Ergebnis. Eine solche Nachricht ist keine
    Wahrheit mehr, und die Schnittstelle weist sie ab ("tool_calls ohne
    tool response"). Der Text bleibt, die Aufrufe gehen.
    """
    raus: list[dict] = []
    for i, m in enumerate(fenster):
        aufrufe = m.get("tool_calls")
        if not aufrufe:
            raus.append(m)
            continue
        ergebnisse = 0
        for folge in fenster[i + 1:]:
            if folge.get("role") != "tool":
                break
            ergebnisse += 1
        if ergebnisse >= len(aufrufe):
            raus.append(m)
        else:
            ohne = {k: v for k, v in m.items() if k != "tool_calls"}
            log.info("Verlauf: %d Aufruf(e) ohne Ergebnis verworfen.", len(aufrufe))
            raus.append(ohne)
    # Verwaiste Ergebnisse (tool ohne Aufruf davor) bleiben -- der Gateway
    # macht daraus eine Nutzernachricht (Regel „Aufrufe, nicht Text").
    return raus

def fenster_bereinigen(fenster: list[dict]) -> list[dict]:
    """Textaufrufe und ihre Ergebnisse aus dem Fenster nehmen.

    Das **Protokoll** bleibt unangetastet (Regel 8d) — hier entsteht nur das,
    was das Modell sieht. Ohne diese Bereinigung kopiert ein starkes Modell
    seine eigene Vergangenheit und schreibt weiter `TOOL:` in den Text, statt
    die Werkzeugschnittstelle zu benutzen (am Pi gemessen, 15.11.2026:
    26 solche Zeilen im Verlauf, die Rüge half genau eine Runde).
    """
    sauber: list[dict] = []
    getilgt = 0
    for m in fenster:
        rolle = m.get("role")
        inhalt = m.get("content") or ""
        if rolle != "assistant" and TEXT_ERGEBNIS.match(inhalt):
            getilgt += 1                    # gehört zu einem Aufruf, der geht
            continue
        if rolle == "assistant" and TEXT_AUFRUF.search(inhalt):
            rest = TEXT_AUFRUF.sub("", inhalt).strip()
            getilgt += 1
            if rest:
                sauber.append({**m, "content": rest})
            continue
        sauber.append(m)
    if getilgt:
        log.info("Fenster bereinigt: %d Textaufruf-Nachrichten aus der "
                 "Textzeit entfernt (Protokoll unveraendert).", getilgt)
    return sauber

class Ablage:
    def __init__(self, wurzel: str | Path, jetzt=time.time) -> None:
        self.wurzel = Path(wurzel)
        self._jetzt = jetzt
        self._lock = threading.RLock()
        (self.wurzel / "sitzungen").mkdir(parents=True, exist_ok=True)
        (self.wurzel / "archiv").mkdir(exist_ok=True)

    # --- Zeiger -----------------------------------------------------------

    def _dir(self, sid: str) -> Path:
        if not _ID.match(sid or ""):
            raise AblageFehler(f"ungültige Sitzungs-ID {sid!r}")
        return self.wurzel / "sitzungen" / sid

    def aktiv(self) -> str:
        """Name der Hauptsitzung; legt beim ersten Aufruf eine an."""
        with self._lock:
            z = self.wurzel / "haupt"
            try:
                sid = z.read_text(encoding="utf-8").strip()
            except FileNotFoundError:
                sid = ""
            if sid and self._dir(sid).is_dir():
                return sid
            sid = self._neue_id()
            self._dir(sid).mkdir(parents=True)
            _atomar(z, sid + "\n")
            return sid

    def alt(self) -> str | None:
        with self._lock:
            z = self.wurzel / "alt"
            try:
                sid = z.read_text(encoding="utf-8").strip()
            except FileNotFoundError:
                return None
            return sid if sid and self._dir(sid).is_dir() else None

    def _neue_id(self) -> str:
        return time.strftime("%Y%m%d-%H%M%S", time.localtime(self._jetzt())) \
            + "-" + uuid.uuid4().hex[:6]

    # --- Metadaten: Titel und Zeitraum (Regel „Sitzungen sind Themen") -----

    def meta(self, sid: str) -> dict:
        """Titel und Zeitraum einer Sitzung; ``{}``, wenn es keine gibt.

        Die Datei liegt **im Sitzungsordner** (``meta.json``) und wandert mit
        ihm ins Archiv. So gibt es eine Wahrheit über eine Sitzung, und die
        Suche kann Treffer benennen, ohne den Verlauf zu lesen.
        """
        for kandidat in (self._dir(sid) / "meta.json",
                         self.wurzel / "archiv" / sid / "meta.json"):
            try:
                return json.loads(kandidat.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
        return {}

    def titel(self, sid: str) -> str:
        t = str(self.meta(sid).get("titel") or "").strip()
        return t or f"ohne Titel ({sid[:8]})"

    def titel_setzen(self, sid: str, titel: str) -> None:
        """Einen Titel setzen — nur **einmal** je Sitzung.

        Der Nutzer setzt ihn beim Anlegen; tut er es nicht, darf der Agent
        ihn aus dem ersten Satz bilden (smilez, 09.12.2026). Ein späterer
        Aufruf ändert nichts: ein Titel, der sich nach jedem Turn ändert,
        ist keiner.
        """
        titel = " ".join(str(titel or "").split())[:80]
        if not titel:
            return
        d = self._dir(sid)
        if not d.is_dir():
            return
        ziel = d / "meta.json"
        vorhanden = self.meta(sid)
        if str(vorhanden.get("titel") or "").strip():
            return
        vorhanden["titel"] = titel
        vorhanden.setdefault("angelegt", round(self._jetzt(), 3))
        _atomar(ziel, json.dumps(vorhanden, ensure_ascii=False) + "\n")

    def titel_aus_text(self, sid: str, text: str) -> None:
        """Aus einem Satz einen Titel bilden -- nur wenn keiner da ist.

        Der erste Satz, auf 60 Zeichen gekuerzt, ohne Fuellwoerter am Anfang.
        Keine Erfindung: Was nicht dasteht, kommt nicht hinein. Ein Titel, den
        der Nutzer oder der Agent gesetzt hat, bleibt unangetastet.
        """
        roh = " ".join(str(text or "").split())
        if not roh or self.titel(sid).startswith('ohne Titel') is False:
            return
        # Erster Satz (bis . ! ? oder Zeilenende), hoechstens 60 Zeichen.
        satz = roh
        for trenner in (". ", "! ", "? ", "\n"):
            stelle = satz.find(trenner)
            if 0 < stelle:
                satz = satz[:stelle]
        if len(satz) > 60:
            schnitt = satz[:60].rsplit(" ", 1)[0]
            satz = (schnitt or satz[:60]).rstrip(" ,;:-") + "..."
        self.titel_setzen(sid, satz)

    # --- Archiv -----------------------------------------------------------

    def archivieren(self, sid: str) -> bool:
        """Eine Sitzung ins Archiv schieben (ohne neue anzulegen).

        Die zehn juengsten liegen **entpackt** (``archiv/<id>/``) und sind
        damit ohne Auspacken durchsuchbar; aeltere wandern nach
        ``archiv/<id>.tgz`` (smilez, 09.12.2026: *„Entpackt Historie von 10
        Chats, ab da wird gepackt"*).
        """
        with self._lock:
            d = self._dir(sid)
            if not d.is_dir():
                return False
            archiv = self.wurzel / "archiv"
            archiv.mkdir(parents=True, exist_ok=True)
            ziel = archiv / sid
            if ziel.exists():
                shutil.rmtree(ziel, ignore_errors=True)
            shutil.move(str(d), str(ziel))
            # Zeiger: nicht auf eine Sitzung zeigen lassen, die im Archiv liegt.
            for name in ("haupt", "alt"):
                z = self.wurzel / name
                try:
                    if z.read_text(encoding="utf-8").strip() == sid:
                        z.unlink()
                except OSError:
                    pass
            self._archiv_politik()
            return True

    def _archiv_politik(self) -> None:
        """Die juengsten ARCHIV_ENTPACKT entpackt lassen, den Rest packen."""
        archiv = self.wurzel / "archiv"
        dirs = [p for p in archiv.glob("*") if p.is_dir() and _ID.match(p.name)]
        dirs.sort(key=lambda p: p.stat().st_mtime, reverse=True)
        for alt in dirs[ARCHIV_ENTPACKT:]:
            ziel = archiv / f"{alt.name}.tgz"
            tmp = ziel.with_name(ziel.name + ".neu")
            try:
                with tarfile.open(tmp, "w:gz") as t:
                    t.add(alt, arcname=alt.name)
                with tarfile.open(tmp) as t:          # auspackbar?
                    if not [m for m in t.getmembers() if m.isfile()]:
                        raise AblageFehler("Archiv leer nach dem Packen")
                os.replace(tmp, ziel)
                shutil.rmtree(alt)
            except (OSError, tarfile.TarError, AblageFehler) as exc:
                log.warning("Archiv %s nicht gepackt: %s", alt.name, exc)
                tmp.unlink(missing_ok=True)

    def suchen(self, begriff: str, max_treffer: int = 20) -> list[dict]:
        """Sitzungen mit einer Fundstelle; aktive, entpackte und gepackte.

        Liefert je Treffer ``{"sitzung", "titel", "zeile", "ausschnitt"}`` --
        **keinen** Verlauf. Die Grenze gilt hart (ein Modell, das 10000
        fragt, bekommt ``max_treffer``).
        """
        wort = str(begriff or "").strip().lower()
        if len(wort) < 3:
            return []
        try:
            grenze = max(1, min(int(max_treffer), 50))
        except (TypeError, ValueError):
            grenze = 20
        treffer: list[dict] = []

        def aus_zeilen(sid: str, zeilen):
            for i, z in enumerate(zeilen, start=1):
                if len(treffer) >= grenze:
                    return
                text = z.decode("utf-8", "replace") if isinstance(z, bytes) else z
                if wort not in text.lower():
                    continue
                e = self._eine(text.encode("utf-8"))
                inhalt = ""
                if e is not None:
                    inhalt = str(e.get("inhalt") or e.get("zusammenfassung") or "")
                stelle = inhalt.lower().find(wort)
                if stelle < 0:
                    continue
                a = max(0, stelle - 40)
                treffer.append({"sitzung": sid, "titel": self.titel(sid), "zeile": i,
                                "ausschnitt": inhalt[a:a + 120].replace("\n", " ")})

        # 1. was in sitzungen/ liegt -- aktive UND die vorige ("alt"). Die
        #    vorige bleibt bis zum uebernaechsten Wechsel hier liegen; wer nur
        #    `aktiv()` durchsucht, uebersieht genau den Chat, den man gerade
        #    verlassen hat (im Test aufgefallen, 09.12.2026).
        for d in sorted((self.wurzel / "sitzungen").glob("*")):
            if len(treffer) >= grenze:
                break
            if not d.is_dir() or not _ID.match(d.name):
                continue
            try:
                with open(d / "verlauf.jsonl", "rb") as f:
                    aus_zeilen(d.name, f)
            except OSError:
                continue
        # 2. entpackte Archive
        for d in sorted((self.wurzel / "archiv").glob("*")):
            if len(treffer) >= grenze:
                break
            if not d.is_dir() or not _ID.match(d.name):
                continue
            try:
                with open(d / "verlauf.jsonl", "rb") as f:
                    aus_zeilen(d.name, f)
            except OSError:
                continue
        # 3. gepackte Archive (nur lesen, nichts entpacken)
        for p in sorted((self.wurzel / "archiv").glob("*.tgz")):
            if len(treffer) >= grenze:
                break
            sid = p.name[:-4]
            if not _ID.match(sid):
                continue
            try:
                with tarfile.open(p) as t:
                    m = t.extractfile(f"{sid}/verlauf.jsonl")
                    if m is None:
                        continue
                    aus_zeilen(sid, m.read().splitlines())
            except (OSError, tarfile.TarError, KeyError):
                continue
        return treffer

    def schreibbar(self, sid: str) -> bool:
        """Nur die Hauptsitzung nimmt Eingaben an (Regel 5s)."""
        return sid == self.aktiv()

    # --- Schreiben und Lesen ----------------------------------------------

    def woerterbuch_lesen(self, sid: str | None = None) -> list[str]:
        """Das In-Context-Wörterbuch (LTSC) dieser Sitzung — [] wenn keins.

        Liegt neben ``verlauf.jsonl`` als ``woerterbuch.json`` (Liste von
        Phrasen in Makro-Reihenfolge, 20.12.2026). Kaputte/fremde Datei gilt
        als „kein Wörterbuch": die Kompression ist Beiwerk, kein Abbruchgrund.
        """
        with self._lock:
            try:
                p = self._dir(sid or self.aktiv()) / "woerterbuch.json"
                roh = json.loads(p.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                return []
        if not isinstance(roh, list):
            return []
        return [str(x) for x in roh if isinstance(x, str) and x]

    def woerterbuch_schreiben(self, tabelle: list[str],
                              sid: str | None = None) -> None:
        """Das LTSC-Wörterbuch dieser Sitzung ablegen (atomar)."""
        with self._lock:
            ziel = self._dir(sid or self.aktiv()) / "woerterbuch.json"
            _atomar(ziel, json.dumps(list(tabelle), ensure_ascii=False))

    def anhaengen(self, eintrag: dict, sid: str | None = None) -> None:
        with self._lock:
            sid = sid or self.aktiv()
            if sid != self.aktiv():
                raise AblageFehler(f"{sid} ist nur lesbar")
            eintrag = dict(eintrag, zeit=round(self._jetzt(), 3))
            zeile = json.dumps(eintrag, ensure_ascii=False) + "\n"
            with open(self._dir(sid) / "verlauf.jsonl", "a", encoding="utf-8") as f:
                f.write(zeile)
                f.flush()
                os.fsync(f.fileno())
            if eintrag.get("rolle") == "user":
                # **Der Titel entsteht aus dem ersten Satz** (smilez, 09.12.2026:
                # "Darf Agent selbst setzen wenn ich keinen Titel setze"). Das
                # passiert hier und nicht im Modell: Ein Titel ist eine
                # Zusammenfassung von 60 Zeichen, dafür ist kein Tokensatz
                # noetig (GLOBAL: was ohne Modell geht, geht ohne Modell).
                # `titel_setzen` ueberschreibt nie -- der erste Satz gewinnt,
                # ein vom Nutzer gesetzter Titel bleibt unberuehrt.
                self.titel_aus_text(sid, str(eintrag.get("inhalt") or ""))

    def lesen(self, sid: str) -> list[dict]:
        """Das volle Protokoll einer Sitzung, auch einer alten (nur lesen)."""
        d = self._dir(sid)
        pfad = d / "verlauf.jsonl"
        if not pfad.exists():
            arch = self.wurzel / "archiv" / f"{sid}.tar.gz"
            if arch.exists():
                with tarfile.open(arch) as t:
                    m = t.extractfile(f"{sid}/verlauf.jsonl")
                    return self._zeilen(m.read().decode("utf-8").splitlines()) if m else []
            return []
        return self._zeilen(pfad.read_text(encoding="utf-8").splitlines())

    # --- Ein Stück statt allem (14.11.2026) --------------------------------
    #
    # Die Oberfläche holt Seiten: ``vor=0`` sind die letzten ``max``
    # Einträge, ``vor=50`` die 50 davor. Bis heute las ``lesen()`` dafür die
    # **ganze** ``verlauf.jsonl`` und parste jede Zeile, nur um danach zu
    # schneiden (``sitzung_socket.seite``). Auf einem Gerät mit 462 MB ist
    # das je Abruf ein vollständiger Verlauf im Speicher — bei einem langen
    # Verlauf der größte Einzelposten des Dienstes.
    #
    # Deshalb zwei Zugänge, beide ohne Liste aller Einträge:
    # ``lesen_seite`` liest **rückwärts** in Blöcken und parst nur, was auf
    # die Seite kommt; ``anzahl`` zählt Zeilen, ohne ein einziges Dict zu
    # bauen. ``lesen()`` bleibt für die Fälle, die wirklich alles brauchen
    # (Export, Übergabe, Abspielen des Fensters).

    def _quelle(self, sid: str) -> tuple[Path | None, Path | None]:
        """(Verlaufsdatei, Archiv) — die Datei hat Vorrang.

        Drei Orte, in dieser Reihenfolge (Regel „Sitzungen sind Themen",
        09.12.2026): die laufende Sitzung, das **entpackte** Archiv
        (``archiv/<id>/``, die zehn juengsten — durchsuchbar und lesbar ohne
        Auspacken) und das **gepackte** (``archiv/<id>.tgz``, aeltere).
        """
        d = self._dir(sid)
        pfad = d / "verlauf.jsonl"
        if pfad.exists():
            return pfad, None
        entpackt = self.wurzel / "archiv" / sid / "verlauf.jsonl"
        if entpackt.exists():
            return entpackt, None
        for name in (f"{sid}.tgz", f"{sid}.tar.gz"):
            arch = self.wurzel / "archiv" / name
            if arch.exists():
                return None, arch
        return None, None

    @staticmethod
    def _eine(zeile: bytes) -> dict | None:
        """Eine Zeile zu einem Eintrag. Halbe Zeile nach Absturz: melden."""
        try:
            return json.loads(zeile.decode("utf-8"))
        except ValueError:
            log.warning("Verlaufszeile unlesbar, übersprungen")
            return None

    def anzahl(self, sid: str) -> int:
        """Wie viele Einträge im Protokoll stehen — ohne sie zu erzeugen."""
        pfad, arch = self._quelle(sid)
        if pfad is None:
            if arch is None:
                return 0
            with tarfile.open(arch) as t:
                m = t.extractfile(f"{sid}/verlauf.jsonl")
                if m is None:
                    return 0
                return sum(1 for z in m if z.strip())
        n = 0
        with open(pfad, "rb") as f:
            for zeile in f:
                if zeile.strip():
                    n += 1
        return n

    # --- Zeilenweise, für Verdichten und Nachlesen (14.11.2026) ------------
    #
    # „Verdichten mit Verweis" (DESIGN 8d) braucht **Zeilennummern** statt
    # Nachrichten-Zählungen: Der Agent bekommt ins Fenster die Fundstelle,
    # und das Werkzeug ``nachlesen`` holt genau diese Zeilen zurück. Dafür
    # wird hier nichts eingelesen, was nicht gebraucht wird.

    def nachrichten_zeilen(self, sid: str, anzahl_nachrichten: int,
                           abstand: int = 0) -> tuple[int, int]:
        """Die Zeilenspanne von ``anzahl_nachrichten`` Nachrichten.

        Gezählt wird vom Ende: ``abstand`` Nachrichten werden am Ende
        übersprungen (die bleiben wörtlich im Fenster und gehören nicht in
        den verdichteten Abschnitt). Gibt ``(von, bis)`` zurück; ``(0, 0)``,
        wenn es keine gibt. Nur Zeilen mit ``art == "nachricht"`` zählen —
        die Verdichtungs- und Leer-Einträge stehen dazwischen und
        verschieben sonst den Verweis.
        """
        gesamt = self.anzahl(sid)
        anzahl_nachrichten = int(anzahl_nachrichten)
        abstand = max(0, int(abstand))
        if gesamt <= 0 or anzahl_nachrichten <= 0:
            return (0, 0)
        noetig = anzahl_nachrichten + abstand
        pfad, arch = self._quelle(sid)
        if pfad is None:
            # Archiv: selten und klein — vollständig lesen ist hier billig.
            alle = self.lesen(sid)
            treffer = [i + 1 for i, e in enumerate(alle) if e.get("art") == "nachricht"]
            treffer = treffer[-(anzahl_nachrichten + abstand):]
            treffer = treffer[:anzahl_nachrichten]
            return (treffer[0], treffer[-1]) if treffer else (0, 0)

        nummern: list[int] = []
        nr = gesamt + 1
        with open(pfad, "rb") as f:
            f.seek(0, os.SEEK_END)
            pos = f.tell()
            rest = b""
            while pos > 0 and len(nummern) < noetig:
                n = min(LESE_BLOCK, pos)
                pos -= n
                f.seek(pos)
                stueck = f.read(n) + rest
                zeilen = stueck.split(b"\n")
                rest = zeilen.pop(0)      # angeschnitten: gehört in den Block davor
                for z in reversed(zeilen):
                    if not z.strip():
                        continue
                    nr -= 1
                    e = self._eine(z)
                    if e is not None and e.get("art") == "nachricht":
                        nummern.append(nr)
                        if len(nummern) >= noetig:
                            break
            if len(nummern) < noetig and rest.strip():
                nr -= 1
                e = self._eine(rest)
                if e is not None and e.get("art") == "nachricht":
                    nummern.append(nr)
        if not nummern:
            return (0, 0)
        # ``nummern`` steht von hinten nach vorne; die letzten ``abstand``
        # gehören zum wörtlichen Rest und fallen weg.
        nummern = list(reversed(nummern))[:anzahl_nachrichten]
        return (nummern[0], nummern[-1]) if nummern else (0, 0)

    def lesen_zeilen(self, sid: str, von: int, bis: int) -> list[tuple[int, dict]]:
        """Zeilen ``von``..``bis`` (1-basiert, beide eingeschlossen).

        Liest mit dem Zeileniterator und parst **nur** den gewünschten
        Bereich — die Grundlage für das Werkzeug ``nachlesen``.
        """
        try:
            von = max(1, int(von))
            bis = int(bis)
        except (TypeError, ValueError):
            return []
        if bis < von:
            return []
        pfad, arch = self._quelle(sid)
        if pfad is None:
            if arch is None:
                return []
            with tarfile.open(arch) as t:
                m = t.extractfile(f"{sid}/verlauf.jsonl")
                roh = m.read().splitlines() if m else []
            out = []
            for i, z in enumerate(roh, start=1):
                if von <= i <= bis:
                    e = self._eine(z)
                    if e is not None:
                        out.append((i, e))
            return out
        out: list[tuple[int, dict]] = []
        with open(pfad, "rb") as f:
            for i, z in enumerate(f, start=1):
                if i > bis:
                    break
                if i < von or not z.strip():
                    continue
                e = self._eine(z)
                if e is not None:
                    out.append((i, e))
        return out

    def lesen_seite(self, sid: str, max_n=200, vor=0) -> list[dict]:
        """Ein Stück des Protokolls, von hinten gelesen.

        Gleiche Auswahl wie ``sitzung_socket.seite``: ``vor`` ist der Abstand
        vom **Ende**. Ungültige Werte werden zu Vorgaben, nicht zu Fehlern
        (dieselbe Regel wie dort: ``max`` fällt auf 200, mindestens 1).
        """
        try:
            max_n = max(1, int(max_n if max_n is not None else 200))
        except (TypeError, ValueError):
            max_n = 200
        try:
            vor = max(0, int(vor if vor is not None else 0))
        except (TypeError, ValueError):
            vor = 0

        pfad, arch = self._quelle(sid)
        if pfad is None:
            if arch is None:
                return []
            # Ein Archiv ist eine alte, abgelegte Sitzung: selten und klein.
            with tarfile.open(arch) as t:
                m = t.extractfile(f"{sid}/verlauf.jsonl")
                alle = self._zeilen(m.read().decode("utf-8").splitlines()) if m else []
            return alle[max(0, len(alle) - vor - max_n):max(0, len(alle) - vor)]

        noetig = max_n + vor
        gefunden: list[dict] = []
        with open(pfad, "rb") as f:
            f.seek(0, os.SEEK_END)
            pos = f.tell()
            rest = b""
            while pos > 0 and len(gefunden) < noetig:
                n = min(LESE_BLOCK, pos)
                pos -= n
                f.seek(pos)
                stueck = f.read(n) + rest
                zeilen = stueck.split(b"\n")
                # Die erste Zeile eines Blocks kann vorne angeschnitten sein;
                # sie gehört in den nächsten (früheren) Block.
                rest = zeilen.pop(0)
                for z in reversed(zeilen):
                    if not z.strip():
                        continue
                    e = self._eine(z)
                    if e is not None:
                        gefunden.append(e)
                    if len(gefunden) >= noetig:
                        break
            # Die allererste Zeile der Datei hat keinen Block mehr vor sich.
            if len(gefunden) < noetig and rest.strip():
                e = self._eine(rest)
                if e is not None:
                    gefunden.append(e)
        gefunden.reverse()
        ende = max(0, len(gefunden) - vor)
        anfang = max(0, ende - max_n)
        return gefunden[anfang:ende]

    @staticmethod
    def _zeilen(zeilen: list[str]) -> list[dict]:
        out = []
        for z in zeilen:
            if not z.strip():
                continue
            try:
                out.append(json.loads(z))
            except ValueError:
                # Halb geschriebene letzte Zeile nach einem Absturz: überspringen
                # und melden, nicht den ganzen Verlauf verwerfen.
                log.warning("Verlaufszeile unlesbar, übersprungen")
        return out

    def laden(self) -> list[dict]:
        """Das Fenster der Hauptsitzung (abgespielt)."""
        return abspielen(self.lesen(self.aktiv()))

    def sitzungen(self) -> dict:
        """Was es gibt: aktive Sitzung, vorige und das Archiv **mit Titeln**.

        Seit dem 09.12.2026 liegen die jungen Archive als Verzeichnis
        (`archiv/<id>/`) und nur die aelteren als `archiv/<id>.tgz`. Vorher
        sammelte diese Funktion nur `*.tar.gz` ein -- nach dem Umbau war das
        Archiv damit **leer**, obwohl Chats darin lagen (smilez sah es:
        "kann keinen Chat aus dem Archiv mehr laden").
        """
        archiv: list[dict] = []
        basis = self.wurzel / "archiv"
        for p in sorted(basis.glob("*")):
            if p.is_dir() and _ID.match(p.name):
                sid, zeit = p.name, p.stat().st_mtime
            elif p.name.endswith(".tgz") and _ID.match(p.name[:-4]):
                sid, zeit = p.name[:-4], p.stat().st_mtime
            else:
                continue
            meta = self.meta(sid)
            archiv.append({"id": sid, "titel": self.titel(sid),
                           "zeit": float(meta.get("angelegt") or zeit)})
        # Neueste zuerst -- im Chat soll der letzte Chat oben stehen.
        archiv.sort(key=lambda x: x["zeit"], reverse=True)
        return {"haupt": self.aktiv(), "alt": self.alt(), "archiv": archiv}

    # --- Wechsel ----------------------------------------------------------

    def wechseln(self, uebergabe: str) -> str:
        """Neue Hauptsitzung, beginnend mit der Übergabe. Gibt die neue ID zurück.

        Reihenfolge: erst die neue Sitzung samt Übergabe fertig auf die
        Platte, dann der Zeiger (atomar), dann erst das Aufräumen der alten.
        Bricht es dazwischen ab, zeigt ``haupt`` auf eine vollständige Sitzung.
        """
        with self._lock:
            alte_alt = self.alt()
            vorher = self.aktiv()
            neu = self._neue_id()
            d = self._dir(neu)
            d.mkdir(parents=True)
            if uebergabe.strip():
                with open(d / "verlauf.jsonl", "w", encoding="utf-8") as f:
                    f.write(json.dumps({"art": "nachricht", "rolle": "user",
                                        "inhalt": uebergabe, "quelle": "uebergabe",
                                        "zeit": round(self._jetzt(), 3)},
                                       ensure_ascii=False) + "\n")
                    f.flush()
                    os.fsync(f.fileno())
            _atomar(self.wurzel / "alt", vorher + "\n")
            _atomar(self.wurzel / "haupt", neu + "\n")
            if alte_alt and alte_alt not in (vorher, neu):
                self._archivieren(alte_alt)
            self.aufraeumen()
            return neu

    def _archivieren(self, sid: str) -> None:
        d = self._dir(sid)
        ziel = self.wurzel / "archiv" / f"{sid}.tar.gz"
        tmp = ziel.with_name(ziel.name + ".neu")
        n = sum(1 for p in d.rglob("*") if p.is_file())
        with tarfile.open(tmp, "w:gz") as t:
            t.add(d, arcname=sid)
        # Prüfung vor dem Löschen: auspackbar, Zahl der Dateien stimmt.
        with tarfile.open(tmp) as t:
            namen = [m for m in t.getmembers() if m.isfile()]
            for m in namen:
                # `extractfile` liefert None fuer alles, was keine Datei ist.
                # Die Liste enthaelt nur Dateien -- aber das ist eine
                # Voraussetzung, die der Rueckgabetyp nicht kennt.
                datei = t.extractfile(m)
                if datei is None:
                    raise AblageFehler(f"Archiv {sid}: {m.name} nicht lesbar")
                datei.read()
        if len(namen) != n:
            tmp.unlink()
            raise AblageFehler(f"Archiv {sid}: {len(namen)} von {n} Dateien")
        os.replace(tmp, ziel)
        shutil.rmtree(d)

    def aufraeumen(self) -> list[str]:
        """Archive löschen, die älter als 3 Tage sind. Gibt die Namen zurück."""
        weg = []
        grenze = self._jetzt() - ARCHIV_TTL
        with self._lock:
            for p in (self.wurzel / "archiv").glob("*.tar.gz"):
                if p.stat().st_mtime < grenze:
                    p.unlink()
                    weg.append(p.name[:-7])
        return weg

class Verlauf(list):
    """Eine Liste, die jede neue Nachricht in die Ablage schreibt.

    Der Agent hängt an, ohne es zu wissen. Nur ``append`` schreibt; wer das
    Fenster ersetzt (Verdichten), geht über ``Agent.history = ...``.
    """

    def __init__(self, ablage: Ablage, start=(), sid: str | None = None):
        super().__init__(start)
        self.ablage = ablage
        self.sid = sid

    @property
    def sitzung(self) -> str:
        return self.sid or self.ablage.aktiv()

    def append(self, m: dict) -> None:
        # Systemmeldungen haben eine eigene Art (16.11.2026): Kanalhinweis und
        # Gesichtsausdruck stehen seit heute als `role: system` im Verlauf,
        # nicht mehr im Text der Nutzernachricht. Sie werden als `art:
        # system` abgelegt, damit die Oberflaeche sie ein-/ausblenden kann und
        # das Verdichten sie nicht fuer einen Rundenbeginn haelt.
        if m.get("role") == "system":
            eintrag = {"art": "system", "rolle": "system",
                       "inhalt": m["content"]}
            quelle = str(m.get("_quelle") or "")
            if quelle:
                eintrag["quelle"] = quelle
            self.ablage.anhaengen(eintrag, self.sid)
            # `_quelle` ist eine Angabe fuer die Ablage. Sie darf nicht im
            # Verlauf bleiben -- sonst schickt das Gateway ein fremdes Feld
            # an den Anbieter.
            m.pop("_quelle", None)
            super().append(m)
            return

        eintrag = {"art": "nachricht", "rolle": m["role"], "inhalt": m["content"]}
        # Werkzeugkennung mitschreiben (15.11.2026): Im Protokoll stand nur
        # Rolle und Text — welches Werkzeug gerufen wurde und was es
        # zurueckgab, war hinterher nicht mehr zu sehen.
        aufrufe = m.get("tool_calls") or ()
        namen = []
        for a in aufrufe:
            fn = (a or {}).get("function") or {}
            namen.append({"name": str(fn.get("name") or ""),
                          "argumente": fn.get("arguments") or {}})
        if namen:
            eintrag["werkzeuge"] = namen
        if m.get("tool_name"):
            eintrag["werkzeug"] = str(m["tool_name"])
        if m.get("gedacht"):
            eintrag["gedacht"] = str(m["gedacht"])
        self.ablage.anhaengen(eintrag, self.sid)
        super().append(m)

    def clear(self) -> None:
        self.ablage.anhaengen({"art": "leer"}, self.sid)
        super().clear()

    def zeilenbereich(self, anzahl_nachrichten: int | None = None,
                      abstand: int = 0) -> tuple[int, int]:
        """Wo die Nachrichten dieses Fensters in ``verlauf.jsonl`` stehen.

        Ohne Angabe: alle Nachrichten, die das Fenster gerade führt.
        ``abstand`` überspringt so viele Nachrichten am Ende — das sind die,
        die beim Verdichten wörtlich im Fenster bleiben.
        """
        return self.ablage.nachrichten_zeilen(
            self.sitzung,
            len(self) if anzahl_nachrichten is None else anzahl_nachrichten,
            abstand)

    def verdichten(self, zusammenfassung: str, behalte: int,
                   zeilen_von: int = 0, zeilen_bis: int = 0) -> None:
        """Fenster verdichten; das Protokoll behält alles (Regel 8d).

        ``zeilen_von``/``zeilen_bis`` sind die Fundstellen des verdichteten
        Abschnitts. Sie werden **mitgeschrieben** — sonst wüsste später
        niemand, worauf sich ein Verweis im Fenster bezog.
        """
        self.ablage.anhaengen({"art": "verdichtet",
                               "zusammenfassung": zusammenfassung,
                               "behalte": behalte,
                               "zeilen_von": zeilen_von,
                               "zeilen_bis": zeilen_bis}, self.sid)
        rest = list(self)[-behalte:] if behalte > 0 else []
        neu = ([{"role": "user", "content": _mit_marke(zusammenfassung)}]
               if zusammenfassung else []) + rest
        list.__setitem__(self, slice(None), neu)
