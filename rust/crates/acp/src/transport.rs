//! Transportschicht: Der Kern kennt nur einen Bytestrom.
//!
//! Regel „ACP", Punkt 2: Der ACP-Kern spricht JSON-RPC 2.0 mit Zeilenrahmen
//! und kennt **nur einen Bytestrom**. Darunter liegen austauschbare
//! Transporte, jeder ein eigenes Stück Code mit eigenem Test — stdio
//! (Vermittler auf dem Rechner der IDE), Unix-Socket am Gateway, später
//! HTTP/WebSocket. Ein Transport kennt weder Sitzungen noch Rechte.
//!
//! Der eigentliche Zeilenrahmen ist `gemein::zeile` — hier wird nur
//! entschieden, *woher* die Bytes kommen und *wohin* sie gehen.

use std::io::{BufRead, Write};

use serde_json::Value;

use crate::kern::Kern;
use crate::Agent;

/// Ein Strom von JSON-Nachrichten, je eine Zeile.
///
/// Absichtlich klein: `lesen` liefert genau eine Nachricht oder einen Fehler
/// (`gemein::zeile::Fehler::Ende` heisst: das Gegenüber hat geschlossen).
pub trait Strom {
    fn lesen(&mut self) -> Result<Value, gemein::zeile::Fehler>;
    fn schreiben(&mut self, wert: &Value) -> Result<(), gemein::zeile::Fehler>;
}

/// Der Standardfall: stdin/stdout. Genau das, was eine IDE erwartet, wenn sie
/// einen Agenten als Prozess startet.
pub struct Stdio<R: BufRead, W: Write> {
    leser: R,
    schreiber: W,
}

impl<R: BufRead, W: Write> Stdio<R, W> {
    pub fn neu(leser: R, schreiber: W) -> Stdio<R, W> {
        Stdio { leser, schreiber }
    }
}

impl<R: BufRead, W: Write> Strom for Stdio<R, W> {
    fn lesen(&mut self) -> Result<Value, gemein::zeile::Fehler> {
        gemein::zeile::lesen(&mut self.leser, gemein::zeile::MAX_BYTES)
    }

    fn schreiben(&mut self, wert: &Value) -> Result<(), gemein::zeile::Fehler> {
        gemein::zeile::schreiben(&mut self.schreiber, wert)
    }
}

/// Wie eine Sitzung endet.
#[derive(Debug, PartialEq)]
pub enum Ende {
    /// Das Gegenüber hat die Verbindung geschlossen (der Normalfall).
    VerbindungZu,
    /// Ein Fehler im Strom: zu lange Zeile, kaputtes JSON, E/A.
    Fehler(String),
}

/// Den Kern an einen Strom hängen, bis der Strom endet.
///
/// Jede Anfrage bekommt ihre Antwort, jede Meldung des Agenten geht sofort
/// danach raus. Ein Fehler in **einer** Zeile beendet die Verbindung nicht:
/// Der Kern antwortet mit einem Fehler und macht weiter — sonst reißt ein
/// einziger Tippfehler des Clients die ganze Sitzung ab.
pub fn bedienen<A: Agent, S: Strom>(kern: &mut Kern<A>, strom: &mut S) -> Ende {
    loop {
        let wert = match strom.lesen() {
            Ok(v) => v,
            Err(gemein::zeile::Fehler::Ende) => return Ende::VerbindungZu,
            Err(gemein::zeile::Fehler::KeinObjekt(grund)) => {
                // Kein JSON: das ist ein Fehler *einer* Zeile, kein Ende.
                // Der Client bekommt die Antwort nach JSON-RPC 2.0 und darf
                // weitermachen.
                let f = crate::rpc::Fehler::neu(crate::rpc::code::PARSE, format!("kein JSON: {grund}"));
                let antwort = crate::rpc::fehlerantwort(&Value::Null, &f);
                if let Err(e) = strom.schreiben(&antwort) {
                    return Ende::Fehler(e.to_string());
                }
                continue;
            }
            Err(e) => return Ende::Fehler(e.to_string()),
        };

        let mut meldungen: Vec<Value> = Vec::new();
        // Der Bericht sammelt in einen Puffer, statt direkt in den Strom zu
        // schreiben: Kern und Strom waeren sonst gleichzeitig ausgeliehen.
        // Fuer den Mindestumfang reicht das (eine Antwort, danach ihre
        // Meldungen); echtes Streaming waehrend eines Zuges bekommt eine
        // eigene Form, wenn `session/prompt` wirklich streamt.
        let antwort = kern.bediene(&wert, &mut |m| meldungen.push(m));
        for m in &meldungen {
            if let Err(e) = strom.schreiben(m) {
                return Ende::Fehler(e.to_string());
            }
        }
        if let Some(a) = antwort {
            if let Err(e) = strom.schreiben(&a) {
                return Ende::Fehler(e.to_string());
            }
        }
    }
}

/// Wie [`bedienen`], aber mit **Lesefaden** (Entscheidung smilez, 22.12.2026).
///
/// Der Leser liest in einem eigenen Faden und legt jede Zeile in eine
/// Warteschlange; der Hauptfaden bleibt während eines Zuges frei. Darum
/// kommt `session/cancel` **während** eines laufenden Zuges an (über den
/// Abbruch-Griff des Agenten, ohne dessen Sperre) und ein zweiter
/// `session/prompt` wird angenommen und **eingereiht**: er läuft, sobald der
/// Zug davor fertig ist.
///
/// Der Zug selbst läuft in einem Arbeitsfaden; der Kern wird nur dort
/// gesperrt. Meldungen aus dem Zug (`session/update`) gehen sofort raus,
/// nicht erst am Ende.
pub fn bedienen_nebenlaeufig<A, R, W>(kern: Kern<A>, mut leser: R, schreiber: W) -> Ende
where
    A: Agent + Send + 'static,
    R: BufRead + Send + 'static,
    W: Write + Send + 'static,
{
    use std::collections::VecDeque;
    use std::sync::mpsc::{self, Sender};
    use std::sync::{Arc, Mutex};

    enum Ereignis {
        Zeile(Result<Value, gemein::zeile::Fehler>),
        Ende,
        ZugFertig,
    }

    /// Was in die Reihe kommt. Eine kaputte Zeile (kein JSON) ist kein Wert,
    /// bekommt aber wie im synchronen [`bedienen`] eine Fehlerantwort mit
    /// `id: null` -- und zwar in derselben Reihenfolge wie alles andere
    /// (Befund des gemeinsamen Kern-Tests, 29.12.2026: hier brach die
    /// Verbindung ab, wo `bedienen` antwortete und weitermachte).
    enum Arbeit {
        Wert(Value),
        ParseFehler(String),
    }

    let kern = Arc::new(Mutex::new(kern));
    let schreiber = Arc::new(Mutex::new(schreiber));
    let abbrecher = kern.lock().ok().and_then(|k| k.agent().abbrecher());

    let (tx, rx) = mpsc::channel::<Ereignis>();
    let leser_tx = tx.clone();
    std::thread::spawn(move || loop {
        match gemein::zeile::lesen(&mut leser, gemein::zeile::MAX_BYTES) {
            Err(gemein::zeile::Fehler::Ende) => {
                let _ = leser_tx.send(Ereignis::Ende);
                break;
            }
            r => {
                if leser_tx.send(Ereignis::Zeile(r)).is_err() {
                    break;
                }
            }
        }
    });

    // Ein Zug: Kern sperren, bedienen, Meldungen sofort schreiben.
    let starte_zug: fn(Arbeit, &Arc<Mutex<Kern<A>>>, &Arc<Mutex<W>>, &Sender<Ereignis>) =
        |arbeit, kern, schreiber, tx| {
            let k = Arc::clone(kern);
            let s = Arc::clone(schreiber);
            let fertig = tx.clone();
            std::thread::spawn(move || {
                match arbeit {
                    Arbeit::Wert(wert) => {
                        let antwort = match k.lock() {
                            Ok(mut k) => k.bediene(&wert, &mut |m| {
                                if let Ok(mut w) = s.lock() {
                                    let _ = gemein::zeile::schreiben(&mut *w, &m);
                                }
                            }),
                            Err(_) => None,
                        };
                        if let Some(a) = antwort {
                            if let Ok(mut w) = s.lock() {
                                let _ = gemein::zeile::schreiben(&mut *w, &a);
                            }
                        }
                    }
                    Arbeit::ParseFehler(grund) => {
                        let f = crate::rpc::Fehler::neu(
                            crate::rpc::code::PARSE,
                            format!("kein JSON: {grund}"),
                        );
                        let a = crate::rpc::fehlerantwort(&Value::Null, &f);
                        if let Ok(mut w) = s.lock() {
                            let _ = gemein::zeile::schreiben(&mut *w, &a);
                        }
                    }
                }
                let _ = fertig.send(Ereignis::ZugFertig);
            });
        };

    let mut wartend: VecDeque<Arbeit> = VecDeque::new();
    let mut laeuft = false;
    let mut eingabe_zu = false;
    loop {
        match rx.recv() {
            Ok(Ereignis::Zeile(Ok(wert))) => {
                // `session/cancel` geht nicht in die Warteschlange, sondern
                // direkt an den Abbruch-Griff: der Zug läuft ja noch.
                if let Ok(crate::rpc::Nachricht::Meldung { ref methode, ref params }) =
                    crate::rpc::deuten(&wert)
                {
                    if methode == "session/cancel" {
                        if let (Some(g), Some(s)) = (
                            abbrecher.as_ref(),
                            params.get("sessionId").and_then(Value::as_str),
                        ) {
                            g(s);
                        }
                        continue;
                    }
                }
                if laeuft {
                    wartend.push_back(Arbeit::Wert(wert));
                } else {
                    laeuft = true;
                    starte_zug(Arbeit::Wert(wert), &kern, &schreiber, &tx);
                }
            }
            // Kein JSON in einer Zeile: Antwort mit `id: null` und weiter --
            // genau wie der synchrone Weg. Die Antwort geht durch dieselbe
            // Reihe, damit die Reihenfolge dieselbe bleibt.
            Ok(Ereignis::Zeile(Err(gemein::zeile::Fehler::KeinObjekt(grund)))) => {
                if laeuft {
                    wartend.push_back(Arbeit::ParseFehler(grund));
                } else {
                    laeuft = true;
                    starte_zug(Arbeit::ParseFehler(grund), &kern, &schreiber, &tx);
                }
            }
            Ok(Ereignis::Zeile(Err(gemein::zeile::Fehler::Ende))) | Ok(Ereignis::Ende) => {
                // Verbindung zu: laufenden Zug und die Warteschlange noch
                // zu Ende fahren, dann Schluss -- kein angenommener Prompt
                // geht verloren.
                eingabe_zu = true;
                if !laeuft && wartend.is_empty() {
                    return Ende::VerbindungZu;
                }
            }
            Ok(Ereignis::Zeile(Err(e))) => {
                return Ende::Fehler(e.to_string());
            }
            Ok(Ereignis::ZugFertig) => {
                laeuft = false;
                if let Some(wert) = wartend.pop_front() {
                    laeuft = true;
                    starte_zug(wert, &kern, &schreiber, &tx);
                } else if eingabe_zu {
                    return Ende::VerbindungZu;
                }
            }
            Err(_) => return Ende::VerbindungZu,
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::rpc;
    use std::io::Cursor;

    /// Ein Agent, der nur `initialize` beantwortet und einen Zug mit einer
    /// Aktualisierung fuehrt.
    struct Attrappe;

    impl Agent for Attrappe {
        fn initialisieren(&mut self, _params: &Value) -> Result<Value, rpc::Fehler> {
            Ok(crate::faehigkeiten())
        }
        fn neue_sitzung(&mut self, _params: &Value) -> Result<String, rpc::Fehler> {
            Ok("s1".into())
        }
        fn zusage(
            &mut self,
            sitzung: &str,
            _text: &str,
            bericht: &mut dyn FnMut(Value),
        ) -> Result<String, rpc::Fehler> {
            bericht(rpc::meldung(
                "session/update",
                serde_json::json!({ "sessionId": sitzung, "update": { "sessionUpdate": "agent_message_chunk" } }),
            ));
            Ok("end_turn".into())
        }
    }

    /// Ein Strom aus einer festen Eingabe; die Ausgabe sammelt in `Vec<u8>`.
    fn strom(eingabe: &str) -> Stdio<Cursor<Vec<u8>>, Vec<u8>> {
        Stdio::neu(Cursor::new(eingabe.as_bytes().to_vec()), Vec::new())
    }

    fn ausgaben(s: &Stdio<Cursor<Vec<u8>>, Vec<u8>>) -> Vec<Value> {
        String::from_utf8_lossy(&s.schreiber)
            .lines()
            .map(|z| serde_json::from_str(z).unwrap())
            .collect()
    }

    #[test]
    fn drei_anfragen_drei_antworten() {
        let mut s = strom(concat!(
            r#"{"jsonrpc":"2.0","id":1,"method":"initialize","params":{}}"#,
            "\n",
            r#"{"jsonrpc":"2.0","id":2,"method":"session/new","params":{"cwd":"/","mcpServers":[]}}"#,
            "\n",
            r#"{"jsonrpc":"2.0","id":3,"method":"session/prompt","params":{"sessionId":"s1","prompt":[{"type":"text","text":"hi"}]}}"#,
            "\n"
        ));
        let mut k = Kern::neu(Attrappe);
        assert_eq!(bedienen(&mut k, &mut s), Ende::VerbindungZu);
        let a = ausgaben(&s);
        assert_eq!(a.len(), 4, "drei Antworten und eine Aktualisierung: {a:?}");
        assert_eq!(a[0]["id"], serde_json::json!(1));
        assert_eq!(a[1]["result"]["sessionId"], serde_json::json!("s1"));
        // Die Meldung kommt VOR der Antwort des Zuges -- sonst saehe der
        // Client die Aktualisierung erst nach dem Ende.
        assert_eq!(a[2]["method"], serde_json::json!("session/update"));
        assert_eq!(a[3]["result"]["stopReason"], serde_json::json!("end_turn"));
    }

    // Eine kaputte Zeile beendet die Sitzung NICHT: Der Client bekommt einen
    // Fehler und die naechste Anfrage wird noch beantwortet.
    #[test]
    fn kaputte_zeile_beendet_die_verbindung_nicht() {
        let mut s = strom(concat!(
            "das ist kein json\n",
            r#"{"jsonrpc":"2.0","id":5,"method":"initialize","params":{}}"#,
            "\n"
        ));
        let mut k = Kern::neu(Attrappe);
        assert_eq!(bedienen(&mut k, &mut s), Ende::VerbindungZu);
        let a = ausgaben(&s);
        assert_eq!(a.len(), 2);
        assert_eq!(a[0]["error"]["code"], serde_json::json!(rpc::code::PARSE));
        assert_eq!(a[1]["id"], serde_json::json!(5));
    }

    #[test]
    fn leere_eingabe_endet_ohne_ausgabe() {
        let mut s = strom("");
        let mut k = Kern::neu(Attrappe);
        assert_eq!(bedienen(&mut k, &mut s), Ende::VerbindungZu);
        assert!(ausgaben(&s).is_empty());
    }

    // Eine Meldung bekommt keine Antwort -- weder vorher noch nachher.
    #[test]
    fn meldung_ohne_id_erzeugt_keine_ausgabe() {
        let mut s = strom(concat!(
            r#"{"jsonrpc":"2.0","method":"session/cancel","params":{"sessionId":"s1"}}"#,
            "\n"
        ));
        let mut k = Kern::neu(Attrappe);
        bedienen(&mut k, &mut s);
        assert!(ausgaben(&s).is_empty());
    }

    /// Ein Agent, der im Zug auf einen Abbruch wartet (Warteschlange statt
    /// `sleep`: der Abbruch-Griff schickt die Freigabe).
    struct Wartend {
        freigabe_tx: std::sync::mpsc::Sender<()>,
        freigabe_rx: std::sync::Mutex<std::sync::mpsc::Receiver<()>>,
        zaehler: std::sync::atomic::AtomicUsize,
    }

    impl Wartend {
        fn neu() -> (Wartend, std::sync::mpsc::Receiver<()>) {
            let (tx, rx) = std::sync::mpsc::channel();
            (
                Wartend {
                    freigabe_tx: tx,
                    freigabe_rx: std::sync::Mutex::new(rx),
                    zaehler: std::sync::atomic::AtomicUsize::new(0),
                },
                // Der Test horcht nicht selbst; nur der Abbruch-Griff schickt.
                std::sync::mpsc::channel().1,
            )
        }
    }

    impl Agent for Wartend {
        fn initialisieren(&mut self, _p: &Value) -> Result<Value, rpc::Fehler> {
            Ok(crate::faehigkeiten())
        }
        fn neue_sitzung(&mut self, _p: &Value) -> Result<String, rpc::Fehler> {
            Ok("s1".into())
        }
        fn zusage(
            &mut self,
            _s: &str,
            text: &str,
            _b: &mut dyn FnMut(Value),
        ) -> Result<String, rpc::Fehler> {
            let n = self.zaehler.fetch_add(1, std::sync::atomic::Ordering::SeqCst);
            if n == 0 {
                // Erster Zug: wartet auf Freigabe durch den Abbruch-Griff.
                // Die Frist steht nur fuer den Test (ohne Lesefaden kaeme die
                // Freigabe nie an -- dann rot statt haengen).
                let rx = self.freigabe_rx.lock().unwrap();
                match rx.recv_timeout(std::time::Duration::from_millis(800)) {
                    Ok(()) => return Ok("cancelled".into()),
                    Err(_) => return Ok("kein_abbruch".into()),
                }
            }
            Ok(format!("end:{text}"))
        }
        fn abbrecher(&self) -> Option<Box<dyn Fn(&str) + Send + Sync>> {
            let tx = self.freigabe_tx.clone();
            Some(Box::new(move |_s: &str| {
                let _ = tx.send(());
            }))
        }
    }

    // Lesefaden: `session/cancel` kommt WAEHREND eines laufenden Zuges an.
    // Ohne den Lesefaden wird die Zeile erst nach dem Zug gelesen -- der Zug
    // laeuft in die Frist und antwortet "kein_abbruch" (rot).
    #[test]
    fn cancel_kommt_waehrend_des_zuges_an() {
        let (agent, _g) = Wartend::neu();
        let eingabe = concat!(
            r#"{"jsonrpc":"2.0","id":0,"method":"initialize","params":{}}"#,
            "\n",
            r#"{"jsonrpc":"2.0","id":1,"method":"session/prompt","params":{"sessionId":"s1","prompt":[{"type":"text","text":"lang"}]}}"#,
            "\n",
            r#"{"jsonrpc":"2.0","method":"session/cancel","params":{"sessionId":"s1"}}"#,
            "\n"
        );
        let leser = std::io::Cursor::new(eingabe.as_bytes().to_vec());
        let schreiber: std::sync::Arc<std::sync::Mutex<Vec<u8>>> =
            std::sync::Arc::new(std::sync::Mutex::new(Vec::new()));
        struct Teile(std::sync::Arc<std::sync::Mutex<Vec<u8>>>);
        impl Write for Teile {
            fn write(&mut self, b: &[u8]) -> std::io::Result<usize> {
                self.0.lock().unwrap().extend_from_slice(b);
                Ok(b.len())
            }
            fn flush(&mut self) -> std::io::Result<()> {
                Ok(())
            }
        }
        let s2 = Teile(std::sync::Arc::clone(&schreiber));
        bedienen_nebenlaeufig(Kern::neu(agent), leser, s2);
        let roh = String::from_utf8_lossy(&schreiber.lock().unwrap()).to_string();
        let werte: Vec<Value> =
            roh.lines().filter_map(|z| serde_json::from_str(z).ok()).collect();
        let antwort = werte
            .iter()
            .find(|v| v.get("id") == Some(&serde_json::json!(1)))
            .expect("Antwort auf den Zug fehlt");
        assert_eq!(
            antwort["result"]["stopReason"],
            serde_json::json!("cancelled"),
            "cancel muss waehrend des Zuges ankommen: {roh}"
        );
    }

    // Gegenprobe (dokumentiert den Unterschied): mit dem synchronen bedienen
    // wird die cancel-Zeile erst NACH dem Zug gelesen -- der Zug laeuft in
    // die Frist ("kein_abbruch"). Wer bedienen_nebenlaeufig wieder auf
    // bedienen umstellt, macht cancel_kommt_waehrend_des_zuges_an rot.
    #[test]
    fn ohne_lesefaden_kommt_cancel_nicht_an() {
        let (agent, _g) = Wartend::neu();
        let eingabe = concat!(
            r#"{"jsonrpc":"2.0","id":0,"method":"initialize","params":{}}"#,
            "\n",
            r#"{"jsonrpc":"2.0","id":1,"method":"session/prompt","params":{"sessionId":"s1","prompt":[{"type":"text","text":"lang"}]}}"#,
            "\n",
            r#"{"jsonrpc":"2.0","method":"session/cancel","params":{"sessionId":"s1"}}"#,
            "\n"
        );
        let mut s = strom(eingabe);
        let mut k = Kern::neu(agent);
        bedienen(&mut k, &mut s);
        let a = ausgaben(&s);
        let antwort = a.iter().find(|v| v.get("id") == Some(&serde_json::json!(1))).unwrap();
        assert_eq!(antwort["result"]["stopReason"], serde_json::json!("kein_abbruch"));
    }

    // Zwei Prompts hintereinander: der zweite wird angenommen und eingereiht,
    // er laeuft nach dem ersten -- keine Zeile geht verloren.
    #[test]
    fn zweiter_prompt_wird_eingereiht() {
        let (agent, _g) = Wartend::neu();
        let eingabe = concat!(
            r#"{"jsonrpc":"2.0","id":0,"method":"initialize","params":{}}"#,
            "\n",
            r#"{"jsonrpc":"2.0","id":1,"method":"session/prompt","params":{"sessionId":"s1","prompt":[{"type":"text","text":"eins"}]}}"#,
            "\n",
            r#"{"jsonrpc":"2.0","id":2,"method":"session/prompt","params":{"sessionId":"s1","prompt":[{"type":"text","text":"zwei"}]}}"#,
            "\n"
        );
        let leser = std::io::Cursor::new(eingabe.as_bytes().to_vec());
        let schreiber: std::sync::Arc<std::sync::Mutex<Vec<u8>>> =
            std::sync::Arc::new(std::sync::Mutex::new(Vec::new()));
        struct Teile(std::sync::Arc<std::sync::Mutex<Vec<u8>>>);
        impl Write for Teile {
            fn write(&mut self, b: &[u8]) -> std::io::Result<usize> {
                self.0.lock().unwrap().extend_from_slice(b);
                Ok(b.len())
            }
            fn flush(&mut self) -> std::io::Result<()> {
                Ok(())
            }
        }
        let s2 = Teile(std::sync::Arc::clone(&schreiber));
        bedienen_nebenlaeufig(Kern::neu(agent), leser, s2);
        let roh = String::from_utf8_lossy(&schreiber.lock().unwrap()).to_string();
        let werte: Vec<Value> =
            roh.lines().filter_map(|z| serde_json::from_str(z).ok()).collect();
        let eins = werte.iter().find(|v| v.get("id") == Some(&serde_json::json!(1)));
        let zwei = werte.iter().find(|v| v.get("id") == Some(&serde_json::json!(2)));
        assert!(eins.is_some(), "erste Antwort fehlt: {roh}");
        assert!(zwei.is_some(), "zweiter Prompt verloren: {roh}");
        assert_eq!(zwei.unwrap()["result"]["stopReason"], serde_json::json!("end:zwei"));
    }

    // Jede Ausgabe ist genau eine Zeile -- auch wenn der Text im Prompt einen
    // Zeilenumbruch enthaelt.
    #[test]
    fn ausgabe_ist_eine_zeile_je_nachricht() {
        let mut s = strom(concat!(
            r#"{"jsonrpc":"2.0","id":0,"method":"initialize","params":{}}"#,
            "\n",
            r#"{"jsonrpc":"2.0","id":1,"method":"session/prompt","params":{"sessionId":"s1","prompt":[{"type":"text","text":"zeile1\nzeile2"}]}}"#,
            "\n"
        ));
        let mut k = Kern::neu(Attrappe);
        bedienen(&mut k, &mut s);
        let roh = String::from_utf8_lossy(&s.schreiber).to_string();
        assert_eq!(roh.lines().count(), 3, "initialize, Meldung und Antwort, je eine Zeile");
        assert!(roh.ends_with('\n'));
    }
}
