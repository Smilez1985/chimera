//! **Der gemeinsame Kern-Test über alle ACP-Transporte** (DESIGN, Regel „ACP“,
//! Punkt 9: „jeder Transport muss denselben Kern-Test bestehen — gleiche
//! Nachrichten, gleiche Antworten“).
//!
//! Bis 24.12.2026 hatte jeder Transport seinen eigenen Test: `acp_aufruf.rs`
//! prüfte an stdio, `acp_tor::tests` und `acp_aufruf.rs` am Socket — dieselben
//! Nachrichten, aber **verschiedene** Erwartungen. Ein Transport, der eine
//! Methode anders beantwortete als der andere, wäre in keinem der beiden
//! aufgefallen. Hier gibt es **eine** Nachrichtenfolge und **eine** Erwartung;
//! beide Transporte (stdio und Unix-Socket) müssen sie gleich bestehen.
//!
//! Neu dazukommende Transporte (HTTP/WebSocket, sobald beschlossen) bekommen
//! einen weiteren Aufruf von [`erwartung_pruefen`] — die Liste wächst an einer
//! Stelle, nicht in zwei Testdateien.
//!
//! Die Hauptsitzung dahinter ist eine Attrappe am `sitzung.sock`: sie nimmt
//! den `acp_prompt`-Auftrag an und antwortet mit einer Zwischenzeile und `ok`
//! — so läuft der ganze Weg bis `TorAgent`, ohne Modell und ohne Provider.

use std::io::{BufRead, BufReader, Read, Write};
use std::os::unix::net::{UnixListener, UnixStream};
use std::path::{Path, PathBuf};
use std::process::{Command, Stdio};
use std::time::{Duration, Instant};

use serde_json::{json, Value};

/// Die eine Nachrichtenfolge, die jeder Transport bestehen muss.
///
/// Reihenfolge zählt: `session/new` vor dem ersten Prompt (der Agent lehnt
/// fremde Sitzungen ab), `session/cancel` als Meldung (keine Antwort), die
/// kaputte Zeile mitten im Strom (sie beendet die Verbindung nicht).
const NACHRICHTEN: &[&str] = &[
    // 1 — initialize: Fähigkeiten und Version
    r#"{"jsonrpc":"2.0","id":1,"method":"initialize","params":{}}"#,
    // 2 — session/new: ein Name für die eine Hauptsitzung
    r#"{"jsonrpc":"2.0","id":2,"method":"session/new","params":{"cwd":"/","mcpServers":[],"sessionId":"e1"}}"#,
    // 3 — session/prompt: eine Aktualisierung (Meldung) und dann die Antwort
    r#"{"jsonrpc":"2.0","id":3,"method":"session/prompt","params":{"sessionId":"e1","prompt":[{"type":"text","text":"hallo"}]}}"#,
    // 4 — unbekannte Methode: Fehlerantwort, kein Abbruch
    r#"{"jsonrpc":"2.0","id":4,"method":"gibtsnicht","params":{}}"#,
    // 5 — keine JSON-Zeile: Parse-Fehler mit id null
    "das ist kein json",
    // 6 — Prompt ohne sessionId: Parameterfehler
    r#"{"jsonrpc":"2.0","id":6,"method":"session/prompt","params":{"prompt":[{"type":"text","text":"x"}]}}"#,
    // 7 — Bildblock: wird abgelehnt, nicht still geschluckt
    r#"{"jsonrpc":"2.0","id":7,"method":"session/prompt","params":{"sessionId":"e1","prompt":[{"type":"image","data":"x"}]}}"#,
];

/// `session/cancel` ist eine Meldung und bekommt **keine** Antwort. Sie steht
/// nicht in [`NACHRICHTEN`]: ein cancel waehrend eines laufenden Zuges haengt
/// davon ab, ob der Zug schon fertig ist (Lesefaden, eigene Tests mit einer
/// wartenden Attrappe) — hier soll die Antwortfolge fest sein.
const CANCEL: &[&str] = &[r#"{"jsonrpc":"2.0","method":"session/cancel","params":{"sessionId":"e1"}}"#];

/// Eine Hauptsitzungs-Attrappe am `sitzung.sock`: je Verbindung den Auftrag
/// lesen, eine Zwischenzeile (`art: update`) und die Endzeile (`ok`) schicken.
fn sitzungsattrappe(ordner: &Path) -> PathBuf {
    let pfad = ordner.join("sitzung.sock");
    let _ = std::fs::remove_file(&pfad);
    let horcher = UnixListener::bind(&pfad).expect("Attrappe kann Socket nicht binden");
    std::thread::spawn(move || {
        for strom in horcher.incoming() {
            let Ok(mut strom) = strom else { break };
            std::thread::spawn(move || {
                let leser = match strom.try_clone() {
                    Ok(s) => s,
                    Err(_) => return,
                };
                let mut zeile = String::new();
                if BufReader::new(leser).read_line(&mut zeile).is_err() {
                    return;
                }
                let _ = writeln!(
                    strom,
                    r#"{{"art":"update","ereignis":{{"art":"zustand","text":"denkt"}}}}"#
                );
                let _ = writeln!(
                    strom,
                    r#"{{"ok":true,"text":"fertig","anbieter":"a","modell":"m","auftraege":0}}"#
                );
            });
        }
    });
    pfad
}

fn lesen(text: &[u8], wer: &str) -> Vec<Value> {
    String::from_utf8_lossy(text)
        .lines()
        .filter(|z| !z.trim().is_empty())
        .map(|z| {
            serde_json::from_str(z).unwrap_or_else(|e| panic!("{wer}: Zeile ist kein JSON ({e}): {z:?}"))
        })
        .collect()
}

/// Transport 1: **stdio** — `chimera-gateway --acp-stdio`, Eingabe über stdin.
fn ueber_stdio(bin: &str, sitzung: &Path, nachrichten: &[&str]) -> Vec<Value> {
    let mut kind = Command::new(bin)
        .arg("--acp-stdio")
        .env("CHIMERA_ACP_ERLAUBT", "zed")
        .env("CHIMERA_SITZUNG_SOCKET", sitzung)
        .stdin(Stdio::piped())
        .stdout(Stdio::piped())
        .stderr(Stdio::piped())
        .spawn()
        .expect("stdio: Binary nicht startbar");
    {
        let mut eingabe = kind.stdin.take().expect("stdio: kein stdin");
        for z in nachrichten {
            writeln!(eingabe, "{z}").expect("stdio: Eingabe nicht schreibbar");
        }
        // stdin schliessen: danach fährt der Dienst die Warteschlange zu Ende
        // und beendet sich (Ende::VerbindungZu).
    }
    let aus = kind.wait_with_output().expect("stdio: Lauf scheitert");
    assert!(aus.status.success(), "stdio: rc {:?}", aus.status);
    lesen(&aus.stdout, "stdio")
}

/// Transport 2: **Unix-Socket** — `chimera-gateway --acp-socket PFAD`.
fn ueber_socket(bin: &str, sitzung: &Path, ordner: &Path, nachrichten: &[&str]) -> Vec<Value> {
    let pfad = ordner.join("acp.sock");
    let _ = std::fs::remove_file(&pfad);
    let mut kind = Command::new(bin)
        .arg("--acp-socket")
        .arg(&pfad)
        .env("CHIMERA_ACP_ERLAUBT", "zed")
        .env("CHIMERA_SITZUNG_SOCKET", sitzung)
        .stdout(Stdio::null())
        .stderr(Stdio::null())
        .spawn()
        .expect("socket: Binary nicht startbar");
    let mut strom = None;
    let start = Instant::now();
    while start.elapsed() < Duration::from_secs(10) {
        if let Ok(s) = UnixStream::connect(&pfad) {
            strom = Some(s);
            break;
        }
        std::thread::sleep(Duration::from_millis(20));
    }
    let mut strom = strom.expect("socket: Socket nicht erreichbar");
    for z in nachrichten {
        strom.write_all(z.as_bytes()).expect("socket: nicht schreibbar");
        strom.write_all(b"\n").expect("socket: nicht schreibbar");
    }
    strom
        .shutdown(std::net::Shutdown::Write)
        .expect("socket: Schreibseite nicht schliessbar");
    let mut puffer = Vec::new();
    let mut leser = BufReader::new(strom);
    leser.read_to_end(&mut puffer).expect("socket: nicht lesbar");
    let _ = kind.kill();
    let _ = kind.wait();
    let _ = std::fs::remove_file(&pfad);
    lesen(&puffer, "socket")
}

/// Die eine Erwartung an die Antworten — für **jeden** Transport dieselbe.
fn erwartung_pruefen(wer: &str, antworten: &[Value]) {
    let mit_id = |id: &Value| -> Option<&Value> {
        antworten.iter().find(|z| z.get("id") == Some(id) && z.get("method").is_none())
    };

    let a1 = mit_id(&json!(1)).unwrap_or_else(|| panic!("{wer}: keine Antwort auf initialize: {antworten:?}"));
    assert_eq!(a1["result"]["protocolVersion"], json!(1), "{wer}: {a1}");
    assert_eq!(
        a1["result"]["agentCapabilities"]["loadSession"],
        json!(false),
        "{wer}: ehrliche Fähigkeiten: {a1}"
    );

    let a2 = mit_id(&json!(2)).unwrap_or_else(|| panic!("{wer}: keine Antwort auf session/new"));
    assert_eq!(a2["result"]["sessionId"], json!("e1"), "{wer}: {a2}");

    let a3 = mit_id(&json!(3)).unwrap_or_else(|| panic!("{wer}: keine Antwort auf session/prompt"));
    assert_eq!(a3["result"]["stopReason"], json!("end_turn"), "{wer}: {a3}");
    // Die Aktualisierungen sind Meldungen: ohne id, Methode session/update,
    // und sie stehen VOR der Antwort des Zuges.
    let updates: Vec<usize> = antworten
        .iter()
        .enumerate()
        .filter(|(_, z)| z.get("method") == Some(&json!("session/update")))
        .map(|(i, _)| i)
        .collect();
    assert_eq!(updates.len(), 2, "{wer}: zwei Aktualisierungen erwartet: {antworten:?}");
    let stelle_a3 = antworten.iter().position(|z| z.get("id") == Some(&json!(3))).unwrap();
    assert!(updates.iter().all(|i| *i < stelle_a3), "{wer}: Meldung erst nach der Antwort");
    for i in &updates {
        assert!(antworten[*i].get("id").is_none(), "{wer}: Meldung mit id: {}", antworten[*i]);
    }

    let a4 = mit_id(&json!(4)).unwrap_or_else(|| panic!("{wer}: keine Antwort auf unbekannte Methode"));
    assert_eq!(a4["error"]["code"], json!(-32601), "{wer}: {a4}");

    // Kaputte Zeile: Parse-Fehler, id null (JSON-RPC 2.0, Abschnitt 5).
    assert_eq!(antworten[0]["id"], json!(1), "{wer}: Reihenfolge verschoben");
    let quelle = antworten
        .iter()
        .find(|z| z.get("error").and_then(|f| f.get("code")) == Some(&json!(-32700)));
    let quelle = quelle.unwrap_or_else(|| panic!("{wer}: kein Parse-Fehler: {antworten:?}"));
    assert_eq!(quelle["id"], Value::Null, "{wer}: Parse-Fehler mit id: {quelle}");

    let a6 = mit_id(&json!(6)).unwrap_or_else(|| panic!("{wer}: keine Antwort auf Prompt ohne Sitzung"));
    assert_eq!(a6["error"]["code"], json!(-32602), "{wer}: {a6}");

    let a7 = mit_id(&json!(7)).unwrap_or_else(|| panic!("{wer}: keine Antwort auf Bildblock"));
    assert_eq!(a7["error"]["code"], json!(-32602), "{wer}: {a7}");

    assert_eq!(
        antworten.len(),
        9,
        "{wer}: sieben Antworten und zwei Aktualisierungen erwartet: {antworten:?}"
    );
}

#[test]
fn gemeinsamer_kern_test_ueber_alle_transporte() {
    let bin = env!("CARGO_BIN_EXE_chimera-gateway");
    let ordner = std::env::temp_dir().join(format!("chimera-acp-kern-{}", std::process::id()));
    let _ = std::fs::remove_dir_all(&ordner);
    std::fs::create_dir_all(&ordner).expect("Prüfordner nicht anlegbar");

    let sitzung = sitzungsattrappe(&ordner);
    let stdio = ueber_stdio(bin, &sitzung, NACHRICHTEN);
    let socket = ueber_socket(bin, &sitzung, &ordner, NACHRICHTEN);

    // 1. Gleiche Nachrichten, gleiche Antworten -- Wort für Wort.
    assert_eq!(stdio, socket, "stdio und socket antworten verschieden");

    // 2. Und beide halten die eine Erwartung des Kerns ein.
    erwartung_pruefen("stdio", &stdio);
    erwartung_pruefen("socket", &socket);

    let _ = std::fs::remove_dir_all(&ordner);
}

/// **`session/cancel` ist eine Meldung, keine Anfrage** — beide Transporte
/// antworten darauf nicht und schliessen sauber (Ende der Eingabe).
#[test]
fn cancel_bekommt_ueber_keinen_transport_eine_antwort() {
    let bin = env!("CARGO_BIN_EXE_chimera-gateway");
    let ordner = std::env::temp_dir().join(format!("chimera-acp-cancel-{}", std::process::id()));
    let _ = std::fs::remove_dir_all(&ordner);
    std::fs::create_dir_all(&ordner).expect("Prüfordner nicht anlegbar");
    let sitzung = sitzungsattrappe(&ordner);

    let stdio = ueber_stdio(bin, &sitzung, CANCEL);
    let socket = ueber_socket(bin, &sitzung, &ordner, CANCEL);
    assert!(stdio.is_empty(), "stdio hat auf cancel geantwortet: {stdio:?}");
    assert!(socket.is_empty(), "socket hat auf cancel geantwortet: {socket:?}");

    let _ = std::fs::remove_dir_all(&ordner);
}

/// **Der Speicher des Transports ist nicht der des anderen**: ein Fehler auf
/// der einen Seite (kaputte Zeile) beendet die Verbindung dort nicht, und die
/// naechste Anfrage wird noch beantwortet -- für jeden Transport einzeln,
/// denn jede Seite haelt ihren eigenen Kern.
#[test]
fn kaputte_zeile_beendet_keinen_transport() {
    let bin = env!("CARGO_BIN_EXE_chimera-gateway");
    let ordner = std::env::temp_dir().join(format!("chimera-acp-kaputt-{}", std::process::id()));
    let _ = std::fs::remove_dir_all(&ordner);
    std::fs::create_dir_all(&ordner).expect("Prüfordner nicht anlegbar");
    let sitzung = sitzungsattrappe(&ordner);

    // stdio: kaputte Zeile, dann initialize -- zwei Antworten.
    let mut kind = Command::new(bin)
        .arg("--acp-stdio")
        .env("CHIMERA_ACP_ERLAUBT", "zed")
        .env("CHIMERA_SITZUNG_SOCKET", &sitzung)
        .stdin(Stdio::piped())
        .stdout(Stdio::piped())
        .stderr(Stdio::piped())
        .spawn()
        .expect("stdio: Binary nicht startbar");
    {
        let mut e = kind.stdin.take().unwrap();
        writeln!(e, "kein json").unwrap();
        writeln!(e, r#"{{"jsonrpc":"2.0","id":2,"method":"initialize","params":{{}}}}"#).unwrap();
    }
    let aus = kind.wait_with_output().expect("stdio: Lauf scheitert");
    let s = lesen(&aus.stdout, "stdio");
    assert_eq!(s.len(), 2, "stdio: {s:?}");
    assert_eq!(s[0]["error"]["code"], json!(-32700), "stdio: {s:?}");
    assert_eq!(s[1]["id"], json!(2), "stdio: Antwort nach kaputter Zeile fehlt: {s:?}");

    // socket: dasselbe über eine Verbindung.
    let pfad = ordner.join("acp.sock");
    let mut kind = Command::new(bin)
        .arg("--acp-socket")
        .arg(&pfad)
        .env("CHIMERA_ACP_ERLAUBT", "zed")
        .env("CHIMERA_SITZUNG_SOCKET", &sitzung)
        .stdout(Stdio::null())
        .stderr(Stdio::null())
        .spawn()
        .expect("socket: Binary nicht startbar");
    let mut strom = None;
    let start = Instant::now();
    while start.elapsed() < Duration::from_secs(10) {
        if let Ok(s) = UnixStream::connect(&pfad) {
            strom = Some(s);
            break;
        }
        std::thread::sleep(Duration::from_millis(20));
    }
    let mut strom = strom.expect("socket: Socket nicht erreichbar");
    strom.write_all(b"kein json\n").unwrap();
    strom
        .write_all(b"{\"jsonrpc\":\"2.0\",\"id\":2,\"method\":\"initialize\",\"params\":{}}\n")
        .unwrap();
    strom.shutdown(std::net::Shutdown::Write).unwrap();
    let mut puffer = Vec::new();
    BufReader::new(strom).read_to_end(&mut puffer).unwrap();
    let _ = kind.kill();
    let _ = kind.wait();
    let k = lesen(&puffer, "socket");
    assert_eq!(k.len(), 2, "socket: {k:?}");
    assert_eq!(k[0]["error"]["code"], json!(-32700), "socket: {k:?}");
    assert_eq!(k[1]["id"], json!(2), "socket: Antwort nach kaputter Zeile fehlt: {k:?}");

    let _ = std::fs::remove_dir_all(&ordner);
}
