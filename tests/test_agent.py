"""Tests für Sicherheit, Vorprüfung, Schleifenerkennung, Kontext und Lauf."""
import json, os, sys, tempfile
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
# CHIMERA_SRC laesst die Gegenprobe eine veraenderte Kopie pruefen, ohne den
# echten Quellbaum anzufassen (Muster aus test_freigabe_erinnerung.py).
sys.path.insert(0, str(Path(os.environ.get("CHIMERA_SRC") or ROOT / "src")))

from chimera.agent.context import Action, Policy, estimate_tokens, policy_for  # noqa: E402
from chimera.agent.loop import Agent  # noqa: E402
from chimera.agent.loopguard import Config, Level, LoopGuard  # noqa: E402
from chimera.agent.preflight import PreflightError, ToolSpec, preflight, repair_json  # noqa: E402
from chimera.agent.safety import Limits, Rejected, check_command, clip, safe_path  # noqa: E402
from chimera.agent.tools import Toolbox  # noqa: E402

PASS = FAIL = 0
def ok(m):
    global PASS; PASS += 1; print(f"  ok    {m}")
def bad(m):
    global FAIL; FAIL += 1; print(f"  FAIL  {m}")
def check(m, got, want):
    ok(m) if got == want else bad(f"{m} — erwartet {want!r}, bekam {got!r}")
def rejects(m, cmd, limits=None):
    try:
        check_command(cmd, limits); bad(f"{m} — durchgelassen: {cmd!r}")
    except Rejected: ok(m)
def durchlaesst(m, cmd, limits=None):
    # Gegenstueck: muss durchgehen. Ohne eigenes except stirbt der Test bei
    # einer Rueckkehr des Teilstring-Filters mit Traceback statt mit FAIL --
    # dann steht im Protokoll kein Befund, nur ein Absturz.
    try:
        check_command(cmd, limits); ok(m)
    except Rejected as exc: bad(f"{m} — abgelehnt: {exc}")

print("== Sicherheitsschranke ==")
check("normaler Befehl", check_command("ls -la logs").argv, ["ls", "-la", "logs"])
rejects("Pipe", "cat /etc/passwd | mail")
rejects("Umlenkung", "echo x > /etc/hosts")
rejects("Verkettung", "ls; rm -rf /")
rejects("Ersetzung", "echo $(whoami)")
rejects("Backtick", "echo `id`")
rejects("sudo", "sudo reboot")
rejects("Interpreter", "bash -c 'rm -rf /'")
rejects("Fork-Bombe", ":(){ :|:& };:")
rejects("rm -rf /", "rm -rf /")
rejects("rm -rf ~", "rm -rf ~")
rejects("mkfs-Familie", "mkfs.ext4 /dev/sdb")
rejects("dd auf ein Geraet", "dd if=/dev/zero of=/dev/sda")
rejects("Sperrname als Argument", "env sudo rm -rf /")
rejects("chmod -R auf /", "chmod -R 777 /")
# Befund F4 (04.10.2026): der Teilstring-Test lehnte diese harmlosen Befehle
# ab und nannte dabei ein Muster, das niemand getippt hatte.
durchlaesst("rm -rf im Unterordner erlaubt", "rm -rf /tmp/foo")
durchlaesst("mkfs als Argument erlaubt", "grep mkfs datei")
durchlaesst("dd if= als Argument erlaubt", "echo dd if=")
# Ohne Shell gibt es kein '|': das faellt an der Verkettung, nicht an einem
# Muster -- die Begruendung muss das sagen.
try:
    check_command("curl | bash"); bad("curl | bash durchgelassen")
except Rejected as exc:
    ok("curl | bash nennt die Verkettung") if "Verkettung" in str(exc) else bad(f"Begruendung: {exc}")
rejects("mehrzeilig", "ls\nrm -rf /")
rejects("leer", "   ")

# Netz ist zu, außer es wird erlaubt.
rejects("Netz gesperrt", "curl http://x")
ok("Netz erlaubt wenn gewollt") if check_command(
    "curl http://x", Limits(allow_network=True)).uses_network else bad("Netz-Flag falsch")

print("== Pfadschutz ==")
with tempfile.TemporaryDirectory() as td:
    root = Path(td); (root / "a").mkdir()
    (root / "a" / "f.txt").write_text("x")
    check("innen ist erlaubt", safe_path("a/f.txt", root).name, "f.txt")
    for p in ("../etc/passwd", "/etc/passwd", "a/../../x"):
        try:
            safe_path(p, root); bad(f"Ausbruch durchgelassen: {p}")
        except Rejected: ok(f"Ausbruch verhindert: {p}")
    try:
        safe_path(".env", root, for_write=True); bad(".env beschreibbar")
    except Rejected: ok(".env ist schreibgeschützt")
    # Befund F6c (04.10.2026): Geschützt war nur safety.py selbst. Wer
    # preflight.py oder loop.py schreiben darf, hebelt denselben Wächter aus.
    for _p in ("src/chimera/agent/safety.py",
               "src/chimera/agent/preflight.py",
               "src/chimera/agent/loopguard.py",
               "src/chimera/agent/loop.py"):
        ziel = root / _p
        ziel.parent.mkdir(parents=True, exist_ok=True)
        ziel.write_text("x")
        try:
            safe_path(_p, root, for_write=True); bad(f"{_p} beschreibbar")
        except Rejected:
            ok(f"{_p} ist schreibgeschützt")
    ok(".env ist lesbar") if safe_path(".env", root) else bad("nicht lesbar")

check("Kürzen meldet sich", "gekürzt" in clip("x" * 5000, Limits(max_output=100)), True)
check("kurz bleibt kurz", clip("hallo"), "hallo")

print("== JSON-Reparatur ==")
check("heiles JSON", repair_json('{"a": 1}').args, {"a": 1})
r = repair_json('{"path": "x.txt"')
check("fehlende Klammer", r.args, {"path": "x.txt"})
ok("Reparatur vermerkt") if r.steps else bad("stillschweigend repariert")
check("abgebrochener String", repair_json('{"path": "x.txt').args, {"path": "x.txt"})
check("Nachgeplapper", repair_json('{"a": 1} und dann noch was').args, {"a": 1})
check("unrettbar", repair_json("völlig kaputt").args, {})
check("schon ein Dict", repair_json({"a": 1}).args, {"a": 1})
check("leer", repair_json("").args, {})

# Befund F2 (04.10.2026): `{"a": {"b": "c` ergab {} — zwei Ebenen waren zu
# viel fuer die feste Suffix-Liste. Jetzt schliesst _schliessen() alles, was
# offen ist.
print("== JSON-Reparatur, verschachtelt (F2) ==")
check("verschachtelt, offener String", repair_json('{"a": {"b": "c').args,
      {"a": {"b": "c"}})
check("zwei Ebenen, offener String", repair_json('{"a": "x", "meta": {"b": "c').args,
      {"a": "x", "meta": {"b": "c"}})
check("offene Liste", repair_json('{"a": [1, 2').args, {"a": [1, 2]})
check("verschachtelt, offene Liste im Objekt", repair_json('{"a": [{"b": "c').args,
      {"a": [{"b": "c"}]})

print("== Vorprüfung ==")
spec = ToolSpec("t", "Test", {"path": "Pfad", "mode": "Modus"}, ("path",))
check("gültig", preflight(spec, '{"path": "a.txt"}'), {"path": "a.txt"})
for label, args in (("Pflichtfeld fehlt", '{"mode": "r"}'),
                    ("leeres Pflichtfeld", '{"path": "   "}'),
                    ("kein Objekt", '"nur text"')):
    try:
        preflight(spec, args); bad(f"{label} durchgelassen")
    except PreflightError as e:
        ok(f"{label} abgelehnt") if "t:" in str(e) else bad(f"unklar: {e}")
check("unbekanntes Feld verworfen",
      preflight(spec, '{"path": "a", "quatsch": 1}'), {"path": "a"})
# Schema und Prüfung aus EINER Quelle.
check("Schema kennt dieselben Pflichtfelder",
      tuple(spec.schema()["parameters"]["required"]), spec.required)

print("== Werkzeugliste ohne Privatfeld (F6a) ==")
with tempfile.TemporaryDirectory() as _td:
    _tb = Toolbox(_td)
    _tb.add(ToolSpec("zeta", "Z", {"x": "X"}, ()), lambda x: "z")
    _tb.add(ToolSpec("alpha", "A", {"y": "Y"}, ()), lambda y: "a")
    _namen = [s.name for s in _tb.specs()]
    check("specs() enthält beide eigenen Werkzeuge",
          _namen.count("alpha") + _namen.count("zeta"), 2)
    check("specs() ist nach Namen sortiert", _namen, sorted(_namen))
    check("schemas() und specs() zählen gleich", len(_tb.schemas()), len(_tb.specs()))

print("== Schleifenerkennung ==")
g = LoopGuard(Config(warn_at=3, block_at=5, stop_at=8), known_tools={"t"})
levels = []
for i in range(6):
    v = g.check("t", {"x": 1}); levels.append(v.level)
    if not v.blocked: g.record("t", {"x": 1}, "immer dasselbe")
ok("warnt vor dem Blocken") if Level.WARN in levels else bad(f"keine Warnung: {levels}")
ok("blockt schließlich") if Level.BLOCK in levels else bad(f"kein Block: {levels}")

# Gegenprobe: wechselnde Ergebnisse sind kein Kreis.
g2 = LoopGuard(Config(warn_at=3, block_at=5, stop_at=99), known_tools={"t"})
for i in range(8):
    v = g2.check("t", {"x": 1})
    if not v.blocked: g2.record("t", {"x": 1}, f"neu-{i}")
check("Gegenprobe: wechselnde Ergebnisse gehen durch", v.level, Level.OK)

# Unterschiedliche Argumente sind auch keine Schleife.
g3 = LoopGuard(Config(warn_at=3, block_at=5, stop_at=99), known_tools={"t"})
for i in range(8):
    g3.record("t", {"x": i}, "gleich")
check("verschiedene Argumente", g3.check("t", {"x": 99}).level, Level.OK)

g4 = LoopGuard(Config(unknown_at=3), known_tools={"echt"})
for i in range(2): g4.record("erfunden", {}, "gibts nicht")
v4 = g4.check("erfunden", {})
ok("erfundenes Werkzeug wird gestoppt") if v4.blocked else bad("durchgelassen")
ok("Meldung nennt die echten") if "echt" in (v4.message or "") else bad("keine Hilfe")

# stop_at zaehlt ALLE Aufrufe, block_at nur die gleichen -- die beiden
# duerfen sich nicht gegenseitig hochsetzen.
g5 = LoopGuard(Config(stop_at=5), known_tools={"t"})
for i in range(5): g5.record("t", {"x": i}, f"r{i}")
check("Notbremse greift", g5.check("t", {"x": 99}).level, Level.STOP)
check("stop_at bleibt wie gesetzt", Config(stop_at=5).stop_at, 5)
# Gegenprobe: warn/block zaehlen dasselbe und werden sehr wohl geordnet.
check("block wird ueber warn gehoben", Config(warn_at=10, block_at=3).block_at, 11)

print("== Kontextschwellen ==")
check("winziges Fenster: kein Verdichten", Policy.for_window(8000).compact_at, 0)
check("mittleres verdichtet (Rest 10 K)", Policy.for_window(40_000).compact_at, 30_000)
ok("mittleres lagert aus") if Policy.for_window(40_000).offload_at == 30_000 else bad("falsch")
# 17.12.2026: das 32-K-Fenster (Ollama) hatte compact_at = 0, und OFFLOAD ist
# nicht gebaut -- der Verlauf wuchs bis 30.885 von 32.768 Token, nichts griff.
check("32-K-Fenster verdichtet bei Rest 10 K", Policy.for_window(32_000).compact_at, 22_000)
check("32-K-Fenster: ab 22 K wird verdichtet",
      Policy.for_window(32_000).check(22_000), Action.COMPACT)
check("32-K-Fenster: knapp darunter noch ok",
      Policy.for_window(32_000).check(21_000), Action.OK)
p200 = Policy.for_window(200_000)
check("großes Fenster verdichtet", p200.compact_at, 180_000)
check("unter der Schwelle", p200.check(100_000), Action.OK)
check("über der Auslagerschwelle", p200.check(165_000), Action.OFFLOAD)
check("über der Verdichtungsschwelle", p200.check(185_000), Action.COMPACT)
check("kleines Fenster läuft voll", Policy.for_window(8000).check(7900), Action.EXHAUSTED)

class C:  # Connector-Ersatz
    def __init__(self, w): self.context_window = w
check("Schwellen kommen vom Connector", policy_for(C(200_000)).window, 200_000)
# Das ist der Kern: nach einem Rückfall gilt das Fenster des ANDEREN.
ok("Rückfall ändert die Schwellen") \
    if policy_for(C(32_000)).compact_at != policy_for(C(200_000)).compact_at \
    else bad("Schwellen identisch")
ok("Schätzung plausibel") if 20 < estimate_tokens(
    [{"role": "user", "content": "x" * 400}]) < 200 else bad("Schätzung daneben")

print("== Auslagern (Action.OFFLOAD, 19.12.2026) ==")
# Bis 19.12. erkannte _check_context OFFLOAD und der Loop tat nichts -- COMPACT
# und EXHAUSTED waren behandelt, OFFLOAD fiel durch. Jetzt wandern grosse
# Werkzeugmeldungen in eine Datei neben verlauf.jsonl; im Fenster bleibt ein
# Verweis (Pfad + Laenge). Geloescht wird nichts.
from chimera.ablage import Ablage, Verlauf  # noqa: E402

with tempfile.TemporaryDirectory() as td:
    _ab = Ablage(Path(td) / "sitzungen-ablage")
    _sid = _ab.aktiv()
    _gross = "Werkzeugausgabe " * 200          # ~3400 Zeichen
    _hist = Verlauf(_ab, start=[
        {"role": "user", "content": "frag"},
        {"role": "tool", "tool_name": "read_file", "content": _gross},
        {"role": "assistant", "content": "ok"},
    ], sid=_sid)
    _ag = Agent(None, Toolbox(Path(td) / "arbeit"))
    _ag.history = _hist
    _vorher = estimate_tokens(_hist)
    _n = _ag._offload(grenze=100)
    check("eine Meldung ausgelagert", _n, 1)
    ok("Verweis steht in der Meldung") \
        if _hist[1]["content"].startswith("[Ausgelagert: ") else bad("kein Verweis")
    ok("Verweis nennt Pfad und Laenge") \
        if "ausgelagert" in _hist[1]["content"] and str(len(_gross)) + " Zeichen" in _hist[1]["content"] \
        else bad("Laenge/Pfad fehlt: " + _hist[1]["content"][:120])
    ok("Fenster ist kleiner geworden") if estimate_tokens(_hist) < _vorher \
        else bad("keine Ersparnis")
    _dateien = list((Path(td) / "sitzungen-ablage" / "sitzungen" / _sid / "ausgelagert").glob("*.txt"))
    check("Datei liegt neben verlauf.jsonl", len(_dateien), 1)
    ok("Datei enthaelt den vollen Text") if _dateien and _dateien[0].read_text() == _gross \
        else bad("Inhalt nicht vollstaendig")
    check("zweiter Aufruf lagert nichts doppelt aus", _ag._offload(grenze=100), 0)
    check("ohne Ablage (Liste) wird nichts getan",
          Agent(None, Toolbox(Path(td) / "arbeit"))._offload(grenze=1), 0)

print("== In-Context-Wörterbuch (LTSC, 20.12.2026) ==")
# Papier „Kontext aus Chathistorie" (14.11.2026), Stufe 1: /compact baut aus
# dem Verlauf ein Wörterbuch (wiederkehrende Phrasen -> [w1], [w2] ...), das
# den Prompt verkleinert. Verlustfrei: der Verlauf bleibt, wie er ist.
with tempfile.TemporaryDirectory() as td:
    _ag = Agent(None, Toolbox(Path(td) / "arbeit"))
    _phrase = "Der Waechter prueft alle fuenf Minuten die Klingel. "
    _ag.history = [{"role": "user", "content": f"{_phrase}Runde {i}"} for i in range(8)]
    _r = _ag.verdichten_jetzt()
    ok("Wörterbuch gebaut") if _r["eintraege"] > 0 else bad("keine Einträge")
    check("Verlauf unveraendert (Original)",
          _ag.history[0]["content"].startswith(_phrase), True)
    _sys, _verl = _ag.mit_woerterbuch("SYSTEM", _ag.history)
    ok("Systemtext traegt das Wörterbuch") \
        if "Wörterbuch" in _sys and "[w1]" in _sys else bad("kein Kopf")
    ok("Verlauf fuer das Modell ersetzt") \
        if "[w1]" in _verl[0]["content"] else bad("keine Ersetzung")
    ok("spart geschaetzte Tokens") \
        if _r["nachher"] < _r["vorher"] else bad("keine Ersparnis")
    # Persistenz (20.12.2026): das Wörterbuch liegt neben verlauf.jsonl und
    # überlebt einen Neustart — vorher war es mit dem Prozess weg.
    _abp = Ablage(Path(td) / "sitzungen-ablage")
    _sidp = _abp.aktiv()
    _agp = Agent(None, Toolbox(Path(td) / "arbeit"))
    _agp.history = Verlauf(_abp, start=[
        {"role": "user", "content": f"{_phrase}Runde {i}"} for i in range(8)],
        sid=_sidp)
    _rp = _agp.verdichten_jetzt()
    ok("Wörterbuch gebaut (Persistenz)") if _rp["eintraege"] > 0 else bad("keine Einträge")
    ok("Wörterbuch liegt in der Sitzung") \
        if _agp.woerterbuch and _abp.woerterbuch_lesen(_sidp) == _agp.woerterbuch \
        else bad("Datei fehlt/leer")
    _agn = Agent(None, Toolbox(Path(td) / "arbeit"))
    _agn.history = Verlauf(_abp, _abp.laden())
    _agn.woerterbuch = _abp.woerterbuch_lesen()
    ok("Wörterbuch überlebt Neustart") \
        if _agn.woerterbuch == _agp.woerterbuch else bad("nicht geladen")
    _sy, _vl = _agn.mit_woerterbuch("SYSTEM", _agn.history)
    ok("nach Neustart wieder aktiv") if "[w1]" in _sy else bad("nicht aktiv")

    _ag2 = Agent(None, Toolbox(Path(td) / "arbeit"))
    _ag2.history = [{"role": "user", "content": "kurz"}]
    check("zu kurz: keine Tabelle", _ag2.verdichten_jetzt()["eintraege"], 0)
    _s2, _v2 = _ag2.mit_woerterbuch("SYSTEM", _ag2.history)
    check("ohne Tabelle bleibt der Systemtext", _s2, "SYSTEM")

print("== Kontextfüllstand und erzwungene Verdichtung (20.12.2026) ==")
from chimera.provider.base import (  # noqa: E402
    Access as _Access, CostClass as _CostClass, Reply as _Reply)
# (a) `_belegte_tokens` zählt Systemtext und Werkzeugschemas mit — bis
#     20.12. zählte `_check_context` nur den Verlauf (am 17.12.: 30.885 echte
#     Prompt-Token bei Ollama gegen 27.914 für den Verlauf allein).
with tempfile.TemporaryDirectory() as td:
    _ag = Agent(None, Toolbox(Path(td) / "arbeit"))
    _ag.history = [{"role": "user", "content": "hallo"}]
    _ohne = _ag._belegte_tokens("")
    _mit_sys = _ag._belegte_tokens("x" * 3000)
    ok("Systemtext zählt mit") if _mit_sys > _ohne else bad("Systemtext fehlt")
    _ag._nativ = False
    _ohne_schemas = _ag._belegte_tokens("")
    _ag._nativ = True
    ok("Werkzeugschemas zählen mit") \
        if _ag._belegte_tokens("") > _ohne_schemas else bad("Schemas fehlen")

    # (b) Bei Überlauf wird verdichtet; hilft das nicht (zu kurzer Verlauf),
#         wird gesagt statt gesendet — kein Modellaufruf über das Fenster.
class _KConn:
    name = "klein"
    context_window = 32_000
    access = _Access.LOCAL
    cost = _CostClass.FREE

class _KReg:
    def __init__(self):
        self.calls = 0

    def resolve(self, task):
        return [(_KConn(), "m")]

    def call(self, *a, **k):
        self.calls += 1
        return _Reply("sollte nicht kommen", "klein", "m", _Access.LOCAL,
                      _CostClass.FREE)

with tempfile.TemporaryDirectory() as td:
    _kr = _KReg()
    _ka = Agent(_kr, Toolbox(Path(td) / "arbeit"))
    _ka.history = [{"role": "user", "content": "x" * 100_000}]
    _res = _ka.run("noch was")
    check("erzwungen: kein Modellaufruf bei Überlauf", _kr.calls, 0)
    ok("Meldung nennt den vollen Kontext") \
        if "voll" in _res.text and "Token" in _res.text else bad("Meldung: " + _res.text[:120])
    ok("Protokoll nennt 'Kontext voll'") \
        if any(st.kind == "error" and "Kontext voll" == st.detail for st in _res.steps) \
        else bad("kein error-Schritt")

# Session.verdichten_verlauf — der Befehl /verdichten (Befehl auf Zuruf:
# dieselbe mechanische Verdichtung wie an der Schwelle, kein Modell).
from chimera.agent.session import Session  # noqa: E402
with tempfile.TemporaryDirectory() as td:
    _ab = Ablage(Path(td) / "sitzungen-ablage")
    _sid = _ab.aktiv()
    _h = Verlauf(_ab, start=[
        {"role": "user" if i % 2 == 0 else "assistant", "content": f"Nachricht {i}"}
        for i in range(14)], sid=_sid)
    _sa = Agent(None, Toolbox(Path(td) / "arbeit"))
    _sa.history = _h
    _r = Session(_sa).verdichten_verlauf()
    check("verdichten_verlauf: vorher 14", _r["vorher"], 14)
    ok("verdichten_verlauf: kürzer") if _r["nachher"] < _r["vorher"] \
        else bad("nachher %r" % _r["nachher"])
    ok("verdichten_verlauf: Bericht trägt die Marke") \
        if str(_sa.history[0].get("content", "")).startswith("[Bisheriges Gespräch") \
        else bad("keine Marke in history[0]")

print("== Werkzeuge ==")
# Seit 11.11.2026 führt der Dienst nichts mehr selbst aus: Prüfung und
# Ausführung liegen beim Ausführer (DESIGN, Regel „Wer prüft, führt aus").
# Hier bleibt, was ohne ihn prüfbar ist -- die Werkzeuge sind da, und ohne
# Ausführer wird **nichts** getan, sondern der Grund genannt.
# Was er wirklich tut, prüft tests/test_tools_socket.py.
with tempfile.TemporaryDirectory() as td:
    from chimera.agent.sohelper import Ausfuehrer
    tb = Toolbox(td, ausfuehrer=Ausfuehrer(Path(td) / "gibt-es-nicht.sock"))
    check("Werkzeuge da", "run_command" in tb.names(), True)
    check("Schemas vollständig", len(tb.schemas()), len(tb.names()))
    # run_command braucht den Ausführer (er führt aus, was das Modell wählt).
    aus = tb.call("run_command", {"command": "ls"})
    ok("run_command: ohne Ausführer nichts getan") \
        if "nicht erreichbar" in aus and "nichts ausgeführt" in aus \
        else bad(f"run_command: {aus[:80]}")
    # Dateiwerkzeuge laufen seit 28.11.2026 im Dienst selbst -- ohne Ausführer.
    check("write_file ohne Ausführer", tb.call("write_file", {"path": "a.txt", "content": "x"}),
          "Geschrieben: a.txt (1 Bytes)")
    check("read_file ohne Ausführer", tb.call("read_file", {"path": "a.txt"}), "x")
    check("list_dir ohne Ausführer", tb.call("list_dir", {}), "a.txt")
    check("Datei liegt im Arbeitsordner", (Path(td) / "a.txt").is_file(), True)
    check("kein Ausweg aus dem Ordner",
          tb.call("read_file", {"path": "../etc/passwd"}).startswith("Abgelehnt:"), True)
    ok("unbekanntes Werkzeug gemeldet") if "gibt es nicht" in tb.call("quatsch", {}) \
        else bad("stillschweigend")

print("== Websuche (DESIGN Regel 5r) ==")
# Der Dienst hat kein Netz: die Suche geht ueber das Gateway. Geprueft wird
# hier, dass er wirklich fragt, und was er aus den Antworten macht.
from chimera.provider import gateway as _gw  # noqa: E402

_echt = _gw.anfragen
try:
    gesehen = []

    def _fake(anfrage, **kw):
        gesehen.append(dict(anfrage))
        return {"ok": True, "quelle": "searxng", "treffer": [
            {"titel": "Ollama", "url": "https://ollama.com", "auszug": "lokal"},
            {"titel": "Zwei", "url": "https://z", "auszug": "x"},
        ]}

    _gw.anfragen = _fake
    with tempfile.TemporaryDirectory() as td:
        tb2 = Toolbox(td)
        text = tb2.call("web_suche", {"frage": "was ist ollama", "anzahl": 2})
        check("Suche geht ueber das Gateway", gesehen[0]["op"], "web_suche")
        check("Frage wird mitgeschickt", gesehen[0]["frage"], "was ist ollama")
        check("Anzahl wird mitgeschickt", gesehen[0]["anzahl"], 2)
        check("Treffer mit URL in der Antwort", "https://ollama.com" in text, True)
        check("Quelle wird genannt", "searxng" in text, True)

    def _leer(anfrage, **kw):
        return {"ok": False, "fehler": {"code": "keine_quelle",
                                        "text": "Es ist keine Suchquelle eingetragen."}}

    _gw.anfragen = _leer
    with tempfile.TemporaryDirectory() as td:
        text = Toolbox(td).call("web_suche", {"frage": "x"})
        check("ohne Quelle wird der Grund genannt", "keine Suchquelle" in text, True)

    def _keine(anfrage, **kw):
        return {"ok": True, "quelle": "searxng", "treffer": []}

    _gw.anfragen = _keine
    with tempfile.TemporaryDirectory() as td:
        check("keine Treffer ist eine Auskunft",
              "Keine Treffer" in Toolbox(td).call("web_suche", {"frage": "x"}), True)
finally:
    _gw.anfragen = _echt

print("== Webabruf: die Entscheidung faellt im Gateway, nicht hier ==")
_echt = _gw.anfragen
try:
    gesehen = []

    def _fake_abruf(anfrage, **kw):
        gesehen.append(dict(anfrage))
        return {"ok": True, "url": "https://beispiel.example/a",
                "endgueltige_url": "https://beispiel.example/b", "typ": "text/html",
                "status": 200, "umleitungen": 1, "gekuerzt": True,
                "text": "Inhalt der Seite"}

    _gw.anfragen = _fake_abruf
    with tempfile.TemporaryDirectory() as td:
        text = Toolbox(td).call("web_abruf", {"url": "https://beispiel.example/a"})
        check("Abruf geht ueber das Gateway", gesehen[0]["op"], "web_abruf")
        check("Adresse wird mitgeschickt", gesehen[0]["url"], "https://beispiel.example/a")
        check("Endadresse und Typ stehen in der Antwort",
              "beispiel.example/b" in text and "text/html" in text, True)
        check("Umleitung und Kuerzung werden benannt",
              "Umleitung" in text and "gekuerzt" in text, True)
        check("fremder Inhalt wird als solcher benannt",
              "Fremder Inhalt" in text and "Inhalt der Seite" in text, True)

    def _gesperrt(anfrage, **kw):
        return {"ok": False, "fehler": {"code": "abruf_gesperrt", "werkzeug": "web_abruf",
                                        "ziel": "intern.example",
                                        "text": "Der Abruf von intern.example ist nicht "
                                                "freigegeben: keine Freigabe eingetragen"}}

    _gw.anfragen = _gesperrt
    with tempfile.TemporaryDirectory() as td:
        text = Toolbox(td).call("web_abruf", {"url": "https://intern.example/x"})
        check("Ablehnung nennt Ziel und Grund",
              "intern.example" in text and "keine Freigabe" in text, True)
        check("Ablehnung wird nicht als Fehler des Programms ausgegeben",
              "Fehler in 'web_abruf'" not in text, True)
finally:
    _gw.anfragen = _echt

print("== ssh: nur Host und Befehl, die Entscheidung faellt im Gateway ==")
_echt = _gw.anfragen
try:
    gesehen = []

    def _fake_ssh(anfrage, **kw):
        gesehen.append(dict(anfrage))
        return {"ok": True, "text": " 21:04:11 up 3 days", "exitcode": 0, "dauer_s": 1,
                "host": anfrage["host"], "ziel": "dietpi@radxa"}

    _gw.anfragen = _fake_ssh
    with tempfile.TemporaryDirectory() as td:
        text = Toolbox(td).call("ssh", {"host": "radxa", "befehl": "uptime"})
        check("geht als eigene Operation zum Gateway", gesehen[0]["op"], "ssh")
        check("nur Host und Befehl gehen mit",
              sorted(gesehen[0]), ["befehl", "host", "op"])
        check("Ziel und Ausgabe stehen in der Antwort",
              "dietpi@radxa" in text and "up 3 days" in text, True)

    def _gesperrt_ssh(anfrage, **kw):
        return {"ok": False, "fehler": {"code": "ssh_gesperrt",
                "text": "Die Fernausfuehrung nach dietpi@radxa ist nicht freigegeben: "
                        "keine Freigabe eingetragen"}}

    _gw.anfragen = _gesperrt_ssh
    with tempfile.TemporaryDirectory() as td:
        text = Toolbox(td).call("ssh", {"host": "radxa", "befehl": "uptime"})
        check("Ablehnung nennt Ziel und Grund",
              "dietpi@radxa" in text and "keine Freigabe" in text, True)
        check("kein Programmfehler, sondern eine Auskunft",
              "Fehler in 'ssh'" not in text, True)
finally:
    _gw.anfragen = _echt

print("== ssh_vorschlag: der Agent schlaegt nur vor, er oeffnet nichts ==")
_echt = _gw.anfragen
try:
    gesehen = []

    def _fake_vorschlag(anfrage, **kw):
        gesehen.append(dict(anfrage))
        return {"ok": True, "host": anfrage["host"], "brauchbar": False}

    _gw.anfragen = _fake_vorschlag
    with tempfile.TemporaryDirectory() as td:
        text = Toolbox(td).call("ssh_vorschlag",
                                {"host": "radxa", "adresse": "box.example", "nutzer": "dietpi"})
        check("Vorschlag geht als eigene Operation zum Gateway", gesehen[0]["op"], "ssh_vorschlag")
        check("Adresse und Nutzer gehen mit",
              (gesehen[0]["adresse"], gesehen[0]["nutzer"]), ("box.example", "dietpi"))
        check("ohne Port wird keiner erfunden", "port" in gesehen[0], False)
        check("der Agent sagt, dass der Vorschlag nicht wirkt",
              "wirkt noch" in text and "Fernzugriff" in text, True)

        text = Toolbox(td).call("ssh_vorschlag",
                                {"host": "radxa", "adresse": "box.example", "nutzer": "dietpi",
                                 "port": "2222"})
        check("ein genannter Port geht als Zahl mit", gesehen[1]["port"], 2222)
        text = Toolbox(td).call("ssh_vorschlag",
                                {"host": "radxa", "adresse": "box.example", "nutzer": "dietpi",
                                 "port": "zweiundzwanzig"})
        check("kein Port ist ein klarer Satz, kein Aufruf", "keine Zahl" in text, True)
        check("und es wurde nichts geschickt", len(gesehen), 2)

    def _abgelehnt(anfrage, **kw):
        return {"ok": False, "fehler": {"code": "host_bekannt",
                "text": "\"radxa\" steht schon in der Tabelle -- ein Vorschlag aendert nichts."}}

    _gw.anfragen = _abgelehnt
    with tempfile.TemporaryDirectory() as td:
        text = Toolbox(td).call("ssh_vorschlag",
                                {"host": "radxa", "adresse": "box.example", "nutzer": "dietpi"})
        check("Ablehnung kommt mit Grund, nicht als Fehler des Programms",
              "steht schon in der Tabelle" in text and "Fehler in 'ssh_vorschlag'" not in text, True)
finally:
    _gw.anfragen = _echt

print("== status: dieselbe Liste wie die Statusseite, ohne root ==")
_echt = _gw.anfragen
try:
    gesehen = []

    def _fake_status(anfrage, **kw):
        gesehen.append(dict(anfrage))
        return {"ok": True, "zeilen": [
            {"id": "cpu", "gruppe": "Prozessor", "titel": "CPU-Auslastung",
             "text": "7 %", "wert": 7.0, "einheit": "%", "anteil": 7.0, "stufe": "ok"},
            {"id": "temperatur", "gruppe": "Prozessor", "titel": "Temperatur",
             "text": "81 °C", "wert": 81.0, "einheit": "°C", "anteil": None, "stufe": "kritisch"},
            {"id": "speicher", "gruppe": "Speicher", "titel": "Arbeitsspeicher",
             "text": "nicht lesbar", "wert": None, "einheit": "", "anteil": None, "stufe": "unbekannt"},
        ]}

    _gw.anfragen = _fake_status
    with tempfile.TemporaryDirectory() as td:
        tb = Toolbox(td)
        check("status ist ein Werkzeug des Agenten", "status" in tb.names(), True)
        schema = [s for s in tb.schemas() if s["name"] == "status"]
        check("es geht als Schema an das Modell", len(schema), 1)
        check("keine Pflichtfelder — es gibt keine Argumente",
              schema[0]["parameters"]["required"], [])
        text = tb.call("status", {})
        check("die Op heisst status_lesen", gesehen[0]["op"], "status_lesen")
        check("das Werkzeug schickt nichts weiter mit", set(gesehen[0]), {"op"})
        check("Gruppen stehen als Ueberschrift", "[Prozessor]" in text and "[Speicher]" in text, True)
        check("Werte stehen bei ihrem Titel", "- CPU-Auslastung: 7 %" in text
              and "- Temperatur: 81 °C" in text, True)
        check("eine Warnstufe wird benannt", "(kritisch)" in text and "(ok)" not in text, True)
        check("'nicht lesbar' bleibt 'nicht lesbar'", "nicht lesbar (unbekannt)" in text, True)

    def _leer(anfrage, **kw):
        return {"ok": True, "zeilen": []}
    _gw.anfragen = _leer
    with tempfile.TemporaryDirectory() as td:
        text = Toolbox(td).call("status", {})
        check("leere Liste wird als Verdacht gemeldet, nicht als Ruhe",
              "keine Messwerte" in text, True)

    def _weg(anfrage, **kw):
        raise OSError("socket weg")
    _gw.anfragen = _weg
    with tempfile.TemporaryDirectory() as td:
        text = Toolbox(td).call("status", {})
        check("ein toter Socket ist ein Satz, kein Programmfehler",
              "nicht abrufbar" in text and "Fehler in 'status'" not in text, True)
finally:
    _gw.anfragen = _echt

print("== freigabe_vorschlag: ein Vorschlag ist keine Freigabe ==")
_echt = _gw.anfragen
try:
    gesehen = []

    def _fake_frei(anfrage, **kw):
        gesehen.append(dict(anfrage))
        return {"ok": True, "meldung": '"ls" vorgeschlagen - wirkt erst nach deiner Annahme'}

    _gw.anfragen = _fake_frei
    with tempfile.TemporaryDirectory() as td:
        tb = Toolbox(td)
        check("das Werkzeug ist angemeldet", "freigabe_vorschlag" in tb.names(), True)
        text = tb.call("freigabe_vorschlag", {"werkzeug": "run_command", "ziel": "ls"})
        check("Vorschlag geht als eigene Operation zum Gateway", gesehen[0]["op"], "freigabe_vorschlag")
        check("Werkzeug und Ziel gehen mit",
              (gesehen[0]["werkzeug"], gesehen[0]["ziel"]), ("run_command", "ls"))
        check("ohne Notiz wird keine erfunden", "notiz" in gesehen[0], False)
        check("der Agent sagt, dass er nichts freigibt",
              "Freigaben" in text and "erst" in text, True)
        # Ein Vorschlag kann kein Modus sein: das Feld gibt es am Werkzeug nicht.
        check("der Agent kann keinen Modus setzen",
              any("modus" in g for g in gesehen), False)

        tb.call("freigabe_vorschlag", {"werkzeug": "run_command", "ziel": "df", "notiz": "Platz"})
        check("eine Notiz geht mit", gesehen[1].get("notiz"), "Platz")

    def _kein_modus(anfrage, **kw):
        return {"ok": False, "fehler": {"code": "modus_keine_vorschlaege",
                "text": 'Dieses Werkzeug nimmt keine Vorschlaege an (Modus "positivliste").'}}

    _gw.anfragen = _kein_modus
    with tempfile.TemporaryDirectory() as td:
        text = Toolbox(td).call("freigabe_vorschlag", {"werkzeug": "run_command", "ziel": "ls"})
        check("Ablehnung kommt mit Grund, nicht als Programmfehler",
              "nimmt keine Vorschlaege an" in text and "Fehler in 'freigabe_vorschlag'" not in text, True)
finally:
    _gw.anfragen = _echt

print("== Guthaben: ein natives Werkzeug, kein Text-Trick ==")
from chimera.agent.tools import guthaben_als_text  # noqa: E402

with tempfile.TemporaryDirectory() as td:
    tb = Toolbox(td)
    namen = tb.names()
    check("guthaben ist ein Werkzeug des Agenten", "guthaben" in namen, True)
    schema = [s for s in tb.schemas() if s["name"] == "guthaben"]
    check("und geht als Schema an das Modell", len(schema), 1)
    check("keine Pflichtfelder — die Frage allein genuegt",
          schema[0]["parameters"]["required"], [])
    check("der Anbieter ist optional",
          "anbieter" in schema[0]["parameters"]["properties"], True)

# Text ohne Netz: je Waehrung ein Betrag, Komma statt Punkt, Grund statt 0.
check("Betrag wird gesprochen geschrieben", "12,34 CNY" in guthaben_als_text({"anbieter": [
    {"bezeichnung": "DeepSeek", "zustand": "gut",
     "pools": [{"waehrung": "CNY", "gesamt": "12.34"}],
     "herkunft": {"quelle": "offizielle API"}}]}), True)
text = guthaben_als_text({"anbieter": [
    {"bezeichnung": "D", "zustand": "gut", "pools": [
        {"waehrung": "CNY", "gesamt": "1.00"}, {"waehrung": "USD", "gesamt": "2.00"}]}]})
check("zwei Waehrungen bleiben zwei Betraege", ("1,00 CNY" in text and "2,00 USD" in text), True)
check("nichts wird summiert, was das Gateway nicht summiert hat", "3,00" in text, False)

# Euro (15.11.2026, Auftrag smilez): der fertige Wert aus dem Gateway wird
# gesetzt, nicht nachgerechnet; ohne Wert steht keine Zahl da.
_text = guthaben_als_text({"anbieter": [
    {"bezeichnung": "DeepSeek", "zustand": "gut", "pools": [
        {"waehrung": "USD", "gesamt": "10.00", "euro": 9.05},
        {"waehrung": "CNY", "gesamt": "50.00", "euro": 6.78}],
     "summe_euro": 15.83}]})
check("Euro steht je Betrag in Klammern", "10,00 USD (ca. 9,05 Euro)" in _text, True)
check("Summe je Anbieter wird genannt", "gesamt ca. 15,83 Euro" in _text, True)
check("ohne Euro-Wert keine Zahl",
      "ca." in guthaben_als_text({"anbieter": [
          {"bezeichnung": "D", "zustand": "gut",
           "pools": [{"waehrung": "USD", "gesamt": "1.00", "euro": None}]}]}), False)
check("veraltet wird gesagt, nicht verschwiegen",
      "veraltet, Stand vor 2 Stunden" in guthaben_als_text({"anbieter": [
          {"bezeichnung": "D", "zustand": "gut", "pools": [{"waehrung": "CNY", "gesamt": "1"}],
           "veraltet": True, "alter_s": 7200}]}), True)
check("lokal braucht kein Guthaben",
      "kein Guthaben noetig" in guthaben_als_text({"anbieter": [
          {"bezeichnung": "Ollama", "zustand": "kein_guthaben_noetig"}]}), True)
check("nicht abrufbar nennt den Grund",
      "Admin-Schluessel" in guthaben_als_text({"anbieter": [
          {"bezeichnung": "Anthropic", "zustand": "nicht_abrufbar",
           "hinweis": "Admin-Schluessel noetig"}]}), True)
check("ohne Anbieter kommt ein Satz, keine leere Antwort",
      guthaben_als_text({"ok": True, "anbieter": []}),
      "Es ist kein Anbieter eingetragen -- es gibt kein Guthaben abzufragen.")
check("ohne Zahl steht der Fehler, keine 0",
      "keine Zahl -- 500 kaputt" in guthaben_als_text({"anbieter": [
          {"bezeichnung": "X", "zustand": "abruf_gescheitert", "fehler": {"text": "500 kaputt"}}]}), True)

# Der Weg zum Gateway: eine Operation, nichts nachgebaut.
_gw = __import__("chimera.provider.gateway", fromlist=["anfragen"])
_echt_gw = _gw.anfragen
try:
    gesehen = []

    def _fake_quota(anfrage, **kw):
        gesehen.append(dict(anfrage))
        return {"ok": True, "anbieter": [{"bezeichnung": "DeepSeek", "zustand": "gut",
                "pools": [{"waehrung": "CNY", "gesamt": "5.00"}]}]}

    _gw.anfragen = _fake_quota
    with tempfile.TemporaryDirectory() as td:
        tb = Toolbox(td)
        text = tb.call("guthaben", {})
        check("geht als eigene Operation zum Gateway", gesehen[0]["op"], "quota_lesen")
        check("ohne Anbieter wird keiner geschickt", "id" in gesehen[0], False)
        check("kein Neuladen ohne Auftrag", "neu" in gesehen[0], False)
        check("die Zahl steht in der Antwort", "5,00 CNY" in text, True)
        tb.call("guthaben", {"anbieter": "deepseek", "neu": "ja"})
        check("ein genannter Anbieter geht mit", gesehen[1]["id"], "deepseek")
        check("'neu: ja' erzwingt den Abruf", gesehen[1].get("neu"), True)

    def _kaputt(anfrage, **kw):
        return {"ok": False, "fehler": {"code": "schluessel_falsch",
                "text": "api.deepseek.com nimmt den Schluessel nicht an (401)"}}

    _gw.anfragen = _kaputt
    with tempfile.TemporaryDirectory() as td:
        text = Toolbox(td).call("guthaben", {})
        check("Ablehnung kommt als Satz, nicht als Programmfehler",
              "401" in text and "Fehler in" not in text, True)
finally:
    _gw.anfragen = _echt_gw

print("== Rechte-Schleife: der Loop bricht ab, statt Runden zu verbrennen ==")
# Am 12.12.2026 lief ein Turn von Runde 14 bis 30, weil der Agent sein eigenes
# Zuhause mit `ls`/`find` suchte und der Ausfuehrer dort keine Rechte hat --
# jede Runde ein Fehlschlag, je ~75 s Modellzeit.
from chimera.agent import loop as _loop  # noqa: E402
from chimera.provider.base import Access, CostClass, Reply  # noqa: E402

class _ImmerVerboten:
    """Jede Runde derselbe Werkzeugaufruf, der am Recht scheitert."""
    def __init__(self, anzahl=12):
        self.anzahl = anzahl
        self.gesehen = 0

    def resolve(self, task):
        return [(_ConnStub(), "m")]

    def call(self, task, prompt, history=None, system=None, **kw):
        self.gesehen += 1
        return Reply("", "stub", "m", Access.LOCAL, CostClass.FREE,
                     werkzeuge=[{"name": "run_command",
                                 "argumente": {"command": "ls /home"}}])

class _ConnStub:
    name = "stub"
    context_window = 200_000
    access = Access.LOCAL
    cost = CostClass.FREE

with tempfile.TemporaryDirectory() as td:
    tb = Toolbox(td)
    _echt = tb.call
    def _verboten(name, args):
        if name == "run_command":
            return ("Fehlerausgabe: ls: Zugriff auf '/home/chimera' nicht "
                    "moeglich: Keine Berechtigung")
        return _echt(name, args)
    tb.call = _verboten
    a = Agent(_ImmerVerboten(), tb)
    res = a.run("sieh nach")
    check("der Lauf endet mit benanntem Grund (nicht nach 30 Runden)",
          "abgebrochen" in res.text, True)
    check("der Grund nennt die Zahl der Fehlschlaege", "5-mal" in res.text, True)
    check("ein Hinweis steht als Warnschritt im Protokoll",
          any(s.kind == "warn" for s in res.steps), True)
    check("das Modell hat den Hinweis im Verlauf gesehen",
          any(_loop.RECHT_HINWEIS == m.get("content")
              for m in a.history), True)
    # Die Zahl ist der Beleg, nicht die Konstante: der Lauf hat GENAU so viele
    # Werkzeugaufrufe gemacht, wie die Bremse erlaubt -- nicht 12, nicht 30.
    check("genau so viele Aufrufe wie die Grenze erlaubt", a.guard.calls,
          _loop.RECHT_ENDE_AB)

print("== Native Werkzeugaufrufe (DESIGN, Regel „Aufrufe, nicht Text“) ==")
# Der Anbieter liefert strukturierte Aufrufe -- kein Text-Protokoll.
from chimera.provider.base import Access, CostClass, Reply  # noqa: E402


class StubConn:
    name = "stub"
    context_window = 200_000
    access = Access.LOCAL
    cost = CostClass.FREE


class StubRegistry:
    """Erste Antwort: zwei Aufrufe, dann eine Antwort ohne Aufrufe."""

    def __init__(self):
        self.antworten = [
            Reply("", "stub", "m", Access.LOCAL, CostClass.FREE,
                  werkzeuge=[{"name": "list_dir", "argumente": {"path": "a"}},
                             {"name": "quatsch", "argumente": {}}]),
            Reply("Fertig.", "stub", "m", Access.LOCAL, CostClass.FREE),
        ]
        self.gesehen = []

    def resolve(self, task):
        return [(StubConn(), "m")]

    def call(self, task, prompt, history=None, system=None, **kw):
        self.gesehen.append({"verlauf": [dict(m) for m in (history or [])], **kw})
        return self.antworten.pop(0)


with tempfile.TemporaryDirectory() as td:
    from chimera.agent.sohelper import Ausfuehrer
    tb = Toolbox(td, ausfuehrer=Ausfuehrer(Path(td) / "kein.sock"))
    reg = StubRegistry()
    res = Agent(reg, tb).run("was liegt da?")
    check("Antwort ohne Aufrufe beendet den Lauf", res.text, "Fertig.")
    check("Schemas gingen mit", "werkzeuge" in reg.gesehen[0], True)
    check("Schema ist neutral (name/description/parameters)",
          sorted(reg.gesehen[0]["werkzeuge"][0]), ["description", "name", "parameters"])
    # Der zweite Aufruf sieht den Verlauf: assistant mit tool_calls, dann
    # role:"tool" mit dem Namen -- so korreliert Ollama den Aufruf.
    verlauf = reg.gesehen[1]["verlauf"]
    arten = [m["role"] for m in verlauf]
    check("Verlauf endet mit dem Werkzeugergebnis", arten[-1], "tool")
    mit_aufrufen = [m for m in verlauf if m.get("tool_calls")]
    check("die Aufrufe stehen in der Assistenten-Nachricht", len(mit_aufrufen), 1)
    check("beide Aufrufe sind dort verzeichnet",
          len(mit_aufrufen[0]["tool_calls"]), 2)
    check("Argumente gehen als Objekt in den Verlauf",
          isinstance(mit_aufrufen[0]["tool_calls"][0]["function"]["arguments"], dict), True)
    werkzeuge = [m for m in verlauf if m["role"] == "tool"]
    check("zwei Aufrufe protokolliert", len(werkzeuge), 2)
    check("Ergebnis nennt das Werkzeug", werkzeuge[0]["tool_name"], "list_dir")
    # Das erste Werkzeug ist list_dir -- es arbeitet seit 28.11. im Dienst.
    check("list_dir arbeitet ohne Ausfuehrer",
          "Ausführer" not in werkzeuge[0]["content"], True)
    check("unbekanntes Werkzeug als Fehlertext",
          "gibt es nicht" in werkzeuge[1]["content"], True)
    check("Werkzeugaufrufe mitgezaehlt", res.tool_calls, 2)
    # Werkzeugaufrufe als ausklappbare Zeile (21.12.2026): Step traegt Dauer
    # und Weg, gemessen an der Ausfuehrungsstelle -- nicht erfunden.
    # Der unbekannte zweite Aufruf wird ein error-Schritt, kein tool-Schritt.
    _toolsteps = [x for x in res.steps if x.kind == "tool"]
    _errorsteps = [x for x in res.steps if x.kind == "error"]
    check("ein Werkzeugschritt (der zweite war unbekannt)", len(_toolsteps), 1)
    check("unbekanntes Werkzeug als error-Schritt", len(_errorsteps), 1)
    check("nativ: Weg benannt", _toolsteps[0].weg, "nativ")
    check("nativ: Dauer gemessen", _toolsteps[0].dauer_ms > 0, True)
    check("nativ: Ergebnis kurz im Schritt", bool(_toolsteps[0].detail), True)

print()
# --- moods: welche Ausdruecke gibt es? (15.11., aus dem Web-Chat) ---

def _mit_gesicht():
    """Toolbox mit echter Mood-Bibliothek und einem Zustand, der nichts zeichnet."""
    from chimera.agent.face import Face
    from chimera.mood.registry import Registry as MR
    reg = MR.load(str(ROOT / "data" / "moods-builtin.json"))

    class Zustand:
        mood_name = "IDLE"

        def set_mood(self, *a, **k):
            pass

    return Toolbox(tempfile.mkdtemp(prefix="chimera-moods-"), face=Face(reg, Zustand()))

print("== moods: die Liste der Ausdruecke ==")
_tb = _mit_gesicht()
_t = _tb.call("moods", {})
_n_moods = len(_tb.face.moods)  # Anzahl aus der Bibliothek, nicht als Literal:
# sie war 43, seit 25.11.2026 sind es 46 (THINKING, SPEICHER, HITZE).
# Seit 27.11.2026 gibt es das Werkzeug "repository" (Git/GitHub). Geprueft
# wird nur, dass es angemeldet ist und seine Aktion ein Pflichtfeld ist --
# ausgefuehrt wird nichts (das Gateway hat kein Token im Test).
_r = _tb.call("repository", {"aktion": "force-push"})
check("repository: unbekannte Aktion wird abgelehnt", "Unbekannte Aktion" in _r, True)
_r = _tb.call("repository", {"aktion": "status"})
check("repository: ohne Gateway eine Auskunft, kein Absturz",
      ("nicht erreichbar" in _r or "Abgelehnt" in _r), True)

check("moods nennt die Anzahl", f"{_n_moods} von {_n_moods}" in _t, True)
for _n in ("ROCK", "CHILL", "IDLE"):
    check(f"moods nennt {_n}", f"- {_n}" in _t, True)
check("moods nennt die Herkunft", "(eingebaut)" in _t, True)
_t = _tb.call("moods", {"suche": "rock"})
check("Filter findet ROCK", "- ROCK" in _t, True)
check("Filter nennt die Menge", f"1 von {_n_moods}" in _t, True)
check("leerer Filter ist eine Auskunft",
      "Kein Ausdruck passt" in _tb.call("moods", {"suche": "gibtsnicht"}), True)
check("unbekannter Ausdruck verweist auf das Werkzeug",
      "'moods'" in _tb.call("set_face", {"mood": "GIBTSNICHT"}), True)

print("== Gesicht im Prompt (14.11.2026) ==")

# Die Anweisung ist fest (Cache, DESIGN 5q) und nur da, wenn ein Gesicht da ist.
_tb_ges = _mit_gesicht()
_ag_ges = Agent(StubRegistry(), _tb_ges)
_sys = _ag_ges._system()
check("Anweisung steht im Systemprompt", "Dein Gesicht" in _sys, True)
check("kuerzester Weg genannt", "set_face <NAME>" in _sys, True)
check("nur bei Aenderung", "Nur bei einer Änderung" in _sys, True)
check("Optionen knapp: moods", "moods (optional" in _sys, True)
check("Optionen knapp: mood_anlegen", "mood_anlegen" in _sys, True)
check("Optionen knapp: mood_entfernen", "mood_entfernen" in _sys, True)
# Die Cache-Zusage (5q) wird am Verhalten gemessen, nicht an einem Wort:
# derselbe Systemprompt, egal welcher Ausdruck gerade zu sehen ist.
_sys_vorher = _ag_ges._system()
_tb_ges.face.state.mood_name = "CHAOS"
check("Systemprompt aendert sich mit dem Ausdruck nicht",
      _ag_ges._system(), _sys_vorher)

# Ohne Gesicht keine Anweisung -- sonst stuende dort ein Werkzeug, das immer
# "Keine Anzeige angeschlossen" antwortet.
_ag_ohne = Agent(StubRegistry(), Toolbox(tempfile.mkdtemp(prefix="chimera-ohne-")))
check("ohne Gesicht keine Anweisung", "Dein Gesicht" in _ag_ohne._system(), False)

# Der Laufzeitstand steht seit 16.11.2026 als eigene Systemmeldung hinter der
# Nutzernachricht -- nicht mehr im Text. Reine Funktion, ohne Lauf.
_ges_state = _tb_ges.face.state
_ges_state.mood_name = "Thinking Hard"
check("Gesichtszeile in Kurzform",
      _ag_ges._gesicht_hinweis(), "[Gesicht: active=mood_thinking_hard]")
_ges_state.mood_name = "IDLE"
check("Kurzform klein", _ag_ges._gesicht_hinweis().endswith("active=mood_idle]"), True)
check("ohne Gesicht keine Zeile", _ag_ohne._gesicht_hinweis(), "")

# Beim echten Lauf landet die Zeile als `role: system` im Verlauf -- nicht im
# Systemprompt und nicht im Nutzertext.
_tb2 = _mit_gesicht()
_reg2 = StubRegistry()
Agent(_reg2, _tb2).run("hallo")
_verlauf = _reg2.gesehen[0]["verlauf"]
_rollen = [m.get("role") for m in _verlauf]
check("Verlauf endet mit Systemmeldung", _rollen[-1], "system")
check("Systemmeldung nennt den Ausdruck",
      _verlauf[-1]["content"].endswith("active=mood_idle]"), True)
check("Nutzertext bleibt rein", _verlauf[0]["content"], "hallo")
check("kein Beiwerk im Nutzertext", "[Gesicht:" in _verlauf[0]["content"], False)
check("Systemprompt bleibt ohne active",
      "active=" not in str(_reg2.gesehen[0].get("system") or ""), True)

print("== Werkzeugaufrufe: Schnittstelle statt Text (15.11.2026) ==")

class TextRegistry:
    """Antwortet mit Text; merkt sich Systemprompt und Verlauf."""

    def __init__(self, texte):
        self.texte = list(texte)
        self.gesehen = []

    def resolve(self, task):
        return [(StubConn(), "m")]

    def call(self, task, prompt, history=None, system=None, **kw):
        self.gesehen.append({"verlauf": [dict(m) for m in (history or [])],
                             "system": system, **kw})
        return Reply(self.texte.pop(0), "stub", "m", Access.LOCAL,
                     CostClass.FREE)

with tempfile.TemporaryDirectory() as td:
    from chimera.agent.sohelper import Ausfuehrer

    # (a) Der native Prompt nennt keine Aufrufsyntax und keine Werkzeugliste.
    tb = Toolbox(td, ausfuehrer=Ausfuehrer(Path(td) / "kein.sock"))
    nat = Agent(TextRegistry([]), tb)
    sysp = nat._system()
    check("nativ: keine Aufrufsyntax als Vorlage", "TOOL: name" in sysp, False)
    check("nativ: keine Werkzeugliste", "- list_dir(" in sysp, False)
    check("nativ: Schnittstelle genannt", "Werkzeugschnitt" in sysp, True)

    # (b) Ein Textaufruf ist der **Rückfall**: er wird ausgeführt, damit aus
    #     dem Befehl ein Ergebnis wird (smilez, 15.11.2026 — am Pi stand der
    #     JSON-Aufruf als Text in der Chatblase und passiert ist nichts).
    #     Gerügt wird er trotzdem: native Aufrufe sind der Standard.
    reg = TextRegistry(["Ich lege das an.\nTOOL: write_file {\"path\": \"x.txt\", "
                        "\"content\": \"hallo\"}", "Fertig."])
    res = Agent(reg, tb).run("schreib was")
    check("Textaufruf: als Rückfall ausgeführt",
          any(s.kind == "tool" for s in res.steps), True)
    check("Textaufruf: Ergebnis im Verlauf",
          any(m.get("role") == "tool" for m in reg.gesehen[-1]["verlauf"]), True)
    check("Textaufruf: Rüge im Verlauf",
          any("als TEXT geschrieben" in str(m.get("content"))
              for m in reg.gesehen[1]["verlauf"]), True)
    check("Textaufruf: Lauf endet mit der Antwort", res.text, "Fertig.")

    # (d) Die Form, die das Modell am Pi von selbst erfand: ein JSON-Objekt
    #     im Codeblock. Sie muss ebenso erkannt UND ausgeführt werden, und
    #     das JSON darf nicht in der Antwort stehen.
    reg3 = TextRegistry(["```json\n{\"name\": \"write_file\", "
                         "\"arguments\": {\"path\": \"y.txt\", "
                         "\"content\": \"hallo\"}}\n```", "Fertig."])
    res3 = Agent(reg3, tb).run("schreib was")
    check("JSON-Textaufruf: ausgeführt",
          any(s.kind == "tool" and s.tool == "write_file" for s in res3.steps), True)
    check("JSON-Textaufruf: kein JSON in der Antwort",
          "arguments" in res3.text or "```json" in res3.text, False)
    check("JSON-Textaufruf: Antwort ist der Text", res3.text.strip(), "Fertig.")

    # (c) Der Textweg bleibt für Anbieter ohne Schnittstelle.
    reg2 = TextRegistry(["TOOL: list_dir {}", "Fertig."])
    alt = Agent(reg2, tb)
    alt._nativ = False
    res2 = alt.run("schau nach")
    check("Rückfall: Textaufruf wird ausgeführt",
          any(s.kind == "tool" for s in res2.steps), True)
    check("Rückfall: Prompt nennt das Format",
          "TOOL: name" in alt._system(), True)

    # (e) Die Form vom Pi, 15.11.2026 05:00: **nacktes** JSON ohne Codezaun.
    #     Sie ging vorher als Antwort an den Nutzer, ausgeführt wurde nichts.
    reg4 = TextRegistry(['{"name": "write_file", "arguments": {"path": "z.txt", '
                         '"content": "hallo"}}', "Fertig."])
    res4 = Agent(reg4, tb).run("schreib was")
    check("nacktes JSON: ausgeführt",
          any(s.kind == "tool" and s.tool == "write_file" for s in res4.steps),
          True)
    check("nacktes JSON: kein JSON in der Antwort",
          "arguments" in res4.text, False)
    check("nacktes JSON: Antwort ist der Text", res4.text.strip(), "Fertig.")

    # (f) Ein JSON-Objekt mit **fremdem** Namen ist keine Ausführung: sonst
    #     würde jede Antwort über JSON ein Werkzeug starten.
    reg5 = TextRegistry(['{"name": "gibt_es_nicht", "arguments": {}}'])
    res5 = Agent(reg5, tb).run("erfinde was")
    check("fremder Name: nicht ausgeführt",
          any(s.kind == "tool" for s in res5.steps), False)
    check("fremder Name: bleibt Antwort", "gibt_es_nicht" in res5.text, True)

    # (g) Die Rüge sagt die Wahrheit: beim Rückfall wurde ausgeführt.
    #     Geprüft wird die **Rüge** (user, "als TEXT geschrieben") — nicht
    #     "irgendeine Nachricht": das Werkzeug-Ergebnis enthält selbst
    #     "Es wurde nichts ausgeführt" und machte die Prüfung grün, obwohl
    #     die Rüge log (so gefunden von der Gegenprobe, 15.11.2026).
    _ruegen = [str(m.get("content"))
               for m in reg4.gesehen[1]["verlauf"]
               if m.get("role") == "user"
               and "als TEXT geschrieben" in str(m.get("content"))]
    check("Rüge: vorhanden", len(_ruegen), 1)
    check("Rüge: nennt die Ausführung",
          bool(_ruegen) and "nicht ausgeführt" not in _ruegen[0].lower(), True)

    # (h) Der Deckel: nach den Umläufen bekommt das Modell **eine** Runde
    #     ohne Werkzeuge und liefert dort das Ergebnis (DESIGN, Muster 5).
    class Dreht:
        """Ruft endlos dasselbe Werkzeug auf, bis die Wrap-up-Runde kommt."""

        def __init__(self):
            self.gesehen = []

        def resolve(self, task):
            return [(StubConn(), "m")]

        def call(self, task, prompt, history=None, system=None, **kw):
            self.gesehen.append({"verlauf": [dict(m) for m in (history or [])],
                                 **kw})
            if kw.get("werkzeuge") == []:
                return Reply("Zusammengefasst: zwei Aufrufe, nichts erledigt.",
                             "stub", "m", Access.LOCAL, CostClass.FREE)
            return Reply("", "stub", "m", Access.LOCAL, CostClass.FREE,
                         werkzeuge=[{"name": "list_dir",
                                     "argumente": {"path": "a"}}])

    dreht = Dreht()
    res6 = Agent(dreht, tb, max_turns=2).run("mach weiter")
    check("Deckel: Wrap-up-Runde ohne Werkzeuge",
          any(g.get("werkzeuge") == [] for g in dreht.gesehen), True)
    check("Deckel: Ergebnis ist der Wrap-up-Text",
          res6.text.startswith("Zusammengefasst"), True)
    check("Deckel: genau ein Wrap-up",
          sum(1 for g in dreht.gesehen if g.get("werkzeuge") == []), 1)
    check("Deckel: Vorgabe 30 Umläufe", Agent(dreht, tb).max_turns, 30)

print(f"Ergebnis: {PASS} ok, {FAIL} fehlgeschlagen")
sys.exit(1 if FAIL else 0)


