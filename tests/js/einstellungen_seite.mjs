// Prüft die Auskünfte der Einstellungsseite ohne Browser.
//
// Was schiefgehen kann, ist die Anzeige — eine Seite, die „aus, 0 %" zeigt,
// obwohl 80 % eingestellt sind, behauptet etwas Falsches. Geprüft werden die
// beiden reinen Rechnungen an der ECHTEN `einstellungen.js`:
// `audioText` (Zustand und Lautstärke in Worten) und `passwortFehler`
// (die Vorprüfung des Kennwortwechsels).
//
// Aufruf: node tests/js/einstellungen_seite.mjs   (rc 0 = alles gut)

import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const hier = path.dirname(fileURLToPath(import.meta.url));
const quelle = process.env.CHIMERA_EINSTELLUNGEN_JS
  || path.resolve(hier, "../../rust/crates/gateway/web/module/einstellungen/einstellungen.js");

let klasse = null;
globalThis.HTMLElement = class { attachShadow() {} };
globalThis.customElements = {
  define: (name, k) => { if (name === "chimera-einstellungen") klasse = k; },
  get: () => undefined,
};
globalThis.window = globalThis;
globalThis.document = {};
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

if (typeof klasse.kostenpauseText !== "function") {
  console.log("  FAIL  kostenpauseText fehlt (umbenannt?) — nicht pruefbar");
  process.exit(1);
}
if (!klasse || typeof klasse.audioText !== "function"
    || typeof klasse.passwortFehler !== "function") {
  console.log("  FAIL  audioText/passwortFehler fehlen (umbenannt?) — nicht pruefbar");
  process.exit(1);
}
/// Vergleich fuer Strukturen: `check` vergleicht mit `===` und taugt nur
/// fuer Skalare. Hier zaehlt die Form, und die Schluesselreihenfolge soll
/// nicht mitgemessen werden (sie ist kein Bestandteil der Zusage).
function tief(x) {
  if (Array.isArray(x)) return "[" + x.map(tief).join(",") + "]";
  if (x && typeof x === "object") {
    return "{" + Object.keys(x).sort().map((k) => JSON.stringify(k) + ":" + tief(x[k])).join(",") + "}";
  }
  return JSON.stringify(x);
}
function checkTief(name, ist, soll) {
  if (tief(ist) === tief(soll)) {
    pass += 1;
    console.log(`  ok    ${name}`);
  } else {
    fail += 1;
    console.log(`  FAIL  ${name} -- erwartet ${tief(soll)}, bekam ${tief(ist)}`);
  }
}
const t = klasse.audioText;
const p = klasse.passwortFehler;

// --- Audio: der Zustand, nicht die Zahl ---------------------------------
const an = { mikrofon_an: true, lautsprecher_an: false,
             lautstaerke_mikrofon: 65, lautstaerke_lautsprecher: 80 };
check("eingeschaltet nennt Lautstärke", t(an, "mikrofon"), "an · 65 %");
// Der Punkt: im Aus bleibt die EINGESTELLTE Lautstärke sichtbar. „aus, 0 %"
// wäre gelogen (der Regler steht auf 80), ein blosses „aus" verschwiege, was
// beim Einschalten kommt.
check("aus zeigt die eingestellte Lautstärke", t(an, "lautsprecher"),
      "aus · 80 % gilt beim Einschalten");
check("lautstaerke 0 ist eine Zahl, kein Fehlen",
      t({ lautsprecher_an: false, lautstaerke_lautsprecher: 0 }, "lautsprecher"),
      "aus · 0 % gilt beim Einschalten");
check("nicht messbar wird gesagt", t({ lautsprecher_an: true,
      lautstaerke_lautsprecher: null }, "lautsprecher"), "an · nicht messbar");
check("nicht messbar im Aus: nur aus", t({ lautsprecher_an: false,
      lautstaerke_lautsprecher: null }, "lautsprecher"), "aus");
check("kein Zustand: nicht lesbar", t(null, "mikrofon"), "nicht lesbar");
// Wahrheitswerte, die als 0/1 ankommen (JSON aus anderen Quellen).
check("getippter Wahrheitswert zählt", t({ mikrofon_an: 0, lautstaerke_mikrofon: 50 },
      "mikrofon"), "aus · 50 % gilt beim Einschalten");

// --- Kennwort: die billige Vorprüfung -----------------------------------
check("alles richtig: keine Beanstandung", p("alt-passwort", "neues-pw-1", "neues-pw-1"), null);
check("ohne altes Kennwort", p("", "neues-pw-1", "neues-pw-1"),
      "Bitte das bisherige Passwort eingeben.");
check("zu kurz", p("alt-passwort", "kurz", "kurz"),
      "Das neue Passwort braucht mindestens 8 Zeichen.");
check("nicht gleich", p("alt-passwort", "neues-pw-1", "neues-pw-2"),
      "Die beiden neuen Eingaben sind nicht gleich.");
// Genau acht Zeichen sind genug — die Grenze ist 8, nicht 9.
check("acht Zeichen genügen", p("alt-passwort", "12345678", "12345678"), null);

// --- Kostenpause: der Schalter, gelesen wie geschrieben ----------------
const kp = klasse.kostenpauseText;
check("an nennt das Fenster",
      kp({ aktiv: true, von: "01:45", bis: "11:00" }), "an (01:45–11:00)");
check("aus ist aus", kp({ aktiv: false, von: "01:45", bis: "11:00" }), "aus");
// Ein Hinweis heisst: die Ablage war kaputt, es gilt die Vorgabe. Das muss
// dastehen, sonst sieht "an" wie eine gueltige Einstellung aus.
check("Hinweis wird genannt",
      kp({ aktiv: true, von: "01:45", bis: "11:00", hinweise: ["tage: unbrauchbar — Vorgabe gilt"] }),
      "an (01:45–11:00) · tage: unbrauchbar — Vorgabe gilt");
check("ohne Stand nicht lesbar", kp(null), "nicht lesbar");
check("fehlende Zeiten: Vorgabe im Text",
      kp({ aktiv: true }), "an (01:45–11:00)");

// --- Zeittabelle: Stundenraster und Fensterliste -----------------------
// Die Umrechnung ist die Zusage: das Raster zeigt, was die Fensterliste
// bedeutet, und das Gespeicherte muss dieselbe Auswahl ergeben. Ein Test, der
// nur die Anwesenheit von `filler_fenster` prüft, sagte dazu nichts.
const VORGABE = [[5, 11, { COFFEE: 1, JOINT: 0.5 }],
                 [11, 18, { MUSIC: 0.25, COFFEE: 0.15 }],
                 [18, 24, { JOINT: 1, BONG: 1 }],
                 [0, 5, {}]];
const stundenVon = (f) => klasse.stundenAusFenster(f);
const s0 = stundenVon(VORGABE);
checkTief("Fensterung: Stunde 5 ist Kaffee", s0[5], { COFFEE: 1, JOINT: 0.5 });
checkTief("Fensterung: Stunde 4 ist Ruhe", s0[4], {});
checkTief("Fensterung: Stunde 11 gehoert dem zweiten Fenster", s0[11],
      { MUSIC: 0.25, COFFEE: 0.15 });
checkTief("Fensterung: Stunde 23 ist Joint und Bong", s0[23], { JOINT: 1, BONG: 1 });
check("Fensterung: 24 Stunden", s0.length, 24);

// Zurueck: gleiche Nachbarstunden werden zusammengefasst, leere fallen weg.
checkTief("Rueckweg fasst Nachbarstunden zusammen",
      klasse.fensterAusStunden(s0),
      [[5, 11, { COFFEE: 1, JOINT: 0.5 }],
       [11, 18, { COFFEE: 0.15, MUSIC: 0.25 }],
       [18, 24, { JOINT: 1, BONG: 1 }]]);
checkTief("Rueckweg: leere Stunden werden nicht gespeichert",
      klasse.fensterAusStunden(stundenVon([[0, 5, {}]])), []);
// Rundlauf: was aus dem Raster kommt, ergibt dasselbe Raster.
checkTief("Rundlauf Raster -> Fenster -> Raster",
      stundenVon(klasse.fensterAusStunden(s0)), s0);

// Text: was in den Feldern steht.
const texte = klasse.stundenText(s0);
check("Text: Stunde 5 ist lesbar", texte[5], "COFFEE 1, JOINT 0.5");
check("Text: leere Stunde ist leer", texte[2], "");

// Text zurueck: Komma trennt, ohne Zahl gilt 1.
const gelesen = klasse.textStunden(texte);
checkTief("Text -> Raster ergibt dieselbe Auswahl", gelesen.stunden, s0);
checkTief("Text: ohne Fehler", gelesen.fehler, []);
checkTief("Text: ohne bekannte Liste wird jeder Name genommen",
      klasse.textStunden(["COFFEE 1"]).stunden[0], { COFFEE: 1 });
check("Text: Tippfehler wird abgewiesen",
      klasse.textStunden(["KAFFEE 1"], ["COFFEE"]).fehler.length, 1);
check("Text: Tippfehler nennt die Stunde",
      klasse.textStunden(["", "KAFFEE 1"], ["COFFEE"]).fehler[0].stunde, 1);
check("Text: Gewicht 0 wird abgewiesen",
      klasse.textStunden(["COFFEE 0"]).fehler.length, 1);
// Das Komma ist der Trenner zwischen zwei Ausdruecken, nicht das
// Dezimalzeichen. "COFFEE 0,5" wird deshalb abgewiesen (Gewicht 0), nicht
// still als "COFFEE 0" gelesen — still waere schlimmer als abgelehnt.
check("Text: Komma ist Trenner, kein Dezimalzeichen",
      klasse.textStunden(["COFFEE 0,5"]).fehler.length > 0, true);
checkTief("Text: '=' als Trenner", klasse.textStunden(["COFFEE = 2"]).stunden[0],
      { COFFEE: 2 });
checkTief("Text: Zeile 7 steht in Stunde 7 (nicht verschoben)",
      klasse.textStunden(["", "", "", "", "", "", "", "JOINT 1"]).stunden[7],
      { JOINT: 1 });

console.log(`\nErgebnis: ${pass} ok, ${fail} fehlgeschlagen`);
process.exit(fail ? 1 : 0);
