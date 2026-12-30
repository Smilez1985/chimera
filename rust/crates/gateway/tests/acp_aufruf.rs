//! **Die Verdrahtung des ACP-Kerns, am gebauten Binary gemessen.**
//!
//! Bis 01.12.2026 war `strings chimera-gateway | grep acp` leer: der Kern war
//! gebaut (`rust/crates/acp`), aber in keinem Programm — eine Zusage ohne Weg.
//! Ein Unit-Test auf `acp_auskunft()` merkt das nicht (gemessen: den Aufruf in
//! `main` durch eine falsche Zeile ersetzt, Test blieb gruen). Deshalb hier:
//! das Binary starten und hinsehen.

use std::process::Command;

#[test]
fn der_aufruf_acp_liefert_die_auskunft_des_kerns() {
    let bin = env!("CARGO_BIN_EXE_chimera-gateway");
    let aus = Command::new(bin).arg("--acp").output().expect("Binary nicht startbar");
    assert!(aus.status.success(), "rc {:?}", aus.status);
    let text = String::from_utf8_lossy(&aus.stdout).to_string();
    assert!(text.starts_with("acp "), "--acp lieferte: {text:?}");
    assert!(text.contains("protocolVersion"), "keine Faehigkeiten: {text}");
    assert!(text.contains("agentCapabilities"), "keine Faehigkeiten: {text}");
}

#[test]
fn version_und_pruefen_bleiben_erhalten() {
    let bin = env!("CARGO_BIN_EXE_chimera-gateway");
    for (arg, muss) in [("--version", "chimera-gateway"), ("--pruefen", "ok")] {
        let aus = Command::new(bin).arg(arg).output().expect("Binary nicht startbar");
        assert!(aus.status.success(), "{arg}: rc {:?}", aus.status);
        let text = String::from_utf8_lossy(&aus.stdout).to_string();
        assert!(text.contains(muss), "{arg} lieferte: {text:?}");
    }
}

/// **Regel 5j am Binary gemessen:** ohne Positivliste geht die Tür nicht auf.
/// Kein Vorgabewert, kein „offen, wenn leer" — hinter der Tür steht ein Agent
/// mit Dateizugriff und Shell-Werkzeug.
#[test]
fn ohne_positivliste_bleibt_die_tuer_zu() {
    let bin = env!("CARGO_BIN_EXE_chimera-gateway");
    for wert in ["", "   ", " , , "] {
        let aus = Command::new(bin)
            .arg("--acp-tor")
            .env("CHIMERA_ACP_ERLAUBT", wert)
            .output()
            .expect("Binary nicht startbar");
        let text = String::from_utf8_lossy(&aus.stdout).to_string();
        assert!(text.contains("bleibt zu"), "bei {wert:?} stand: {text:?}");
    }
}

/// Mit Einträgen geht sie auf — und die Zahl wird genannt, nicht der Inhalt.
#[test]
fn mit_eintraegen_geht_die_tuer_auf() {
    let bin = env!("CARGO_BIN_EXE_chimera-gateway");
    let aus = Command::new(bin)
        .arg("--acp-tor")
        .env("CHIMERA_ACP_ERLAUBT", "zed, jetbrains")
        .output()
        .expect("Binary nicht startbar");
    let text = String::from_utf8_lossy(&aus.stdout).to_string();
    assert!(text.contains("offen fuer 2"), "{text:?}");
    // Der Inhalt gehoert nicht nach draussen -- nur die Zahl.
    assert!(!text.contains("zed"), "Eintrag verraten: {text:?}");
}

/// **Die Tuer auf stdio, am gebauten Binary gemessen.** `initialize` muss
/// antworten, `session/new` muss einen benannten Fehler liefern — nicht
/// schweigen und nicht abstuerzen.
#[test]
fn stdio_beantwortet_initialize_und_vergibt_eine_sitzung() {
    use std::io::Write;
    let bin = env!("CARGO_BIN_EXE_chimera-gateway");
    let mut kind = Command::new(bin)
        .arg("--acp-stdio")
        .env("CHIMERA_ACP_ERLAUBT", "zed")
        .stdin(std::process::Stdio::piped())
        .stdout(std::process::Stdio::piped())
        .stderr(std::process::Stdio::null())
        .spawn()
        .expect("Binary nicht startbar");
    {
        let stdin = kind.stdin.as_mut().expect("kein stdin");
        writeln!(stdin, r#"{{"jsonrpc":"2.0","id":1,"method":"initialize"}}"#).unwrap();
        writeln!(stdin, r#"{{"jsonrpc":"2.0","id":2,"method":"session/new","params":{{"cwd":"/","mcpServers":[]}}}}"#).unwrap();
    }
    let aus = kind.wait_with_output().expect("Lauf scheitert");
    let text = String::from_utf8_lossy(&aus.stdout).to_string();
    let zeilen: Vec<&str> = text.lines().collect();
    assert_eq!(zeilen.len(), 2, "erwartet zwei Antworten: {text}");
    assert!(zeilen[0].contains("agentCapabilities"), "{}", zeilen[0]);
    // Seit 1.12. vergibt session/new eine Sitzung (Name fuer die eine
    // Hauptsitzung). Bis dahin antwortete die Tuer hier mit "noch nicht
    // angebunden" -- der Weg ist jetzt der ueber den vorhandenen Socket.
    assert!(zeilen[1].contains("\"result\""), "{}", zeilen[1]);
    assert!(zeilen[1].contains("acp"), "Sitzungsname fehlt: {}", zeilen[1]);
}

/// **Ohne Positivliste geht sie nicht auf** — Regel 5j, am Binary gemessen.
#[test]
fn stdio_ohne_positivliste_verweigert() {
    let bin = env!("CARGO_BIN_EXE_chimera-gateway");
    let aus = Command::new(bin)
        .arg("--acp-stdio")
        .env("CHIMERA_ACP_ERLAUBT", "")
        .stdin(std::process::Stdio::null())
        .output()
        .expect("Binary nicht startbar");
    assert!(!aus.status.success(), "Tuer ging ohne Liste auf");
    let fehler = String::from_utf8_lossy(&aus.stderr).to_string();
    assert!(fehler.contains("bleibt zu"), "{fehler}");
}

/// **Die Socket-Tuer (24.12.2026), am Binary gemessen.** Ohne Positivliste
/// bleibt sie zu -- und der Prozess beendet sich (er wuerde sonst lauschen).
#[test]
fn socket_tuer_ohne_positivliste_bleibt_zu() {
    let bin = env!("CARGO_BIN_EXE_chimera-gateway");
    let pfad = std::env::temp_dir().join(format!("chimera-acp-zu-{}.sock", std::process::id()));
    let _ = std::fs::remove_file(&pfad);
    let mut kind = Command::new(bin)
        .arg("--acp-socket")
        .arg(&pfad)
        .env("CHIMERA_ACP_ERLAUBT", "")
        .stdout(std::process::Stdio::piped())
        .stderr(std::process::Stdio::piped())
        .spawn()
        .expect("Binary nicht startbar");
    let start = std::time::Instant::now();
    let ende = loop {
        if let Some(e) = kind.try_wait().expect("wait") {
            break e;
        }
        if start.elapsed() > std::time::Duration::from_secs(5) {
            let _ = kind.kill();
            let _ = kind.wait();
            panic!("Tuer ging ohne Liste auf: Prozess lauscht weiter");
        }
        std::thread::sleep(std::time::Duration::from_millis(20));
    };
    let aus = kind.wait_with_output().expect("Ausgabe");
    let fehler = String::from_utf8_lossy(&aus.stderr).to_string();
    assert!(!ende.success(), "Tuer ging ohne Liste auf");
    assert!(fehler.contains("bleibt zu"), "{fehler}");
    assert!(!pfad.exists(), "Socket wurde trotz geschlossener Tuer angelegt");
}

#[test]
fn socket_tuer_antwortet_auf_initialize() {
    use std::io::{BufRead, BufReader, Write};
    let bin = env!("CARGO_BIN_EXE_chimera-gateway");
    let pfad = std::env::temp_dir().join(format!("chimera-acp-offen-{}.sock", std::process::id()));
    let _ = std::fs::remove_file(&pfad);
    let mut kind = Command::new(bin)
        .arg("--acp-socket")
        .arg(&pfad)
        .env("CHIMERA_ACP_ERLAUBT", "zed")
        .stdout(std::process::Stdio::null())
        .stderr(std::process::Stdio::null())
        .spawn()
        .expect("Binary nicht startbar");
    let mut strom = None;
    for _ in 0..200 {
        if let Ok(s) = std::os::unix::net::UnixStream::connect(&pfad) {
            strom = Some(s);
            break;
        }
        std::thread::sleep(std::time::Duration::from_millis(20));
    }
    let mut strom = strom.expect("Socket nicht erreichbar");
    strom
        .write_all(b"{\"jsonrpc\":\"2.0\",\"id\":1,\"method\":\"initialize\"}\n")
        .unwrap();
    strom.flush().unwrap();
    let mut zeile = String::new();
    BufReader::new(strom).read_line(&mut zeile).unwrap();
    let v: serde_json::Value = serde_json::from_str(zeile.trim()).expect("Antwort ist kein JSON");
    assert!(v["result"]["agentCapabilities"].is_object(), "{v}");
    let _ = kind.kill();
    let _ = kind.wait();
    let _ = std::fs::remove_file(&pfad);
}
