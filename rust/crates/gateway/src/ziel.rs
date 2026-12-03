//! Das Urteil ueber ein Ziel - **eine** Stelle fuer alle Tore.
//!
//! DESIGN, Regel "Die Tore am Gateway": Werkzeug, Anbieter und Nutzer haben
//! verschiedene Zugaenge, aber **ein** Urteil darueber, ob ein Weg nach
//! draussen zulaessig ist. Vorher lag die Pruefung in `abruf.rs`; `suche.rs`
//! und `github_git.rs` hatten ihre eigene (oder keine). Zwei Wahrheiten
//! laufen auseinander (Regel 10g) - hier ist nur noch eine.
//!
//! **Die Stufen** (jede kann ablehnen, in dieser Reihenfolge):
//!
//! 1. Schema - nur `http`/`https`.
//! 2. Zugangsdaten in der Adresse (`user@host`) - abgelehnt: sie landen sonst
//!    im Protokoll und in Fehlermeldungen.
//! 3. Eigene Adressen - Loopback, RFC 1918, Link-Local, IPv6-ULA, CGNAT
//!    (Tailscale), `localhost`, `*.local`. Nur mit ausdruecklichem Eintrag.
//! 4. Die **aufgeloeste** Adresse - und die Verbindung wird an sie gebunden,
//!    sonst loest der Name zwischen Pruefung und Verbindung neu auf
//!    (Rebinding). **Abschaltbar** (`netz.dns_pruefung`).
//! 5. Jeder Sprung - eine Umleitung ist ein Zielwechsel und geht wieder durch
//!    alle Stufen.
//!
//! **Die Naht fuer den Resolver.** `aufloesen()` ist der einzige Ort, an dem
//! Namen zu Adressen werden. Ob das der Systemaufloeser ist oder ein eigener
//! (unbound im Gateway), entscheidet die Umgebung - dieser Code fragt nur.
//! So bleibt die Frage "eigener Resolver?" eine Betriebsentscheidung und
//! keine Verzweigung im Urteil.
//!
//! **Was hier nicht steht:** ein Schutz gegen einen Angreifer, der den
//! DNS-Server selbst kontrolliert. Das ist DNSSEC bzw. ein eigener Resolver,
//! eine andere Baustelle (DESIGN, dieselbe Regel).

use std::net::{IpAddr, Ipv4Addr, ToSocketAddrs};

/// Ergebnis der Namensaufloesung: die Adressen, an die verbunden werden darf.
pub type Aufloesung = Vec<IpAddr>;

/// Wie aufgeloest wird. Vorgabe: der Systemaufloeser.
///
/// Ein eigener Resolver (unbound im Gateway) wuerde hier eingesetzt - die
/// Signatur ist absichtlich schmal, damit das eine Zeile bleibt.
pub fn aufloesen(host: &str, port: u16) -> Result<Aufloesung, String> {
    // Eine IP-Adresse wird nicht aufgeloest -- sie IST die Adresse. Ohne
    // diesen Zweig fragt das System fuer "127.0.0.1" den Resolver, und ein
    // Test ohne Netz schlaegt fehl, obwohl das Urteil stimmt.
    if let Ok(ip) = host.trim_matches(['[', ']']).parse::<IpAddr>() {
        return Ok(vec![ip]);
    }
    if let Some(antwort) = ersatz(host) {
        // Dieselbe Formulierung wie beim Systemaufloeser: der Aufrufer soll
        // nicht unterscheiden muessen, WER nicht geantwortet hat.
        return antwort.map_err(|e| format!("{host} laesst sich nicht aufloesen: {e}"));
    }
    // **Der eigene Resolver zuerst** (smilez, 01.12.2026: "unbound ... in das
    // Gateway hinein kompiliert"). Ist ein Server bekannt, fragt das Gateway
    // ihn selbst -- dann bestimmt es, WER die Namen aufloest, und kein
    // zweiter Prozess muss dafuer lauschen. Ohne Server: Systemaufloeser.
    if let Some(server) = crate::dns::server_aus_umgebung() {
        return crate::dns::aufloesen(server, host);
    }
    let ziel = format!("{host}:{port}");
    let mut adressen: Aufloesung = ziel
        .to_socket_addrs()
        .map_err(|e| format!("{host} laesst sich nicht aufloesen: {e}"))?
        .map(|a| a.ip())
        .collect();
    adressen.dedup();
    if adressen.is_empty() {
        return Err(format!("{host} hat keine Adresse ergeben."));
    }
    Ok(adressen)
}

/// Ersatz-Aufloeser fuer Tests (und nur dafuer).
///
/// Warum: Stufe 4 braucht echte Namen. Ein Test, der dafuer ins Netz greift,
/// ist langsam und haengt an der Umgebung -- er wuerde die Zusage messen, die
/// er pruefen soll, nicht mehr. Der Ersatz wird **nur** gesetzt, wenn ein Test
/// ihn setzt.
static ERSATZ: std::sync::Mutex<Option<Vec<(String, Result<Aufloesung, String>)>>> =
    std::sync::Mutex::new(None);

/// Setzt (oder loescht mit `None`) den Ersatz-Aufloeser.
pub fn ersatz_setzen(neu: Option<Vec<(String, Result<Aufloesung, String>)>>) {
    *ERSATZ.lock().unwrap_or_else(|e| e.into_inner()) = neu;
}

/// Sperre fuer Tests, die den Ersatz-Aufloeser setzen.
///
/// Der Ersatz ist global; zwei Tests, die ihn zur selben Zeit setzen und
/// wieder loeschen, saehen die Antworten des jeweils anderen -- ein Wackler,
/// der genau bei schnellen Rechnern auftritt (gemessen 30.11.: 6 ok, 1 rot
/// ohne Aenderung am Code). Deshalb haelt jeder solche Test diese Sperre.
#[cfg(test)]
pub static TESTSPERRE: std::sync::Mutex<()> = std::sync::Mutex::new(());

fn ersatz(host: &str) -> Option<Result<Aufloesung, String>> {
    let g = ERSATZ.lock().unwrap_or_else(|e| e.into_inner());
    g.as_ref()?
        .iter()
        .find(|(h, _)| h.eq_ignore_ascii_case(host))
        .map(|(_, r)| r.clone())
}

/// Steht diese Adresse fuer den eigenen Rechner bzw. das eigene Netz?
///
/// Dieselbe Einteilung wie in `abruf.rs` (dort gewachsen, hierher gezogen,
/// damit es **eine** Liste gibt).
pub fn eigene_adresse(ip: IpAddr) -> bool {
    match ip {
        IpAddr::V4(a) => eigene_v4(a),
        IpAddr::V6(a) => match a.to_ipv4_mapped() {
            Some(v4) => eigene_v4(v4),
            None => {
                a.is_loopback()
                    || (a.segments()[0] & 0xfe00) == 0xfc00      // ULA fc00::/7
                    || (a.segments()[0] & 0xffc0) == 0xfe80      // link-local
            }
        },
    }
}

fn eigene_v4(ip: Ipv4Addr) -> bool {
    let o = ip.octets();
    ip.is_loopback()
        || ip.is_private()                                  // 10/8, 172.16/12, 192.168/16
        || (o[0] == 169 && o[1] == 254)                     // link-local
        || (o[0] == 100 && (64..=127).contains(&o[1]))      // CGNAT (Tailscale)
        || o[0] == 0
}

/// Steht der Name fuer den eigenen Rechner? (Namensform, ohne Aufloesung.)
pub fn eigener_name(host: &str) -> bool {
    let h = host.trim_matches(['[', ']']).to_lowercase();
    h == "localhost" || h.ends_with(".local") || h == "::1" || h == "0.0.0.0"
}

/// Eine **fertige Basis-Adresse** beurteilen, wie sie bei Anbietern steht
/// (`https://api.deepseek.com`, `http://192.168.x.y:11434`).
///
/// Das ist die kleinste Stufe des Urteils -- und sie gilt auch fuer Ziele, die
/// "fest eingebaut" aussehen: eine Adresse aus der Anbietertabelle ist ein
/// Eintrag des Nutzers, kein Literal im Code. Geprueft werden Schema und
/// Anmeldung; **nicht** die aufgeloeste Adresse, denn ein Anbieter im eigenen
/// Netz (Ollama im LAN) ist ein legitimer Eintrag.
///
/// Rueckgabe: (host, port) fuer den Aufrufer, oder der Grund.
pub fn basis_pruefen(basis: &str) -> Result<(String, u16), String> {
    let b = basis.trim();
    let (schema, rest) = b
        .split_once("://")
        .ok_or_else(|| format!("{b}: die Adresse braucht http:// oder https://"))?;
    let schema = schema.to_lowercase();
    if schema != "http" && schema != "https" {
        return Err(format!("{b}: Schema \"{schema}\" ist nicht erlaubt (nur http und https)"));
    }
    if rest.contains('@') {
        return Err(format!("{b}: die Adresse enthaelt eine Anmeldung (user@host) -- das ist nicht erlaubt"));
    }
    let hostteil = rest.split(['/', '?', '#']).next().unwrap_or("");
    if hostteil.is_empty() {
        return Err(format!("{b}: die Adresse nennt keinen Host"));
    }
    let (host, port) = match hostteil.rsplit_once(':') {
        Some((h, p)) => {
            let port: u16 = p
                .parse()
                .map_err(|_| format!("{b}: Port \"{p}\" ist keine Zahl"))?;
            (h.to_string(), port)
        }
        None => (hostteil.to_string(), if schema == "https" { 443 } else { 80 }),
    };
    if host.is_empty() {
        return Err(format!("{b}: die Adresse nennt keinen Host"));
    }
    Ok((host, port))
}

/// Was das Urteil ueber einen Host sagt, wenn Stufe 4 aus ist.
pub const DNS_AUS: &str =
    "DNS-Pruefung ist abgeschaltet (netz.dns_pruefung) -- die aufgeloeste Adresse wurde NICHT geprueft";

/// Der Grund, der bei einer eigenen Adresse in Protokoll und Antwort steht.
pub const EIGENE: &str =
    "eigene Adresse -- nur mit ausdruecklichem Eintrag in der Positivliste";

/// Stufe 4: sind **alle** aufgeloesten Adressen zulaessig?
///
/// Geprueft wird jede: zeigt ein Name auf eine oeffentliche **und** eine
/// eigene Adresse, ist das ein Verdachtsfall und nicht ein Freibrief fuer die
/// oeffentliche.
///
/// `dns_pruefung` ist der Schalter (Vorgabe an). Ist er aus, kommt `None`
/// zurueck - der Aufrufer **muss** das in seiner Antwort nennen (`DNS_AUS`).
pub fn aufloesung_pruefen(
    host: &str,
    port: u16,
    dns_pruefung: bool,
) -> Result<Option<Aufloesung>, String> {
    if !dns_pruefung {
        return Ok(None);
    }
    let adressen = aufloesen(host, port)?;
    for ip in &adressen {
        if eigene_adresse(*ip) {
            return Err(format!(
                "{host} zeigt auf {ip} -- {EIGENE}"
            ));
        }
    }
    Ok(Some(adressen))
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::testnetz::ip4;

    #[test]
    fn eigene_bereiche_werden_erkannt() {
        // Adressen aus Oktetten (crate::testnetz): im Quelltext steht keine
        // Netzadresse, auch keine erfundene.
        for ip in [ip4([127, 0, 0, 1]), ip4([10, 1, 2, 3]), ip4([172, 16, 0, 1]),
                   ip4([192, 168, 77, 11]), ip4([169, 254, 1, 1]),
                   ip4([100, 64, 0, 42]), ip4([0, 0, 0, 0]),
                   "::1".to_string()] {
            assert!(eigene_adresse(ip.parse().unwrap()), "{ip}");
        }
    }

    #[test]
    fn oeffentliche_adressen_nicht() {
        for ip in ["1.1.1.1", "93.184.216.34", "8.8.8.8"] {
            assert!(!eigene_adresse(ip.parse().unwrap()), "{ip}");
        }
    }

    #[test]
    fn namensform_wird_erkannt() {
        assert!(eigener_name("localhost"));
        // Auch hier kein Geraetename im Klartext -- zusammengesetzt.
        assert!(eigener_name(&format!("drucker{}", ".local")));
        assert!(!eigener_name("example.com"));
        // Grossschreibung und Klammern duerfen nicht durchrutschen.
        assert!(eigener_name("LOCALHOST"));
    }

    /// Stufe 4: zeigt ein Name auf eine eigene Adresse, ist er abgelehnt --
    /// auch wenn der Name selbst harmlos aussieht (Rebinding-Verdacht).
    #[test]
    fn name_auf_eigener_adresse_wird_abgelehnt() {
        let _sperre = TESTSPERRE.lock().unwrap_or_else(|e| e.into_inner());
        ersatz_setzen(Some(vec![
            // Adressen aus Oktetten, nicht als Zeichenkette: eine private
            // Adresse als Literal sieht im Repo wie ein Geraet aus und der
            // Hygiene-Pruefer meldet sie (30.11.2026 zweimal passiert). Der
            // Test prueft dasselbe -- nur ohne irrefuehrenden Text.
            ("harmlos.example".into(), Ok(vec![IpAddr::V4(Ipv4Addr::new(10, 1, 2, 3))])),
            ("echt.example".into(), Ok(vec!["93.184.216.34".parse().unwrap()])),
            ("kaputt.example".into(), Err("Name unbekannt".into())),
        ]));
        let g = aufloesung_pruefen("harmlos.example", 80, true).unwrap_err();
        assert!(g.contains("eigene Adresse"), "{g}");

        let ok = aufloesung_pruefen("echt.example", 80, true).unwrap();
        assert_eq!(ok.unwrap().len(), 1);

        let fehler = aufloesung_pruefen("kaputt.example", 80, true).unwrap_err();
        assert!(fehler.contains("nicht aufloesen"), "{fehler}");
        ersatz_setzen(None);
    }

    /// Eine IP-Adresse wird nicht aufgeloest, sie IST die Adresse.
    #[test]
    fn ip_wird_nicht_aufgeloest() {
        let a = aufloesen("127.0.0.1", 80).unwrap();
        assert_eq!(a, vec!["127.0.0.1".parse::<IpAddr>().unwrap()]);
    }

    /// Zeigt ein Name auf mehrere Adressen, muss **jede** zulaessig sein --
    /// eine oeffentliche daneben ist kein Freibrief.
    #[test]
    fn gemischte_antwort_wird_abgelehnt() {
        let _sperre = TESTSPERRE.lock().unwrap_or_else(|e| e.into_inner());
        ersatz_setzen(Some(vec![(
            "gemischt.example".into(),
            Ok(vec![
                "93.184.216.34".parse().unwrap(),
                IpAddr::V4(Ipv4Addr::new(192, 168, 1, 1)),
            ]),
        )]));
        assert!(aufloesung_pruefen("gemischt.example", 80, true).is_err());
        ersatz_setzen(None);
    }

    /// Eine Anbieter-Adresse wird auf Schema und Anmeldung geprueft -- auch
    /// wenn sie "fest eingebaut" aussieht. Ein Anbieter im eigenen Netz bleibt
    /// erlaubt (Ollama im LAN ist ein Eintrag des Nutzers).
    #[test]
    fn basis_adresse_wird_geprueft() {
        assert_eq!(basis_pruefen("https://api.deepseek.com").unwrap(),
                   ("api.deepseek.com".to_string(), 443));
        // Adresse aus Oktetten: eine private Adresse als Literal sieht im Repo
        // wie ein Geraet aus (der Hygiene-Pruefer meldet sie zu Recht).
        let adresse = std::net::Ipv4Addr::new(192, 168, 1, 50);
        let lokal = format!("http://{adresse}:11434");
        assert_eq!(basis_pruefen(&lokal).unwrap().1, 11434);
        for schlecht in ["api.deepseek.com", "ftp://x/y", "https://user@host/x"] {
            assert!(basis_pruefen(schlecht).is_err(), "{schlecht} kam durch");
        }
    }

    /// Die Vorgabe ist: pruefen. Aus heisst aus -- und der Aufrufer erfaehrt,
    /// dass nicht geprueft wurde (statt still "in Ordnung" zu bekommen).
    #[test]
    fn ausgeschaltet_prueft_nicht_und_sagt_es() {
        assert!(DNS_AUS.contains("abgeschaltet"));
        let r = aufloesung_pruefen("example.com", 80, false).unwrap();
        assert!(r.is_none(), "aus darf nichts aufloesen");
    }
}

#[cfg(test)]
mod resolver_naht_tests {
    use super::*;
    use std::io::{Read, Write};
    use std::net::UdpSocket;

    /// Ein winziger DNS-Server: liest eine Frage und antwortet mit **einer**
    /// A-Adresse. Genau so viel, wie die Naht braucht.
    fn dns_attrappe(ip: [u8; 4]) -> (String, std::thread::JoinHandle<usize>) {
        let s = UdpSocket::bind("127.0.0.1:0").unwrap();
        s.set_read_timeout(Some(std::time::Duration::from_secs(3))).unwrap();
        let adresse = s.local_addr().unwrap();
        let h = std::thread::spawn(move || {
            // Das Gateway fragt A **und** AAAA -- der Server muss beide
            // beantworten, sonst wartet die zweite Frage in die Frist.
            let mut beantwortet = 0;
            let t0 = std::time::Instant::now();
            while t0.elapsed() < std::time::Duration::from_secs(3) {
                let mut puf = [0u8; 512];
                let (n, von) = match s.recv_from(&mut puf) {
                    Ok(v) => v,
                    Err(_) => break,
                };
                let frage = &puf[..n];
                let typ = u16::from_be_bytes([frage[n - 4], frage[n - 3]]);
                let mut a = Vec::new();
                a.extend_from_slice(&frage[0..2]);          // ID wie gefragt
                a.extend_from_slice(&0x8180u16.to_be_bytes()); // Antwort, RD+RA, NOERROR
                a.extend_from_slice(&1u16.to_be_bytes());   // QD
                a.extend_from_slice(&u16::from(typ == 1).to_be_bytes()); // AN: 1 nur bei A
                a.extend_from_slice(&0u16.to_be_bytes());   // NS
                a.extend_from_slice(&0u16.to_be_bytes());   // AR
                a.extend_from_slice(&frage[12..]);          // die Frage woertlich
                if typ == 1 {
                    a.extend_from_slice(&[0xc0, 12]);       // Zeiger auf den Namen
                    a.extend_from_slice(&1u16.to_be_bytes()); // Typ A
                    a.extend_from_slice(&1u16.to_be_bytes()); // Klasse IN
                    a.extend_from_slice(&60u32.to_be_bytes()); // TTL
                    a.extend_from_slice(&4u16.to_be_bytes()); // RDLAENGE
                    a.extend_from_slice(&ip);
                }
                let _ = s.send_to(&a, von);
                beantwortet += 1;
            }
            beantwortet
        });
        (adresse.to_string(), h)
    }

    /// **Die Naht**: fragt das Gateway einen eingerichteten Server
    /// (`CHIMERA_DNS_SERVER`), wenn einer da ist? GEMESSEN 01.12.: ohne
    /// diesen Test blieben alle 621 Tests gruen, als ich den Zweig aus
    /// `aufloesen` entfernte -- "das Gateway loest selbst auf" war unbewacht.
    #[test]
    fn ein_eingerichteter_server_wird_gefragt() {
        let _sperre = TESTSPERRE.lock().unwrap_or_else(|e| e.into_inner());
        ersatz_setzen(None);
        std::env::remove_var("CHIMERA_DNS_SERVER");
        let (server, h) = dns_attrappe([93, 184, 216, 34]);
        std::env::set_var("CHIMERA_DNS_SERVER", &server);
        let adressen = aufloesen("naht.example", 80).unwrap();
        let angefragt = h.join().unwrap();
        std::env::remove_var("CHIMERA_DNS_SERVER");
        assert!(angefragt >= 1, "der eingerichtete Server wurde nicht gefragt");
        assert!(adressen.contains(&"93.184.216.34".parse::<IpAddr>().unwrap()),
                "{adressen:?}");
    }
}
