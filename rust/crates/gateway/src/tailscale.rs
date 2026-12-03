//! Tailscale lesen — **nur anzeigen, nie steuern** (DESIGN, „Fernausführung",
//! Abschnitt „Tailscale/Headscale").
//!
//! **Warum hier und nicht im Netzweg:** `tailscaled` braucht TUN und root und
//! läuft deshalb auf Betriebssystem-Ebene, nicht im Gateway. Chimera spricht
//! das Tailscale-Protokoll **nicht** selbst — das wäre derselbe Netzweg, den
//! die Fernausführung gerade aus dem Gateway herausgehalten hat. Gelesen wird
//! ausschließlich die **LocalAPI** über den Unix-Socket
//! (`/var/run/tailscale/tailscaled.sock`), und ausschließlich `GET`.
//!
//! **Opt-in:** Fehlt der Socket, ist das kein Fehler, sondern der Normalfall —
//! Tailscale ist eine Zutat, die der Nutzer dazunimmt. Die Zeile sagt das
//! dann im Klartext, statt „unbekannt" zu behaupten.

use std::io::{Read, Write};
use std::os::unix::net::UnixStream;
use std::time::{Duration, Instant};

use crate::status::{Stufe, Zeile};

/// Der LocalAPI-Socket, wie ihn das Paket anlegt.
pub const SOCKET: &str = "/var/run/tailscale/tailscaled.sock";

/// Wie lange eine Antwort gilt. Der Netzzustand ändert sich selten; die
/// Statusseite fragt alle 3 s.
const FRIST: Duration = Duration::from_secs(60);

/// Antwort des LocalAPI auf `GET /localapi/v0/status`, so weit wir sie lesen.
#[derive(Debug, Default, PartialEq)]
pub struct Zustand {
    /// `Running`, `Stopped`, `NeedsLogin`, `NeedsMachineAuth` …
    pub backend: String,
    pub hostname: String,
    pub adressen: Vec<String>,
    pub peers_gesamt: usize,
    pub peers_online: usize,
}

/// Den Status holen: erst verbinden, dann eine **einzige** Anfrage.
/// `Err` nennt den Grund im Klartext (die Zeile zeigt ihn).
pub fn holen(socket: &str) -> Result<Zustand, String> {
    let mut s = UnixStream::connect(socket).map_err(|e| format!("{socket}: {e}"))?;
    let _ = s.set_read_timeout(Some(Duration::from_secs(5)));
    let _ = s.set_write_timeout(Some(Duration::from_secs(5)));
    // `GET` und sonst nichts: Die LocalAPI kann auch ändern (POST) — was hier
    // steht, darf das nicht können. Der **Host-Kopf muss `local-tailscaled.sock`
    // sein**: mit `localhost` antwortet die LocalAPI 403, und das sah am 13.11.
    // wie ein Rechteproblem aus (es war die Anfrage).
    let anfrage = "GET /localapi/v0/status HTTP/1.1\r\nHost: local-tailscaled.sock\r\nConnection: close\r\n\r\n";
    s.write_all(anfrage.as_bytes()).map_err(|e| format!("schreiben: {e}"))?;
    let mut roh = Vec::new();
    s.read_to_end(&mut roh).map_err(|e| format!("lesen: {e}"))?;
    let text = String::from_utf8_lossy(&roh);
    let (kopf, rumpf) = text.split_once("\r\n\r\n").ok_or("keine HTTP-Antwort")?;
    if !kopf.starts_with("HTTP/1.") {
        return Err("keine HTTP-Antwort".into());
    }
    let status: u16 = kopf
        .split_whitespace()
        .nth(1)
        .and_then(|n| n.parse().ok())
        .ok_or("kein Statuscode")?;
    if status != 200 {
        return Err(format!("LocalAPI antwortet {status}"));
    }
    let rumpf = if kopf.to_ascii_lowercase().contains("transfer-encoding: chunked") {
        entschunkeln(rumpf).ok_or("unlesbare Teilstuecke")?
    } else {
        rumpf.to_string()
    };
    let v: serde_json::Value = serde_json::from_str(rumpf.trim()).map_err(|e| format!("kein JSON: {e}"))?;
    Ok(aus_json(&v))
}

/// Aus der LocalAPI-Antwort das, was angezeigt wird. Bewusst **kein** ganzer
/// Durchstich: Der Status enthält Schlüssel, Adressen und Peer-Daten, die
/// niemand auf einer Statusseite braucht.
pub fn aus_json(v: &serde_json::Value) -> Zustand {
    let mut z = Zustand {
        backend: v["BackendState"].as_str().unwrap_or("unbekannt").to_string(),
        hostname: v["Self"]["HostName"].as_str().unwrap_or("").to_string(),
        ..Zustand::default()
    };
    if let Some(a) = v["Self"]["TailscaleIPs"].as_array() {
        z.adressen = a.iter().filter_map(|x| x.as_str()).map(str::to_string).collect();
    }
    if let Some(p) = v["Peer"].as_object() {
        z.peers_gesamt = p.len();
        z.peers_online = p.values().filter(|x| x["Online"].as_bool() == Some(true)).count();
    }
    z
}

/// `Transfer-Encoding: chunked` auflösen (die LocalAPI benutzt es).
fn entschunkeln(t: &str) -> Option<String> {
    let mut aus = String::new();
    let mut rest = t;
    loop {
        let (zeile, danach) = rest.split_once("\r\n")?;
        let groesse = usize::from_str_radix(zeile.trim(), 16).ok()?;
        if groesse == 0 {
            return Some(aus);
        }
        if danach.len() < groesse {
            return None;
        }
        aus.push_str(&danach[..groesse]);
        rest = danach[groesse..].strip_prefix("\r\n")?;
    }
}

/// Die Zeile für die Statusseite.
pub fn zeile(socket: &str) -> Zeile {
    let basis = |text: String, stufe: Stufe| Zeile {
        id: "tailnet".into(),
        gruppe: "Netz",
        titel: "Tailnet".into(),
        text,
        wert: None,
        einheit: "",
        anteil: None,
        stufe,
    };
    if !std::path::Path::new(socket).exists() {
        // Opt-in: nicht installiert ist kein Fehler.
        return basis("nicht eingerichtet (tailscaled läuft hier nicht)".into(), Stufe::Unbekannt);
    }
    match holen(socket) {
        Ok(z) => {
            let stufe = match z.backend.as_str() {
                "Running" => Stufe::Ok,
                "Stopped" => Stufe::Unbekannt,
                _ => Stufe::Warnung,
            };
            let ip = z.adressen.first().cloned().unwrap_or_default();
            // **Klartext statt Rohzustand** (smilez, 30.11.2026): „Stopped
            // chimera-pi" liest sich, als sei das GERAET gestoppt -- gemeint
            // ist das Tailnet, der Name ist nur der Knotenname. Dieselbe
            // Formulierung wie im Reiter „Netz" (netz.js), damit beide
            // Stellen dasselbe sagen.
            let knoten = if z.hostname.is_empty() { String::new() } else { format!(" (Knoten {})", z.hostname) };
            let text = if z.backend == "Running" {
                let ip = if ip.is_empty() { String::new() } else { format!(" {ip}") };
                if z.peers_gesamt > 0 {
                    format!("Tailnet an{knoten}{ip} · {}/{} Peers online", z.peers_online, z.peers_gesamt)
                } else {
                    format!("Tailnet an{knoten}{ip}")
                }
            } else if z.backend == "Stopped" {
                // Im ausgeschalteten Zustand meldet tailscaled die zuletzt
                // gesehenen Peers -- eine Zahl ohne Verbindung liest sich wie
                // eine Verbindung. Deshalb hier keine Peer-Zahl.
                format!("Tailnet aus{knoten}")
            } else {
                format!("{}{knoten}", z.backend)
            };
            basis(text, stufe)
        }
        Err(e) => basis(format!("nicht lesbar: {e}"), Stufe::Warnung),
    }
}

/// **Steuern** — den Netzzugang an- und abschalten.
///
/// Warum über das Programm und nicht über die LocalAPI: Ein `POST` auf
/// `/localapi/v0/prefs` ersetzt Einstellungen; schickte man nur
/// `WantRunning`, könnte alles andere auf Vorgaben zurückfallen. `tailscale
/// up`/`down` liest die Einstellungen, ändert genau das Nötige und schreibt
/// sie zurück — dieselbe Handlung, die der Nutzer auf der Kommandozeile
/// macht, und die einzige, die Tailscale selbst als Schnittstelle zusagt.
///
/// Das Gateway darf das, weil es als **`operator`** eingetragen ist
/// (`tailscale set --operator=chimera-gateway`, Entscheidung smilez 13.11.).
/// Der Aufruf hängt trotzdem an der **Freigabe** `tailscale` — ein Knopf,
/// der den Netzzugang abschaltet, gehört nicht immer an.
pub fn steuern(aktion: &str) -> Result<String, String> {
    let (programm_args, was) = match aktion {
        "an" => (vec!["up"], "eingeschaltet"),
        "aus" => (vec!["down"], "ausgeschaltet"),
        "status" => (vec!["status"], "abgefragt"),
        andere => {
            return Err(format!(
                "Aktion \"{andere}\" gibt es nicht (an, aus, status)."
            ))
        }
    };
    let ausgabe = std::process::Command::new("tailscale")
        .args(&programm_args)
        .stdin(std::process::Stdio::null())
        .output()
        .map_err(|e| format!("tailscale laesst sich nicht starten: {e}"))?;
    let text = String::from_utf8_lossy(&ausgabe.stdout).trim().to_string();
    let fehler = String::from_utf8_lossy(&ausgabe.stderr).trim().to_string();
    if !ausgabe.status.success() {
        return Err(if fehler.is_empty() { format!("tailscale {} endete mit {:?}", programm_args.join(" "), ausgabe.status.code()) } else { fehler });
    }
    Ok(if text.is_empty() { format!("Tailnet {was}.") } else { text })
}

// --- Authkey: eintragen, verbinden, nie anzeigen -------------------------
//
// **Warum ueberhaupt:** Ein Authkey ist ein Geheimnis wie der GitHub-Token und
// das SSH-Passwort -- er darf nicht im Chat und nicht im Verlauf landen.
// Deshalb derselbe Weg: eigene Ablage (`config/geheim/tailscale/authkey`,
// 0600), und die Oberflaeche erfaehrt nur, OB einer hinterlegt ist.
//
// **Warum hier und nicht ueber eine Bruecke:** `tailscaled` laeuft als root,
// aber das Gateway ist als **Operator** eingetragen (`"OperatorUser":
// "chimera-gateway"`, am 29.11.2026 in `tailscale debug prefs` gemessen). Damit
// darf es `up`/`down` selbst rufen -- genau wie das Ein-/Ausschalten, das seit
// 13.11. so laeuft.

/// Wo der Authkey liegt (relativ zur Konfiguration).
pub fn schluessel_pfad(p: &crate::daten::Pfade) -> std::path::PathBuf {
    p.config.join("geheim").join("tailscale").join("authkey")
}

/// Ist ein Authkey hinterlegt? **Nie** der Wert.
pub fn schluessel_da(p: &crate::daten::Pfade) -> bool {
    schluessel_lesen(p).is_some()
}

/// Den Authkey lesen -- nur fuer `verbinden`, nie fuer eine Anzeige.
pub fn schluessel_lesen(p: &crate::daten::Pfade) -> Option<String> {
    let t = std::fs::read_to_string(schluessel_pfad(p)).ok()?;
    let t = t.trim().to_string();
    (!t.is_empty()).then_some(t)
}

/// Den Authkey ablegen. Gibt **nichts** vom Wert zurueck.
pub fn schluessel_setzen(p: &crate::daten::Pfade, wert: &str) -> Result<(), String> {
    let wert = wert.trim();
    if wert.is_empty() {
        return Err("Der Authkey ist leer.".into());
    }
    if wert.len() > 200 {
        return Err(format!(
            "Der Authkey ist zu lang ({} Zeichen, Grenze 200).",
            wert.len()
        ));
    }
    if wert.chars().any(|c| c.is_whitespace() || c.is_control()) {
        return Err("Der Authkey enthaelt Leerzeichen oder Steuerzeichen -- beim Kopieren mitgenommen?".into());
    }
    let pfad = schluessel_pfad(p);
    if let Some(dir) = pfad.parent() {
        std::fs::create_dir_all(dir).map_err(|e| format!("{}: {e}", dir.display()))?;
    }
    crate::daten::atomar_schreiben(&pfad, (wert.to_string() + "\n").as_bytes(), 0o600)
        .map_err(|e| format!("{}: {e}", pfad.display()))?;
    gemein::protokoll::melden(gemein::protokoll::Stufe::Info, "Tailscale: Authkey abgelegt.");
    Ok(())
}

/// Den Authkey loeschen. Gibt zurueck, ob es etwas zu loeschen gab.
pub fn schluessel_loeschen(p: &crate::daten::Pfade) -> Result<bool, String> {
    let pfad = schluessel_pfad(p);
    if !pfad.is_file() {
        return Ok(false);
    }
    std::fs::remove_file(&pfad).map_err(|e| format!("{}: {e}", pfad.display()))?;
    gemein::protokoll::melden(gemein::protokoll::Stufe::Info, "Tailscale: Authkey geloescht.");
    Ok(true)
}

/// Mit dem hinterlegten Authkey verbinden (ggf. mit eigenem Login-Server).
///
/// Der Schluessel geht ueber **`TS_AUTHKEY`** an den Prozess, nicht ueber die
/// Kommandozeile: `ps` wuerde ihn sonst jedem zeigen (dieselbe Regel wie beim
/// GitHub-Token ueber `GIT_ASKPASS`).
pub fn verbinden(p: &crate::daten::Pfade, login_server: Option<&str>) -> Result<String, String> {
    let key = schluessel_lesen(p)
        .ok_or("Kein Tailscale-Authkey hinterlegt -- im Reiter \"Netz\" eintragen.")?;
    let mut cmd = std::process::Command::new("tailscale");
    cmd.arg("up")
        .env("TS_AUTHKEY", key)
        .stdin(std::process::Stdio::null());
    if let Some(ls) = login_server.map(str::trim).filter(|s| !s.is_empty()) {
        if !(ls.starts_with("http://") || ls.starts_with("https://")) {
            return Err("Der Login-Server braucht eine Adresse mit http:// oder https://.".into());
        }
        if ls.chars().any(|c| c.is_whitespace() || c.is_control()) {
            return Err("Der Login-Server enthaelt Leerzeichen oder Steuerzeichen.".into());
        }
        cmd.arg(format!("--login-server={ls}"));
    }
    let ausgabe = cmd
        .output()
        .map_err(|e| format!("tailscale laesst sich nicht starten: {e}"))?;
    let text = String::from_utf8_lossy(&ausgabe.stdout).trim().to_string();
    let fehler = String::from_utf8_lossy(&ausgabe.stderr).trim().to_string();
    if !ausgabe.status.success() {
        // Der Text von tailscale sagt oft schon, was fehlt (abgelaufen,
        // falscher Server) -- er geht unveraendert weiter.
        return Err(if fehler.is_empty() {
            format!("tailscale up endete mit {:?}", ausgabe.status.code())
        } else {
            fehler
        });
    }
    Ok(if text.is_empty() {
        "Mit dem Tailnet verbunden.".to_string()
    } else {
        text
    })
}

/// Sonde für die Statusseite — mit Frist, damit nicht alle 3 s ein
/// Socket-Aufruf nötig ist.
pub struct Tailnet {
    socket: String,
    stand: std::sync::Mutex<Option<(Instant, Zeile)>>,
}

impl Tailnet {
    pub fn neu(socket: &str) -> Tailnet {
        Tailnet { socket: socket.to_string(), stand: std::sync::Mutex::new(None) }
    }
}

impl crate::status::Sonde for Tailnet {
    fn messen(&self, _k: &crate::status::Kontext) -> Vec<Zeile> {
        let mut stand = match self.stand.lock() {
            Ok(s) => s,
            Err(_) => return vec![zeile(&self.socket)],
        };
        if let Some((zeit, z)) = stand.as_ref() {
            if zeit.elapsed() < FRIST {
                return vec![z.clone()];
            }
        }
        let z = zeile(&self.socket);
        *stand = Some((Instant::now(), z.clone()));
        vec![z]
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::testnetz::ip4;

    fn antwort(rumpf: &str, chunked: bool) -> String {
        if chunked {
            let mut s = String::from("HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nTransfer-Encoding: chunked\r\n\r\n");
            for stueck in rumpf.as_bytes().chunks(7) {
                s.push_str(&format!("{:x}\r\n{}\r\n", stueck.len(), String::from_utf8_lossy(stueck)));
            }
            s.push_str("0\r\n\r\n");
            s
        } else {
            format!("HTTP/1.1 200 OK\r\nContent-Length: {}\r\n\r\n{}", rumpf.len(), rumpf)
        }
    }

    /// Ein winziger LocalAPI-Ersatz auf einem Socket im Testordner.
    ///
    /// Der Listener wird **vor** dem Faden gebunden: sonst verbindet der Test
    /// sich, bevor jemand lauscht (`ENOENT`), und der Faden wartet danach für
    /// immer in `accept` — der Test hängt statt rot zu werden (am 13.11. genau
    /// so passiert, 1800 s Timeout).
    fn attrappe(listener: std::os::unix::net::UnixListener, antworttext: String) -> std::thread::JoinHandle<()> {
        std::thread::spawn(move || {
            if let Ok((mut c, _)) = listener.accept() {
                let mut puffer = [0u8; 1024];
                let _ = c.read(&mut puffer);
                let _ = c.write_all(antworttext.as_bytes());
            }
        })
    }

    /// Ein LocalAPI-Ersatz, der die Anfrage **prüft**: ohne den richtigen
    /// Host-Kopf antwortet das echte tailscaled mit „invalid localapi request"
    /// (am 13.11. hiess das faelschlich 403 und sah wie ein Rechteproblem aus).
    fn strenge_attrappe(listener: std::os::unix::net::UnixListener, antworttext: String) -> std::thread::JoinHandle<String> {
        std::thread::spawn(move || {
            let (mut c, _) = listener.accept().unwrap();
            let mut puffer = [0u8; 2048];
            let n = c.read(&mut puffer).unwrap_or(0);
            let anfrage = String::from_utf8_lossy(&puffer[..n]).to_string();
            if !anfrage.starts_with("GET /localapi/v0/status ") || !anfrage.contains("Host: local-tailscaled.sock") {
                let _ = c.write_all(b"HTTP/1.1 403 Forbidden\r\nContent-Length: 0\r\n\r\n");
            } else {
                let _ = c.write_all(antworttext.as_bytes());
            }
            anfrage
        })
    }

    #[test]
    fn die_anfrage_traegt_den_host_kopf_den_die_localapi_verlangt() {
        let d = ordner("hostkopf");
        let l = lauscher(&d);
        let json = r#"{"BackendState":"Running","Self":{"HostName":"pi"}}"#;
        let h = strenge_attrappe(l, antwort(json, false));
        let z = holen(d.join("s.sock").to_str().unwrap());
        let anfrage = h.join().unwrap();
        assert!(anfrage.contains("Host: local-tailscaled.sock"), "{anfrage}");
        assert_eq!(z.unwrap().backend, "Running");
        let _ = std::fs::remove_dir_all(&d);
    }

    fn lauscher(d: &std::path::Path) -> std::os::unix::net::UnixListener {
        std::os::unix::net::UnixListener::bind(d.join("s.sock")).unwrap()
    }

    fn ordner(n: &str) -> std::path::PathBuf {
        let d = std::env::temp_dir().join(format!("ts-{}-{}", n, std::process::id()));
        let _ = std::fs::remove_dir_all(&d);
        std::fs::create_dir_all(&d).unwrap();
        d
    }

    #[test]
    fn der_status_wird_gelesen_und_gekuerzt() {
        let d = ordner("lesen");
        let pfad = d.join("s.sock");
        let l = lauscher(&d);
        let ip = ip4([100, 64, 0, 42]);
        let json = format!(r#"{{"BackendState":"Running","Self":{{"HostName":"pi","TailscaleIPs":["{ip}"]}},
                       "Peer":{{"a":{{"Online":true}},"b":{{"Online":false}}}}}}"#);
        let h = attrappe(l, antwort(&json, false));
        let z = holen(pfad.to_str().unwrap()).unwrap();
        h.join().unwrap();
        assert_eq!(z.backend, "Running");
        assert_eq!(z.hostname, "pi");
        assert_eq!(z.adressen, vec![ip.clone()]);
        assert_eq!((z.peers_online, z.peers_gesamt), (1, 2));
        // Kein ganzes Abbild: was nicht gebraucht wird, steht nicht drin.
        assert!(!format!("{z:?}").contains("Peer"));
        let _ = std::fs::remove_dir_all(&d);
    }

    #[test]
    fn teilstuecke_der_localapi_werden_ausgepackt() {
        let d = ordner("chunked");
        let pfad = d.join("s.sock");
        let l = lauscher(&d);
        let json = r#"{"BackendState":"NeedsLogin","Self":{"HostName":"pi"}}"#;
        let h = attrappe(l, antwort(json, true));
        let z = holen(pfad.to_str().unwrap()).unwrap();
        h.join().unwrap();
        assert_eq!(z.backend, "NeedsLogin");
        let _ = std::fs::remove_dir_all(&d);
    }

    #[test]
    fn ohne_socket_ist_die_zeile_ein_opt_out() {
        let z = zeile("/gibt/es/nicht.sock");
        assert_eq!(z.stufe, Stufe::Unbekannt);
        assert!(z.text.contains("nicht eingerichtet"), "{}", z.text);
        // Und mit Socket nennt sie den Zustand.
        let d = ordner("zeile");
        let pfad = d.join("s.sock");
        let l = lauscher(&d);
        let ip = ip4([100, 64, 0, 42]);
        let json = format!(r#"{{"BackendState":"Running","Self":{{"HostName":"pi","TailscaleIPs":["{ip}"]}},"Peer":{{}}}}"#);
        let h = attrappe(l, antwort(&json, false));
        let z = zeile(pfad.to_str().unwrap());
        h.join().unwrap();
        assert_eq!(z.stufe, Stufe::Ok);
        // Klartext seit 30.11.: "Tailnet an (Knoten pi) <adresse>"
        assert!(z.text.contains("Tailnet an"), "{}", z.text);
        assert!(z.text.contains("Knoten pi"), "{}", z.text);
        assert!(z.text.contains(&ip), "{}", z.text);
        // Ohne Peers keine Peer-Zahl, und im Zustand "Stopped" erst recht nicht.
        assert!(!z.text.contains("Peers online"), "{}", z.text);
        let _ = std::fs::remove_dir_all(&d);
    }

    /// Im Zustand "Stopped" nennt die Statuszeile **keine** Peer-Zahl
    /// (smilez, 30.11.2026): tailscaled meldet die zuletzt gesehenen Peers,
    /// und "1/4 Peers online" neben "aus" liest sich wie eine Verbindung.
    #[test]
    fn aus_heisst_aus_ohne_peerzahl() {
        let d = ordner("auszeile");
        let pfad = d.join("s.sock");
        let l = lauscher(&d);
        let ip = ip4([100, 64, 0, 42]);
        let json = format!(r#"{{"BackendState":"Stopped","Self":{{"HostName":"knoten-a","TailscaleIPs":["{ip}"]}},"Peer":{{"a":{{"Online":true}}}}}}"#);
        let h = attrappe(l, antwort(&json, false));
        let z = zeile(pfad.to_str().unwrap());
        h.join().unwrap();
        assert!(z.text.starts_with("Tailnet aus"), "{}", z.text);
        assert!(z.text.contains("Knoten knoten-a"), "{}", z.text);
        assert!(!z.text.contains("Peers online"), "Peerzahl trotz aus: {}", z.text);
        let _ = std::fs::remove_dir_all(&d);
    }

    #[test]
    fn ein_fehler_der_localapi_wird_nicht_als_zustand_verkauft() {
        let d = ordner("fehler");
        let pfad = d.join("s.sock");
        let l = lauscher(&d);
        let h = attrappe(l, "HTTP/1.1 403 Forbidden\r\nContent-Length: 2\r\n\r\n{}".into());
        let e = holen(pfad.to_str().unwrap()).unwrap_err();
        h.join().unwrap();
        assert!(e.contains("403"), "{e}");
        let _ = std::fs::remove_dir_all(&d);
    }
}

#[cfg(test)]
mod authkey_tests {
    use super::*;

    fn pfade(name: &str) -> crate::daten::Pfade {
        let d = std::env::temp_dir().join(format!("chimera-ts-{name}-{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&d);
        std::fs::create_dir_all(d.join("config")).unwrap();
        crate::daten::Pfade::neu(d.join("config"), d.join("state"))
    }

    #[test]
    fn authkey_wird_abgelegt_und_nie_ausgegeben() {
        let p = pfade("key");
        assert!(!schluessel_da(&p), "am Anfang keiner");
        schluessel_setzen(&p, "  tskey-auth-abcdef  ").expect("setzen");
        assert!(schluessel_da(&p));
        assert_eq!(schluessel_lesen(&p).as_deref(), Some("tskey-auth-abcdef"));

        // 0600 -- der Wert ist ein Geheimnis wie der GitHub-Token.
        use std::os::unix::fs::PermissionsExt;
        let modus = std::fs::metadata(schluessel_pfad(&p)).unwrap().permissions().mode() & 0o777;
        assert_eq!(modus, 0o600, "Modus {modus:o}");

        assert!(schluessel_loeschen(&p).unwrap());
        assert!(!schluessel_da(&p));
        assert!(!schluessel_loeschen(&p).unwrap(), "zweimal loeschen ist kein Fehler");
    }

    #[test]
    fn unbrauchbare_authkeys_werden_abgelehnt() {
        let p = pfade("abwehr");
        for (wert, grund) in [
            ("", "leer"),
            ("   ", "nur Leerzeichen"),
            ("tskey auth mit leerzeichen", "Leerzeichen"),
            ("abc\nnull", "Steuerzeichen"),
        ] {
            assert!(schluessel_setzen(&p, wert).is_err(), "{grund} haette abgelehnt werden muessen");
        }
        assert!(schluessel_setzen(&p, &"x".repeat(201)).is_err(), "zu lang");
        assert!(!schluessel_da(&p), "nichts abgelegt");
    }

    #[test]
    fn verbinden_ohne_key_sagt_was_fehlt() {
        let p = pfade("ohne");
        let e = verbinden(&p, None).unwrap_err();
        assert!(e.contains("Kein Tailscale-Authkey"), "{e}");
    }

    #[test]
    fn login_server_wird_geprueft_bevor_tailscale_laeuft() {
        let p = pfade("ls");
        schluessel_setzen(&p, "tskey-auth-x").unwrap();
        // Ohne Schema abgelehnt -- die Pruefung steht VOR dem Prozessstart.
        let e = verbinden(&p, Some("headscale.example")).unwrap_err();
        assert!(e.contains("http"), "{e}");
        let e2 = verbinden(&p, Some("https://head scale.example")).unwrap_err();
        assert!(e2.contains("Leerzeichen"), "{e2}");
    }
}

