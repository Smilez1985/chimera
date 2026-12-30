//! Die ACP-Tuer fuer den ersten Schritt: `chimera-gateway --acp-stdio`.
//!
//! **Warum stdio zuerst.** Die DESIGN-Regel "ACP" nennt drei Transporte; der
//! Standard von ACP ist stdio (der Client startet einen Prozess und spricht
//! ueber dessen Ein- und Ausgabe). Damit ist der Kern **ohne Socket, ohne
//! Rechte und ohne Netz** erreichbar und am Geraet mit einer Pipe pruefbar:
//!
//!     printf '{"jsonrpc":"2.0","id":1,"method":"initialize"}\n' \
//!       | chimera-gateway --acp-stdio
//!
//! **Der Zug geht ueber den vorhandenen Socket** (Entscheidung smilez,
//! 1.12.2026): dieselbe Anbindung wie die SSH- und die MCP-Tuer -- ein
//! blockierender Aufruf an `sitzung.sock`, Freigabe davor, kein eigener
//! Dienst und kein zweiter Verlauf. Der Transport kennt keine Rechte; die
//! liegen an der Tuer (Design: "Ein Transport kennt weder Sitzungen noch
//! Rechte; beides gehoert dem Kern").
//!
//! **Was diese Fassung kann - und was nicht.** `initialize` antwortet mit den
//! Faehigkeiten des Kerns. `session/new` vergibt eine Sitzung, die auf die
//! **einzige** Hauptsitzung zeigt (ACP-Sitzungs-IDs sind nur Namen dafuer).
//! `session/prompt` faehrt den Turn und antwortet mit `stopReason`, wenn er
//! fertig ist. **Noch nicht**: `session/update` waehrend des Turns (der Turn
//! laeuft blockierend) -- der Editor sieht die Antwort also erst am Ende.

use chimera_acp::rpc::Fehler;
use gemein::protokoll::{melden, Stufe};
use chimera_acp::{Agent, Kern};
use serde_json::Value;

/// Wohin die Tuer den Auftrag schickt (wie bei SSH ueberschreibbar).
const SITZUNG_SOCKET: &str = "/run/chimera/sitzung.sock";

/// Der Agent hinter der Tuer.
pub struct TorAgent {
    /// Die Namen, die `session/new` auf dieser Verbindung vergeben hat. ACP
    /// spricht von Sitzungen, Chimera kennt **eine** Hauptsitzung; der Name
    /// ist die Zuordnung. Zwei Aufrufe bekommen zwei Namen (ACP-SESSION-002),
    /// und ein Name, der nicht vergeben wurde, bleibt abgelehnt.
    sitzungen: Vec<String>,
    tuer: String,
    socket: String,
    /// Abbruch-Wunsch aus `session/cancel` (Lesefaden, 22.12.2026). Ohne
    /// Sperre setzbar: der Arbeitsfaden haelt den Agenten waehrend des Zuges.
    abbruch: std::sync::Arc<std::sync::atomic::AtomicBool>,
}

impl TorAgent {
    pub fn neu() -> Self {
        let socket = std::env::var("CHIMERA_SITZUNG_SOCKET")
            .unwrap_or_else(|_| SITZUNG_SOCKET.to_string());
        TorAgent {
            sitzungen: Vec::new(),
            tuer: "acp".into(),
            socket,
            abbruch: std::sync::Arc::new(std::sync::atomic::AtomicBool::new(false)),
        }
    }

    fn auftrag(
        &self,
        text: &str,
        fortschritt: &mut dyn FnMut(Value),
    ) -> Result<Value, String> {
        use std::io::{BufRead, BufReader, Write};
        let strom = std::os::unix::net::UnixStream::connect(&self.socket).map_err(|e| {
            format!(
                "Die Sitzung ist nicht erreichbar ({}: {e}); es wurde nichts ausgefuehrt.",
                self.socket
            )
        })?;
        // Kurze Lesefristen und dazwischen den Abbruch pruefen: so kommt
        // `session/cancel` auch an, waehrend der Zug laeuft (Lesefaden).
        let _ = strom.set_read_timeout(Some(std::time::Duration::from_millis(250)));
        let anfrage = serde_json::json!({
            "op": "acp_prompt",
            "tuer": self.tuer,
            "text": text,
        });
        let mut zeile = serde_json::to_vec(&anfrage).map_err(|e| e.to_string())?;
        zeile.push(b'\n');
        (&strom).write_all(&zeile).map_err(|e| format!("Auftrag nicht gesendet: {e}"))?;
        let leser = strom.try_clone().map_err(|e| e.to_string())?;
        let mut leser = BufReader::new(leser);
        // Der Dienst schickt waehrend des Turns Zwischenzeilen (art: update)
        // und am Ende genau eine mit ok/fehler -- ACP will Fortschritt sehen
        // (session/update), nicht nur die Antwort.
        loop {
            if self.abbruch.load(std::sync::atomic::Ordering::SeqCst) {
                self.abbruch.store(false, std::sync::atomic::Ordering::SeqCst);
                return Err("abgebrochen".into());
            }
            let mut zeile = String::new();
            let n = match leser.read_line(&mut zeile) {
                Ok(n) => n,
                Err(e)
                    if e.kind() == std::io::ErrorKind::WouldBlock
                        || e.kind() == std::io::ErrorKind::TimedOut =>
                {
                    continue;
                }
                Err(e) => return Err(format!("keine Antwort von der Sitzung ({e})")),
            };
            if n == 0 {
                return Err("die Sitzung hat die Verbindung geschlossen".into());
            }
            let v: Value = serde_json::from_str(&zeile)
                .map_err(|e| format!("Antwort nicht lesbar: {e}"))?;
            if v.get("ok").is_some() || v.get("fehler").is_some() {
                return Ok(v);
            }
            if v.get("art").and_then(Value::as_str) == Some("update") {
                fortschritt(v["ereignis"].clone());
            }
        }
    }
}

impl Agent for TorAgent {
    fn initialisieren(&mut self, _params: &Value) -> Result<Value, Fehler> {
        // Ehrlich: nur, was wirklich geht. Kein `loadSession`, keine Bilder,
        // kein Ton, kein eingebetteter Kontext - der Kern meldet das selbst.
        Ok(chimera_acp::faehigkeiten())
    }

    fn neue_sitzung(&mut self, params: &Value) -> Result<String, Fehler> {
        // ACP-Sitzungen sind Namen fuer die eine Hauptsitzung, keine zweiten
        // Verlaeufe (DESIGN, "Ein Kanal, eine Hauptsitzung"). Der Name kommt
        // vom Client, wenn er einen mitschickt -- sonst ein eigener je Aufruf:
        // zwei `session/new` muessen VERSCHIEDENE IDs liefern (ACP-SESSION-002),
        // der fruehere feste Name "acp" war darin ein Fehler.
        let name = match params.get("sessionId").and_then(Value::as_str) {
            Some(n) if !n.is_empty() => n.to_string(),
            _ => (1..)
                .map(|i| format!("acp-{i}"))
                .find(|n| !self.sitzungen.contains(n))
                .expect("freier Name"),
        };
        if !self.sitzungen.contains(&name) {
            self.sitzungen.push(name.clone());
        }
        Ok(name)
    }

    fn zusage(
        &mut self,
        sitzung: &str,
        text: &str,
        bericht: &mut dyn FnMut(Value),
    ) -> Result<String, Fehler> {
        if !self.sitzungen.iter().any(|s| s == sitzung) {
            return Err(Fehler::neu(
                chimera_acp::rpc::code::NICHT_ERLAUBT,
                format!("unbekannte Sitzung {sitzung:?} - erst session/new"),
            ));
        }
        let mut updates: Vec<Value> = Vec::new();
        let ergebnis = self.auftrag(text, &mut |ev| updates.push(ev));
        // Fortschritt als `session/update` weiterreichen, bevor die Antwort
        // kommt -- so sieht der Editor, dass etwas laeuft.
        //
        // Die Meldung braucht den JSON-RPC-Umschlag (`jsonrpc`, `method`,
        // `params`) und `params.sessionId` + `params.update`. Bis 29.12.2026
        // ging hier nur der nackte `update`-Inhalt raus -- kein gueltiges
        // JSON-RPC, und ein Editor haette die Aktualisierung verworfen.
        // Gefunden vom gemeinsamen Kern-Test (`tests/acp_transporte.rs`).
        let mut fortschritt = |t: &str| {
            bericht(chimera_acp::rpc::meldung(
                "session/update",
                serde_json::json!({
                    "sessionId": sitzung,
                    "update": {
                        "sessionUpdate": "agent_message_chunk",
                        "content": {"type": "text", "text": t},
                    },
                }),
            ));
        };
        for ev in &updates {
            let art = ev["art"].as_str().unwrap_or("");
            let text = ev["text"].as_str().unwrap_or("");
            if art == "zustand" || art == "antwort" {
                let t = if text.is_empty() { format!("[{art}]") } else { text.to_string() };
                fortschritt(&t);
            }
        }
        match ergebnis {
            Ok(a) if a["ok"] == true => {
                // Den Turn-Text als Chunk schicken, dann die Antwort.
                let t = a["text"].as_str().unwrap_or("");
                if !t.is_empty() {
                    fortschritt(t);
                }
                Ok("end_turn".to_string())
            }
            Ok(a) => Err(Fehler::neu(
                chimera_acp::rpc::code::NICHT_ERLAUBT,
                format!(
                    "der Turn wurde nicht ausgefuehrt: {}",
                    a["fehler"].as_str().unwrap_or("ohne Grund")
                ),
            )),
            Err(grund) if grund == "abgebrochen" => Ok("cancelled".to_string()),
            Err(grund) => Err(Fehler::neu(chimera_acp::rpc::code::NICHT_ERLAUBT, grund)),
        }
    }

    fn abbrechen(&mut self, _sitzung: &str) {
        self.abbruch.store(true, std::sync::atomic::Ordering::SeqCst);
    }

    fn abbrecher(&self) -> Option<Box<dyn Fn(&str) + Send + Sync>> {
        let flag = std::sync::Arc::clone(&self.abbruch);
        Some(Box::new(move |_s: &str| {
            flag.store(true, std::sync::atomic::Ordering::SeqCst);
        }))
    }
}

/// Die Tuer auf stdio bedienen, bis der Client schliesst oder eine Zeile bricht.
pub fn bediene_stdio() -> chimera_acp::Ende {
    // Lesefaden (22.12.2026): ein Zug blockiert den Leser nicht mehr --
    // `session/cancel` kommt waehrend eines Zuges an, ein zweiter Prompt
    // wird angenommen und eingereiht.
    let leser = std::io::BufReader::new(std::io::stdin());
    let schreiber = std::io::stdout();
    chimera_acp::bedienen_nebenlaeufig(Kern::neu(TorAgent::neu()), leser, schreiber)
}

/// Die Tuer auf einem Unix-Socket bedienen (Socket-Einheit am Gateway,
/// 24.12.2026). Jede Verbindung ist ein eigener Strom mit eigenem Kern --
/// die Sitzung dahinter ist dieselbe (`TorAgent` -> `acp_prompt` an
/// `sitzung.sock`). Der Riegel (Regel 5j) sitzt davor in `main.rs`.
pub fn bediene_socket(pfad: Option<&std::path::Path>) -> Result<(), String> {
    let listener = gemein::socket::oeffnen(pfad)?;
    for strom in listener.incoming() {
        match strom {
            Ok(stream) => {
                let leser = match stream.try_clone() {
                    Ok(s) => std::io::BufReader::new(s),
                    Err(e) => {
                        melden(Stufe::Warnung, &format!("acp-socket: Verbindung nicht teilbar: {e}"));
                        continue;
                    }
                };
                std::thread::spawn(move || {
                    let _ = chimera_acp::bedienen_nebenlaeufig(
                        Kern::neu(TorAgent::neu()),
                        leser,
                        stream,
                    );
                });
            }
            Err(e) => {
                return Err(format!("acp-socket: Verbindung nicht angenommen: {e}"));
            }
        }
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::json;

    /// `initialize` antwortet mit Faehigkeiten - der Kern ist erreichbar.
    #[test]
    fn initialize_antwortet_mit_faehigkeiten() {
        let mut a = TorAgent::neu();
        let v = a.initialisieren(&json!({})).expect("initialize scheitert");
        assert!(v["agentCapabilities"].is_object(), "{v}");
        assert_eq!(v["protocolVersion"], chimera_acp::PROTOKOLL_VERSION);
    }

    /// `session/new` vergibt einen Namen; auf eine fremde Sitzung folgt kein
    /// Turn (sonst koennte ein Editor in eine Sitzung greifen, die er nicht
    /// angelegt hat).
    #[test]
    fn neue_sitzung_und_fremde_sitzung_wird_abgelehnt() {
        let mut a = TorAgent::neu();
        let name = a.neue_sitzung(&json!({"sessionId": "e1"})).expect("session/new");
        assert_eq!(name, "e1");
        let e = a
            .zusage("fremd", "hallo", &mut |_| {})
            .expect_err("fremde Sitzung muss abgelehnt werden");
        assert_eq!(e.code, chimera_acp::rpc::code::NICHT_ERLAUBT);
    }

    /// Zwei `session/new` vergeben **verschiedene** Namen (ACP-SESSION-002),
    /// und beide Namen duerfen einen Zug fahren -- sie zeigen auf dieselbe
    /// Hauptsitzung. Ein nicht vergebener bleibt abgelehnt.
    #[test]
    fn zwei_sitzungen_bekommen_verschiedene_namen() {
        let mut a = TorAgent::neu();
        let eins = a.neue_sitzung(&json!({"cwd": "/", "mcpServers": []})).expect("session/new 1");
        let zwei = a.neue_sitzung(&json!({"cwd": "/", "mcpServers": []})).expect("session/new 2");
        assert_ne!(eins, zwei, "zwei session/new lieferten denselben Namen");
        let d = std::env::temp_dir().join(format!("acp-zwei-{}", std::process::id()));
        let _ = std::fs::remove_file(&d);
        let horcher = std::os::unix::net::UnixListener::bind(&d).expect("Socket");
        std::thread::spawn(move || {
            for strom in horcher.incoming().flatten() {
                use std::io::{BufRead, BufReader, Write};
                let mut r = BufReader::new(strom.try_clone().unwrap());
                let mut zeile = String::new();
                let _ = r.read_line(&mut zeile);
                let mut w = strom;
                let _ = writeln!(w, r#"{{"ok":true,"text":"da"}}"#);
            }
        });
        a.socket = d.to_string_lossy().to_string();
        for name in [&eins, &zwei] {
            let r = a.zusage(name, "hallo", &mut |_| {});
            assert_eq!(r.expect("Zug auf eigener Sitzung"), "end_turn", "Sitzung {name}");
        }
        let e = a.zusage("fremd", "hallo", &mut |_| {}).expect_err("fremde Sitzung");
        assert_eq!(e.code, chimera_acp::rpc::code::NICHT_ERLAUBT);
        let _ = std::fs::remove_file(&d);
    }

    /// Ein Fortschritt-Ereignis wird als `session/update` weitergereicht,
    /// BEVOR die Antwort kommt. Ohne diesen Test waere das eine unbewachte
    /// Zusage: der Op liefert die Zeilen, aber niemand prueft, dass sie beim
    /// Editor ankommen.
    #[test]
    fn fortschritt_wird_als_update_gemeldet() {
        use std::io::{BufRead, BufReader, Write};
        let d = std::env::temp_dir().join(format!("acp-fortschritt-{}", std::process::id()));
        let _ = std::fs::remove_file(&d);
        let horcher = std::os::unix::net::UnixListener::bind(&d).expect("Socket");
        std::thread::spawn(move || {
            if let Ok((strom, _)) = horcher.accept() {
                let mut w = strom.try_clone().expect("clone");
                // **Erst den Auftrag lesen.** Ohne das antwortete der Server
                // sofort und schloss den Socket, waehrend der Client noch
                // schrieb -- unter Last traf er dann einen geschlossenen
                // Socket ("Broken pipe, os error 32", CI am 03.12.2026).
                let mut zeile = String::new();
                if let Ok(r) = strom.try_clone() {
                    BufReader::new(r).read_line(&mut zeile).ok();
                }
                // eine Zwischenzeile und dann die Endzeile
                writeln!(w, r#"{{"art":"update","ereignis":{{"art":"zustand","text":"denkt"}}}}"#).ok();
                writeln!(w, r#"{{"ok":true,"text":"fertig","anbieter":"a","modell":"m","auftraege":0}}"#).ok();
            }
        });
        let mut a = TorAgent::neu();
        a.socket = d.to_string_lossy().to_string();
        a.sitzungen = vec!["e1".into()];
        let mut gemeldet: Vec<Value> = Vec::new();
        let r = a.zusage("e1", "hallo", &mut |v| gemeldet.push(v));
        assert_eq!(r.unwrap(), "end_turn");
        assert!(!gemeldet.is_empty(), "kein Fortschritt gemeldet");
        // Der JSON-RPC-Umschlag gehoert dazu: eine Meldung ohne `method` ist
        // fuer einen Editor keine Aktualisierung.
        assert_eq!(gemeldet[0]["method"], json!("session/update"));
        assert_eq!(gemeldet[0]["params"]["sessionId"], json!("e1"));
        assert_eq!(
            gemeldet[0]["params"]["update"]["sessionUpdate"],
            json!("agent_message_chunk")
        );
        let _ = std::fs::remove_file(&d);
    }

    /// Die Socket-Tuer (24.12.2026): eine Verbindung auf dem Unix-Socket
    /// bekommt dieselbe Antwort auf `initialize` wie ueber stdio.
    #[test]
    fn socket_tuer_antwortet_auf_initialize() {
        use std::io::{BufRead, BufReader, Write};
        let ordner = std::env::temp_dir().join(format!("chimera-acp-sock-{}", std::process::id()));
        let pfad = ordner.join("acp.sock");
        let p = pfad.clone();
        std::thread::spawn(move || {
            let _ = bediene_socket(Some(&p));
        });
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
        let mut leser = BufReader::new(strom);
        let mut zeile = String::new();
        leser.read_line(&mut zeile).unwrap();
        let v: Value = serde_json::from_str(zeile.trim()).expect("Antwort ist kein JSON");
        assert!(v["result"]["agentCapabilities"].is_object(), "{v}");
        assert_eq!(v["result"]["protocolVersion"], chimera_acp::PROTOKOLL_VERSION);
        let _ = std::fs::remove_dir_all(&ordner);
    }

    /// Ohne erreichbare Sitzung sagt die Tuer das - statt stumm zu bleiben.
    #[test]
    fn ohne_sitzung_wird_der_grund_genannt() {
        let mut a = TorAgent::neu();
        a.socket = "/nirgends/sitzung.sock".into();
        a.sitzungen = vec!["e1".into()];
        let e = a.zusage("e1", "hallo", &mut |_| {}).expect_err("muss scheitern");
        assert_eq!(e.code, chimera_acp::rpc::code::NICHT_ERLAUBT);
        assert!(e.text.contains("nicht erreichbar"), "{}", e.text);
    }
}
