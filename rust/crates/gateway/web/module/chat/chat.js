"use strict";
// Chat-Modul (DESIGN 5m): hängt am selben Strom wie Telegram. Zeigt Text nur
// per textContent an, nie als HTML.
/// Weicht eine Blase dem Gesicht aus? Reine Rechnung ohne DOM, damit
/// `tests/js/chat_umfluss.mjs` sie an der ECHTEN Datei pruefen kann.
///
/// `rechts` sagt, auf welcher Seite des Verlaufs das Gesicht liegt. Eine Blase
/// weicht aus, wenn sie es senkrecht ueberdeckt UND auf seiner Seite bis unter
/// seine Kante reicht -- eine schmale Blase weit links stoert niemanden.
function weichtAus(blase, gesicht, rechts) {
  const senkrecht = blase.unten > gesicht.oben && blase.oben < gesicht.unten;
  if (!senkrecht) return false;
  return rechts ? blase.rechts > gesicht.links : blase.links < gesicht.rechts;
}

/// Zerlegt einen gespeicherten Prompt in **Systemtext** und das, was der
/// Nutzer geschrieben hat (Befund smilez 16.11.: „in der chatbubble wieder die
/// system Nachrichten … die sollten ein-/ausblendbar sein").
///
/// Der Dienst stellt jedem Auftrag den Kanalhinweis voran (`[Kanal: web] …`)
/// und hängt den Gesichtsausdruck an (`[Gesicht: …]`). Beides landet so im
/// Verlauf. Reine Funktion, damit `tests/js/chat_eingabe.mjs` sie an der
/// ECHTEN Datei prüfen kann.
function zerlegen(text) {
  const roh = String(text || "");
  const meta = [];
  const rest = [];
  // Blöcke sind durch Leerzeilen getrennt; ein Block, der mit "[" beginnt und
  // mit "]" endet (über mehrere Zeilen erlaubt), ist Systemtext.
  for (const block of roh.split(/\n\s*\n/)) {
    const kern = block.trim();
    if (!kern) continue;
    if (kern.startsWith("[") && kern.includes("]")) meta.push(kern);
    else rest.push(kern);
  }
  // Kein Systemblock: nichts zu tun (der Text bleibt, wie er ist).
  if (!meta.length) return { meta: "", text: roh };
  return { meta: meta.join("\n"), text: rest.join("\n\n") };
}

/// Ist ein Verlaufseintrag als Blase zu zeigen? Reine Rechnung, damit
/// `tests/js/chat_systemtext.mjs` sie an der ECHTEN Datei prüfen kann.
///
/// Systemmeldungen (Kanalhinweis, Gesichtsausdruck) stehen seit 16.11.2026 als
/// eigene Einträge im Verlauf; sie sind Beiwerk und erscheinen nur mit dem
/// Haken „Systemtext". `meta` ist der Zustand dieses Hakens.
function blaseSichtbar(art, meta) {
  if (art === "system") return !!meta;
  return art === "nachricht" || art === "verdichtet";
}

/// Kleinste Höhe der Eingabe: zwei Zeilen (die Vorgabe aus `rows="2"`).
const EINGABE_MIN = 42;
/// Gemerkte Höhe je Gerät (Ansichtssache, keine Geräteeinstellung).
const EINGABE_SCHLUESSEL = "chimera.eingabe.hoehe";

/// Wie hoch das Eingabefeld wird. Reine Rechnung, damit
/// `tests/js/chat_eingabe.mjs` sie an der ECHTEN Datei prüfen kann.
///
/// `fest` ist die vom Nutzer gezogene Höhe, `inhalt` was der Text braucht,
/// `hoechst` die Grenze (60 % des Fensters). Es gilt: **nie unter die gezogene
/// Höhe**, nie über die Grenze — und wächst der Text darüber hinaus, wird das
/// Feld größer, statt den Text abzuschneiden.
function eingabeHoehe(fest, inhalt, hoechst) {
  const unten = Number.isFinite(fest) && fest > 0 ? fest : EINGABE_MIN;
  const grenze = Number.isFinite(hoechst) && hoechst > unten ? hoechst : unten;
  const braucht = Number.isFinite(inhalt) && inhalt > 0 ? inhalt : 0;
  return Math.round(Math.min(Math.max(unten, braucht), grenze));
}

/// Höhe beim Ziehen am Griff: nach oben (negatives `dy`) wird höher,
/// begrenzt auf `min`/`max`. Auch das ist eine Rechnung, kein Zustand.
function griffHoehe(start, dy, min, max) {
  const unten = Number.isFinite(min) && min > 0 ? min : EINGABE_MIN;
  const oben = Number.isFinite(max) && max > unten ? max : unten;
  if (!Number.isFinite(start)) return unten;
  // Ein kaputtes `dy` heisst „nicht gezogen", nicht „auf Minimum springen".
  const roh = start - (Number.isFinite(dy) ? dy : 0);
  return Math.round(Math.min(Math.max(roh, unten), oben));
}

/// Listenfortsetzung in der Eingabe (smilez, 20.12.2026): „1. …“ und „- …“
/// am Zeilenanfang bekommen mit Enter die naechste Markierung; auf einer
/// leeren Listenzeile beendet Enter die Liste (Markierung faellt weg, kein
/// Vorschlag mehr, und die Nachricht geht ab -- Enter ist hier „senden“).
/// Reine Rechnung, damit `tests/js/chat_bearbeitung.mjs` sie an der ECHTEN
/// Datei pruefen kann.
///
/// Rueckgabe: `{ text, pos, senden }` oder `null`, wenn die Zeile keine
/// Listenzeile ist (dann bleibt Enter, was es war: senden).
function listenFolge(text, pos) {
  const t = String(text == null ? "" : text);
  const p = Math.max(0, Math.min(Number.isFinite(pos) ? pos : t.length, t.length));
  const zStart = t.lastIndexOf("\n", p - 1) + 1;
  let zEnde = t.indexOf("\n", p);
  if (zEnde === -1) zEnde = t.length;
  const zeile = t.slice(zStart, zEnde);
  const nr = /^([ \t]*)(\d+)([.)])([ \t]+)(.*)$/.exec(zeile);
  const ul = nr ? null : /^([ \t]*)([-*+])([ \t]+)(.*)$/.exec(zeile);
  if (!nr && !ul) return null;
  const inhalt = nr ? nr[5] : ul[4];
  const marke = nr
    ? `${nr[1]}${Number(nr[2]) + 1}${nr[3]}${nr[4]}`
    : `${ul[1]}${ul[2]}${ul[3]}`;
  const markeEnde = zStart + (zeile.length - inhalt.length);
  // Der Schreibzeiger steht noch IN der Markierung: gewoehnlicher Umbruch,
  // kein Listenfortsetzen.
  if (p < markeEnde) return null;
  if (!inhalt.trim()) {
    const neu = t.slice(0, zStart) + t.slice(zEnde);
    return { text: neu, pos: zStart, senden: true };
  }
  const neu = t.slice(0, p) + "\n" + marke + t.slice(p);
  return { text: neu, pos: p + 1 + marke.length, senden: false };
}

/// Ein Schritt durch die Prompt-Historie (Pfeil hoch/runter), smilez
/// 20.12.2026. `ix = -1` heisst: der Nutzer ist gerade nicht in der Historie
/// (im Feld steht sein Entwurf). Richtung -1 = aelter, +1 = neuer.
/// Rueckgabe `{ ix, text }` oder null, wenn es in dieser Richtung nichts gibt.
function historieSchritt(verlauf, ix, richtung, entwurf) {
  const h = Array.isArray(verlauf) ? verlauf : [];
  if (!h.length) return null;
  if (richtung < 0) {
    if (ix < 0) return { ix: h.length - 1, text: h[h.length - 1] };
    if (ix === 0) return null;
    return { ix: ix - 1, text: h[ix - 1] };
  }
  if (ix < 0) return null;
  if (ix >= h.length - 1) return { ix: -1, text: String(entwurf || "") };
  return { ix: ix + 1, text: h[ix + 1] };
}

/// Slash-Befehle: "/" am Anfang der Zeile oeffnet ein Menue (smilez,
/// 20.12.2026 -- wie Claude Code / OpenCode: tippen filtert, Enter nimmt).
/// Nur am ANFANG einer Nachricht und nur solange das erste Wort getippt wird.
const CHAT_BEFEHLE = [
  { name: "hilfe", arg: false, hilfe: "Befehle zeigen" },
  { name: "neu", arg: false, hilfe: "Neuen Chat anfangen" },
  { name: "archiv", arg: false, hilfe: "Diesen Chat ins Archiv schieben" },
  { name: "compact", arg: false, hilfe: "Verlauf mit Wörterbuch komprimieren (verlustfrei)" },
  { name: "verdichten", arg: false, hilfe: "Verlauf verdichten (Bericht mit Verweis, ohne Modell)" },
  { name: "suche", arg: true, hilfe: "<begriff> -- Websuche, Antwort mit Quellen" },
];

/// Was passt zu dem, was im Feld steht? [] heisst: Menue zu.
/// Dauer eines Werkzeugaufrufs, kurz und deutsch (21.12.2026).
/// 0 heisst "nicht gemessen" -- dann bleibt der Text leer, keine erfundene Zahl.
function dauerText(ms) {
  if (!ms || ms < 0) return "";
  if (ms < 1000) return `${Math.round(ms)} ms`;
  return `${(ms / 1000).toFixed(1).replace(".", ",")} s`;
}

/// Aus den `schritte` des Antwort-Ereignisses die Anzeige machen:
/// Titel („⚙ name" oder „⚙ n Werkzeugaufrufe") und je Aufruf eine Zeile.
/// Reine Funktion, damit man sie ohne Browser pruefen kann.
function werkzeugListe(schritte) {
  const roh = Array.isArray(schritte) ? schritte : [];
  const zeilen = [];
  for (const w of roh) {
    if (!w || !w.werkzeug) continue;
    const teile = [w.text || ""];
    const d = dauerText(w.dauer_ms);
    if (d) teile.push(d);
    if (w.weg === "nativ") teile.push("nativ");
    else if (w.weg === "text") teile.push("Rückfall");
    zeilen.push({ werkzeug: String(w.werkzeug), text: teile.filter(Boolean).join(" · ") });
  }
  if (!zeilen.length) return null;
  const titel = zeilen.length === 1
    ? `⚙ ${zeilen[0].werkzeug}`
    : `⚙ ${zeilen.length} Werkzeugaufrufe`;
  return { titel, zeilen };
}

function befehleFiltern(text, eigene) {
  if (typeof text !== "string" || text[0] !== "/") return [];
  const rest = text.slice(1);
  if (/\s/.test(rest)) return [];
  const q = rest.toLowerCase();
  return CHAT_BEFEHLE.concat(eigene || [])
    .filter((b) => b.name.toLowerCase().startsWith(q));
}

/// Steht in `text` ein Befehl? `{ name, arg }` oder null.
function befehlLesen(text, eigene) {
  const m = /^\/([A-Za-z0-9_-]+)(?:\s+([\s\S]*))?$/.exec(String(text || "").trim());
  if (!m) return null;
  const n = m[1].toLowerCase();
  const b = CHAT_BEFEHLE.find((x) => x.name === n);
  if (b) return { name: b.name, arg: (m[2] || "").trim() };
  const e = (eigene || []).find((x) => x.name.toLowerCase() === n);
  if (e) return { name: e.name, arg: (m[2] || "").trim(), eigen: e };
  return null;
}

/// Was soll passieren? `{ art, text? }` -- rein, damit der Node-Test es
/// ohne DOM pruefen kann. `art`: hilfe | neu | archiv | suche | fehlt.
function befehlDeuten(b) {
  if (!b) return null;
  if (b.eigen) {
    const t = befehlFuellen(b.eigen.text, b.arg);
    if (!String(t).trim()) return { art: "fehlt", text: "Der Befehl /" + b.name + " ist leer." };
    return { art: "eigen", text: t };
  }
  if (b.name === "hilfe") return { art: "hilfe" };
  if (b.name === "neu") return { art: "neu" };
  if (b.name === "archiv") return { art: "archiv" };
  if (b.name === "compact") return { art: "compact" };
  if (b.name === "verdichten") return { art: "verdichten" };
  if (b.name === "suche") {
    if (!b.arg) return { art: "fehlt", text: "/suche braucht einen Begriff (z. B. /suche wetter morgen)" };
    return { art: "suche", text: "Suche im Web nach: " + b.arg
      + ". Nutze das Werkzeug web_suche und antworte mit Quellen." };
  }
  return null;
}

/// Setzt die Platzhalter eines eigenen Befehls (21.12.2026):
/// `$ARGUMENTS` = alles nach dem Namen, `$1`..`$9` = die einzelnen Wörter.
function befehlFuellen(text, args) {
  const a = String(args || "");
  const w = a.trim() ? a.trim().split(/\s+/) : [];
  return String(text || "")
    .replace(/\$ARGUMENTS/g, a)
    .replace(/\$(\d)/g, (_, n) => w[Number(n) - 1] || "");
}

/// Findet ein @-Wort direkt vor dem Cursor: `{ start, q }` oder null.
/// `@` zählt nur am Anfang oder nach Leerraum (eine Mail-Adresse ist keine
/// Dateireferenz). 20.12.2026.
function atWort(vor) {
  const t = String(vor || "");
  const m = /(?:^|\s)@([^\s@]*)$/.exec(t);
  if (!m) return null;
  return { start: t.length - m[1].length - 1, q: m[1] };
}

function befehlsHilfe() {
  return CHAT_BEFEHLE.map((b) => "/" + b.name + (b.hilfe ? "  " + b.hilfe : "")).join("\n")
    + "\n!befehl  Shell-Befehl über run_command (Ausgabe geht in den Verlauf)"
    + "\n@datei   Datei als Kontext anhängen";
}

/// Zuletzt gesendete Prompts (Pfeil hoch/runter). Gemerkt im Browser wie die
/// Eingabehöhe -- eine Ansichtssache dieses Geräts.
const HISTORIE_SCHLUESSEL = "chimera.eingabe.historie";
const HISTORIE_MAX = 50;

class ChimeraChat extends HTMLElement {
  connectedCallback() {
    this.seit = 0;
    this.ersterStrom = true;
    this.laeuft = true;
    this.attachShadow({ mode: "open" });
    this.shadowRoot.innerHTML = `
      <link rel="stylesheet" href="/basis.css">
      <style>
        :host { display:flex; flex-direction:column; height:100%; }
        /* Flaeche mit Verlauf und Buehne: das Gesicht liegt FEST ueber dem
           Verlauf und scrollt nicht mit (DESIGN, Regel „Anzeigespiegel"). */
        #flaeche { position:relative; flex:1; min-height:0; }
        #buehne { position:absolute; inset:0; pointer-events:none; }
        #buehne > * { pointer-events:auto; }
        #liste { position:absolute; inset:0; overflow:auto; padding:.75rem; display:block; }
        .m { width:fit-content; max-width:85%; padding:.5rem .75rem; margin:.25rem 0;
             border-radius:.75rem; white-space:pre-wrap; word-break:break-word;
             transition:margin .12s linear; }
        /* Ueberdeckt eine Blase das Gesicht, weicht sie ihm aus: sie wird
           schmaler und bricht um. Das ist die Rechnung hinter „der Text
           fliesst darum herum" -- CSS kann das ohne Float nicht. */
        .m.weicht-rechts { margin-right: var(--frei, 126px); }
        /* Denktext: zugeklappt, dezent, bricht lange Zeilen um (12.12.2026). */
        .m details.denken { margin-top: .4rem; }
        .m details.denken summary { cursor: pointer; font-size: .8rem; color: var(--gedimmt, #888); }
        .m details.denken pre { margin: .3rem 0 0; padding: .4rem .5rem; max-height: 14rem;
          overflow: auto; white-space: pre-wrap; font-size: .78rem;
          background: rgba(0,0,0,.12); border-radius: .35rem; }
        /* Werkzeugaufrufe: eigene, ausklappbare Zeile unter der Antwort
           (21.12.2026). Zugeklappt dezent, aufgeklappt Name + Kurzfassung. */
        .m details.werkzeuge { margin-top: .4rem; }
        .m details.werkzeuge summary { cursor: pointer; font-size: .8rem; color: var(--gedimmt, #888); }
        .m details.werkzeuge ul { margin: .3rem 0 0; padding: .4rem .5rem .4rem 1.4rem;
          max-height: 14rem; overflow: auto; font-size: .78rem;
          background: rgba(0,0,0,.12); border-radius: .35rem; }
        .m details.werkzeuge li { margin: .15rem 0; }
        .m details.werkzeuge .w { font-weight: 600; }
        .m details.werkzeuge .t { color: var(--gedimmt, #999); }
        .m.weicht-links { margin-left: var(--frei, 126px); }
        .ich { margin-left:auto; background:#2f4a8a; }
        .sie { margin-right:auto; background:var(--rd); }
        .sys { margin:.25rem auto; color:var(--gedimmt); font-size:.85rem; }
        .tuer { display:block; font-size:.7rem; opacity:.6; }
        /* Systemtext im Verlauf: standardmäßig **aus**, umschaltbar. */
        .meta { display:none; white-space:pre-wrap; font-size:.8rem; opacity:.65;
                border-left:2px solid #3d4354; padding-left:.45rem; margin-bottom:.35rem; }
        :host([meta]) .meta { display:block; }
        /* Griff über der Eingabe (Auftrag smilez, 15.11.: „den prompt Bereich
           manipulierbar, dynamisch nach oben vergrösserbar machen"). Ziehen
           nach oben macht die Eingabe höher, der Verlauf gibt den Platz ab. */
        #griff { height:12px; border-top:1px solid var(--rd); cursor:ns-resize;
                 touch-action:none; background:transparent; }
        #griff::after { content:""; display:block; width:3rem; height:3px; margin:4px auto 0;
                        border-radius:2px; background:#3d4354; }
        #griff:hover::after, #griff:active::after { background:var(--ak); }
        /* Slash-Befehlsmenue ueber dem Feld (20.12.2026). */
        #befehle { display:flex; flex-direction:column; margin:0 .5rem; padding:.25rem 0;
                   border:1px solid var(--rd); border-radius:.5rem; background:var(--fl);
                   max-height:40vh; overflow:auto; }
        #befehle[hidden] { display:none; }
        #befehle button { all:unset; cursor:pointer; padding:.25rem .6rem; font:inherit;
                          font-size:.9rem; display:block; }
        #befehle button.aktiv { background:var(--ak); color:#0b0d12; }
        #befehle small { color:var(--gedimmt); margin-left:.5rem; }
        form { display:flex; gap:.5rem; padding:.5rem; border-top:1px solid var(--rd); }
        textarea { flex:1; resize:none; padding:.5rem; border-radius:.5rem; border:1px solid var(--rd);
                   background:var(--fl); color:var(--tx); font:inherit; min-height:2.6rem;
                   max-height:60vh; overflow:auto; }
        button { background:var(--ak); color:#0b0d12; border:0; border-radius:.5rem; padding:.5rem 1rem; font:inherit; }
        #denkt { color:var(--gedimmt); padding:0 .75rem; min-height:1.2em; font-size:.85rem; }
        #alt { padding:.25rem .75rem; font-size:.85rem; display:flex; flex-wrap:wrap; gap:.4rem; align-items:center; }
        #alt select { max-width:11rem; }
        /* Kontextfüllstand (20.12.2026): ein Balken mit Prozent, rein CSS. */
        #kontext { display:inline-flex; align-items:center; gap:.35rem; font-size:.8rem; color:var(--gedimmt); }
        #k-rahmen { display:inline-block; width:4.5rem; height:.5rem; border:1px solid var(--rd);
                    border-radius:.25rem; overflow:hidden; }
        #k-balken { display:block; height:100%; width:0; background:var(--ak); transition:width .25s; }
        #k-balken.gelb { background:#c9a227; }
        #k-balken.rot { background:#c0392b; }
        select { background:var(--fl); color:var(--tx); border:1px solid var(--rd); border-radius:.4rem; }
      </style>
      <div id="alt">
        <label>Sitzung: <select id="wahl"></select></label>
        <label>Anbieter: <select id="a-wahl"></select></label>
        <label>Modell: <select id="m-wahl"></select></label>
        <label>Denken: <select id="d-wahl"></select></label>
        <label title="Gesicht im Chat zeigen (verschiebbar)"><input type="checkbox" id="gesicht"> Gesicht</label>
        <label title="Systemtext im Verlauf zeigen"><input type="checkbox" id="meta"> Systemtext</label>
        <span id="kontext" title="Kontextfüllstand (Schätzung)"><span id="k-rahmen"><span id="k-balken"></span></span><span id="k-text">Kontext …</span></span>
        <button type="button" id="neu" title="Neuen Chat anfangen (das Thema ist durch)">+ Chat</button>
        <button type="button" id="archiv" title="Diesen Chat ins Archiv schieben">Archiv</button>
      </div>
      <div id="flaeche">
        <div id="liste"></div>
        <div id="buehne"></div>
      </div>
      <div id="denkt"></div>
      <div id="griff" title="Ziehen: Eingabe höher"></div>
      <div id="befehle" hidden></div>
      <form><textarea id="eingabe" rows="2" placeholder="Nachricht"></textarea><button type="submit">Senden</button></form>`;
    this.liste = this.shadowRoot.getElementById("liste");
    this.buehne = this.shadowRoot.getElementById("buehne");
    this.denkt = this.shadowRoot.getElementById("denkt");
    this.kontextEl = this.shadowRoot.getElementById("kontext");
    this.kontextBalken = this.shadowRoot.getElementById("k-balken");
    this.kontextText = this.shadowRoot.getElementById("k-text");
    this.befehleFeld = this.shadowRoot.getElementById("befehle");
    this.befehlListe = [];
    this.befehlIx = 0;
    this.dateiListe = [];
    this.dateiStart = -1;
    this.eigeneBefehle = [];
    this.wahl = this.shadowRoot.getElementById("wahl");
    this.aWahl = this.shadowRoot.getElementById("a-wahl");
    this.mWahl = this.shadowRoot.getElementById("m-wahl");
    this.dWahl = this.shadowRoot.getElementById("d-wahl");
    this.auswahlDaten = [];
    this.aWahl.addEventListener("change", () => { this.modelleZeigen(); this.wahlMerken(); });
    this.mWahl.addEventListener("change", () => { this.denkenZeigen(); this.wahlMerken(); });
    this.dWahl.addEventListener("change", () => this.wahlMerken());
    // Gesicht im Chat (DESIGN, Regel „Anzeigespiegel"). Die Wahl ist eine
    // Ansichtseinstellung je Geraet, keine Geraeteeinstellung -- deshalb im
    // Browser gemerkt und nicht in einer Gateway-Ablage.
    // Systemtext an/aus (Ansichtssache je Gerät, wie das Gesicht).
    this.metaWahl = this.shadowRoot.getElementById("meta");
    this.metaWahl.checked = this.metaGemocht();
    this.toggleAttribute("meta", this.metaWahl.checked);
    this.metaWahl.addEventListener("change", () => {
      this.toggleAttribute("meta", this.metaWahl.checked);
      try { localStorage.setItem("chimera.meta", this.metaWahl.checked ? "1" : "0"); } catch (_) {}
    });
    this.gesichtWahl = this.shadowRoot.getElementById("gesicht");
    this.gesichtWahl.checked = this.gesichtGemocht();
    this.gesichtWahl.addEventListener("change", () => this.gesichtSetzen(this.gesichtWahl.checked));
    if (this.gesichtWahl.checked) this.gesichtSetzen(true);
    this.shadowRoot.querySelector("form").addEventListener("submit", (e) => { e.preventDefault(); this.senden(); });
    this.historieIx = -1;
    this.historieEntwurf = "";
    this.shadowRoot.getElementById("eingabe").addEventListener("keydown", (e) => {
      const feld = e.target;
      const istBefehl = this.befehlListe && this.befehlListe.length > 0;
      const menue = istBefehl ? this.befehlListe : (this.dateiListe || []);
      if (menue.length) {
        if (e.key === "ArrowDown" || e.key === "ArrowUp") {
          e.preventDefault();
          const n = menue.length;
          this.befehlIx = (this.befehlIx + (e.key === "ArrowDown" ? 1 : n - 1)) % n;
          this.befehleMalen();
          return;
        }
        if (e.key === "Escape") {
          e.preventDefault();
          if (istBefehl) this.befehlListe = [];
          this.dateiListe = [];
          this.befehleMalen();
          return;
        }
        if (e.key === "Tab" || (e.key === "Enter" && !e.shiftKey)) {
          const b = menue[this.befehlIx] || menue[0];
          if (b) {
            e.preventDefault();
            if (!istBefehl) { this.dateiEinsetzen(b); return; }
            feld.value = "/" + b.name + (b.arg ? " " : "");
            feld.selectionStart = feld.selectionEnd = feld.value.length;
            this.eingabeNachziehen();
            this.befehlListe = [];
            this.befehleMalen();
            if (e.key === "Enter" && !b.arg) this.senden();
            return;
          }
        }
      }
      if (e.key === "ArrowUp" || e.key === "ArrowDown") {
        // Am oberen/unteren Rand des Textes blaettern die Pfeile durch die
        // zuletzt gesendeten Prompts (smilez, 20.12.2026). Mitten im
        // mehrzeiligen Text bleiben sie, was sie sind.
        const oben = feld.value.lastIndexOf("\n", feld.selectionStart - 1) === -1;
        const unten = feld.value.indexOf("\n", feld.selectionStart) === -1;
        if ((e.key === "ArrowUp" && oben) || (e.key === "ArrowDown" && unten)) {
          const hist = this.historieLesen();
          if (this.historieIx < 0) this.historieEntwurf = feld.value;
          const s = historieSchritt(hist, this.historieIx,
                                    e.key === "ArrowUp" ? -1 : 1, this.historieEntwurf);
          if (s) {
            e.preventDefault();
            this.historieIx = s.ix;
            feld.value = s.text;
            feld.selectionStart = feld.selectionEnd = s.text.length;
            this.eingabeNachziehen();
            return;
          }
        }
      }
      if (e.key === "Enter" && !e.shiftKey) {
        e.preventDefault();
        const folge = listenFolge(feld.value, feld.selectionStart);
        if (folge) {
          feld.value = folge.text;
          feld.selectionStart = feld.selectionEnd = folge.pos;
          this.eingabeNachziehen();
          if (folge.senden) this.senden();
          return;
        }
        this.senden();
      }
    });
    this.wahl.addEventListener("change", () => this.sitzungWechseln());
    // Neuer Chat und Archivieren (Regel „Sitzungen sind Themen", 09.12.2026):
    // die HANDLUNG entscheidet der Nutzer -- der Agent darf sie nur
    // vorschlagen. Beide Wege fragen vorher nach, weil sie den laufenden
    // Chat beenden; das ist unumkehrbar (der Chat bleibt lesbar, aber die
    // Hauptsitzung ist eine andere).
    const neuKnopf = this.shadowRoot.getElementById("neu");
    if (neuKnopf) neuKnopf.addEventListener("click", () => this.neueSitzung());
    const archKnopf = this.shadowRoot.getElementById("archiv");
    if (archKnopf) archKnopf.addEventListener("click", () => this.archivieren());
    this.eingabeEinrichten();
    // Beim Hochscrollen rueckwaerts nachladen (Nutzerbefund 14.11.: nach
    // einem Neuladen war der Verlauf weg).
    this.liste.addEventListener("scroll", () => {
      if (this.liste.scrollTop < 80) this.aeterLaden();
      this.umflussSpaeter();
    });
    // Ein Zug am Gesicht aendert, welche Blasen ihm ausweichen muessen.
    this.shadowRoot.addEventListener("anzeige-bewegt", () => this.umflussSpaeter());
    if (window.ResizeObserver) {
      new ResizeObserver(() => this.umflussSpaeter()).observe(this.liste);
    }
    this.sitzungenLaden();
    this.auswahlLaden();
    this.kontextLaden();
    this.eigeneBefehleLaden();
    this.hoeren();
  }
  disconnectedCallback() { this.laeuft = false; }

  /// Systemtext zeigen? Vorgabe: **aus** — er ist Beiwerk, nicht der Verlauf.
  metaGemocht() {
    try { return localStorage.getItem("chimera.meta") === "1"; } catch (_) { return false; }
  }

  /// Ist das Gesicht eingeschaltet? Vorgabe: an -- wer die Oberflaeche
  /// oeffnet, will sehen, was das Geraet gerade zeigt.
  gesichtGemocht() {
    try { return localStorage.getItem("chimera.gesicht") !== "0"; } catch (_) { return true; }
  }

  /// Das Gesicht ein- oder aushaengen.
  ///
  /// Das Element kommt aus dem Modul `anzeige` (eigenes Modul, eigenes Recht).
  /// Ein Reiter, den niemand geoeffnet hat, hat dessen Skript nicht geladen --
  /// der Chat holt es bei Bedarf nach. Ausgehaengt wird ueber `remove`; der
  /// Zaehler im Element endet mit `disconnectedCallback`.
  async gesichtSetzen(an) {
    try { localStorage.setItem("chimera.gesicht", an ? "1" : "0"); } catch (_) {}
    if (!an) {
      if (this.gesicht) { this.gesicht.remove(); this.gesicht = null; }
      return;
    }
    if (!customElements.get("chimera-anzeige")) {
      await new Promise((ok, nein) => {
        const s = document.createElement("script");
        s.src = "/module/anzeige/anzeige.js";
        s.onload = ok;
        s.onerror = () => nein(new Error("Anzeige-Modul nicht ladbar"));
        document.head.appendChild(s);
      }).catch((e) => this.blase("sys", `Gesicht: ${e.message}`));
    }
    if (!customElements.get("chimera-anzeige")) return;
    if (this.gesicht) return;
    const el = document.createElement("chimera-anzeige");
    el.setAttribute("schwebend", "");
    el.style.setProperty("--breite", "110px");
    // In die Buehne, NICHT in den Verlauf: sonst scrollt es mit.
    this.buehne.appendChild(el);
    this.gesicht = el;
    this.umflussSpaeter();
  }

  /// Den Umfluss gebündelt anstoßen (je Anzeigebild, nicht je Ereignis).
  umflussSpaeter() {
    if (this._umflussGeplant) return;
    this._umflussGeplant = true;
    const lauf = () => { this._umflussGeplant = false; this.umfluss(); };
    if (window.requestAnimationFrame) requestAnimationFrame(lauf);
    else setTimeout(lauf, 16);
  }

  /// Welche Blasen muss das Gesicht ausweichen lassen?
  ///
  /// Ein `float` scheidet aus (er scrollt mit), `position: fixed` scheidet
  /// aus (der Text liefe darunter durch). Also wird gemessen: liegt eine
  /// Blase im Rechteck des Gesichts, bekommt sie auf dessen Seite einen Rand
  /// in seiner Breite und bricht um (DESIGN, Regel „Anzeigespiegel").
  umfluss() {
    const g = this.gesicht;
    if (!g) {
      for (const el of this.liste.querySelectorAll(".m")) {
        el.classList.remove("weicht-rechts", "weicht-links");
      }
      return;
    }
    const gr = g.getBoundingClientRect();
    const lr = this.liste.getBoundingClientRect();
    const breite = g.offsetWidth || 110;
    const abstand = 16;                       // Luft zwischen Blase und Gesicht
    this.liste.style.setProperty("--frei", `${breite + abstand}px`);
    // Rechts, wenn die Mitte des Gesichts rechts der Mitte des Verlaufs liegt.
    const rechts = (gr.left + gr.width / 2) > (lr.left + lr.width / 2);
    // Nur das sichtbare Band messen: was ausserhalb liegt, kann nicht
    // ueberdeckt sein, und eine Messung weniger ist eine Messung weniger.
    const oben = lr.top - 40;
    const unten = lr.bottom + 40;
    for (const el of this.liste.children) {
      if (!el.classList || !el.classList.contains("m")) continue;
      const r = el.getBoundingClientRect();
      if (r.bottom < oben || r.top > unten) {
        el.classList.remove("weicht-rechts", "weicht-links");
        continue;
      }
      const ueberlappt = ChimeraChat.weichtAus(
        { oben: r.top, unten: r.bottom, links: r.left, rechts: r.right },
        { oben: gr.top, unten: gr.bottom, links: gr.left, rechts: gr.right },
        rechts);
      el.classList.toggle(rechts ? "weicht-rechts" : "weicht-links", ueberlappt);
      el.classList.remove(rechts ? "weicht-links" : "weicht-rechts");
    }
  }

  blase(klasse, text, tuer) {
    const d = document.createElement("div");
    d.className = "m " + klasse;
    if (tuer) { const t = document.createElement("span"); t.className = "tuer"; t.textContent = tuer; d.appendChild(t); }
    d.appendChild(document.createTextNode(text));
    this.liste.appendChild(d);
    this.liste.scrollTop = this.liste.scrollHeight;
    this.umflussSpaeter();
    return d;
  }

  /// Eingabe ziehbar und mitwachsend (Auftrag smilez, 15.11.2026: „den prompt
  /// Bereich manipulierbar, dynamisch nach oben vergrösserbar machen").
  ///
  /// Zwei Wege, ein Wert: Der Griff über dem Kasten setzt `eingabeFest` per
  /// Ziehen, der Text zieht die Höhe bei Bedarf darüber (`eingabeHoehe`). Der
  /// gemerkte Wert liegt im Browser — das ist eine Ansichtssache dieses
  /// Geräts, keine Geräteeinstellung wie Helligkeit oder Lautstärke.
  /// Slash-Menue nach der Eingabe neu bestimmen und zeichnen.
  befehleAktualisieren() {
    const text = this.eingabe ? this.eingabe.value : "";
    this.befehlListe = befehleFiltern(text, this.eigeneBefehle);
    if (this.befehlIx >= this.befehlListe.length) this.befehlIx = 0;
    if (!this.befehlListe.length) { this.dateienAktualisieren(); return; }
    this.dateiListe = [];
    this.befehleMalen();
  }

  /// Eigene Befehle aus Dateien holen (<heim>/befehle/*.md, 21.12.2026).
  /// Sie erscheinen im /-Menü neben den eingebauten; beim Absenden wird
  /// ihr Text mit $ARGUMENTS/$1.. gefüllt und als Nachricht geschickt.
  async eigeneBefehleLaden() {
    try {
      const r = await window.chimera.api("/api/chat/befehle");
      if (!r.ok) return;
      this.eigeneBefehle = (r.befehle || []).map((b) => ({
        name: b.name, arg: true, hilfe: b.beschreibung || "", text: b.text || "",
      }));
    } catch (_) { /* ohne eigene Befehle geht das Menü auch */ }
  }

  /// @-Dateireferenz (20.12.2026): ein @ am Wortanfang (bis zum Cursor)
  /// öffnet die Dateiliste des Dienstes (`/api/chat/dateien?q=`). Der Inhalt
  /// der genannten Datei geht beim Senden als Systemmeldung mit (`Session.
  /// dateien_lesen` im Dienst) — der Chat schickt nur den @-Namen.
  async dateienAktualisieren() {
    const feld = this.eingabe;
    this.dateiListe = [];
    this.dateiStart = -1;
    if (!feld) { this.befehleMalen(); return; }
    const vor = feld.value.slice(0, feld.selectionStart || 0);
    const m = atWort(vor);
    if (!m) { this.befehleMalen(); return; }
    let r = null;
    try {
      r = await window.chimera.api("/api/chat/dateien?q=" + encodeURIComponent(m.q));
    } catch (_) { r = null; }
    if (!r || !r.ok) { this.befehleMalen(); return; }
    const jetzt = feld.value.slice(0, feld.selectionStart || 0);
    if (!jetzt.endsWith("@" + m.q)) return;      // inzwischen weitergetippt
    this.dateiStart = m.start;
    this.dateiListe = r.dateien || [];
    this.befehlIx = 0;
    this.befehleMalen();
  }

  /// Den gewählten Dateipfad an der @-Stelle einsetzen.
  dateiEinsetzen(pfad) {
    const feld = this.eingabe;
    if (!feld) return;
    const bis = feld.selectionStart || 0;
    const anfang = this.dateiStart >= 0 ? this.dateiStart : bis;
    const vor = feld.value.slice(0, anfang);
    const nach = feld.value.slice(bis);
    const einsatz = "@" + pfad + " ";
    feld.value = vor + einsatz + nach;
    const pos = (vor + einsatz).length;
    feld.selectionStart = feld.selectionEnd = pos;
    feld.focus();
    this.eingabeNachziehen();
    this.dateiListe = [];
    this.dateiStart = -1;
    this.befehleMalen();
  }

  befehleMalen() {
    const feld = this.befehleFeld;
    if (!feld) return;
    feld.replaceChildren();
    const istBefehl = this.befehlListe && this.befehlListe.length > 0;
    const liste = istBefehl ? this.befehlListe : (this.dateiListe || []);
    if (!liste.length) { feld.hidden = true; return; }
    feld.hidden = false;
    liste.forEach((b, i) => {
      const knopf = document.createElement("button");
      knopf.type = "button";
      knopf.className = i === this.befehlIx ? "aktiv" : "";
      knopf.textContent = istBefehl ? "/" + b.name : "@" + b;
      if (istBefehl && b.hilfe) {
        const klein = document.createElement("small");
        klein.textContent = b.hilfe;
        knopf.appendChild(klein);
      }
      // mousedown statt click: der Klick soll das Feld nicht verlassen.
      knopf.addEventListener("mousedown", (ev) => {
        ev.preventDefault();
        if (!istBefehl) { this.dateiEinsetzen(b); return; }
        this.eingabe.value = "/" + b.name + (b.arg ? " " : "");
        this.eingabe.selectionStart = this.eingabe.selectionEnd = this.eingabe.value.length;
        this.eingabe.focus();
        this.eingabeNachziehen();
        this.befehlListe = [];
        this.befehleMalen();
        if (!b.arg) this.senden();
      });
      feld.appendChild(knopf);
    });
  }

  eingabeEinrichten() {
    this.eingabe = this.shadowRoot.getElementById("eingabe");
    this.griff = this.shadowRoot.getElementById("griff");
    this.eingabeFest = this.hoeheLesen();
    this.eingabeNachziehen();
    this.eingabe.addEventListener("input", () => {
      this.historieIx = -1;       // eigene Eingabe: wieder am Entwurf
      this.eingabeNachziehen();
      this.befehleAktualisieren();
    });
    this.griff.addEventListener("pointerdown", (e) => {
      e.preventDefault();
      const start = e.clientY;
      const von = this.eingabe.offsetHeight || EINGABE_MIN;
      try { this.griff.setPointerCapture(e.pointerId); } catch (_) { /* ohne ist es auch bedienbar */ }
      const bewegen = (ev) => {
        this.eingabeFest = griffHoehe(von, ev.clientY - start, EINGABE_MIN, this.eingabeHoechst());
        this.eingabe.style.height = `${this.eingabeFest}px`;
      };
      const ende = () => {
        this.griff.removeEventListener("pointermove", bewegen);
        this.griff.removeEventListener("pointerup", ende);
        this.griff.removeEventListener("pointercancel", ende);
        this.hoeheMerken();
      };
      this.griff.addEventListener("pointermove", bewegen);
      this.griff.addEventListener("pointerup", ende);
      this.griff.addEventListener("pointercancel", ende);
    });
  }

  /// Höchstens 60 % des Fensters: Der Verlauf muss sichtbar bleiben — eine
  /// Eingabe, die alles einnimmt, ist kein Chatfenster mehr.
  eingabeHoechst() {
    return Math.max(EINGABE_MIN, Math.round((window.innerHeight || 600) * 0.6));
  }

  /// Höhe an den Inhalt anpassen, ohne unter die gezogene Höhe zu gehen.
  eingabeNachziehen() {
    if (!this.eingabe) return;
    this.eingabe.style.height = "auto";
    const inhalt = this.eingabe.scrollHeight || 0;
    this.eingabe.style.height = `${eingabeHoehe(this.eingabeFest, inhalt, this.eingabeHoechst())}px`;
  }

  hoeheLesen() {
    try {
      const roh = Number(localStorage.getItem(EINGABE_SCHLUESSEL) || 0);
      // Eine gemerkte Höhe aus einem großen Fenster darf ein kleines nicht
      // sprengen — deshalb gegen die aktuelle Grenze begrenzen.
      return roh > 0 ? griffHoehe(roh, 0, EINGABE_MIN, this.eingabeHoechst()) : EINGABE_MIN;
    } catch (_) {
      return EINGABE_MIN;
    }
  }

  hoeheMerken() {
    try { localStorage.setItem(EINGABE_SCHLUESSEL, String(this.eingabeFest)); } catch (_) { /* egal */ }
  }

  /// Zuletzt gesendete Prompts lesen (JSON im Browser, Fehler = leer).
  historieLesen() {
    try {
      const roh = JSON.parse(localStorage.getItem(HISTORIE_SCHLUESSEL) || "[]");
      return Array.isArray(roh) ? roh.filter((x) => typeof x === "string") : [];
    } catch (_) {
      return [];
    }
  }

  /// Einen gesendeten Prompt merken (vorn weg, wenn es zu viele werden).
  historieMerken(text) {
    if (!text || !String(text).trim()) return;
    const h = this.historieLesen().filter((x) => x !== text);
    h.push(text);
    while (h.length > HISTORIE_MAX) h.shift();
    try { localStorage.setItem(HISTORIE_SCHLUESSEL, JSON.stringify(h)); } catch (_) { /* egal */ }
  }

  async senden() {
    const feld = this.shadowRoot.getElementById("eingabe");
    let text = feld.value.trim();
    if (!text || this.schreibgeschuetzt) return;
    // !-Shell-Durchgriff (OpenCode-Muster, 21.12.2026): !befehl läuft über
    // das Werkzeug run_command des Dienstes — nicht über eine eigene Shell.
    if (text.startsWith("!") && text.length > 1) {
      const cmd = text.slice(1).trim();
      feld.value = "";
      this.eingabeNachziehen();
      this.historieMerken(text);
      this.historieIx = -1;
      this.historieEntwurf = "";
      await this.shellBefehl(cmd);
      return;
    }
    const befehl = befehlDeuten(befehlLesen(text, this.eigeneBefehle));
    if (befehl) {
      if (befehl.art === "hilfe") {
        feld.value = "";
        this.eingabeNachziehen();
        this.befehlListe = [];
        this.befehleMalen();
        this.blase("sys", befehlsHilfe());
        return;
      }
      if (befehl.art === "neu") {
        feld.value = "";
        this.eingabeNachziehen();
        this.befehlListe = [];
        this.befehleMalen();
        await this.neueSitzung();
        return;
      }
      if (befehl.art === "archiv") {
        feld.value = "";
        this.eingabeNachziehen();
        this.befehlListe = [];
        this.befehleMalen();
        await this.archivieren();
        return;
      }
      if (befehl.art === "compact") {
        feld.value = "";
        this.eingabeNachziehen();
        this.befehlListe = [];
        this.befehleMalen();
        await this.verdichten();
        return;
      }
      if (befehl.art === "verdichten") {
        feld.value = "";
        this.eingabeNachziehen();
        this.befehlListe = [];
        this.befehleMalen();
        await this.verlaufVerdichten();
        return;
      }
      if (befehl.art === "fehlt") {
        this.blase("sys", befehl.text);
        return;
      }
      if (befehl.art === "eigen") text = befehl.text;
      if (befehl.art === "suche") text = befehl.text;
    }
    this.befehlListe = [];
    this.befehleMalen();
    feld.value = "";
    this.historieMerken(text);
    this.historieIx = -1;
    this.historieEntwurf = "";
    // Auf die eingestellte Höhe zurück: Ein geleerter Kasten, der 12 Zeilen
    // hoch bleibt, nimmt dem Verlauf den Platz weg (smilez, 15.11.).
    this.eingabeNachziehen();
    // **Die eigene Nachricht sofort zeigen**, nicht auf das Echo aus dem
    // Strom warten (Befund smilez 15.11.: „meine Nachricht taucht nicht als
    // chatbubble auf … ich bekomme die Antwort"). Das Echo kommt gleich
    // danach und darf sie nicht doppeln — deshalb wird es erkannt und
    // verworfen.
    this.eigene = { text, knoten: this.blase("ich", text, "web") };
    const auftrag = { text };
    // Die Wahl gilt fuer die Sitzung, nicht nur fuer dieses Fenster: sie geht
    // mit jeder Frage mit. Leer heisst "der Anbieter entscheidet" (5h).
    if (this.aWahl.value) auftrag.anbieter = this.aWahl.value;
    if (this.mWahl.value) auftrag.modell = this.mWahl.value;
    if (this.dWahl.value && this.aWahl.value) auftrag.denken = this.dWahl.value;
    const r = await window.chimera.api("/api/chat/senden", { method: "POST", body: JSON.stringify(auftrag) });
    if (!r.ok) this.blase("sys", r.fehler || "Senden fehlgeschlagen");
    this.kontextLaden();
  }

  async hoeren() {
    let pause = 1000;
    while (this.laeuft) {
      try {
        const r = await window.chimera.api(`/api/chat/strom?seit=${this.seit}`);
        if (r.status === 401) { location.reload(); return; }
        if (r.ok) {
          pause = 1000;
          for (const e of r.ereignisse) {
            this.seit = Math.max(this.seit, e.nr);
            // Der erste Abruf nach dem Laden holt den Puffer nach -- was
            // schon im Verlauf steht, waere sonst doppelt. Deshalb wird beim
            // ersten Durchgang nur die Marke gesetzt.
            if (!this.ersterStrom) this.ereignis(e);
          }
          this.ersterStrom = false;
          continue;
        }
      } catch (_) { /* Netz weg: neu versuchen */ }
      await new Promise((ok) => setTimeout(ok, pause));
      pause = Math.min(pause * 2, 15000);
    }
  }

  ereignis(e) {
    if (this.schreibgeschuetzt) return;
    if (e.art === "eingabe") {
      // Schon gezeigt (eigene Nachricht aus diesem Fenster): nur die Marke
      // lösen, nicht ein zweites Mal anzeigen.
      if (this.eigene && this.eigene.text === e.text) {
        this.eigene = null;
        return;
      }
      this.blase("ich", e.text, e.tuer);
    }
    else if (e.art === "antwort" || e.art === "fehler") {
      this.denkt.textContent = "";
      const d = this.blase("sie", e.text);
      // Denktext des Modells (smilez, 12.12.2026: "optional sehen, was die KI
      // denkt"). ZUGEKLAPPT -- zugeklappt heisst "aus", das ist die Vorgabe;
      // wer ihn lesen will, klappt ihn auf. Kein Zustand im Server: der Text
      // steht schon im Ereignis, und ein ausklappbares Feld braucht keine
      // Einstellung, die man vergessen kann.
      if (e.gedacht) {
        const det = document.createElement("details");
        det.className = "denken";
        const s = document.createElement("summary");
        s.textContent = `Denken (${String(e.gedacht).length} Zeichen)`;
        det.appendChild(s);
        const pre = document.createElement("pre");
        pre.textContent = e.gedacht;
        det.appendChild(pre);
        d.appendChild(det);
      }
      // Werkzeugaufrufe (21.12.2026): eigene, ausklappbare Zeile -- wie der
      // Denktext zugeklappt, kein Zustand im Server.
      const wl = werkzeugListe(e.schritte);
      if (wl) {
        const dw = document.createElement("details");
        dw.className = "werkzeuge";
        const sw = document.createElement("summary");
        sw.textContent = wl.titel;
        dw.appendChild(sw);
        const ul = document.createElement("ul");
        for (const z of wl.zeilen) {
          const li = document.createElement("li");
          const b = document.createElement("span");
          b.className = "w";
          b.textContent = z.werkzeug;
          li.appendChild(b);
          if (z.text) {
            const t = document.createElement("span");
            t.className = "t";
            t.textContent = " " + z.text;
            li.appendChild(t);
          }
          ul.appendChild(li);
        }
        dw.appendChild(ul);
        d.appendChild(dw);
      }
    }
    else if (e.art === "zustand") this.denkt.textContent = e.text;
    else if (e.art === "umgeleitet" || e.art === "wechsel" || e.art === "neu") this.blase("sys", e.text);
    // Der Verlauf ist nach jeder Antwort ein Stück voller: Anzeige nachziehen.
    if (e.art === "antwort" || e.art === "fehler") this.kontextLaden();
  }

  /// Die letzten Eintraege einer Sitzung holen und anzeigen. `vor` ist der
  /// Abstand vom Ende -- damit laesst sich stueckweise rueckwaerts laden.
  async verlaufLaden(sid, vor = 0) {
    const pfad = `/api/chat/lesen?sitzung=${encodeURIComponent(sid)}&max=50&vor=${vor}`;
    const r = await window.chimera.api(pfad);
    if (!r.ok) { this.blase("sys", r.fehler || "Verlauf nicht lesbar"); return null; }
    return r;
  }

  /// Aeltere Eintraege vorne anhaengen und die Scrollposition halten --
  /// sonst springt der Text beim Nachladen unter dem Finger weg.
  async aeterLaden() {
    if (this.laedtAlt || !this.gesamt || !this.sid) return;
    const geladen = this.geladen || 0;
    if (geladen >= this.gesamt) return;
    this.laedtAlt = true;
    try {
      const r = await this.verlaufLaden(this.sid, geladen);
      if (r && r.eintraege && r.eintraege.length) {
        const hoehe = this.liste.scrollHeight;
        const vorne = document.createDocumentFragment();
        for (const e of r.eintraege) {
          const knoten = this.blasenKnoten(e);
          if (knoten) vorne.appendChild(knoten);
        }
        this.liste.insertBefore(vorne, this.liste.firstChild);
        this.umflussSpaeter();
        this.geladen = geladen + r.eintraege.length;
        this.liste.scrollTop = this.liste.scrollHeight - hoehe;
      } else {
        this.geladen = this.gesamt;   // nichts mehr da
      }
    } finally {
      this.laedtAlt = false;
    }
  }

  /// Eine Blase bauen, ohne sie anzuhaengen (fuer das Nachladen oben).
  blasenKnoten(e) {
    const d = document.createElement("div");
    if (!blaseSichtbar(e && e.art, this.metaGemocht())) return null;
    if (!e || e.art === "verdichtet") {
      d.className = "m sys";
      d.textContent = "— verdichtet —";
      return d;
    }
    if (e.art === "system") {
      // Kanalhinweis und Gesichtsausdruck: eigene Systemmeldung im Verlauf
      // (nicht mehr im Text der Nutzernachricht). Nur mit dem Haken
      // „Systemtext" sichtbar -- das entscheidet `blaseSichtbar`.
      d.className = "m sys";
      const meta = document.createElement("span");
      meta.className = "meta";
      meta.textContent = e.inhalt || "";
      d.appendChild(meta);
      return d;
    }
    d.className = "m " + (e.rolle === "user" ? "ich" : "sie");
    const teile = zerlegen(e.inhalt || "");
    if (teile.meta) {
      const m = document.createElement("span");
      m.className = "meta";
      m.textContent = teile.meta;
      d.appendChild(m);
    }
    d.appendChild(document.createTextNode(teile.text));
    return d;
  }

  /// Was zur Wahl steht (nur gemessene Werkzeug-Modelle, Spezialmodelle
  /// getrennt und nicht waehlbar). DESIGN: "Die Modellwahl im Chat".
  async auswahlLaden() {
    const r = await window.chimera.api("/api/chat/auswahl");
    if (!r.ok) { this.aWahl.replaceChildren(this.option("", "Auswahl nicht abrufbar")); return; }
    this.auswahlDaten = r.anbieter || [];
    this.aWahl.replaceChildren(this.option("", "automatisch"));
    for (const a of this.auswahlDaten) {
      this.aWahl.appendChild(this.option(a.id, a.bezeichnung || a.id));
    }
    this.modelleZeigen();
    // Die Wahl gehoert der Sitzung (wahl.json): beim Oeffnen zeigen, was gilt.
    this.wahlZeigen(r.wahl);
  }

  /// Die gespeicherte Wahl in die drei Felder setzen. Rein lesend -- ohne
  /// `wahlMerken`, damit das Laden nichts schreibt.
  wahlZeigen(wahl) {
    if (!wahl) return;
    if (wahl.anbieter && this.auswahlDaten.some((a) => a.id === wahl.anbieter)) {
      this.aWahl.value = wahl.anbieter;
      this.modelleZeigen();
      if (wahl.modell) {
        const da = [...this.mWahl.options].some((o) => o.value === wahl.modell && !o.disabled);
        if (da) { this.mWahl.value = wahl.modell; this.denkenZeigen(); }
      }
      if (wahl.denken) {
        const da = [...this.dWahl.options].some((o) => o.value === wahl.denken);
        if (da) this.dWahl.value = wahl.denken;
      }
    }
  }

  /// Die Wahl der Sitzung sagen. Leer heisst loeschen -- dann entscheidet
  /// wieder die Reihenfolge des Anbieters (5h).
  async wahlMerken() {
    const auftrag = {
      anbieter: this.aWahl.value || "",
      modell: this.mWahl.value || "",
      denken: this.dWahl.value || "",
    };
    const r = await window.chimera.api("/api/chat/wahl", { method: "POST", body: JSON.stringify(auftrag) });
    if (!r.ok) this.blase("sys", `Wahl nicht gespeichert: ${r.fehler || "ohne Grund"}`);
  }

  option(wert, text, gesperrt) {
    const o = document.createElement("option");
    o.value = wert;
    o.textContent = text;
    if (gesperrt) o.disabled = true;
    return o;
  }

  anbieterDaten() {
    return this.auswahlDaten.find((a) => a.id === this.aWahl.value) || null;
  }

  /// Modelle des gewaehlten Anbieters. Spezialmodelle stehen **da**, sind
  /// aber nicht waehlbar -- sonst raetselt jemand, wo sein Modell bleibt.
  modelleZeigen() {
    const a = this.anbieterDaten();
    this.mWahl.replaceChildren();
    this.dWahl.replaceChildren(this.option("", "—"));
    if (!a) { this.mWahl.appendChild(this.option("", "automatisch")); this.dWahl.disabled = true; return; }
    const chat = a.chat || [];
    if (!chat.length) {
      this.mWahl.appendChild(this.option("", "kein Modell mit Werkzeugen"));
    } else {
      for (const m of chat) {
        this.mWahl.appendChild(this.option(m.modell, m.modell));
      }
    }
    if ((a.spezial || []).length) {
      const g = document.createElement("optgroup");
      g.label = "Spezialmodelle (nicht für den Chat)";
      for (const m of a.spezial) g.appendChild(this.option(m.modell, `${m.modell} — ${m.art}`, true));
      this.mWahl.appendChild(g);
    }
    if ((a.unbekannt || []).length) {
      const g = document.createElement("optgroup");
      g.label = "Werkzeuge nicht gemessen";
      for (const m of a.unbekannt) g.appendChild(this.option(m.modell, m.modell, true));
      this.mWahl.appendChild(g);
    }
    this.denkenZeigen();
  }

  /// Nur die Denkstufen, die dieses Modell wirklich kann.
  denkenZeigen() {
    const a = this.anbieterDaten();
    const m = a && (a.chat || []).find((x) => x.modell === this.mWahl.value);
    const stufen = (m && m.denkstufen) || [];
    this.dWahl.replaceChildren();
    if (!stufen.length) {
      this.dWahl.appendChild(this.option("", "keine"));
      this.dWahl.disabled = true;
      return;
    }
    this.dWahl.disabled = false;
    this.dWahl.appendChild(this.option("", "Vorgabe"));
    for (const st of stufen) this.dWahl.appendChild(this.option(st, st));
  }

  /// Einen neuen Chat anfangen. Titel optional -- ohne setzt der Agent ihn
  /// aus dem ersten Satz (Regel „Sitzungen sind Themen").
  async neueSitzung() {
    let titel = "";
    try { titel = (window.prompt("Titel fuer den neuen Chat (leer = spaeter aus dem ersten Satz)", "") || "").trim(); }
    catch (_) { titel = ""; }
    if (titel.length > 80) titel = titel.slice(0, 80);
    const r = await window.chimera.api("/api/chat/neu", {
      method: "POST", body: JSON.stringify(titel ? { titel } : {}),
    });
    if (!r.ok) { this.blase("sys", r.fehler?.text || r.fehler || "Chat nicht angelegt"); return; }
    await this.sitzungenLaden();
  }

  /// Den laufenden Chat ins Archiv schieben (ohne neuen anzufangen).
  async archivieren() {
    const sicher = window.confirm("Diesen Chat ins Archiv schieben? Lesbar bleibt er, "
      + "die naechste Nachricht beginnt einen neuen Chat.");
    if (!sicher) return;
    const r = await window.chimera.api("/api/chat/archivieren", { method: "POST", body: "{}" });
    if (!r.ok) { this.blase("sys", r.fehler?.text || r.fehler || "nicht archiviert"); return; }
    await this.sitzungenLaden();
  }

  /// Verlauf mechanisch verdichten (Befehl /verdichten): alte Runden werden
  /// durch den Bericht mit Verweis auf verlauf.jsonl ersetzt — ohne Modell.
  async verlaufVerdichten() {
    const r = await window.chimera.api("/api/chat/verdichte", { method: "POST", body: "{}" });
    if (!r.ok) { this.blase("sys", r.fehler?.text || r.fehler || "Verdichten fehlgeschlagen"); return; }
    if (r.vorher === r.nachher) {
      this.blase("sys", "Nichts zu verdichten — der Verlauf ist kurz (letzte Runden bleiben immer wörtlich).");
    } else {
      this.blase("sys", `Verlauf verdichtet: ${r.vorher} → ${r.nachher} Nachrichten (Bericht mit Verweis, ohne Modell)`);
    }
    this.kontextLaden();
  }

  /// !-Shell-Durchgriff: `!befehl` über das Werkzeug run_command des Dienstes.
  /// Die Ausgabe steht danach im Verlauf und ist Kontext der nächsten Runde.
  async shellBefehl(befehl) {
    if (!befehl) return;
    this.blase("ich", "! " + befehl);
    const r = await window.chimera.api("/api/chat/shell", {
      method: "POST", body: JSON.stringify({ command: befehl }),
    });
    if (!r.ok) {
      this.blase("sys", (r.fehler && (r.fehler.text || r.fehler)) || "Shell fehlgeschlagen");
      return;
    }
    this.blase("sie", r.ausgabe || "(keine Ausgabe)");
    this.kontextLaden();
  }

  /// Verlauf verdichten (LTSC-Wörterbuch, verlustfrei). Der Originaltext
  /// bleibt im Protokoll; ersetzt wird nur, was das Modell liest.
  async verdichten() {
    const r = await window.chimera.api("/api/chat/verdichten", { method: "POST", body: "{}" });
    if (!r.ok) { this.blase("sys", r.fehler?.text || r.fehler || "Verdichten fehlgeschlagen"); return; }
    if (r.eintraege) {
      this.blase("sys", `Verlauf verdichtet: ${r.eintraege} Phrasen im Wörterbuch, ~${r.vorher} → ~${r.nachher} Token (verlustfrei)`);
    } else {
      this.blase("sys", "Keine wiederkehrende Phrase gefunden — der Verlauf bleibt, wie er ist.");
    }
    this.kontextLaden();
  }

  /// Kontextfüllstand holen und anzeigen (20.12.2026, smilez: „es fehlt
  /// noch ein Indikator dafür, damit der User weiß wie voll der Kontext
  /// schon ist"). Geholt wird beim Öffnen, nach jeder Antwort und nach dem
  /// Verdichten; die Zahl kommt vom Dienst (Session.kontext), nicht geraten.
  async kontextLaden() {
    try {
      const r = await window.chimera.api("/api/chat/kontext");
      if (r.ok) this.kontextZeigen(r);
    } catch (_) { /* Anzeige ist Beiwerk — ein Fehler hier stört nichts */ }
  }

  kontextZeigen(k) {
    if (!this.kontextText || !this.kontextBalken) return;
    if (!k || !k.fenster) {
      this.kontextBalken.style.width = "0";
      this.kontextText.textContent = "Kontext ?";
      if (this.kontextEl) this.kontextEl.title = "Kontextfenster unbekannt (kein Anbieter)";
      return;
    }
    const p = Math.max(0, Math.min(100, Number(k.prozent) || 0));
    this.kontextBalken.style.width = p + "%";
    this.kontextBalken.className = p >= 95 ? "rot" : (p >= 75 ? "gelb" : "");
    const ku = (v) => (v >= 1000 ? (v / 1000).toFixed(1).replace(".", ",") + "k" : String(v));
    this.kontextText.textContent = `Kontext ${p} % (${ku(k.genutzt)} / ${ku(k.fenster)})`;
    if (this.kontextEl) {
      const bei = k.verdichtet_bei ? ` — verdichtet bei ~${ku(k.verdichtet_bei)}` : "";
      this.kontextEl.title = `Geschätzt: ~${k.genutzt} von ${k.fenster} Token${bei}; automatisch verdichtet ab der Schwelle, /compact verdichtet jetzt`;
    }
  }

  async sitzungenLaden() {
    const r = await window.chimera.api("/api/chat/sitzungen");
    if (!r.ok) return;
    this.haupt = r.haupt;
    this.wahl.replaceChildren();
    const o = (wert, text) => { const x = document.createElement("option"); x.value = wert; x.textContent = text; this.wahl.appendChild(x); };
    o(r.haupt, "Aktuelle (Haupt)");
    if (r.alt) o(r.alt, "Vorherige (nur lesbar)");
    // Das Archiv als Liste mit **Titel und Datum** (smilez, 09.12.2026:
    // "Archiv sollte ein dropdown menü mit Chat Titel und timestamp sein").
    // Die Ablage liefert je Eintrag {id, titel, zeit}; aeltere Fassungen
    // gaben nur eine Kennung -- beides wird gelesen, damit ein alter Dienst
    // das Fenster nicht leer laesst.
    for (const a of r.archiv || []) {
      const id = typeof a === "string" ? a : a.id;
      const titel = typeof a === "string" ? id : (a.titel || id);
      let wann = "";
      if (a && a.zeit) {
        try {
          wann = new Date(a.zeit * 1000).toLocaleString("de-DE",
            { day: "2-digit", month: "2-digit", year: "numeric",
              hour: "2-digit", minute: "2-digit" });
        } catch (_) { wann = ""; }
      }
      o(id, (wann ? `${titel} — ${wann}` : titel) + " (Archiv)");
    }
    // Der Verlauf kommt beim Oeffnen der Seite -- nicht erst beim Umschalten.
    this.sid = r.haupt;
    this.wahl.value = r.haupt;
    await this.verlaufZeigen();
  }

  async sitzungWechseln() {
    this.sid = this.wahl.value;
    this.eigene = null;
    this.schreibgeschuetzt = this.sid !== this.haupt;
    this.liste.replaceChildren();
    this.gesicht = null;              // wurde mit entfernt
    this.geladen = 0;
    this.seit = 0;
    if (this.gesichtWahl && this.gesichtWahl.checked) this.gesichtSetzen(true);
    await this.verlaufZeigen();
  }

  /// Den Verlauf der gewaehlten Sitzung anzeigen -- beim Laden UND beim
  /// Wechseln derselbe Weg, damit nach einem Neuladen nichts fehlt.
  async verlaufZeigen() {
    if (!this.sid) return;
    const r = await this.verlaufLaden(this.sid, 0);
    if (!r) return;
    this.gesamt = r.gesamt || 0;
    this.geladen = (r.eintraege || []).length;
    for (const e of r.eintraege || []) {
      const k = this.blasenKnoten(e);
      if (k) this.liste.appendChild(k);
    }
    this.liste.scrollTop = this.liste.scrollHeight;
  }
}
// An der Klasse, damit der Node-Test sie ohne DOM erreicht.
ChimeraChat.weichtAus = weichtAus;
ChimeraChat.zerlegen = zerlegen;
ChimeraChat.blaseSichtbar = blaseSichtbar;
ChimeraChat.eingabeHoehe = eingabeHoehe;
ChimeraChat.listenFolge = listenFolge;
ChimeraChat.historieSchritt = historieSchritt;
ChimeraChat.befehlLesen = befehlLesen;
ChimeraChat.befehleFiltern = befehleFiltern;
ChimeraChat.befehlDeuten = befehlDeuten;
ChimeraChat.CHAT_BEFEHLE = CHAT_BEFEHLE;
ChimeraChat.atWort = atWort;
ChimeraChat.werkzeugListe = werkzeugListe;
ChimeraChat.dauerText = dauerText;
ChimeraChat.befehlFuellen = befehlFuellen;
ChimeraChat.griffHoehe = griffHoehe;
ChimeraChat.EINGABE_MIN = EINGABE_MIN;

customElements.define("chimera-chat", ChimeraChat);
