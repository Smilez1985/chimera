"""JS-Wächter: Das Telegram-Modul erkennt einen Fehler des Gateways.

Befund smilez (25.11.2026): *„ich trage den token richtig ein, es passiert
nix … kommt nur @?"*. Das Modul meldete „Angenommen: @?" auch dann, wenn das
Gateway den Token mit 400 abgelehnt hatte: `api()` in `rahmen.html` wirft bei
einem HTTP-Fehler nicht, es gibt `{status, ...rumpf}` zurück — der `catch`-Zweig
konnte nie greifen. Dasselbe Muster stand in Löschen, Erlaubte und Absender
holen; dort hieß ein Netzfehler „Keine Absender gefunden — schreib dem Bot
zuerst".

Geprüft wird die reine Auswertung `fehlerText` an der echten `telegram.js`.

Ohne `node` **übersprungen**, nicht grün.

Aufruf: python3 tests/test_telegram_modul_js.py
Gegenprobe: python3 tests/gegenprobe_telegram_modul.py
"""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

HIER = Path(__file__).resolve().parent
JS = HIER / "js" / "telegram_modul.mjs"


def main() -> int:
    node = shutil.which("node")
    print("=== Telegram-Modul: Fehler des Gateways wird als Fehler erkannt (JS) ===")
    if not node:
        print("  uebersprungen: node nicht vorhanden -- nicht geprueft")
        return 0
    if not JS.is_file():
        print(f"  FAIL  Testdatei fehlt: {JS}")
        return 1
    p = subprocess.run([node, str(JS)], capture_output=True, text=True, timeout=120)
    for zeile in (p.stdout or "").rstrip().splitlines():
        print(f"  {zeile.strip()}")
    if p.returncode != 0:
        if (p.stderr or "").strip():
            print(p.stderr.rstrip())
        print("  FAIL  das Modul meldet einen Fehler als Erfolg (oder umgekehrt)")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
