#!/usr/bin/env python3
"""`pytest` sammelt hier nichts ein — und stürzt dabei nicht ab.

Befund F5 der Durchsicht vom 04.10.2026: Die Testdateien sind Skripte, die
auf Modulebene ``sys.exit()`` rufen. ``pytest tests`` führte sie beim
Einsammeln aus und endete mit ``INTERNALERROR … SystemExit: 0`` — für jeden,
der das Projekt zum ersten Mal aufmacht, sah das nach einem kaputten Projekt
aus.

Behoben über ``conftest.py`` (``collect_ignore_glob``) statt über 64
umgebaute Dateien: pytest ist hier nicht der Läufer, ``docs/CI.md`` sagt das
auch. Geprüft wird deshalb der **Aufruf**, den ein Leser tippt, nicht die
Absicht im Kommentar.

Grenze, die dazugehört: ``pytest tests/test_agent.py`` (Datei ausdrücklich
genannt) importiert sie weiterhin — so arbeitet pytest, ein ausdrücklich
genanntes Argument schlägt jede Ignorier-Regel. Das ist kein Fehler, und der
Test behauptet es auch nicht.

Gegenprobe: ``tests/gegenprobe_pytest_sammler.py``.
"""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = Path(os.environ.get("CHIMERA_SRC") or ROOT / "src")

PASS = FAIL = 0


def ok(m: str) -> None:
    global PASS
    PASS += 1
    print(f"  ok    {m}")


def bad(m: str) -> None:
    global FAIL
    FAIL += 1
    print(f"  FAIL  {m}")


def check(m: str, got, want) -> None:
    ok(m) if got == want else bad(f"{m} — erwartet {want!r}, bekam {got!r}")


print("== F5: pytest sammelt die Skripte nicht ein")

# Das Quellverzeichnis der Gegenprobe zählt nicht: geprüft wird das Projekt,
# in dem conftest.py liegt.
PROJEKT = ROOT

try:
    import pytest  # noqa: F401
except ImportError:  # pragma: no cover - in der CI vorhanden
    print("  (übersprungen: pytest ist nicht installiert — kein stiller Erfolg)")
    sys.exit(0)

conftest = PROJEKT / "conftest.py"
check("conftest.py liegt im Projektwurzelverzeichnis", conftest.is_file(), True)
# Der Inhalt wird absichtlich NICHT geprueft: ein Textvergleich waere
# gruen, sobald das Wort dasteht, auch wenn es nichts bewirkt. Geprueft
# wird das Verhalten (unten).

# Der Aufruf, den ein Leser tippt.
with tempfile.TemporaryDirectory() as td:
    r = subprocess.run(
        [sys.executable, "-m", "pytest", "tests", "-q", "--no-header",
         "-p", "no:cacheprovider"],
        cwd=str(PROJEKT), capture_output=True, text=True, timeout=300,
        env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"),
    )
    aus = r.stdout + r.stderr
    ok("`pytest tests` ohne INTERNALERROR") if "INTERNALERROR" not in aus else bad(
        "pytest endet mit INTERNALERROR:\n" + aus[-500:])
    # 0 = alles grün, 5 = nichts eingesammelt. Beides ist in Ordnung; ein
    # Absturz (2, 3 oder 4) nicht.
    ok(f"`pytest tests` endet mit rc={r.returncode} (0 oder 5)") if r.returncode in (
        0, 5) else bad(f"pytest rc={r.returncode}:\n" + aus[-500:])
    ok("pytest meldet 'no tests ran' statt eines Fehlers") if "no tests ran" in aus else bad(
        "pytest sagt nicht, dass es nichts gesammelt hat:\n" + aus[-300:])

print(f"\nErgebnis: {PASS} ok, {FAIL} fehlgeschlagen")
sys.exit(1 if FAIL else 0)
