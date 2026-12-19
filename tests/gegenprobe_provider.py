"""Gegenprobe zu `tests/test_provider.py` — Ollama-Fehler und Denktext.

Zwei Zusagen werden je einmal verfälscht (in einer Kopie des Baums):

1. Antwortet Ollama mit HTTP 200 und `{"error": "..."}` OHNE `message`, muss
   der Anbieter den Fehlertext MELDEN ("Ollama: ..."), nicht "leere Antwort".
   (Gemessen 17.12.2026 an vier Fehlschlägen im Web-Chat.)
2. Ollamas `message.thinking` muss in `letzte_gedacht` ankommen — sonst steht
   im Verlauf nie `gedacht` (19.12.2026: 0 Einträge in allen Sitzungen am Pi).

Jede Verfälschung muss den Test an der ERWARTETEN Stelle rot machen; der echte
Baum bleibt unberührt.

Aufruf: python3 tests/gegenprobe_provider.py
"""
from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HIER = Path(__file__).resolve().parent
ROOT = HIER.parent
OLLAMA = "src/chimera/provider/ollama.py"

# (Name, Anker, Ersatz, erwarteter roter Prüfpunkt)
MUTATIONEN = [
    ("error-wird-verschluckt",
     '        if data.get("error"):\n            raise LLMError("Ollama: %s" % data["error"])\n',
     "",
     "error wird benannt"),
    ("denktext-geht-verloren",
     '        self.letzte_gedacht = str((data.get("message") or {}).get("thinking") or "")\n',
     "",
     "Denktext kommt im Anbieter an"),
]


def lauf(verfaelschung: tuple[str, str] | None) -> tuple[int, str]:
    d = Path(tempfile.mkdtemp(prefix="gp-provider-"))
    try:
        shutil.copytree(ROOT / "src", d / "src")
        (d / "tests").mkdir()
        shutil.copy2(HIER / "test_provider.py", d / "tests" / "test_provider.py")
        if verfaelschung is not None:
            _name, anker, ersatz, _erwartet = verfaelschung
            p = d / OLLAMA
            s = p.read_text(encoding="utf-8")
            if s.count(anker) != 1:
                return 2, "Anker nicht eindeutig (%d Treffer)" % s.count(anker)
            p.write_text(s.replace(anker, ersatz, 1), encoding="utf-8")
        r = subprocess.run([sys.executable, str(d / "tests" / "test_provider.py")],
                           capture_output=True, text=True, timeout=300)
        return r.returncode, (r.stdout or "") + (r.stderr or "")
    finally:
        shutil.rmtree(d, ignore_errors=True)


def main() -> int:
    rc, aus = lauf(None)
    if rc != 0:
        print("ROT  Grundlauf schon rot — Gegenprobe nicht aussagekräftig")
        print(aus[-800:])
        return 1
    print("ok   unverändert grün")

    fehler = 0
    for mut in MUTATIONEN:
        name = mut[0]
        erwartet = mut[3]
        rc, aus = lauf(mut)
        if rc == 0:
            print("ROT  %s: verfälschte Fassung blieb grün — Zusage nicht geprüft" % name)
            fehler += 1
        elif erwartet in aus or ("FAIL" in aus and "nicht als error gemeldet" in aus):
            print("ok   %s: rot an der erwarteten Stelle (%s)" % (name, erwartet))
        else:
            print("ROT  %s: rot, aber nicht an der erwarteten Stelle" % name)
            for z in aus.splitlines():
                if "FAIL" in z:
                    print("       ", z.strip())
                    break
            fehler += 1
    return 1 if fehler else 0


if __name__ == "__main__":
    raise SystemExit(main())
