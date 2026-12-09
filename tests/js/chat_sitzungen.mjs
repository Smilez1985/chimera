// Prüft die beiden Chat-Knöpfe „+ Chat" und „Archiv" (Regel „Sitzungen sind
// Themen", 09.12.2026) an der ECHTEN chat.js — ohne Browser.
//
// Was die Regel zusagt und was hier gemessen wird:
//  1. Beide Knöpfe gibt es im Template (`id="neu"`, `id="archiv"`).
//  2. Ein Klick ruft die richtige Route: `/api/chat/neu` bzw.
//     `/api/chat/archivieren` — POST, und beim neuen Chat mit Titel, wenn
//     einer eingegeben wurde.
//  3. Ohne Titel geht ein LEERES Objekt (der Agent setzt ihn dann).
//  4. Ein Fehler der Route landet als Systemblase im Verlauf, nicht im Nichts.
//
// Aufruf: node tests/js/chat_sitzungen.mjs   (rc 0 = alles gut)

import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const hier = path.dirname(fileURLToPath(import.meta.url));
const quelle = process.env.CHIMERA_CHAT_JS
  || path.resolve(hier, "../../rust/crates/gateway/web/module/chat/chat.js");

let klasse = null;
globalThis.HTMLElement = class { attachShadow() {} };
globalThis.customElements = {
  define: (name, k) => { if (name === "chimera-chat") klasse = k; },
  get: () => undefined,
};
globalThis.document = { addEventListener() {} };
globalThis.window = globalThis;
globalThis.localStorage = { getItem: () => null, setItem() {} };

new Function(fs.readFileSync(quelle, "utf8"))();

let ok = 0, fail = 0;
const pruefe = (ist, soll, was) => {
  if (JSON.stringify(ist) === JSON.stringify(soll)) { ok++; console.log(`  ok    ${was}`); }
  else { fail++; console.log(`  FAIL  ${was}: ${JSON.stringify(ist)} (erwartet ${JSON.stringify(soll)})`); }
};

console.log("=== Chat: neuer Chat und Archivieren ===");

const text = fs.readFileSync(quelle, "utf8");
pruefe(text.includes('id="neu"'), true, "Knopf '+ Chat' steht im Template");
pruefe(text.includes('id="archiv"'), true, "Knopf 'Archiv' steht im Template");
pruefe(text.includes('"/api/chat/neu"'), true, "Route /api/chat/neu wird gerufen");
pruefe(text.includes('"/api/chat/archivieren"'), true, "Route /api/chat/archivieren wird gerufen");
pruefe(text.includes("window.confirm"), true, "Archivieren fragt nach (unumkehrbar)");

// Ein Aufruf mit Attrappen: was geht auf die Leitung?
const aufrufe = [];
globalThis.window.chimera = {
  api: async (pfad, opt) => { aufrufe.push({ pfad, opt }); return { ok: true, haupt: "neu-1" }; },
};
const instanz = Object.create(klasse.prototype);
instanz.shadowRoot = { getElementById: () => null };
instanz.blase = () => {};
instanz.sitzungenLaden = async () => {};

globalThis.window.prompt = () => "  Thema A  ";
await instanz.neueSitzung();
pruefe(aufrufe[0]?.pfad, "/api/chat/neu", "neueSitzung ruft /api/chat/neu");
pruefe(JSON.parse(aufrufe[0].opt.body), { titel: "Thema A" }, "Titel wird getrimmt mitgegeben");

aufrufe.length = 0;
globalThis.window.prompt = () => "";
await instanz.neueSitzung();
pruefe(JSON.parse(aufrufe[0].opt.body), {}, "ohne Titel geht ein leeres Objekt");

aufrufe.length = 0;
globalThis.window.confirm = () => true;
await instanz.archivieren();
pruefe(aufrufe[0]?.pfad, "/api/chat/archivieren", "archivieren ruft die richtige Route");

// Fehler landet als Systemblase, nicht im Nichts.
const blasen = [];
instanz.blase = (art, txt) => blasen.push([art, txt]);
globalThis.window.chimera.api = async () => ({ ok: false, fehler: "kaputt" });
aufrufe.length = 0;
await instanz.neueSitzung();
pruefe(blasen.length, 1, "ein Fehler wird gezeigt (Systemblase)");

console.log(`\nErgebnis: ${ok} ok, ${fail} fehlgeschlagen`);
process.exit(fail === 0 ? 0 : 1);
