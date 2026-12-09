"use strict";
// Modul Wahl (DESIGN 5h, 5r): zeigt, was das Gateway benutzt -- Modellkette,
// Teilstuecke, Suchquellen. Aenderbar ist hier nur der Strom-Schalter; alles
// Gesendete geht durch /api/wahl/*, das Gateway prueft Recht und Eingabe.
// Eine Eigenschaft des Gateways, nicht dieses Browsers: der Schalter gilt
// gleichzeitig fuer Telegram und die Kommandozeile.
class ChimeraWahl extends HTMLElement {
  connectedCallback() {
    this.attachShadow({ mode: "open" });
    this.shadowRoot.innerHTML = `
      <link rel="stylesheet" href="/basis.css">
      <style>
        :host { display:block; padding:1rem; }
        h3 { margin:.2rem 0 .5rem; }
        .karte { border:1px solid var(--rd); border-radius:.6rem; padding:.75rem; margin:.75rem 0; background:var(--fl); }
        .kopf { display:flex; justify-content:space-between; gap:.5rem; flex-wrap:wrap; align-items:baseline; }
        .klein { color:var(--gedimmt); font-size:.85rem; }
        ul { margin:.3rem 0 0; padding-left:1.1rem; font-size:.9rem; }
        ul.kette { padding-left:0; list-style:none; }
        ul.kette li { display:flex; align-items:center; gap:.3rem; padding:.15rem 0; }
        ul.kette .verweis { flex:1; word-break:break-all; }
        button.klein-knopf { padding:.1rem .4rem; font-size:.85rem; }
        button { background:var(--ak); color:#0b0d12; border:0; border-radius:.4rem; padding:.35rem .8rem; font:inherit; cursor:pointer; }
        button.stumm { background:var(--rd); color:var(--tx); }
        .ja { color:#7be0a0; } .nein { color:var(--gedimmt); }
        .fehler { color:var(--fehler); } .meldung { color:#ffd989; }
      </style>
      <h3>Wahl des Gateways</h3>
      <p class="klein">Diese Einstellungen gelten fuer alle Tueren: Chat, Telegram und Kommandozeile.</p>
      <div id="liste"></div>
      <p id="meldung" class="fehler"></p>`;
    this.$ = (id) => this.shadowRoot.getElementById(id);
    this.laden();
  }

  el(tag, text, klasse) {
    const e = document.createElement(tag);
    if (text !== undefined) e.textContent = text;
    if (klasse) e.className = klasse;
    return e;
  }

  post(pfad, body) {
    return window.chimera.api(pfad, { method: "POST", body: JSON.stringify(body) });
  }

  async laden() {
    const liste = this.$("liste");
    const r = await window.chimera.api("/api/wahl/lesen");
    liste.replaceChildren();
    if (!r.ok) {
      liste.appendChild(this.el("p", "Fehler: " + (r.fehler && r.fehler.text || r.fehler || "nicht erreichbar"), "fehler"));
      return;
    }
    const w = r.wahl || {};
    this.ketteListe = (w.reihenfolge || []).filter((x) => typeof x === "string");

    // Teilstuecke (Strom)
    const strom = this.el("div", undefined, "karte");
    const kopf = this.el("div", undefined, "kopf");
    kopf.append(this.el("strong", "Teilstuecke (Strom)"), this.el("span", r.strom ? "an" : "aus", r.strom ? "ja" : "nein"));
    strom.append(kopf, this.el("p", "An: Ollama schickt die Antwort in Stuecken, das Gateway setzt sie zusammen. Aus: eine Antwort am Stueck.", "klein"));
    const b = this.el("button", r.strom ? "Ausschalten" : "Einschalten", "stumm");
    const aus = this.el("div", undefined, "klein");
    b.onclick = async () => {
      b.disabled = true;
      const a = await this.post("/api/wahl/strom", { an: !r.strom });
      if (a.ok) { this.laden(); return; }
      b.disabled = false;
      aus.className = "fehler";
      aus.textContent = (a.fehler && a.fehler.text) || a.fehler || "Fehler";
    };
    strom.append(b, aus);
    liste.appendChild(strom);

    // Modellkette: sortieren und kuerzen. Gesendet wird immer die ganze Liste
    // -- eine Stelle, die den Wert prueft (daten::feld_wert_pruefen).
    const reihe = this.el("div", undefined, "karte");
    reihe.appendChild(this.el("strong", "Modellkette"));
    const rl = (w.reihenfolge || []).filter((x) => typeof x === "string");
    const kettenAusgabe = this.el("div", undefined, "klein");
    if (rl.length) {
      const ul = this.el("ul");
      ul.className = "kette";
      rl.forEach((x, i) => {
        const li = this.el("li");
        li.appendChild(this.el("span", x, "verweis"));
        const hoch = this.el("button", "▲", "stumm klein-knopf");
        hoch.title = "nach oben";
        hoch.disabled = i === 0;
        hoch.onclick = () => this.kette(i, i - 1);
        const runter = this.el("button", "▼", "stumm klein-knopf");
        runter.title = "nach unten";
        runter.disabled = i === rl.length - 1;
        runter.onclick = () => this.kette(i, i + 1);
        const weg = this.el("button", "✕", "gefahr klein-knopf");
        weg.title = "aus der Kette nehmen";
        weg.onclick = () => this.kette(i, -1);
        li.append(hoch, runter, weg);
        ul.appendChild(li);
      });
      reihe.appendChild(ul);
    } else {
      reihe.appendChild(this.el("p", "Keine Vorgabe: es gilt das erstes Modell, das Werkzeuge kann.", "klein"));
    }
    reihe.appendChild(kettenAusgabe);
    reihe.appendChild(this.el("p", "Die Reihenfolge bestimmt, welches Modell zuerst gefragt wird. Ein Modell ohne Werkzeuge wird bei Aufgaben mit Werkzeugen übersprungen.", "klein"));
    reihe.appendChild(this.el("p", "Modelle anlegen tust du im Modul Ollama (Server) bzw. Anbieter; /model im Telegram schreibt in dieselbe Datei.", "klein"));
    liste.appendChild(reihe);
    // Kandidaten erst holen, wenn die Kette steht: sie brauchen die Anbieter-
    // und Modellliste. Fehler dabei duerfen die Kette nicht kaputtmachen --
    // deshalb eigener Block mit eigener Meldung.
    await this.kandidaten(reihe, rl);

    // Suchquellen: ansehen, hinzufuegen, entfernen.
    //
    // Erlaubt sind nur die drei aus DESIGN (Tabelle "Suchquellen"):
    // `ollama`, `ddg` und `searxng:<adresse>`. Eine fremde oeffentliche
    // SearXNG ist bewusst keine Vorgabe -- wer eine will, tippt seine eigene
    // Adresse ein. Geprueft wird im Gateway (daten::feld_wert_pruefen); was
    // es ablehnt, sagt es im Klartext.
    const quellen = (w.suche && w.suche.quellen) || [];
    const suche = this.el("div", undefined, "karte");
    suche.appendChild(this.el("strong", "Suchquellen"));
    const qListe = this.el("ul");
    if (quellen.length) {
      for (const x of quellen) {
        const li = this.el("li");
        li.appendChild(this.el("span", x === "ollama" ? "ollama (Schlüssel aus der Umgebung)" : x, "verweis"));
        const weg = this.el("button", "✕", "gefahr klein-knopf");
        weg.title = "Quelle entfernen";
        weg.onclick = () => this.sucheSetzen(quellen.filter((y) => y !== x));
        li.append(weg);
        qListe.appendChild(li);
      }
    } else {
      qListe.appendChild(this.el("li", "Keine Quelle eingetragen: die Websuche meldet dann \"keine_quelle\".", "klein"));
    }
    suche.appendChild(qListe);

    const qWahl = this.el("select");
    for (const [wert, text] of [["ollama", "ollama (Schlüssel aus der Umgebung)"],
                                ["ddg", "ddg (DuckDuckGo, ohne Schlüssel — Opt-in)"],
                                ["searxng", "searxng (eigene Instanz)"]]) {
      const o = document.createElement("option");
      o.value = wert; o.textContent = text;
      qWahl.appendChild(o);
    }
    const qAdr = this.el("input");
    qAdr.placeholder = "http://127.0.0.1:8888";
    qAdr.className = "klein";
    qAdr.style.display = "none";
    qWahl.onchange = () => { qAdr.style.display = qWahl.value === "searxng" ? "" : "none"; };
    const qKnopf = this.el("button", "Hinzufügen", "stumm");
    const qMeldung = this.el("p", "", "klein");
    qKnopf.onclick = () => {
      const wert = qWahl.value === "searxng" ? "searxng:" + qAdr.value.trim() : qWahl.value;
      this.sucheSetzen([...quellen, wert], qMeldung);
    };
    const qReihe = this.el("div", undefined, "klein");
    qReihe.append(qWahl, qAdr, qKnopf);
    suche.append(qReihe, qMeldung);
    suche.appendChild(this.el("p", "Reihenfolge gilt: die erste Quelle, die antwortet, gewinnt. In wahl.json unter suche.quellen.", "klein"));
    liste.appendChild(suche);

    for (const m of r.meldungen || []) {
      liste.appendChild(this.el("p", m.quelle + ": " + m.text, "meldung"));
    }
  }

  // Kandidaten zum Hinzufuegen: alle Modelle der eingetragenen Anbieter,
  // die noch nicht in der Kette stehen. Ein Verweis ist "<anbieter>/<modell>"
  // -- genau die Form, die daten::feld_wert_pruefen verlangt.
  async kandidaten(eltern, kette) {
    const box = this.el("div", undefined, "klein");
    box.textContent = "Kandidaten werden geladen …";
    eltern.appendChild(box);
    let r;
    try {
      r = await window.chimera.api("/api/anbieter/liste");
    } catch (e) {
      box.textContent = "Anbieter nicht lesbar: " + e;
      return;
    }
    if (!r.ok) {
      box.className = "fehler";
      box.textContent = "Anbieter nicht lesbar: " + ((r.fehler && r.fehler.text) || r.fehler || "?");
      return;
    }
    const vorhanden = new Set(kette);
    const kandidaten = [];
    for (const a of r.anbieter || []) {
      if (a.an === false) continue;
      let k;
      try {
        k = await window.chimera.api("/api/anbieter/katalog?id=" + encodeURIComponent(a.id));
      } catch (e) { continue; }
      const modelle = (k && k.katalog && k.katalog.modelle) || {};
      for (const name of Object.keys(modelle)) {
        const v = a.id + "/" + name;
        if (!vorhanden.has(v)) kandidaten.push(v);
      }
    }
    box.replaceChildren();
    if (!kandidaten.length) {
      box.textContent = "Keine weiteren Modelle gefunden — Katalog im Modul Ollama holen.";
      return;
    }
    const auswahl = this.el("select");
    for (const v of kandidaten.sort()) {
      const o = document.createElement("option");
      o.value = v; o.textContent = v;
      auswahl.appendChild(o);
    }
    const knopf = this.el("button", "In die Kette", "stumm");
    knopf.onclick = async () => {
      knopf.disabled = true;
      const liste = [...(this.ketteListe || []), auswahl.value];
      const a = await this.post("/api/wahl/reihenfolge", { reihenfolge: liste });
      if (!a.ok) {
        box.className = "fehler";
        box.textContent = (a.fehler && a.fehler.text) || a.fehler || "nicht gespeichert";
        knopf.disabled = false;
        return;
      }
      this.laden();
    };
    const text = this.el("p", "Modell hinzufügen (" + kandidaten.length + " verfügbar)");
    box.append(text, auswahl, knopf);
  }

  // Suchquellen als ganze Liste setzen -- eine Handlung, ein Wert.
  async sucheSetzen(quellen, meldung) {
    const m = meldung || this.$("meldung");
    if (m) { m.className = "klein"; m.textContent = "speichere …"; }
    const a = await this.post("/api/wahl/suche", { quellen });
    if (!a.ok) {
      if (m) {
        m.className = "fehler";
        m.textContent = (a.fehler && a.fehler.text) || a.fehler || "nicht gespeichert";
      }
      return;
    }
    this.laden();
  }

  // Sortieren und Kuerzen der Kette. Eine Handlung = eine ganze Liste:
  // so gibt es keine Teilzustaende und nur eine Pruefung im Dienst.
  async kette(von, nach) {
    const liste = (this.ketteListe || []).slice();
    if (von < 0 || von >= liste.length) return;
    if (nach < 0) liste.splice(von, 1);
    else if (nach < liste.length) [liste[von], liste[nach]] = [liste[nach], liste[von]];
    else return;
    const meldung = this.$("meldung");
    meldung.textContent = "";
    const r = await this.post("/api/wahl/reihenfolge", { reihenfolge: liste });
    if (!r.ok) {
      meldung.textContent = (r.fehler && r.fehler.text) || r.fehler || "Fehler";
      return;
    }
    this.laden();
  }
}
customElements.define("chimera-wahl", ChimeraWahl);
