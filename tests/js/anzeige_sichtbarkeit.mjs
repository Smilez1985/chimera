// Prüft die Sichtbarkeitsregel des Anzeige-Moduls ohne Browser.
//
// Was hier schiefgehen kann, ist keine Frage von Pixeln: Das Gesicht fragt
// alle 200 ms ein Bild ab. Ist es nicht zu sehen (Reiter versteckt, aus dem
// Bild gescrollt, von der Anmeldemaske verdeckt), darf es das nicht tun —
// sonst rechnet der Pi für ein Bild, das niemand ansieht.
//
// Zusagen, die dieser Test prüft (an der ECHTEN `anzeige.js`, nicht an einem
// Nachbau):
//   1. Ein verstecktes Dokument hält den Abruf an (`visibilitychange`).
//   2. `_runde` holt nichts, solange `_imBild` false ist — auch wenn der
//      Takt gerade gelaufen ist.
//   3. Der `IntersectionObserver` schaltet `_imBild` und hält den Takt an
//      bzw. weckt ihn beim Zurückkommen.
//   4. `disconnectedCallback` meldet den Beobachter ab (sonst liefe der
//      Abruf in einem Reiter weiter, den niemand ansieht).
//
// Aufruf: node tests/js/anzeige_sichtbarkeit.mjs   (rc 0 = alles gut)

import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const hier = path.dirname(fileURLToPath(import.meta.url));
const quelle = process.env.CHIMERA_ANZEIGE_JS
  || path.resolve(hier, "../../rust/crates/gateway/web/module/anzeige/anzeige.js");

// --- DOM-Ersatz -----------------------------------------------------------
let klasse = null;
let beobachter = null;
const fristen = new Map();
let fristZaehler = 0;
let geholt = 0;

const canvasAttrappe = () => ({
  width: 0,
  height: 0,
  getContext: () => ({
    createImageData: (w, h) => ({ data: new Uint8ClampedArray(w * h * 4) }),
    putImageData() {},
    drawImage() {},
  }),
});

const wurzelAttrappe = (element) => ({
  innerHTML: "",
  querySelector: () => element,
  getElementById: () => element,
});

globalThis.HTMLElement = class {
  constructor() { this._lauscher = {}; }
  attachShadow() { this.shadowRoot = wurzelAttrappe(canvasAttrappe()); return this.shadowRoot; }
  addEventListener(name, fn) { this._lauscher[name] = fn; }
  removeEventListener() {}
  hasAttribute() { return false; }
};
globalThis.customElements = {
  define: (name, k) => { if (name === "chimera-anzeige") klasse = k; },
  get: () => undefined,
};
globalThis.window = globalThis;
globalThis.document = {
  hidden: false,
  _lauscher: {},
  addEventListener(name, fn) { this._lauscher[name] = fn; },
  removeEventListener(name) { delete this._lauscher[name]; },
  createElement: () => ({}),
};
globalThis.IntersectionObserver = class {
  constructor(cb) { this.cb = cb; this.abgemeldet = false; beobachter = this; }
  observe(el) { this.el = el; }
  disconnect() { this.abgemeldet = true; }
};
// Zeitgeber als Attrappe: der Test will wissen, DASS neu geplant bzw.
// angehalten wird, nicht nach 200 ms wirklich etwas abrufen.
globalThis.setTimeout = (fn, ms) => { fristZaehler += 1; fristen.set(fristZaehler, fn); return fristZaehler; };
globalThis.clearTimeout = (id) => { fristen.delete(id); };
globalThis.fetch = async () => { geholt += 1; return { status: 204, ok: true }; };
globalThis.localStorage = { getItem: () => null, setItem() {} };

new Function(fs.readFileSync(quelle, "utf8"))();

// --- Prüfrahmen -----------------------------------------------------------
let pass = 0;
let fail = 0;
function check(name, ist, soll) {
  const gleich = JSON.stringify(ist) === JSON.stringify(soll);
  if (gleich) {
    pass += 1;
    console.log(`  ok    ${name} -> ${JSON.stringify(ist)}`);
  } else {
    fail += 1;
    console.log(`  FAIL  ${name} -- erwartet ${JSON.stringify(soll)}, bekam ${JSON.stringify(ist)}`);
  }
}

if (!klasse || typeof klasse.prototype._runde !== "function") {
  console.log("  FAIL  Klasse/Methode _runde fehlt (umbenannt?) — nicht prüfbar");
  process.exit(1);
}

// **Kein attachShadow hier**: `connectedCallback` legt die Wurzel selbst an
// und meldet dabei die Lauscher an. Wer vorher eine Wurzel baut, laesst genau
// den Block ueberspringen, den dieser Test prueft (erster Anlauf: Handler
// undefined, weil die Bedingung `if (!this.shadowRoot)` schon erfuellt war).
const neu = () => {
  geholt = 0;
  fristen.clear();
  beobachter = null;
  document.hidden = false;
  document._lauscher = {};
  return new klasse();
};

// --- 2. Ohne Sichtbarkeit wird nicht geholt -------------------------------
const instanz = neu();
instanz.laeuft = true;
instanz._imBild = false;
instanz.zaehler = 0;
await instanz._runde();
check("aus dem Bild: kein Abruf", geholt, 0);
check("aus dem Bild: kein neuer Takt", fristen.size, 0);

instanz._imBild = true;
await instanz._runde();
check("im Bild: ein Abruf", geholt, 1);
check("im Bild: naechster Takt steht", fristen.size, 1);

// --- 1. Versteckter Reiter ------------------------------------------------
const zwei = neu();
zwei.laeuft = true;
zwei._imBild = true;
zwei.connectedCallback();
const sichtbarHandler = document._lauscher["visibilitychange"];
check("visibilitychange ist angemeldet", typeof sichtbarHandler, "function");
document.hidden = true;
fristen.clear();
sichtbarHandler();
check("Reiter versteckt: kein Takt", fristen.size, 0);
fristen.clear();
await zwei._runde();
check("Reiter versteckt: _runde holt nichts", geholt, 0);
document.hidden = false;
sichtbarHandler();
check("Reiter zurueck: Takt steht wieder", fristen.size, 1);

// --- 3. Der Beobachter ----------------------------------------------------
check("Beobachter angelegt", beobachter !== null, true);
const drei = neu();
drei.laeuft = true;
drei.connectedCallback();
const b = beobachter;
check("ohne Beobachter-Meldung gilt: im Bild", drei._imBild, true);
// Wichtig: hier NICHT leeren. Der Punkt ist ja, dass ein LAUFENDER Takt
// angehalten wird — war die Liste vorher leer, kann die Verfaelschung
// "clearTimeout faellt weg" gruen bleiben (erster Anlauf: genau das).
check("vor der Meldung: ein Takt steht", fristen.size, 1);
b.cb([{ isIntersecting: false }]);
check("aus dem Bild: _imBild false", drei._imBild, false);
check("aus dem Bild: laufender Takt angehalten", fristen.size, 0);
b.cb([{ isIntersecting: true }]);
check("wieder im Bild: _imBild true", drei._imBild, true);
check("wieder im Bild: Takt steht wieder", fristen.size, 1);

// --- 4. Abmelden ----------------------------------------------------------
drei.disconnectedCallback();
check("abgemeldet: Beobachter getrennt", b.abgemeldet, true);
check("abgemeldet: Handler entfernt", document._lauscher["visibilitychange"], undefined);

console.log(`\nErgebnis: ${pass} ok, ${fail} fehlgeschlagen`);
process.exit(fail ? 1 : 0);
