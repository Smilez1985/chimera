"""Speicherwacht: RAM-knapp wird gemeldet, bevor der OOM-Killer zuschlägt.

smilez, 25.11.2026: *„wir brauchen einen für RAM voll / oom Warner … echtes
RAM Verbrauch und ram durch ramdisk belegt getrennt"*. Diese Prüfung deckt den
**Warner** ab: den Zustand, die Schwelle und die Hysterese. Was ein Wächter
eingreifen darf (Prozess pausieren, Speicher freimachen, geordneter Neustart)
steht in DESIGN, Regel „Speicherwacht" und ist **nicht** hier gebaut.

Aufruf: python3 tests/test_speicherwacht.py
Gegenprobe: python3 tests/gegenprobe_speicherwacht.py
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(os.environ.get("CHIMERA_SRC") or ROOT / "src")))

from chimera.agent import face as facemod  # noqa: E402
from chimera.app import (  # noqa: E402
    HITZE_FREI_C, HITZE_KRITISCH_C, SPEICHER_FREI_MB, SPEICHER_WARN_MB,
    _mem_verfuegbar_mb, hitze_stufe, speicher_stufe)

PASS = FAIL = 0


def ok(m):
    global PASS
    PASS += 1
    print(f"  ok    {m}")


def bad(m):
    global FAIL
    FAIL += 1
    print(f"  FAIL  {m}")


def pruefe(ist, soll, was):
    if ist == soll:
        ok(f"{was}: {ist!r}")
    else:
        bad(f"{was}: {ist!r} (erwartet {soll!r})")


print("=== Der Zustand ist ein harter (bricht Haltezeiten) ===")
pruefe(facemod.STATE_MOODS["speicher"][0], "SPEICHER", "speicher -> SPEICHER")
pruefe("speicher" in facemod.HARD_STATES, True, "gilt als harter Zustand")

print("=== Schwellen und Hysterese ===")
pruefe(SPEICHER_WARN_MB < SPEICHER_FREI_MB, True, "Warn- unter der Frei-Schwelle")
pruefe(speicher_stufe(200, False), (None, False), "viel Speicher: nichts")
pruefe(speicher_stufe(SPEICHER_WARN_MB - 1, False), ("speicher", True),
       "unter der Schwelle: Warnung")
pruefe(speicher_stufe(SPEICHER_WARN_MB, False), (None, False),
       "genau auf der Schwelle ist noch Ruhe")
# Zwischen den Schwellen bleibt es stehen — sonst flattert das Gesicht.
pruefe(speicher_stufe(70, True), ("speicher", True), "dazwischen bleibt die Warnung")
pruefe(speicher_stufe(SPEICHER_FREI_MB - 1, True), ("speicher", True),
       "knapp unter frei bleibt sie")
pruefe(speicher_stufe(SPEICHER_FREI_MB, True), ("wartet", False),
       "erst ab frei ist Ruhe")
pruefe(speicher_stufe(70, False), (None, False), "ohne Warnung kein Zustand")

print("=== Nicht messbar ist kein Alarm ===")
pruefe(speicher_stufe(None, False), (None, False), "kein Wert, keine Warnung")
pruefe(_mem_verfuegbar_mb("/gibt/es/nicht"), None, "fehlende Datei -> None")

print("=== Aus der echten /proc/meminfo ===")
mb = _mem_verfuegbar_mb()
pruefe(isinstance(mb, int) and mb >= 0, True, f"MemAvailable lesbar ({mb} MB)")

print("=== Hitzewacht: Vorstufe bleibt Vorstufe, erst kritisch wird ein Zustand ===")
pruefe(facemod.STATE_MOODS["heiss"][0], "HITZE", "heiss -> HITZE")
pruefe("heiss" in facemod.HARD_STATES, True, "gilt als harter Zustand")
pruefe(hitze_stufe(50, False), (None, False), "50 °C: keine Meldung")
pruefe(hitze_stufe(HITZE_KRITISCH_C - 1, False), (None, False),
       "knapp unter kritisch: noch keine Meldung")
pruefe(hitze_stufe(HITZE_KRITISCH_C, False), ("heiss", True), "ab kritisch: Zustand")
pruefe(hitze_stufe(HITZE_FREI_C + 1, True), ("heiss", True), "dazwischen bleibt er")
pruefe(hitze_stufe(HITZE_FREI_C, True), ("wartet", False), "bei frei: Ruhe zurück")
pruefe(hitze_stufe(HITZE_FREI_C + 0.5, True), ("heiss", True), "knapp darüber bleibt er")
pruefe(hitze_stufe(None, False), (None, False), "keine Temperatur: keine Meldung")

print("=== Der Ausdruck selbst ===")
d = json.loads((ROOT / "data" / "moods-builtin.json").read_text("utf-8"))
namen = {m["name"] for m in d["moods"]}
pruefe("SPEICHER" in namen, True, "SPEICHER steht in der Bibliothek")
pruefe("HITZE" in namen, True, "HITZE steht in der Bibliothek")

print(f"\n  {PASS} ok, {FAIL} FAIL")
sys.exit(0 if FAIL == 0 else 1)
