// Prüft den Denktext-Block im Web-Chat, ohne Browser.
//
// Bestellung smilez, 12.12.2026: "optional sehen, was die KI denkt
// (ein/ausblendbar)". Umgesetzt als `<details>`: zugeklappt = aus, das ist die
// Vorgabe. Geprüft wird die WIRKUNG am Ereignis-Handler, nicht ein Nachbau:
// kommt ein `gedacht` mit, entsteht ein zugeklappter Block; kommt keins mit,
// entsteht keiner (und die Blase bleibt schlank).
//
// Aufruf: node tests/js/chat_denktext.mjs

import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const hier = path.dirname(fileURLToPath(import.meta.url));
const quelle = process.env.CHIMERA_CHAT_JS
  || path.resolve(hier, "../../rust/crates/gateway/web/module/chat/chat.js");

function element(tag) {
  return {
    tagName: tag, className: "", textContent: "", style: {}, open: false,
    children: [],
    appendChild(t) { this.children.push(t); return t; },
    append(...ts) { for (const t of ts) this.children.push(t); },
    addEventListener() {}, setAttribute() {}, remove() {},
    replaceChildren(...ts) { this.children = ts; },
  };
}
let klasse = null;
globalThis.HTMLElement = class { attachShadow() {} };
globalThis.customElements = { define: (n, k) => { klasse = k; }, get: () => null };
globalThis.document = { createElement: element, createTextNode: (t) => ({ textContent: String(t) }) };
globalThis.window = {};

new Function(fs.readFileSync(quelle, "utf8"))();
if (!klasse) { console.log("  FAIL  Modul definiert keine Komponente"); process.exit(1); }

function probe() {
  const p = Object.create(klasse.prototype);
  p.schreibgeschuetzt = false;
  p.denkt = { textContent: "" };
  p.liste = element("div");
  p.blasen = [];
  p.blase = function (kl, text) {
    const d = element("div");
    d.className = kl;
    d.textContent = text;
    this.blasen.push(d);
    return d;
  };
  return p;
}

let ok = 0, fail = 0;
function pruefe(ist, soll, was) {
  if (ist === soll) { ok++; console.log(`  ok    ${was}`); }
  else { fail++; console.log(`  FAIL  ${was}: ${JSON.stringify(ist)} (erwartet ${JSON.stringify(soll)})`); }
}

const p1 = probe();
p1.ereignis({ art: "antwort", text: "Fertig.", gedacht: "Ich habe erst überlegt …" });
pruefe(p1.blasen.length, 1, "eine Blase für die Antwort");
const det = p1.blasen[0].children.find((k) => k.tagName === "details");
pruefe(Boolean(det), true, "ein <details> hängt in der Blase");
pruefe(det && det.className, "denken", "der Block heißt 'denken'");
pruefe(det && !det.open, true, "zugeklappt = Vorgabe aus");
const pre = det && det.children.find((k) => k.tagName === "pre");
pruefe(pre && pre.textContent, "Ich habe erst überlegt …", "der Denktext steht im Block");
const summary = det && det.children.find((k) => k.tagName === "summary");
pruefe(summary && summary.textContent.includes("Denken"), true, "die Überschrift nennt 'Denken'");

const p2 = probe();
p2.ereignis({ art: "antwort", text: "Fertig." });
pruefe(p2.blasen[0].children.find((k) => k.tagName === "details") === undefined, true,
  "ohne Denktext kein Block");

const p3 = probe();
p3.ereignis({ art: "antwort", text: "Fertig.", gedacht: "" });
pruefe(p3.blasen[0].children.find((k) => k.tagName === "details") === undefined, true,
  "leerer Denktext erzeugt keinen Block");

const p4 = probe();
p4.ereignis({ art: "fehler", text: "kaputt", gedacht: "überlegt" });
pruefe(Boolean(p4.blasen[0].children.find((k) => k.tagName === "details")), true,
  "auch eine Fehlerblase kann Denktext tragen");

console.log(`\nErgebnis: ${ok} ok, ${fail} FAIL`);
process.exit(fail === 0 ? 0 : 1);
