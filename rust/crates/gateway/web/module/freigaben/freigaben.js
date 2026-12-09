"use strict";
// Modul Freigaben (DESIGN, Regel "Freigabe je Werkzeug auf Zeit").
// Je Werkzeug drei Modi (Vorgabe smilez, 14.11.2026): **positivliste**
// (einzeln fragen), **offen** (alles ausser Negativliste) und
// **offen_nach_vorschlag** (offen nur fuer Ziele, die der Nutzer angenommen
// hat -- der Agent darf sie vorschlagen, wirken tun sie erst durch die
// Annahme). **Kein Ablauf mehr**
// (Entscheidung smilez, 13.11.2026): eine Freigabe bleibt offen, bis der
// Nutzer sie schliesst; statt still zuzumachen erinnert ein Ton alle
// `erinnern_alle` Sekunden. Die Negativliste gilt immer. Der Agent kann hier
// nichts; nur der Nutzer ueber diese Seite oder /frei in Telegram -- beide
// schreiben dieselbe Datei.
class ChimeraFreigaben extends HTMLElement {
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
        .offen { color:#ffd989; } .zu { color:var(--gedimmt); } .ja { color:#7be0a0; }
        .fehler { color:var(--fehler); } .meldung { color:#ffd989; }
        label.klein { display:block; margin-top:.4rem; }
        select, input { background:var(--fl); color:var(--tx); border:1px solid var(--rd); border-radius:.4rem; padding:.35rem; font:inherit; box-sizing:border-box; }
        input { width:100%; margin:.2rem 0 .4rem; }
        button { background:var(--ak); color:#0b0d12; border:0; border-radius:.4rem; padding:.35rem .8rem; font:inherit; cursor:pointer; margin:.2rem .2rem 0 0; }
        button.stumm { background:var(--rd); color:var(--tx); }
        button.gefahr { background:var(--fehler); }
        ul { margin:.3rem 0 0; padding-left:1.1rem; font-size:.9rem; }
      </style>
      <h3>Freigaben</h3>
      <p class="klein">Je Werkzeug drei Modi: <strong>einzeln fragen</strong> (nur Ziele auf der Positivliste), <strong>offen</strong> (alles, was nicht auf der Negativliste steht) oder <strong>offen nach Vorschlag</strong> (der Agent schlägt Programme vor, du nimmst an — erst dann laufen sie). Eine Freigabe <strong>läuft nicht mehr ab</strong>: sie bleibt offen, bis du sie schließt. Ein Ton kann daran erinnern, ist aber <strong>aus, solange du ihn nicht einschaltest</strong>. Die Negativliste gilt immer. Der Agent kann hier nichts ändern.</p>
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

  // Wie lange steht die Freigabe schon offen? Kein "läuft ab in" mehr --
  // eine Frist gibt es nicht.
  seitText(seit, jetzt) {
    if (!seit) return "seit unbekannt";
    const s = Math.max(0, jetzt - seit);
    if (s < 90) return `seit ${s} s`;
    if (s < 5400) return `seit ${Math.round(s / 60)} min`;
    if (s < 172800) return `seit ${Math.round(s / 3600)} h`;
    return `seit ${Math.round(s / 86400)} Tagen`;
  }

  async laden() {
    const liste = this.$("liste");
    const r = await window.chimera.api("/api/freigaben/lesen");
    liste.replaceChildren();
    if (!r.ok) {
      liste.appendChild(this.el("p", "Fehler: " + (r.fehler && r.fehler.text || r.fehler || "nicht erreichbar"), "fehler"));
      return;
    }
    const jetzt = r.jetzt || Math.round(Date.now() / 1000);
    const w = (r.freigaben && r.freigaben.werkzeuge) || {};
    for (const name of r.werkzeuge || []) {
      liste.appendChild(this.karte(name, w[name] || {}, jetzt));
    }
    liste.appendChild(this.el("p", "Jede Entscheidung wird protokolliert (auch das Ja).", "klein"));
  }

  karte(name, e, jetzt) {
    // Offen ist offen: kein Ablauf mehr. Ein `bis` aus dem Altbestand zaehlt
    // nur, solange es nicht vorbei ist (dieselbe Regel wie in Rust).
    const offen = e.modus === "offen" && (!e.bis || e.bis > jetzt);
    const nachVorschlag = e.modus === "offen_nach_vorschlag";
    const angenommen = (e.positiv || []).length;
    const k = this.el("div", undefined, "karte");
    const kopf = this.el("div", undefined, "kopf");
    // Der dritte Modus ist **nicht** "offen": dort laeuft nur, was angenommen
    // wurde. Wer ihn wie "offen" beschriftet, verspricht mehr, als gilt.
    const zustand = offen
      ? "offen — " + this.seitText(e.seit, jetzt)
      : nachVorschlag
        ? `offen nach Vorschlag (${angenommen} angenommen)`
        : "fragt einzeln (Positivliste)";
    kopf.append(
      this.el("strong", name),
      this.el("span", zustand, offen || nachVorschlag ? "offen" : "zu")
    );
    k.append(kopf);

    const positiv = (e.positiv || []).join(", ");
    const negativ = (e.negativ || []).join(", ");

    // Freigeben: keine Dauerwahl, dafür der Abstand der Erinnerung.
    const zeile = this.el("div");
    const auswahl = this.el("select");
    // Der Ton ist **opt-in** (Entscheidung smilez, 13.11.): er gehoert zu
    // offenen Rueckfragen, nicht zu jeder Freigabe. Vorgabe: ohne Ton.
    for (const [wert, text] of [["0", "ohne Ton (Vorgabe)"], ["300", "alle 5 Minuten"], ["600", "alle 10 Minuten"], ["1800", "alle 30 Minuten"]]) {
      const o = this.el("option", text);
      o.value = wert;
      auswahl.appendChild(o);
    }
    auswahl.value = String(e.erinnern_alle == null ? 0 : e.erinnern_alle);
    const frei = this.el("button", "Freigeben");
    const zu = this.el("button", offen ? "Freigabe beenden" : "Einzeln fragen", "stumm");
    const vorschlag = this.el("button", nachVorschlag ? "Vorschlag-Modus (an)" : "Offen nach Vorschlag", "stumm");
    const aus = this.el("div", undefined, "klein");
    const schicken = async (wert, extra) => {
      aus.className = "klein";
      aus.textContent = "";
      const a = await this.post("/api/freigaben/setzen", { werkzeug: name, wert, ...(extra || {}) });
      if (!a.ok) {
        aus.className = "fehler";
        aus.textContent = (a.fehler && a.fehler.text) || a.fehler || "Fehler";
        return;
      }
      this.laden();
    };
    const listen = () => ({ positiv: e.positiv || [], negativ: e.negativ || [], notiz: e.notiz || "" });
    frei.onclick = () => {
      schicken({ modus: "offen", erinnern_alle: Number(auswahl.value), ...listen() });
    };
    zu.onclick = () => schicken({ modus: "positivliste", ...listen() });
    vorschlag.onclick = () => schicken({ modus: "offen_nach_vorschlag", ...listen() });
    zeile.append(auswahl, " ", frei, vorschlag, zu, aus);
    k.append(zeile);

    // Vorschlaege des Agenten: annehmen oder verwerfen. Ein Vorschlag wirkt
    // nie von selbst -- hier entscheidet der Nutzer, nicht der Agent.
    const vor = e.vorschlaege || [];
    if (vor.length) {
      k.append(this.el("label", "Vorschläge des Agenten (wirken erst nach deiner Annahme)", "klein"));
      const ul = this.el("ul");
      for (const v of vor) {
        const li = this.el("li");
        li.append(this.el("span", v.ziel + (v.notiz ? " — " + v.notiz : "")));
        const ja = this.el("button", "Annehmen");
        ja.onclick = () => schicken(null, { annehmen: v.ziel });
        const nein = this.el("button", "Verwerfen", "stumm");
        nein.onclick = () => schicken(null, { verwerfen: v.ziel });
        li.append(" ", ja, nein);
        ul.appendChild(li);
      }
      k.append(ul);
    }

    // Listen
    const lp = this.el("input");
    lp.value = positiv;
    lp.placeholder = "erlaubte Ziele, mit Komma getrennt";
    const ln = this.el("input");
    ln.value = negativ;
    ln.placeholder = "immer gesperrte Ziele, mit Komma getrennt";
    const speichern = this.el("button", "Listen speichern", "stumm");
    speichern.onclick = () => {
      const teile = (t) => t.split(",").map((x) => x.trim()).filter((x) => x.length);
      schicken({
        modus: e.modus || "positivliste",
        erinnern_alle: e.erinnern_alle == null ? 0 : e.erinnern_alle,
        positiv: teile(lp.value),
        negativ: teile(ln.value),
        notiz: e.notiz || "",
      });
    };
    k.append(this.el("label", "Positivliste (gilt immer für diese Ziele)", "klein"), lp);
    k.append(this.el("label", "Negativliste (gilt immer)", "klein"), ln);
    k.append(speichern);
    if (e.notiz) k.append(this.el("p", e.notiz, "klein"));
    return k;
  }
}
customElements.define("chimera-freigaben", ChimeraFreigaben);
