"use strict";
// Status-Modul (DESIGN 5m): zeigt Zeilen, die das Gateway liefert -- Gruppe, Titel,
// Text, Balken, Stufe. Neue Messungen kommen allein aus dem Gateway (status.rs,
// `sonden()`); dieses Element kennt keine einzelne Messung. Werte nur per textContent.
class ChimeraStatus extends HTMLElement {
  connectedCallback() {
    this.attachShadow({ mode: "open" });
    this.shadowRoot.innerHTML = `
      <link rel="stylesheet" href="/basis.css">
      <style>
        :host { display:block; padding:1rem; }
        h3 { margin:1rem 0 .25rem; font-size:.8rem; color:var(--gedimmt); text-transform:uppercase; letter-spacing:.05em; }
        .z { padding:.45rem 0; border-bottom:1px solid var(--rd); }
        .k { display:flex; align-items:center; gap:.6rem; }
        /* Der Titel nimmt den Platz, alles andere haengt rechts zusammen:
           [Titel] .... [Knopf] [Zustand]. Kein Auseinanderziehen -- der
           Zustand bekommt keine feste Breite mehr (smilez, 30.11.2026). */
        .t { color:var(--gedimmt); flex:1 1 auto; }
        .w { text-align:right; white-space:nowrap; }
        .bahn { height:.35rem; background:var(--rd); border-radius:.2rem; margin-top:.3rem; overflow:hidden; }
        .bahn > div { height:100%; background:#7be0a0; }
        .warnung .bahn > div, .warnung .w { background:#ffd989; color:#ffd989; }
        .kritisch .bahn > div, .kritisch .w { background:var(--fehler); color:var(--fehler); }
        .unbekannt .w { color:var(--gedimmt); }
        .ok .w { color:var(--tx); }
        .warnung .bahn > div, .kritisch .bahn > div { color:inherit; }
        small { color:var(--gedimmt); }
        button.stumm { background:transparent; color:var(--gedimmt); border:1px solid var(--rd); border-radius:.3rem; font:inherit; font-size:.8rem; cursor:pointer; padding:.15rem .5rem; white-space:nowrap; }
        button.stumm:hover { color:var(--tx); border-color:#3a4157; }
        button.stumm:disabled { opacity:.4; cursor:default; }
      </style>
      <div id="t"></div><p><small id="zeit"></small></p>`;
    this.laden();
    this.takt = setInterval(() => this.laden(), 3000);
  }
  disconnectedCallback() { clearInterval(this.takt); }
  async laden() {
    const r = await window.chimera.api("/api/status/messwerte");
    const t = this.shadowRoot.getElementById("t");
    t.replaceChildren();
    if (!r.ok) {
      const d = document.createElement("div"); d.className = "z kritisch";
      d.textContent = "Fehler: " + (r.fehler || "nicht erreichbar"); t.appendChild(d); return;
    }
    let gruppe = null;
    // Dienste, fuer die es einen Knopf gibt -- dieselbe Liste wie in der
    // Route (/api/status/neustart). Der Knopf schickt nur den NAMEN; der
    // Dienst beendet sich dann selbst und systemd startet ihn neu.
    const KNOPF = ["chimera", "chimera-gateway", "chimera-runner", "chimera-sohelper"];
    for (const z of r.zeilen || []) {
      if (z.gruppe !== gruppe) {
        gruppe = z.gruppe;
        const h = document.createElement("h3"); h.textContent = gruppe; t.appendChild(h);
      }
      const d = document.createElement("div"); d.className = "z " + (z.stufe || "unbekannt");
      const k = document.createElement("div"); k.className = "k";
      const a = document.createElement("span"); a.className = "t"; a.textContent = z.titel;
      const b = document.createElement("span"); b.className = "w"; b.textContent = z.text;
      // Der Knopf steht NUR an Dienstzeilen, fuer die es einen gibt. Der
      // Titel im Status ist der Unit-Name ohne ".service".
      // Die Gruppe heisst "Dienste" -- die Grossschreibung im Bild macht das
      // CSS (text-transform). Ein Vergleich gegen "DIENSTE" trifft nie, und
      // dann steht der Knopf nirgends (Fehler vom 29.11., erst am Geraet
      // gesehen). Deshalb ohne Ruecksicht auf Schreibweise.
      k.append(a);
      if (String(z.gruppe || "").toLowerCase() === "dienste" && KNOPF.includes(z.titel)) {
        const knopf = document.createElement("button");
        // Beschriftung statt blossem Symbol: ein nacktes Pfeil-Icon zwischen
        // zwei Textspalten liest niemand als "Dienst neu starten".
        knopf.textContent = "↻ Dienst neu starten";
        knopf.title = z.titel + ".service neu starten";
        knopf.className = "stumm";
        knopf.onclick = async () => {
          if (!window.confirm("Dienst " + z.titel + " neu starten?")) return;
          knopf.disabled = true;
          const q = await window.chimera.api("/api/status/neustart", {
            method: "POST", body: JSON.stringify({ dienst: z.titel }),
          });
          knopf.disabled = false;
          if (!q.ok) {
            const f = document.createElement("div");
            f.className = "z kritisch";
            f.textContent = "Neustart gescheitert: " + ((q.fehler && q.fehler.text) || q.fehler || "?");
            d.appendChild(f);
            return;
          }
          this.laden();
        };
        k.append(knopf);
      }
      k.append(b);
      d.appendChild(k);
      if (typeof z.anteil === "number") {
        const bahn = document.createElement("div"); bahn.className = "bahn";
        const f = document.createElement("div"); f.style.width = Math.max(0, Math.min(100, z.anteil)) + "%";
        bahn.appendChild(f); d.appendChild(bahn);
      }
      t.appendChild(d);
    }
    // Wo kein Knopf steht, steht der Grund: Laeufer und Ausfuehrer werden
    // ueber Sockets gestartet und fahren bei Bedarf selbst hoch -- ein
    // "Neustart" waere dort eine Bezeichnung ohne Inhalt.
    this.shadowRoot.getElementById("zeit").textContent = "Stand: " + new Date().toLocaleTimeString();
  }
}
customElements.define("chimera-status", ChimeraStatus);
