"""Der Sitzungs-Socket (Regel 5s): der eine Weg in die Hauptsitzung.

Zeilenprotokoll (JSON je Zeile) über einen Unix-Socket. Das Gateway ist der
einzige Client; Telegram und Web-Oberfläche sind Türen *im* Gateway.

Anfragen (``op``):

* ``ping``     → ``{"ok":true,"nr":N}``
* ``anmelden`` → ``{"ok":true,"nr":N}``, danach Ereignisse als
                 ``{"ereignis":{...}}``, zuerst der Rest nach ``seit``.
* ``frage``    → ``{"ok":true,"umgeleitet":bool}`` sofort; die Antwort
                 kommt als Ereignis ``antwort`` an *alle* Angemeldeten.
                 ``ref`` (frei, z. B. Briefnummer) steht in allen Ereignissen
                 dieses Umlaufs; wer erst nach dem Turn quittiert (Klingel,
                 Regel 5o), wartet auf ``antwort``/``fehler`` mit seiner
                 ``ref``. Felder: ``tuer`` (Name der Tür), ``text``, optional
                 ``sitzung`` (jede andere als ``haupt`` wird umgeleitet).
* ``status``   → ``{"ok":true,"busy":...,"nr":N}``
* ``wechseln``/``sitzungen``/``lesen`` -- Sitzungsablage (Regel 8d)
* ``neu``      → ``{"ok":true}``; leert den Verlauf der Sitzung (Regel 5i:
                 wirkt auf die Sitzung, nicht auf eine Tür)

Der Server hält keinen Zustand außer der Sitzung selbst (Regel 5i).
"""

from __future__ import annotations

import json
import os
import time
import logging
import queue
import socket
import threading

from .agent.session import Channel, Session

log = logging.getLogger(__name__)

HAUPT = "haupt"
#: Obergrenze einer Zeile; größere Anfragen werden abgewiesen.
#: Exitcode fuer "bitte neu starten". 0 hiesse "sauber beendet" (kein
#: Neustart durch systemd), 2 ist in den Units von der Wiederholung
#: ausgenommen -- also 3, wie beim Gateway und beim Ausfuehrer.
NEUSTART_CODE = 3

MAX_ZEILE = 1 << 20
#: Ein Leser, der so viele Ereignisse nicht abholt, wird abgemeldet.
PUFFER = 256


def aus_umgebung(session: Session, env=None) -> "SitzungsServer | None":
    """Den Server aus der Umgebung bauen, oder ``None`` (kein Socket gewollt).

    1. systemd-Socket-Aktivierung (``LISTEN_PID``/``LISTEN_FDS``): der Socket
       gehört systemd, überlebt einen Neustart des Dienstes (Muster wie das
       Gateway, Regel 5n).
    2. ``CHIMERA_SITZUNG_SOCKET=<pfad>``: selbst binden (Entwicklung, Tests).
    3. sonst keiner.
    """
    env = os.environ if env is None else env
    try:
        if env.get("LISTEN_PID") == str(os.getpid()) and int(env.get("LISTEN_FDS", "0")) >= 1:
            return SitzungsServer(session, sock=socket.socket(fileno=3))
    except (ValueError, OSError):
        log.exception("LISTEN_FDS unbrauchbar -- kein Sitzungs-Socket")
        return None
    pfad = (env.get("CHIMERA_SITZUNG_SOCKET") or "").strip()
    if pfad:
        return SitzungsServer(session, pfad=pfad)
    return None


def _senden(f, obj: dict) -> None:
    f.write((json.dumps(obj, ensure_ascii=False) + "\n").encode("utf-8"))
    f.flush()


def seite(alle: list[dict], max_n, vor) -> list[dict]:
    """Ein Stueck des Verlaufs fuer die Oberflaeche.

    ``vor`` ist der Abstand vom **Ende**: ``vor=0`` heisst „die letzten
    ``max_n``", ``vor=50`` die 50 davor. Damit laedt die Oberflaeche beim
    Hochscrollen rueckwaerts nach, ohne den ganzen Verlauf zu holen (Nutzer-
    befund 14.11.: nach einem Neuladen war der Chat leer).

    Unsinnige Werte werden nicht zu Fehlern, sondern zu Vorgaben: ``max``
    fällt auf 200, mindestens 1 (0 waere ein leerer Slice -- und saehe wie
    „kein Verlauf" aus).
    """
    try:
        max_n = max(1, int(max_n if max_n is not None else 200))
    except (TypeError, ValueError):
        max_n = 200
    try:
        vor = max(0, int(vor if vor is not None else 0))
    except (TypeError, ValueError):
        vor = 0
    ende = max(0, len(alle) - vor)
    anfang = max(0, ende - max_n)
    return alle[anfang:ende]


class SitzungsServer:
    def __init__(self, session: Session, pfad: str | None = None,
                 sock: socket.socket | None = None,
                 gruppe: str | None = None) -> None:
        if (pfad is None) == (sock is None):
            raise ValueError("entweder pfad oder sock")
        self.session = session
        self.pfad = pfad
        self._sock = sock
        self._gruppe = gruppe
        self._stop = threading.Event()
        self._tueren: dict[str, Channel] = {}

    # --- Aufbau -----------------------------------------------------------

    def _binden(self) -> None:
        if self._sock is not None:
            return
        # Der Konstruktor laesst entweder Pfad oder Socket zu; ty sieht diese
        # Kopplung nicht. Lokal auspacken und im unmoeglichen Fall laut
        # scheitern -- still weiterzulaufen waere schlimmer.
        pfad = self.pfad
        if pfad is None:
            raise RuntimeError("kein Pfad -- Aufbau unvollstaendig")
        if os.path.exists(pfad):
            # Nur einen toten Socket wegräumen, keinen lebenden.
            probe = socket.socket(socket.AF_UNIX)
            try:
                probe.connect(pfad)
            except OSError:
                os.unlink(pfad)
            else:
                probe.close()
                raise RuntimeError(f"{pfad} wird schon bedient")
            finally:
                probe.close()
        s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        s.bind(pfad)
        os.chmod(pfad, 0o660)
        if self._gruppe:
            import grp
            os.chown(pfad, -1, grp.getgrnam(self._gruppe).gr_gid)
        s.listen(8)
        self._sock = s

    def start(self) -> "SitzungsServer":
        self._binden()
        threading.Thread(target=self._annehmen, daemon=True,
                         name="sitzung-sock").start()
        return self

    def stop(self) -> None:
        self._stop.set()
        try:
            if self._sock is not None:
                self._sock.close()
        finally:
            if self.pfad and os.path.exists(self.pfad):
                os.unlink(self.pfad)

    def _annehmen(self) -> None:
        # `_annehmen` laeuft nur nach `_binden`; der Socket steht dann fest.
        sock = self._sock
        if sock is None:
            return
        while not self._stop.is_set():
            try:
                c, _ = sock.accept()
            except OSError:
                return
            threading.Thread(target=self._bedienen, args=(c,), daemon=True,
                             name="sitzung-client").start()

    # --- ein Client -------------------------------------------------------

    def _kanal(self, tuer: str) -> Channel:
        if tuer not in self._tueren:
            self._tueren[tuer] = Channel(tuer, mode="text")
        return self._tueren[tuer]

    def _bedienen(self, c: socket.socket) -> None:
        f = c.makefile("rwb", buffering=0)
        out: "queue.Queue[dict | None]" = queue.Queue(PUFFER)
        sende_lock = threading.Lock()
        angemeldet = []
        zu = threading.Event()

        def abo(ev: dict) -> bool:
            try:
                out.put_nowait(ev)
                return True
            except queue.Full:
                log.warning("Leser zu langsam — abgemeldet")
                zu.set()
                return False

        def schreiber() -> None:
            while True:
                try:
                    ev = out.get(timeout=0.5)
                except queue.Empty:
                    if zu.is_set():
                        return
                    continue
                if ev is None:
                    return
                try:
                    with sende_lock:
                        _senden(f, {"ereignis": ev})
                except OSError:
                    return

        def antwort(obj: dict) -> None:
            with sende_lock:
                _senden(f, obj)

        try:
            for zeile in iter(lambda: f.readline(MAX_ZEILE + 1), b""):
                if len(zeile) > MAX_ZEILE:
                    antwort({"ok": False, "fehler": "Zeile zu lang"})
                    break
                try:
                    q = json.loads(zeile)
                    if not isinstance(q, dict):
                        raise ValueError("kein Objekt")
                except ValueError as exc:
                    antwort({"ok": False, "fehler": f"ungültig: {exc}"})
                    continue
                op = q.get("op")
                try:
                    if op == "ping":
                        antwort({"ok": True, "nr": self.session.nr})
                    elif op == "status":
                        antwort({"ok": True, "nr": self.session.nr,
                                 "busy": self.session.busy_channel})
                    elif op == "gesicht":
                        # Die Anzeige ansprechen, ohne dass der Dienst die Sitzung
                        # bedient -- der Installer setzt so das Update-Gesicht,
                        # bevor er die Dienste anhaelt (Roadmap, Update-Anzeige).
                        name = str(q.get("name", "")).strip()
                        if not name:
                            antwort({"ok": False, "fehler": "name fehlt"})
                        elif self.session.gesicht(name):
                            antwort({"ok": True, "gesicht": name})
                        else:
                            antwort({"ok": False,
                                     "fehler": f"Gesicht {name} nicht gesetzt"})
                    elif op in ("avatar_lesen", "avatar_setzen", "ausdruecke",
                                "vorschau"):
                        # Avatar-Einstellungen und Vorschau (DESIGN, Regel
                        # „Avatar-Einstellungen"). Der Dienst ist der einzige
                        # Schreiber; das Gateway fragt hier und prueft vorher das
                        # Recht. Ohne Bruecke wird der Grund genannt, nicht die
                        # Vorgabe gezeigt.
                        bruecke = getattr(self.session, "avatar_bruecke", None)
                        if bruecke is None:
                            antwort({"ok": False,
                                     "fehler": "keine Avatar-Bruecke — ohne Dienst "
                                               "keine Einstellungen"})
                            continue
                        if op == "avatar_lesen":
                            antwort({"ok": True, "avatar": bruecke.avatar_lesen()})
                        elif op == "ausdruecke":
                            antwort({"ok": True,
                                     "ausdruecke": bruecke.ausdruecke()})
                        elif op == "vorschau":
                            name = str(q.get("name") or "").strip()
                            if not name:
                                antwort({"ok": False, "fehler": "name fehlt"})
                            else:
                                antwort(bruecke.vorschau(name))
                        else:
                            feld = str(q.get("feld") or "").strip()
                            ok, meldung = bruecke.avatar_setzen(feld, q.get("wert"))
                            antwort({"ok": ok, "meldung": meldung,
                                     "avatar": bruecke.avatar_lesen()
                                     if ok else None})
                    elif op in ("kostenpause_lesen", "kostenpause_setzen"):
                        # Kostenpause (DESIGN „Kostenpause"): Der Dienst
                        # besitzt die Ablage, das Gateway reicht durch. Ohne
                        # Bruecke wird der Grund genannt, nicht die Vorgabe.
                        bruecke = getattr(self.session, "kostenpause_bruecke", None)
                        if bruecke is None:
                            antwort({"ok": False,
                                     "fehler": "keine Kostenpause-Bruecke — ohne "
                                               "Dienst keine Ablage"})
                            continue
                        if op == "kostenpause_lesen":
                            stand = bruecke.kostenpause_lesen()
                            if stand is None:
                                antwort({"ok": False,
                                         "fehler": "keine Kostenpause eingerichtet"})
                            else:
                                antwort({"ok": True, "kostenpause": stand})
                        else:
                            antwort(bruecke.kostenpause_setzen(
                                str(q.get("feld") or "").strip(), q.get("wert")))
                    elif op in ("audio_lesen", "audio_setzen"):
                        # Audio-Einstellungen (DESIGN, Regel „Einstellungen am
                        # Gerät"): Mikrofon und Lautsprecher samt Lautstärke.
                        # Geschaltet wird beim Dienst, der den Schalter besitzt.
                        bruecke = getattr(self.session, "audio_bruecke", None)
                        if bruecke is None:
                            antwort({"ok": False,
                                     "fehler": "keine Audio-Bruecke — ohne Dienst "
                                               "keine Audio-Einstellungen"})
                            continue
                        if op == "audio_lesen":
                            antwort({"ok": True, "audio": bruecke.audio_lesen()})
                        else:
                            feld = str(q.get("feld") or "").strip()
                            antwort(bruecke.audio_setzen(
                                feld, q.get("wert"), str(q.get("was") or "")))
                    elif op == "led":
                        # Abschluss des Installers auf die LED legen. Der Dienst
                        # haelt die Pins -- der Installer kann das Panel nicht
                        # selbst anfassen, wenn er nichts zu tun hatte.
                        zustand = str(q.get("zustand", "")).strip()
                        # **Nur lesen**: ohne quelle und ohne zustand werden nur die
                        # Tastgrade zurueckgegeben und nichts gesetzt. Sonst startet
                        # jede Messabfrage das Muster bei t=0 und man misst
                        # Anfangsphasen statt einer Folge (am 26.11. passiert).
                        if not zustand and not str(q.get("quelle", "") or "").strip():
                            stand = getattr(self.session, "led_stand", None)
                            antwort({"ok": True, "nur_lesen": True,
                                     "tastgrade": stand() if stand else []})
                            continue
                        sekunden = float(q.get("sekunden", 3) or 3)
                        bruecke = getattr(self.session, "led_melden", None)
                        if bruecke is None:
                            antwort({"ok": False, "fehler": "keine LED-Bruecke"})
                        else:
                            qq = str(q.get("quelle", "") or "")
                            mm = str(q.get("muster", "") or "")
                            if not bruecke(zustand, sekunden, quelle=qq, muster=mm):
                                antwort({"ok": False,
                                         "fehler": f"LED {qq or zustand!r} nicht gesetzt"})
                                continue
                            stand = getattr(self.session, "led_stand", None)
                            antwort({"ok": True, "quelle": qq or "installer",
                                     "muster": mm or "",
                                     "tastgrade": stand() if stand else []})
                    elif op == "anmelden":
                        seit = int(q.get("seit", 0))
                        angemeldet.append(abo)
                        rest = self.session.subscribe(abo, seit)
                        antwort({"ok": True, "nr": self.session.nr})
                        for ev in rest:
                            abo(ev)
                        threading.Thread(target=schreiber, daemon=True).start()
                    elif op == "neu":
                        tuer = str(q.get("tuer") or "").strip()
                        if not tuer:
                            antwort({"ok": False, "fehler": "tuer nötig"})
                            continue
                        sid = self.session.neu(tuer, str(q.get("titel") or ""))
                        antwort({"ok": True, "sitzung": sid})
                    elif op == "archivieren":
                        tuer = str(q.get("tuer") or "").strip()
                        if not tuer:
                            antwort({"ok": False, "fehler": "tuer noetig"})
                            continue
                        alt = self.session.archivieren(tuer)
                        antwort({"ok": bool(alt), "sitzung": alt})
                    elif op == "befehle":
                        try:
                            antwort({"ok": True, "befehle": self.session.befehle()})
                        except Exception as exc:          # noqa: BLE001
                            antwort({"ok": False, "fehler": str(exc)})
                    elif op == "shell":
                        try:
                            r = self.session.shell(str(q.get("befehl") or ""))
                        except Exception as exc:          # noqa: BLE001
                            antwort({"ok": False, "fehler": str(exc)})
                            continue
                        antwort({"ok": "fehler" not in r, **r})
                    elif op == "dateien":
                        try:
                            antwort({"ok": True,
                                     "dateien": self.session.dateien(
                                         str(q.get("q") or ""))})
                        except Exception as exc:          # noqa: BLE001
                            antwort({"ok": False, "fehler": str(exc)})
                    elif op == "kontext":
                        try:
                            antwort({"ok": True, **self.session.kontext()})
                        except Exception as exc:          # noqa: BLE001
                            antwort({"ok": False, "fehler": str(exc)})
                    elif op == "verdichte":
                        try:
                            r = self.session.verdichten_verlauf()
                        except Exception as exc:          # noqa: BLE001
                            antwort({"ok": False, "fehler": str(exc)})
                            continue
                        antwort({"ok": True, **r})
                    elif op == "verdichten":
                        try:
                            r = self.session.verdichten()
                        except Exception as exc:          # noqa: BLE001
                            antwort({"ok": False, "fehler": str(exc)})
                            continue
                        antwort({"ok": True, **r})
                    elif op == "suchen":
                        abl = self.session.ablage
                        if abl is None:
                            antwort({"ok": False, "fehler": "keine Ablage"})
                            continue
                        try:
                            treffer = abl.suchen(str(q.get("begriff") or ""),
                                                 q.get("max") or 20)
                        except Exception as exc:          # noqa: BLE001
                            antwort({"ok": False, "fehler": str(exc)})
                            continue
                        antwort({"ok": True, "treffer": treffer})
                    elif op == "wechseln":
                        tuer = str(q.get("tuer") or "").strip()
                        if not tuer or self.session.ablage is None:
                            antwort({"ok": False, "fehler": "tuer nötig / keine Ablage"})
                            continue
                        try:
                            neu = self.session.wechseln(str(q.get("uebergabe") or ""), tuer)
                        except Exception as exc:              # noqa: BLE001
                            antwort({"ok": False, "fehler": str(exc)})
                            continue
                        antwort({"ok": True, "sitzung": neu})
                    elif op == "sitzungen":
                        if self.session.ablage is None:
                            antwort({"ok": False, "fehler": "keine Ablage"})
                        else:
                            antwort({"ok": True, **self.session.ablage.sitzungen()})
                    elif op == "lesen":
                        sid = str(q.get("sitzung") or "")
                        try:
                            # Nur das Stück, nicht der ganze Verlauf (14.11.):
                            # rückwärts lesen und zählen, ohne alle Einträge zu
                            # bauen. Gleiche Auswahl wie ``seite`` (dort steht sie
                            # als Vertrag, hier ist sie die Umsetzung).
                            # Lokal verengen: `ablage` ist "Ablage | None",
                            # und ty verfolgt das nicht durch den Zweig.
                            abl = self.session.ablage
                            if abl is None:
                                antwort({"ok": False,
                                         "fehler": "keine Ablage -- kein Verlauf"})
                                continue
                            stueck = abl.lesen_seite(
                                sid, q.get("max"), q.get("vor"))
                            gesamt = abl.anzahl(sid)
                            antwort({"ok": True, "gesamt": gesamt,
                                     "eintraege": stueck})
                        except Exception as exc:              # noqa: BLE001
                            antwort({"ok": False, "fehler": str(exc)})
                    elif op == "neustart":
                        # **Sich selbst neu starten** (smilez, 29.11.2026:
                        # „die Dienste haben doch jeweils selbst eigene
                        # Sockets -- reicht der nicht fuer einen Neustart?").
                        # Antwort geht raus, dann beendet sich der Dienst mit
                        # einem Code ausserhalb von 0 und 2: die Unit hat
                        # `Restart=on-failure`, und 2 ist von der Wiederholung
                        # ausgenommen. 0 waere "sauber beendet" -- dann bliebe
                        # der Dienst aus, was genau das Gegenteil des Auftrags
                        # waere.
                        antwort({"ok": True, "neustart": True})
                        try:
                            f.close()
                        except Exception:                      # noqa: BLE001
                            pass
                        # Kurz warten, damit die Antwort beim Gegenueber ist,
                        # bevor der Prozess verschwindet.
                        time.sleep(0.2)
                        os._exit(NEUSTART_CODE)
                    elif op == "acp_prompt":
                        # ACP verlangt eine ANTWORT auf session/prompt
                        # (stopReason) und meldet unterwegs session/update.
                        # Der Weg ist deshalb derselbe wie bei SSH: ein
                        # blockierender Aufruf ueber den vorhandenen Socket --
                        # kein zweiter Verlauf, kein eigener Dienst.
                        # Die Frist ist die des Turns; ist der Dienst still,
                        # antwortet er hier nicht und das Gateway meldet das.
                        tuer = str(q.get("tuer") or "").strip()
                        text = str(q.get("text") or "").strip()
                        if not tuer or not text:
                            antwort({"ok": False, "fehler": "tuer und text noetig"})
                            continue
                        wahl2 = {k: str(q.get(k)).strip()
                                 for k in ("anbieter", "modell", "denken")
                                 if str(q.get(k) or "").strip()}
                        # Der Turn laeuft in einem Thread, waehrend dessen
                        # Ereignisse hier als Zwischenzeilen rausgehen: ACP
                        # will Fortschritt sehen (session/update), nicht nur
                        # die Antwort am Ende. Die Endzeile ist wie bei jeder
                        # anderen Op ein Objekt mit ok/fehler -- der Client
                        # liest bis dahin.
                        _q: "queue.Queue[dict | None]" = queue.Queue()

                        def _abo(ev: dict) -> bool:
                            _q.put(ev)
                            return True

                        self.session.subscribe(_abo)
                        _ergebnis: dict = {}

                        def _turn() -> None:
                            try:
                                _ergebnis["turn"] = self.session.ask(
                                    text, self._kanal(tuer), str(q.get("ref") or ""),
                                    **wahl2)
                            except Exception as exc:      # noqa: BLE001
                                _ergebnis["fehler"] = exc
                            finally:
                                _q.put(None)

                        threading.Thread(target=_turn, daemon=True,
                                         name="acp-turn").start()
                        while True:
                            _ev = _q.get()
                            if _ev is None:
                                break
                            antwort({"art": "update", "ereignis": _ev})
                        self.session.unsubscribe(_abo)
                        if "fehler" in _ergebnis:
                            exc = _ergebnis["fehler"]
                            log.exception("acp_prompt scheiterte", exc_info=exc)
                            antwort({"ok": False,
                                     "fehler": f"acp_prompt scheiterte: "
                                               f"{type(exc).__name__}: {exc}"})
                        else:
                            turn = _ergebnis["turn"]
                            antwort({"ok": True,
                                     "text": turn.text,
                                     "anbieter": turn.provider,
                                     "modell": turn.model,
                                     "auftraege": turn.tool_calls})
                    elif op == "frage":
                        tuer = str(q.get("tuer") or "").strip()
                        text = str(q.get("text") or "").strip()
                        if not tuer or not text:
                            antwort({"ok": False, "fehler": "tuer und text nötig"})
                            continue
                        ziel = str(q.get("sitzung") or HAUPT)
                        # Türen kennen nur „haupt“; eine ältere ID (auch die
                        # frühere Hauptsitzung) wird umgeleitet (Regel 5s).
                        umgeleitet = ziel not in (HAUPT, self.session.hauptsitzung())
                        if umgeleitet:
                            self.session.emit("umgeleitet", tuer,
                                              f"Eingabe an {ziel} "
                                              "→ Hauptsitzung")
                        antwort({"ok": True, "umgeleitet": umgeleitet})
                        # Die Wahl der Tuer (Anbieter/Modell/Denkstufe) geht mit
                        # -- fehlt sie, gilt die Reihenfolge des Anbieters (5h).
                        wahl = {k: str(q.get(k)).strip()
                                for k in ("anbieter", "modell", "denken")
                                if str(q.get(k) or "").strip()}
                        threading.Thread(
                            target=self.session.ask,
                            args=(text, self._kanal(tuer), str(q.get("ref") or "")),
                            kwargs=wahl,
                            daemon=True,
                            name="sitzung-frage").start()
                    else:
                        antwort({"ok": False, "fehler": f"unbekannte op {op!r}"})
                except Exception as exc:              # noqa: BLE001 — Auskunft statt toter Verbindung
                    # Ein Fehler in einer Bruecke (falsche Signatur, TypeError) lief
                    # frueher aus der Schleife heraus: der Client bekam gar keine
                    # Antwort und hielt den Dienst fuer tot. Jetzt kommt der Grund.
                    log.exception("Auftrag %r scheiterte", op)
                    antwort({"ok": False,
                             "fehler": f"{op!r} scheiterte: {type(exc).__name__}: {exc}"})
        except OSError:
            pass
        finally:
            for a in angemeldet:
                self.session.unsubscribe(a)
            zu.set()
            try:
                c.close()
            except OSError:
                pass
