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
