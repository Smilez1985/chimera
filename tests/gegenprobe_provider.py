"""Gegenprobe zu `tests/test_provider.py` — die Ollama-Fehlermeldung (17.12.2026).

Zusage: Antwortet Ollama mit HTTP 200 und einem Dokument {"error": "..."} OHNE
"message", muss der Anbieter den Fehlertext MELDEN ("Ollama: ...") und nicht
"leere Antwort" sagen. Gemessen 17.12.2026 an vier Fehlschlägen im Web-Chat.

Die Verfälschung nimmt die Prüfung aus `provider/ollama.py`; der Test muss rot
werden. Geprüft wird in einer KOPIE des Baums — das kopierte test_provider.py
nimmt sein ROOT aus seinem eigenen Ort, der echte Baum bleibt unberührt.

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
ANKER = '        if data.get("error"):\n            raise LLMError("Ollama: %s" % data["error"])\n'


def lauf(verfaelschen: bool) -> tuple[int, str]:
    d = Path(tempfile.mkdtemp(prefix="gp-provider-"))
    try:
        shutil.copytree(ROOT / "src", d / "src")
        (d / "tests").mkdir()
        shutil.copy2(HIER / "test_provider.py", d / "tests" / "test_provider.py")
        if verfaelschen:
            p = d / OLLAMA
            s = p.read_text(encoding="utf-8")
            if s.count(ANKER) != 1:
                return 2, "Anker nicht eindeutig (%d Treffer)" % s.count(ANKER)
            p.write_text(s.replace(ANKER, "", 1), encoding="utf-8")
        r = subprocess.run([sys.executable, str(d / "tests" / "test_provider.py")],
                           capture_output=True, text=True, timeout=300)
        return r.returncode, (r.stdout or "") + (r.stderr or "")
    finally:
        shutil.rmtree(d, ignore_errors=True)


def main() -> int:
    rc, aus = lauf(False)
    if rc != 0:
        print("ROT  Grundlauf schon rot — Gegenprobe nicht aussagekräftig")
        print(aus[-800:])
        return 1
    print("ok   unverändert grün")

    rc, aus = lauf(True)
    if rc == 0:
        print("ROT  Verfälschte Fassung blieb grün — Zusage nicht geprüft")
        return 1
    if "error wird benannt" in aus or "nicht als error gemeldet" in aus:
        print("ok   rot an der erwarteten Stelle (error wird benannt)")
    else:
        print("ROT  rot, aber nicht an der erwarteten Stelle:")
        for z in aus.splitlines():
            if "FAIL" in z:
                print("      ", z.strip())
                break
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
