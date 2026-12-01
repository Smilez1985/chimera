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
use chimera_acp::{Agent, Kern};
use serde_json::Value;

/// Wohin die Tuer den Auftrag schickt (wie bei SSH ueberschreibbar).
const SITZUNG_SOCKET: &str = "/run/chimera/sitzung.sock";

/// Der Agent hinter der Tuer.
pub struct TorAgent {
    /// Die Sitzung, die `session/new` vergeben hat. ACP spricht von Sitzungen,
    /// Chimera kennt **eine** Hauptsitzung; der Name ist die Zuordnung.
    sitzung: Option<String>,
    tuer: String,
    socket: String,
}

impl TorAgent {
    pub fn neu() -> Self {
        let socket = std::env::var("CHIMERA_SITZUNG_SOCKET")
            .unwrap_or_else(|_| SITZUNG_SOCKET.to_string());
        TorAgent { sitzung: None, tuer: "acp".into(), socket }
    }

    fn auftrag(&self, text: &str) -> Result<Value, String> {
        use std::io::{BufRead, BufReader, Write};
        let strom = std::os::unix::net::UnixStream::connect(&self.socket).map_err(|e| {
            format!(
                "Die Sitzung ist nicht erreichbar ({}: {e}); es wurde nichts ausgefuehrt.",
                self.socket
            )
        })?;
        // Ein Turn kann lange dauern (Modellaufruf bis 300 s, gemessen 31 s).
        // Dieselbe Frist wie die anderen Tueren.
        let _ = strom.set_read_timeout(Some(std::time::Duration::from_secs(300)));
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
        let mut antwort = String::new();
        leser
            .read_line(&mut antwort)
            .map_err(|e| format!("keine Antwort von der Sitzung ({e})"))?;
        serde_json::from_str(&antwort).map_err(|e| format!("Antwort nicht lesbar: {e}"))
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
        // vom Client, wenn er einen mitschickt -- sonst ein fester.
        let name = params
            .get("sessionId")
            .and_then(Value::as_str)
            .map(str::to_string)
            .unwrap_or_else(|| "acp".to_string());
        self.sitzung = Some(name.clone());
        Ok(name)
    }

    fn zusage(
        &mut self,
        sitzung: &str,
        text: &str,
        _bericht: &mut dyn FnMut(Value),
    ) -> Result<String, Fehler> {
        if self.sitzung.as_deref() != Some(sitzung) {
            return Err(Fehler::neu(
                chimera_acp::rpc::code::NICHT_ERLAUBT,
                format!("unbekannte Sitzung {sitzung:?} - erst session/new"),
            ));
        }
        match self.auftrag(text) {
            Ok(a) if a["ok"] == true => Ok("end_turn".to_string()),
            Ok(a) => Err(Fehler::neu(
                chimera_acp::rpc::code::NICHT_ERLAUBT,
                format!(
                    "der Turn wurde nicht ausgefuehrt: {}",
                    a["fehler"].as_str().unwrap_or("ohne Grund")
                ),
            )),
            Err(grund) => Err(Fehler::neu(chimera_acp::rpc::code::NICHT_ERLAUBT, grund)),
        }
    }

    fn abbrechen(&mut self, _sitzung: &str) {}
}

/// Die Tuer auf stdio bedienen, bis der Client schliesst oder eine Zeile bricht.
pub fn bediene_stdio() -> chimera_acp::Ende {
    let stdin = std::io::stdin();
    let stdout = std::io::stdout();
    let mut strom = chimera_acp::Stdio::neu(stdin.lock(), stdout);
    let mut kern = Kern::neu(TorAgent::neu());
    chimera_acp::bedienen(&mut kern, &mut strom)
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

    /// Ohne erreichbare Sitzung sagt die Tuer das - statt stumm zu bleiben.
    #[test]
    fn ohne_sitzung_wird_der_grund_genannt() {
        let mut a = TorAgent::neu();
        a.socket = "/nirgends/sitzung.sock".into();
        a.sitzung = Some("e1".into());
        let e = a.zusage("e1", "hallo", &mut |_| {}).expect_err("muss scheitern");
        assert_eq!(e.code, chimera_acp::rpc::code::NICHT_ERLAUBT);
        assert!(e.text.contains("nicht erreichbar"), "{}", e.text);
    }
}
