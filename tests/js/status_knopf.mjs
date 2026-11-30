// Prüft den Neustart-Knopf im Status-Modul an der ECHTEN status.js.
//
// Anlass (30.11.2026): Der Vergleich stand auf "DIENSTE", die Daten tragen
// "Dienste" — der Knopf erschien nie, und niemand merkte es, weil es für
// status.js keinen Test gab (für wahl.js schon). Genau diese Lücke schließt
// dieser Test.
//
// Geprüft wird, was am Gerät zu sehen ist: dass der Knopf in der
// Dienste-Zeile entsteht, dass er woanders NICHT entsteht, dass er den
// richtigen Namen schickt — und dass "aktiv" rechts steht (Reihenfolge in
// der Zeile).
//
// Aufruf: node tests/js/status_knopf.mjs   (rc 0 = alles gut)
// Gegenprobe: tests/gegenprobe_status_knopf.py

import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const hier = path.dirname(fileURLToPath(import.meta.url));
const quelle = process.env.CHIMERA_STATUS_JS
  || path.resolve(hier, "../../rust/crates/gateway/web/module/status/status.js");

let PASS = 0, FAIL = 0;
const ok = (m) => { PASS++; console.log("  ok    " + m); };
const bad = (m) => { FAIL++; console.log("  FAIL  " + m); };
const check = (m, got, want) =>
  JSON.stringify(got) === JSON.stringify(want) ? ok(m) : bad(`${m} — erwartet ${JSON.stringify(want)}, bekam ${JSON.stringify(got)}`);

// --- Minimale Umgebung ---------------------------------------------------
class El {
  constructor(tag) {
    this.tagName = tag; this.className = ""; this.textContent = ""; this.title = "";
    this.children = []; this.style = {}; this.onclick = null; this.disabled = false;
    this.classNameList = [];
  }
  set innerHTML(v) { this._html = v; }
  get innerHTML() { return this._html || ""; }
  append(...t) { this.children.push(...t); }
  appendChild(t) { this.children.push(t); return t; }
  replaceChildren(...t) { this.children = t; }
  querySelector() { return null; }
}
globalThis.document = { createElement: (t) => new El(t) };
globalThis.HTMLElement = class { attachShadow() { this.shadowRoot = new El("shadow"); } };
globalThis.customElements = { define: (n, k) => { globalThis.__klasse = k; } };
globalThis.window = { confirm: () => true };

const antwort = {
  ok: true,
  zeilen: [
    { gruppe: "System", titel: "Laufzeit", text: "18 h", stufe: "ok" },
    { gruppe: "Dienste", titel: "chimera", text: "aktiv", stufe: "ok" },
    { gruppe: "Dienste", titel: "chimera-gateway", text: "aktiv", stufe: "ok" },
    { gruppe: "Dienste", titel: "chimera-runner", text: "bereit (Socket)", stufe: "ok" },
    { gruppe: "Netz", titel: "Tailnet", text: "an", stufe: "ok" },
  ],
};
const gesendet = [];
globalThis.window.chimera = {
  api: async (pfad, opts) => {
    if (opts && opts.method === "POST") {
      gesendet.push({ pfad, rumpf: JSON.parse(opts.body) });
      return { ok: true };
    }
    return antwort;
  },
};
globalThis.setInterval = () => 0;
globalThis.clearInterval = () => {};

await import("file://" + quelle);
const Klasse = globalThis.__klasse;

const c = new Klasse();
c.attachShadow({ mode: "open" });
// **Stabile Elemente**: ein frisches El je Aufruf haette zur Folge, dass der
// Test einen anderen Baum ansieht als laden() gefuellt hat (erster Anlauf).
const ziele = {};
c.shadowRoot.getElementById = (id) => (ziele[id] ||= new El("div"));
c.laden = Klasse.prototype.laden;
await c.laden();

// Der Baum: #t enthält je Zeile ein div mit Klasse "z ...", darin "k".
const zeilen = [];
(function sammle(el) {
  for (const k of el.children || []) {
    if (k.tagName === "div" && String(k.className).startsWith("z ")) zeilen.push(k);
    sammle(k);
  }
})(ziele["t"]);

const knopfZeilen = zeilen.filter((z) => (z.children[0].children || []).some((e) => e.tagName === "button"));
const titel = knopfZeilen.map((z) => z.children[0].children[0].textContent);

check("Knopf bei chimera", titel.includes("chimera"), true);
check("Knopf bei chimera-gateway", titel.includes("chimera-gateway"), true);
check("Knopf bei chimera-runner", titel.includes("chimera-runner"), true);
check("kein Knopf bei Laufzeit", titel.includes("Laufzeit"), false);
check("kein Knopf bei Tailnet", titel.includes("Tailnet"), false);

// Reihenfolge in der Zeile: [Titel] ... [Knopf] [Zustand]
const eine = knopfZeilen.find((z) => z.children[0].children[0].textContent === "chimera-gateway");
const teile = eine.children[0].children.map((e) => e.tagName === "button" ? "knopf" : e.textContent);
check("Reihenfolge: Titel, Knopf, Zustand", teile, ["chimera-gateway", "knopf", "aktiv"]);

// Klick schickt den Namen — und nur den.
const knopf = eine.children[0].children.find((e) => e.tagName === "button");
await knopf.onclick();
const post = gesendet.find((g) => g.pfad === "/api/status/neustart");
check("Klick sendet an /api/status/neustart", !!post, true);
if (post) check("Klick sendet den Dienstnamen", post.rumpf, { dienst: "chimera-gateway" });

console.log("");
console.log(`Ergebnis: ${PASS} ok, ${FAIL} fehlgeschlagen`);
process.exit(FAIL ? 1 : 0);
