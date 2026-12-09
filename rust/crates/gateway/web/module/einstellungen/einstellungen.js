"use strict";
// **Eigener Geltungsbereich, und zwar zwingend.** Die Modulskripte des
// Rahmens sind klassische Skripte: sie teilen sich EINEN globalen
// Namensraum. `anzeige.js` deklariert bereits `const STIL` — eine zweite
// Deklaration im selben Skriptverbund ist ein SyntaxError, und dann läuft
// **das ganze Modul** nicht: der Reiter bleibt leer, ohne Fehlermeldung
// (am Gerät gesehen, 15.11.2026). Die Kapselung macht das unmöglich.
(() => {
// Einstellungen-Modul (DESIGN, Regel „Einstellungen am Gerät"): Bildschirm
// (Kontrast, Helligkeit, Nachtfenster), Mikrofon und Tonausgabe samt
// Lautstärke, und das Kennwort der Oberfläche.
//
// **Kein eigener Zustand.** Was hier steht, kommt aus zwei Quellen, die es
// schon gibt: Kontrast und Helligkeit liegen in der Avatar-Ablage des Dienstes
// (`einstellungen/avatar.json`, Op `avatar_setzen`), Mikrofon und Lautsprecher
// im `AudioSchalter` desselben Dienstes (Op `audio_setzen`). Diese Seite ist
// eine zweite Tür zu denselben Werten, keine zweite Wahrheit — sie schreibt
// nichts selbst und merkt sich nichts.
//
// Das Kennwort prüft und schreibt das Gateway allein (es hält den Hash); die
// Vorprüfung hier ist Bequemlichkeit, nicht die Entscheidung.

const STIL = `
  /* Volle Breite wie alle anderen Reiter — die halbe Seite war eine
     Eigenmaechtigkeit dieses Moduls (smilez, 15.11.). */
  :host { display:block; padding:1rem; }
  h3 { margin:.2rem 0 .6rem; font:1rem/1.3 system-ui, sans-serif; }
  .karte { border:1px solid var(--rd); border-radius:.6rem; padding:.75rem;
           margin:0 0 .75rem; background:var(--fl); }
    /* Nur die Überschrift der Karte ist ein Block: ein <strong> mitten im
     Satz („nur für die aktuelle Zone“) darf den Satz nicht zerreißen. */
  .karte > strong { display:block; margin:0 0 .4rem; }
  .zeile { display:flex; align-items:center; gap:.6rem; flex-wrap:wrap; }
  .zeile .wert { color:var(--gedimmt); font-size:.85rem; margin-left:auto; }
  label { display:block; font-size:.85rem; color:var(--gedimmt); margin:.5rem 0 .2rem; }
  input[type=range] { width:100%; }
  input[type=time], input[type=password] {
           width:100%; font:inherit; padding:.4rem; border-radius:.4rem;
           border:1px solid var(--rd); background:var(--bg); color:var(--tx); }
  label.schalter { display:flex; align-items:center; gap:.45rem; color:var(--tx);
           font-size:.9rem; margin:.35rem 0 .6rem; }
  label.schalter input { width:1.1rem; height:1.1rem; }
  button { background:var(--ak); color:#0b0d12; border:0; border-radius:.4rem;
           padding:.4rem .9rem; font:inherit; cursor:pointer; }
  button.zweit { background:var(--rd); color:var(--tx); }
  button:disabled { opacity:.6; cursor:default; }
  .klein { color:var(--gedimmt); font-size:.85rem; margin:.35rem 0 0; }
  .fehler { color:var(--fehler); } .gut { color:#7be0a0; } .meldung { color:#ffd989; }
  .aus { color:#ff9b9b; } .an { color:#7be0a0; }
  /* Zeittabelle: 24 Zeilen, je Stunde ein Feld. Das Raster nimmt den Platz,
     den es braucht, und bleibt auf dem Handy bedienbar (kein Scrollen
     waagerecht). */
  #fenster_liste { display:grid; gap:.15rem; margin:.4rem 0; }
  .stunde { display:flex; align-items:center; gap:.5rem; }
  .stunde > span { width:3.4rem; font-size:.85rem; color:var(--gedimmt); }
  .stunde > input { flex:1; min-width:0; font:inherit; font-size:.85rem;
           padding:.25rem .4rem; border-radius:.35rem;
           border:1px solid var(--rd); background:var(--bg); color:var(--tx); }
  .stunde > input.rot { border-color:var(--fehler); }
`;

/// Wie ein Audio-Kanal in Worten aussieht (reine Funktion, ohne DOM —
/// `tests/js/einstellungen_seite.mjs` prüft sie).
///
/// Der Punkt: **Ist der Kanal aus, bleibt die eingestellte Lautstärke
/// sichtbar.** „aus, 0 %" wäre gelogen (der Regler steht auf 80), und ein
/// bloßes „aus" verschweigt, was beim Einschalten kommt.
function audioText(audio, was) {
  if (!audio) return "nicht lesbar";
  const an = was === "mikrofon" ? !!audio.mikrofon_an : !!audio.lautsprecher_an;
  const roh = was === "mikrofon" ? audio.lautstaerke_mikrofon
                                  : audio.lautstaerke_lautsprecher;
  const prozent = (typeof roh === "number" && isFinite(roh)) ? `${roh} %` : "nicht messbar";
  if (an) return `an · ${prozent}`;
  return roh === null || roh === undefined ? "aus" : `aus · ${prozent} gilt beim Einschalten`;
}

/// Was die Seite vor dem Absenden prüft. `null` heißt: abschicken.
///
/// Die Entscheidung fällt im Gateway (Länge, Gleichheit, altes Passwort); was
/// hier steht, ist die billige Vorprüfung, damit ein Tippfehler keine
/// Anfrage kostet. Beide Regeln nennen **denselben** Grund wie der Server —
/// zwei verschiedene Texte für denselben Fehler verwirren nur.
const PASSWORT_MIN = 8;
function passwortFehler(alt, neu, wiederholung) {
  if (!alt) return "Bitte das bisherige Passwort eingeben.";
  if (!neu || neu.length < PASSWORT_MIN) {
    return `Das neue Passwort braucht mindestens ${PASSWORT_MIN} Zeichen.`;
  }
  if (neu !== wiederholung) return "Die beiden neuen Eingaben sind nicht gleich.";
  return null;
}

class ChimeraEinstellungen extends HTMLElement {
  connectedCallback() {
    this.attachShadow({ mode: "open" });
    this.shadowRoot.innerHTML = `<link rel="stylesheet" href="/basis.css">
      <style>${STIL}</style>
      <h3>Einstellungen</h3>

      <div class="karte">
        <strong>Bildschirm</strong>
        <label for="kontrast">Kontrast: <span id="kwert">45</span> %</label>
        <input type="range" id="kontrast" min="0" max="100" step="5" value="45">
        <p class="klein">Hebt alle Farben gemeinsam an — für helle Räume (kein
        Lichtsensor am Gerät).</p>
      </div>

      <div class="karte">
        <strong>Ruhezeit vor einer Idle-Animation</strong>
        <p class="klein">Nach dieser Zeit läuft <em>einmal</em> Kaffee, Joint
        oder Bong durch (je nach Tageszeit) und danach steht wieder das
        Ruhegesicht. Ein Systemzustand bricht sie jederzeit ab.</p>
        <label for="filler_min">kürzeste Ruhe (Minuten)</label>
        <input type="number" id="filler_min" min="1" max="120" step="1" value="5">
        <label for="filler_max">längste Ruhe (Minuten)</label>
        <input type="number" id="filler_max" min="1" max="120" step="1" value="15">
        <label for="filler_sperre">Sperre je Ausdruck (Minuten)</label>
        <input type="number" id="filler_sperre" min="1" max="600" step="1" value="20">
        <label for="filler_sekunden">Standzeit ohne eigene Länge (Sekunden)</label>
        <input type="number" id="filler_sekunden" min="1" max="120" step="1" value="20">
        <button class="knopf" id="filler_setzen">Ruhezeit setzen</button>
        <p class="klein" id="filler_grenze"></p>
      </div>

      <div class="karte">
        <strong>Wer kommt wann</strong>
        <p class="klein">Welcher Ausdruck zu welcher Stunde laufen darf — und
        wie gern: <code>1</code> ist normal, <code>0.25</code> selten. Eine
        leere Stunde heißt Ruhe. Mehrere Ausdrücke werden mit Komma getrennt
        (<code>COFFEE 1, JOINT 0.5</code>); ohne Zahl gilt 1. Gespeichert wird
        als Fensterliste — gleiche Nachbarstunden werden zusammengefasst.</p>
        <p class="klein" id="fenster_bekannt">bekannt: —</p>
        <div id="fenster_liste"><p class="klein">wird geladen …</p></div>
        <p class="zeile">
          <button class="knopf" id="fenster_setzen">Zeittabelle setzen</button>
          <button class="zweit" id="fenster_verwerfen">Eingaben verwerfen</button>
        </p>
        <p class="klein" id="fenster_meldung"></p>
      </div>

      <div class="karte">
        <strong>Kostenpause</strong>
        <p class="klein">Kostenpflichtige Anbieter (DeepSeek) rufen in diesem
        Fenster <em>nicht</em> an — Ollama im eigenen Netz läuft weiter.
        Gilt auch dann, wenn im Chat ausdrücklich ein kostenpflichtiges Modell
        gewählt ist: sonst wäre der Schutz über die Modellwahl abschaltbar.</p>
        <div class="zeile">
          <button id="kostenpause_an">—</button>
          <span class="wert" id="kostenpause_wert">—</span>
        </div>
        <label for="kostenpause_von">von</label>
        <input type="time" id="kostenpause_von" value="01:45">
        <label for="kostenpause_bis">bis</label>
        <input type="time" id="kostenpause_bis" value="11:00">
        <p class="zeile">
          <button class="zweit" id="kostenpause_zeiten">Zeiten übernehmen</button>
        </p>
        <p class="klein" id="kostenpause_grund"></p>
      </div>

      <div class="karte">
        <strong>Helligkeit jetzt</strong>
        <p class="klein" id="zone">—</p>
        <label for="helligkeit_jetzt">Aktuelle Helligkeit: <span id="jwert">—</span> von 255</label>
        <input type="range" id="helligkeit_jetzt" min="20" max="255" step="5" value="255">
        <p class="klein">Gilt <strong>nur für die aktuelle Zone</strong> (Tag oder
        Nacht) und nur bis zum nächsten Wechsel — danach nimmt das Gerät wieder
        die Dimmstufe aus dem Avatar-Reiter. Die Tag-/Nacht-Werte selbst stehen
        dort beim Nachtfenster.</p>
        <p class="zeile">
          <button class="zweit" id="zurueck">Zurück auf Tag/Nacht-Einstellung</button>
          <span class="wert" id="jstatus">—</span>
        </p>
      </div>

      <div class="karte">
        <strong>Mikrofon</strong>
        <div class="zeile">
          <button id="mikrofon">aus</button>
          <span class="wert" id="mikrofon_wert">—</span>
        </div>
        <label for="mikrofon_pegel">Lautstärke: <span id="mwert">—</span> %</label>
        <input type="range" id="mikrofon_pegel" min="0" max="100" step="5" value="80">
        <p class="klein">Grundstellung ist <em>aus</em>: Das Gerät hört nicht
        zu, solange es nichts damit anfängt. Im Aus bleibt die eingestellte
        Lautstärke gemerkt.</p>
      </div>

      <div class="karte">
        <strong>Tonausgabe</strong>
        <div class="zeile">
          <button id="lautsprecher">aus</button>
          <span class="wert" id="lautsprecher_wert">—</span>
        </div>
        <label for="lautsprecher_pegel">Lautstärke: <span id="lwert">—</span> %</label>
        <input type="range" id="lautsprecher_pegel" min="0" max="100" step="5" value="80">
        <p class="klein">Der Freigabeton schaltet die Wiedergabe selbst an und
        danach wieder aus.</p>
      </div>

      <div class="karte">
        <strong>Sprache / Language</strong>
        <label for="sprache">Oberfläche</label>
        <select id="sprache">
          <option value="de">Deutsch</option>
          <option value="en">English</option>
        </select>
        <p class="klein">Gilt für die Reiter und die Anmeldung. Die Texte in den
        Modulen selbst folgen später — sie sind noch deutsch.</p>
      </div>

      <div class="karte">
        <strong>Kennwort ändern</strong>
        <label for="alt">Bisheriges Kennwort</label>
        <input type="password" id="alt" autocomplete="current-password">
        <label for="neu">Neues Kennwort</label>
        <input type="password" id="neu" autocomplete="new-password">
        <label for="wiederholung">Neues Kennwort wiederholen</label>
        <input type="password" id="wiederholung" autocomplete="new-password">
        <p class="klein">Mindestens ${PASSWORT_MIN} Zeichen. Andere offene
        Anmeldungen werden dabei abgemeldet.</p>
        <p><button id="pw_aendern">Kennwort ändern</button></p>
      </div>

      <p id="meldung" class="klein"></p>`;
    this.$ = (id) => this.shadowRoot.getElementById(id);
    this._binden();
    this.laden();
  }

  _melden(text, art = "") {
    const m = this.$("meldung");
    if (!m) return;
    m.textContent = text;
    m.className = "klein " + art;
  }

  _binden() {
    // Bildschirm: alle sechs Werte gehen über denselben Weg
    // (`/api/einstellungen/display` → Op `avatar_setzen`). Nur beim Loslassen
    // senden — jede Zwischenstufe zu schreiben hieße, je Pixel eine Datei zu
    // ersetzen.
    const kontrast = this.$("kontrast");
    kontrast.oninput = () => { this.$("kwert").textContent = kontrast.value; };
    kontrast.onchange = () => this.setzenDisplay("kontrast", Number(kontrast.value));
    const fs = this.$("filler_setzen");
    if (fs) fs.onclick = () => this.fillerSetzen();
    const fsz = this.$("fenster_setzen");
    if (fsz) fsz.onclick = () => this.fensterSetzen();
    const fve = this.$("fenster_verwerfen");
    if (fve) fve.onclick = () => this._fensterZeichnen(this.fensterGeladen);
    // Die vorübergehende Helligkeit: derselbe Weg wie die anderen Werte,
    // aber der Dienst hängt Zone und Wechsel selbst an (er weiß, in welcher
    // Zone er gerade schaltet).
    const jetzt = this.$("helligkeit_jetzt");
    jetzt.oninput = () => { this.$("jwert").textContent = jetzt.value; };
    jetzt.onchange = () => this.setzenDisplay("helligkeit_jetzt", Number(jetzt.value));
    this.$("zurueck").onclick = () => this.setzenDisplay("helligkeit_jetzt", "zurueck");

    // Sprache: eine Ansichtssache dieses Browsers, keine Geräteeinstellung.
    // Deshalb localStorage statt Ablage im Dienst — und ein Neuladen, damit
    // die Reiter mit dem neuen Wert aufgebaut werden (kein halber Zustand).
    const sprache = this.$("sprache");
    sprache.value = (window.chimera && window.chimera.sprache) || "de";
    sprache.onchange = () => {
      try { localStorage.setItem("chimera.sprache", sprache.value); } catch (_) {}
      location.reload();
    };

    // Audio: der Knopf schaltet, der Regler stellt ein.
    this.$("mikrofon").onclick = () => this.schalten("mikrofon");
    this.$("lautsprecher").onclick = () => this.schalten("lautsprecher");
    for (const [id, was] of [["mikrofon_pegel", "mikrofon"],
                             ["lautsprecher_pegel", "lautsprecher"]]) {
      const e = this.$(id);
      e.onchange = () => this.pegelSetzen(was, Number(e.value));
    }

    this.$("pw_aendern").onclick = () => this.kennwortAendern();

    // Kostenpause: ein Schalter und zwei Zeiten. Geschrieben wird beim
    // Dienst (er besitzt die Ablage), das Gateway reicht nur durch.
    const kan = this.$("kostenpause_an");
    if (kan) {
      kan.onclick = () => this.kostenpauseSetzen("aktiv", kan.dataset.an !== "1");
    }
    const kz = this.$("kostenpause_zeiten");
    if (kz) {
      kz.onclick = async () => {
        await this.kostenpauseSetzen("von", this.$("kostenpause_von").value);
        await this.kostenpauseSetzen("bis", this.$("kostenpause_bis").value);
      };
    }
  }

  async laden() {
    const r = await window.chimera.api("/api/einstellungen/stand");
    if (!r.ok) { this._melden("Nicht lesbar: " + text(r), "fehler"); return; }
    if (r.display) {
      this._displayFuellen(r.display);
      // Das Raster nur beim Laden zeichnen: sonst wuerde eine ungespeicherte
      // Eingabe beim naechsten Reglerzug weggewischt.
      this._fensterZeichnen(r.display.filler_fenster);
    }
    if (r.audio) this._audioFuellen(r.audio);
    else this._melden("Audio nicht verfügbar: " + (r.audio_fehler || "kein Gerät"), "meldung");
    await this.kostenpauseLaden();
    await this.ausdrueckeLaden();
  }

  /// Die bekannten Ausdrücke holen — sie sind die Wächter gegen Tippfehler im
  /// Stundenraster. Ein Name, den die Bibliothek nicht kennt, käme nie; ihn
  /// still anzunehmen hieße, eine Zeile ohne Wirkung zu speichern.
  /// Ohne Dienst oder ohne Recht bleibt die Liste leer — dann wird nur
  /// geprüft, was in der Tabelle schon steht, und das steht als Hinweis da.
  async ausdrueckeLaden() {
    this.bekannt = [];
    try {
      const r = await window.chimera.api("/api/anzeige/ausdruecke");
      if (r && r.ok && Array.isArray(r.ausdruecke)) {
        this.bekannt = r.ausdruecke.map((e) => String(e.name || "")).filter(Boolean);
      }
    } catch (_) { /* Liste ist Beiwerk, kein Grund, die Seite zu leeren */ }
    const ziel = this.$("fenster_bekannt");
    if (ziel) {
      ziel.textContent = this.bekannt.length
        ? "bekannt: " + this.bekannt.join(", ")
        : "bekannte Ausdrücke nicht lesbar — Namen werden ungeprüft übernommen";
    }
  }

  // --- Zeittabelle: Stundenraster -------------------------------------
  //
  // Gespeichert wird eine **Fensterliste** `[[von, bis, {Name: Gewicht}]]`,
  // bedient wird ein **Raster** über 24 Stunden: das ist die Frage, die man
  // sich stellt ("was kommt morgens?"), und die Fensterlogik muss niemand im
  // Kopf haben. Die Umrechnung in beide Richtungen steht als reine Funktion
  // an der Klasse — `tests/js/einstellungen_seite.mjs` prüft die ECHTE Datei.

  /// Fensterliste → 24 Stunden. `von <= Stunde < bis`, wie im Dienst.
  static stundenAusFenster(fenster) {
    const h = [];
    for (let i = 0; i < 24; i += 1) h.push({});
    for (const e of Array.isArray(fenster) ? fenster : []) {
      if (!Array.isArray(e) || e.length !== 3) continue;
      const von = Number(e[0]);
      const bis = Number(e[1]);
      const namen = e[2] && typeof e[2] === "object" ? e[2] : {};
      if (!isFinite(von) || !isFinite(bis)) continue;
      for (let i = Math.max(0, von); i < Math.min(24, bis); i += 1) {
        h[i] = Object.assign({}, namen);
      }
    }
    return h;
  }

  /// 24 Stunden → Fensterliste. Gleiche Nachbarstunden werden zusammengefasst,
  /// leere Stunden fallen weg (nicht abgedeckt heißt im Dienst: Ruhe).
  static fensterAusStunden(stunden) {
    const gleich = (a, b) => {
      const ka = Object.keys(a).sort();
      const kb = Object.keys(b).sort();
      return ka.length === kb.length
        && ka.every((k, i) => k === kb[i] && Number(a[k]) === Number(b[k]));
    };
    const out = [];
    let von = null;
    let namen = null;
    for (let i = 0; i < 24; i += 1) {
      const h = (stunden && stunden[i]) || {};
      if (Object.keys(h).length === 0) {
        if (von !== null) { out.push([von, i, namen]); von = null; namen = null; }
        continue;
      }
      if (von !== null && gleich(namen, h)) continue;
      if (von !== null) out.push([von, i, namen]);
      von = i;
      namen = Object.assign({}, h);
    }
    if (von !== null) out.push([von, 24, namen]);
    return out;
  }

  /// 24 Stunden als Textzeilen für die Eingabefelder.
  static stundenText(stunden) {
    return (stunden || []).map((h) => Object.keys(h).sort()
      .map((n) => `${n} ${h[n]}`).join(", "));
  }

  /// Textzeilen → 24 Stunden. Rückgabe: `{stunden, fehler}`; `fehler` nennt
  /// Stunde und Grund, damit die Zeile markiert werden kann.
  static textStunden(zeilen, bekannt) {
    const erlaubt = Array.isArray(bekannt) ? bekannt : [];
    const stunden = [];
    const fehler = [];
    for (let i = 0; i < 24; i += 1) {
      const roh = String((zeilen && zeilen[i]) || "").trim();
      const h = {};
      if (roh === "") { stunden.push(h); continue; }
      for (const stueck of roh.split(",")) {
        const teil = stueck.trim();
        if (teil === "") continue;
        const m = teil.match(/^([A-Za-z0-9_.-]+)(?:\s*[:=]?\s*(\S+))?$/);
        if (!m) { fehler.push({ stunde: i, grund: `„${teil}“ ist kein Ausdruck` }); continue; }
        const name = m[1];
        const gewicht = m[2] === undefined ? 1 : Number(String(m[2]).replace(",", "."));
        if (!isFinite(gewicht) || gewicht <= 0) {
          fehler.push({ stunde: i, grund: `${name}: Gewicht muss über 0 liegen` });
          continue;
        }
        if (erlaubt.length && !erlaubt.includes(name)) {
          fehler.push({ stunde: i, grund: `${name} kennt die Bibliothek nicht` });
          continue;
        }
        h[name] = gewicht;
      }
      stunden.push(h);
    }
    return { stunden, fehler };
  }

  /// Das Raster zeichnen. `fenster` ist die Fensterliste aus dem Stand.
  _fensterZeichnen(fenster) {
    const liste = this.$("fenster_liste");
    if (!liste) return;
    this.fensterGeladen = Array.isArray(fenster) ? fenster : [];
    const stunden = this.constructor.stundenAusFenster(this.fensterGeladen);
    const texte = this.constructor.stundenText(stunden);
    liste.innerHTML = texte.map((t, i) => {
      const stunde = String(i).padStart(2, "0");
      return `<div class="stunde"><span>${stunde}–${String(i + 1).padStart(2, "0")}</span>`
        + `<input data-h="${i}" value="${t.replace(/"/g, "&quot;")}" `
        + `placeholder="—" aria-label="Ausdrücke um ${stunde} Uhr"></div>`;
    }).join("");
    const m = this.$("fenster_meldung");
    if (m) m.textContent = "";
  }

  /// Alle Zeilen einlesen, prüfen, und bei Fehlern **nichts** schreiben.
  async fensterSetzen() {
    const liste = this.$("fenster_liste");
    const meldung = this.$("fenster_meldung");
    if (!liste || !meldung) return;
    const felder = liste.querySelectorAll("input[data-h]");
    const zeilen = [];
    felder.forEach((f) => { zeilen[Number(f.dataset.h)] = f.value; });
    const { stunden, fehler } = this.constructor.textStunden(zeilen, this.bekannt);
    felder.forEach((f) => f.classList.remove("rot"));
    if (fehler.length) {
      for (const f of fehler) {
        const el = liste.querySelector(`input[data-h="${f.stunde}"]`);
        if (el) el.classList.add("rot");
      }
      meldung.className = "klein fehler";
      meldung.textContent = "nichts geändert — " + fehler
        .map((f) => `${String(f.stunde).padStart(2, "0")} Uhr: ${f.grund}`).join(" · ");
      return;
    }
    const fenster = this.constructor.fensterAusStunden(stunden);
    if (fenster.length === 0) {
      meldung.className = "klein fehler";
      meldung.textContent = "nichts geändert — die Tabelle wäre leer; "
        + "eine leere Tabelle heißt: nie ein Filler";
      return;
    }
    const r = await window.chimera.api("/api/einstellungen/display",
      { method: "POST", body: JSON.stringify({ feld: "filler_fenster", wert: fenster }) });
    if (!r.ok) {
      meldung.className = "klein fehler";
      meldung.textContent = "Nicht gesetzt: " + text(r);
      return;
    }
    if (r.display) {
      this._displayFuellen(r.display);
      this._fensterZeichnen(r.display.filler_fenster);
    }
    meldung.className = "klein gut";
    meldung.textContent = `gesetzt — ${fenster.length} Fenster: `
      + fenster.map(([v, b]) => `${String(v).padStart(2, "0")}–${String(b).padStart(2, "0")}`).join(", ");
  }

  // --- Kostenpause ---------------------------------------------------
  //
  // Getrennte Ablage (`config/kostenpause.json`) und deshalb ein eigener
  // Weg: sie gehört nicht zu `einstellungen/avatar.json`. Ist sie nicht
  // lesbar, steht der Grund da — nicht die Vorgabe als wäre sie gültig.

  //: Was die Karte ueber den Zustand sagt -- rein, damit pruefbar.
  //: Ein Hinweis (kaputte Ablage) wird genannt, nicht verschwiegen: sonst
  //: sieht "an" aus wie eine gueltige Einstellung.
  static kostenpauseText(k) {
    if (!k || typeof k !== "object") return "nicht lesbar";
    if (k.aktiv !== true) return "aus";
    const ran = `${k.von || "01:45"}–${k.bis || "11:00"}`;
    const hinweise = Array.isArray(k.hinweise) ? k.hinweise : [];
    return hinweise.length ? `an (${ran}) · ${hinweise.join(" · ")}`
                           : `an (${ran})`;
  }

  async kostenpauseLaden() {
    try {
      const r = await window.chimera.api("/api/einstellungen/kostenpause");
      if (!r.ok) {
        this.$("kostenpause_wert").textContent = "nicht verfügbar";
        this.$("kostenpause_grund").textContent = text(r);
        return;
      }
      this._kostenpauseFuellen(r.kostenpause || {});
    } catch (e) {
      this.$("kostenpause_grund").textContent = "Nicht lesbar: " + e;
    }
  }

  _kostenpauseFuellen(k) {
    const an = this.$("kostenpause_an");
    const aktiv = k.aktiv === true;
    an.textContent = aktiv ? "an" : "aus";
    an.dataset.an = aktiv ? "1" : "0";
    this.$("kostenpause_von").value = k.von || "01:45";
    this.$("kostenpause_bis").value = k.bis || "11:00";
    this.$("kostenpause_wert").textContent =
      this.constructor.kostenpauseText(k);
    const hinweise = Array.isArray(k.hinweise) ? k.hinweise : [];
    this.$("kostenpause_grund").textContent = hinweise.length
      ? hinweise.join(" · ")
      : (aktiv
         ? "Kostenpflichtige Anbieter ruhen in diesem Fenster."
         : "AUS — kostenpflichtige Anbieter werden rund um die Uhr genutzt.");
  }

  async kostenpauseSetzen(feld, wert) {
    try {
      const r = await window.chimera.api("/api/einstellungen/kostenpause",
                                         { feld, wert });
      if (!r.ok) {
        this.$("kostenpause_grund").textContent = "Abgelehnt: " + text(r);
        return;
      }
      if (r.kostenpause) this._kostenpauseFuellen(r.kostenpause);
      if (r.meldung) this._melden(r.meldung, "meldung");
    } catch (e) {
      this.$("kostenpause_grund").textContent = "Nicht gesetzt: " + e;
    }
  }

  _displayFuellen(w) {
    const k = this.$("kontrast");
    k.max = String(w.kontrast_max || 100);
    k.value = String(w.kontrast ?? 45);
    this._fillerFuellen(w);
    this.$("kwert").textContent = k.value;

    // Helligkeit jetzt: Regler zeigt, was gerade gilt (Überlagerung oder die
    // eingestellte Dimmstufe der Zone) — und sagt, worauf er schaltet.
    const zone = w.zone === "nacht" ? "Nacht" : "Tag";
    const grund = w.nacht_dimmen ? `Nachtfenster ${w.nacht_von}–${w.nacht_bis}`
                                 : "Nachtfenster aus (immer Tag-Helligkeit)";
    this.$("zone").textContent = `Gerade gilt die ${zone}-Zone (${grund}).`;
    const eingestellt = w.zone === "nacht" ? w.helligkeit_nacht : w.helligkeit_tag;
    const wert = w.helligkeit_jetzt_gilt && typeof w.helligkeit_jetzt === "number"
      ? w.helligkeit_jetzt : eingestellt;
    const j = this.$("helligkeit_jetzt");
    j.value = String(wert ?? 255);
    this.$("jwert").textContent = j.value;
    this.$("jstatus").textContent = w.helligkeit_jetzt_gilt
      ? `vorübergehend, gilt bis ${w.wechsel_um || "zum Wechsel"}`
      : `Einstellung der Zone (${eingestellt ?? "—"})`;
    for (const h of w.hinweise || []) this._melden(h, "meldung");
  }

  _audioFuellen(a) {
    this.audio = a;
    this.$("mikrofon_wert").textContent = audioText(a, "mikrofon");
    this.$("lautsprecher_wert").textContent = audioText(a, "lautsprecher");
    for (const [id, was, knopf] of [["mikrofon_pegel", "mikrofon", "mikrofon"],
                                    ["lautsprecher_pegel", "lautsprecher", "lautsprecher"]]) {
      const roh = was === "mikrofon" ? a.lautstaerke_mikrofon : a.lautstaerke_lautsprecher;
      const e = this.$(id);
      const anzeige = this.$(was === "mikrofon" ? "mwert" : "lwert");
      if (typeof roh === "number") {
        e.value = String(roh);
        anzeige.textContent = String(roh);
      } else {
        anzeige.textContent = "nicht messbar";
      }
      e.oninput = () => { anzeige.textContent = e.value; };
      const b = this.$(knopf);
      const an = was === "mikrofon" ? !!a.mikrofon_an : !!a.lautsprecher_an;
      b.textContent = an ? "an — ausschalten" : "aus — einschalten";
      b.className = an ? "an" : "aus";
    }
  }

  /// Ruhezeit aus dem Stand fuellen (smilez, 25.11.2026).
  _fillerFuellen(w) {
    const lo = this.$("filler_min");
    const hi = this.$("filler_max");
    const g = w.filler_ruhe_grenze || [1, 120];
    if (!lo || !hi) return;
    lo.min = String(g[0]); lo.max = String(g[1]);
    hi.min = String(g[0]); hi.max = String(g[1]);
    if (typeof w.filler_ruhe_min_minuten === "number") lo.value = String(w.filler_ruhe_min_minuten);
    if (typeof w.filler_ruhe_max_minuten === "number") hi.value = String(w.filler_ruhe_max_minuten);
    // Sperre je Ausdruck: wie lange derselbe Filler fruehestens wieder
    // kommen darf. Stand bis 03.12. als Konstante im Dienst.
    const sp = this.$("filler_sperre");
    if (sp && typeof w.filler_sperre_minuten === "number") {
      sp.value = String(w.filler_sperre_minuten);
    }
    const sek = this.$("filler_sekunden");
    if (sek && typeof w.filler_sekunden === "number") {
      sek.value = String(w.filler_sekunden);
    }
    const ziel = this.$("filler_grenze");
    if (ziel) ziel.textContent = `erlaubt: ${g[0]} bis ${g[1]} Minuten`;
  }

  /// Beide Grenzen setzen — eine nach der anderen, weil die Ablage je Feld
  /// prueft. Erst die Grenze, die sich nicht verschiebt, damit die Spanne
  /// nie verdreht wird (die Ablage ordnet zwar, aber ein Zwischenstand waere
  /// schon geschrieben).
  async fillerSetzen() {
    const lo = Number(this.$("filler_min").value);
    const hi = Number(this.$("filler_max").value);
    if (!isFinite(lo) || !isFinite(hi)) {
      this._melden("Bitte zwei Zahlen eintragen", "fehler");
      return;
    }
    const erst = lo <= hi ? [lo, hi] : [hi, lo];
    await this.setzenDisplay("filler_ruhe_min_minuten", erst[0]);
    await this.setzenDisplay("filler_ruhe_max_minuten", erst[1]);
    const sp = this.$("filler_sperre");
    if (sp && isFinite(Number(sp.value))) {
      await this.setzenDisplay("filler_sperre_minuten", Number(sp.value));
    }
    const sek = this.$("filler_sekunden");
    if (sek && isFinite(Number(sek.value))) {
      await this.setzenDisplay("filler_sekunden", Number(sek.value));
    }
    this._melden(`Ruhezeit: ${erst[0]} bis ${erst[1]} Minuten`, "gut");
  }

  async setzenDisplay(feld, wert) {
    this._melden("…");
    const r = await window.chimera.api("/api/einstellungen/display",
      { method: "POST", body: JSON.stringify({ feld, wert }) });
    if (!r.ok) { this._melden("Nicht gesetzt: " + text(r), "fehler"); return; }
    if (r.display) this._displayFuellen(r.display);
    this._melden(r.meldung || "gesetzt", "gut");
  }

  async schalten(was) {
    const zustand = this.audio || {};
    const an = was === "mikrofon" ? !!zustand.mikrofon_an : !!zustand.lautsprecher_an;
    const r = await window.chimera.api("/api/einstellungen/audio",
      { method: "POST", body: JSON.stringify({ feld: was, wert: !an }) });
    if (!r.ok) { this._melden("Nicht geschaltet: " + text(r), "fehler"); return; }
    if (r.audio) this._audioFuellen(r.audio);
    this._melden(r.meldung || "geschaltet", "gut");
  }

  async pegelSetzen(was, prozent) {
    const r = await window.chimera.api("/api/einstellungen/audio",
      { method: "POST", body: JSON.stringify({ feld: "lautstaerke", was, wert: prozent }) });
    if (!r.ok) { this._melden("Nicht gesetzt: " + text(r), "fehler"); return; }
    if (r.audio) this._audioFuellen(r.audio);
    this._melden(r.meldung || "gesetzt", "gut");
  }

  async kennwortAendern() {
    const alt = this.$("alt").value;
    const neu = this.$("neu").value;
    const wiederholung = this.$("wiederholung").value;
    const grund = passwortFehler(alt, neu, wiederholung);
    if (grund) { this._melden(grund, "fehler"); return; }
    const knopf = this.$("pw_aendern");
    knopf.disabled = true;
    const r = await window.chimera.api("/api/einstellungen/passwort",
      { method: "POST", body: JSON.stringify({ alt, neu, wiederholung }) });
    knopf.disabled = false;
    if (!r.ok) { this._melden("Nicht geändert: " + text(r), "fehler"); return; }
    this.$("alt").value = this.$("neu").value = this.$("wiederholung").value = "";
    this._melden(r.meldung || "Kennwort geändert", "gut");
  }
}

/// Was das Gateway als Fehler geschickt hat, als Satz. Drei Formen, weil die
/// Routen unterschiedlich antworten — ein „[object Object]" hilft niemandem.
function text(antwort) {
  const f = antwort && antwort.fehler;
  if (typeof f === "string") return f;
  if (f && typeof f.text === "string") return f.text;
  return "unbekannter Fehler (" + (antwort && antwort.status) + ")";
}

// Die beiden Rechnungen hängen an der Klasse, damit
// `tests/js/einstellungen_seite.mjs` die ECHTE Datei prüfen kann (kein
// Nachbau der Formel) — ein klassisches Skript kennt kein `export`.
ChimeraEinstellungen.audioText = audioText;
ChimeraEinstellungen.passwortFehler = passwortFehler;

if (!customElements.get("chimera-einstellungen")) {
  customElements.define("chimera-einstellungen", ChimeraEinstellungen);
}
})();
