"""Der Weg fuer ACP: ein blockierender Zug ueber den vorhandenen Socket.

Warum es diesen Test gibt
-------------------------
Die ACP-Tuer soll genauso angebunden sein wie die SSH-Tuer: ein Aufruf, der
auf die Antwort wartet, mit Freigabe davor -- kein zweiter Verlauf, kein
eigener Dienst. Der Op `acp_prompt` im Sitzungs-Socket ist dieser Weg.

Geprueft wird die **Naht**: dass der Op antwortet, dass er den Text des Turns
zurueckgibt (nicht nur "ok"), und dass er bei fehlenden Feldern benennt, was
fehlt. Was der Agent tut, prueft test_agent.py.
"""

from __future__ import annotations

import json
import socket
import sys
import tempfile
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

PASS = FAIL = 0


def ok(m: str) -> None:
    global PASS
    PASS += 1
    print(f"  ok    {m}")


def bad(m: str) -> None:
    global FAIL
    FAIL += 1
    print(f"  FAIL  {m}")


def frage(sock: str, auftrag: dict, frist: float = 5.0) -> dict:
    s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    s.settimeout(frist)
    s.connect(sock)
    s.sendall((json.dumps(auftrag) + "\n").encode())
    puffer = b""
    while b"\n" not in puffer:
        teil = s.recv(65536)
        if not teil:
            break
        puffer += teil
    s.close()
    return json.loads(puffer.split(b"\n")[0].decode() or "{}")


class Attrappe:
    """Nimmt den Auftrag an und gibt einen Turn-artigen Wert zurueck."""

    gesehen: list = []

    def subscribe(self, f, seit=0):
        return []

    def unsubscribe(self, f):
        pass

    def emit(self, art, tuer="", text="", ref=""):
        # Der Op meldet Fortschritt ueber den Strom; hier reicht, dass die
        # Naht nicht an der fehlenden Methode scheitert.
        return {"nr": 0, "art": art, "tuer": tuer, "text": text}

    def ask(self, text, kanal=None, ref="", **wahl):
        Attrappe.gesehen.append((text, kanal, ref, wahl))

        class T:
            provider = "attrappe"
            model = "m1"
            tool_calls = 0

        t = T()
        # Nach der Klasse zuweisen: im Klassenrumpf ist die aeussere Variable
        # nicht sichtbar (eigener Namensraum).
        t.text = f"Antwort auf {text}"
        return t


def main() -> int:
    print("== ACP-Weg ueber den Sitzungs-Socket ==")
    from chimera.sitzung_socket import SitzungsServer

    d = tempfile.mkdtemp(prefix="acp-naht.")
    pfad = str(Path(d) / "s.sock")
    b = SitzungsServer(Attrappe(), pfad)  # type: ignore[arg-type]
    b.start()
    for _ in range(60):
        if Path(pfad).exists():
            break
        time.sleep(0.05)

    a = frage(pfad, {"op": "acp_prompt"})
    if a.get("fehler"):
        ok("ohne tuer/text: benannt")
    else:
        bad(f"ohne tuer/text: keine Meldung ({a!r})")

    a = frage(pfad, {"op": "acp_prompt", "tuer": "acp", "text": "Hallo"})
    if a.get("ok") is True and a.get("text") == "Antwort auf Hallo":
        ok("Antwort traegt den Text des Turns")
    else:
        bad(f"Antwort ohne Text: {a!r}")

    frage(pfad, {"op": "acp_prompt", "tuer": "acp", "text": "x",
                 "anbieter": "deepseek"})
    if Attrappe.gesehen and Attrappe.gesehen[-1][3].get("anbieter") == "deepseek":
        ok("Wahl (Anbieter) geht mit")
    else:
        bad("Wahl ging verloren")

    print(f"\nErgebnis: {PASS} ok, {FAIL} fehlgeschlagen")
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
