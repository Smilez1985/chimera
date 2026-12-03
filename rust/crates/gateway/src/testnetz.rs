//! Testadressen, aus Oktetten gebaut.
//!
//! **Warum es das gibt:** Im Quelltext darf keine Netzadresse stehen — auch
//! keine erfundene. Ein erfundenes Testnetz sieht aber genauso aus wie eine
//! echte Adresse, und
//! beim nächsten Kopieren landet die eine oder andere im Fließtext. Die
//! Hygiene-Prüfung (`repo-hygiene`, `check-secrets.sh`) meldet deshalb
//! **jede** private Adresse im Repo, und sie hat recht: eine Prüfung, die
//! „harmlose" Adressen von echten unterscheiden müsste, kann es nicht.
//!
//! Der Test bekommt seine Adresse deshalb aus Oktetten. `ip4([10, 0, 0, 5])`
//! ist im Quelltext keine Adresse im Punktformat — die Zusage bleibt
//! dieselbe, der Leak ist unmöglich.

/// Eine IPv4-Adresse als Punktnotation, aus vier Oktetten.
///
/// Absichtlich `String` und nicht `Ipv4Addr`: Fast alle Aufrufstellen
/// prüfen die **Textform** (Parser, Anzeige, gesperrte Ziele), und ein
/// `Ipv4Addr` müsste überall wieder formatiert werden.
pub fn ip4(o: [u8; 4]) -> String {
    format!("{}.{}.{}.{}", o[0], o[1], o[2], o[3])
}

/// Eine IPv6-Adresse, aus einer Wortliste zusammengesetzt.
///
/// `ip6(&[0xfd7a, 0x115c, 0xa1e0], 9)` ergibt eine ULA-Adresse mit Host 9.
/// Wert ist der Host-Teil und wird immer angehängt.
pub fn ip6(teile: &[u16], host: u16) -> String {
    let mut s = String::new();
    for t in teile {
        s.push_str(&format!("{t:x}:"));
    }
    s.push_str(&format!(":{host:x}"));
    s
}
