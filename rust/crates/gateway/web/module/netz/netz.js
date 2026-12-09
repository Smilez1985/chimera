"use strict";
// Modul Netz (DESIGN, Regel "Tailscale -- gelesen, nicht gesteuert").
//
// Zeigt den Zustand des Tailnets und schaltet es an oder aus. Was hier
// sichtbar ist, kommt allein vom Gateway (`op: tailscale`); geschaltet wird
// ueber `tailscale_steuern`, und das haengt an der Freigabe `tailscale` --
// die Antwort nennt den Grund, wenn sie fehlt. Werte nur per textContent.
class ChimeraNetz extends HTMLElement {
  connectedCallback() {
    this.attachShadow({ mode: "open" });
    this.shadowRoot.innerHTML = `
      <link rel="stylesheet" href="/basis.css">
      <style>
        :host { display:block; padding:1rem; }
        h3 { margin:.2rem 0 .5rem; }
        .karte { border:1px solid var(--rd); border-radius:.6rem; padding:.75rem; margin:.75rem 0; background:var(--fl); }
        .klein { color:var(--gedimmt); font-size:.85rem; }
        .ja { color:#7be0a0; } .warn { color:#ffd989; } .fehler { color:var(--fehler); }
        button { background:var(--ak); color:#0b0d12; border:0; border-radius:.4rem; padding:.4rem .9rem; font:inherit; cursor:pointer; margin:.3rem .3rem 0 0; }
        button.stumm { background:var(--rd); color:var(--tx); }
        button:disabled { opacity:.5; cursor:default; }
        code { font-family:ui-monospace, monospace; font-size:.8rem; }
      </style>
      <h3>Netz</h3>
      <div id="tailnet" class="karte"></div>`;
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
    const k = this.$("tailnet");
    const r = await window.chimera.api("/api/netz/tailscale");
    k.replaceChildren();
    k.append(this.el("strong", "Tailnet"));

    if (!r.ok) {
      k.append(this.el("p", "Fehler: " + ((r.fehler && r.fehler.text) || r.fehler || "nicht erreichbar"), "fehler"));
      return;
    }
    if (!r.eingerichtet) {
      k.append(this.el("p", "nicht eingerichtet (tailscaled läuft hier nicht)", "klein"));
      k.append(this.el("p", "Tailscale ist eine Zutat, die der Nutzer dazunimmt — Chimera startet es nicht.", "klein"));
      return;
    }

    const laeuft = r.zustand === "Running";
    // Klartext statt Rohzustand: "Stopped - chimera-pi" liest sich, als sei das
    // GERAET chimera-pi gestoppt (smilez, 30.11.2026). Gemeint ist das
    // Tailnet; der Geraetename ist nur der Knotenname.
    const text = laeuft
      ? `Tailnet an${r.hostname ? " - Knoten " + r.hostname : ""}${(r.adressen && r.adressen[0]) ? " " + r.adressen[0] : ""}`
      : (r.zustand === "Stopped"
          ? "Tailnet aus" + (r.hostname ? ` (Knoten ${r.hostname})` : "")
          : `Zustand: ${r.zustand}`);
    k.append(this.el("p", text, laeuft ? "ja" : "warn"));
    // Peers nur, solange das Tailnet laeuft: im ausgeschalteten Zustand
    // meldet tailscaled die zuletzt gesehenen Peers, und eine Zahl ohne
    // Verbindung liest sich wie eine Verbindung.
    if (laeuft && typeof r.peers_gesamt === "number") {
      k.append(this.el("p", `${r.peers_online} von ${r.peers_gesamt} Peers online`, "klein"));
    }

    const meldung = this.el("p", "", "klein");
    const schalte = async (aktion, knopf) => {
      knopf.disabled = true;
      meldung.className = "klein";
      meldung.textContent = "läuft …";
      const b = await this.post("/api/netz/steuern", { aktion });
      knopf.disabled = false;
      if (!b.ok) {
        meldung.className = "fehler";
        meldung.textContent = (b.fehler && b.fehler.text) || b.fehler || "Fehler";
        return;
      }
      // Neu lesen erst, wenn tailscaled den neuen Zustand meldet -- sonst
      // zeigt die Seite noch eine halbe Sekunde den alten ("aus" geklickt,
      // weiter "Running").
      for (let i = 0; i < 6; i++) {
        await new Promise((f) => setTimeout(f, 500));
        const jetzt = await window.chimera.api("/api/netz/tailscale");
        const passt = jetzt.ok && (aktion === "an"
          ? jetzt.zustand === "Running"
          : jetzt.zustand !== "Running");
        if (passt) break;
      }
      this.laden();
    };

    const an = this.el("button", laeuft ? "Tailnet ausschalten" : "Tailnet einschalten");
    if (laeuft) an.className = "stumm";
    an.onclick = () => schalte(laeuft ? "aus" : "an", an);
    const neu = this.el("button", "Neu lesen", "stumm");
    neu.onclick = () => this.laden();
    k.append(an, neu, meldung);

    // --- Verbinden mit eigenem Authkey -----------------------------------
    const form = this.el("div", undefined, "karte");
    form.append(this.el("strong", "Mit dem Tailnet verbinden"));
    const keyFeld = this.el("input");
    keyFeld.type = "password";
    keyFeld.autocomplete = "off";
    keyFeld.spellcheck = false;
    keyFeld.placeholder = "tskey-auth-…";
    const lsFeld = this.el("input");
    lsFeld.placeholder = "https://headscale.example (leer = Tailscale)";
    const keyMeldung = this.el("p", "", "klein");
    const keyKnopf = this.el("button", "Verbinden");
    keyKnopf.onclick = async () => {
      keyKnopf.disabled = true;
      keyMeldung.className = "klein";
      keyMeldung.textContent = "verbinde …";
      if (keyFeld.value.trim()) {
        const a = await this.post("/api/netz/schluessel", { wert: keyFeld.value.trim() });
        keyFeld.value = "";
        if (!a.ok) {
          keyKnopf.disabled = false;
          keyMeldung.className = "fehler";
          keyMeldung.textContent = (a.fehler && a.fehler.text) || a.fehler || "nicht gespeichert";
          return;
        }
      }
      const b = await this.post("/api/netz/verbinden", { login_server: lsFeld.value.trim() });
      keyKnopf.disabled = false;
      if (!b.ok) {
        keyMeldung.className = "fehler";
        keyMeldung.textContent = (b.fehler && b.fehler.text) || b.fehler || "nicht verbunden";
        return;
      }
      keyMeldung.className = "klein";
      keyMeldung.textContent = b.text || "verbunden";
      this.laden();
    };
    form.append(keyFeld, lsFeld, keyKnopf, keyMeldung);
    if (r.authkey) {
      const weg = this.el("button", "Authkey löschen", "stumm");
      weg.onclick = async () => {
        const a = await this.post("/api/netz/schluessel-loeschen", {});
        keyMeldung.className = a.ok ? "klein" : "fehler";
        keyMeldung.textContent = a.ok ? "Authkey gelöscht." : ((a.fehler && a.fehler.text) || "nicht gelöscht");
        this.laden();
      };
      form.append(weg);
    }
    form.append(this.el("p",
      "Der Authkey geht über TS_AUTHKEY an tailscale, nicht über die Kommandozeile — er steht in keiner Antwort und in keinem Protokoll. Der Login-Server ist nur für eigenes Headscale nötig.", "klein"));
    k.append(form);
    k.append(this.el("p", "Schalten hängt an der Freigabe „tailscale“ — ohne sie sagt die Antwort warum.", "klein"));
  }
}
customElements.define("chimera-netz", ChimeraNetz);
