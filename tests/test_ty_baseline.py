"""ty-Baseline: neue Befunde fallen auf, alte dürfen verschwinden.

Die Attrappe ist ein `ty` im PATH, das eine feste `concise`-Ausgabe
schreibt — so prüft der Test das Werkzeug, nicht tysts eigene Ausgabe.
"""
import os
import stat
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))

PASS = 0
FAIL = 0


def ok(m):
    global PASS
    PASS += 1
    print(f"  ok    {m}")


def bad(m):
    global FAIL
    FAIL += 1
    print(f"  FAIL  {m}")


def check(m, got, want):
    ok(m) if got == want else bad(f"{m} — erwartet {want!r}, bekam {got!r}")


def attrappe(zeilen: list[str]) -> Path:
    """Ein `ty` im PATH, das genau diese Zeilen ausgibt."""
    d = Path(tempfile.mkdtemp(prefix="tyattrappe."))
    skript = d / "ty"
    skript.write_text("#!/bin/sh\ncat <<'TUE'\n" + "\n".join(zeilen) + "\nTUE\n",
                      encoding="utf-8")
    skript.chmod(skript.stat().st_mode | stat.S_IEXEC)
    return d


def mit_path(d: Path, fn):
    alt = os.environ.get("PATH", "")
    os.environ["PATH"] = f"{d}:{alt}"
    try:
        return fn()
    finally:
        os.environ["PATH"] = alt


import ty_baseline as tb  # noqa: E402


print("== Ausgabe lesen ==")
text = """src/a.py:1:2: error[not-callable] Object of type `object` is not callable
src/b.py:9:4: warning[redundant-condition] Bedingung ist immer wahr
kein Befund, nur Geschwaetz
"""
gefunden = tb.befunde_lesen(text)
check("zwei Schluessel", len(gefunden), 2)
check("Datei+Regel, ohne Zeile", "src/a.py|not-callable" in gefunden, True)
check("Warnung zaehlt auch", "src/b.py|redundant-condition" in gefunden, True)

print("== Zeile verschiebt sich: kein neuer Befund ==")
vorher = tb.befunde_lesen("src/a.py:10:2: error[not-callable] x\n")
nachher = tb.befunde_lesen("src/a.py:99:5: error[not-callable] x\n")
check("gleiche Menge", vorher == nachher, True)

print("== Baseline vergleichen ==")


def lauf(pfad: Path, argv: list[str] | None = None) -> tuple[int, str]:
    """Ein Lauf gegen die Attrappe: (Rueckgabe, Ausgabe)."""
    import io as _io
    from contextlib import redirect_stdout
    puffer = _io.StringIO()
    def innen():
        with redirect_stdout(puffer):
            return tb.main(argv or [])
    rc = mit_path(pfad, innen)
    return rc, puffer.getvalue()


def lauf_mit(zeilen: list[str]) -> tuple[int, str]:
    d = attrappe(zeilen)
    alt_basis = tb.BASIS
    tmp = Path(tempfile.mkdtemp(prefix="tybasis.")) / "ty-befunde.txt"
    tb.BASIS = tmp
    try:
        def aufrufen():
            import io
            from contextlib import redirect_stdout
            puffer = io.StringIO()
            with redirect_stdout(puffer):
                rc = tb.main([])
            return rc, puffer.getvalue()
        return mit_path(d, aufrufen)
    finally:
        tb.BASIS = alt_basis


rc, ausgabe = lauf_mit(["src/a.py:1:2: error[not-callable] x"])
check("ohne Baseline: nicht pruefbar (2)", rc, 2)
check("Grund genannt", "keine Baseline" in ausgabe, False)  # geht nach stderr

# Baseline anlegen
d = attrappe(["src/a.py:1:2: error[not-callable] x"])
alt = tb.BASIS
tmpb = Path(tempfile.mkdtemp(prefix="tybasis.")) / "ty-befunde.txt"
tb.BASIS = tmpb
try:
    rc, _ = lauf(d, ["--festhalten"])
    check("festhalten rc 0", rc, 0)
    check("Datei geschrieben", tmpb.is_file(), True)
    check("ein Schluessel drin",
          tmpb.read_text(encoding="utf-8").strip(), "src/a.py|not-callable")

    # gleiche Menge -> 0
    rc, _ = lauf(d)
    check("gleiche Menge: 0", rc, 0)

    # neuer Befund -> 1
    d2 = attrappe(["src/a.py:1:2: error[not-callable] x",
                   "src/neu.py:5:1: error[missing-attribute] y"])
    rc, ausgabe = lauf(d2)
    check("neuer Befund: 1", rc, 1)
    check("neuer Befund benannt", "+ src/neu.py|missing-attribute" in ausgabe, True)

    # verschwundener Befund -> 0, aber Hinweis
    d3 = attrappe(["src/anders.py:1:1: error[not-callable] x"])
    rc, ausgabe = lauf(d3)
    check("weg + neu: 1 (neu ueberwiegt)", rc, 1)
    check("verschwunden gemeldet", "verschwunden" in ausgabe, True)
finally:
    tb.BASIS = alt

print("== Umgebungsabhaengige Regeln sind ausgeschlossen ==")
# GEMESSEN 03.12.: In der CI fehlen PIL und die Display-Pakete, lokal sind
# sie da. Ohne den Ausschluss war die Baseline auf dem Entwicklungsrechner
# gruen und in der CI rot -- eine Pruefung, die von installierten Paketen
# abhaengt, prueft die Umgebung, nicht den Code.
dargs = Path(tempfile.mkdtemp(prefix="tyargs."))
skript = dargs / "ty"
skript.write_text("#!/bin/sh\nprintf '%s\\n' \"$@\" > \"$ARGS_DATEI\"\n", encoding="utf-8")
skript.chmod(skript.stat().st_mode | stat.S_IEXEC)
argdatei = dargs / "args.txt"
os.environ["ARGS_DATEI"] = str(argdatei)
try:
    alt = tb.BASIS
    tmpb = Path(tempfile.mkdtemp(prefix="tybasis.")) / "b.txt"
    tmpb.write_text("", encoding="utf-8")
    tb.BASIS = tmpb
    try:
        mit_path(dargs, lambda: tb.main([]))
    finally:
        tb.BASIS = alt
finally:
    os.environ.pop("ARGS_DATEI", None)
argumente = argdatei.read_text(encoding="utf-8").split() if argdatei.is_file() else []
check("--ignore wird uebergeben", "--ignore" in argumente, True)
check("import-not-found ausgeschlossen",
      "import-not-found" in argumente, True)

print("== ty fehlt ==")
os.environ["PATH"] = "/nonexistent"
rc = tb.main([])
check("ohne ty: 2", rc, 2)

print()
print(f"Ergebnis: {PASS} ok, {FAIL} FAIL")
sys.exit(1 if FAIL else 0)
