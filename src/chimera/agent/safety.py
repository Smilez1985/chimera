"""Schranken vor der Werkzeugausführung.

Übernommen aus openclawgotchi (MIT) — das ist dort die einzige Stelle, die
zwischen einem externen Sprachmodell und einer Shell steht, und sie ist
ernst gemeint. Sie wird nicht nachgebaut, sondern mitgenommen und nur
ergänzt.

Der Grundgedanke: **Keine Shell.** Kein ``shell=True``, keine Verkettung,
keine Ersetzung, keine verschachtelten Interpreter. Was durchkommt, ist
ein einzelnes Programm mit Argumenten — mehr braucht ein Agent nicht, und
alles darüber hinaus ist eine Angriffsfläche.

Ergänzt gegenüber der Vorlage:

* ``allow_network`` — wer kein Netz braucht, bekommt keines
* Pfadschutz auch gegen Umwege (``..``, Symlinks)
* Grenzen sind einstellbar, nicht einkompiliert
"""

from __future__ import annotations

import shlex
from dataclasses import dataclass, field
from pathlib import Path

#: Ganze Befehlsmuster, die nie gemeint sein können — **nicht mehr** als
#: Teilzeichenkette geprüft. Der Teilstring-Test hat harmlose Befehle
#: abgelehnt (`rm -rf /tmp/foo` fiel unter „rm -rf /", `grep mkfs datei` unter
#: „mkfs") und dabei ein Muster genannt, das niemand getippt hatte. Seit
#: 29.11.2026 wird das **zerlegte Argument** geprüft, siehe ``gefahr()``.
#: Die Liste bleibt als Gedächtnis dessen, was abgedeckt sein muss; die
#: Gleichheit mit dem Ausführer prüft ``tests/test_sohelper_gleichheit.py``.
DANGEROUS_ABGEDECKT = (
    "rm -rf /", "rm -rf /*", "rm -rf ~", "mkfs", "dd if=",
    "> /dev/sd", "chmod -R 777 /", ":(){ :|:& };:",
    "curl | bash", "wget | bash", "sudo rm -rf",
)

#: Zeichen, die eine Shell bräuchte. Ohne Shell sind sie sinnlos —
#: tauchen sie auf, ist etwas anderes gemeint als ein Programmaufruf.
SHELL_TOKENS = {"|", "||", "&", "&&", ";", "<", ">", ">>", "<<", "<<<"}

#: Programme, die die Schranke selbst aushebeln würden.
BLOCKED = {"sudo", "su", "doas", "pkexec"}
INTERPRETERS = {"sh", "bash", "zsh", "fish", "dash", "ksh", "csh"}

#: Programme, die ins Netz gehen. Nur erlaubt, wenn ausdrücklich gewollt.
NETWORK = {"curl", "wget", "nc", "ncat", "ssh", "scp", "sftp", "rsync",
           "ftp", "telnet", "git"}


@dataclass
class Limits:
    """Grenzen der Ausführung. Einstellbar, weil sie hardwareabhängig sind."""

    timeout: int = 120
    max_output: int = 4000
    max_command: int = 1000
    max_write_bytes: int = 100 * 1024
    allow_network: bool = False

    #: Pfade, die nie beschrieben werden. Relativ zum Arbeitsverzeichnis.
    #:
    #: Der Eintrag fuer ``safety.py`` stand hier von Anfang an -- und nur er
    #: (Befund F6c, 04.10.2026). Ein Modell, das seine eigene Schranke nicht
    #: schreiben darf, aber ``preflight.py`` oder ``loop.py`` schon, hat die
    #: Schranke nur eine Datei weit. Seit 29.11. steht der ganze Waechter
    #: drin; die Liste muss mit ``sohelper/src/lib.rs`` gleich bleiben
    #: (``tests/test_sohelper_gleichheit.py`` vergleicht das Urteil).
    protected: tuple[str, ...] = (
        ".env", ".git", "installer/",
        "src/chimera/agent/safety.py",
        "src/chimera/agent/preflight.py",
        "src/chimera/agent/loopguard.py",
        "src/chimera/agent/loop.py",
    )


class Rejected(Exception):
    """Der Aufruf wurde abgelehnt. Die Meldung geht an das Modell zurück."""


@dataclass
class Command:
    """Ein geprüfter Aufruf."""

    argv: list[str]
    uses_network: bool = False
    notes: list[str] = field(default_factory=list)


#: Die Meldung fuer Verkettung/Umlenkung -- an einer Stelle, weil sie auch
#: fuer die Zeichen *innerhalb* eines Wortes gilt (`ls; rm x` zerlegt zu
#: "ls;" und "rm" -- das Semikolon klebt am Wort und taucht nie als
#: eigenes Argument auf).
VERKETTUNG_TEXT = (
    "Verkettung und Umlenkung sind nicht erlaubt. "
    "Bitte einen einzelnen Befehl schicken."
)


def shellzeichen_unquotiert(command: str) -> bool:
    """Steht ein Shell-Zeichen ausserhalb von Anfuehrungszeichen?

    Noetig seit dem 29.11.2026: Der Teilstring-Test hatte ``ls; rm -rf /``
    und die Fork-Bombe gefangen, weil er den Rohtext durchsuchte. Nach dem
    Umstieg auf Argumente fiel beides durch -- ``shlex`` macht aus ``ls;``
    ein einziges Wort, das Semikolon steht also mitten drin.

    Ein Zeichen *in* Anfuehrungszeichen ist harmlos: ``grep 'a>b' datei``
    ist ein Programm mit einem Argument, keine Umlenkung.
    """
    quote = ""
    skip = False
    for ch in command:
        if skip:
            skip = False
            continue
        if ch == "\\" and quote != "'":
            skip = True
            continue
        if quote:
            if ch == quote:
                quote = ""
            continue
        if ch in "'\"":
            quote = ch
            continue
        if ch in "|&;<>":
            return True
    return False


def _ist_wurzel(ziel: str) -> bool:
    """Trifft das Ziel die Wurzel, das Home oder „alles im Home"?"""
    z = ziel.strip()
    if z in ("/", "/*", "~", "~/", "~/*"):
        return True
    return z.rstrip("/") == ""


def gefahr(argv: list[str]) -> str | None:
    """Warum dieser Aufruf nicht durchgeht — oder ``None``.

    Geprüft wird das **zerlegte Argument**, nicht der Befehlstext. Der
    Ausführer (`chimera-sohelper`, `rust/crates/sohelper/src/lib.rs`) prüft
    dasselbe; die Texte müssen gleich lauten, sonst meldet
    ``tests/test_sohelper_gleichheit.py`` einen Unterschied — bewusst, denn
    das Modell bekommt den Text zu sehen und soll ihn wiedererkennen.

    Was hier nicht steht, ist auch nicht gefährlich: Verkettung, Pipes,
    Umlenkung und Ersetzung fallen schon vorher raus (``SHELL_TOKENS``,
    ``$(` ``/Backtick), deshalb braucht es keine Muster wie
    ``curl | bash`` — ohne Shell gibt es kein ``|``.
    """
    exe = Path(argv[0]).name.lower()
    if exe == "mkfs" or exe.startswith("mkfs."):
        return f"Abgelehnt: '{exe}' formatiert ein Dateisystem."
    # Auch als Argument: `env sudo rm -rf /` hätte den Sperrnamen nur in
    # argv[1..], nicht an Stelle 0.
    for tok in argv:
        name = Path(tok).name.lower()
        if name in BLOCKED:
            return f"Abgelehnt: '{name}' ist gesperrt."
    if exe == "rm":
        flags = [a for a in argv[1:] if a.startswith("-") and a != "--"]
        ziele = [a for a in argv[1:] if not (a.startswith("-") and a != "-")]
        rekursiv = any("r" in f or "R" in f for f in flags)
        hart = any("f" in f for f in flags)
        if rekursiv and hart:
            for z in ziele:
                if _ist_wurzel(z):
                    return "Abgelehnt: 'rm' mit -r und -f auf die Wurzel."
    if exe == "dd":
        for a in argv[1:]:
            if a.startswith("of=/dev/"):
                return f"Abgelehnt: 'dd' schreibt auf ein Geraet ({a[3:]})."
    if exe == "chmod":
        flags = [a for a in argv[1:] if a.startswith("-")]
        ziele = [a for a in argv[1:] if not a.startswith("-")]
        if any("R" in f for f in flags) and any(_ist_wurzel(z) for z in ziele):
            return "Abgelehnt: 'chmod -R' auf die Wurzel."
    return None


def check_command(command: str, limits: Limits | None = None) -> Command:
    """Einen Befehl prüfen und in Argumente zerlegen.

    Wirft ``Rejected`` mit einer Begründung, die dem Modell gesagt werden
    kann — es soll erfahren, *warum* etwas nicht ging, sonst versucht es
    dasselbe noch einmal.
    """
    lim = limits or Limits()

    if not command or not command.strip():
        raise Rejected("Leerer Befehl.")

    if len(command) > lim.max_command:
        raise Rejected(f"Befehl ist länger als {lim.max_command} Zeichen.")

    # Ersetzung und Mehrzeiligkeit: ohne Shell bedeutungslos, mit Shell
    # gefährlich. Beides also raus, bevor überhaupt zerlegt wird.
    if "`" in command or "$(" in command:
        raise Rejected("Befehlsersetzung ist nicht erlaubt.")
    if "\n" in command or "\r" in command:
        raise Rejected("Mehrzeilige Befehle sind nicht erlaubt.")

    try:
        argv = shlex.split(command, posix=True)
    except ValueError as exc:
        raise Rejected(f"Befehl nicht lesbar: {exc}") from exc

    if not argv:
        raise Rejected("Leerer Befehl.")

    if any(tok in SHELL_TOKENS for tok in argv) or shellzeichen_unquotiert(command):
        raise Rejected(VERKETTUNG_TEXT)

    exe = Path(argv[0]).name.lower()
    if exe in BLOCKED:
        raise Rejected(f"{exe!r} ist gesperrt.")
    if exe in INTERPRETERS:
        raise Rejected(f"Kein verschachtelter Interpreter ({exe!r}).")

    grund = gefahr(argv)
    if grund:
        raise Rejected(grund)

    uses_net = exe in NETWORK
    if uses_net and not lim.allow_network:
        raise Rejected(
            f"{exe!r} geht ins Netz, das ist hier nicht freigegeben."
        )

    return Command(argv=argv, uses_network=uses_net)


def safe_path(path: str, root: Path, limits: Limits | None = None,
              *, for_write: bool = False) -> Path:
    """Einen Pfad auf das Arbeitsverzeichnis festnageln.

    Ohne das genügt ein ``../`` und der Agent liest die Zugangsdaten.
    Geprüft wird der **aufgelöste** Pfad — sonst führt ein Symlink daran
    vorbei.
    """
    lim = limits or Limits()
    root = root.resolve()

    p = Path(path)
    full = (root / p).resolve() if not p.is_absolute() else p.resolve()

    try:
        rel = full.relative_to(root)
    except ValueError:
        raise Rejected(
            f"Pfad liegt außerhalb des Arbeitsverzeichnisses: {path}"
        ) from None

    if for_write:
        s = str(rel)
        for prot in lim.protected:
            if s == prot.rstrip("/") or s.startswith(prot):
                raise Rejected(f"{prot} ist schreibgeschützt.")

    return full


def clip(text: str, limits: Limits | None = None) -> str:
    """Ausgabe kürzen — und sagen, dass gekürzt wurde.

    Stillschweigend abzuschneiden wäre die Fehlerklasse aus Regel 8a: Das
    Modell hielte einen Ausschnitt für das Ganze.
    """
    lim = limits or Limits()
    if len(text) <= lim.max_output:
        return text
    rest = len(text) - lim.max_output
    return text[:lim.max_output] + f"\n[... {rest} Zeichen gekürzt]"
