"use strict";
// Modul "Schlüsselverwaltung" (smilez, 27.11.2026: "leg im webui die Reiter
// Telegram und Fernzugriff zusammen und nenn es schluesselverwaltung, füge da
// GitHub token als neuen Punkt hinzu").
//
// **Warum eins statt drei:** Alle drei sind dasselbe Thema -- ein Geheimnis,
// das nur hier eingetragen wird und das der Agent nie sieht. Drei Reiter für
// dieselbe Handlung waren drei Orte, an denen man nachsieht.
//
// Die Rechte bleiben getrennt: telegram-*, ssh-* und github-*. Wer im Reiter
// "Schlüsselverwaltung" etwas darf, darf es für den einen Abschnitt, nicht für
// alle -- die Prüfung im Gateway hängt am Recht, nicht am Reiter.

// --- Abschnitt 1: Telegram (unverändert übernommen) -----------------------
// Modul "Telegram" (14.11.2026, Auftrag smilez: "im Dashboard fehlt die
// Moeglichkeit, den Bot-Token einzutragen").
//
// **So wenig tippen wie moeglich:** Der Nutzer gibt nur den Token von
// @BotFather ein. Alles andere holt das Gateway:
//   * den Bot-Namen ueber `getMe` (gleich beim Speichern, und der Token wird
//     nur abgelegt, wenn Telegram ihn annimmt),
//   * die Chat-Kennungen ueber `getUpdates` -- als Liste zum Ankreuzen,
//     nicht als Zahlenfeld.
// Die Server-Adresse (`api.telegram.org`) steht fest im Gateway; sie ist
// keine Einstellung, die ein Mensch falsch machen koennte.
//
// Der Token kommt **nie** zurueck: Das Modul zeigt "gesetzt" und den
// Bot-Namen, nicht den Wert. Ein neuer Token ersetzt den alten.
class ChimeraTelegram extends HTMLElement {
  connectedCallback() {
    this.attachShadow({ mode: "open" });
    this.shadowRoot.innerHTML = `
      <link rel="stylesheet" href="/basis.css">
      <style>
        :host { display:block; padding:1rem; }
        h3 { margin:.2rem 0 .5rem; }
        h4 { margin:0 0 .4rem; font-size:.95rem; }
        .karte { border:1px solid var(--rd); border-radius:.6rem; padding:.75rem; margin:.75rem 0; background:var(--fl); }
        .klein { color:var(--gedimmt); font-size:.85rem; }
        .ja { color:#7be0a0; } .offen { color:#ffd989; } .fehler { color:var(--fehler); }
        label.klein { display:block; margin-top:.4rem; }
        input { background:var(--fl); color:var(--tx); border:1px solid var(--rd); border-radius:.4rem; padding:.35rem; font:inherit; box-sizing:border-box; width:100%; margin:.2rem 0 .4rem; }
        button { background:var(--ak); color:#0b0d12; border:0; border-radius:.4rem; padding:.35rem .8rem; font:inherit; cursor:pointer; margin:.2rem .2rem 0 0; }
        button.stumm { background:var(--rd); color:var(--tx); }
        button.gefahr { background:var(--fehler); }
        ul { list-style:none; padding:0; margin:.3rem 0; }
        li { padding:.25rem 0; border-bottom:1px solid #232733; }
        code { font-family:ui-monospace, monospace; font-size:.8rem; }
      </style>
      <h3>Telegram</h3>
      <p class="klein">Die Tür ins Gerät, wenn du nicht davorstehst. Ein Token von @BotFather
      genügt — Bot-Name und Chat-Kennungen holt das Gateway selbst von Telegram.
      Ohne angekreuzte Kennung bleibt die Tür zu (ein Agent mit Werkzeugen hinter einem
      offenen Chat wäre ein Fernzugang für jeden, der die Bot-Adresse kennt).</p>
      <div class="karte" id="stand"><span class="klein">Lade …</span></div>
      <div class="karte">
        <h4 id="titel">Bot-Token von @BotFather</h4>
        <p class="klein" id="hinweis">In Telegram: @BotFather → /newbot (oder /token bei einem bestehenden Bot).
        Der Token sieht so aus: <code>123456789:ABCdef…</code></p>
        <label class="klein">Token (wird geprüft und erst dann gespeichert)</label>
        <input id="token" type="password" autocomplete="off" spellcheck="false" placeholder="123456789:ABCdef…">
        <button id="speichern">Prüfen und speichern</button>
        <button id="weg" class="gefahr stumm">Eintrag löschen</button>
        <p class="klein" id="meldung"></p>
      </div>
      <div class="karte">
        <h4>Wer darf schreiben?</h4>
        <p class="klein">Schreib dem Bot in Telegram eine Nachricht („hallo" genügt), dann
        aktualisiere hier — das Gateway liest die Absender bei Telegram und du kreuzt an.</p>
        <button id="holen" class="stumm">Absender von Telegram holen</button>
        <ul id="absender"></ul>
        <button id="erlaubt">Auswahl speichern</button>
        <p class="klein" id="meldung2"></p>
      </div>`;
    this.api = (window.chimera && window.chimera.api) ? window.chimera.api.bind(window.chimera) : null;
    this.shadowRoot.getElementById("speichern").addEventListener("click", () => this._token());
    this.shadowRoot.getElementById("weg").addEventListener("click", () => this._loeschen());
    this.shadowRoot.getElementById("holen").addEventListener("click", () => this._absender());
    this.shadowRoot.getElementById("erlaubt").addEventListener("click", () => this._erlaubt());
    this._laden();
  }

  async post(pfad, koerper) {
    if (!this.api) throw new Error("keine Verbindung zum Gateway");
    // **`body`, nicht `koerper`** (Befund smilez, 25.11.2026: „kein JSON
    // Objekt wird ausgegeben"). `api()` in `rahmen.html` reicht die Optionen
    // an `fetch` weiter; `fetch` kennt nur `body`. Ein Feld `koerper` wird
    // stillschweigend verworfen — der POST ging also **ohne Rumpf** hinaus und
    // das Gateway antwortete „kein JSON-Objekt". Deshalb scheiterte jedes
    // Speichern im Telegram-Reiter, nicht nur der Token.
    return this.api(pfad, { method: "POST", body: JSON.stringify(koerper || {}) });
  }

  /// Die Antwort des Gateways deuten: Meldung oder leerer Text.
  ///
  /// **Warum das nötig ist** (Befund smilez, 25.11.2026: „ich trage den Token
  /// richtig ein, es passiert nix … kommt nur @?"): `api()` in `rahmen.html`
  /// wirft bei einem HTTP-Fehler NICHT — es gibt `{status, ...rumpf}` zurück.
  /// `catch` lief also nie, und jedes `try { … } catch` hier war Zierde: auf
  /// ein 400 („Telegram nimmt diesen Token nicht an") antwortete der Reiter
  /// mit „Angenommen: @?" — Erfolg gemeldet, Fehler verschluckt. Dasselbe galt
  /// für Löschen, Erlaubte und Absender holen; dort stand sogar „Keine
  /// Absender gefunden — schreib dem Bot zuerst", wenn in Wahrheit das Netz
  /// oder der Token kaputt war.
  ///
  /// Ein Fehler ist: `ok === false`, ein Status ab 400, oder ein `fehler`-Feld.
  fehlerText(r) {
    if (!r || typeof r !== "object") return "Keine Antwort vom Gateway.";
    if (typeof r.status === "number" && r.status >= 400) {
      return r.fehler || `Gateway-Fehler ${r.status}`;
    }
    if (r.ok === false || r.fehler) return r.fehler || "Das Gateway hat abgelehnt.";
    return "";
  }

  /// Nach dem Speichern startet das Gateway von selbst neu (smilez,
  /// 25.11.2026: „nach Auswahl speichern sollte der benötigte Gateway
  /// Neustart automatisch stattfinden, geht ja fix … danach sollte die Seite
  /// neu laden"). Der Neustart kommt vom Gateway; hier wird nur gesagt, dass
  /// es gleich weitergeht — und dann wirklich neu geladen.
  _neustartAnkuendigen(r) {
    if (!r || !r.neustart_noetig) return false;
    setTimeout(() => { try { location.reload(); } catch (_) {} }, 4000);
    return true;
  }

  async _laden() {
    const ziel = this.shadowRoot.getElementById("stand");
    try {
      const r = await this.api("/api/telegram/stand");
      const s = (r && r.stand) || {};
      const bot = s.bot || {};
      const gesetzt = s.token_gesetzt;
      const quelle = s.quelle === "ablage" ? "im Gerät abgelegt"
                   : s.quelle === "umgebung" ? "aus der .env (Altinstallation)"
                   : "kein Token";
      const liste = (s.erlaubt || []).join(", ") || "keine";
      ziel.innerHTML = `
        <div class="kopf"><strong>${gesetzt ? "eingerichtet" : "nicht eingerichtet"}</strong>
          <span class="klein">${quelle}</span></div>
        <p class="klein">Server: <code>${(s.server || "").replace(/^https?:\/\//, "")}</code>
        · erlaubt: <code>${liste}</code>${bot.username ? " · Bot: @" + bot.username : ""}</p>
        ${s.fehler ? `<p class="fehler">${s.fehler}</p>` : ""}`;
      if (!gesetzt) {
        ziel.querySelector(".kopf strong").className = "offen";
      }
    } catch (e) {
      ziel.innerHTML = `<p class="fehler">Nicht lesbar: ${e.message || e}</p>`;
    }
  }

  async _token() {
    const m = this.shadowRoot.getElementById("meldung");
    const feld = this.shadowRoot.getElementById("token");
    const token = (feld.value || "").trim();
    if (!token) { m.className = "klein fehler"; m.textContent = "Bitte den Token einfügen."; return; }
    m.className = "klein"; m.textContent = "Prüfe bei Telegram …";
    try {
      const r = await this.post("/api/telegram/token", { token });
      // Erst prüfen, dann jubeln. Der Token bleibt im Feld stehen, solange er
      // nicht angenommen ist — sonst müsste smilez ihn neu tippen.
      const f = this.fehlerText(r);
      if (f) {
        m.className = "klein fehler";
        m.textContent = f;
        return;
      }
      feld.value = "";
      const b = r.bot || {};
      m.className = "klein ja";
      m.textContent = `Angenommen: @${b.username || "?"}${b.name ? " (" + b.name + ")" : ""}.`
        + (r.neustart_noetig ? " Das Gateway startet neu — die Seite lädt gleich neu." : "");
      this._neustartAnkuendigen(r);
      this._laden();
    } catch (e) {
      m.className = "klein fehler";
      m.textContent = (e && e.message) || String(e);
    }
  }

  async _loeschen() {
    const m = this.shadowRoot.getElementById("meldung");
    try {
      const r = await this.post("/api/telegram/loeschen", {});
      const f = this.fehlerText(r);
      if (f) { m.className = "klein fehler"; m.textContent = f; return; }
      m.className = "klein offen";
      m.textContent = "Eintrag gelöscht. Das Gateway startet neu — die Seite lädt gleich neu.";
      this._neustartAnkuendigen(r);
      this._laden();
    } catch (e) {
      m.className = "klein fehler";
      m.textContent = (e && e.message) || String(e);
    }
  }

  async _absender() {
    const m = this.shadowRoot.getElementById("meldung2");
    const liste = this.shadowRoot.getElementById("absender");
    m.className = "klein"; m.textContent = "Frage Telegram …";
    try {
      const r = await this.post("/api/telegram/absender", {});
      const f = this.fehlerText(r);
      if (f) { m.className = "klein fehler"; m.textContent = f; return; }
      const leute = (r && r.absender) || [];
      liste.innerHTML = "";
      if (!leute.length) {
        m.className = "klein offen";
        m.textContent = "Keine Absender gefunden — schreib dem Bot zuerst in Telegram eine Nachricht.";
        return;
      }
      for (const e of leute) {
        const li = document.createElement("li");
        li.innerHTML = `<label><input type="checkbox" value="${e.id}"> `
          + `${e.name || "?"}${e.benutzer ? " (@" + e.benutzer + ")" : ""}`
          + ` <code>${e.id}</code> <span class="klein">${e.art}</span>`
          + `${e.text ? ` <span class="klein">„${e.text}"</span>` : ""}</label>`;
        liste.appendChild(li);
      }
      m.className = "klein";
      m.textContent = `${leute.length} Absender gefunden.`;
    } catch (e) {
      m.className = "klein fehler";
      m.textContent = (e && e.message) || String(e);
    }
  }

  async _erlaubt() {
    const m = this.shadowRoot.getElementById("meldung2");
    const ids = [...this.shadowRoot.querySelectorAll("#absender input:checked")]
      .map((x) => Number(x.value));
    if (!ids.length) {
      m.className = "klein offen";
      m.textContent = "Nichts ausgewählt — die Tür bliebe zu.";
      return;
    }
    try {
      const r = await this.post("/api/telegram/erlaubt", { ids });
      const f = this.fehlerText(r);
      if (f) { m.className = "klein fehler"; m.textContent = f; return; }
      m.className = "klein ja";
      m.textContent = `Gespeichert: ${(r.erlaubt || []).join(", ")}.`
        + (r.neustart_noetig ? " Das Gateway startet neu — die Seite lädt gleich neu." : "");
      this._neustartAnkuendigen(r);
      this._laden();
    } catch (e) {
      m.className = "klein fehler";
      m.textContent = (e && e.message) || String(e);
    }
  }
}

// Modul Fernzugriff (DESIGN, Regel "Jedes Werkzeug bekommt nur seine Rechte",
// Abschnitt "Fernausfuehrung: ssh geht durch das Gateway, und nur so").
//
// Hier steht die Host-Tabelle: Adresse, Nutzer, Port, Schluesselname und die
// Rechte auf dem Ziel. Der Hostschluessel wird beim Anlegen einmal
// aufgenommen -- was hier steht, ist der Blob aus `ssh-keyscan`; den
// Fingerabdruck rechnet das Gateway und zeigt ihn an. Ein Vorschlag des
// Agenten steht als "unbestaetigt" und wirkt nicht, bis der Nutzer ihn hier
// mit Hostschluessel speichert.
class ChimeraSsh extends HTMLElement {
  connectedCallback() {
    this.attachShadow({ mode: "open" });
    this.shadowRoot.innerHTML = `
      <style>
        :host { display:block; padding:1rem; }
        h3 { margin:.2rem 0 .5rem; }
        h4 { margin:0 0 .4rem; font-size:.95rem; }
        .karte { border:1px solid var(--rd); border-radius:.6rem; padding:.75rem; margin:.75rem 0; background:var(--fl); }
        .kopf { display:flex; justify-content:space-between; gap:.5rem; flex-wrap:wrap; align-items:baseline; }
        .klein { color:var(--gedimmt); font-size:.85rem; }
        .ja { color:#7be0a0; } .offen { color:#ffd989; }
        .fehler { color:var(--fehler); }
        label.klein { display:block; margin-top:.4rem; }
        input, select, textarea { background:var(--fl); color:var(--tx); border:1px solid var(--rd); border-radius:.4rem; padding:.35rem; font:inherit; box-sizing:border-box; width:100%; margin:.2rem 0 .4rem; }
        textarea { min-height:3.2rem; font-family:ui-monospace, monospace; font-size:.8rem; }
        .reihung { display:grid; grid-template-columns:1fr 1fr; gap:.5rem; }
        button { background:var(--ak); color:#0b0d12; border:0; border-radius:.4rem; padding:.35rem .8rem; font:inherit; cursor:pointer; margin:.2rem .2rem 0 0; }
        button.stumm { background:var(--rd); color:var(--tx); }
        button.gefahr { background:var(--fehler); }
        code { font-family:ui-monospace, monospace; font-size:.8rem; word-break:break-all; }
      </style>
      <h3>Fernzugriff</h3>
      <p class="klein">Diese Tabelle ist die einzige Wahrheit darüber, welche Hosts es gibt. Die
      Schlüsseldateien liegen beim Ausführer (das Gateway hat Netz und keinen Schlüssel, der
      Ausführer Schlüssel und kein Netz). Ein Host ohne bestätigten Hostschlüssel wirkt nicht —
      auch kein Vorschlag des Agenten.</p>
      <div id="liste"></div>
      <div class="karte">
        <h4>Host eintragen oder ändern</h4>
        <div class="reihung">
          <div><label class="klein">Name (Bezeichner)</label><input id="name" placeholder="radxa"></div>
          <div><label class="klein">Adresse</label><input id="adresse" placeholder="192.0.2.10 oder host.example"></div>
          <div><label class="klein">Nutzer</label><input id="nutzer" placeholder="dietpi"></div>
          <div><label class="klein">Port</label><input id="port" value="22"></div>
          <div><label class="klein">Schlüsselname (im Schlüsselordner des Ausführers)</label><input id="schluessel" placeholder="radxa_ed25519"></div>
          <div><label class="klein">Rechte auf dem Ziel</label>
            <select id="rechte">
              <option value="zaun">zaun — freie Befehle, aber keine Weiterleitung/kein PTY (restrict, Vorgabe)</option>
              <option value="force">force — nur die vorgesehenen Befehle; verlangt ein Skript auf dem Ziel</option>
              <option value="voll">voll — der Schlüssel darf, was der Zielnutzer darf (wie ssh-copy-id)</option>
            </select>
          </div>
          <div><label class="klein">Zaun-Pfad auf dem Ziel (nur bei <code>force</code>)</label>
            <input id="zaun" placeholder="/usr/local/bin/chimera-zaun"></div>
        </div>
        <label class="klein"><input type="checkbox" id="aufnahme" style="width:auto;margin-right:.4rem">
          zur Aufnahme anlegen — der Hostschlüssel wird beim ersten Verbinden geholt und hier bestätigt</label>
        <label class="klein">Hostschlüssel — normalerweise leer lassen und am Host „Hostschlüssel holen"
          drücken (das Gateway ruft <code>ssh-keyscan</code> selbst auf). Nur wenn das Gerät das Programm
          nicht hat: Zeile aus <code>ssh-keyscan -t ed25519 &lt;adresse&gt;</code> einfügen.</label>
        <textarea id="hostschluessel" placeholder="host.example ssh-ed25519 AAAAC3NzaC1lZDI1NTE5..."></textarea>
        <label class="klein">Notiz</label><input id="notiz" placeholder="optional">
        <button id="speichern">Speichern</button>
        <p id="meldung" class="fehler"></p>
      </div>`;
    this.$ = (id) => this.shadowRoot.getElementById(id);
    this.$("speichern").onclick = () => this.speichern();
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

  melden(text, fehler) {
    const m = this.$("meldung");
    m.className = fehler ? "fehler" : "klein";
    m.textContent = text || "";
  }

  // "host ssh-ed25519 AAAA..." -> {typ, schluessel}. Auch die Form mit
  // Klammernport ("[host]:2222 ...") wird angenommen.
  zerlegen(text) {
    const teile = (text || "").trim().split(/\s+/).filter((x) => x.length);
    if (teile.length < 3) return null;
    const typ = teile.find((t) => /^(ssh-|ecdsa-sha2-)/.test(t));
    if (!typ) return null;
    const i = teile.indexOf(typ);
    return { typ, schluessel: teile[i + 1] };
  }

  async laden() {
    const liste = this.$("liste");
    const r = await window.chimera.api("/api/ssh/lesen");
    liste.replaceChildren();
    if (!r.ok) {
      liste.appendChild(this.el("p", "Fehler: " + (r.fehler && r.fehler.text || r.fehler || "nicht erreichbar"), "fehler"));
      return;
    }
    const hosts = r.hosts || {};
    const namen = Object.keys(hosts).sort();
    if (!namen.length) {
      liste.appendChild(this.el("p", "Noch kein Host eingetragen.", "klein"));
      return;
    }
    for (const name of namen) liste.appendChild(this.karte(name, hosts[name]));
  }

  karte(name, e) {
    const k = this.el("div", undefined, "karte");
    const kopf = this.el("div", undefined, "kopf");
    kopf.append(
      this.el("strong", name),
      this.el("span", e.brauchbar ? "bestätigt" : "unbestätigt — wirkt nicht", e.brauchbar ? "ja" : "offen")
    );
    k.append(kopf);
    k.append(this.el("p", `${e.nutzer}@${e.adresse}:${e.port} · Schlüssel ${e.schluessel || "—"} · Rechte ${e.rechte}` + (e.herkunft === "vorschlag" ? " · Vorschlag des Agenten" : ""), "klein"));
    if (e.hostschluessel && e.hostschluessel.fingerabdruck) {
      k.append(this.el("p", `Hostschlüssel ${e.hostschluessel.typ} ${e.hostschluessel.fingerabdruck}`, "klein"));
    }
    if (e.notiz) k.append(this.el("p", e.notiz, "klein"));

    // Passwort für die Aufnahme: es geht **nur hier** hinein — nie in den
    // Chat. Angezeigt wird nur, ob eines hinterlegt ist; der Wert kommt
    // nirgends zurück.
    const pwZeile = this.el("div");
    const pwMeldung = this.el("p", "", "klein");
    const zeige = (da) => {
      pwZeile.replaceChildren();
      if (da) {
        pwZeile.append(this.el("span", "Passwort hinterlegt (0600, nur das Gateway). ", "klein"));
        const weg = this.el("button", "Passwort löschen", "stumm");
        weg.onclick = async () => {
          const r = await this.post("/api/ssh/geheim-loeschen", { host: name });
          if (!r.ok) { pwMeldung.className = "fehler"; pwMeldung.textContent = (r.fehler && r.fehler.text) || "Fehler"; return; }
          this.laden();
        };
        pwZeile.append(weg);
      } else {
        const feld = this.el("input");
        feld.type = "password";
        feld.autocomplete = "new-password";
        feld.placeholder = "Passwort für die erste Verbindung (wird nicht angezeigt)";
        const knopf = this.el("button", "Passwort hinterlegen", "stumm");
        knopf.onclick = async () => {
          if (!feld.value) { pwMeldung.className = "fehler"; pwMeldung.textContent = "Das Feld ist leer."; return; }
          const r = await this.post("/api/ssh/geheim", { host: name, passwort: feld.value });
          feld.value = "";
          if (!r.ok) { pwMeldung.className = "fehler"; pwMeldung.textContent = (r.fehler && r.fehler.text) || "Fehler"; return; }
          // Neu laden, nicht nur die Zeile tauschen: der Aufnahme-Knopf
          // haengt an e.geheim und entsteht nur beim Neuaufbau der Karte.
          this.laden();
        };
        pwZeile.append(feld, knopf);
      }
      pwZeile.append(pwMeldung);
    };
    zeige(!!e.geheim);
    k.append(pwZeile);

    // Den Hostschluessel holt **das Gateway** selbst (`ssh-keyscan`, Entscheidung
    // smilez 13.11.): kein Abtippen, keine Zeile, in der ein Zeichen fehlt.
    // Der Abruf schreibt nichts -- bestaetigt wird hier, und ein geaenderter
    // Schluessel wird als Befund gezeigt, nicht still uebernommen.
    if (e.herkunft === "nutzer") {
      const hol = this.el("button", "Hostschlüssel holen", "stumm");
      const holErg = this.el("div", undefined, "klein");
      hol.onclick = async () => {
        hol.disabled = true;
        holErg.className = "klein";
        holErg.textContent = `fragt ${e.adresse}:${e.port} …`;
        const r = await this.post("/api/ssh/schluessel", { host: name });
        hol.disabled = false;
        holErg.replaceChildren();
        holErg.className = "klein";
        if (!r.ok) {
          holErg.className = "fehler";
          holErg.textContent = (r.fehler && r.fehler.text) || r.fehler || "Fehler";
          return;
        }
        const hs = r.hostschluessel || {};
        holErg.append(
          this.el("p", `Hostschlüssel ${hs.typ} ${hs.fingerabdruck}`,
                  r.befund === "geaendert" ? "fehler" : "offen"),
          this.el("p", r.meldung || "", "klein")
        );
        if (r.befund === "unveraendert") return;
        const geaendert = r.befund === "geaendert";
        const ja = this.el("button", geaendert ? "Trotzdem übernehmen" : "Eintrag bestätigen",
                           geaendert ? "gefahr" : "");
        ja.onclick = async () => {
          const w = { adresse: e.adresse, nutzer: e.nutzer, port: e.port, schluessel: e.schluessel,
                      rechte: e.rechte, hostschluessel: hs };
          if (e.zaun) w.zaun = e.zaun;
          const b = await this.post("/api/ssh/setzen", { host: name, wert: w });
          if (!b.ok) {
            holErg.className = "fehler";
            holErg.textContent = (b.fehler && b.fehler.text) || "Fehler";
            return;
          }
          holErg.className = "klein";
          holErg.textContent = "Bestätigt.";
          this.laden();
        };
        holErg.append(ja);
      };
      k.append(hol, holErg);
    }

    // Die Aufnahme: Passwort-Anmeldung, Schluessel erzeugen, **eine** Zeile
    // aufs Ziel. Danach steht der Eintrag noch nicht -- der Fingerabdruck
    // wird hier angezeigt und muss bestaetigt werden.
    if (e.geheim && !e.brauchbar) {
      const auf = this.el("button", "Jetzt aufnehmen");
      const erg = this.el("div", undefined, "klein");
      auf.onclick = async () => {
        auf.disabled = true;
        erg.className = "klein";
        erg.textContent = "läuft … (Passwort-Anmeldung, Schlüssel eintragen)";
        const r = await this.post("/api/ssh/aufnahme", { host: name });
        auf.disabled = false;
        if (!r.ok) {
          erg.className = "fehler";
          erg.textContent = (r.fehler && r.fehler.text) || r.fehler || "Fehler";
          return;
        }
        erg.className = "klein";
        erg.replaceChildren();
        erg.append(
          this.el("p", `Hostschlüssel ${r.hostschluessel.typ} ${r.hostschluessel.fingerabdruck}`, "offen"),
          this.el("p", "Öffentlicher Schlüssel auf dem Ziel: " + r.zeile, "klein"),
          this.el("p", "Stimmt der Fingerabdruck? Dann bestätigen — vorher wirkt der Eintrag nicht.", "klein")
        );
        const ja = this.el("button", "Eintrag bestätigen");
        ja.onclick = async () => {
          const w = { adresse: e.adresse, nutzer: e.nutzer, port: e.port, schluessel: e.schluessel,
                      rechte: e.rechte, hostschluessel: r.hostschluessel };
          // `force` braucht den Zaun-Pfad auch bei der Bestaetigung -- er
          // steht schon in der Tabelle und wird hier nur mitgeschickt.
          if (e.zaun) w.zaun = e.zaun;
          const b = await this.post("/api/ssh/setzen", { host: name, wert: w });
          if (!b.ok) { erg.className = "fehler"; erg.textContent = (b.fehler && b.fehler.text) || "Fehler"; return; }
          erg.className = "klein";
          erg.textContent = "Bestätigt.";
          this.laden();
        };
        erg.append(ja);
      };
      k.append(this.el("p", "Passwort liegt vor — Aufnahme möglich.", "klein"));
      k.append(auf, erg);
    } else if (e.geheim && e.brauchbar) {
      k.append(this.el("p", "Passwort liegt noch vor, obwohl der Host bestätigt ist — kannst du löschen.", "klein"));
    }

    const aendern = this.el("button", "In das Formular", "stumm");
    aendern.onclick = () => {
      this.$("name").value = name;
      this.$("adresse").value = e.adresse || "";
      this.$("nutzer").value = e.nutzer || "";
      this.$("port").value = e.port || 22;
      this.$("schluessel").value = e.schluessel || "";
      this.$("rechte").value = e.rechte || "zaun";
      this.$("zaun").value = e.zaun || "";
      this.$("notiz").value = e.notiz || "";
      this.$("hostschluessel").value = "";
      this.melden(e.brauchbar ? "Zum Ändern: Felder prüfen, dann speichern. Der Hostschlüssel bleibt, solange Adresse und Port gleich bleiben." : "Zum Bestätigen: Hostschlüssel einfügen (ssh-keyscan) und speichern.", false);
    };
    const weg = this.el("button", "Löschen", "gefahr");
    weg.onclick = async () => {
      if (!confirm(`Host "${name}" löschen?`)) return;
      const r = await this.post("/api/ssh/loeschen", { host: name });
      if (!r.ok) { this.melden((r.fehler && r.fehler.text) || r.fehler || "Fehler", true); return; }
      this.melden(`"${name}" gelöscht.`, false);
      this.laden();
    };
    k.append(aendern, weg);
    return k;
  }

  async speichern() {
    const wert = {
      adresse: this.$("adresse").value.trim(),
      nutzer: this.$("nutzer").value.trim(),
      port: Number(this.$("port").value || 22),
      schluessel: this.$("schluessel").value.trim(),
      rechte: this.$("rechte").value,
      notiz: this.$("notiz").value.trim(),
    };
    const zaun = this.$("zaun").value.trim();
    if (zaun) wert.zaun = zaun;
    const aufnahme = this.$("aufnahme").checked;
    if (aufnahme) wert.aufnahme = true;
    const roh = this.$("hostschluessel").value.trim();
    if (roh) {
      const h = this.zerlegen(roh);
      if (!h) { this.melden("Der Hostschlüssel ist keine Zeile aus ssh-keyscan (Typ und Blob fehlen).", true); return; }
      wert.hostschluessel = h;
    }
    const name = this.$("name").value.trim();
    if (!name) { this.melden("Der Host braucht einen Namen.", true); return; }
    this.melden("speichert …", false);
    const r = await this.post("/api/ssh/setzen", { host: name, wert });
    if (!r.ok) { this.melden((r.fehler && r.fehler.text) || r.fehler || "Fehler", true); return; }
    const fp = r.eintrag && r.eintrag.hostschluessel && r.eintrag.hostschluessel.fingerabdruck;
    this.melden(`"${name}" gespeichert${fp ? " · Fingerabdruck " + fp : ""}.`, false);
    this.$("hostschluessel").value = "";
    this.laden();
  }
}

// --- Abschnitt 3: GitHub (neu, 27.11.2026) -------------------------------
//
// Das Token folgt derselben Regel wie die SSH-Schlüssel: es liegt beim
// **Gateway** (config/geheim/github/token, 0600), weil dort das Netz ist. Der
// Agent hat kein Netz (chimera.service: IPAddressDeny) und sieht das Token
// nie. Eingetragen wird es nur hier, geprüft wird es vor dem Speichern.
class ChimeraGithub extends HTMLElement {
  connectedCallback() {
    this.attachShadow({ mode: "open" });
    this.shadowRoot.innerHTML = `
      <style>
        h4 { margin:0 0 .4rem; font-size:.95rem; }
        .karte { border:1px solid var(--rd); border-radius:.6rem; padding:.75rem; margin:.75rem 0; background:var(--fl); }
        .klein { color:var(--gedimmt); font-size:.85rem; }
        .ja { color:#7be0a0; } .fehler { color:var(--fehler); }
        label.klein { display:block; margin-top:.4rem; }
        input { background:var(--fl); color:var(--tx); border:1px solid var(--rd); border-radius:.4rem; padding:.35rem; font:inherit; box-sizing:border-box; width:100%; margin:.2rem 0 .4rem; }
        button { background:var(--ak); color:#0b0d12; border:0; border-radius:.4rem; padding:.35rem .8rem; font:inherit; cursor:pointer; margin:.2rem .2rem 0 0; }
        button.stumm { background:var(--rd); color:var(--tx); }
        button.gefahr { background:var(--fehler); }
      </style>
      <h4>GitHub</h4>
      <p class="klein">Damit ich Änderungen in einen Zweig legen kann. Das Token wird
      geprüft, bevor es gespeichert wird, und kommt nie wieder heraus — auch nicht
      zurück an diese Seite.</p>
      <div class="karte" id="stand"><span class="klein">Lade …</span></div>
      <div class="karte">
        <label class="klein">Token (fein granuliert: nur dieses Repository, nur Contents lesen und schreiben)</label>
        <input id="token" type="password" autocomplete="off" spellcheck="false" placeholder="github_pat_…">
        <button id="pruefen">Prüfen und speichern</button>
        <button id="sperr" class="stumm">Sperren</button>
        <button id="weg" class="gefahr stumm">Eintrag löschen</button>
        <p class="klein" id="meldung"></p>
      </div>
      <div class="karte">
        <h4>Ziel</h4>
        <p class="klein">Wohin gepusht wird. Auf <code>main</code>, <code>master</code>,
        <code>entwicklung</code> und <code>v*</code> wird nie gepusht — auch nicht mit Freigabe.</p>
        <label class="klein">Repository (besitzer/name) — leer lassen für „alle Repositories"</label>
        <input id="repo" placeholder="Smilez1985/chimera (leer = Vollzugriff)">
        <label class="klein">Zweig (Vorgabe für den Push)</label>
        <input id="zweig" placeholder="entwicklung">
        <button id="ziel">Ziel speichern</button>
        <p class="klein" id="meldung2"></p>
      </div>`;
    this.laden();
  }

  async ruf(pfad, daten) {
    const r = await fetch(pfad, daten ? {
      method: "POST", headers: {"content-type": "application/json"},
      body: JSON.stringify(daten),
    } : {});
    return r.json();
  }

  async laden() {
    const a = await this.ruf("/api/github/stand");
    const ziel = this.shadowRoot.getElementById("stand");
    if (!a.ok) { ziel.innerHTML = `<span class="fehler">${a.fehler || "nicht lesbar"}</span>`; return; }
    const s = a.stand || {};
    ziel.innerHTML = s.gesetzt
      ? (s.gesperrt
          ? `<span class="fehler">Token gesperrt</span> — Konto <b>${s.konto || "?"}</b>`
            + ` · gesperrt heißt: liegt da, wird nicht benutzt.`
          : `<span class="ja">Token gesetzt</span> — Konto <b>${s.konto || "?"}</b>`
            + (s.scopes ? `, Rechte: ${s.scopes}` : ""))
      : `<span class="klein">Noch kein Token eingetragen.</span>`;
    const sperrKnopf = this.shadowRoot.getElementById("sperr");
    if (sperrKnopf) {
      sperrKnopf.disabled = !s.gesetzt;
      sperrKnopf.textContent = s.gesperrt ? "Freigeben" : "Sperren";
    }
    const r = this.shadowRoot.getElementById("repo");
    const z = this.shadowRoot.getElementById("zweig");
    if (r && !r.value) r.value = s.repo || "";
    if (z && !z.value) z.value = s.zweig || "";
  }

  async pruefen() {
    const t = this.shadowRoot.getElementById("token");
    const m = this.shadowRoot.getElementById("meldung");
    m.textContent = "Prüfe …";
    const a = await this.ruf("/api/github/token", {token: t.value});
    m.textContent = a.ok
      ? `Angenommen: ${a.konto}${a.scopes ? " (" + a.scopes + ")" : ""}`
      : (a.fehler || "nicht angenommen");
    if (a.ok) { t.value = ""; this.laden(); }
  }

  async sperren() {
    // Sperren ist kein Loeschen: der Token bleibt liegen und gilt nach dem
    // Freigeben sofort wieder. Deshalb kein confirm-Dialog -- umkehrbar.
    const stand = await this.ruf("/api/github/stand");
    const jetzt = !!(stand && stand.stand && stand.stand.gesperrt);
    const a = await this.ruf("/api/github/sperren", {gesperrt: !jetzt});
    this.shadowRoot.getElementById("meldung").textContent = a.ok
      ? (a.gesperrt ? "Token gesperrt — er wird nicht mehr benutzt."
                    : "Token wieder freigegeben.")
      : (a.fehler || "nicht geändert");
    this.laden();
  }

  async loeschen() {
    const a = await this.ruf("/api/github/loeschen", {});
    this.shadowRoot.getElementById("meldung").textContent =
      a.ok ? "Eintrag gelöscht." : (a.fehler || "nicht gelöscht");
    this.laden();
  }

  async zielSpeichern() {
    const r = this.shadowRoot.getElementById("repo").value.trim();
    const z = this.shadowRoot.getElementById("zweig").value.trim();
    const m = this.shadowRoot.getElementById("meldung2");
    const a = await this.ruf("/api/github/ziel", {repo: r, zweig: z});
    m.textContent = a.ok ? `Gespeichert: ${a.repo} / ${a.zweig}` : (a.fehler || "nicht gespeichert");
    this.laden();
  }

  verbinden() {
    this.shadowRoot.getElementById("pruefen").onclick = () => this.pruefen();
    this.shadowRoot.getElementById("sperr").onclick = () => this.sperren();
    this.shadowRoot.getElementById("weg").onclick = () => this.loeschen();
    this.shadowRoot.getElementById("ziel").onclick = () => this.zielSpeichern();
  }
}

// --- Der Reiter: drei Abschnitte unter einer Überschrift ------------------
class ChimeraSchluessel extends HTMLElement {
  connectedCallback() {
    this.attachShadow({ mode: "open" });
    this.shadowRoot.innerHTML = `
      <style>
        :host { display:block; padding:1rem; }
        h3 { margin:.2rem 0 .5rem; }
        .klein { color:var(--gedimmt); font-size:.85rem; }
        section { border-top:1px solid #232733; padding-top:.6rem; margin-top:.9rem; }
      </style>
      <h3>Schlüsselverwaltung</h3>
      <p class="klein">Alles, was ein Geheimnis ist, wird hier eingetragen — nie im
      Gespräch, nie über den Agenten. Jeder Abschnitt hat eigene Rechte.</p>
      <section><chimera-telegram></chimera-telegram></section>
      <section><chimera-ssh></chimera-ssh></section>
      <section><chimera-github></chimera-github></section>`;
    const g = this.shadowRoot.querySelector("chimera-github");
    if (g && g.verbinden) g.verbinden();
  }
}

customElements.define("chimera-telegram", ChimeraTelegram);
customElements.define("chimera-ssh", ChimeraSsh);
customElements.define("chimera-github", ChimeraGithub);
customElements.define("chimera-schluessel", ChimeraSchluessel);
