#!/usr/bin/env python3
"""Sitzungs-Attrappe fuer den ACP-TCK-Lauf: beantwortet `acp_prompt`.

Wird nur fuer den Prueflauf gebraucht (kein Modell). Op `acp_prompt`:
eine Zwischenzeile (`art: update`) und die Endzeile (`ok`) mit Text.
Die Antwort kommt um `--verzoegerung` Sekunden spaeter, damit ein
`session/cancel` waehrend des Zuges ankommen kann.
"""
import argparse
import json
import os
import socket
import threading
import time

def bedienen(c, verzoegerung):
    f = c.makefile("rwb", buffering=0)
    try:
        zeile = f.readline()
        if not zeile:
            return
        q = json.loads(zeile)
        op = q.get("op")
        if op == "ping":
            f.write((json.dumps({"ok": True, "nr": 0}) + "\n").encode())
            return
        if op != "acp_prompt":
            f.write((json.dumps({"ok": False, "fehler": f"unbekannter Op {op}"}) + "\n").encode())
            return
        if verzoegerung:
            time.sleep(verzoegerung)
        f.write((json.dumps({"art": "update",
                             "ereignis": {"art": "zustand", "text": "denkt"}}) + "\n").encode())
        f.write((json.dumps({"ok": True, "text": "Antwort der Attrappe",
                             "anbieter": "attrappe", "modell": "attrappe",
                             "auftraege": 0}) + "\n").encode())
    except Exception:
        pass
    finally:
        try:
            c.close()
        except Exception:
            pass

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("pfad")
    ap.add_argument("--verzoegerung", type=float, default=0.0)
    a = ap.parse_args()
    if os.path.exists(a.pfad):
        os.unlink(a.pfad)
    s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    s.bind(a.pfad)
    os.chmod(a.pfad, 0o660)
    s.listen(16)
    while True:
        c, _ = s.accept()
        threading.Thread(target=bedienen, args=(c, a.verzoegerung), daemon=True).start()

if __name__ == "__main__":
    main()
