//! **Der Neustart-Thread, am gebauten Binary gemessen.**
//!
//! Roadmap (01.12.2026, Mutations-Sweep): `web::neustart_anfordern` startet
//! einen Thread, der nach 1,5 s `process::exit(3)` ruft -- systemd startet
//! dann neu. Wird dieser Thread nie gestartet, bleibt **kein Test rot**: die
//! Wirkung ist der Prozess-Tod, und in-process laesst sich das nicht pruefen.
//!
//! Hier deshalb als **Subprozess**: das Gateway als eigenes Programm mit
//! eigenem Socket und eigenem Zustand in einem Temp-Ordner starten, per
//! HTTP anmelden, `POST /api/status/neustart` mit `chimera-gateway` rufen,
//! und pruefen, dass der Prozess mit Exitcode **3** endet. Was *danach*
//! kommt (systemd startet neu), kann dieser Test nicht belegen -- systemd
//! gibt es hier nicht; er belegt genau die Zusage, die im Code steht: der
//! Knopf beendet das Gateway mit 3.

use std::io::{Read, Write};
use std::net::{TcpListener, TcpStream};
use std::path::PathBuf;
use std::process::{Child, Command, Stdio};
use std::time::{Duration, Instant};

const PASSWORT: &str = "geheim-passwort-1";

fn freier_port() -> u16 {
    let l = TcpListener::bind("127.0.0.1:0").expect("Port binden");
    l.local_addr().expect("Adresse").port()
}

/// Ein Passwort-Hash aus dem Binary selbst (`--passwort-hash`, liest stdin) --
/// dieselbe Quelle wie der Installer, kein abgeschriebener Hash im Test.
fn hash_erzeugen(bin: &str) -> String {
    let mut c = Command::new(bin)
        .arg("--passwort-hash")
        .stdin(Stdio::piped())
        .stdout(Stdio::piped())
        .stderr(Stdio::piped())
        .spawn()
        .expect("--passwort-hash startbar");
    c.stdin
        .as_mut()
        .expect("stdin")
        .write_all(format!("{PASSWORT}\n").as_bytes())
        .expect("Passwort schreiben");
    let aus = c.wait_with_output().expect("--passwort-hash warten");
    assert!(aus.status.success(), "--passwort-hash: rc {:?} {}", aus.status, String::from_utf8_lossy(&aus.stderr));
    let h = String::from_utf8_lossy(&aus.stdout).trim().to_string();
    assert!(h.starts_with("pbkdf2-sha256$"), "unerwarteter Hash: {h:?}");
    h
}

/// Ein minimaler HTTP/1.1-Aufruf ueber einen frischen TCP-Strom.
/// Rueckgabe: (Status, Antwortrumpf, Set-Cookie oder None).
fn http(port: u16, methode: &str, pfad: &str, rumpf: &str, cookie: &str) -> (u16, String, Option<String>) {
    let mut s = TcpStream::connect(("127.0.0.1", port)).expect("Verbindung");
    s.set_read_timeout(Some(Duration::from_secs(10))).expect("Zeitgrenze");
    let mut req = format!(
        "{methode} {pfad} HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\nConnection: close\r\nContent-Type: application/json\r\nContent-Length: {}\r\n",
        rumpf.len()
    );
    // Die Oberflaeche schickt bei jeder Aenderung die Marke `X-Chimera: 1`
    // (Regel: eine fremde Seite kann sie nicht setzen) -- ohne sie antwortet
    // das Gateway auf POST mit 403 „Marke fehlt".
    if methode == "POST" {
        req.push_str("X-Chimera: 1\r\n");
    }
    if !cookie.is_empty() {
        req.push_str(&format!("Cookie: {cookie}\r\n"));
    }
    req.push_str("\r\n");
    req.push_str(rumpf);
    s.write_all(req.as_bytes()).expect("Anfrage schreiben");
    let mut antwort = String::new();
    s.read_to_string(&mut antwort).expect("Antwort lesen");
    let (kopf, inhalt) = antwort.split_once("\r\n\r\n").unwrap_or((antwort.as_str(), ""));
    let status: u16 = kopf
        .lines()
        .next()
        .and_then(|z| z.split_whitespace().nth(1))
        .and_then(|z| z.parse().ok())
        .unwrap_or(0);
    let set_cookie = kopf
        .lines()
        .filter_map(|z| z.strip_prefix("Set-Cookie: ").or_else(|| z.strip_prefix("set-cookie: ")))
        .next()
        .map(|z| z.split(';').next().unwrap_or("").trim().to_string());
    (status, inhalt.to_string(), set_cookie)
}

struct Weg(Option<Child>);

impl Drop for Weg {
    fn drop(&mut self) {
        if let Some(c) = self.0.as_mut() {
            let _ = c.kill();
            let _ = c.wait();
        }
    }
}

/// Warten, bis der Web-Port annimmt (oder scheitern).
fn warten_auf_port(port: u16, kind: &mut Child, log: &std::path::Path) {
    let ende = Instant::now() + Duration::from_secs(15);
    while Instant::now() < ende {
        if let Ok(Some(st)) = kind.try_wait() {
            panic!(
                "Gateway vorzeitig beendet (rc {:?}). Log:\n{}",
                st.code(),
                std::fs::read_to_string(log).unwrap_or_default()
            );
        }
        if TcpStream::connect(("127.0.0.1", port)).is_ok() {
            return;
        }
        std::thread::sleep(Duration::from_millis(50));
    }
    let _ = kind.kill();
    let _ = kind.wait();
    panic!(
        "Gateway nimmt nach 15 s kein HTTP auf Port {port} an. Log:\n{}",
        std::fs::read_to_string(log).unwrap_or_default()
    );
}

#[test]
fn neustart_beendet_das_gateway_mit_exitcode_3() {
    let bin = env!("CARGO_BIN_EXE_chimera-gateway");
    let dir: PathBuf = std::env::temp_dir().join(format!("chimera-neustart-test-{}", std::process::id()));
    let _ = std::fs::remove_dir_all(&dir);
    std::fs::create_dir_all(&dir).expect("Temp-Ordner");
    let sock = dir.join("gateway.sock");
    let log_pfad = dir.join("gateway.log");
    let port = freier_port();
    let hash = hash_erzeugen(bin);

    let log = std::fs::File::create(&log_pfad).expect("Log anlegen");
    let log_err = log.try_clone().expect("Log klonen");
    let kind = Command::new(bin)
        .args(["--dienst", "--socket", sock.to_str().expect("Sockelpfad")])
        .env("CHIMERA_WEB_PASSWORT_HASH", &hash)
        .env("CHIMERA_WEB_PORT", port.to_string())
        .env("CHIMERA_WEB_BIND", "127.0.0.1")
        // Nichts am echten Zustand anfassen: eigener Zustand, eigene Konfig,
        // kein Sitzungssocket, kein Modulordner.
        .env("CHIMERA_STATE_DIR", dir.join("state"))
        .env("CHIMERA_CONFIG_DIR", dir.join("config"))
        .env("CHIMERA_SITZUNG_SOCKET", dir.join("kein-sitzung.sock"))
        .env("CHIMERA_WEB_MODULE", dir.join("keine-module"))
        .env("CHIMERA_MODUL_FREIGABEN", dir.join("keine-freigaben.json"))
        .stdout(Stdio::from(log))
        .stderr(Stdio::from(log_err))
        .spawn()
        .expect("Gateway startbar");
    let mut weg = Weg(Some(kind));

    warten_auf_port(port, weg.0.as_mut().expect("Kind"), &log_pfad);

    // Anmelden wie die Oberflaeche: POST /api/login -> Set-Cookie.
    let (st, rumpf, cookie) = http(
        port,
        "POST",
        "/api/login",
        &format!("{{\"passwort\":\"{PASSWORT}\"}}"),
        "",
    );
    assert_eq!(st, 200, "Anmeldung: status {st}, rumpf {rumpf:?}\n{}", std::fs::read_to_string(&log_pfad).unwrap_or_default());
    let cookie = cookie.expect("kein Set-Cookie bei der Anmeldung");

    // Der Knopf: POST /api/status/neustart mit dienst=chimera-gateway.
    let (st, rumpf, _) = http(
        port,
        "POST",
        "/api/status/neustart",
        r#"{"dienst":"chimera-gateway"}"#,
        &cookie,
    );
    assert_eq!(
        st, 200,
        "Neustart-Knopf: status {st}, rumpf {rumpf:?}\n{}",
        std::fs::read_to_string(&log_pfad).unwrap_or_default()
    );
    assert!(rumpf.contains("1,5 s neu"), "Antwort nennt den Neustart: {rumpf}");

    // Der Thread wartet 1,5 s und ruft exit(3). Hier wird auf das Ende gewartet.
    let ende = Instant::now() + Duration::from_secs(15);
    let status = loop {
        if let Some(s) = weg.0.as_mut().expect("Kind").try_wait().expect("try_wait") {
            break s;
        }
        if Instant::now() > ende {
            panic!(
                "Gateway beendet sich nach dem Neustart-Knopf nicht (15 s). Log:\n{}",
                std::fs::read_to_string(&log_pfad).unwrap_or_default()
            );
        }
        std::thread::sleep(Duration::from_millis(100));
    };
    assert_eq!(
        status.code(),
        Some(3),
        "Neustart verlangt Exitcode 3 (systemd Restart=on-failure), nicht {:?}. Log:\n{}",
        status.code(),
        std::fs::read_to_string(&log_pfad).unwrap_or_default()
    );
    // Der Prozess ist weg -- das Aufraeumen uebernimmt Weg::drop (kill auf None).
    let _ = weg.0.take();
    let _ = std::fs::remove_dir_all(&dir);
}
