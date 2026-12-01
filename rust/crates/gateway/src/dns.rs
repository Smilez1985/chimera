//! Ein kleiner DNS-Client — damit das Gateway selbst bestimmt, **wer** Namen
//! aufloest.
//!
//! DESIGN, Regel „Die Tore am Gateway", Stufe 4: bevor eine Verbindung
//! aufgeht, muss die **aufgeloeste** Adresse beurteilt werden. Dafuer reicht
//! der Systemaufloeser nicht: er verraet nicht, wen er gefragt hat, und ein
//! eigener Resolver (oder DNSSEC) waere damit nicht moeglich.
//!
//! **Warum selbst geschrieben und nicht als Bibliothek.** Die ueblichen
//! Resolver-Kisten sind asynchron (Tokio) und ziehen eine Laufzeit mit, die
//! dieses Programm sonst nirgends braucht. Was hier gebraucht wird, ist
//! schmal: eine Frage (A oder AAAA) als UDP-Paket, eine Antwort lesen,
//! CNAME-Ketten folgen. Kein Cache, kein DNSSEC, keine Zonen.
//!
//! **Die Grenzen, ehrlich benannt:**
//! * UDP ohne TCP-Rueckfall: eine abgeschnittene Antwort (TC-Bit) wird als
//!   Fehler gemeldet, nicht nachgeladen. Das trifft praktisch nur sehr grosse
//!   Antworten; ein Fehler ist dann besser als eine halbe Liste.
//! * Kein DNSSEC. Gegen einen manipulierten DNS-Server hilft das hier nicht —
//!   dafuer braeuchte es eine Validierung (unbound oder eine Bibliothek mit
//!   Vertrauenskette). Das ist eine eigene Entscheidung und steht offen.
//! * Kein Cache: jede Pruefung fragt neu. Bei einem Abruf je Turn ist das
//!   vertretbar; ein Cache kaeme mit eigener Frist und eigener Zustaendigkeit.

// (kein io::Read/Write -- gelesen und geschrieben wird ueber den Socket)
use std::net::{IpAddr, Ipv4Addr, Ipv6Addr, SocketAddr, UdpSocket};
use std::time::Duration;

/// Zeitgrenze fuer eine Frage. Kurz: das Gateway steht hier im Weg eines
/// Abrufs, und ein haengender Resolver darf keinen Abruf aufhalten.
pub const FRIST: Duration = Duration::from_secs(3);

/// Der Resolver, den die Umgebung nennt (`CHIMERA_DNS_SERVER`), sonst der
/// erste Eintrag aus `/etc/resolv.conf`, sonst keiner.
pub fn server_aus_umgebung() -> Option<SocketAddr> {
    if let Ok(wert) = std::env::var("CHIMERA_DNS_SERVER") {
        if let Some(a) = als_adresse(&wert, 53) {
            return Some(a);
        }
    }
    let text = std::fs::read_to_string("/etc/resolv.conf").ok()?;
    for zeile in text.lines() {
        let z = zeile.trim();
        let rest = z.strip_prefix("nameserver")?.trim();
        // Der erste Eintrag gewinnt; ein unbrauchbarer wird uebersprungen.
        if let Some(a) = als_adresse(rest, 53) {
            return Some(a);
        }
    }
    None
}

fn als_adresse(wert: &str, port: u16) -> Option<SocketAddr> {
    let w = wert.trim();
    if let Ok(ip) = w.parse::<IpAddr>() {
        return Some(SocketAddr::new(ip, port));
    }
    w.parse::<SocketAddr>().ok()
}

/// Eine Frage bauen: Kopf + eine Frage, Rekursion erwuenscht (RD).
pub fn frage_paket(id: u16, name: &str, typ: u16) -> Vec<u8> {
    let mut p = Vec::with_capacity(512);
    p.extend_from_slice(&id.to_be_bytes());
    p.extend_from_slice(&0x0100u16.to_be_bytes()); // RD
    p.extend_from_slice(&1u16.to_be_bytes());      // QDCOUNT
    p.extend_from_slice(&0u16.to_be_bytes());      // ANCOUNT
    p.extend_from_slice(&0u16.to_be_bytes());      // NSCOUNT
    p.extend_from_slice(&0u16.to_be_bytes());      // ARCOUNT
    for teil in name.trim_end_matches('.').split('.') {
        let t = teil.as_bytes();
        p.push(t.len() as u8);
        p.extend_from_slice(t);
    }
    p.push(0);
    p.extend_from_slice(&typ.to_be_bytes());
    p.extend_from_slice(&1u16.to_be_bytes());      // IN
    p
}

/// Was aus einer Antwort herausgelesen wird.
#[derive(Debug, Default, PartialEq)]
pub struct Antwort {
    /// Die Adressen aus den A/AAAA-Saetzen (CNAMEs sind bereits gefolgt).
    pub adressen: Vec<IpAddr>,
    /// Die Namen aus CNAME-Saetzen, in der Reihenfolge der Antwort.
    pub cnames: Vec<String>,
    /// Hat der Server die Antwort abgeschnitten (TC-Bit)?
    pub abgeschnitten: bool,
    /// Rueckgabecode (0 = NOERROR, 3 = NXDOMAIN, 2 = SERVFAIL ...).
    pub rcode: u8,
}

impl Antwort {
    /// Der Name, auf den die Antwort am Ende zeigt (letzter CNAME) — fuer die
    /// zweite Frage bei einem A/AAAA-Paar.
    pub fn endname(&self) -> Option<&str> {
        self.cnames.last().map(|s| s.as_str())
    }
}

/// Eine Antwort lesen. `packet` ist das, was der Server geschickt hat.
pub fn antwort_lesen(packet: &[u8]) -> Result<Antwort, String> {
    if packet.len() < 12 {
        return Err("Antwort kuerzer als ein DNS-Kopf".into());
    }
    let flags = u16::from_be_bytes([packet[2], packet[3]]);
    let qd = u16::from_be_bytes([packet[4], packet[5]]) as usize;
    let an = u16::from_be_bytes([packet[6], packet[7]]) as usize;
    let mut a = Antwort {
        abgeschnitten: flags & 0x0200 != 0,
        rcode: (flags & 0x000f) as u8,
        ..Default::default()
    };
    let mut pos = 12;
    for _ in 0..qd {
        pos = name_ueberspringen(packet, pos)?;
        pos = pos.checked_add(4).ok_or("Frage abgeschnitten")?;
        if pos > packet.len() {
            return Err("Frage ragt ueber das Paket".into());
        }
    }
    for _ in 0..an {
        let (name, weiter) = name_lesen(packet, pos)?;
        pos = weiter;
        if pos + 10 > packet.len() {
            return Err("Satz ragt ueber das Paket".into());
        }
        let typ = u16::from_be_bytes([packet[pos], packet[pos + 1]]);
        let rdlen = u16::from_be_bytes([packet[pos + 8], packet[pos + 9]]) as usize;
        pos += 10;
        if pos + rdlen > packet.len() {
            return Err("Daten ragen ueber das Paket".into());
        }
        let daten = &packet[pos..pos + rdlen];
        pos += rdlen;
        match (typ, rdlen) {
            (1, 4) => a.adressen.push(IpAddr::V4(Ipv4Addr::new(
                daten[0], daten[1], daten[2], daten[3],
            ))),
            (28, 16) => {
                let mut o = [0u8; 16];
                o.copy_from_slice(daten);
                a.adressen.push(IpAddr::V6(Ipv6Addr::from(o)));
            }
            (5, _) => {
                let (ziel, _) = name_lesen(packet, pos - rdlen)?;
                a.cnames.push(ziel);
            }
            _ => {}
        }
        let _ = name;
    }
    Ok(a)
}

fn name_ueberspringen(packet: &[u8], mut pos: usize) -> Result<usize, String> {
    loop {
        let l = *packet.get(pos).ok_or("Name ragt ueber das Paket")?;
        if l == 0 {
            return Ok(pos + 1);
        }
        if l & 0xc0 == 0xc0 {
            return Ok(pos + 2);
        }
        pos += 1 + l as usize;
    }
}

fn name_lesen(packet: &[u8], start: usize) -> Result<(String, usize), String> {
    let mut teile: Vec<String> = Vec::new();
    let mut pos = start;
    let mut ende: Option<usize> = None;
    let mut spruenge = 0;
    loop {
        let l = *packet.get(pos).ok_or("Name ragt ueber das Paket")?;
        if l == 0 {
            pos += 1;
            break;
        }
        if l & 0xc0 == 0xc0 {
            let ziel = *packet.get(pos + 1).ok_or("Zeiger ragt ueber das Paket")?;
            let ziel = (((l & 0x3f) as usize) << 8) | ziel as usize;
            if ende.is_none() {
                ende = Some(pos + 2);
            }
            spruenge += 1;
            if spruenge > 16 {
                return Err("Zeiger-Schleife im Namen".into());
            }
            pos = ziel;
            continue;
        }
        let teil = packet
            .get(pos + 1..pos + 1 + l as usize)
            .ok_or("Namensteil ragt ueber das Paket")?;
        teile.push(String::from_utf8_lossy(teil).to_string());
        pos += 1 + l as usize;
    }
    Ok((teile.join("."), ende.unwrap_or(pos)))
}

/// Eine Frage stellen und die Antwort lesen.
pub fn fragen(server: SocketAddr, name: &str, typ: u16) -> Result<Antwort, String> {
    let sock = UdpSocket::bind("0.0.0.0:0").map_err(|e| format!("kein UDP-Socket: {e}"))?;
    sock.set_read_timeout(Some(FRIST)).map_err(|e| e.to_string())?;
    sock.set_write_timeout(Some(FRIST)).map_err(|e| e.to_string())?;
    // Die ID ist zufaellig genug fuer die Zuordnung; ein Angreifer, der sie
    // raet, kann auch die Antwort faelschen -- siehe Grenzen im Kopf.
    let id = std::process::id() as u16 ^ (name.len() as u16).rotate_left(5);
    let paket = frage_paket(id, name, typ);
    sock.send_to(&paket, server)
        .map_err(|e| format!("Frage an {server} nicht abgeschickt: {e}"))?;
    let mut puffer = [0u8; 1500];
    let (n, herkunft) = sock
        .recv_from(&mut puffer)
        .map_err(|e| format!("keine Antwort von {server}: {e}"))?;
    antwort_pruefen(id, server, herkunft, &puffer[..n])?;
    antwort_lesen(&puffer[..n])
}

/// Passt die Antwort zu meiner Frage?
///
/// Zwei Faelle, die **vor** dem Lesen geprueft werden muessen: eine Antwort
/// von einer anderen Adresse und eine mit fremder Kennung. Beides ist der
/// Anfang einer Faelschung -- ohne die Pruefung nimmt der Client die erste
/// Antwort, die ankommt, und wer zuerst schickt, gewinnt.
///
/// GEMESSEN 01.12.: beide Pruefungen entfernt, alle 6 Tests gruen -- sie waren
/// unbewacht. Jetzt hat dieser Teil eigene Tests, und `fragen` ruft ihn.
fn antwort_pruefen(
    id: u16,
    server: SocketAddr,
    herkunft: SocketAddr,
    packet: &[u8],
) -> Result<(), String> {
    if herkunft.ip() != server.ip() {
        return Err(format!("Antwort von {herkunft}, erwartet war {server}"));
    }
    if packet.len() < 2 {
        return Err("Antwort zu kurz".into());
    }
    let r_id = u16::from_be_bytes([packet[0], packet[1]]);
    if r_id != id {
        return Err("Antwort gehoert zu einer anderen Frage".into());
    }
    Ok(())
}

/// Namen zu Adressen — ueber den angegebenen Server, A und AAAA.
///
/// CNAMEs werden verfolgt: gefragt wird am Ende der Kette. Damit ist die
/// Liste vollstaendig, ohne dass der Aufrufer die Kette selbst nachfaehrt.
pub fn aufloesen(server: SocketAddr, name: &str) -> Result<Vec<IpAddr>, String> {
    let mut adressen: Vec<IpAddr> = Vec::new();
    for typ in [1u16, 28u16] {
        let mut ziel = name.to_string();
        let mut antwort = fragen(server, &ziel, typ)?;
        // Bis zu vier Spruenge in der CNAME-Kette: mehr ist kein Name mehr,
        // sondern ein Ring.
        for _ in 0..4 {
            if antwort.abgeschnitten {
                return Err(format!(
                    "{name}: Antwort abgeschnitten (TC) -- UDP ohne TCP-Rueckfall"
                ));
            }
            if let Some(n) = antwort.endname() {
                ziel = n.to_string();
                antwort = fragen(server, &ziel, typ)?;
                continue;
            }
            break;
        }
        if antwort.rcode == 3 {
            return Err(format!("{name} gibt es nicht (NXDOMAIN)"));
        }
        if antwort.rcode != 0 {
            return Err(format!("{name}: Server meldet rcode {}", antwort.rcode));
        }
        adressen.extend(antwort.adressen);
    }
    adressen.sort();
    adressen.dedup();
    if adressen.is_empty() {
        return Err(format!("{name} hat keine Adresse ergeben"));
    }
    Ok(adressen)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn frage_paket_hat_kopf_und_frage() {
        let p = frage_paket(0x1234, "example.com", 1);
        assert_eq!(&p[0..2], &[0x12, 0x34]);
        assert_eq!(u16::from_be_bytes([p[4], p[5]]), 1, "eine Frage");
        // Name: 7"example" 3"com" 0
        assert_eq!(&p[12..13], &[7]);
        assert_eq!(&p[13..20], b"example");
        assert_eq!(&p[20..21], &[3]);
        assert_eq!(&p[21..24], b"com");
        assert_eq!(p[24], 0);
        assert_eq!(u16::from_be_bytes([p[25], p[26]]), 1, "Typ A");
    }

    fn paket_mit_a(name: &str, ip: [u8; 4]) -> Vec<u8> {
        let mut p = Vec::new();
        p.extend_from_slice(&1u16.to_be_bytes());     // id
        p.extend_from_slice(&0x8180u16.to_be_bytes()); // Antwort, RD, RA, NOERROR
        p.extend_from_slice(&1u16.to_be_bytes());     // QD
        p.extend_from_slice(&1u16.to_be_bytes());     // AN
        p.extend_from_slice(&0u16.to_be_bytes());
        p.extend_from_slice(&0u16.to_be_bytes());
        // Frage
        for teil in name.split('.') {
            p.push(teil.len() as u8);
            p.extend_from_slice(teil.as_bytes());
        }
        p.push(0);
        p.extend_from_slice(&1u16.to_be_bytes());
        p.extend_from_slice(&1u16.to_be_bytes());
        // Antwort mit Zeiger auf den Namen in der Frage
        p.extend_from_slice(&[0xc0, 12]);
        p.extend_from_slice(&1u16.to_be_bytes());
        p.extend_from_slice(&1u16.to_be_bytes());
        p.extend_from_slice(&60u32.to_be_bytes());
        p.extend_from_slice(&4u16.to_be_bytes());
        p.extend_from_slice(&ip);
        p
    }

    #[test]
    fn eine_a_antwort_wird_gelesen() {
        let a = antwort_lesen(&paket_mit_a("example.com", [93, 184, 216, 34])).unwrap();
        assert_eq!(a.adressen, vec!["93.184.216.34".parse::<IpAddr>().unwrap()]);
        assert_eq!(a.rcode, 0);
        assert!(!a.abgeschnitten);
    }

    #[test]
    fn nxdomain_wird_gemeldet() {
        let mut p = paket_mit_a("example.com", [1, 2, 3, 4]);
        p[3] = 0x83;                       // rcode 3
        p[6] = 0; p[7] = 0;                // keine Antwortsaetze
        let a = antwort_lesen(&p).unwrap();
        assert_eq!(a.rcode, 3);
    }

    #[test]
    fn abgeschnitten_wird_erkannt() {
        let mut p = paket_mit_a("example.com", [1, 2, 3, 4]);
        p[2] |= 0x02;                      // TC-Bit
        assert!(antwort_lesen(&p).unwrap().abgeschnitten);
    }

    #[test]
    fn kaputte_pakete_werden_abgelehnt_nicht_geraten() {
        assert!(antwort_lesen(&[]).is_err());
        assert!(antwort_lesen(&[0u8; 11]).is_err());
        // Kopf sagt 5 Antworten, Paket hat keine
        let mut p = paket_mit_a("a.b", [1, 1, 1, 1]);
        p[7] = 5;
        assert!(antwort_lesen(&p).is_err());
    }

    /// Eine Antwort mit fremder Kennung wird abgelehnt -- sie koennte von
    /// einem anderen Frager sein (oder von jemandem, der raet).
    #[test]
    fn fremde_kennung_wird_abgelehnt() {
        let server: SocketAddr = "127.0.0.1:53".parse().unwrap();
        let mut p = paket_mit_a("example.com", [1, 2, 3, 4]);
        p[0] = 0xAB; p[1] = 0xCD;
        let g = antwort_pruefen(0xABCE, server, server, &p).unwrap_err();
        assert!(g.contains("anderen Frage"), "{g}");
    }

    /// Eine Antwort von einer anderen Adresse wird abgelehnt, auch wenn die
    /// Kennung stimmt: der Absender ist der halbe Beweis.
    #[test]
    fn fremde_quelle_wird_abgelehnt() {
        let server: SocketAddr = "127.0.0.1:53".parse().unwrap();
        // Andere ADRESSE, nicht nur anderer Port: geprueft wird die IP.
        let fremd: SocketAddr = "127.0.0.2:53".parse().unwrap();
        let p = paket_mit_a("example.com", [1, 2, 3, 4]);
        let g = antwort_pruefen(1, server, fremd, &p).unwrap_err();
        assert!(g.contains("erwartet war"), "{g}");
        assert!(antwort_pruefen(1, server, server, &p).is_ok());
    }

    #[test]
    fn server_als_adresse_lesen() {
        assert!(als_adresse("127.0.0.1", 53).is_some());
        assert!(als_adresse("127.0.0.1:5353", 53).is_some());
        assert!(als_adresse("Unsinn", 53).is_none());
    }
}

#[cfg(test)]
mod frist_tests {
    use super::*;
    use std::sync::mpsc;
    use std::time::Instant;

    /// **Ein stiller Server darf nicht ewig blockieren.** Die Frist ist die
    /// einzige Bremse zwischen dem Gateway und einem Resolver, der nicht
    /// antwortet — ohne sie haengt jeder Abruf, der ueber einen Namen geht.
    ///
    /// GEMESSEN 01.12.: `FRIST` auf 9999 s gesetzt, alle Tests blieben gruen.
    /// Dieser Test merkt es: er wartet 6 s auf ein Ergebnis und schlaegt fehl,
    /// wenn keines kommt.
    #[test]
    fn ein_stiller_server_blockiert_nicht_ewig() {
        let still = UdpSocket::bind("127.0.0.1:0").unwrap();
        let adresse = still.local_addr().unwrap();
        let (tx, rx) = mpsc::channel();
        std::thread::spawn(move || {
            let t0 = Instant::now();
            let ergebnis = fragen(adresse, "stumm.example", 1);
            let _ = tx.send((t0.elapsed(), ergebnis));
            // Der Socket lebt bis hier -- sonst antwortet das System mit
            // "connection refused" statt zu schweigen.
            drop(still);
        });
        let (dauer, ergebnis) = rx
            .recv_timeout(Duration::from_secs(6))
            .expect("keine Antwort binnen 6 s -- die Frist bremst nicht");
        assert!(ergebnis.is_err(), "ein stiller Server kann nicht antworten");
        assert!(dauer < Duration::from_secs(6), "zu spaet: {dauer:?}");
    }
}
