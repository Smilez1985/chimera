"""Gegenprobe: Das Telegram-Modul meldet einen Fehler als Erfolg.

Zwei Verfälschungen an einer Kopie von `telegram.js`
(`CHIMERA_TELEGRAM_JS`), beide bilden den Zustand VOR dem Befund vom
25.11.2026 nach:

1. **`fehlerText` liefert immer ""** — genau das Verhalten von vorher: ein
   400 („Telegram nimmt diesen Token nicht an") erreichte den Nutzer nie,
   der Reiter sagte „Angenommen: @?".
2. **Nur der Status zählt** — dann fiele `{ok: false, fehler: …}` ohne Status
   durch, also jede Ablehnung im Rumpf. Die Prüfung muss beide Wege kennen.

Aufruf: python3 tests/gegenprobe_telegram_modul.py
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HIER = Path(__file__).resolve().parent
ROOT = HIER.parent
JS = HIER / "js" / "telegram_modul.mjs"
# Das Telegram-Modul ist am 25.11. in "Schluesselverwaltung" aufgegangen
# (schluessel.js, Reiter Telegram). Der JS-Test zieht seitdem diese Datei --
# die Gegenprobe zeigte noch auf `module/telegram/telegram.js`, die es nicht
# mehr gibt, und meldete deshalb "schon die unveraenderte Datei faellt durch".
# Ein Pfad, den es nicht gibt, ist kein "misst nichts", sondern ein Befund.
QUELLE = ROOT / "rust/crates/gateway/web/module/schluessel/schluessel.js"

VERFAELSCHUNGEN = [
    (
        "jede Antwort gilt als Erfolg (alter Zustand)",
        '    if (!r || typeof r !== "object") return "Keine Antwort vom Gateway.";',
        '    return "";',
    ),
    (
        "nur der HTTP-Status zählt, nicht der Rumpf",
        "    if (r.ok === false || r.fehler) return r.fehler || \"Das Gateway hat abgelehnt.\";",
        '    if (false) return r.fehler || "";',
    ),
    (
        "der POST-Rumpf geht verloren (koerper statt body)",
        '    return this.api(pfad, { method: "POST", body: JSON.stringify(koerper || {}) });',
        '    return this.api(pfad, { method: "POST", koerper: koerper || {} });',
    ),
]


def lauf(datei: Path) -> int:
    env = dict(os.environ, CHIMERA_TELEGRAM_JS=str(datei))
    p = subprocess.run([os.environ.get("NODE", "node"), str(JS)],
                       capture_output=True, text=True, env=env, timeout=120)
    return p.returncode


def main() -> int:
    if not shutil.which(os.environ.get("NODE", "node")):
        print("uebersprungen: node nicht vorhanden -- nicht geprueft")
        return 0
    print("=== Gegenprobe: Telegram-Modul muss Fehler als Fehler melden ===")
    if lauf(QUELLE) != 0:
        print("  FAIL  schon die unveraenderte Datei faellt durch -- Gegenprobe misst nichts")
        return 1
    gescheitert = 0
    with tempfile.TemporaryDirectory() as tmp:
        for i, (name, alt, neu) in enumerate(VERFAELSCHUNGEN):
            text = QUELLE.read_text()
            if alt not in text:
                print(f"  FAIL  Verfaelschung {i + 1} greift nicht ({name}): Stelle fehlt")
                gescheitert += 1
                continue
            ziel = Path(tmp) / f"telegram-{i}.js"
            ziel.write_text(text.replace(alt, neu, 1))
            rc = lauf(ziel)
            if rc == 0:
                print(f"  FAIL  Verfaelschung {i + 1} blieb gruen ({name})")
                gescheitert += 1
            else:
                print(f"  ok    Verfaelschung {i + 1} wird erkannt ({name})")
    if gescheitert:
        print(f"  FAIL  {gescheitert} Verfaelschung(en) wurden nicht erkannt")
        return 1
    print("  0 FAIL")
    return 0


if __name__ == "__main__":
    sys.exit(main())
