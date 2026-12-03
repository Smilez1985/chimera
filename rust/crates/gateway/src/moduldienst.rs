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

/// Die gemeinsame Gruppe fuer Socket-Zugriff.
///
/// **Warum eine eigene Gruppe und nicht `chimera-gateway`:** Das Gateway muss
/// den Socket eines Moduls **verbinden** koennen -- dafuer braucht es
/// Schreibrecht auf dem Socket. Es einfach in die Gruppe des Moduls zu
/// stecken ginge auch, aber dann koennte jedes Modul die Dateien des
/// Gateways lesen, soweit sie gruppenlesbar sind. Eine Gruppe nur fuer
/// Sockets trennt das: Mitglieder sind das Gateway und jeder Modul-Dienst,
/// sonst niemand.
pub fn gruppe() -> &'static str {
    "chimera-modul"
}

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
    // Ein **Unterverzeichnis je Modul**: `<dir>` gehoert dem Gateway, ein
    // Modul-Nutzer darf dort nicht schreiben. `RuntimeDirectory` legt
    // `/run/<name>` als Eigentum des Modul-Nutzers an und raeumt es beim
    // Beenden ab.
    format!("{dir}/{name}/{name}.sock")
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
    // Ohne [Install] ist die Unit "static": `systemctl enable` hat dann nichts
    // zu tun, und der Dienst startet nach einem Neustart NICHT. Am echten
    // Geraet gemessen (03.12.2026): is-enabled meldete "static", is-active
    // "active" -- er lief, aber nur bis zum naechsten Boot. An der Attrappe
    // war "enable" ein Erfolg; das konnte sie nicht zeigen.
    let install = if text.contains("[Install]") {
        ""
    } else {
        "[Install]\nWantedBy=multi-user.target\n"
    };
    format!(
        "{kern}\n\
         # --- vom Gateway ergaenzt (DESIGN 5v, Punkt 4) ---\n\
         User={u}\n\
         Group={g}\n\
         RuntimeDirectory=chimera/{n}\n\
         RuntimeDirectoryMode=0750\n\
         # Ohne UMask 0007 entstuende der Socket mit 0755 -- jeder koennte\n\
         # ihn verbinden. 0660 laesst nur den Nutzer und die Gruppe heran.\n\
         UMask=0007\n\
         {install}",
        u = nutzer(name),
        g = gruppe(),
        n = name,
        install = install,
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

/// Die Module, die einen Dienst brauchen **und** freigegeben sind.
///
/// Das ist die eine Stelle, an der beide Bedingungen zusammenkommen: Der
/// Installer darf keinen Dienst anlegen, den niemand freigegeben hat —
/// sonst ginge die Freigabe (5v Punkt 2) am Installer vorbei. Die
/// Freigabeprüfung selbst kommt aus `web::module_erkennen`, also **nicht**
/// hier nachgebaut.
///
/// Ausgabe je Modul: Name und die fertige Unit. `Err` nennt die Module,
/// die einen Dienst mitbringen, aber unzulaessig sind — sie werden
/// **gemeldet**, nicht still uebergangen.
pub fn plan(modul_dir: &Path, freigaben: Option<&Path>)
    -> (Vec<(String, String)>, Vec<String>)
{
    let (liste, _) = crate::web::module_erkennen(Some(modul_dir), freigaben);
    let mut plan = Vec::new();
    let mut fehler = Vec::new();
    for m in &liste {
        if m.eingebaut {
            continue;
        }
        let dir = modul_dir.join(&m.name);
        if !dir.join(UNIT_DATEI).is_file() {
            continue;
        }
        match aus_verzeichnis(&dir) {
            Ok((name, unit)) => plan.push((name, unit)),
            Err(grund) => fehler.push(grund),
        }
    }
    plan.sort_by(|a, b| a.0.cmp(&b.0));
    (plan, fehler)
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
        assert!(u.contains(&format!("Group={}", gruppe())), "gemeinsame Gruppe: {u}");
        assert!(u.contains("RuntimeDirectory=chimera/zusatz"), "{u}");
        assert!(u.contains("RuntimeDirectoryMode=0750"), "{u}");
        assert!(u.contains("UMask=0007"), "{u}");
        assert!(u.contains("ExecStart=/opt/chimera/web/module/zusatz/dienst"), "{u}");
    }

    #[test]
    fn ohne_install_abschnitt_startet_der_dienst_nicht_beim_boot() {
        // Am Geraet gemessen (03.12.2026): ohne [Install] ist die Unit
        // "static", `enable` tut nichts, und nach einem Neustart laeuft der
        // Dienst nicht mehr. Die Attrappe konnte das nicht zeigen -- erst
        // `systemctl is-enabled` am Pi.
        let u = unit_bauen(GUT, "zusatz");
        assert!(u.contains("[Install]"), "ohne [Install] kein Autostart: {u}");
        assert!(u.contains("WantedBy=multi-user.target"), "{u}");
        // Eine Unit, die ihren eigenen Abschnitt mitbringt, wird nicht
        // verdoppelt -- und ihr Ziel bleibt stehen.
        let mit = format!("{GUT}[Install]\nWantedBy=graphical.target\n");
        let u2 = unit_bauen(&mit, "zusatz");
        assert_eq!(u2.matches("[Install]").count(), 1, "{u2}");
        assert!(u2.contains("graphical.target"), "{u2}");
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
    fn plan_nimmt_nur_freigegebene_module_mit_dienst() {
        let d = std::env::temp_dir().join(format!("mdplan-{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&d);
        let md = d.join("module");
        for (name, mit_dienst) in [("alfa", true), ("beta", true), ("gamma", false)] {
            let dir = md.join(name);
            std::fs::create_dir_all(&dir).unwrap();
            std::fs::write(dir.join("manifest.json"), format!(
                r#"{{"name":"{name}","titel":"T","element":"x-{name}","einstieg":"{name}.js","rechte":[]}}"#)).unwrap();
            std::fs::write(dir.join(format!("{name}.js")), "/* x */").unwrap();
            if mit_dienst {
                std::fs::write(dir.join(UNIT_DATEI),
                    "[Service]\nExecStart=/opt/chimera/web/module/x/dienst\n").unwrap();
            }
        }
        // Nur "alfa" ist freigegeben -- "beta" bringt eine Unit mit, darf aber
        // ohne Freigabe keinen Dienst bekommen (5v Punkt 2).
        let summe = crate::modul_vorlage::pruefsumme(&md.join("alfa")).unwrap();
        let mut m = std::collections::BTreeMap::new();
        m.insert("alfa".to_string(), crate::modulfreigabe::Eintrag {
            sha256: summe, rechte: vec![], freigegeben: "2026-12-03T10:00:00Z".into() });
        let frei = d.join("freigaben.json");
        crate::modulfreigabe::schreiben(&frei, &m).unwrap();

        let (plan, fehler) = plan(&md, Some(&frei));
        assert_eq!(plan.len(), 1, "nur das freigegebene Modul: {plan:?} {fehler:?}");
        assert_eq!(plan[0].0, "alfa");
        assert!(plan[0].1.contains("User=chimera-modul-alfa"), "{}", plan[0].1);
        let _ = std::fs::remove_dir_all(&d);
    }

    #[test]
    fn plan_meldet_eine_unzulaessige_unit_statt_sie_zu_uebergehen() {
        let d = std::env::temp_dir().join(format!("mdplan2-{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&d);
        let md = d.join("module");
        let dir = md.join("boese");
        std::fs::create_dir_all(&dir).unwrap();
        std::fs::write(dir.join("manifest.json"),
            r#"{"name":"boese","titel":"T","element":"x-boese","einstieg":"boese.js","rechte":[]}"#).unwrap();
        std::fs::write(dir.join("boese.js"), "/* x */").unwrap();
        std::fs::write(dir.join(UNIT_DATEI), "[Service]\nExecStart=/x\nUser=root\n").unwrap();
        let summe = crate::modul_vorlage::pruefsumme(&dir).unwrap();
        let mut m = std::collections::BTreeMap::new();
        m.insert("boese".to_string(), crate::modulfreigabe::Eintrag {
            sha256: summe, rechte: vec![], freigegeben: "2026-12-03T10:00:00Z".into() });
        let frei = d.join("freigaben.json");
        crate::modulfreigabe::schreiben(&frei, &m).unwrap();

        let (plan, fehler) = plan(&md, Some(&frei));
        assert!(plan.is_empty(), "keine Unit fuer root: {plan:?}");
        assert_eq!(fehler.len(), 1);
        assert!(fehler[0].contains("User=root"), "{fehler:?}");
        let _ = std::fs::remove_dir_all(&d);
    }

    #[test]
    fn nutzer_und_unit_und_socket_teilen_sich_einen_namen() {
        assert_eq!(nutzer("x"), "chimera-modul-x");
        assert_eq!(unit_name("x"), "chimera-modul-x.service");
        assert_eq!(socket_pfad("/run/chimera", "x"), "/run/chimera/x/x.sock");
    }
}
