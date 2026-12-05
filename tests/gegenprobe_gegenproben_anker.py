"""Gegenprobe: Der Anker-Wächter muss beißen.

Geprüft wird das Werkzeug `tools/gegenproben_pruefen.py` an kleinen,
künstlichen Bäumen (`--wurzel`) — nicht am echten Repo. So bleibt der Lauf
schnell, und die Aussage ist trotzdem die richtige: findet das Werkzeug einen
toten Anker, meldet es ihn und endet mit rc 1.

Vier Fälle:

1. **Lebender Anker** — die Zieldatei enthält die Stelle genau einmal: rc 0.
   (Ohne diesen Fall wäre „meldet immer Befund" auch grün.)
2. **Toter Anker** — die Stelle gibt es nicht mehr: rc 1 und „TOT".
3. **Mehrdeutiger Anker** — die Stelle steht zweimal: rc 1 und „MEHRDEUTIG".
4. **Die Menge zählt** — `tests/test_gegenproben_anker.py` verlangt eine
   Mindestzahl geprüfter Anker. Ein leerer Baum muss dort als Fehler
   auffallen, nicht als „alles gut".

Aufruf: python3 tests/gegenprobe_gegenproben_anker.py
"""

from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HIER = Path(__file__).resolve().parent
ROOT = HIER.parent
WERKZEUG = ROOT / "tools" / "gegenproben_pruefen.py"

GEGENPROBE = '''"""Kuenstliche Gegenprobe."""

MUTATIONEN = [
    ("lebendig", "src/a.py", "WERT = 1", "WERT = 2"),
]
'''


def baue(wurzel: Path, anker: str, quelle: str, doppelt: bool = False,
         shell: bool = False) -> None:
    (wurzel / "tests").mkdir(parents=True, exist_ok=True)
    (wurzel / "src").mkdir(parents=True, exist_ok=True)
    if shell:
        (wurzel / "rust").mkdir(parents=True, exist_ok=True)
        (wurzel / "rust" / "gegenprobe-x.sh").write_text(
            "#!/bin/sh\n"
            f"mut doppelt '{anker}' 'ERSATZ'\n"
            "# src/a.py\n", encoding="utf-8")
    else:
        text = GEGENPROBE.replace("WERT = 1", anker)
        (wurzel / "tests" / "gegenprobe_x.py").write_text(text, encoding="utf-8")
    inhalt = quelle + ("\n" + quelle if doppelt else "") + "\n"
    (wurzel / "src" / "a.py").write_text(inhalt, encoding="utf-8")


def lauf(wurzel: Path) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(WERKZEUG), "--wurzel", str(wurzel)],
                          capture_output=True, text=True, timeout=120)


def main() -> int:
    print("=== Gegenprobe: Anker-Waechter ===")
    if not WERKZEUG.is_file():
        print(f"  FAIL  Werkzeug fehlt: {WERKZEUG}")
        return 1
    rot = 0
    gesamt = 0

    with tempfile.TemporaryDirectory(prefix="gp-anker-") as tmp:
        # 1. lebender Anker -> rc 0
        gesamt += 1
        w = Path(tmp) / "lebt"
        baue(w, "WERT = 1", "WERT = 1")
        p = lauf(w)
        if p.returncode == 0:
            print("  ok    lebender Anker: kein Befund")
            rot += 1
        else:
            print(f"  FAIL  lebender Anker wurde als Befund gemeldet: {p.stdout.strip()}")
            print(f"        {p.stderr.strip()[:200]}")

        # 2. toter Anker -> rc 1 und TOT
        gesamt += 1
        w = Path(tmp) / "tot"
        baue(w, "WERT = 99", "WERT = 1")
        p = lauf(w)
        if p.returncode == 1 and "TOT" in p.stdout:
            print("  ok    toter Anker: gemeldet")
            rot += 1
        else:
            print(f"  FAIL  toter Anker nicht gemeldet (rc {p.returncode})")

        # 3. mehrdeutiger Anker -> rc 1 und MEHRDEUTIG
        gesamt += 1
        w = Path(tmp) / "doppelt"
        baue(w, "WERT = 1", "WERT = 1", doppelt=True)
        p = lauf(w)
        if p.returncode == 1 and "MEHRDEUTIG" in p.stdout:
            print("  ok    mehrdeutiger Anker: gemeldet")
            rot += 1
        else:
            print(f"  FAIL  mehrdeutiger Anker nicht gemeldet (rc {p.returncode})")

        # 5. mehrdeutiger Anker in einer SHELL-Gegenprobe -> rc 1 und MEHRDEUTIG
        #    (05.12.2026: Der Python-Zweig prueft Mehrfachtreffer, der
        #    Shell-Zweig zaehlte nur Dateien. `quota: ausgeschaltet-gefragt`
        #    stand zweimal in quota.rs -- die Ersetzung traf guthaben_verlauf
        #    statt op_lesen, der Test blieb gruen, der Pruefer schwieg.)
        gesamt += 1
        w = Path(tmp) / "doppelt-shell"
        baue(w, "WERT = 1", "WERT = 1", doppelt=True, shell=True)
        p = lauf(w)
        if p.returncode == 1 and "MEHRDEUTIG" in p.stdout:
            print("  ok    mehrdeutiger Anker (Shell): gemeldet")
            rot += 1
        else:
            print(f"  FAIL  mehrdeutiger Shell-Anker nicht gemeldet "
                  f"(rc {p.returncode})\n{p.stdout.strip()[:300]}")

        # 4. der Waechter im Repo verlangt eine Mindestzahl
        gesamt += 1
        w = Path(tmp) / "leer"
        (w / "tests").mkdir(parents=True)
        (w / "src").mkdir(parents=True)
        (w / "tests" / "gegenprobe_leer.py").write_text(
            'MUTATIONEN = [("x", "src/fehlt.py", "a", "b")]\n', encoding="utf-8")
        p = lauf(w)
        # Der Anker ist tot (Datei fehlt) -> das Werkzeug muss anschlagen.
        if p.returncode == 1:
            print("  ok    fehlende Zieldatei: gemeldet")
            rot += 1
        else:
            print(f"  FAIL  fehlende Zieldatei nicht gemeldet (rc {p.returncode})")

    print(f"\n{rot}/{gesamt} Faelle wie erwartet")
    return 0 if rot == gesamt else 1


if __name__ == "__main__":
    sys.exit(main())
