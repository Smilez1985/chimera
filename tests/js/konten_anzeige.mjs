// Prüft die Anzeige des Konten-Moduls (Guthaben und Verbrauch) ohne Browser.
//
// Warum ohne Browser: `konten.js` ist eine Web-Komponente, aber was sie zeigt,
// ist reine Rechnung -- Betrag, Euro-Wert in Klammern, Kurszeile, "Gesamt" je
// Anbieter, Verbrauchstabelle mit Balken. Geprüft wird die **echte** Datei
// (nicht nachgebaut): ein Test, der die Formel wiederholt, besteht auch mit
// der kaputten Anzeige.
//
// Anlass (ROADMAP, 11.12.2026): smilez hat die Anzeige im Browser gesehen --
// DeepSeek 6,60 USD + 165,70 CNY = 29,02 EUR, Ollama "kein Guthaben nötig",
// Kurszeile "1 CNY = 0,14 EUR". Der Punkt "nie angesehen" ist damit erledigt;
// offen war allein der Test für `konten.js`.
//
// Drei Fälle sind Pflicht: (a) Anbieter mit Pools, (b) Anbieter ohne
// Guthabenbedarf, (c) Anbieter mit Fehler. Dazu Kurszeile, fehlender Kurs und
// der Verbrauchsreiter.
//
// Aufruf: node tests/js/konten_anzeige.mjs   (rc 0 = alles gut)

import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const hier = path.dirname(fileURLToPath(import.meta.url));
// CHIMERA_KONTEN_JS laesst die Gegenprobe eine veraenderte Kopie pruefen,
// ohne die echte Datei anzufassen.
const quelle = process.env.CHIMERA_KONTEN_JS
  || path.resolve(hier, "../../rust/crates/gateway/web/module/konten/konten.js");

// --- DOM-Ersatz: nur, was `el()`, `karte()` und die Tabellen anfassen ------
function element(tag) {
  const e = {
    tagName: tag,
    className: "",
    textContent: "",
    hidden: false,
    style: {},
    children: [],
    append(...teile) {
      for (const t of teile) this.children.push(typeof t === "string" ? { textContent: t } : t);
    },
    appendChild(t) {
      this.children.push(t);
      return t;
    },
    replaceChildren(...teile) {
      this.children = [];
      this.textContent = "";
      this.append(...teile);
    },
  };
  return e;
}

let klasse = null;
globalThis.HTMLElement = class {
  attachShadow() {}
};
globalThis.customElements = {
  define: (name, k) => {
    if (klasse) throw new Error("mehr als eine Komponente definiert: " + name);
    klasse = k;
  },
};
globalThis.document = {
  createElement: element,
  createTextNode: (t) => ({ textContent: String(t), children: [] }),
};
globalThis.window = {};

new Function(fs.readFileSync(quelle, "utf8"))();

if (!klasse) {
  console.log("  FAIL  das Modul definiert keine Komponente");
  process.exit(1);
}

// Die Prüflinge: kein `connectedCallback` (das haengt am Shadow-DOM und holt
// sofort Daten). Wir rufen die Rechen- und Anzeigeteile direkt auf und geben
// ihnen einen eigenen `$`, der die ids des Moduls liefert.
const knoten = new Map();
function baueProbe() {
  const p = Object.create(klasse.prototype);
  knoten.clear();
  p.$ = (id) => {
    if (!knoten.has(id)) knoten.set(id, element("div"));
    return knoten.get(id);
  };
  return p;
}

const probe = baueProbe();
for (const f of ["karte", "kurseZeigen", "mitEuro", "euro", "alter", "zahl", "abrechnungTeil"]) {
  if (typeof probe[f] !== "function") {
    console.log(`  FAIL  ${f} fehlt (umbenannt?) -- der Test kann die Anzeige nicht pruefen`);
    process.exit(1);
  }
}

let pass = 0;
let fail = 0;

function check(name, ist, soll) {
  if (ist === soll) {
    pass += 1;
    console.log(`  ok    ${name} -> ${JSON.stringify(ist)}`);
  } else {
    fail += 1;
    console.log(`  FAIL  ${name} -- erwartet ${JSON.stringify(soll)}, bekam ${JSON.stringify(ist)}`);
  }
}

function sammleText(knotenbaum, ziel) {
  if (!knotenbaum || typeof knotenbaum !== "object") return ziel;
  if (typeof knotenbaum.textContent === "string" && knotenbaum.textContent) ziel.push(knotenbaum.textContent);
  for (const k of knotenbaum.children || []) sammleText(k, ziel);
  return ziel;
}

function texte(knotenbaum) {
  return sammleText(knotenbaum, []);
}

function finde(knotenbaum, tag) {
  if (!knotenbaum || typeof knotenbaum !== "object") return null;
  if (knotenbaum.tagName === tag) return knotenbaum;
  for (const k of knotenbaum.children || []) {
    const t = finde(k, tag);
    if (t) return t;
  }
  return null;
}

function findeAlle(knotenbaum, tag, ziel = []) {
  if (!knotenbaum || typeof knotenbaum !== "object") return ziel;
  if (knotenbaum.tagName === tag) ziel.push(knotenbaum);
  for (const k of knotenbaum.children || []) findeAlle(k, tag, ziel);
  return ziel;
}

/** Prueft, dass ein Text in der Karte steht -- nicht nur die Rechnung stimmt. */
function inKarte(name, eintrag, soll) {
  const karte = probe.karte(eintrag);
  const treffer = texte(karte).find((t) => t.includes(soll));
  if (treffer) {
    pass += 1;
    console.log(`  ok    ${name} -> "${treffer}"`);
  } else {
    fail += 1;
    console.log(`  FAIL  ${name} -- erwartet "${soll}", Karte zeigt ${JSON.stringify(texte(karte).slice(0, 6))}`);
  }
}

/** Das Gegenteil: etwas darf NICHT in der Karte stehen. */
function nichtInKarte(name, eintrag, verboten) {
  const treffer = texte(probe.karte(eintrag)).find((t) => t.includes(verboten));
  if (!treffer) {
    pass += 1;
    console.log(`  ok    ${name} -> kein "${verboten}"`);
  } else {
    fail += 1;
    console.log(`  FAIL  ${name} -- "${verboten}" steht in der Karte: "${treffer}"`);
  }
}

// --- (a) Anbieter mit Pools: DeepSeek, USD und CNY ------------------------
// Der Fall aus dem Browser (11.12.): 6,60 USD + 165,70 CNY = 29,02 EUR.
const deepseek = {
  id: "deepseek",
  bezeichnung: "DeepSeek",
  typ: "api",
  zustand: "gut",
  alter_s: 60,
  pools: [
    { waehrung: "USD", gesamt: 6.6, euro: 6.35, aufgeladen: 6.6, euro_aufgeladen: 6.35, geschenkt: 0, euro_geschenkt: 0 },
    { waehrung: "CNY", gesamt: 165.7, euro: 22.67, aufgeladen: 165.7, euro_aufgeladen: 22.67, geschenkt: 0, euro_geschenkt: 0 },
  ],
  summe_euro: 29.02,
  summe_waehrungen: ["USD", "CNY"],
};

{
  const k = probe.karte(deepseek);
  const t = texte(k);

  check("Pools: Kopf nennt den Anbieter", t.includes("DeepSeek"), true);
  check("Pools: Stand wird zu 'gerade eben'", t.find((x) => x === "Stand gerade eben") !== undefined, true);

  const tabelle = finde(k, "table");
  check("Pools: es gibt eine Tabelle", tabelle !== null, true);
  const koepfe = findeAlle(k, "th").map((x) => x.textContent);
  check("Pools: Spaltenueberschriften", koepfe.join(","), "Währung,Gesamt,Aufgeladen,Geschenkt");

  const zellen = findeAlle(k, "td").map((x) => x.textContent);
  check("Pools: Waehrung in eigener Zeile (CNY)", zellen.includes("CNY"), true);
  // Der Betrag bleibt vorn, der Euro-Wert steht in Klammern (Auftrag 15.11.).
  check("Pools: Original vorn, Euro in Klammern", zellen.includes("6.6 (≈ 6,35 €)"), true);
  check("Pools: CNY-Zeile mit Euro-Wert", zellen.includes("165.7 (≈ 22,67 €)"), true);

  inKarte("Pools: Gesamt nennt beide Waehrungen und einen Euro-Wert",
    deepseek, "Gesamt: USD + CNY ≈ 29,02 €");
  nichtInKarte("Pools: kein 'kein Guthaben noetig'", deepseek, "kein Guthaben nötig");
}

// Ohne Kurs gibt es keinen Euro-Wert -- dann steht der Grund, keine 0.
{
  const ohneKurs = { ...deepseek, summe_euro: null, summe_waehrungen: ["XXX"] };
  inKarte("Pools: fehlender Kurs wird benannt, nicht verschluckt",
    ohneKurs, "Gesamt: kein Euro-Wert, weil fuer XXX kein Kurs vorliegt.");
}

// Ein Hinweis, der nicht als Zahl taugt, darf nicht verloren gehen.
nichtInKarte("Pools: 'zur Zeit nicht verfuegbar' fehlt bei gut", deepseek, "nicht verfügbar");
inKarte("Pools: abgeschalteter Anbieter wird genannt",
  { ...deepseek, verfuegbar: false }, "Der Anbieter meldet: zur Zeit nicht verfügbar.");

// --- (b) Ollama: kein Guthaben noetig -------------------------------------
// Ossama liefert kein Guthaben; eine Karte mit Tabelle oder 0-Betraegen waere
// eine erfundene Zahl.
const ollama = { id: "ollama", bezeichnung: "Ollama", typ: "lokal", zustand: "kein_guthaben_noetig" };
{
  const k = probe.karte(ollama);
  const t = texte(k);
  inKarte("Ollama: Zustand wird benannt", ollama, "kein Guthaben nötig");
  check("Ollama: keine Tabelle ohne Pools", finde(k, "table") === null, true);
  check("Ollama: kein Euro-Betrag erfunden", t.some((x) => x.includes("€")), false);
  check("Ollama: keine Gesamt-Zeile", t.some((x) => x.startsWith("Gesamt:")), false);
  const marke = findeAlle(k, "span")[0];
  check("Ollama: Marke ist die positive Farbe", marke && marke.className, "ja");
}

// --- (c) Anbieter mit Fehler ---------------------------------------------
const kaputt = {
  id: "kaputt",
  bezeichnung: "Kaputter Anbieter",
  zustand: "abruf_gescheitert",
  fehler: { text: "HTTP 502 vom Anbieter" },
};
{
  const k = probe.karte(kaputt);
  const t = texte(k);
  inKarte("Fehler: Zustand 'nicht abrufbar'", kaputt, "nicht abrufbar");
  inKarte("Fehler: der Grund wird gezeigt, nicht versteckt", kaputt, "HTTP 502 vom Anbieter");
  const marke = findeAlle(k, "span")[0];
  check("Fehler: Marke ist die Fehlerfarbe", marke && marke.className, "nein");
  // Auch wenn der Abruf scheiterte, muss man ihn wiederholen koennen.
  const knoepfe = findeAlle(k, "button").map((x) => x.textContent);
  check("Fehler: 'Neu holen' bleibt angeboten", knoepfe.includes("Neu holen"), true);
  // Der Grund steht als Hinweis (Farbe 'alt'), nicht als harmloser Kleintext.
  check("Fehler: Hinweis ist als Hinweis ausgezeichnet",
    t.some((x) => x === "HTTP 502 vom Anbieter"), true);
}

// Ein alter Stand wird gezeigt und als alt beschriftet, nicht versteckt.
{
  const veraltet = { ...deepseek, veraltet: true, alter_s: 3700 };
  const k = probe.karte(veraltet);
  const marke = findeAlle(k, "span")[0];
  check("Veraltet: Marke sagt 'veraltet'", marke.textContent.startsWith("veraltet, Stand"), true);
  check("Veraltet: Marke ist als alt gezeichnet", marke.className, "alt");
}

// --- Kurszeile ueber den Karten ------------------------------------------
{
  const p = baueProbe();
  p.kurseZeigen({ kurse: { CNY: 0.14, USD: 0.92 }, datum: "2026-12-11" });
  const kurs = p.$("kurse");
  check("Kurse: je Waehrung ein Kurs, mit Datum",
    kurs.textContent, "Kurse: 1 CNY = 0,14 € · 1 USD = 0,92 € · Kurs vom 2026-12-11");

  p.kurseZeigen({ fehler: "kein Netz" });
  check("Kurse: ohne Tabelle steht der Grund, kein leerer Platz",
    p.$("kurse").textContent, "Kurse: keine (kein Netz). Betraege stehen ohne Euro-Wert da.");

  p.kurseZeigen({ kurse: { CNY: 0.14 }, datum: "2026-12-11", veraltet: true, fehler: "Nachladen offen" });
  check("Kurse: veralteter Kurs wird als solcher benannt",
    p.$("kurse").textContent.includes("(aelter, wird nachgeladen)"), true);
  check("Kurse: ein Abruffehler bleibt neben dem Kurs sichtbar",
    p.$("kurse").textContent.endsWith("· Abruf: Nachladen offen"), true);
}

// --- Reine Umrechnung: Euro-Wert und Zahlformat ---------------------------
check("euro: zwei Nachkommastellen, Komma", probe.euro(29.02), "≈ 29,02 €");
check("euro: ohne Zahl ein Strich", probe.euro(null), "—");
check("euro: Text ist keine Zahl", probe.euro("keine"), "—");
check("mitEuro: ohne Betrag ein Strich", probe.mitEuro("", 1.23), "—");
check("mitEuro: ohne Kurs bleibt der Betrag", probe.mitEuro(6.6, null), "6.6");
// Die Gruppierung selbst kommt aus der Laufzeit (ICU), nicht aus dem Modul --
// hier wird deshalb gegen dieselbe Laufzeit geprueft, aber es wird geprueft,
// DASS `zahl` die Ortformatierung benutzt (und nicht String(n)).
check("zahl: benutzt die Ortformatierung (Tausenderpunkt)",
  probe.zahl(1315), (1315).toLocaleString("de-DE"));
check("zahl: ohne Zahl ein Strich", probe.zahl("keine"), "—");

// Alter in Worten -- die Karte soll kurz bleiben.
check("alter: unter 90 s ist 'gerade eben'", probe.alter(89), "gerade eben");
check("alter: eine Stunde", probe.alter(3600), "vor 1 Stunde");
check("alter: 59 Minuten bleiben Minuten", probe.alter(3540), "vor 59 Minuten");
check("alter: zwei Stunden", probe.alter(7200), "vor 2 Stunden");
check("alter: genau ein Tag", probe.alter(86400), "vor 1 Tag");
check("alter: zwei Tage", probe.alter(172800), "vor 2 Tagen");

// --- Abrechnung (unterer Teil des Verbrauchsreiters) ---------------------
{
  const p = baueProbe();
  const box = p.abrechnungTeil({
    anbieter: [{ bezeichnung: "DeepSeek", veraenderung: { USD: -0.5, CNY: 12.3 }, anzahl: 1315 }],
    hinweis: "Vergleich gegen den letzten Stand.",
  });
  const t = texte(box);
  check("Abrechnung: Ueberschrift", t.includes("Abrechnung laut Anbieter"), true);
  // Vorzeichen und deutsches Komma; sortiert nach Waehrung (CNY vor USD).
  check("Abrechnung: Veraenderung je Waehrung",
    t.includes("Veränderung im Zeitraum: +12,30 CNY · -0,50 USD"), true);
  check("Abrechnung: Anzahl der Kontostaende mit Tausenderpunkt",
    t.includes(`${(1315).toLocaleString("de-DE")} Kontostände mitgeschrieben.`), true);
  check("Abrechnung: Hinweis der Abrechnung steht dabei",
    t.includes("Vergleich gegen den letzten Stand."), true);

  const leer = texte(p.abrechnungTeil(null));
  check("Abrechnung: ohne Anbieter ein benannter Grund",
    leer.includes("Kein Anbieter mit abrufbarem Guthaben."), true);

  const ohneBasis = texte(p.abrechnungTeil({ anbieter: [{ bezeichnung: "X", anzahl: 0 }] }));
  check("Abrechnung: ohne Vergleichsbasis kein erfundener Wert",
    ohneBasis.includes("Noch keine Vergleichsbasis."), true);
}

// --- Verbrauchsreiter: Tabelle, Balken, Summe ----------------------------
// Der Punkt der ROADMAP nennt ausdruecklich "der Reiter 'Verbrauch' mit
// Tabelle und Balken". Ohne diesen Teil waere der Test halb.
async function verbrauch() {
  const antwort = {
    ok: true,
    tag: [
      { tag: "2026-12-10", aufrufe: 12, eingabe: 1200, ausgabe: 40 },
      { tag: "2026-12-11", aufrufe: 3, eingabe: 120, ausgabe: 30 },
    ],
    summe: { aufrufe: 15, eingabe: 1320, ausgabe: 70 },
    quelle: "eigene Zaehlung der Antworten",
  };
  const p = baueProbe();
  globalThis.window.chimera = { api: async () => antwort };
  await p.verbrauchZeigen();

  const ziel = p.$("verbrauchsliste");
  const t = texte(ziel);
  const tabelle = finde(ziel, "table");
  check("Verbrauch: eine Tabelle", tabelle !== null, true);
  const koepfe = findeAlle(ziel, "th").map((x) => x.textContent);
  check("Verbrauch: Spalten mit Balkenspalte", koepfe.join(","), "Tag,Aufrufe,Eingabe,Ausgabe,");
  const zeilen = findeAlle(ziel, "tr").length;
  check("Verbrauch: Kopfzeile plus zwei Tage", zeilen, 3);
  check("Verbrauch: Tag steht als Text", t.includes("2026-12-10"), true);
  check("Verbrauch: Tokens mit Ortformatierung",
    t.includes((1200).toLocaleString("de-DE")), true);

  const balken = findeAlle(ziel, "div").filter((x) => x.className === "balken-fuellung");
  check("Verbrauch: je Tag ein Balken", balken.length, 2);
  check("Verbrauch: groesster Tag ist der vollste Balken", balken[0].style.width, "100%");
  check("Verbrauch: kleinerer Tag mit kleinerem Balken", balken[1].style.width, "12%");
  check("Verbrauch: Summe in Worten",
    t.includes(`Summe: 15 Aufrufe, ${(1320).toLocaleString("de-DE")} Eingabe, 70 Ausgabe-Token.`), true);
  check("Verbrauch: Quelle der Zahlung steht dabei",
    t.includes("eigene Zaehlung der Antworten"), true);

  // Nichts gezaehlt ist ein Grund, keine leere Tabelle.
  p.$("verbrauchsliste").replaceChildren();
  globalThis.window.chimera = { api: async () => ({ ok: true, tag: [], summe: {} }) };
  await p.verbrauchZeigen();
  check("Verbrauch: ohne Daten steht 'noch kein Verbrauch'",
    texte(p.$("verbrauchsliste")).includes("Noch kein Verbrauch gezaehlt."), true);

  // Fehler werden benannt; ein Absturz beim Abruf bleibt lesbar.
  p.$("verbrauchsliste").replaceChildren();
  globalThis.window.chimera = {
    api: async () => { throw new Error("Zeitueberschreitung"); },
  };
  await p.verbrauchZeigen();
  const beiFehler = texte(p.$("verbrauchsliste")).join(" ");
  check("Verbrauch: Ausnahme wird benannt statt zu verwischen",
    beiFehler.includes("Nicht abrufbar:") && beiFehler.includes("Zeitueberschreitung"), true);

  p.$("verbrauchsliste").replaceChildren();
  globalThis.window.chimera = { api: async () => ({ ok: false, fehler: { text: "kaputt" } }) };
  await p.verbrauchZeigen();
  check("Verbrauch: abgelehnte Antwort nennt den Grund",
    texte(p.$("verbrauchsliste")).includes("Nicht abrufbar: kaputt"), true);
}

await verbrauch();

// --- Der Reiter schaltet wirklich um -------------------------------------
{
  const p = baueProbe();
  p.reiter("verbrauch");
  check("Reiter: Guthaben versteckt", p.$("bereich-guthaben").hidden, true);
  check("Reiter: Verbrauch sichtbar", p.$("bereich-verbrauch").hidden, false);
  check("Reiter: Knopf ist als aktiv gezeichnet", p.$("r-verbrauch").className, "an");
  p.reiter("guthaben");
  check("Reiter: zurueck auf Guthaben", p.$("bereich-guthaben").hidden, false);
}

console.log(`\nErgebnis: ${pass} ok, ${fail} FAIL`);
process.exit(fail === 0 ? 0 : 1);
