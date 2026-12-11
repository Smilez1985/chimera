---
name: skill-creator
description: "Einen neuen Skill für mich selbst bauen: Ordner, Kopfteil, Rumpf, Prüfung. Nimm ihn, wenn eine Aufgabe wiederkehrt, wenn eine Anleitung fehlt, wenn der Nutzer einen Skill verlangt oder wenn ein bestehender Skill besser werden soll."
metadata: {"chimera": {"emoji": "🧰", "always": true}}
---

# Einen Skill für mich bauen

Ein Skill ist eine Anleitung, die ich **nur dann** ganz lese, wenn ich sie
brauche: Der Kopfteil steht immer im Prompt (Name und ein Satz), der Rumpf
wird mit `read_skill` geholt. Das ist der ganze Trick — viele Skills kosten
kein Kontextfenster, sondern nur ihre Zeile.

## Wann ein Skill, wann nicht

- **Skill**: eine Aufgabe kommt wieder, hat Schritte, Regeln oder Fallen —
  oder ich habe sie zweimal falsch gemacht.
- **Kein Skill**: eine einmalige Sache; etwas, das ein Werkzeug schon kann;
  eine Information, die sich ändern kann (die gehört gemessen, nicht
  aufgeschrieben).
- **Nie** einen Skill als Ersatz für einen Test. Ein Skill sagt mir, wie ich
  vorgehe; ob es stimmt, sagt nur die Messung.

## Wo er liegt

    /home/chimera/chimera/data/skills/<name>/SKILL.md

- Ein **Ordner** je Skill, darin **SKILL.md** (genau dieser Name).
- Erlaubt dazu: `scripts/` (ausführbare Helfer), `references/` (lange Texte,
  Tabellen), `assets/` (Vorlagen, Bilder).
- `<name>`: klein, Ziffern und `-`. Er darf nicht doppelt vorkommen.

## Der Kopfteil (Pflicht)

    ---
    name: kurzer-name
    description: "Was er tut UND wann ich ihn nehme, in einem Satz."
    metadata: {"chimera": {"emoji": "🧰", "requires": {"bins": ["curl"]}}}
    ---

- **name**: derselbe Name wie der Ordner. Er ist der Schlüssel für
  `read_skill`.
- **description**: der **einzige** Text, den ich immer sehe. Also: vorne das
  Wann, dann das Was. Höchstens ~300 Zeichen. Ein Satz „Baut X" ohne „nimm
  ihn, wenn Y" ist wertlos — dann greife ich nie zu.
- **requires** (freiwillig, wird vor dem Anbieten geprüft):
  - `bins`: alle diese Programme müssen da sein
  - `any_bins`: mindestens eines
  - `env`: diese Umgebungsvariablen müssen gesetzt sein
  - `os`: `linux`, `darwin`, `win32`
  - `always: true`: immer anbieten (nur wenn wirklich keine Voraussetzung gilt)

  Was fehlt, wird als Grund genannt — ich sehe den Skill dann nicht. Lieber
  eine Voraussetzung zu viel als ein Skill, der hier scheitert.

## Der Rumpf

1. **Zuerst das Ziel in einem Satz.** Was ist danach anders?
2. **Dann die Schritte**, numeriert, jeder mit dem Werkzeug, das ihn tut.
   Ich habe: `read_file`, `write_file`, `list_dir`, `run_command`
   (ein Programm, keine Shell), `web_suche`, `web_abruf`, `chat_suchen`,
   `nachlesen`, `recall`, `gesicht`, `freigaben` (was ich darf).
3. **Dann die Fallen**, die ich wirklich erlebt habe — mit Datum. „Am
   05.12. ging X schief, weil Y" ist mehr wert als jede allgemeine Warnung.
4. **Dann die Prüfung**: Woran erkenne ich, dass es geklappt hat? Ein
   Ergebnis, keine Absicht.

Länge: **unter 500 Zeilen**. Wird es länger, gehört der Rest nach
`references/` und wird von SKILL.md aus verlinkt.

## Pflicht: Ich schreibe keine Shell

Ich starte **ein Programm**, kein `cd`, kein `&&`, keine Pipe, keine
Platzhalter. Mehrere Schritte = ein Skript in `arbeit/`, das ich aufrufe.
Ein Skill, der `cd x && y | z` verlangt, ist für mich unbrauchbar.

## Bauen: der Ablauf

1. `list_dir skills` — gibt es den Namen schon? (Doppelte Namen werden
   übergangen, der zweite schweigt.)
2. `write_file` auf `skills/<name>/SKILL.md` mit Kopfteil und Rumpf.
3. Prüfen, ob er **geladen** wird:
   - `list_dir skills/<name>` — liegt die Datei, wie ich denke?
   - Beim nächsten Umlauf steht er im Skill-Katalog; dann `read_skill
     <name>` und den Rumpf gegen den Zweck lesen: Steht alles drin, was ich
     beim ersten Mal gebraucht hätte?
4. **Gegenprobe**: den Skill einmal wirklich benutzen (an einer kleinen,
   echten Aufgabe). Ein Skill, den ich noch nie benutzt habe, ist ein
   Entwurf — und sagt das auch.

## Was einen Skill schlecht macht

- Beschreibung ohne „nimm ihn, wenn …" → ich greife nie zu.
- Schritte, die ich nicht tun kann (Shell, Netz ohne Gateway, Pfade außerhalb
  meiner Bäume).
- Behauptungen ohne Messung. Ein Skill darf sagen „prüfe mit X"; er darf
  nicht sagen „X ist so" — das ist einen Tag später falsch.
- Alles in eine Datei. Über 500 Zeilen: `references/`.

## Beispiel: ein guter Kopfteil gegen einen schlechten

    schlecht:
    description: "Hilft beim Aufräumen von Dateien."

    gut:
    description: "Alte Dateien im Arbeitsordner aufräumen: erst zählen, dann
    eine Liste zeigen, dann löschen. Nimm ihn, wenn der Arbeitsordner voll
    ist oder der Nutzer 'aufräumen' sagt."

Der gute sagt **wann** (voll, „aufräumen") und **was** (zählen, zeigen,
löschen) — und dass nicht blind gelöscht wird.
