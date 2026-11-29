"""Sagt pytest, was es hier NICHT einsammeln soll.

Diese Testdateien sind **Skripte**, keine pytest-Module: sie laufen oben
herunter, drucken `ok`/`FAIL`-Zeilen und beenden sich mit ``sys.exit()``.
Für ``python3 tests/test_agent.py`` ist das genau richtig — für ``pytest``
nicht: der Import führt das Skript aus, und das ``sys.exit`` schlägt als
``INTERNALERROR … SystemExit: 0`` durch (Befund F5 der Durchsicht vom
04.10.2026).

Zwei Wege wären möglich gewesen. Umstellen auf ``def test_…``-Funktionen
hieße: 64 Dateien umbauen, jede mit eigenem Lauf und eigener Ausgabe — viel
Umbau, kein Gewinn. Oder: sagen, dass pytest hier nicht der Läufer ist. Das
ist der zweite Weg, und er ist ehrlich: ``docs/CI.md`` schreibt schon, dass
die Tests einzeln aufgerufen werden.

Wer künftig echte pytest-Tests ablegt, legt sie in einem eigenen Verzeichnis
ab (etwa ``tests/pytest/``) und nimmt es von dieser Regel aus.
"""

#: Die Skripte in tests/ sind keine pytest-Module.
collect_ignore_glob = ["tests/*.py"]
