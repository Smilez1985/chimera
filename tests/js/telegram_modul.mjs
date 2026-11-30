// Prüft, dass das Telegram-Modul einen Fehler des Gateways als Fehler erkennt.
//
// Befund smilez (25.11.2026): *„ich trage den token richtig ein, es passiert
// nix … kommt nur @?"*. Ursache: `api()` in `rahmen.html` wirft bei einem
// HTTP-Fehler nicht, sondern gibt `{status, ...rumpf}` zurück. Das Modul las
// `r.bot` und meldete „Angenommen: @?" — auch bei 400 („Telegram nimmt diesen
// Token nicht an"). Der `catch`-Zweig konnte nie greifen.
//
// Geprüft wird die reine Auswertung (`fehlerText`) an der ECHTEN Datei.
//
// Aufruf: node tests/js/telegram_modul.mjs   (rc 0 = alles gut)

import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const hier = path.dirname(fileURLToPath(import.meta.url));
const quelle = process.env.CHIMERA_TELEGRAM_JS
  // Seit 27.11.2026 liegt der Telegram-Abschnitt im Reiter
  // "Schluesselverwaltung" (schluessel/schluessel.js) -- dieselbe Klasse,
  // andere Datei.
  || path.resolve(hier, "../../rust/crates/gateway/web/module/schluessel/schluessel.js");

let klasse = null;
globalThis.HTMLElement = class { attachShadow() { return {}; } };
globalThis.customElements = {
  define: (name, k) => { if (name === "chimera-telegram") klasse = k; },
  get: () => undefined,
};
globalThis.window = globalThis;
globalThis.document = {};

new Function(fs.readFileSync(quelle, "utf8"))();

let pass = 0;
let fail = 0;
function check(name, ist, soll) {
  if (ist === soll) {
    pass += 1;
    console.log(`  ok    ${name}`);
  } else {
    fail += 1;
    console.log(`  FAIL  ${name} -- erwartet ${JSON.stringify(soll)}, bekam ${JSON.stringify(ist)}`);
  }
}

if (!klasse || typeof klasse.prototype.fehlerText !== "function") {
  console.log("  FAIL  fehlerText fehlt (umbenannt?) — nicht prüfbar");
  process.exit(1);
}
const f = (r) => klasse.prototype.fehlerText.call({}, r);

// --- Der Fall aus dem Befund: 400 mit Begründung -------------------------
check("abgelehnter Token nennt den Grund",
      f({ status: 400, ok: false, fehler: "Telegram nimmt diesen Token nicht an: Unauthorized" }),
      "Telegram nimmt diesen Token nicht an: Unauthorized");

check("fehlendes Recht nennt den Grund",
      f({ status: 403, ok: false, fehler: "kein Modul hat das Recht 'telegram-schreiben'" }),
      "kein Modul hat das Recht 'telegram-schreiben'");

// Ohne Rumpf muss der Status sprechen, nicht ein leeres Feld.
check("Status ohne Begründung wird genannt", f({ status: 401 }), "Gateway-Fehler 401");
check("ok=false ohne Text ist ein Fehler", f({ ok: false }), "Das Gateway hat abgelehnt.");
check("fehler-Feld allein genügt", f({ fehler: "kaputt" }), "kaputt");
check("gar keine Antwort ist ein Fehler", f(null), "Keine Antwort vom Gateway.");

// --- Der Erfolgsfall darf NICHT als Fehler gelten ------------------------
check("angenommener Token ist kein Fehler",
      f({ status: 200, ok: true, bot: { username: "chimera_bot" }, neustart_noetig: true }), "");
check("erlaubte Absender sind kein Fehler",
      f({ status: 200, ok: true, erlaubt: [42] }), "");

// --- Der POST muss einen RUMPF mitnehmen --------------------------------
// Befund smilez (25.11.2026): „kein JSON Objekt wird ausgegeben". `post()`
// reichte `{koerper: …}` an `api()` weiter, und `fetch` kennt nur `body` —
// der Rumpf ging verloren, das Gateway sah einen leeren POST.
const gesendet = [];
const proto = klasse.prototype;
const poster = {
  api: (pfad, opt) => { gesendet.push({ pfad, opt }); return Promise.resolve({ ok: true }); },
};
await proto.post.call(poster, "/api/telegram/token", { token: "1:abc" });
check("POST schickt einen body", typeof gesendet[0].opt.body, "string");
check("body ist das JSON des Rumpfs",
      gesendet[0].opt.body, JSON.stringify({ token: "1:abc" }));
check("kein wirkungsloses koerper-Feld", "koerper" in gesendet[0].opt, false);
check("Methode ist POST", gesendet[0].opt.method, "POST");

console.log(`\n  ${pass} ok, ${fail} FAIL`);
process.exit(fail === 0 ? 0 : 1);

