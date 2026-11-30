// Prüft die neuen Teile des Moduls "Modelle" (früher "Wahl"): Kette ANLEGEN
// und Suchquellen HINZUFÜGEN/ENTFERNEN.
//
// Geladen wird die ECHTE wahl.js über `import` (die Komponente meldet sich
// über `customElements.define` an), nicht eine nachgebaute Kopie. Geprüft
// wird, was **gesendet** wird: ein Test, der die Liste im Test zusammenbaut,
// bliebe auch mit kaputtem Modul grün.
//
// Aufruf: node tests/js/wahl_module.mjs   (rc 0 = alles gut)
// Gegenprobe: tests/gegenprobe_wahl_module.py

import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const hier = path.dirname(fileURLToPath(import.meta.url));
// CHIMERA_WAHL_JS laesst die Gegenprobe eine veränderte Kopie prüfen.
const quelle = process.env.CHIMERA_WAHL_JS
  || path.resolve(hier, "../../rust/crates/gateway/web/module/wahl/wahl.js");

let PASS = 0, FAIL = 0;
const ok = (m) => { PASS++; console.log("  ok    " + m); };
const bad = (m) => { FAIL++; console.log("  FAIL  " + m); };
const check = (m, got, want) => {
  if (JSON.stringify(got) === JSON.stringify(want)) ok(m);
  else bad(`${m} — erwartet ${JSON.stringify(want)}, bekam ${JSON.stringify(got)}`);
};

// --- Minimale Umgebung ---------------------------------------------------
function element(tag) {
  return {
    tagName: tag, className: "", textContent: "", value: "", title: "",
    style: {}, children: [], onclick: null, onchange: null, disabled: false,
    append(...teile) { this.children.push(...teile); },
    appendChild(t) { this.children.push(t); return t; },
    replaceChildren(...teile) { this.children = teile; },
  };
}
globalThis.document = { createElement: (t) => element(t) };
globalThis.HTMLElement = class { attachShadow() { return {}; } };
let klasse = null;
globalThis.customElements = {
  define: (name, k) => { klasse = k; },
  get: () => klasse,
};

const antworten = new Map();      // pfad (ohne Query) -> Antwort
const gesendet = [];              // was das Modul abschickt
globalThis.window = {
  chimera: {
    api: async (pfad, opts) => {
      if (opts && opts.method === "POST") {
        gesendet.push({ pfad, rumpf: JSON.parse(opts.body) });
        return { ok: true };
      }
      const rein = pfad.split("?")[0];
      if (antworten.has(rein)) return antworten.get(rein);
      return { ok: false, fehler: { text: "unerwartet: " + pfad } };
    },
  },
};

await import("file://" + quelle);

// Die Instanz ohne den verbundenen DOM aufbauen: `laden()` braucht mehr
// Hülle, die beiden neuen Wege nicht.
function instanz() {
  const c = new klasse();
  c.shadowRoot = { getElementById: () => element("div") };
  c.$ = () => element("div");
  c.el = (tag, text, cls) => {
    const e = element(tag);
    if (text !== undefined) e.textContent = text;
    if (cls) e.className = cls;
    return e;
  };
  c.post = async (pfad, body) => {
    gesendet.push({ pfad, rumpf: body });
    return { ok: true };
  };
  c.ketteListe = [];
  return c;
}

console.log("== Modelle: Kandidaten und Kette ==");

// Zwei Anbieter, einer davon ausgeschaltet.
antworten.set("/api/anbieter/liste", { ok: true, anbieter: [
  { id: "ollama", typ: "ollama", bezeichnung: "Ollama", an: true },
  { id: "weg", typ: "ollama", bezeichnung: "Aus", an: false },
]});
antworten.set("/api/anbieter/katalog", { ok: true, katalog: {
  modelle: { "qwen3": {}, "llama3": {} }, stand: 1 } });

{
  const c = instanz();
  const box = element("div");
  await c.kandidaten(box, ["ollama/llama3"]);
  const innen = JSON.stringify(box);
  check("Kandidat ohne den schon gewählten", innen.includes("ollama/qwen3"), true);
  check("schon gewählter fehlt in den Kandidaten", innen.includes("ollama/llama3"), false);
  check("abgeschalteter Anbieter kommt nicht vor", innen.includes("weg/"), false);

  // Der Knopf schickt die GANZE Kette, nicht nur den Zusatz -- so prüft es
  // das Gateway (daten::feld_wert_pruefen), und es gibt keine Teilzustände.
  gesendet.length = 0;
  c.ketteListe = ["ollama/llama3"];
  const knopf = box.children.flatMap((k) => k.children || []).find((k) => k.tagName === "button")
    || box.children.find((k) => k.tagName === "button");
  if (!knopf) { bad("kein Hinzufügen-Knopf gefunden"); }
  else {
    const auswahl = box.children.flatMap((k) => k.children || []).find((k) => k.tagName === "select")
      || box.children.find((k) => k.tagName === "select");
    if (auswahl && auswahl.children.length) auswahl.value = auswahl.children[0].value;
    c.laden = async () => {};
    await knopf.onclick();
    const post = gesendet.find((g) => g.pfad === "/api/wahl/reihenfolge");
    check("Kette wird als ganze Liste gesendet", !!post, true);
    if (post) {
      check("bestehender Eintrag bleibt erhalten",
            post.rumpf.reihenfolge[0], "ollama/llama3");
      check("neuer Eintrag kommt dazu", post.rumpf.reihenfolge.length, 2);
    }
  }
}

console.log("== Modelle: Suchquellen ==");
{
  const c = instanz();
  gesendet.length = 0;
  c.laden = async () => {};
  await c.sucheSetzen(["ollama", "ddg"]);
  const post = gesendet.find((g) => g.pfad === "/api/wahl/suche");
  check("Suchquellen gehen als Liste an /api/wahl/suche", !!post, true);
  if (post) check("beide Quellen im Rumpf", post.rumpf.quellen, ["ollama", "ddg"]);

  // Entfernen ist derselbe Weg: die Liste ohne den Eintrag.
  gesendet.length = 0;
  await c.sucheSetzen(["ddg"]);
  const post2 = gesendet.find((g) => g.pfad === "/api/wahl/suche");
  if (post2) check("Entfernen schickt die kürzere Liste", post2.rumpf.quellen, ["ddg"]);
  else bad("Entfernen sendet nichts");
}

console.log("");
console.log(`Ergebnis: ${PASS} ok, ${FAIL} fehlgeschlagen`);
process.exit(FAIL ? 1 : 0);
