//! Die Web-Oberflaeche als Plattform aus Modulen (DESIGN Regel 5m).
//!
//! Das Gateway bedient sie selbst. Der Rahmen (Anmeldung, Menue, Router) kennt
//! kein einzelnes Modul: Er liest `module/*/manifest.json` (eingebaut im
//! Binary, dazu Dateien unter `CHIMERA_WEB_MODULE`) und bietet jedes gueltige
//! Modul im Menue an. Ein kaputtes Manifest verwirft nur dieses Modul und
//! wird gemeldet.
//!
//! Ohne Passwort startet die Oberflaeche nicht (Regel 5j).
//!
//! Alles Entscheidende steckt in `behandle()`: reine Funktion von Anfrage zu
//! Antwort, ohne Netz. Die Tests rufen sie direkt; ein Test geht zusaetzlich
//! durch einen echten Server.

use crate::sitzung;
use gemein::protokoll::{melden, Stufe};
use ring::{pbkdf2, rand::{SecureRandom, SystemRandom}};
use serde_json::{json, Value};
use std::collections::{BTreeMap, VecDeque};
use std::io::Read;
use std::num::NonZeroU32;
use std::path::{Path, PathBuf};
use std::sync::{Arc, Condvar, Mutex};
use std::time::{Duration, Instant};

pub const PORT_VORGABE: u16 = 8080;
pub const ITERATIONEN: u32 = 100_000;
const KOPF: &str = "pbkdf2-sha256";
/// Wie lange eine Anmeldung gilt.
const SITZUNG_DAUER: Duration = Duration::from_secs(12 * 3600);
/// Fehlversuche je Fenster, danach 429.
const MAX_FEHLVERSUCHE: usize = 5;
const FENSTER: Duration = Duration::from_secs(60);
const MAX_BODY: u64 = 64 * 1024;
/// Long-Poll: so lange wartet eine Anfrage hoechstens auf Ereignisse.
const POLL: Duration = Duration::from_secs(20);
const RING: usize = 500;

// --- eingebaute Module ----------------------------------------------------

struct Eingebaut {
    name: &'static str,
    manifest: &'static str,
    dateien: &'static [(&'static str, &'static str, &'static str)], // (datei, typ, inhalt)
}

const EINGEBAUT: &[Eingebaut] = &[
    Eingebaut {
        name: "chat",
        manifest: include_str!("../web/module/chat/manifest.json"),
        dateien: &[("chat.js", "text/javascript; charset=utf-8", include_str!("../web/module/chat/chat.js"))],
    },
    Eingebaut {
        name: "anzeige",
        manifest: include_str!("../web/module/anzeige/manifest.json"),
        dateien: &[("anzeige.js", "text/javascript; charset=utf-8", include_str!("../web/module/anzeige/anzeige.js"))],
    },
    Eingebaut {
        name: "status",
        manifest: include_str!("../web/module/status/manifest.json"),
        dateien: &[("status.js", "text/javascript; charset=utf-8", include_str!("../web/module/status/status.js"))],
    },
    Eingebaut {
        name: "anbieter",
        manifest: include_str!("../web/module/anbieter/manifest.json"),
        dateien: &[("anbieter.js", "text/javascript; charset=utf-8", include_str!("../web/module/anbieter/anbieter.js"))],
    },
    Eingebaut {
        name: "ollama",
        manifest: include_str!("../web/module/ollama/manifest.json"),
        dateien: &[("ollama.js", "text/javascript; charset=utf-8", include_str!("../web/module/ollama/ollama.js"))],
    },
    Eingebaut {
        name: "freigaben",
        manifest: include_str!("../web/module/freigaben/manifest.json"),
        dateien: &[("freigaben.js", "text/javascript; charset=utf-8", include_str!("../web/module/freigaben/freigaben.js"))],
    },
    Eingebaut {
        name: "wahl",
        manifest: include_str!("../web/module/wahl/manifest.json"),
        dateien: &[("wahl.js", "text/javascript; charset=utf-8", include_str!("../web/module/wahl/wahl.js"))],
    },
    // Telegram, Fernzugriff und GitHub in EINEM Reiter (smilez, 27.11.2026):
    // drei Orte fuer dieselbe Handlung waren drei Orte zum Nachsehen. Die
    // Abschnitte bleiben einzeln berechtigt (telegram-*, ssh-*, github-*).
    Eingebaut {
        name: "schluessel",
        manifest: include_str!("../web/module/schluessel/manifest.json"),
        dateien: &[("schluessel.js", "text/javascript; charset=utf-8",
                    include_str!("../web/module/schluessel/schluessel.js"))],
    },
    Eingebaut {
        name: "konten",
        manifest: include_str!("../web/module/konten/manifest.json"),
        dateien: &[("konten.js", "text/javascript; charset=utf-8", include_str!("../web/module/konten/konten.js"))],
    },
    Eingebaut {
        name: "netz",
        manifest: include_str!("../web/module/netz/manifest.json"),
        dateien: &[("netz.js", "text/javascript; charset=utf-8", include_str!("../web/module/netz/netz.js"))],
    },
    // Letzter Reiter vor „Abmelden" (Auftrag smilez, 15.11.2026: „ganz rechts,
    // als vorletztes, vor ausloggen, mit einem Zahnrad als Symbol").
    Eingebaut {
        name: "einstellungen",
        manifest: include_str!("../web/module/einstellungen/manifest.json"),
        dateien: &[("einstellungen.js", "text/javascript; charset=utf-8", include_str!("../web/module/einstellungen/einstellungen.js"))],
    },
];



const RAHMEN_HTML: &str = include_str!("../web/rahmen.html");

// --- Passwort -------------------------------------------------------------

fn hex(b: &[u8]) -> String {
    b.iter().map(|x| format!("{x:02x}")).collect()
}

fn unhex(s: &str) -> Option<Vec<u8>> {
    if s.len() % 2 != 0 || !s.is_ascii() {
        return None;
    }
    (0..s.len()).step_by(2).map(|i| u8::from_str_radix(&s[i..i + 2], 16).ok()).collect()
}

/// Aus einem Passwort die Zeile fuer die `.env`: `pbkdf2-sha256$ITER$SALZ$HASH`.
pub fn hash_erzeugen(passwort: &str) -> Result<String, String> {
    let mut salz = [0u8; 16];
    SystemRandom::new().fill(&mut salz).map_err(|_| "kein Zufall verfuegbar")?;
    let mut h = [0u8; 32];
    pbkdf2::derive(
        pbkdf2::PBKDF2_HMAC_SHA256,
        NonZeroU32::new(ITERATIONEN).unwrap(),
        &salz,
        passwort.as_bytes(),
        &mut h,
    );
    Ok(format!("{KOPF}${ITERATIONEN}${}${}", hex(&salz), hex(&h)))
}

/// Stimmt das Passwort mit der Zeile? Vergleich zeitkonstant (ring).
pub fn hash_pruefen(zeile: &str, passwort: &str) -> bool {
    let t: Vec<&str> = zeile.trim().split('$').collect();
    if t.len() != 4 || t[0] != KOPF {
        return false;
    }
    let (Some(n), Some(salz), Some(h)) = (
        t[1].parse::<u32>().ok().and_then(NonZeroU32::new),
        unhex(t[2]),
        unhex(t[3]),
    ) else {
        return false;
    };
    pbkdf2::verify(pbkdf2::PBKDF2_HMAC_SHA256, n, &salz, passwort.as_bytes(), &h).is_ok()
}

/// Ist die Zeile ueberhaupt ein Hash dieser Form? (Fuer die Konfigpruefung.)
pub fn hash_gueltig(zeile: &str) -> bool {
    let t: Vec<&str> = zeile.trim().split('$').collect();
    t.len() == 4
        && t[0] == KOPF
        && t[1].parse::<u32>().map(|n| n > 0).unwrap_or(false)
        && unhex(t[2]).map(|s| s.len() >= 8).unwrap_or(false)
        && unhex(t[3]).map(|s| s.len() == 32).unwrap_or(false)
}

// --- Module ---------------------------------------------------------------

#[derive(Debug, Clone, PartialEq)]
pub struct Modul {
    pub name: String,
    pub titel: Value,
    pub symbol: String,
    pub reihenfolge: i64,
    pub einstieg: String,
    pub element: String,
    pub rechte: Vec<String>,
    pub eingebaut: bool,
}

/// Die Rechte, die ein Modul im Manifest verlangen darf (DESIGN 5v). **Hier
/// eintragen**, wenn das Gateway ein neues Recht kennt. Ein Recht, das nicht in
/// dieser Liste steht, verwirft das Modul -- sonst wuerde ein Tippfehler im
/// Manifest still ein wirkungsloses Recht verlangen.
pub const RECHTE: &[&str] = &["chat", "status", "anbieter-lesen", "anbieter-schreiben", "wahl-lesen", "wahl-schreiben", "freigaben-lesen", "freigaben-schreiben", "ssh-lesen", "ssh-schreiben", "telegram-lesen", "telegram-schreiben",
    "github-lesen", "github-schreiben", "netz-lesen", "netz-schreiben", "anzeige-lesen", "anzeige-schreiben", "einstellungen-lesen", "einstellungen-schreiben"];

fn name_ok(s: &str) -> bool {
    !s.is_empty() && s.len() <= 32 && s.bytes().all(|b| b.is_ascii_lowercase() || b.is_ascii_digit() || b == b'-')
}

fn datei_ok(s: &str) -> bool {
    !s.is_empty()
        && s.len() <= 64
        && s != "."
        && !s.contains("..")
        && s.bytes().all(|b| b.is_ascii_alphanumeric() || b == b'.' || b == b'_' || b == b'-')
}

/// Ein Manifest pruefen. Fehler nennt den Grund (wird gemeldet, nicht verschluckt).
pub fn manifest_lesen(verzeichnis: &str, text: &str, eingebaut: bool) -> Result<Modul, String> {
    let v: Value = serde_json::from_str(text).map_err(|e| format!("kein JSON: {e}"))?;
    let name = v["name"].as_str().ok_or("name fehlt")?;
    if !name_ok(name) {
        return Err(format!("name '{name}' unzulaessig (a-z, 0-9, -)"));
    }
    if name != verzeichnis {
        return Err(format!("name '{name}' passt nicht zum Verzeichnis '{verzeichnis}'"));
    }
    let titel = match &v["titel"] {
        Value::String(_) | Value::Object(_) => v["titel"].clone(),
        _ => return Err("titel fehlt (Text oder je Sprache)".into()),
    };
    let einstieg = v["einstieg"].as_str().ok_or("einstieg fehlt")?;
    if !datei_ok(einstieg) {
        return Err(format!("einstieg '{einstieg}' unzulaessig"));
    }
    let element = v["element"].as_str().ok_or("element fehlt (Name des Web Components)")?;
    if !element.contains('-') || !element.bytes().all(|b| b.is_ascii_lowercase() || b.is_ascii_digit() || b == b'-') {
        return Err(format!("element '{element}' ist kein gueltiger Elementname"));
    }
    let rechte = v["rechte"]
        .as_array()
        .ok_or("rechte fehlt (Liste, darf leer sein)")?
        .iter()
        .map(|r| r.as_str().map(str::to_string).ok_or("rechte: nur Texte"))
        .collect::<Result<Vec<_>, _>>()?;
    if let Some(r) = rechte.iter().find(|r| !RECHTE.contains(&r.as_str())) {
        return Err(format!("unbekanntes Recht '{r}' (bekannt: {})", RECHTE.join(", ")));
    }
    Ok(Modul {
        name: name.to_string(),
        titel,
        symbol: v["symbol"].as_str().unwrap_or("").to_string(),
        reihenfolge: v["reihenfolge"].as_i64().unwrap_or(100),
        einstieg: einstieg.to_string(),
        element: element.to_string(),
        rechte,
        eingebaut,
    })
}

/// Alle gueltigen Module: eingebaute, dann Dateien aus `dir`. Gleicher Name:
/// das eingebaute gewinnt (ein nachgelegtes darf es nicht ersetzen). Ergebnis
/// sortiert nach Reihenfolge, dann Name; zweiter Teil sind die Meldungen.
/// Die gemeinsame Gestaltung (SSOT) -- eingebettet als Rueckfall.
///
/// Der Installer legt `web/basis.css` nach `/opt/chimera/web/basis.css`;
/// dann gilt **die Datei** (Aenderung ohne Rust-Build, wie bei den Modulen).
/// Fehlt sie, greift die einkompilierte Fassung -- die Anmeldemaske darf nie
/// ungestylt dastehen.
const BASIS_EINGEBAUT: &str = include_str!("../web/basis.css");

fn basis_css(dir: Option<&Path>) -> String {
    if let Some(d) = dir {
        if let Some(eltern) = d.parent() {
            if let Ok(t) = std::fs::read_to_string(eltern.join("basis.css")) {
                if !t.trim().is_empty() {
                    return t;
                }
            }
        }
    }
    BASIS_EINGEBAUT.to_string()
}

/// Hat der Installer dieses Modul aus dem Repo gelegt?
///
/// Seit 09.12.2026 legt der Installer die Web-Module als **Dateien** ab
/// (`/opt/chimera/web/module/…`) statt sie ins Binary zu bauen (smilez:
/// *„dann muessen wir den Inhalt nicht jedes Mal im Installer einpflegen,
/// sondern nur im repo in den modules Ordner schieben"*). Damit das wirkt,
/// muss ein so gelegtes Modul das **eingebaute** ersetzen duerfen -- es kommt
/// vom Installer (root, aus dem Repo), nicht vom Agenten.
///
/// Die Unterscheidung kommt aus dem Manifest: nur was dort mit Pfad steht,
/// gilt als „vom Installer gelegt". Ein von Hand oder vom Agenten
/// nachgelegtes Modul steht dort nicht und ueberschreibt weiterhin nichts
/// (DESIGN 5v, Punkt 2 -- die Regel vom 04.12. bleibt).
fn vom_installer(name: &str, manifest: &Path) -> bool {
    let Ok(text) = std::fs::read_to_string(manifest) else { return false };
    let marker = format!("/web/module/{name}/");
    text.lines().any(|z| z.contains(&marker))
}

/// Wo das Manifest des Installers liegt (eine Wahrheit, uebersteuerbar fuer
/// Tests und fremde Wurzeln).
fn manifest_pfad() -> std::path::PathBuf {
    std::path::PathBuf::from(std::env::var("CHIMERA_MANIFEST")
        .unwrap_or_else(|_| "/opt/chimera/state/manifest.tsv".to_string()))
}

pub fn module_erkennen(dir: Option<&Path>, freigaben: Option<&Path>) -> (Vec<Modul>, Vec<String>) {
    let mut ok: BTreeMap<String, Modul> = BTreeMap::new();
    let mut fehler = Vec::new();
    for e in EINGEBAUT {
        match manifest_lesen(e.name, e.manifest, true) {
            Ok(m) => {
                ok.insert(m.name.clone(), m);
            }
            Err(f) => fehler.push(format!("eingebautes Modul {}: {f}", e.name)),
        }
    }
    // Die Freigaben: fehlt die Ablage, ist nichts freigegeben -- dann wird
    // kein nachgelegtes Modul geladen (die sichere Seite).
    let (katalog, katalog_hinweis) = match freigaben {
        Some(p) => crate::modulfreigabe::lesen(p),
        None => (std::collections::BTreeMap::new(), None),
    };
    if let Some(h) = katalog_hinweis {
        fehler.push(h);
    }
    if let Some(d) = dir {
        if let Ok(rd) = std::fs::read_dir(d) {
            let mut namen: Vec<String> =
                rd.flatten().filter(|e| e.path().is_dir()).filter_map(|e| e.file_name().into_string().ok()).collect();
            namen.sort();
            for n in namen {
                let pfad = d.join(&n).join("manifest.json");
                match std::fs::read_to_string(&pfad) {
                    Err(e) => fehler.push(format!("Modul {n}: manifest.json nicht lesbar: {e}")),
                    Ok(t) => match manifest_lesen(&n, &t, false) {
                        Err(f) => fehler.push(format!("Modul {n}: {f}")),
                        Ok(m) if ok.contains_key(&m.name) => {
                            if vom_installer(&m.name, &manifest_pfad()) {
                                // Der Installer hat es aus dem Repo gelegt --
                                // es ist der **eingebaute** Stand, nur als
                                // Datei statt einkompiliert. Deshalb gilt es
                                // als eingebaut: sonst fielen seine Rechte
                                // weg und jedes Modul meldete "kein Modul hat
                                // das Recht ..." (am Pi gesehen, 09.12.2026).
                                // Das Flag kommt deshalb aus `manifest_lesen`
                                // mit `true`, nicht aus dem Datei-Weg.
                                let mut m = m;
                                m.eingebaut = true;
                                ok.insert(m.name.clone(), m);
                            } else {
                                fehler.push(format!("Modul {n}: Name schon vergeben, uebergangen"))
                            }
                        }
                        Ok(m) => {
                            // DESIGN 5v, Punkt 2: "Neu gefunden heisst
                            // nicht aktiv." Ein nachgelegtes Modul laeuft
                            // heute im selben Ursprung wie der Rahmen --
                            // bis der Sandkasten steht, ist die Freigabe
                            // die einzige Schwelle. Ohne gueltige Freigabe
                            // wird es NICHT geladen, und der Grund steht da.
                            let summe = match crate::modul_vorlage::pruefsumme(&d.join(&n)) {
                                Ok(x) => x,
                                Err(f) => {
                                    fehler.push(format!("Modul {n}: Pruefsumme nicht bildbar: {f}"));
                                    continue;
                                }
                            };
                            let frei = katalog.get(&m.name);
                            let befund = match frei {
                                None => Some(format!("Modul {n}: nicht freigegeben (wartet auf Freigabe)")),
                                Some(e) => {
                                    let mut e2 = std::collections::BTreeMap::new();
                                    e2.insert(m.name.clone(), e.clone());
                                    crate::modulfreigabe::pruefen(&e2, &m.name, &summe, &m.rechte).err()
                                }
                            };
                            match befund {
                                None => {
                                    ok.insert(m.name.clone(), m);
                                }
                                Some(grund) => fehler.push(grund),
                            }
                        }
                    },
                }
            }
        }
    }
    let mut v: Vec<Modul> = ok.into_values().collect();
    v.sort_by(|a, b| (a.reihenfolge, &a.name).cmp(&(b.reihenfolge, &b.name)));
    (v, fehler)
}

/// Der feste Name des Brueckendokuments. Er beginnt mit `_`, damit er nicht
/// mit einem Modul-Einstieg verwechselt wird, und `modul_datei` liefert ihn
/// **niemals** aus dem Modulordner -- sonst koennte ein Modul seine eigene
/// Bruecke faelschen und die Sperre waere wirkungslos.
pub const BRUECKE: &str = "_bruecke.html";

/// Das Dokument, das ein nachgelegtes Modul im `iframe` bekommt
/// (DESIGN 5v, Punkt 3).
///
/// Es wird **hier** erzeugt und nicht vom Modul geliefert. Es baut
/// `window.chimera` aus `postMessage`-Aufrufen an den Rahmen: `api` schickt
/// eine Anfrage und wartet auf die Antwort mit derselben Kennung. Der
/// Rahmen ruft die echte `api` mit dem Cookie der Seite -- das Modul sieht
/// weder Cookie noch `window.chimera` des Rahmens.
///
/// Die Kennungen sind Zufallszahlen aus Zeit und Zaehler: Vorhersagbare
/// Kennungen liessen sich von aussen beantworten.
fn bruecke_dokument(name: &str, code: &str, element: &str) -> String {
    let _n = name;
    let el = element.replace('"', "").replace('<', "");
    // Ein `</script` im Modulcode wuerde aus dem Inline-Block ausbrechen und
    // eigenen Code an die Spitze stellen. `</script` wird deshalb
    // entschaerft -- die Bedeutung im JavaScript bleibt gleich (`<\/` ist
    // ein Escape fuer den Schraegstrich), der HTML-Parser sieht kein Ende.
    let code = entschaerfe(code);
    format!(
        r#"<!doctype html>
<html lang="de"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data:; font-src data:; connect-src 'none'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'">
<style>html,body{{margin:0;padding:0;height:100%;font:14px/1.4 system-ui,sans-serif}}</style>
</head><body>
<script>
(function () {{
  var offen = {{}}, zaehler = 0;
  window.chimera = {{
    sprache: "de",
    api: function (pfad, koerper) {{
      return new Promise(function (ok, nein) {{
        var id = String(Date.now()) + "-" + (++zaehler) + "-" + Math.random().toString(36).slice(2);
        offen[id] = {{ ok: ok, nein: nein }};
        parent.postMessage({{ art: "api", id: id, pfad: pfad, koerper: koerper || null }}, "*");
      }});
    }}
  }};
  addEventListener("message", function (ev) {{
    // Nur der Rahmen. Ein opaker Ursprung hat origin "null", er taugt
    // nicht als Kennzeichen -- die Quelle ist das einzige Merkmal.
    if (ev.source !== parent) return;
    var d = ev.data || {{}};
    if (d.art === "antwort" && Object.prototype.hasOwnProperty.call(offen, d.id)) {{
      var w = offen[d.id];
      delete offen[d.id];
      if (d.ok) w.ok(d.wert); else w.nein(new Error(d.grund || "abgelehnt"));
    }} else if (d.art === "sprache" && typeof d.sprache === "string") {{
      window.chimera.sprache = d.sprache;
    }}
  }});
}})();
</script>
<script>{code}</script>
<script>
(function () {{
  try {{
    var knoten = document.createElement("{el}");
    document.body.appendChild(knoten);
  }} catch (e) {{
    document.body.textContent = "Modul nicht darstellbar";
  }}
}})();
</script>
</body></html>"#,
        code = code, el = el
    )
}

/// `</script` entschaerfen: `</script` darf im HTML nicht vorkommen, sonst
/// endet der Inline-Block vorzeitig. Als JavaScript bleibt `<\/script`
/// dasselbe Zeichen -- nur der HTML-Parser sieht kein Tag mehr.
fn entschaerfe(code: &str) -> String {
    code.replace("</script", "<\\/script")
}

/// Hoechstens so viel Koerper geht an einen Modul-Dienst. Ein Modul ist
/// kein zweiter Agent; grosse Uebertragungen gehoeren an eigene Endpunkte.
const MODUL_BODY_MAX: usize = 64 * 1024;
/// Frist fuer einen Modul-Dienst. Kuerzer als die 10 s der Sitzung: ein
/// Modul, das haengt, darf keinen Aufruf minutenlang blockieren.
const MODUL_FRIST: std::time::Duration = std::time::Duration::from_secs(5);

/// Eine Anfrage an den Dienst eines Moduls (DESIGN 5v, Punkt 4).
///
/// Der Pfad ist eine **Konvention** (`<dir>/<name>.sock`), kein Feld aus dem
/// Manifest: Ein Modul darf sein Ziel nicht selbst waehlen -- der
/// Sitzungs-Socket des Agenten liegt im selben Dateisystem.
/// `/api/<modul>/<op>` an den Dienst eines nachgelegten Moduls.
///
/// Geprueft wird in dieser Reihenfolge: bekannter und **freigegebener**
/// Name (sonst 404 -- kein Unterschied zwischen „gibt es nicht" und „nicht
/// freigegeben", damit die Antwort nichts verraet), dann ein
/// Socket-Verzeichnis, dann der Socket selbst. Ohne Dienst ist das kein
/// Fehler des Gateways, sondern eine Auskunft mit Grund (503).
fn modul_dienst_api(z: &Zustand, pfad: &str, a: &Anfrage) -> Antwort {
    let rest = &pfad["/api/".len()..];
    let Some((name, op)) = rest.split_once('/') else {
        return fehler(404, "nicht gefunden");
    };
    if !name_ok(name) || !datei_ok(op) {
        return fehler(404, "nicht gefunden");
    }
    let (liste, _) = module_erkennen(z.modul_dir.as_deref(), z.modul_freigaben.as_deref());
    if !liste.iter().any(|m| m.name == name && !m.eingebaut) {
        return fehler(404, "nicht gefunden");
    }
    let Some(dir) = z.modul_sockets.as_deref() else {
        return fehler(503, &format!("Modul {name}: kein Socket-Verzeichnis eingerichtet"));
    };
    let sock = dir.join(name).join(format!("{name}.sock"));
    if !sock.exists() {
        return fehler(503, &format!("Modul {name} hat keinen Dienst"));
    }
    if a.body.len() > MODUL_BODY_MAX {
        return fehler(413, &format!("Koerper zu gross ({} Byte, Grenze {MODUL_BODY_MAX})", a.body.len()));
    }
    let mut anfrage = serde_json::json!({
        "op": op, "methode": a.methode, "query": a.query,
    });
    if !a.body.is_empty() {
        match serde_json::from_slice::<serde_json::Value>(a.body) {
            Ok(v) => anfrage["body"] = v,
            Err(e) => return fehler(400, &format!("Koerper ist kein JSON ({e})")),
        }
    }
    match modul_anfragen(&sock, &anfrage) {
        Ok(v) => json_antwort(200, serde_json::json!({"ok": true, "antwort": v})),
        Err(grund) => fehler(502, &format!("Dienst von {name}: {grund}")),
    }
}

fn modul_anfragen(sock: &Path, anfrage: &serde_json::Value) -> Result<serde_json::Value, String> {
    use std::io::{BufRead, BufReader, Write};
    let mut s = std::os::unix::net::UnixStream::connect(sock)
        .map_err(|e| format!("{}: {e}", sock.display()))?;
    s.set_read_timeout(Some(MODUL_FRIST)).map_err(|e| e.to_string())?;
    s.set_write_timeout(Some(MODUL_FRIST)).map_err(|e| e.to_string())?;
    let mut zeile = anfrage.to_string();
    zeile.push('\n');
    s.write_all(zeile.as_bytes()).map_err(|e| e.to_string())?;
    let mut leser = BufReader::new(s);
    let mut antwort = String::new();
    leser.read_line(&mut antwort).map_err(|e| e.to_string())?;
    if antwort.trim().is_empty() {
        return Err("der Dienst hat nicht geantwortet".into());
    }
    let v: serde_json::Value = serde_json::from_str(antwort.trim())
        .map_err(|e| format!("Antwort des Dienstes ist kein JSON ({e})"))?;
    if v["ok"] != true {
        return Err(v["fehler"].as_str().unwrap_or("abgelehnt").to_string());
    }
    Ok(v)
}

fn modul_datei(dir: Option<&Path>, name: &str, datei: &str) -> Option<(String, Vec<u8>)> {
    if !name_ok(name) || !datei_ok(datei) {
        return None;
    }
    // **Der Ordner zuerst**, aber nur fuer Module, die der Installer gelegt
    // hat (Befund 09.12.2026, gemessen am Pi: die Datei im Ordner war 20405
    // Byte, ausgeliefert wurden 20383 -- die einkompilierte Fassung). Ohne
    // diesen Zweig waere die Kopie des Installers wirkungslos: `EINGEBAUT`
    // haette immer Vorrang, und eine Textaenderung braeuchte weiter einen
    // Rust-Build. Dieselbe Regel wie in `module_erkennen`.
    if let Some(d) = dir {
        if vom_installer(name, &manifest_pfad()) {
            if let Some(x) = datei_von_platte(&d.join(name).join(datei)) {
                return Some(x);
            }
        }
    }
    if let Some(e) = EINGEBAUT.iter().find(|e| e.name == name) {
        return e
            .dateien
            .iter()
            .find(|(d, _, _)| *d == datei)
            .map(|(_, t, i)| (t.to_string(), i.as_bytes().to_vec()));
    }
    datei_von_platte(&dir?.join(name).join(datei))
}

/// Eine Datei aus dem Modulordner lesen -- mit Typ nach Endung.
///
/// Unbekannte Endungen werden **nicht** ausgeliefert (eine `.rs`-Datei im
/// Modulordner ist kein Web-Inhalt).
fn datei_von_platte(p: &Path) -> Option<(String, Vec<u8>)> {
    let typ = match p.extension().and_then(|e| e.to_str()) {
        Some("js") => "text/javascript; charset=utf-8",
        Some("css") => "text/css; charset=utf-8",
        Some("json") => "application/json",
        Some("svg") => "image/svg+xml",
        Some("png") => "image/png",
        _ => return None,
    };
    std::fs::read(p).ok().map(|b| (typ.to_string(), b))
}

// --- Zustand --------------------------------------------------------------

/// Puffer der Ereignisse der Hauptsitzung fuer die Seite (Long-Poll).
pub struct Strom {
    inner: Mutex<VecDeque<sitzung::Ereignis>>,
    cv: Condvar,
}

impl Strom {
    pub fn neu() -> Arc<Strom> {
        Arc::new(Strom { inner: Mutex::new(VecDeque::new()), cv: Condvar::new() })
    }
    pub fn ein(&self, e: sitzung::Ereignis) {
        let mut q = self.inner.lock().unwrap();
        q.push_back(e);
        while q.len() > RING {
            q.pop_front();
        }
        self.cv.notify_all();
    }
    /// Ereignisse mit Nummer > `seit`; wartet bis `frist`, wenn keine da sind.
    pub fn seit(&self, seit: u64, frist: Duration) -> Vec<sitzung::Ereignis> {
        let ende = Instant::now() + frist;
        let mut q = self.inner.lock().unwrap();
        loop {
            let r: Vec<_> = q.iter().filter(|e| e.nr > seit).cloned().collect();
            if !r.is_empty() {
                return r;
            }
            let rest = ende.saturating_duration_since(Instant::now());
            if rest.is_zero() {
                return r;
            }
            q = self.cv.wait_timeout(q, rest).unwrap().0;
        }
    }
}

pub struct Zustand {
    /// Der Passwort-Hash. **Leer heisst: noch kein Passwort** -- dann zeigt
    /// die Oberflaeche nur die Seite „Passwort anlegen" (Regel 5j, Fassung
    /// 14.11.), und nur mit dem Einmal-Code aus dem Protokoll.
    hash: Mutex<String>,
    pub modul_dir: Option<PathBuf>,
    /// Ablage der Modul-Freigaben (`config/module/freigaben.json`).
    /// ``None`` heisst: keine Freigabe-Ablage -- dann wird **kein**
    /// nachgelegtes Modul geladen (DESIGN 5v, Punkt 2). Die sichere Seite.
    pub modul_freigaben: Option<PathBuf>,
    /// Wo die Unix-Sockets der Modul-Dienste liegen
    /// (`<dir>/<modul>.sock`). ``None`` heisst: kein Modul-Dienst erreichbar
    /// (DESIGN 5v, Punkt 4) -- dann antwortet `/api/<modul>/…` mit Grund.
    pub modul_sockets: Option<PathBuf>,
    pub sitzung_socket: PathBuf,
    pub strom: Arc<Strom>,
    /// Nur Anfragen aus dem eigenen Netz bedienen (Vorgabe an, `CHIMERA_WEB_LAN_NUR=0` schaltet ab).
    pub nur_lan: bool,
    /// Zugriff auf die Anbieter und die Datenschicht (dieselbe Logik wie am Socket).
    pub stand: crate::dienst::Stand,
    angemeldet: Mutex<BTreeMap<String, Instant>>,
    fehlversuche: Mutex<VecDeque<Instant>>,
}

impl Zustand {
    pub fn neu(hash: String, modul_dir: Option<PathBuf>, sitzung_socket: PathBuf, strom: Arc<Strom>) -> Zustand {
        Zustand {
            hash: Mutex::new(hash),
            modul_dir,
            modul_freigaben: None,
            modul_sockets: None,
            sitzung_socket,
            strom,
            nur_lan: true,
            stand: crate::dienst::Stand::neu(),
            angemeldet: Mutex::new(BTreeMap::new()),
            fehlversuche: Mutex::new(VecDeque::new()),
        }
    }

    /// Ist noch kein Passwort gesetzt? Dann ist die Oberflaeche im
    /// Einrichtungsbetrieb (nur die Seite dafuer, sonst nichts).
    fn braucht_einrichtung(&self) -> bool {
        self.hash.lock().unwrap().is_empty()
    }

    fn hash_kopie(&self) -> String {
        self.hash.lock().unwrap().clone()
    }

    fn token_neu(&self) -> String {
        let mut b = [0u8; 32];
        SystemRandom::new().fill(&mut b).expect("Zufall");
        let t = hex(&b);
        let mut m = self.angemeldet.lock().unwrap();
        let jetzt = Instant::now();
        m.retain(|_, ende| *ende > jetzt);
        m.insert(t.clone(), jetzt + SITZUNG_DAUER);
        t
    }

    fn token_gueltig(&self, t: &str) -> bool {
        let m = self.angemeldet.lock().unwrap();
        m.get(t).map(|e| *e > Instant::now()).unwrap_or(false)
    }

    /// Darf ein weiterer Versuch stattfinden?
    fn versuch_frei(&self) -> bool {
        let mut q = self.fehlversuche.lock().unwrap();
        let jetzt = Instant::now();
        while q.front().map(|t| jetzt.duration_since(*t) > FENSTER).unwrap_or(false) {
            q.pop_front();
        }
        q.len() < MAX_FEHLVERSUCHE
    }
    fn fehlversuch(&self) {
        self.fehlversuche.lock().unwrap().push_back(Instant::now());
    }
}

// --- Anfrage und Antwort --------------------------------------------------

pub struct Anfrage<'a> {
    pub methode: &'a str,
    pub pfad: &'a str,
    pub query: &'a str,
    pub cookie: &'a str,
    /// Wert des Kopfes `X-Chimera` (Schutz gegen fremde Seiten, zusaetzlich zu SameSite).
    pub marke: &'a str,
    pub body: &'a [u8],
}

pub struct Antwort {
    pub status: u16,
    pub typ: String,
    pub body: Vec<u8>,
    pub cookie: Option<String>,
}

fn json_antwort(status: u16, v: Value) -> Antwort {
    Antwort { status, typ: "application/json".into(), body: v.to_string().into_bytes(), cookie: None }
}

/// Das Gateway in ~1,5 s neu starten (smilez, 25.11.2026: „nach Auswahl
/// speichern sollte der benötigte Gateway Neustart automatisch stattfinden,
/// geht ja fix … danach sollte die Seite neu laden").
///
/// Der Weg ist der einfachste, den systemd schon kennt: mit einem Code
/// **außer** 0 und außer 2 enden — die Unit hat `Restart=on-failure`, also
/// kommt der Dienst nach `RestartSec=5` von selbst wieder. Code 2 ist
/// ausdrücklich von der Wiederholung ausgenommen (Fehlkonfiguration), der
/// taugt hier nicht.
///
/// Die Verzögerung ist der Kern: erst muss die Antwort beim Browser sein,
/// sonst sieht der Nutzer statt „gespeichert" einen Verbindungsabbruch.
/// **Nicht in-process testbar — und das ist bewusst so benannt.**
///
/// Die Wirkung ist `std::process::exit(3)`; ein Test, der das in-process
/// ausloest, toetet den Test-Runner. Geprueft wird die Verzoegerung als Zahl
/// (Rationale: die Antwort muss beim Browser sein, bevor der Prozess geht)
/// und -- seit 21.12.2026 -- der Prozess-Tod selbst im **Subprozess-Test**
/// `rust/crates/gateway/tests/neustart_subprozess.rs`: das Gateway als
/// eigenes Programm starten, anmelden, `POST /api/status/neustart`, warten,
/// Exitcode 3 messen. Was danach kommt (systemd startet neu), belegt der
/// Test nicht -- systemd gibt es dort nicht.
fn neustart_anfordern(grund: &str) {
    melden(Stufe::Info, &format!("Gateway startet in 1,5 s neu ({grund})"));
    std::thread::spawn(move || {
        std::thread::sleep(Duration::from_millis(1500));
        std::process::exit(3);
    });
}
fn fehler(status: u16, text: &str) -> Antwort {
    json_antwort(status, json!({"ok": false, "fehler": text}))
}

fn cookie_wert<'a>(kopf: &'a str, name: &str) -> Option<&'a str> {
    kopf.split(';').filter_map(|p| p.trim().split_once('=')).find(|(k, _)| *k == name).map(|(_, v)| v)
}

fn query_wert(q: &str, name: &str) -> Option<String> {
    q.split('&').filter_map(|p| p.split_once('=')).find(|(k, _)| *k == name).map(|(_, v)| v.to_string())
}

const COOKIE: &str = "chimera_sitzung";


/// Sekunden seit der Epoche -- fuer die Restzeit einer Freigabe.
fn jetzt_s() -> u64 {
    std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).map(|d| d.as_secs()).unwrap_or(0)
}

/// Die ganze Entscheidung: Anfrage rein, Antwort raus.
pub fn behandle(z: &Zustand, a: &Anfrage) -> Antwort {
    let ist_post = a.methode == "POST";
    if a.methode != "GET" && !ist_post {
        return fehler(405, "Methode nicht erlaubt");
    }
    // Aenderungen nur mit Marke: eine fremde Seite kann sie nicht setzen.
    if ist_post && a.marke != "1" {
        return fehler(403, "Marke fehlt");
    }

    // Offen: nur die Huelle und die Anmeldung. Kein Inhalt, kein Modul.
    match (a.methode, a.pfad) {
        ("GET", "/") => {
            return Antwort {
                status: 200,
                typ: "text/html; charset=utf-8".into(),
                body: RAHMEN_HTML.as_bytes().to_vec(),
                cookie: None,
            }
        }
        ("GET", "/api/einrichtung") => {
            return json_antwort(200, json!({
                "ok": true,
                "noetig": z.braucht_einrichtung(),
            }))
        }
        ("POST", "/api/passwort-neu") => return passwort_neu(z, a),
        ("POST", "/api/login") => return login(z, a),
        // Das Modul **anzeige** muss die Maske laden koennen — sonst fehlt
        // das Gesicht, obwohl die Bild-Route offen ist (am 26.11. gefunden:
        // `/module/anzeige/anzeige.js` antwortete 401, der Einbau brach still
        // ab). Nur dieses eine Modul, nur Dateien, nur lesend.
        // Die gemeinsame Gestaltung: ohne Anmeldung, weil die Maske sie
        // braucht und Farben kein Geheimnis sind (smilez, 09.12.2026: eine
        // Quelle fuer alle Module).
        ("GET", "/basis.css") => return Antwort {
            status: 200,
            typ: "text/css; charset=utf-8".to_string(),
            body: basis_css(z.modul_dir.as_deref()).into_bytes(),
            cookie: None,
        },
        ("GET", p) if p.starts_with("/module/anzeige/") => {
            let rest = &p["/module/".len()..];
            return match rest.split_once('/') {
                Some((n, d)) => match modul_datei(z.modul_dir.as_deref(), n, d) {
                    Some((typ, body)) => Antwort { status: 200, typ, body, cookie: None },
                    None => fehler(404, "nicht gefunden"),
                },
                None => fehler(404, "nicht gefunden"),
            };
        }
        // Das **nackte Anzeigebild** auch vor dem Anmelden: die Maske zeigt
        // das Gesicht (smilez, 25.11.2026). Bewusst nur dieses eine und nur
        // lesend — es zeigt das Gesicht des Geraets, sonst nichts. Alles
        // andere (Module, Status, Einstellungen) bleibt hinter der Sitzung.
        ("GET", p) if p.starts_with("/api/anzeige/bild") => {
            return anzeige_api(z, a, &p["/api/anzeige/".len()..])
        }
        _ => {}
    }
    // Ohne Passwort gibt es keinen Inhalt -- auch nicht mit gueltigem Cookie
    // von vorher (nach einer Ruecksetzung ist alles zu).
    if z.braucht_einrichtung() {
        return fehler(409, "Noch kein Passwort gesetzt");
    }

    let angemeldet = cookie_wert(a.cookie, COOKIE).map(|t| z.token_gueltig(t)).unwrap_or(false);
    if !angemeldet {
        return fehler(401, "nicht angemeldet");
    }

    match (a.methode, a.pfad) {
        ("POST", "/api/logout") => {
            if let Some(t) = cookie_wert(a.cookie, COOKIE) {
                z.angemeldet.lock().unwrap().remove(t);
            }
            let mut r = json_antwort(200, json!({"ok": true}));
            r.cookie = Some(format!("{COOKIE}=; HttpOnly; SameSite=Strict; Path=/; Max-Age=0"));
            r
        }
        // Sitzungswächter: Die Oberfläche fragt das regelmäßig. Ohne diesen
        // Aufruf merkte ein Reiter, der nichts abfragt (Status, Einstellungen),
        // das Ablaufen der Sitzung erst beim nächsten Klick — smilez am
        // 15.11.: „ich muss manuell neu laden, um mich wieder anzumelden".
        // Die Antwort ist absichtlich leer: es geht nur um den Status 200/401.
        ("GET", "/api/sitzung") => {
            json_antwort(200, json!({"ok": true}))
        }
        ("GET", "/api/module") => {
            let (m, f) = module_erkennen(z.modul_dir.as_deref(), z.modul_freigaben.as_deref());
            for x in &f {
                melden(Stufe::Warnung, &format!("Web-Modul verworfen: {x}"));
            }
            json_antwort(
                200,
                json!({"ok": true, "version": gemein::version(), "module": m.iter().map(|m| json!({
                    "name": m.name, "titel": m.titel, "symbol": m.symbol,
                    "reihenfolge": m.reihenfolge, "einstieg": m.einstieg,
                    "element": m.element, "rechte": m.rechte,
                    // Der Rahmen braucht die Unterscheidung: eingebaute
                    // laufen im Rahmen, nachgelegte im Sandkasten
                    // (DESIGN 5v, Punkt 3).
                    "eingebaut": m.eingebaut,
                })).collect::<Vec<_>>(), "verworfen": f}),
            )
        }
        ("GET", p) if p.starts_with("/module/") => {
            let rest = &p["/module/".len()..];
            match rest.split_once('/') {
                // Das Brueckendokument fuer nachgelegte Module (DESIGN 5v,
                // Punkt 3). Es kommt aus **diesem** Code, nie aus dem
                // Modulordner -- und nur fuer Module, die freigegeben sind.
                Some((n, d)) if d == BRUECKE => {
                    let (liste, _) = module_erkennen(z.modul_dir.as_deref(),
                                                     z.modul_freigaben.as_deref());
                    match liste.iter().find(|m| m.name == n && !m.eingebaut) {
                        Some(m) => match modul_datei(z.modul_dir.as_deref(), &m.name, &m.einstieg) {
                            // Der Einstieg wird INLINE eingebettet: dann
                            // braucht die CSP keine Host-Quelle (bei einem
                            // opaken Ursprung ist 'self' wertlos), und das
                            // Modul kann kein weiteres Skript nachladen.
                            Some((_, body)) => Antwort {
                                status: 200,
                                typ: "text/html; charset=utf-8".into(),
                                body: bruecke_dokument(&m.name,
                                                       &String::from_utf8_lossy(&body),
                                                       &m.element).into_bytes(),
                                cookie: None,
                            },
                            None => fehler(404, "Einstieg nicht gefunden"),
                        },
                        None => fehler(404, "nicht gefunden"),
                    }
                }
                Some((n, d)) => match modul_datei(z.modul_dir.as_deref(), n, d) {
                    Some((typ, body)) => Antwort { status: 200, typ, body, cookie: None },
                    None => fehler(404, "nicht gefunden"),
                },
                None => fehler(404, "nicht gefunden"),
            }
        }
        (_, p) if p.starts_with("/api/chat/") => chat_api(z, a, &p["/api/chat/".len()..]),
        (_, p) if p.starts_with("/api/status/") => status_api(z, a, &p["/api/status/".len()..]),
        (_, p) if p.starts_with("/api/anbieter/") => anbieter_api(z, a, &p["/api/anbieter/".len()..]),
        (_, p) if p.starts_with("/api/wahl/") => wahl_api(z, a, &p["/api/wahl/".len()..]),
        (_, p) if p.starts_with("/api/freigaben/") => freigaben_api(z, a, &p["/api/freigaben/".len()..]),
        (_, p) if p.starts_with("/api/ssh/") => ssh_api(z, a, &p["/api/ssh/".len()..]),
        (_, p) if p.starts_with("/api/telegram/") => telegram_api(z, a, &p["/api/telegram/".len()..]),
        (_, p) if p.starts_with("/api/github/") => github_api(z, a, &p["/api/github/".len()..]),
        (_, p) if p.starts_with("/api/netz/") => netz_api(z, a, &p["/api/netz/".len()..]),
        (_, p) if p.starts_with("/api/anzeige/") => anzeige_api(z, a, &p["/api/anzeige/".len()..]),
        (_, p) if p.starts_with("/api/einstellungen/") => einstellungen_api(z, a, &p["/api/einstellungen/".len()..]),
        (_, p) if p.starts_with("/api/quota/") => quota_api(z, a, &p["/api/quota/".len()..]),
        ("GET", "/api/verbrauch") => verbrauch_api(z, a),
        // Zuletzt: der Dienst eines nachgelegten Moduls (DESIGN 5v, Punkt 4).
        // Bewusst am ENDE -- alle eingebauten Wege oben haben Vorrang, und
        // ein nachgelegtes Modul kann keinen eingebauten Namen tragen.
        (_, p) if p.starts_with("/api/") => modul_dienst_api(z, p, a),
        _ => fehler(404, "nicht gefunden"),
    }
}

/// `POST /api/passwort-neu`: das **erste** Passwort anlegen.
///
/// Nur solange keines gesetzt ist (danach 409 -- ein neues gibt es ueber
/// `web-passwort` auf dem Geraet), mindestens 8 Zeichen, zweimal gleich.
/// Geschrieben
/// wird nach `state/web/passwort-hash` (0600) -- das Gateway laeuft als
/// eigener Nutzer und darf die `.env` nicht anfassen (Regel 5l/5t). Die
/// `.env` gewinnt weiter, wenn der Installer dort einen Hash eintraegt.
fn passwort_neu(z: &Zustand, a: &Anfrage) -> Antwort {
    // Auch hier bremst die Fehlversuchsbremse.
    if !z.versuch_frei() {
        return fehler(429, "zu viele Fehlversuche, bitte eine Minute warten");
    }
    if !z.braucht_einrichtung() {
        return fehler(409, "Es ist schon ein Passwort gesetzt. Vergessen? Auf dem Geraet: sudo /opt/chimera/bin/web-passwort");
    }
    let v: Value = match serde_json::from_slice(a.body) {
        Ok(v) => v,
        Err(_) => return fehler(400, "kein JSON"),
    };
    let pw = v["passwort"].as_str().unwrap_or("");
    let pw2 = v["wiederholung"].as_str().unwrap_or("");
    if pw.chars().count() < 8 {
        return fehler(400, "Das Passwort braucht mindestens 8 Zeichen.");
    }
    if pw != pw2 {
        return fehler(400, "Die beiden Eingaben sind nicht gleich.");
    }
    let hash = match hash_erzeugen(pw) {
        Ok(h) => h,
        Err(e) => return fehler(500, &format!("Hash nicht erzeugt: {e}")),
    };
    if let Err(e) = hash_ablegen(&z.stand.daten, &hash) {
        return fehler(500, &format!("Passwort nicht abgelegt: {e}"));
    }
    // Erst pruefen, dann behaupten: der gespeicherte Wert muss der neue sein.
    if gespeicherter_hash(&z.stand.daten).as_deref() != Some(hash.as_str()) {
        return fehler(500, "Passwort nicht abgelegt (Eintrag stimmt nicht)");
    }
    *z.hash.lock().unwrap() = hash;
    melden(Stufe::Info, "Web: erstes Passwort angelegt (state/web/passwort-hash).");
    json_antwort(200, json!({"ok": true}))
}

fn login(z: &Zustand, a: &Anfrage) -> Antwort {
    if !z.versuch_frei() {
        return fehler(429, "zu viele Fehlversuche, bitte eine Minute warten");
    }
    let v: Value = match serde_json::from_slice(a.body) {
        Ok(v) => v,
        Err(_) => return fehler(400, "kein JSON"),
    };
    let pw = v["passwort"].as_str().unwrap_or("");
    if z.braucht_einrichtung() {
        return fehler(409, "Noch kein Passwort gesetzt");
    }
    if !pw.is_empty() && hash_pruefen(&z.hash_kopie(), pw) {
        let t = z.token_neu();
        let mut r = json_antwort(200, json!({"ok": true}));
        r.cookie = Some(format!(
            "{COOKIE}={t}; HttpOnly; SameSite=Strict; Path=/; Max-Age={}",
            SITZUNG_DAUER.as_secs()
        ));
        r
    } else {
        z.fehlversuch();
        melden(Stufe::Warnung, "Web: Anmeldung mit falschem Passwort.");
        fehler(401, "Passwort falsch")
    }
}

fn ereignis_json(e: &sitzung::Ereignis) -> Value {
    let mut o = json!({"nr": e.nr, "art": e.art, "tuer": e.tuer, "text": e.text, "ref": e.bezug});
    // Werkzeugaufrufe (21.12.2026): nur mitschicken, wenn es welche gab.
    if !e.schritte.is_null() {
        o["schritte"] = e.schritte.clone();
    }
    // Denktext nur mitschicken, wenn es einen gibt (Strom bleibt schlank).
    if !e.gedacht.is_empty() {
        o["gedacht"] = json!(e.gedacht);
    }
    o
}

/// Darf das Modul `name` das Recht `recht` ausueben? Nur, was sein Manifest nennt.
fn hat_recht(module: &[Modul], name: &str, recht: &str) -> bool {
    module.iter().any(|x| x.name == name && x.rechte.iter().any(|r| r == recht))
}

fn status_api(z: &Zustand, a: &Anfrage, was: &str) -> Antwort {
    let (m, _) = module_erkennen(z.modul_dir.as_deref(), z.modul_freigaben.as_deref());
    if !hat_recht(&m, "status", "status") {
        return fehler(403, "Modul status hat das Recht 'status' nicht");
    }
    match (a.methode, was) {
        ("GET", "messwerte") => json_antwort(200, crate::status::messen(&crate::status::Kontext { wurzel: Path::new("/"), mit_befehlen: true })),
        ("POST", "neustart") => neustart_knopf(a),
        _ => fehler(404, "nicht gefunden"),
    }
}

/// Dienste, fuer die es einen Knopf gibt -- **dieselbe Liste** wie im
/// einkompilierten `chimera-neustart` und in den Socket-Einheiten.
///
/// Der Gateway prueft hier nur, damit er einen brauchbaren Fehlertext geben
/// kann; die eigentliche Entscheidung faellt hinter dem Socket (Binary und
/// root-eigene Unit). Zwei Riegel, gleiche Liste.
const NEUSTART_DIENSTE: &[&str] = &[
    "chimera",
    "chimera-gateway",
    "chimera-runner",
    "chimera-sohelper",
];

/// `POST /api/status/neustart` -- **die Verbindung ist der Befehl**.
///
/// Es wird nichts gesendet: Der Socket je Dienst ist der Endpunkt, systemd
/// startet daraufhin die Kapsel (`chimera-neustart <dienst>.service`). Der
/// Gateway kann also nur waehlen, **welchen** der vier Knoepfe er drueckt --
/// nicht, was dann laeuft.
fn neustart_knopf(a: &Anfrage) -> Antwort {
    let v: Value = match serde_json::from_slice(a.body) {
        Ok(v @ Value::Object(_)) => v,
        _ => return fehler(400, "kein JSON-Objekt"),
    };
    let dienst = v["dienst"].as_str().unwrap_or("").trim();
    if !NEUSTART_DIENSTE.contains(&dienst) {
        return fehler(400, &format!(
            "Dienst {dienst:?} hat keinen Knopf (bekannt: {}).",
            NEUSTART_DIENSTE.join(", ")
        ));
    }
    // **Der Dienst startet sich selbst neu** -- ueber seinen eigenen Socket
    // (smilez, 29.11.2026). Er nimmt den Auftrag an, antwortet und beendet
    // sich dann mit Code 3; `Restart=on-failure` zieht ihn wieder hoch. Kein
    // root, kein neuer Kanal: wer an diesen Socket kommt, durfte dort schon
    // mehr (der Ausfuehrer fuehrt Befehle aus).
    let pfad = match dienst {
        "chimera" => "/run/chimera/sitzung.sock",
        "chimera-sohelper" => "/run/chimera/sohelper.sock",
        "chimera-runner" => "/run/chimera/runner.sock",
        // Das Gateway ist dieser Prozess: es beendet sich mit Code 3 und
        // systemd startet es neu (derselbe Weg wie nach dem Speichern einer
        // Einstellung, seit 25.11.).
        "chimera-gateway" => {
            neustart_anfordern("Knopf im Reiter Status");
            return json_antwort(200, json!({"ok": true, "dienst": dienst,
                "text": "Gateway startet in 1,5 s neu."}));
        }
        _ => unreachable!("oben geprueft"),
    };
    match op_senden(pfad, &json!({"op": "neustart"})) {
        Ok(a) if a["ok"] == true => json_antwort(200, json!({"ok": true, "dienst": dienst,
            "text": format!("{dienst}.service wird neu gestartet.")})),
        Ok(a) => fehler(409, &format!("{dienst} hat abgelehnt: {a}")),
        Err(e) => fehler(503, &format!("{dienst} nicht erreichbar ({pfad}): {e}")),
    }
}

/// Eine Zeile JSON an einen Socket schicken und eine Zeile Antwort lesen.
fn op_senden(pfad: &str, anfrage: &Value) -> Result<Value, String> {
    use std::io::{BufRead, BufReader, Write};
    let s = std::os::unix::net::UnixStream::connect(pfad)
        .map_err(|e| format!("verbinden: {e}"))?;
    let _ = s.set_read_timeout(Some(std::time::Duration::from_secs(10)));
    let _ = s.set_write_timeout(Some(std::time::Duration::from_secs(10)));
    let mut schreib = s.try_clone().map_err(|e| format!("clone: {e}"))?;
    schreib
        .write_all(format!("{anfrage}\n").as_bytes())
        .map_err(|e| format!("schreiben: {e}"))?;
    let mut leser = BufReader::new(s);
    let mut zeile = String::new();
    leser.read_line(&mut zeile).map_err(|e| format!("lesen: {e}"))?;
    serde_json::from_str(zeile.trim()).map_err(|e| format!("keine JSON-Antwort: {e}"))
}

/// Haben die Module das Recht? Zaehlen tun nur eingebaute: ein nachgelegtes
/// Modul laeuft ohne Freigabe nicht (5v), also gibt sein Manifest nichts frei.
pub fn schreibrecht_vergeben(module: &[Modul], recht: &str) -> bool {
    module.iter().any(|x| x.eingebaut && x.rechte.iter().any(|r| r == recht))
}

/// Die Anbieter-Schnittstelle fuer Module mit den Rechten `anbieter-lesen` und
/// `anbieter-schreiben` (DESIGN 5t, 5v). Das Gateway prueft das Recht bei jedem
/// Aufruf; Schluessel erscheinen in keiner Antwort.
fn anbieter_api(z: &Zustand, a: &Anfrage, was: &str) -> Antwort {
    let (m, _) = module_erkennen(z.modul_dir.as_deref(), z.modul_freigaben.as_deref());
    anbieter_antwort(z, a, was, &m)
}

/// Wie `anbieter_api`, mit der Modulliste von aussen (so prueft ein Test den
/// Fall „kein Modul hat das Recht“, den die eingebauten Module sonst verdecken).
fn anbieter_antwort(z: &Zustand, a: &Anfrage, was: &str, m: &[Modul]) -> Antwort {
    let (recht, op, nur_post) = match was {
        "liste" => ("anbieter-lesen", "anbieter_liste", false),
        "katalog" => ("anbieter-lesen", "katalog_lesen", false),
        "setzen" => ("anbieter-schreiben", "anbieter_setzen", true),
        "entfernen" => ("anbieter-schreiben", "anbieter_entfernen", true),
        "schluessel" => ("anbieter-schreiben", "schluessel_setzen", true),
        "aktualisieren" => ("anbieter-schreiben", "katalog_aktualisieren", true),
        "probe" => ("anbieter-schreiben", "chat", true),
        "suchen" => ("anbieter-schreiben", "netzsuche", true),
        _ => return fehler(404, "nicht gefunden"),
    };
    if !schreibrecht_vergeben(m, recht) {
        return fehler(403, &format!("kein Modul hat das Recht '{recht}'"));
    }
    if nur_post != (a.methode == "POST") {
        return fehler(405, "Methode nicht erlaubt");
    }
    let mut anfrage: Value = if a.methode == "POST" {
        match serde_json::from_slice(a.body) {
            Ok(v @ Value::Object(_)) => v,
            _ => return fehler(400, "kein JSON-Objekt"),
        }
    } else {
        json!({})
    };
    if let Some(id) = query_wert(a.query, "id") {
        anfrage["id"] = json!(id);
    }
    anfrage["op"] = json!(op);
    if was == "suchen" {
        anfrage = json!({"op": "netzsuche"});
    }
    if was == "probe" {
        // Kurzer Test eines Anbieters: feste Frage, kein Verlauf, kein System.
        let Some(id) = anfrage["id"].as_str().map(str::to_string) else {
            return fehler(400, "id fehlt");
        };
        anfrage = json!({"op": "chat", "anbieter": id, "modell": anfrage["modell"], "prompt": "Antworte mit einem kurzen Satz auf Deutsch: Funktionierst du?"});
    }
    let r = if op == "katalog_lesen" {
        match anfrage["id"].as_str() {
            Some(id) if crate::daten::id_gueltig(id) => {
                json!({"ok": true, "id": id, "katalog": crate::daten::katalog_lesen(&z.stand.daten, id)})
            }
            _ => gemein::zeile::fehlerantwort("id_ungueltig", "Die Anfrage braucht eine gueltige \"id\"."),
        }
    } else {
        crate::dienst::antworten(&anfrage, &z.stand)
    };
    json_antwort(200, r)
}

/// Die Wahl des Gateways als eigene Tuer (Modul `wahl`): Teilstuecke an/aus
/// und die Modellreihenfolge zum Ansehen. Geschrieben wird nur ueber
/// `daten::wahl_feld_setzen` -- ein Feld, ein Ort (siehe `wahl.rs`).
fn wahl_api(z: &Zustand, a: &Anfrage, was: &str) -> Antwort {
    let (m, _) = module_erkennen(z.modul_dir.as_deref(), z.modul_freigaben.as_deref());
    wahl_antwort(z, a, was, &m)
}

/// Wie `wahl_api`, mit der Modulliste von aussen (damit ein Test den Fall
/// „kein Modul hat das Recht" pruefen kann).
fn wahl_antwort(z: &Zustand, a: &Anfrage, was: &str, m: &[Modul]) -> Antwort {
    let (recht, nur_post) = match was {
        "lesen" => ("wahl-lesen", false),
        "strom" => ("wahl-schreiben", true),
        "reihenfolge" => ("wahl-schreiben", true),
        "suche" => ("wahl-schreiben", true),
        _ => return fehler(404, "nicht gefunden"),
    };
    if !schreibrecht_vergeben(m, recht) {
        return fehler(403, &format!("kein Modul hat das Recht '{recht}'"));
    }
    if nur_post != (a.methode == "POST") {
        return fehler(405, "Methode nicht erlaubt");
    }
    match was {
        "lesen" => match crate::wahl::lesen(&z.stand) {
            Ok(w) => json_antwort(
                200,
                json!({"ok": true, "strom": w["stream"].as_bool().unwrap_or(false), "wahl": w}),
            ),
            Err(g) => fehler(409, &format!("wahl.json nicht lesbar: {g}")),
        },
        "strom" => {
            let v: Value = match serde_json::from_slice(a.body) {
                Ok(v @ Value::Object(_)) => v,
                _ => return fehler(400, "kein JSON-Objekt"),
            };
            let Some(an) = v["an"].as_bool() else {
                return fehler(400, "Feld \"an\" fehlt (true oder false)");
            };
            match crate::wahl::strom_setzen(&z.stand, an) {
                Ok(()) => json_antwort(200, json!({"ok": true, "strom": an})),
                Err(g) => fehler(409, &format!("nicht gespeichert: {g}")),
            }
        }
        "reihenfolge" => {
            let v: Value = match serde_json::from_slice(a.body) {
                Ok(v @ Value::Object(_)) => v,
                _ => return fehler(400, "kein JSON-Objekt"),
            };
            let Some(liste) = v["reihenfolge"].as_array() else {
                return fehler(400, "Feld \"reihenfolge\" fehlt (Liste von Verweisen)");
            };
            let mut texte: Vec<String> = Vec::with_capacity(liste.len());
            for e in liste {
                match e.as_str() {
                    Some(t) => texte.push(t.to_string()),
                    None => return fehler(400, &format!("Eintrag {e} ist kein Text")),
                }
            }
            // Ist die Datei kaputt, ist das kein Eingabefehler des Clients.
            if let Err(g) = crate::wahl::lesen(&z.stand) {
                return fehler(409, &format!("wahl.json nicht lesbar: {g}"));
            }
            match crate::wahl::reihenfolge_setzen(&z.stand, &texte) {
                Ok(()) => json_antwort(200, json!({"ok": true, "reihenfolge": texte})),
                Err(g) => fehler(400, &g),
            }
        }
        "suche" => {
            let v: Value = match serde_json::from_slice(a.body) {
                Ok(v @ Value::Object(_)) => v,
                _ => return fehler(400, "kein JSON-Objekt"),
            };
            let Some(liste) = v["quellen"].as_array() else {
                return fehler(400, "Feld \"quellen\" fehlt (Liste von Quellen)");
            };
            let mut texte: Vec<String> = Vec::with_capacity(liste.len());
            for e in liste {
                match e.as_str() {
                    Some(t) => texte.push(t.to_string()),
                    None => return fehler(400, &format!("Eintrag {e} ist kein Text")),
                }
            }
            if let Err(g) = crate::wahl::lesen(&z.stand) {
                return fehler(409, &format!("wahl.json nicht lesbar: {g}"));
            }
            match crate::wahl::suche_setzen(&z.stand, &texte) {
                Ok(()) => json_antwort(200, json!({"ok": true, "quellen": texte})),
                // Der Dienst prueft die Quelle (daten::feld_wert_pruefen);
                // sein Text nennt, was erlaubt ist.
                Err(g) => fehler(400, &g),
            }
        }
        _ => fehler(404, "nicht gefunden"),
    }
}

/// Die Host-Tabelle der Fernausfuehrung (DESIGN, Regel "Jedes Werkzeug
/// bekommt nur seine Rechte"): ansehen, anlegen/aendern, loeschen. Der Agent
/// kommt hier nicht durch -- er hat genau eine Op (`ssh_vorschlag`), die nur
/// anlegen darf; bestaetigen tut der Nutzer, hier.
/// Das Netz-Modul: Tailnet-Zustand lesen und schalten (DESIGN, Regel
/// "Tailscale -- gelesen, nicht gesteuert"). Lesen braucht `netz-lesen`,
/// Schalten `netz-schreiben` -- und zusaetzlich die Freigabe `tailscale`,
/// die der Dienst prueft (er entscheidet, nicht die Oberflaeche).
/// Das Bild des Anzeigespiegels (DESIGN, Regel „Anzeigespiegel").
///
/// Das Gateway **liest nur** — aus der Datei, die der Renderer atomar
/// umbenennt, und nie aus dem Panel. Der Zähler steht im Kopf des Bildes
/// (die Antwort ist die Datei, Byte für Byte); so braucht die Route keinen
/// eigenen Kopf und der Browser hat den Zähler genau für das Bild, das er
/// bekommen hat. Unverändert heißt 204 ohne ein einziges Pixel.
fn anzeige_api(z: &Zustand, a: &Anfrage, was: &str) -> Antwort {
    let (m, _) = module_erkennen(z.modul_dir.as_deref(), z.modul_freigaben.as_deref());
    anzeige_antwort(z, a, was, &m)
}

/// Wie `anzeige_api`, mit der Modulliste von aussen. Noetig, weil die
/// eingebauten Module das Schreibrecht mitbringen und den Fall „kein Modul
/// hat das Recht" sonst verdecken — genau wie bei `anbieter_antwort`.
fn anzeige_antwort(z: &Zustand, a: &Anfrage, was: &str, m: &[Modul]) -> Antwort {
    // Lesen und Schreiben sind getrennte Rechte: das Bild sehen darf jedes
    // Modul mit `anzeige-lesen`, an Frisur und Farbe kommt nur eines mit
    // `anzeige-schreiben` (DESIGN, Regel „Avatar-Einstellungen").
    let post = a.methode == "POST";
    match (post, was) {
        (false, "bild" | "einstellung" | "ausdruecke") => {
            if !hat_recht(m, "anzeige", "anzeige-lesen") {
                return fehler(403, "Modul anzeige hat das Recht 'anzeige-lesen' nicht");
            }
        }
        (true, "einstellung" | "vorschau") => {
            if !schreibrecht_vergeben(m, "anzeige-schreiben") {
                return fehler(403, "kein Modul hat das Recht 'anzeige-schreiben'");
            }
        }
        (_, "bild" | "einstellung" | "ausdruecke" | "vorschau") => {
            return fehler(405, "Methode nicht erlaubt");
        }
        _ => return fehler(404, "nicht gefunden"),
    }
    match (post, was) {
        (false, "bild") => {
            let seit: u64 = query_wert(a.query, "seit").and_then(|s| s.parse().ok()).unwrap_or(0);
            match crate::anzeige::lesen(&crate::anzeige::pfad(), seit) {
                Ok(crate::anzeige::Gelesen::Unveraendert) => Antwort {
                    status: 204,
                    typ: "application/octet-stream".into(),
                    body: Vec::new(),
                    cookie: None,
                },
                Ok(crate::anzeige::Gelesen::Bild { daten, .. }) => Antwort {
                    status: 200,
                    typ: "application/octet-stream".into(),
                    body: daten,
                    cookie: None,
                },
                Err(grund) => fehler(503, &grund),
            }
        }
        // Frisur, Farbe und Kontrast kommen nicht aus einer Datei, die das
        // Gateway liest: Der Dienst ist der einzige Schreiber seiner Ablage
        // (DESIGN, „Avatar-Einstellungen"). Ohne Dienst gibt es einen
        // genannten Grund, keine geratenen Werte.
        (false, "einstellung") => {
            match sitzung::anfragen(&z.sitzung_socket, &json!({"op": "avatar_lesen"})) {
                Ok(r) => json_antwort(200, r),
                Err(e) => fehler(502, &format!("Dienst nicht erreichbar: {e}")),
            }
        }
        (true, "einstellung") => {
            let v: Value = match serde_json::from_slice(a.body) {
                Ok(v @ Value::Object(_)) => v,
                _ => return fehler(400, "kein JSON-Objekt"),
            };
            let feld = match v["feld"].as_str().map(str::trim) {
                Some(f) if !f.is_empty() => f.to_string(),
                _ => return fehler(400, "Feld \"feld\" fehlt"),
            };
            // Den Wert reicht das Gateway unveraendert weiter: Geprueft wird
            // dort, wo gezeichnet wird (eine Positivliste, eine Stelle). Das
            // Gateway prueft nur die Form.
            let wert = match v.get("wert") {
                // Auch Wahrheitswerte: Das Nachtfenster ist ein Schalter,
                // und ein Schalter als Zeichenkette "true" waere eine
                // Uebersetzung, die nur schiefgehen kann.
                Some(w) if w.is_string() || w.is_number() || w.is_boolean() => w.clone(),
                _ => return fehler(400, "Feld \"wert\" fehlt (Text, Zahl oder Wahrheitswert)"),
            };
            let anfrage = json!({"op": "avatar_setzen", "feld": feld, "wert": wert});
            match sitzung::anfragen(&z.sitzung_socket, &anfrage) {
                Ok(r) => json_antwort(200, r),
                Err(e) => fehler(502, &format!("Dienst nicht erreichbar: {e}")),
            }
        }
        (false, "ausdruecke") => match sitzung::anfragen(&z.sitzung_socket, &json!({"op": "ausdruecke"})) {
            Ok(r) => json_antwort(200, r),
            Err(e) => fehler(502, &format!("Dienst nicht erreichbar: {e}")),
        },
        (true, "vorschau") => {
            let v: Value = match serde_json::from_slice(a.body) {
                Ok(v @ Value::Object(_)) => v,
                _ => return fehler(400, "kein JSON-Objekt"),
            };
            let name = match v["name"].as_str().map(str::trim) {
                Some(n) if !n.is_empty() => n.to_string(),
                _ => return fehler(400, "Feld \"name\" fehlt"),
            };
            match sitzung::anfragen(&z.sitzung_socket, &json!({"op": "vorschau", "name": name})) {
                Ok(r) => json_antwort(200, r),
                Err(e) => fehler(502, &format!("Dienst nicht erreichbar: {e}")),
            }
        }
        _ => fehler(404, "nicht gefunden"),
    }
}

/// Die Einstellungsseite (DESIGN, Regel „Einstellungen am Gerät").
///
/// **Keine eigene Ablage.** Kontrast und Helligkeit sind Avatar-Werte
/// (`avatar_setzen`), Mikrofon und Tonausgabe gehören dem `AudioSchalter` des
/// Dienstes (`audio_setzen`), das Kennwort dem Gateway selbst. Diese Routen
/// sind eine zweite Tuer zu denselben Werten — eine zweite Wahrheit waere ein
/// Wettlauf, den niemand bemerkt, bis am Gerät etwas anderes steht als im
/// Browser.
fn einstellungen_api(z: &Zustand, a: &Anfrage, was: &str) -> Antwort {
    let (m, _) = module_erkennen(z.modul_dir.as_deref(), z.modul_freigaben.as_deref());
    einstellungen_antwort(z, a, was, &m)
}

/// Wie `einstellungen_api`, mit der Modulliste von aussen (Tests pruefen die
/// Rechte, ohne ein Verzeichnis anzulegen).
fn einstellungen_antwort(z: &Zustand, a: &Anfrage, was: &str, m: &[Modul]) -> Antwort {
    let post = a.methode == "POST";
    // Je Endpunkt die erlaubten Methoden. "kostenpause" kann beides: lesen
    // (GET, fuer die Anzeige) und schalten (POST). Vorher war es ein
    // Wahrheitswert "nur POST" -- der haette hier zwei Faelle nicht
    // ausdruecken koennen.
    let erlaubt: &[&str] = match was {
        "stand" => &["GET"],
        "display" | "audio" | "passwort" => &["POST"],
        "kostenpause" => &["GET", "POST"],
        _ => return fehler(404, "nicht gefunden"),
    };
    if !erlaubt.contains(&a.methode) {
        return fehler(405, "Methode nicht erlaubt");
    }
    if post {
        if !schreibrecht_vergeben(m, "einstellungen-schreiben") {
            return fehler(403, "kein Modul hat das Recht 'einstellungen-schreiben'");
        }
    } else if !hat_recht(m, "einstellungen", "einstellungen-lesen") {
        return fehler(403, "Modul einstellungen hat das Recht 'einstellungen-lesen' nicht");
    }
    match was {
        // Bildschirm und Audio in **einer** Antwort: Die Seite zeigt beides
        // zusammen, und zwei Abrufe hiessen zwei Momente (halb geladen).
        "stand" => {
            let bild = match sitzung::anfragen(&z.sitzung_socket, &json!({"op": "avatar_lesen"})) {
                Ok(r) => r,
                Err(e) => return fehler(502, &format!("Dienst nicht erreichbar: {e}")),
            };
            let ton = match sitzung::anfragen(&z.sitzung_socket, &json!({"op": "audio_lesen"})) {
                Ok(r) => r,
                Err(e) => return fehler(502, &format!("Dienst nicht erreichbar: {e}")),
            };
            let audio_fehler = if ton["ok"] == true { Value::Null } else { ton["fehler"].clone() };
            json_antwort(
                200,
                json!({
                    "ok": true,
                    "display": if bild["ok"] == true { bild["avatar"].clone() } else { Value::Null },
                    "display_fehler": if bild["ok"] == true { Value::Null } else { bild["fehler"].clone() },
                    "audio": if ton["ok"] == true { ton["audio"].clone() } else { Value::Null },
                    "audio_fehler": audio_fehler,
                }),
            )
        }
        "display" => {
            let v: Value = match serde_json::from_slice(a.body) {
                Ok(v @ Value::Object(_)) => v,
                _ => return fehler(400, "kein JSON-Objekt"),
            };
            let feld = match v["feld"].as_str().map(str::trim) {
                Some(f) if !f.is_empty() => f.to_string(),
                _ => return fehler(400, "Feld \"feld\" fehlt"),
            };
            let wert = match v.get("wert") {
                // Eine Zeittabelle ist eine **Liste** aus
                // ``[[von, bis, {Name: Gewicht}]]``. Bis 04.12. liess dieser
                // Weg nur Text, Zahl und Wahrheitswert durch -- damit war das
                // Feld `filler_fenster` ueber die Oberflaeche grundsaetzlich
                // nicht zu setzen. Was zulaessig ist, entscheidet der Dienst:
                // er kennt die Positivliste der Felder und ihre Pruefung.
                Some(w) if w.is_string() || w.is_number() || w.is_boolean() || w.is_array() => w.clone(),
                _ => return fehler(400, "Feld \"wert\" fehlt (Text, Zahl, Wahrheitswert oder Liste)"),
            };
            // Weiterreichen und pruefen laesst der Dienst (die Positivliste
            // der Felder steht dort, wo gezeichnet wird).
            match sitzung::anfragen(&z.sitzung_socket,
                                    &json!({"op": "avatar_setzen", "feld": feld, "wert": wert})) {
                Ok(r) if r["ok"] == true => json_antwort(200, json!({
                    "ok": true,
                    "meldung": r["meldung"],
                    "display": r["avatar"],
                })),
                Ok(r) => fehler(400, r["fehler"].as_str().unwrap_or("abgelehnt")),
                Err(e) => fehler(502, &format!("Dienst nicht erreichbar: {e}")),
            }
        }
        "audio" => {
            let v: Value = match serde_json::from_slice(a.body) {
                Ok(v @ Value::Object(_)) => v,
                _ => return fehler(400, "kein JSON-Objekt"),
            };
            let feld = match v["feld"].as_str().map(str::trim) {
                Some(f) if !f.is_empty() => f.to_string(),
                _ => return fehler(400, "Feld \"feld\" fehlt"),
            };
            let wert = match v.get("wert") {
                Some(w) if w.is_string() || w.is_number() || w.is_boolean() => w.clone(),
                _ => return fehler(400, "Feld \"wert\" fehlt (Text, Zahl oder Wahrheitswert)"),
            };
            let was = v["was"].as_str().unwrap_or("").to_string();
            match sitzung::anfragen(&z.sitzung_socket,
                                    &json!({"op": "audio_setzen", "feld": feld, "wert": wert, "was": was})) {
                Ok(r) if r["ok"] == true => json_antwort(200, json!({
                    "ok": true,
                    "meldung": r["meldung"],
                    "audio": r["audio"],
                })),
                Ok(r) => fehler(400, r["fehler"].as_str().unwrap_or("abgelehnt")),
                Err(e) => fehler(502, &format!("Dienst nicht erreichbar: {e}")),
            }
        }
        "kostenpause" => {
            if !post {
                match sitzung::anfragen(&z.sitzung_socket,
                                        &json!({"op": "kostenpause_lesen"})) {
                    Ok(r) if r["ok"] == true => json_antwort(200, json!({
                        "ok": true,
                        "kostenpause": r["kostenpause"],
                    })),
                    Ok(r) => fehler(503, r["fehler"].as_str()
                        .unwrap_or("Kostenpause nicht eingerichtet")),
                    Err(e) => fehler(502, &format!("Dienst nicht erreichbar: {e}")),
                }
            } else {
                let v: Value = match serde_json::from_slice(a.body) {
                    Ok(v @ Value::Object(_)) => v,
                    _ => return fehler(400, "kein JSON-Objekt"),
                };
                let feld = match v["feld"].as_str().map(str::trim) {
                    Some(f) if !f.is_empty() => f.to_string(),
                    _ => return fehler(400, "Feld \"feld\" fehlt"),
                };
                let wert = match v.get("wert") {
                    Some(w) if w.is_string() || w.is_number() || w.is_boolean() => w.clone(),
                    _ => return fehler(400, "Feld \"wert\" fehlt (Text, Zahl oder Wahrheitswert)"),
                };
                // Geprueft wird beim Dienst (dort steht die Ablage); das
                // Gateway reicht durch und macht aus einer Ablehnung ein 400.
                match sitzung::anfragen(&z.sitzung_socket,
                                        &json!({"op": "kostenpause_setzen", "feld": feld, "wert": wert})) {
                    Ok(r) if r["ok"] == true => json_antwort(200, json!({
                        "ok": true,
                        "meldung": r["meldung"],
                        "kostenpause": r["kostenpause"],
                    })),
                    Ok(r) => fehler(400, r["meldung"].as_str().unwrap_or("abgelehnt")),
                    Err(e) => fehler(502, &format!("Dienst nicht erreichbar: {e}")),
                }
            }
        }
        "passwort" => passwort_aendern(z, a),
        _ => fehler(404, "nicht gefunden"),
    }
}

/// `POST /api/einstellungen/passwort {alt, neu, wiederholung}` — das Kennwort
/// der Oberflaeche aendern.
///
/// Drei Dinge muessen stimmen, sonst bleibt alles, wie es war:
/// das **alte** Passwort, die Laenge und die Gleichheit der beiden neuen
/// Eingaben. Danach wird der neue Hash abgelegt und **nachgeprueft** (was in
/// der Datei steht, muss der neue sein) — ein stiller Fehlschlag waere hier
/// besonders teuer: Der Nutzer glaubte, ein neues Kennwort zu haben.
///
/// Andere offene Anmeldungen werden abgemeldet; die eigene bleibt. Ein
/// Passwortwechsel, der die eigene Sitzung mitzieht, wirft den Nutzer aus
/// genau der Seite heraus, auf der er gerade steht.
fn passwort_aendern(z: &Zustand, a: &Anfrage) -> Antwort {
    if !z.versuch_frei() {
        return fehler(429, "zu viele Fehlversuche, bitte eine Minute warten");
    }
    // Die `.env` gewinnt beim Start (Installer). Ein hier abgelegter Hash
    // waere nach dem naechsten Neustart wieder weg — das zu verschweigen
    // hiesse, eine Aenderung zu bestaetigen, die nicht haelt.
    let aus_env = std::env::var("CHIMERA_WEB_PASSWORT_HASH").map(|s| !s.trim().is_empty()).unwrap_or(false);
    if aus_env {
        return fehler(409, "Das Kennwort steht in der .env (CHIMERA_WEB_PASSWORT_HASH). \
                            Aendern mit: sudo /opt/chimera/bin/web-passwort");
    }
    let v: Value = match serde_json::from_slice(a.body) {
        Ok(v) => v,
        Err(_) => return fehler(400, "kein JSON"),
    };
    let alt = v["alt"].as_str().unwrap_or("");
    let neu = v["neu"].as_str().unwrap_or("");
    let neu2 = v["wiederholung"].as_str().unwrap_or("");
    if alt.is_empty() || !hash_pruefen(&z.hash_kopie(), alt) {
        z.fehlversuch();
        melden(Stufe::Warnung, "Web: Kennwortwechsel mit falschem alten Kennwort.");
        return fehler(403, "Das bisherige Kennwort ist falsch.");
    }
    if neu.chars().count() < 8 {
        return fehler(400, "Das Passwort braucht mindestens 8 Zeichen.");
    }
    if neu != neu2 {
        return fehler(400, "Die beiden Eingaben sind nicht gleich.");
    }
    if neu == alt {
        return fehler(400, "Das neue Kennwort ist das alte — bitte ein anderes waehlen.");
    }
    let hash = match hash_erzeugen(neu) {
        Ok(h) => h,
        Err(e) => return fehler(500, &format!("Hash nicht erzeugt: {e}")),
    };
    if let Err(e) = hash_ablegen(&z.stand.daten, &hash) {
        return fehler(500, &format!("Passwort nicht abgelegt: {e}"));
    }
    if gespeicherter_hash(&z.stand.daten).as_deref() != Some(hash.as_str()) {
        return fehler(500, "Passwort nicht abgelegt (Eintrag stimmt nicht)");
    }
    *z.hash.lock().unwrap() = hash;
    // Eigene Sitzung behalten, alle anderen verwerfen.
    let eigen = cookie_wert(a.cookie, COOKIE).unwrap_or_default();
    z.angemeldet.lock().unwrap().retain(|t, _| *t == eigen);
    melden(Stufe::Info, "Web: Kennwort geaendert (andere Anmeldungen abgemeldet).");
    json_antwort(
        200,
        json!({"ok": true, "meldung": "Kennwort geaendert — andere Anmeldungen sind abgemeldet."}),
    )
}

fn netz_api(z: &Zustand, a: &Anfrage, was: &str) -> Antwort {
    let (m, _) = module_erkennen(z.modul_dir.as_deref(), z.modul_freigaben.as_deref());
    netz_antwort(z, a, was, &m)
}

/// Wie `netz_api`, mit der Modulliste von aussen (so prueft ein Test die
/// Rechte, ohne ein Verzeichnis anzulegen).
fn netz_antwort(z: &Zustand, a: &Anfrage, was: &str, m: &[Modul]) -> Antwort {
    let (recht, nur_post) = match was {
        "tailscale" => ("netz-lesen", false),
        "steuern" => ("netz-schreiben", true),
        // Der Authkey ist ein Geheimnis: eintragen, loeschen, verbinden.
        // Alle drei brauchen `netz-schreiben` und gehen nur per POST.
        "schluessel" | "schluessel-loeschen" | "verbinden" => ("netz-schreiben", true),
        _ => return fehler(404, "nicht gefunden"),
    };
    if !schreibrecht_vergeben(m, recht) {
        return fehler(403, &format!("kein Modul hat das Recht '{recht}'"));
    }
    if nur_post != (a.methode == "POST") {
        return fehler(405, "Methode nicht erlaubt");
    }
    match was {
        "tailscale" => {
            let r = crate::dienst::antworten(&json!({"op": "tailscale"}), &z.stand);
            json_antwort(200, r)
        }
        "schluessel" => {
            let v: Value = match serde_json::from_slice(a.body) {
                Ok(v @ Value::Object(_)) => v,
                _ => return fehler(400, "kein JSON-Objekt"),
            };
            let Some(wert) = v["wert"].as_str() else {
                return fehler(400, "Feld \"wert\" fehlt");
            };
            match crate::tailscale::schluessel_setzen(&z.stand.daten, wert) {
                // Der Wert kommt nicht zurueck -- nur, dass er steht.
                Ok(()) => json_antwort(200, json!({"ok": true, "hinterlegt": true})),
                Err(g) => fehler(400, &g),
            }
        }
        "schluessel-loeschen" => match crate::tailscale::schluessel_loeschen(&z.stand.daten) {
            Ok(gab) => json_antwort(200, json!({"ok": true, "geloescht": gab})),
            Err(g) => fehler(500, &g),
        },
        "verbinden" => {
            let v: Value = serde_json::from_slice(a.body).unwrap_or(json!({}));
            let ls = v["login_server"].as_str();
            match crate::tailscale::verbinden(&z.stand.daten, ls) {
                Ok(text) => json_antwort(200, json!({"ok": true, "text": text})),
                Err(g) => fehler(400, &g),
            }
        }
        _ => {
            let v: Value = match serde_json::from_slice(a.body) {
                Ok(v @ Value::Object(_)) => v,
                _ => return fehler(400, "kein JSON-Objekt"),
            };
            let aktion = v["aktion"].as_str().unwrap_or("");
            let r = crate::dienst::antworten(&json!({"op": "tailscale_steuern", "aktion": aktion}), &z.stand);
            if r["ok"] == true {
                json_antwort(200, r)
            } else {
                fehler(400, r["fehler"]["text"].as_str().unwrap_or("abgelehnt"))
            }
        }
    }
}

/// Die Telegram-Tuer einrichten (14.11.2026, Auftrag smilez): Token eintragen,
/// Bot-Kennung und Absender **vom Server holen**, Positivliste wählen.
///
/// Der Token wird **nie** zurückgegeben — weder an die Oberfläche noch in eine
/// Fehlermeldung (er steckt in der URL, siehe `telegram::Api::ohne_token`).
/// Ohne Netz ist das hier eine Auskunft, kein Absturz.
/// `/api/github/...` -- Token, Ziel und Stand der GitHub-Ablage.
///
/// Dieselbe Form wie `telegram_api`: erst das Recht, dann die Methode, dann
/// die Arbeit. Der Token geht **nur hinein**: `stand` nennt Konto und Rechte,
/// nie den Wert.
fn github_api(z: &Zustand, a: &Anfrage, was: &str) -> Antwort {
    let (m, _) = module_erkennen(z.modul_dir.as_deref(), z.modul_freigaben.as_deref());
    let (recht, nur_post) = match was {
        "stand" => ("github-lesen", false),
        "token" | "ziel" | "loeschen" | "sperren" | "repository" | "api" => ("github-schreiben", true),
        _ => return fehler(404, "nicht gefunden"),
    };
    if !schreibrecht_vergeben(&m, recht) {
        return fehler(403, &format!("kein Modul hat das Recht '{recht}'"));
    }
    if nur_post != (a.methode == "POST") {
        return fehler(405, "Methode nicht erlaubt");
    }
    let p = &z.stand.daten;
    match was {
        "stand" => json_antwort(200, json!({"ok": true, "stand": crate::github_einstellung::stand(p)})),
        // Lesende Git-Aktionen brauchen kein Schreibrecht am Konto, aber sie
        // sind hier gebuendelt: ein Weg, eine Pruefung.
        "repository" => {
            let v: Value = match serde_json::from_slice(a.body) {
                Ok(v @ Value::Object(_)) => v,
                _ => return fehler(400, "kein JSON-Objekt"),
            };
            match crate::github_git::ausfuehren(p, &v) {
                Ok(w) => json_antwort(200, w),
                Err(text) => fehler(400, &text),
            }
        }
        "api" => {
            let v: Value = match serde_json::from_slice(a.body) {
                Ok(v @ Value::Object(_)) => v,
                _ => return fehler(400, "kein JSON-Objekt"),
            };
            match crate::github_git::api(p, &v) {
                Ok(w) => json_antwort(200, w),
                Err(text) => fehler(400, &text),
            }
        }
        "sperren" => {
            let v: Value = match serde_json::from_slice(a.body) {
                Ok(v @ Value::Object(_)) => v,
                _ => return fehler(400, "kein JSON-Objekt"),
            };
            let Some(an) = v["gesperrt"].as_bool() else {
                return fehler(400, "Feld \"gesperrt\" fehlt (true oder false)");
            };
            match crate::github_einstellung::sperren(p, an) {
                Ok(r) => json_antwort(200, json!({"ok": true, "gesperrt": r["gesperrt"], "geaendert": r["geaendert"]})),
                Err(g) => fehler(409, &g),
            }
        }
        "loeschen" => match crate::github_einstellung::loeschen(p) {
            Ok(weg) => json_antwort(200, json!({"ok": true, "geloescht": weg})),
            Err(text) => fehler(400, &text),
        },
        _ => {
            let v: Value = match serde_json::from_slice(a.body) {
                Ok(v @ Value::Object(_)) => v,
                _ => return fehler(400, "kein JSON-Objekt"),
            };
            if was == "token" {
                let token = v["token"].as_str().unwrap_or("");
                match crate::github_einstellung::token_setzen(p, token) {
                    Ok(w) => json_antwort(200, json!({
                        "ok": true,
                        "konto": w["konto"].clone(),
                        "scopes": w["scopes"].clone(),
                    })),
                    Err(text) => fehler(400, &text),
                }
            } else {
                let repo = v["repo"].as_str().unwrap_or("");
                let zweig = v["zweig"].as_str().unwrap_or("");
                match crate::github_einstellung::ziel_setzen(p, repo, zweig) {
                    Ok(w) => json_antwort(200, json!({"ok": true, "repo": w["repo"].clone(), "zweig": w["zweig"].clone()})),
                    Err(text) => fehler(400, &text),
                }
            }
        }
    }
}

fn telegram_api(z: &Zustand, a: &Anfrage, was: &str) -> Antwort {
    let (m, _) = module_erkennen(z.modul_dir.as_deref(), z.modul_freigaben.as_deref());
    let (recht, nur_post) = match was {
        "stand" => ("telegram-lesen", false),
        "token" | "erlaubt" | "absender" | "loeschen" => ("telegram-schreiben", true),
        _ => return fehler(404, "nicht gefunden"),
    };
    if !schreibrecht_vergeben(&m, recht) {
        return fehler(403, &format!("kein Modul hat das Recht '{recht}'"));
    }
    if nur_post != (a.methode == "POST") {
        return fehler(405, "Methode nicht erlaubt");
    }
    let p = &z.stand.daten;
    match was {
        "stand" => json_antwort(200, json!({"ok": true, "stand": crate::telegram_einstellung::stand(p)})),
        "absender" => match crate::telegram_einstellung::absender(p) {
            Ok(v) => json_antwort(200, json!({"ok": true, "absender": v["absender"]})),
            Err(text) => fehler(400, &text),
        },
        "loeschen" => match crate::telegram_einstellung::loeschen(p) {
            Ok(weg) => {
                neustart_anfordern("Telegram-Eintrag geloescht");
                json_antwort(200, json!({"ok": true, "geloescht": weg, "neustart_noetig": true}))
            }
            Err(text) => fehler(400, &text),
        },
        _ => {
            let v: Value = match serde_json::from_slice(a.body) {
                Ok(v @ Value::Object(_)) => v,
                _ => return fehler(400, "kein JSON-Objekt"),
            };
            if was == "token" {
                let Some(token) = v["token"].as_str() else {
                    return fehler(400, "Feld \"token\" fehlt");
                };
                return match crate::telegram_einstellung::token_setzen(p, token) {
                    Ok(bot) => {
                        // Erst antworten (siehe `neustart_anfordern`), dann neu
                        // starten — sonst sieht der Nutzer statt „gespeichert"
                        // einen Verbindungsabbruch.
                        neustart_anfordern("Telegram-Token abgelegt");
                        json_antwort(200, json!({
                            "ok": true, "bot": bot["bot"], "erlaubt": bot["erlaubt"],
                            "neustart_noetig": true,
                            "meldung": "Token abgelegt und von Telegram bestätigt.".to_string(),
                        }))
                    }
                    Err(text) => fehler(400, &text),
                };
            }
            // erlaubt
            let mut ids: Vec<i64> = Vec::new();
            for x in v["ids"].as_array().cloned().unwrap_or_default() {
                match x.as_i64() {
                    Some(n) => ids.push(n),
                    None => return fehler(400, "Jede Kennung ist eine Zahl."),
                }
            }
            match crate::telegram_einstellung::erlaubt_setzen(p, &ids) {
                Ok(r) => {
                    neustart_anfordern("Telegram-Positivliste geaendert");
                    json_antwort(200, json!({
                        "ok": true, "erlaubt": r["erlaubt"], "neustart_noetig": true,
                    }))
                }
                Err(text) => fehler(400, &text),
            }
        }
    }
}

fn ssh_api(z: &Zustand, a: &Anfrage, was: &str) -> Antwort {
    let (m, _) = module_erkennen(z.modul_dir.as_deref(), z.modul_freigaben.as_deref());
    let (recht, nur_post) = match was {
        "lesen" => ("ssh-lesen", false),
        "setzen" => ("ssh-schreiben", true),
        "loeschen" => ("ssh-schreiben", true),
        // Das Passwort fuer die Aufnahme: schreiben und loeschen, **nie
        // lesen** -- es gibt bewusst keinen Weg, es sich anzeigen zu lassen.
        "geheim" => ("ssh-schreiben", true),
        // Die Aufnahme laeuft aus dem Modul heraus an; sie schreibt nichts in
        // die Tabelle -- das tut erst "setzen" nach der Bestaetigung.
        "aufnahme" => ("ssh-schreiben", true),
        // Den Hostschluessel holen (`ssh-keyscan` im Gateway). Schreibt
        // nichts in die Tabelle -- das tut erst "setzen" nach der Bestaetigung.
        "schluessel" => ("ssh-schreiben", true),
        "geheim-loeschen" => ("ssh-schreiben", true),
        _ => return fehler(404, "nicht gefunden"),
    };
    if !schreibrecht_vergeben(&m, recht) {
        return fehler(403, &format!("kein Modul hat das Recht '{recht}'"));
    }
    if nur_post != (a.methode == "POST") {
        return fehler(405, "Methode nicht erlaubt");
    }
    match was {
        "lesen" => {
            // Je Host nur, **ob** ein Geheimnis liegt -- nie der Wert.
            let mut hosts = crate::ssh::laden(&z.stand.daten)["hosts"].clone();
            if let Some(m) = hosts.as_object_mut() {
                for (name, e) in m.iter_mut() {
                    let da = crate::geheim::vorhanden(&z.stand.daten, name);
                    if let Some(o) = e.as_object_mut() {
                        o.insert("geheim".into(), json!(da));
                    }
                }
            }
            json_antwort(200, json!({"ok": true, "rechte": crate::ssh::RECHTE, "hosts": hosts}))
        }
        "aufnahme" => {
            let v: Value = match serde_json::from_slice(a.body) {
                Ok(v @ Value::Object(_)) => v,
                _ => return fehler(400, "kein JSON-Objekt"),
            };
            let Some(name) = v["host"].as_str() else {
                return fehler(400, "Feld \"host\" fehlt");
            };
            let r = crate::dienst::antworten(&json!({"op": "ssh_aufnahme", "host": name}), &z.stand);
            if r["ok"] == true {
                json_antwort(200, r)
            } else {
                let text = r["fehler"]["text"].as_str().unwrap_or("abgelehnt").to_string();
                fehler(400, &text)
            }
        }
        "schluessel" => {
            let v: Value = match serde_json::from_slice(a.body) {
                Ok(v @ Value::Object(_)) => v,
                _ => return fehler(400, "kein JSON-Objekt"),
            };
            let Some(name) = v["host"].as_str() else {
                return fehler(400, "Feld \"host\" fehlt");
            };
            let r = crate::dienst::antworten(&json!({"op": "ssh_schluessel_lesen", "host": name}), &z.stand);
            if r["ok"] == true {
                json_antwort(200, r)
            } else {
                let text = r["fehler"]["text"].as_str().unwrap_or("abgelehnt").to_string();
                fehler(400, &text)
            }
        }
        "geheim" | "geheim-loeschen" => {
            let v: Value = match serde_json::from_slice(a.body) {
                Ok(v @ Value::Object(_)) => v,
                _ => return fehler(400, "kein JSON-Objekt"),
            };
            let Some(name) = v["host"].as_str() else {
                return fehler(400, "Feld \"host\" fehlt");
            };
            if was == "geheim-loeschen" {
                return match crate::geheim::loeschen(&z.stand.daten, name) {
                    Ok(weg) => json_antwort(200, json!({"ok": true, "host": name, "geloescht": weg})),
                    Err((code, text)) => fehler(400, &format!("{code}: {text}")),
                };
            }
            let Some(pw) = v["passwort"].as_str() else {
                return fehler(400, "Feld \"passwort\" fehlt");
            };
            match crate::geheim::setzen(&z.stand.daten, name, pw) {
                // Die Antwort nennt nur, dass es steht. Der Wert geht nicht
                // zurueck -- auch nicht an die Oberflaeche, die ihn schickte.
                Ok(()) => json_antwort(200, json!({"ok": true, "host": name, "abgelegt": true})),
                Err((_, text)) => fehler(400, &text),
            }
        }
        "setzen" | "loeschen" => {
            let v: Value = match serde_json::from_slice(a.body) {
                Ok(v @ Value::Object(_)) => v,
                _ => return fehler(400, "kein JSON-Objekt"),
            };
            let Some(name) = v["host"].as_str() else {
                return fehler(400, "Feld \"host\" fehlt");
            };
            let op = if was == "setzen" { "ssh_host_setzen" } else { "ssh_host_loeschen" };
            // Dieselbe eine Stelle wie ueberall: der Dienst entscheidet.
            let a2 = json!({"op": op, "host": name, "wert": v.get("wert").cloned().unwrap_or(Value::Null)});
            let r = crate::dienst::antworten(&a2, &z.stand);
            if r["ok"] == true {
                json_antwort(200, r)
            } else {
                fehler(400, &format!("{}", r["fehler"]["text"].as_str().unwrap_or("abgelehnt")))
            }
        }
        _ => fehler(404, "nicht gefunden"),
    }
}

/// Die Freigaben je Werkzeug (DESIGN, Regel "Freigabe je Werkzeug auf Zeit"):
/// ansehen und setzen. Gesetzt wird ueber `freigaben::setzen` -- dieselbe
/// Stelle, die die Kommandozeile und Telegram benutzen.
/// Die Guthaben-Schnittstelle fuer das Modul „Konten" (ROADMAP, Auftrag
/// 13.11.). Lesen darf, wer `anbieter-lesen` hat; **neu holen** ist ein
/// schreibender Weg (`anbieter-schreiben`) -- ein Abruf beim Anbieter ist
/// keine Leseoperation an unserem Zustand, er kostet beim Anbieter.
fn quota_api(z: &Zustand, a: &Anfrage, was: &str) -> Antwort {
    let (m, _) = module_erkennen(z.modul_dir.as_deref(), z.modul_freigaben.as_deref());
    quota_antwort(z, a, was, &m)
}

fn quota_antwort(z: &Zustand, a: &Anfrage, was: &str, m: &[Modul]) -> Antwort {
    let (recht, nur_post) = match was {
        "lesen" => ("anbieter-lesen", false),
        "erneuern" => ("anbieter-schreiben", true),
        _ => return fehler(404, "nicht gefunden"),
    };
    if !schreibrecht_vergeben(m, recht) {
        return fehler(403, &format!("kein Modul hat das Recht '{recht}'"));
    }
    if nur_post != (a.methode == "POST") {
        return fehler(405, "Methode nicht erlaubt");
    }
    let mut anfrage = json!({"op": "quota_lesen"});
    if was == "erneuern" {
        anfrage["neu"] = json!(true);
        // Der Anbieter darf im Koerper stehen; ohne ihn werden alle erneuert.
        if let Ok(Value::Object(o)) = serde_json::from_slice::<Value>(&a.body) {
            if let Some(id) = o.get("id").and_then(Value::as_str) {
                anfrage["id"] = json!(id);
            }
        }
    }
    if let Some(id) = query_wert(a.query, "id") {
        anfrage["id"] = json!(id);
    }
    json_antwort(200, crate::dienst::antworten(&anfrage, &z.stand))
}

/// Der eigene Verbrauch (DESIGN „Verbrauch" 15.11.2026). Lesen genuegt:
/// geschrieben wird er vom Dienst ueber `op: verbrauch_notieren`.
fn verbrauch_api(z: &Zustand, a: &Anfrage) -> Antwort {
    let (m, _) = module_erkennen(z.modul_dir.as_deref(), z.modul_freigaben.as_deref());
    if !schreibrecht_vergeben(&m, "anbieter-lesen") {
        return fehler(403, "kein Modul hat das Recht 'anbieter-lesen'");
    }
    let tage = query_wert(a.query, "tage")
        .and_then(|s| s.parse::<usize>().ok())
        .unwrap_or(7);
    let mut antwort = crate::verbrauch::lesen(&z.stand.daten, tage);
    // Die Abrechnungsseite: der Kontostand-Verlauf, soweit vorhanden. Hier
    // wird nichts verglichen und nichts umgerechnet -- beide Zahlen stehen
    // mit ihrer Herkunft nebeneinander.
    antwort["abrechnung"] = crate::quota::guthaben_verlauf(&z.stand.daten, tage);
    json_antwort(200, antwort)
}

fn freigaben_api(z: &Zustand, a: &Anfrage, was: &str) -> Antwort {
    let (m, _) = module_erkennen(z.modul_dir.as_deref(), z.modul_freigaben.as_deref());
    freigaben_antwort(z, a, was, &m)
}

fn freigaben_antwort(z: &Zustand, a: &Anfrage, was: &str, m: &[Modul]) -> Antwort {
    let (recht, nur_post) = match was {
        "lesen" => ("freigaben-lesen", false),
        "setzen" => ("freigaben-schreiben", true),
        _ => return fehler(404, "nicht gefunden"),
    };
    if !schreibrecht_vergeben(m, recht) {
        return fehler(403, &format!("kein Modul hat das Recht '{recht}'"));
    }
    if nur_post != (a.methode == "POST") {
        return fehler(405, "Methode nicht erlaubt");
    }
    match was {
        "lesen" => json_antwort(
            200,
            json!({
                "ok": true,
                "werkzeuge": crate::freigaben::WERKZEUGE,
                "jetzt": jetzt_s(),
                "freigaben": crate::freigaben::laden(&z.stand.daten),
            }),
        ),
        "setzen" => {
            let v: Value = match serde_json::from_slice(a.body) {
                Ok(v @ Value::Object(_)) => v,
                _ => return fehler(400, "kein JSON-Objekt"),
            };
            let Some(name) = v["werkzeug"].as_str() else {
                return fehler(400, "Feld \"werkzeug\" fehlt");
            };
            let wert = v.get("wert").cloned().unwrap_or(Value::Null);
            // Dieselbe Regel wie ueberall: der Dienst entscheidet, was gilt.
            // `annehmen`/`verwerfen` gehen mit -- ein Vorschlag wird ueber
            // denselben Schreiber entschieden wie der Modus (14.11.).
            let a2 = json!({
                "op": "freigabe_setzen",
                "werkzeug": name,
                "wert": wert,
                "annehmen": v.get("annehmen").cloned().unwrap_or(Value::Null),
                "verwerfen": v.get("verwerfen").cloned().unwrap_or(Value::Null),
            });
            let r = crate::dienst::antworten(&a2, &z.stand);
            if r["ok"] == true {
                json_antwort(200, r)
            } else {
                fehler(400, &format!("{}", r["fehler"]["text"].as_str().unwrap_or("abgelehnt")))
            }
        }
        _ => fehler(404, "nicht gefunden"),
    }
}

fn chat_api(z: &Zustand, a: &Anfrage, was: &str) -> Antwort {    // Das Recht steht im Manifest; das Gateway reicht nur durch, was eingetragen ist.
    let (m, _) = module_erkennen(z.modul_dir.as_deref(), z.modul_freigaben.as_deref());
    if !hat_recht(&m, "chat", "chat") {
        return fehler(403, "Modul chat hat das Recht 'chat' nicht");
    }
    match (a.methode, was) {
        ("POST", "senden") => {
            let v: Value = match serde_json::from_slice(a.body) {
                Ok(v) => v,
                Err(_) => return fehler(400, "kein JSON"),
            };
            let text = v["text"].as_str().unwrap_or("").trim();
            if text.is_empty() {
                return fehler(400, "text fehlt");
            }
            // Immer an `haupt`. Eine andere Sitzung wird vom Dienst umgeleitet (5s).
            let sid = v["sitzung"].as_str().unwrap_or("haupt");
            // Die Wahl (Anbieter/Modell/Denkstufe) ist ein Zustand der Sitzung,
            // nicht des Fensters (14.11.). Was das Fenster mitschickt, gilt;
            // schickt es nichts, gilt die gespeicherte Wahl aus `wahl.json`.
            let mut anfrage = json!({"op": "frage", "tuer": "web", "text": text,
                                     "sitzung": sid, "ref": ""});
            let gespeichert = crate::daten::wahl_laden(&z.stand.daten)
                .map(|w| crate::daten::chat_wahl(&w))
                .unwrap_or_else(|_| json!({}));
            let wahl = wahl_fuer_frage(&v, &gespeichert);
            for feld in ["anbieter", "modell", "denken"] {
                if let Some(w) = wahl[feld].as_str().filter(|s| !s.is_empty()) {
                    anfrage[feld] = json!(w);
                }
            }
            match sitzung::anfragen(&z.sitzung_socket, &anfrage) {
                Ok(r) => json_antwort(200, json!({"ok": true, "umgeleitet": r["umgeleitet"] == true})),
                Err(e) => fehler(502, &format!("Sitzung nicht erreichbar: {e}")),
            }
        }
        // Eigene Befehle als Dateien (<heim>/befehle/*.md, 21.12.2026).
        ("GET", "befehle") => {
            match sitzung::anfragen(&z.sitzung_socket, &json!({"op": "befehle"})) {
                Ok(r) => json_antwort(200, r),
                Err(e) => fehler(502, &format!("Sitzung nicht erreichbar: {e}")),
            }
        }
        // !-Shell-Durchgriff (OpenCode-Muster, 21.12.2026): ein Befehl aus
        // der Eingabe läuft über das Werkzeug run_command des Dienstes.
        ("POST", "shell") => {
            let v: Value = match serde_json::from_slice(a.body) {
                Ok(v) => v,
                Err(_) => return fehler(400, "kein JSON"),
            };
            let befehl = v["command"].as_str().unwrap_or("").trim();
            if befehl.is_empty() {
                return fehler(400, "command fehlt");
            }
            match sitzung::anfragen(&z.sitzung_socket,
                                    &json!({"op": "shell", "befehl": befehl})) {
                Ok(r) => json_antwort(200, r),
                Err(e) => fehler(502, &format!("Sitzung nicht erreichbar: {e}")),
            }
        }
        // Datei-Vorschläge für die @-Referenz im Chat (20.12.2026): der
        // Dienst listet unter seinem Heim, das Gateway reicht nur durch.
        ("GET", "dateien") => {
            let q = query_wert(a.query, "q").unwrap_or_default();
            match sitzung::anfragen(&z.sitzung_socket, &json!({"op": "dateien", "q": q})) {
                Ok(r) => json_antwort(200, r),
                Err(e) => fehler(502, &format!("Sitzung nicht erreichbar: {e}")),
            }
        }
        // Verlauf mechanisch verdichten (Befehl /verdichten, Agent._compact
        // auf Zuruf — mechanisch, mit Verweis auf verlauf.jsonl).
        ("POST", "verdichte") => {
            match sitzung::anfragen(&z.sitzung_socket, &json!({"op": "verdichte"})) {
                Ok(r) => json_antwort(200, r),
                Err(e) => fehler(502, &format!("Sitzung nicht erreichbar: {e}")),
            }
        }
        // Kontextfüllstand für die Anzeige im Chat (Schätzung; die Rechnung
        // steht im Dienst, Session.kontext).
        ("GET", "kontext") => {
            match sitzung::anfragen(&z.sitzung_socket, &json!({"op": "kontext"})) {
                Ok(r) => json_antwort(200, r),
                Err(e) => fehler(502, &format!("Sitzung nicht erreichbar: {e}")),
            }
        }
        // Verlauf verdichten (Befehl /compact): In-Context-Wörterbuch (LTSC,
        // verlustfrei). Die Rechnung selbst steht im Dienst (Session.
        // verdichten) — das Gateway reicht nur durch.
        ("POST", "verdichten") => {
            match sitzung::anfragen(&z.sitzung_socket, &json!({"op": "verdichten"})) {
                Ok(r) => json_antwort(200, r),
                Err(e) => fehler(502, &format!("Sitzung nicht erreichbar: {e}")),
            }
        }
        ("GET", "strom") => {
            let seit = query_wert(a.query, "seit").and_then(|s| s.parse().ok()).unwrap_or(0u64);
            let frist = if query_wert(a.query, "warten").as_deref() == Some("0") { Duration::ZERO } else { POLL };
            let ev = z.strom.seit(seit, frist);
            json_antwort(200, json!({"ok": true, "ereignisse": ev.iter().map(ereignis_json).collect::<Vec<_>>()}))
        }
        // Was im Chat waehlbar ist (14.11.): je Anbieter die drei Rubriken
        // `chat` / `spezial` / `unbekannt`. Die Einstufung kommt aus dem
        // gemessenen Katalog, nicht aus dem Namen des Modells.
        ("GET", "auswahl") => {
            let mut r = crate::dienst::antworten(&json!({"op": "modelle_auswahl"}), &z.stand);
            // Die geltende Wahl liegt bei der Sitzung (wahl.json, 5h): die
            // Oberflaeche zeigt sie beim Oeffnen, statt leer zu starten.
            if let Ok(w) = crate::daten::wahl_laden(&z.stand.daten) {
                r["wahl"] = crate::daten::chat_wahl(&w);
            }
            json_antwort(200, r)
        }
        // Die Wahl setzen (oder mit leerem Wert loeschen). Sie gehoert der
        // Sitzung, nicht dem Fenster -- dieselbe Ablage wie Telegram und CLI.
        ("POST", "wahl") => {
            let v: Value = match serde_json::from_slice(a.body) {
                Ok(v) => v,
                Err(_) => return fehler(400, "kein JSON"),
            };
            let mut gesetzt = Vec::new();
            for feld in ["anbieter", "modell", "denken"] {
                let Some(wert) = v.get(feld) else { continue };
                let r = crate::dienst::antworten(
                    &json!({"op": "wahl_feld_setzen", "feld": feld, "wert": wert}),
                    &z.stand,
                );
                if r["ok"] != true {
                    let text = r["fehler"]["text"].as_str().unwrap_or("abgelehnt");
                    return fehler(400, &format!("{feld}: {text}"));
                }
                gesetzt.push(feld);
            }
            if gesetzt.is_empty() {
                return fehler(400, "kein Feld (anbieter, modell, denken)");
            }
            let w = crate::daten::wahl_laden(&z.stand.daten)
                .map(|w| crate::daten::chat_wahl(&w))
                .unwrap_or_else(|_| json!({}));
            json_antwort(200, json!({"ok": true, "gesetzt": gesetzt, "wahl": w}))
        }
        // Neuer Chat und Archivieren (Regel "Sitzungen sind Themen",
        // 09.12.2026). Die HANDLUNG entscheidet der Nutzer im Chat -- der
        // Agent darf sie nur vorschlagen (kein Werkzeug dafuer). Beide Wege
        // geben den Titel mit; fehlt er, setzt ihn der Agent aus dem ersten
        // Satz, sobald einer kommt.
        ("POST", "neu") => {
            let v: Value = serde_json::from_slice(a.body).unwrap_or_else(|_| json!({}));
            let titel = v["titel"].as_str().unwrap_or("").trim().to_string();
            let mut anfrage = json!({"op": "neu", "tuer": "web"});
            if !titel.is_empty() {
                if titel.chars().count() > 80 {
                    return fehler(400, "titel zu lang (hoechstens 80 Zeichen)");
                }
                anfrage["titel"] = json!(titel);
            }
            match sitzung::anfragen(&z.sitzung_socket, &anfrage) {
                Ok(r) if r["ok"].as_bool() == Some(true) => json_antwort(200, r),
                Ok(r) => fehler(409, r["fehler"].as_str().unwrap_or("nicht angelegt")),
                Err(e) => fehler(502, &format!("Sitzung nicht erreichbar: {e}")),
            }
        }
        ("POST", "archivieren") => {
            match sitzung::anfragen(&z.sitzung_socket,
                                    &json!({"op": "archivieren", "tuer": "web"})) {
                Ok(r) if r["ok"].as_bool() == Some(true) => json_antwort(200, r),
                Ok(r) => fehler(409, r["fehler"].as_str().unwrap_or("nicht archiviert")),
                Err(e) => fehler(502, &format!("Sitzung nicht erreichbar: {e}")),
            }
        }
        ("GET", "sitzungen") => match sitzung::anfragen(&z.sitzung_socket, &json!({"op": "sitzungen"})) {
            Ok(r) => json_antwort(200, r),
            Err(e) => fehler(502, &format!("Sitzung nicht erreichbar: {e}")),
        },
        ("GET", "lesen") => {
            let sid = query_wert(a.query, "sitzung").unwrap_or_default();
            if sid.is_empty() || !sid.bytes().all(|b| b.is_ascii_alphanumeric() || b == b'-' || b == b'_' || b == b'.') {
                return fehler(400, "sitzung fehlt oder ungueltig");
            }
            // `vor` holte bisher niemand; die Oberflaeche braucht es, um beim
            // Hochscrollen rueckwaerts nachzuladen (14.11.).
            let max: u64 = query_wert(a.query, "max").and_then(|s| s.parse().ok()).unwrap_or(200).clamp(1, 500);
            let vor: u64 = query_wert(a.query, "vor").and_then(|s| s.parse().ok()).unwrap_or(0);
            match sitzung::anfragen(&z.sitzung_socket, &json!({
                "op": "lesen", "sitzung": sid, "max": max, "vor": vor
            })) {
                Ok(r) => json_antwort(200, r),
                Err(e) => fehler(502, &format!("Sitzung nicht erreichbar: {e}")),
            }
        }
        _ => fehler(404, "nicht gefunden"),
    }
}

/// Die Wahl, die mit einer Frage der Web-Tuer geht: was das Fenster
/// mitschickt, sonst was als Wahl der Sitzung gespeichert ist (`wahl.json`).
/// Leer im Fenster heisst nicht "loeschen", sondern "nimm, was gilt" -- das
/// Fenster kennt die Wahl beim Oeffnen, ein zweites Geraet aber nicht. Rein.
fn wahl_fuer_frage(koerper: &Value, gespeichert: &Value) -> Value {
    let wert = |q: &Value, k: &str| q[k].as_str().map(str::trim).filter(|s| !s.is_empty()).map(String::from);
    let mut w = json!({});
    for feld in ["anbieter", "modell", "denken"] {
        if let Some(x) = wert(koerper, feld).or_else(|| wert(gespeichert, feld)) {
            w[feld] = json!(x);
        }
    }
    w
}

// --- Betrieb --------------------------------------------------------------

/// Was die Umgebung ueber die Web-Oberflaeche sagt.
#[derive(Debug, PartialEq)]
pub enum Konfig {
    Falsch(String),
    Bereit { hash: String, adresse: String },
}

/// Wo das erste Passwort liegt, wenn die `.env` keines nennt.
fn hash_datei(p: &crate::daten::Pfade) -> PathBuf {
    p.state.join("web").join("passwort-hash")
}

/// Den Hash aus der Ablage der Oberflaeche lesen (leer, wenn keiner da ist).
fn gespeicherter_hash(p: &crate::daten::Pfade) -> Option<String> {
    let t = std::fs::read_to_string(hash_datei(p)).ok()?;
    let t = t.trim().to_string();
    if t.is_empty() || !hash_gueltig(&t) {
        return None;
    }
    Some(t)
}

/// Den Hash ablegen (0600, atomar). Prueft die Laenge, nicht nur den Exitcode.
fn hash_ablegen(p: &crate::daten::Pfade, hash: &str) -> Result<(), String> {
    let f = hash_datei(p);
    if let Some(d) = f.parent() {
        std::fs::create_dir_all(d).map_err(|e| format!("{} nicht anlegbar: {e}", d.display()))?;
    }
    let mut text = hash.as_bytes().to_vec();
    text.push(b'\n');
    crate::daten::atomar_schreiben(&f, &text, 0o600)
}

/// `CHIMERA_WEB_PASSWORT_HASH` leer heisst **nicht** mehr „aus", sondern
/// „Einrichtungsbetrieb" (Fassung 14.11., Entscheidung smilez): Die
/// Oberflaeche startet und zeigt nur die Seite zum Anlegen des ersten
/// Passworts -- und die nur mit dem Einmal-Code aus dem Protokoll.
/// Gesetzt, aber kein gueltiger Hash: Fehlkonfiguration.
pub fn konfig_aus(hash: Option<&str>, port: Option<&str>, bind: Option<&str>) -> Konfig {
    let h = hash.map(str::trim).unwrap_or("");
    if !h.is_empty() && !hash_gueltig(h) {
        return Konfig::Falsch("CHIMERA_WEB_PASSWORT_HASH hat nicht die Form pbkdf2-sha256$N$SALZ$HASH (chimera-gateway --passwort-hash).".into());
    }
    let p = match port.map(str::trim).filter(|s| !s.is_empty()) {
        None => PORT_VORGABE,
        Some(s) => match s.parse::<u16>() {
            Ok(p) if p > 0 => p,
            _ => return Konfig::Falsch(format!("CHIMERA_WEB_PORT '{s}' ist keine Portnummer.")),
        },
    };
    let b = bind.map(str::trim).filter(|s| !s.is_empty()).unwrap_or("0.0.0.0");
    Konfig::Bereit { hash: h.to_string(), adresse: format!("{b}:{p}") }
}

pub fn konfig() -> Konfig {
    let env_hash = std::env::var("CHIMERA_WEB_PASSWORT_HASH").ok();
    let aus_env = env_hash.as_deref().map(str::trim).unwrap_or("");
    // Die .env gewinnt (der Installer schreibt sie); sonst gilt, was die
    // Oberflaeche beim ersten Anmelden abgelegt hat.
    let hash = if !aus_env.is_empty() {
        Some(aus_env.to_string())
    } else {
        gespeicherter_hash(&crate::daten::Pfade::aus_umgebung())
    };
    konfig_aus(
        hash.as_deref(),
        std::env::var("CHIMERA_WEB_PORT").ok().as_deref(),
        std::env::var("CHIMERA_WEB_BIND").ok().as_deref(),
    )
}

/// Dem Strom der Hauptsitzung zuhoeren und in den Puffer legen; bei Abbruch
/// mit der letzten Nummer neu anmelden (nichts doppelt, nichts verloren).
fn strom_halten(sock: PathBuf, strom: Arc<Strom>) {
    let mut seit = 0u64;
    let mut pause = 1u64;
    loop {
        let vorher = seit;
        let s = strom.clone();
        let r = sitzung::hoeren(&sock, &mut seit, |e| s.ein(e.clone()));
        if seit > vorher {
            pause = 1;
        }
        if let Err(e) = r {
            melden(Stufe::Warnung, &format!("Web: Sitzungsstrom: {e}; neuer Versuch in {pause} s."));
        }
        std::thread::sleep(Duration::from_secs(pause));
        pause = (pause * 2).min(30);
    }
}

/// Gehoert die Quelladresse zum eigenen Netz? Loopback, private (RFC 1918),
/// Link-Local und IPv6-ULA ja; alles andere (oeffentlich) nein. IPv4 in
/// IPv6-Schreibweise wird als IPv4 beurteilt.
pub fn ip_im_lan(ip: std::net::IpAddr) -> bool {
    use std::net::IpAddr;
    match ip {
        IpAddr::V4(a) => a.is_loopback() || a.is_private() || a.is_link_local(),
        IpAddr::V6(a) => match a.to_ipv4_mapped() {
            Some(v4) => ip_im_lan(IpAddr::V4(v4)),
            None => a.is_loopback() || (a.segments()[0] & 0xfe00) == 0xfc00 || (a.segments()[0] & 0xffc0) == 0xfe80,
        },
    }
}

fn kopf(name: &str, wert: &str) -> tiny_http::Header {
    tiny_http::Header::from_bytes(name.as_bytes(), wert.as_bytes()).expect("Kopf")
}

fn bedienen(z: &Zustand, mut req: tiny_http::Request) {
    if z.nur_lan {
        // Ohne erkennbare Quelladresse wird nicht bedient (Verdachtsfall, kein Durchlass).
        let im_lan = req.remote_addr().map(|a| ip_im_lan(a.ip())).unwrap_or(false);
        if !im_lan {
            melden(Stufe::Warnung, &format!("Web: Anfrage von ausserhalb des eigenen Netzes abgewiesen ({}).", req.remote_addr().map(|a| a.ip().to_string()).unwrap_or_else(|| "?".into())));
            let _ = req.respond(tiny_http::Response::from_string("nur im eigenen Netz").with_status_code(403));
            return;
        }
    }
    let methode = req.method().as_str().to_string();
    let url = req.url().to_string();
    let (pfad, query) = url.split_once('?').unwrap_or((url.as_str(), ""));
    let (pfad, query) = (pfad.to_string(), query.to_string());
    let hole = |n: &str| {
        req.headers()
            .iter()
            .find(|h| h.field.as_str().as_str().eq_ignore_ascii_case(n))
            .map(|h| h.value.as_str().to_string())
            .unwrap_or_default()
    };
    let cookie = hole("Cookie");
    let marke = hole("X-Chimera");
    let mut body = Vec::new();
    let _ = req.as_reader().take(MAX_BODY).read_to_end(&mut body);
    let a = Anfrage { methode: &methode, pfad: &pfad, query: &query, cookie: &cookie, marke: &marke, body: &body };
    let r = behandle(z, &a);
    let mut resp = tiny_http::Response::from_data(r.body)
        .with_status_code(r.status)
        .with_header(kopf("Content-Type", &r.typ))
        .with_header(kopf("Cache-Control", "no-store"))
        .with_header(kopf("X-Content-Type-Options", "nosniff"))
        .with_header(kopf("X-Frame-Options", "SAMEORIGIN"))
        .with_header(kopf(
            "Content-Security-Policy",
            "default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:",
        ));
    if let Some(c) = r.cookie {
        resp = resp.with_header(kopf("Set-Cookie", &c));
    }
    let _ = req.respond(resp);
}

/// Server binden und bedienen (Hintergrund). Gibt die gebundene Adresse zurueck.
pub fn starten(hash: String, adresse: &str, z_modul: Option<PathBuf>, sitzung_socket: PathBuf) -> Result<String, String> {
    starten_mit(hash, adresse, z_modul, None, sitzung_socket)
}

/// Wie `starten`, zusaetzlich mit der Ablage der Modul-Freigaben (5v, Punkt 2).
pub fn starten_mit(hash: String, adresse: &str, z_modul: Option<PathBuf>, z_modul_freigabe: Option<PathBuf>, sitzung_socket: PathBuf) -> Result<String, String> {
    let server = tiny_http::Server::http(adresse).map_err(|e| format!("{adresse}: {e}"))?;
    let gebunden = server.server_addr().to_string();
    let server = Arc::new(server);
    let strom = Strom::neu();
    {
        let (s, st) = (sitzung_socket.clone(), strom.clone());
        std::thread::Builder::new().name("web-strom".into()).spawn(move || strom_halten(s, st)).map_err(|e| e.to_string())?;
    }
    let mut zs = Zustand::neu(hash, z_modul, sitzung_socket, strom);
    zs.nur_lan = std::env::var("CHIMERA_WEB_LAN_NUR").map(|v| v.trim() != "0").unwrap_or(true);
    // Wo die Dienste nachgelegter Module lauschen (DESIGN 5v, Punkt 4).
    // Eine Konvention, kein Manifest-Feld: ein Modul darf sein Ziel nicht
    // selbst waehlen -- der Sitzungs-Socket liegt im selben Dateisystem.
    zs.modul_sockets = std::env::var("CHIMERA_MODUL_SOCKET_DIR")
        .ok()
        .map(|d| PathBuf::from(d.trim()))
        .filter(|d| !d.as_os_str().is_empty());
    // Freigaben aus der Konfiguration neben dem Modulverzeichnis.
    zs.modul_freigaben = z_modul_freigabe;
    let z = Arc::new(zs);
    // Mehrere Arbeiter: ein wartender Long-Poll darf die anderen nicht aufhalten.
    for i in 0..6 {
        let (srv, z) = (server.clone(), z.clone());
        std::thread::Builder::new()
            .name(format!("web-{i}"))
            .spawn(move || {
                while let Ok(req) = srv.recv() {
                    bedienen(&z, req);
                }
            })
            .map_err(|e| e.to_string())?;
    }
    Ok(gebunden)
}

/// Wo die Freigaben nachgelegter Module liegen (DESIGN 5v, Punkt 2).
///
/// Vorgabe `config/module/freigaben.json` neben dem Modulverzeichnis -- die
/// Ablage gehoert zum Modul, nicht zum Gateway-Zustand. Ohne Modulverzeichnis
/// gibt es keine nachgelegten Module, also auch keine Freigaben.
pub fn freigabe_datei(z_modul: Option<&Path>) -> Option<PathBuf> {
    if let Ok(p) = std::env::var("CHIMERA_MODUL_FREIGABEN") {
        let p = p.trim();
        if !p.is_empty() {
            return Some(PathBuf::from(p));
        }
    }
    z_modul.map(|d| d.join("freigaben.json"))
}

pub fn modul_verzeichnis() -> Option<PathBuf> {
    match std::env::var("CHIMERA_WEB_MODULE") {
        Ok(p) if !p.trim().is_empty() => Some(PathBuf::from(p.trim())),
        _ => {
            let p = PathBuf::from("/opt/chimera/web/module");
            p.is_dir().then_some(p)
        }
    }
}

#[cfg(test)]
mod tests;
