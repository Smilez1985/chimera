//! RGB nach RGB565 — die Umwandlung, die heute numpy im Agenten macht.
//!
//! Messung am Pi (26.11.2026), 240x280: numpy 6,46 ms je Bild (155/s),
//! reines Python 238 ms (4,2/s). Der Python-Rueckfall haelt die Bildrate
//! also nicht; numpy ist dort Pflicht und kostet ~14 MB RSS samt OpenBLAS.
//! In Rust ist dieselbe Schleife eine Sache von Bildpunkten statt Bibliotheken.
//!
//! Format: 5 Bit Rot, 6 Bit Gruen, 5 Bit Blau, **Big-Endian** -- so will es der
//! ST7789 des Whisplay.

/// Wandelt `rgb` (3 Byte je Bildpunkt, RGB) in RGB565-Bytes (2 je Bildpunkt).
///
/// Eine falsche Laenge ist ein **Fehler**, kein stilles Auffuellen: ein
/// halbes Bild auf dem Panel waere schlimmer als eine Meldung.
pub fn rgb565(rgb: &[u8], breite: usize, hoehe: usize) -> Result<Vec<u8>, String> {
    let erwartet = breite
        .checked_mul(hoehe)
        .and_then(|n| n.checked_mul(3))
        .ok_or_else(|| format!("{breite}x{hoehe} ist zu gross"))?;
    if rgb.len() != erwartet {
        return Err(format!(
            "RGB565: {} Byte, erwartet {erwartet} ({breite}x{hoehe}x3)",
            rgb.len()
        ));
    }
    let mut out = Vec::with_capacity(breite * hoehe * 2);
    for px in rgb.chunks_exact(3) {
        let r = (px[0] as u16) & 0xF8;
        let g = (px[1] as u16) & 0xFC;
        let b = (px[2] as u16) & 0xF8;
        let v = (r << 8) | (g << 3) | (b >> 3);
        out.push((v >> 8) as u8);
        out.push((v & 0xFF) as u8);
    }
    Ok(out)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn rot_wird_f800() {
        // (255,0,0) -> 5 Bit Rot alle gesetzt, Rest 0 -> 0xF800, big endian.
        assert_eq!(rgb565(&[255, 0, 0], 1, 1).unwrap(), vec![0xF8, 0x00]);
    }

    #[test]
    fn gruen_weiss_schwarz() {
        assert_eq!(rgb565(&[0, 255, 0], 1, 1).unwrap(), vec![0x07, 0xE0]);
        assert_eq!(rgb565(&[255, 255, 255], 1, 1).unwrap(), vec![0xFF, 0xFF]);
        assert_eq!(rgb565(&[0, 0, 0], 1, 1).unwrap(), vec![0x00, 0x00]);
    }

    #[test]
    fn zwei_bildpunkte_ergeben_vier_bytes() {
        let out = rgb565(&[255, 0, 0, 0, 0, 255], 2, 1).unwrap();
        assert_eq!(out, vec![0xF8, 0x00, 0x00, 0x1F]);
    }

    #[test]
    fn falsche_laenge_ist_ein_fehler() {
        let e = rgb565(&[1, 2, 3, 4], 2, 2).unwrap_err();
        assert!(e.contains("erwartet 12"), "{e}");
    }

    #[test]
    fn ein_panel_in_wenigen_millisekunden() {
        // Muss schneller sein als numpy am Pi (6,46 ms je Bild, gemessen 26.11.),
        // sonst waere der Umweg ueber Rust kein Gewinn.
        let rgb = vec![128u8; 240 * 280 * 3];
        // **Das MINIMUM zaehlt, nicht der Mittelwert** (01.12.2026): im vollen
        // Lauf (603 Tests parallel) riss die Wanduhr-Schwelle gelegentlich,
        // einzeln war der Test immer gruen. Ein Mittelwert misst den
        // Scheduler mit; das Minimum kommt dem bei, was der Algorithmus
        // wirklich kostet. Die Zusage bleibt dieselbe Zahl -- gegen numpy am
        // Pi (6,46 ms je Bild, gemessen 26.11.).
        let mut beste = f64::INFINITY;
        for _ in 0..20 {
            let t = std::time::Instant::now();
            let _ = rgb565(&rgb, 240, 280).unwrap();
            let ms = t.elapsed().as_secs_f64() * 1000.0;
            if ms < beste {
                beste = ms;
            }
        }
        println!("RGB565 in Rust: {beste:.2} ms je Bild (Bestwert aus 20; {:.0} Bilder/s)",
                 1000.0 / beste);
        assert!(beste < 6.46, "langsamer als numpy: {beste:.2} ms");
    }

    #[test]
    fn ein_leeres_bild_ist_erlaubt() {
        assert_eq!(rgb565(&[], 0, 0).unwrap(), Vec::<u8>::new());
    }

    #[test]
    fn volles_panel_hat_die_richtige_groesse() {
        let rgb = vec![128u8; 240 * 280 * 3];
        let out = rgb565(&rgb, 240, 280).unwrap();
        assert_eq!(out.len(), 240 * 280 * 2);
    }
}
