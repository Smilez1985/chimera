// Prüft die Größenrechnung der Eingabe im Chat-Modul ohne Browser.
//
// Befund smilez (15.11.2026): „die prompt Eingabe klebt oben, den Text kann
// man nicht mehr lesen … den prompt Bereich manipulierbar, dynamisch nach
// oben vergrösserbar machen." Die Höhe des Eingabefelds ist eine Rechnung mit
// drei Zahlen (`eingabeHoehe`) bzw. vier (`griffHoehe`) — genau die wird hier
// an der ECHTEN `chat.js` geprüft, nicht nachgebaut.
//
// Aufruf: node tests/js/chat_eingabe.mjs   (rc 0 = alles gut)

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

let pass = 0;
let fail = 0;
function check(name, ist, soll) {
  if (ist === soll) {
    pass += 1;
    console.log(`  ok    ${name}`);
  } else {
    fail += 1;
    console.log(`  FAIL  ${name} -- erwartet ${soll}, bekam ${ist}`);
  }
}

if (!klasse || typeof klasse.eingabeHoehe !== "function"
    || typeof klasse.griffHoehe !== "function") {
  console.log("  FAIL  eingabeHoehe/griffHoehe fehlen (umbenannt?) — nicht pruefbar");
  process.exit(1);
}
const h = klasse.eingabeHoehe;
const g = klasse.griffHoehe;
const MIN = klasse.EINGABE_MIN;
check("kleinste Hoehe ist zwei Zeilen (42)", MIN, 42);

// Ohne Text: die gezogene Hoehe gilt.
check("leer: gezogene Hoehe", h(120, 0, 400), 120);
check("leer, ohne gezogene Hoehe: Minimum", h(0, 0, 400), MIN);

// Text braucht mehr: das Feld waechst, statt abzuschneiden.
check("Text braucht mehr", h(120, 200, 400), 200);
check("Text braucht mehr, aber ueber der Grenze", h(120, 900, 400), 400);

// Nie unter die gezogene Hoehe, auch wenn der Text kurz ist.
check("kurzer Text schrumpft nicht unter die gezogene Hoehe", h(240, 60, 400), 240);

// Grenzen, die kaputt ankommen, duerfen nicht in eine unsinnige Hoehe fuehren.
check("Grenze kleiner als Minimum", h(0, 10, 5), MIN);
check("kaputte Zahlen", h(NaN, NaN, NaN), MIN);

// Ziehen: nach oben (negatives dy) macht hoeher.
check("ziehen nach oben", g(80, -60, MIN, 400), 140);
check("ziehen nach unten", g(200, 60, MIN, 400), 140);
check("ziehen ueber die Grenze", g(300, -400, MIN, 400), 400);
check("ziehen unter das Minimum", g(80, 400, MIN, 400), MIN);
check("kaputtes dy bleibt beim Startwert", g(100, NaN, MIN, 400), 100);

// --- Systemtext im Verlauf trennen --------------------------------------
// Befund smilez 16.11.: „in der chatbubble wieder die system Nachrichten …
// die sollten ein-/ausblendbar sein". Getrennt wird an der echten Datei.
const z = klasse.zerlegen;
const ohne = z("einfach nur text");
check("ohne Systemblock bleibt alles Text", `${ohne.meta}|${ohne.text}`, "|einfach nur text");
const teile = z("[Kanal: web] Du antwortest im Chat.\nAbsätze sind erlaubt.\n\nhallo\n\n[Gesicht: active=mood_idle]");
check("Kanal- und Gesichtsblock landen im Systemtext",
      teile.meta.includes("[Kanal: web]") && teile.meta.includes("[Gesicht:"), true);
check("der eigene Text bleibt allein stehen", teile.text, "hallo");
const leer = z("");
check("leerer Inhalt stürzt nicht ab", `${leer.meta}|${leer.text}`, "|");
check("Klammern mitten im Text sind kein Systemtext",
      z("das [ist] normal").meta, "");
check("nur Systemtext: leerer Rest", z("[Gesicht: active=idle]").text, "");
check("mehrere Blöcke werden getrennt", z("[Kanal: a]\n\n[Gesicht: b]\n\nrichtig").text, "richtig");

// --- Systemmeldungen als eigene Einträge (16.11.2026) --------------------
// Kanalhinweis und Gesichtsausdruck stehen jetzt als `art: system` im
// Verlauf; sichtbar sind sie nur mit dem Haken „Systemtext".
const b = klasse.blaseSichtbar;
check("Systemmeldung ohne Haken verborgen", b("system", false), false);
check("Systemmeldung mit Haken sichtbar", b("system", true), true);
check("normale Nachricht immer sichtbar", b("nachricht", false), true);
check("Verdichtungsmarke immer sichtbar", b("verdichtet", false), true);
check("unbekannte Art bleibt weg", b("quatsch", true), false);
check("leerer Eintrag bleibt weg", b(undefined, true), false);

// --- Listenfortsetzung und Prompt-Historie (smilez, 20.12.2026) ---------
// „1. …"/„- …" am Zeilenanfang bekommen mit Enter die naechste Markierung;
// auf der leeren Listenzeile beendet Enter die Liste. Pfeil hoch/runter
// blaettert durch die zuletzt gesendeten Prompts.
const lf = klasse.listenFolge;
if (typeof lf !== "function") {
  console.log("  FAIL  listenFolge fehlt (umbenannt?) -- nicht pruefbar");
  process.exit(1);
}
let r = lf("1. eins", 7);
check("Nummerierung: naechste Nummer", r && `${r.text}|${r.pos}|${r.senden}`,
      "1. eins\n2. |11|false");
r = lf("1. eins\n2. zwei", 15);
check("Nummerierung: zweite Zeile", r && r.text, "1. eins\n2. zwei\n3. ");
r = lf("  1. eins", 9);
check("Einrueckung bleibt", r && r.text, "  1. eins\n  2. ");
r = lf("1) eins", 7);
check("Klammer-Form 1) wird mitgefuehrt", r && r.text, "1) eins\n2) ");
r = lf("- eins", 6);
check("Bindestrich: naechster Punkt", r && r.text, "- eins\n- ");
r = lf("1. eins\n2. ", 11);
check("leere Nummernzeile beendet die Liste und sendet", r && `${r.text}|${r.pos}|${r.senden}`,
      "1. eins\n|8|true");
r = lf("- eins\n- ", 9);
check("leerer Punkt beendet die Liste und sendet", r && `${r.text}|${r.senden}`,
      "- eins\n|true");
r = lf("hallo", 5);
check("keine Listenzeile: kein Eingriff", r, null);
r = lf("Text 1. mittendrin", 18);
check("Nummer mitten in der Zeile zaehlt nicht", r, null);
r = lf("1. eins", 2);
check("Schreibzeiger in der Markierung: kein Eingriff", r, null);
r = lf("1. eins", 5);
check("Teilen mitten im Text: Rest nach unten", r && `${r.text}|${r.pos}`,
      "1. ei\n2. ns|9");

const hs = klasse.historieSchritt;
if (typeof hs !== "function") {
  console.log("  FAIL  historieSchritt fehlt (umbenannt?) -- nicht pruefbar");
  process.exit(1);
}
const hist = ["erster", "zweiter"];
let h1 = hs(hist, -1, -1, "entwurf");
check("Pfeil hoch: der letzte Prompt", h1 && `${h1.ix}|${h1.text}`, "1|zweiter");
let h2 = hs(hist, 1, -1, "entwurf");
check("nochmal hoch: der vorige", h2 && `${h2.ix}|${h2.text}`, "0|erster");
check("am aeltesten angekommen: kein Schritt", hs(hist, 0, -1, "entwurf"), null);
let h3 = hs(hist, 0, 1, "entwurf");
check("Pfeil runter: naechster", h3 && `${h3.ix}|${h3.text}`, "1|zweiter");
let h4 = hs(hist, 1, 1, "entwurf");
check("unten angekommen: zurueck zum Entwurf", h4 && `${h4.ix}|${h4.text}`, "-1|entwurf");
check("ohne Historie: kein Schritt", hs([], -1, -1, ""), null);
check("runter ohne Verlauf: kein Schritt", hs(hist, -1, 1, ""), null);

// --- Slash-Befehle (20.12.2026) -------------------------------------------
const bl = klasse.befehlLesen;
const bf = klasse.befehleFiltern;
const bd = klasse.befehlDeuten;
check("/hilfe wird erkannt", bl("/hilfe") && bl("/hilfe").name, "hilfe");
check("/suche mit Begriff: Argument bleibt", bl("/suche wetter morgen").arg, "wetter morgen");
check("/suche ohne Begriff: leeres Argument", bl("/suche").arg, "");
check("Text mit / in der Mitte ist kein Befehl", bl("bitte /hilfe"), null);
check("unbekannter Befehl: null", bl("/gibtsnicht"), null);
check("Filter: '/' zeigt alle", bf("/").length, klasse.CHAT_BEFEHLE.length);
check("Filter: '/s' zeigt suche", bf("/s").map((b) => b.name).join(","), "suche");
check("Filter: '/ar' zeigt archiv", bf("/ar").map((b) => b.name).join(","), "archiv");
check("Filter: mit Leerzeichen zu", bf("/suche wetter").length, 0);
check("Filter: kein Slash zu", bf("hallo").length, 0);
check("Deutung /hilfe", bd({ name: "hilfe" }).art, "hilfe");
check("Deutung /neu", bd({ name: "neu" }).art, "neu");
check("Deutung /archiv", bd({ name: "archiv" }).art, "archiv");
check("Deutung /compact", bd(bl("/compact")).art, "compact");
check("Deutung /verdichten", bd(bl("/verdichten")).art, "verdichten");
check("Filter: '/v' zeigt verdichten", bf("/v").map((b) => b.name).join(","), "verdichten");
check("Filter: '/c' zeigt compact", bf("/c").map((b) => b.name).join(","), "compact");
check("Deutung /suche ohne Begriff: fehlt", bd(bl("/suche")).art, "fehlt");
const sz = bd(bl("/suche wetter"));
check("Deutung /suche mit Begriff: art", sz.art, "suche");
check("Deutung /suche: web_suche + Begriff im Text", sz.text.includes("web_suche") && sz.text.includes("wetter"), true);

// --- Kontextanzeige (20.12.2026) ------------------------------------------
const kz = klasse.prototype && klasse.prototype.kontextZeigen;
if (typeof kz === "function") {
  const fake = { kontextText: { textContent: "" }, kontextBalken: { style: {}, className: "" },
                 kontextEl: { title: "" } };
  kz.call(fake, { genutzt: 8000, fenster: 32000, prozent: 25, verdichtet_bei: 22000 });
  check("Kontextanzeige: Prozent im Text", fake.kontextText.textContent.includes("25 %"), true);
  check("Kontextanzeige: Balkenbreite", fake.kontextBalken.style.width, "25%");
  check("Kontextanzeige: Farbe normal", fake.kontextBalken.className, "");
  kz.call(fake, { genutzt: 25000, fenster: 32000, prozent: 78 });
  check("Kontextanzeige: gelb ab 75 %", fake.kontextBalken.className, "gelb");
  kz.call(fake, { genutzt: 31000, fenster: 32000, prozent: 97 });
  check("Kontextanzeige: rot ab 95 %", fake.kontextBalken.className, "rot");
  kz.call(fake, { genutzt: 0, fenster: 0, prozent: 0 });
  check("Kontextanzeige: ohne Fenster '?'", fake.kontextText.textContent, "Kontext ?");
} else {
  check("kontextZeigen fehlt", false, true);
}

// --- @-Dateireferenz (20.12.2026) ----------------------------------------
const aw = klasse.atWort;
check("atWort: am Anfang", JSON.stringify(aw("@")), JSON.stringify({ start: 0, q: "" }));
check("atWort: nach Leerzeichen", JSON.stringify(aw("siehe @arbeit/x")), JSON.stringify({ start: 6, q: "arbeit/x" }));
check("atWort: leeres Wort nach @", JSON.stringify(aw("hi @")), JSON.stringify({ start: 3, q: "" }));
check("atWort: E-Mail ist keine Referenz", aw("mail@example.com"), null);
check("atWort: Ende ohne @", aw("kein at"), null);
check("atWort: nimmt das letzte @", JSON.stringify(aw("@a @b")), JSON.stringify({ start: 3, q: "b" }));

// --- !-Shell-Durchgriff (21.12.2026) ---------------------------------------
check("shellBefehl ist da", typeof (klasse.prototype || {}).shellBefehl, "function");

// --- Eigene Befehle (21.12.2026) -----------------------------------------
const bfu = klasse.befehlFuellen;
check("befehlFuellen: $ARGUMENTS", bfu("fasse zusammen: $ARGUMENTS", "dies und das"),
      "fasse zusammen: dies und das");
check("befehlFuellen: $1/$2", bfu("$1 und $2", "alpha beta"), "alpha und beta");
check("befehlFuellen: fehlendes $3 leer", bfu("x $3", "nur eins"), "x ");
check("befehlFuellen: leerer Text", bfu("", "x"), "");

const eig = [{ name: "zusammenfassen", arg: true, hilfe: "Fasst zusammen",
               text: "Fasse zusammen: $ARGUMENTS" }];
const lel = bl("/zusammenfassen kurz und knapp", eig);
check("befehlLesen: eigener Befehl", lel && lel.name, "zusammenfassen");
check("befehlLesen: eigener Befehl Argument", lel && lel.arg, "kurz und knapp");
check("befehlLesen: als eigen markiert", !!(lel && lel.eigen), true);
const del = bd(lel);
check("befehlDeuten: eigener Befehl -> art eigen", del && del.art, "eigen");
check("befehlDeuten: eigener Befehl Text gefüllt", del && del.text,
      "Fasse zusammen: kurz und knapp");
check("Filter: eigener Befehl erscheint", bf("/zus", eig).map((x) => x.name).join(","),
      "zusammenfassen");

// --- Werkzeugaufrufe als ausklappbare Zeile (21.12.2026) -----------------
const wlFn = klasse.werkzeugListe;
if (typeof wlFn === "function") {
  check("werkzeugListe: leer -> null", wlFn([]), null);
  check("werkzeugListe: kein Array -> null", wlFn(undefined), null);
  check("werkzeugListe: Eintrag ohne Name zaehlt nicht",
        wlFn([{ text: "x" }]), null);
  const einer = wlFn([{ werkzeug: "web_suche", text: "3 Treffer", dauer_ms: 420, weg: "nativ" }]);
  check("werkzeugListe: einer -> Name im Titel", einer && einer.titel, "⚙ web_suche");
  check("werkzeugListe: einer -> eine Zeile", einer && einer.zeilen.length, 1);
  check("werkzeugListe: Zeile nennt Dauer und Weg", einer && einer.zeilen[0].text,
        "3 Treffer · 420 ms · nativ");
  const zwei = wlFn([
    { werkzeug: "run_command", text: "ok", dauer_ms: 1500, weg: "text" },
    { werkzeug: "read_file", text: "", dauer_ms: 0, weg: "" },
  ]);
  check("werkzeugListe: mehrere -> Anzahl im Titel", zwei && zwei.titel,
        "⚙ 2 Werkzeugaufrufe");
  check("werkzeugListe: Rueckfall benannt", zwei && zwei.zeilen[0].text,
        "ok · 1,5 s · Rückfall");
  check("werkzeugListe: ohne Dauer keine Zahl", zwei && zwei.zeilen[1].text, "");
  check("werkzeugListe: Schritte ohne Namen ignoriert",
        wlFn([{ werkzeug: "", text: "x" }, { werkzeug: "a", text: "", dauer_ms: 0, weg: "" }]).titel,
        "⚙ a");
  check("dauerText: 0 heisst ungemessen", klasse.dauerText(0), "");
  check("dauerText: unter einer Sekunde in ms", klasse.dauerText(80), "80 ms");
  check("dauerText: Sekunden mit Komma", klasse.dauerText(2340), "2,3 s");
} else {
  check("werkzeugListe fehlt", false, true);
}

console.log(`\nErgebnis: ${pass} ok, ${fail} fehlgeschlagen`);
process.exit(fail ? 1 : 0);
