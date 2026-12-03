//! Der Dienst eines nachgelegten Moduls (DESIGN 5v, Punkt 4b).
//!
//! **Entscheidung smilez (03.12.2026):** Das Modul **bringt seine Unit mit**
//! (`dienst.service` im Modulordner). Sie ist Teil der Prüfsumme — wer das
//! Modul freigibt, gibt auch seine Unit frei. Das ist der Grund, warum kein
//! Manifest-Feld das Kommando nennt: Alles, was beim Anlegen ausgeführt
//! wird, muss der Mensch beim Freigeben **gesehen** haben.
//!
//! **Was hier passiert, ist Prüfung, nicht Ausführung.** Diese Datei sagt,
//! ob eine mitgelieferte Unit zulässig ist und wie die fertige Unit aussieht.
//! Das Anlegen (Nutzer, Unit, `systemctl`) gehört in den Installer, wo es
//! Rückbau und Attrappen schon gibt — ein zweiter Weg für dieselbe Sache
//! wäre eine zweite Wahrheit.
//!
//! **Die eine Regel, die den Unterschied macht:** Eine mitgelieferte Unit
//! darf **kein `User=`/`Group=`** setzen. Täte sie es, könnte sie `root`
//! verlangen und die ganze Trennung wäre Papier. Der Nutzer wird beim
//! Anlegen gesetzt: `chimera-modul-<name>`.

use std::path::Path;

/// Wo die Unit im Modulordner liegen muss.
pub const UNIT_DATEI: &str = "dienst.service";

/// Der Systemnutzer, unter dem ein Modul-Dienst läuft. **Eine Stelle** --
/// Installer und Gateway müssen denselben Namen benutzen, sonst zeigt der
/// Socket-Pfad ins Leere.
pub fn nutzer(name: &str) -> String {
    format!("chimera-modul-{name}")
}

/// Der Name der Unit.
pub fn unit_name(name: &str) -> String {
    format!("chimera-modul-{name}.service")
}

/// Wo der Dienst seinen Socket anlegen soll (dieselbe Konvention wie im
/// Gateway, DESIGN 5v Punkt 4).
pub fn socket_pfad(dir: &str, name: &str) -> String {
    format!("{dir}/{name}.sock")
}

/// Ist ein Modulname für einen Dienst brauchbar?
///
/// Enger als `name_ok`: kein `-`, keine Ziffer am Anfang — der Name landet in
/// einem Unix-Nutzernamen, einer Unit und einem Socket-Pfad. Was dort
/// zulässig ist, ist nicht dasselbe wie das, was ein Verzeichnis erlaubt.
pub fn name_gueltig(name: &str) -> bool {
    let b = name.as_bytes();
    !b.is_empty()
        && b.len() <= 24
        && b[0].is_ascii_lowercase()
        && b.iter().all(|c| c.is_ascii_lowercase() || c.is_ascii_digit())
}

/// Eine mitgelieferte Unit prüfen. Gibt den Grund zurück, wenn sie nicht taugt.
///
/// Geprüft werden nur die Dinge, die die Trennung tragen — keine
/// Stilfragen. Eine Unit, die hier durchkommt, ist immer noch ein Programm,
/// das ein freigegebenes Modul mitbringt: sie läuft als eigener Nutzer, mit
/// dessen Rechten und keinen anderen.
pub fn unit_pruefen(text: &str, name: &str) -> Result<(), String> {
    if text.trim().is_empty() {
        return Err(format!("{UNIT_DATEI} ist leer"));
    }
    if !text.contains("[Service]") {
        return Err(format!("{UNIT_DATEI} hat keinen [Service]-Abschnitt"));
    }
    if !text.contains("ExecStart=") {
        return Err(format!("{UNIT_DATEI} nennt kein ExecStart="));
    }
    // Die tragende Regel: kein eigener Nutzer in der Unit. Sonst könnte ein
    // Modul `User=root` mitbringen, und die Freigabe waere die einzige
    // Schwelle -- genau die Lage, die Punkt 4 beenden soll.
    for zeile in text.lines() {
        let z = zeile.trim();
        if z.starts_with('#') || z.starts_with(';') {
            continue;
        }
        if let Some(rest) = z.strip_prefix("User=") {
            if rest.trim() != nutzer(name) {
                return Err(format!(
                    "{UNIT_DATEI} setzt User={} — der Nutzer wird gesetzt, nicht mitgeliefert",
                    rest.trim()
                ));
            }
        }
        if let Some(rest) = z.strip_prefix("Group=") {
            if rest.trim() != nutzer(name) {
                return Err(format!(
                    "{UNIT_DATEI} setzt Group={} — die Gruppe wird gesetzt, nicht mitgeliefert",
                    rest.trim()
                ));
            }
        }
        // Ein Pfad nach draussen waere ein Ausbruch aus dem Modulordner.
        if (z.starts_with("WorkingDirectory=") || z.starts_with("EnvironmentFile=")
            || z.starts_with("ExecStart="))
            && z.contains("..")
        {
            return Err(format!("{UNIT_DATEI}: „..\" in {z} ist nicht erlaubt"));
        }
    }
    Ok(())
}

/// Die fertige Unit: mitgelieferter Text, ergänzt um Nutzer, Gruppe und die
/// Vorgaben, die das Gateway erwartet.
///
/// `RuntimeDirectory` legt `/run/<name>` an und **räumt es beim Beenden** —
/// ein zurückgebliebener Socket wäre die Sorte Rest, die niemand erklärt.
pub fn unit_bauen(text: &str, name: &str) -> String {
    let kern = text.trim_end();
    format!(
        "{kern}\n\
         # --- vom Gateway ergaenzt (DESIGN 5v, Punkt 4) ---\n\
         User={u}\n\
         Group={u}\n\
         RuntimeDirectory=chimera-modul-{n}\n",
        u = nutzer(name),
        n = name,
    )
}

/// Prüfen und bauen in einem Schritt — was `--modul-dienst` ausgibt.
pub fn aus_verzeichnis(dir: &Path) -> Result<(String, String), String> {
    let name = dir
        .file_name()
        .and_then(|s| s.to_str())
        .ok_or("Modulverzeichnis ohne brauchbaren Namen")?
        .to_string();
    if !name_gueltig(&name) {
        return Err(format!(
            "Modulname {name:?} taugt nicht fuer einen Dienst (nur a-z0-9, klein, max. 24)"
        ));
    }
    let pfad = dir.join(UNIT_DATEI);
    let text = std::fs::read_to_string(&pfad)
        .map_err(|e| format!("keine {}: {e}", pfad.display()))?;
    unit_pruefen(&text, &name)?;
    Ok((name.clone(), unit_bauen(&text, &name)))
}

#[cfg(test)]
mod tests {
    use super::*;

    const GUT: &str = "[Unit]\nDescription=Zusatz\n\n[Service]\nExecStart=/opt/chimera/web/module/zusatz/dienst\nRestart=on-failure\n";

    #[test]
    fn eine_brauchbare_unit_geht_durch_und_bekommt_den_nutzer() {
        assert!(unit_pruefen(GUT, "zusatz").is_ok());
        let u = unit_bauen(GUT, "zusatz");
        assert!(u.contains("User=chimera-modul-zusatz"), "{u}");
        assert!(u.contains("Group=chimera-modul-zusatz"), "{u}");
        assert!(u.contains("RuntimeDirectory=chimera-modul-zusatz"), "{u}");
        assert!(u.contains("ExecStart=/opt/chimera/web/module/zusatz/dienst"), "{u}");
    }

    #[test]
    fn eine_unit_die_root_verlangt_wird_abgelehnt() {
        // Die tragende Regel: sonst waere die Trennung Papier.
        let boese = format!("{GUT}User=root\n");
        let err = unit_pruefen(&boese, "zusatz").unwrap_err();
        assert!(err.contains("User=root"), "{err}");
        assert!(err.contains("wird gesetzt"), "{err}");
    }

    #[test]
    fn eine_unit_die_ihre_eigene_gruppe_setzt_wird_abgelehnt() {
        let boese = format!("{GUT}Group=wheel\n");
        assert!(unit_pruefen(&boese, "zusatz").is_err());
    }

    #[test]
    fn der_eigene_nutzer_ist_erlaubt() {
        // Idempotenz: wer die Zeile schon stehen hat (weil er sie von uns
        // abgeschrieben hat), soll nicht scheitern.
        let mit = format!("{GUT}User=chimera-modul-zusatz\n");
        assert!(unit_pruefen(&mit, "zusatz").is_ok());
    }

    #[test]
    fn ohne_execstart_kein_dienst() {
        let ohne = "[Service]\nRestart=always\n";
        assert!(unit_pruefen(ohne, "zusatz").unwrap_err().contains("ExecStart"));
    }

    #[test]
    fn ausbruch_aus_dem_modulordner_wird_abgelehnt() {
        let boese = "[Service]\nExecStart=/opt/../../etc/boshaft\n";
        assert!(unit_pruefen(boese, "zusatz").unwrap_err().contains(".."));
    }

    #[test]
    fn namen_fuer_dienste_sind_enger_als_verzeichnisnamen() {
        assert!(name_gueltig("zusatz"));
        assert!(name_gueltig("zusatz2"));
        assert!(!name_gueltig("zu-satz"), "Bindestrich: nicht im Unit-/Nutzernamen");
        assert!(!name_gueltig("2zusatz"), "Ziffer am Anfang");
        assert!(!name_gueltig("Zusatz"), "Grossbuchstabe");
        assert!(!name_gueltig(""), "leer");
        assert!(!name_gueltig(&"a".repeat(25)), "zu lang");
    }

    #[test]
    fn nutzer_und_unit_und_socket_teilen_sich_einen_namen() {
        assert_eq!(nutzer("x"), "chimera-modul-x");
        assert_eq!(unit_name("x"), "chimera-modul-x.service");
        assert_eq!(socket_pfad("/run/chimera", "x"), "/run/chimera/x.sock");
    }
}
