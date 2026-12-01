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
//! Der Unix-Socket und der Vermittler fuer Editoren auf einem anderen Rechner
//! kommen spaeter; sie aendern an diesem Kern nichts, weil der Transport keine
//! Rechte kennt (Design: "Ein Transport kennt weder Sitzungen noch Rechte;
//! beides gehoert dem Kern").
//!
//! **Was diese Fassung kann - und was nicht.** `initialize` antwortet mit den
//! Faehigkeiten des Kerns. `session/new`, `session/prompt` und `session/cancel`
//! antworten mit einem **benannten** Fehler: der Agent ist noch nicht
//! angebunden (er braucht die Hauptsitzung). Kein stilles Schweigen, kein
//! Absturz - der Editor sieht, woran er ist.

use chimera_acp::rpc::Fehler;
use chimera_acp::{Agent, Kern};
use serde_json::Value;

/// Der Agent hinter der Tuer - im ersten Schritt nur die Auskunft.
pub struct TorAgent;

impl Agent for TorAgent {
    fn initialisieren(&mut self, _params: &Value) -> Result<Value, Fehler> {
        // Ehrlich: nur, was wirklich geht. Kein `loadSession`, keine Bilder,
        // kein Ton, kein eingebetteter Kontext - der Kern meldet das selbst.
        Ok(chimera_acp::faehigkeiten())
    }

    fn neue_sitzung(&mut self, _params: &Value) -> Result<String, Fehler> {
        Err(nicht_angebunden("session/new"))
    }

    fn zusage(
        &mut self,
        _sitzung: &str,
        _text: &str,
        _bericht: &mut dyn FnMut(Value),
    ) -> Result<String, Fehler> {
        Err(nicht_angebunden("session/prompt"))
    }

    fn abbrechen(&mut self, _sitzung: &str) {}
}

fn nicht_angebunden(methode: &str) -> Fehler {
    Fehler::neu(
        chimera_acp::rpc::code::NICHT_ERLAUBT,
        format!(
            "{methode}: der Agent ist an dieser Tuer noch nicht angebunden \
             (die Hauptsitzung folgt) - initialize beantwortet sie"
        ),
    )
}

/// Die Tuer auf stdio bedienen, bis der Client schliesst oder eine Zeile bricht.
pub fn bediene_stdio() -> chimera_acp::Ende {
    let stdin = std::io::stdin();
    let stdout = std::io::stdout();
    let mut strom = chimera_acp::Stdio::neu(stdin.lock(), stdout);
    let mut kern = Kern::neu(TorAgent);
    chimera_acp::bedienen(&mut kern, &mut strom)
}

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::json;

    /// `initialize` antwortet mit Faehigkeiten - der Kern ist erreichbar.
    #[test]
    fn initialize_antwortet_mit_faehigkeiten() {
        let mut a = TorAgent;
        let v = a.initialisieren(&json!({})).expect("initialize scheitert");
        assert!(v["agentCapabilities"].is_object(), "{v}");
        assert_eq!(v["protocolVersion"], chimera_acp::PROTOKOLL_VERSION);
    }

    /// Die anderen Methoden sagen **warum** sie nicht gehen - kein Schweigen.
    #[test]
    fn sitzung_und_prompt_sagen_dass_sie_fehlen() {
        let mut a = TorAgent;
        let e = a.neue_sitzung(&json!({})).unwrap_err();
        assert_eq!(e.code, chimera_acp::rpc::code::NICHT_ERLAUBT);
        assert!(e.text.contains("noch nicht angebunden"), "{}", e.text);
        let mut bericht = |_v: Value| {};
        let e = a.zusage("s1", "hallo", &mut bericht).unwrap_err();
        assert!(e.text.contains("session/prompt"), "{}", e.text);
    }
}
