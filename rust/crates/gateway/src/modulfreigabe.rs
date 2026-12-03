//! Freigabe nachgelegter Web-Module (DESIGN 5v, Punkt 2).
//!
//! **Der Befund, der das begruendet:** Ein Manifest-Recht schuetzt nur
//! eingebaute Module. Ein nachgelegtes Modul laeuft heute im **selben
//! Ursprung** wie der Rahmen — es hat das Cookie des Nutzers und
//! `window.chimera`. Bis der Sandkasten (Punkt 3) steht, ist die Freigabe
//! die einzige Schwelle: Was nicht freigegeben ist, wird **gar nicht
//! geladen**.
//!
//! **Warum Pruefsumme statt Name:** Ein Name sagt nichts darueber, was
//! drinsteht. Die Freigabe gilt fuer den Stand, den der Mensch gesehen hat.
//! Aendert sich eine einzige Datei, ist es ein anderes Modul — und die
//! Freigabe verfaellt. Die Summe kommt aus `modul_vorlage::pruefsumme`,
//! also **derselben** Funktion, die `--module-pruefen` anzeigt: eine
//! Anzeige, die anders rechnet als die Pruefung, ist eine Luege.
//!
//! **Warum die Rechte mitgespeichert werden:** Selbst bei gleicher Summe
//! koennte das Gateway spaeter ein Recht kennenlernen, das ein Modul schon
//! im Manifest fuehrt — dann haette der Mensch einem Recht zugestimmt, das
//! damals wirkungslos war. Verglichen wird deshalb: freigegebene Rechte
//! muessen die verlangten **enthalten**.

use ring::digest;
use serde_json::{Map, Value};
use std::collections::BTreeMap;
use std::path::{Path, PathBuf};

/// Eine Freigabe: Pruefsumme, Rechte und Zeitpunkt.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Eintrag {
    pub sha256: String,
    pub rechte: Vec<String>,
    pub freigegeben: String,
}

/// Wo die Freigaben liegen (Regel 5t: eine Ablage, ein Schreiber).
pub fn pfad(config: &Path) -> PathBuf {
    config.join("module").join("freigaben.json")
}

/// Die Freigaben lesen. Fehlt die Datei, ist das **kein Fehler** — dann ist
/// eben nichts freigegeben. Kaputtes JSON ebenso: dann gilt nichts, und der
/// Grund wird genannt.
pub fn lesen(p: &Path) -> (BTreeMap<String, Eintrag>, Option<String>) {
    let mut out = BTreeMap::new();
    let text = match std::fs::read_to_string(p) {
        Ok(t) => t,
        Err(e) if e.kind() == std::io::ErrorKind::NotFound => return (out, None),
        Err(e) => return (out, Some(format!("Freigaben nicht lesbar: {e}"))),
    };
    let v: Value = match serde_json::from_str(&text) {
        Ok(v) => v,
        Err(e) => return (out, Some(format!("Freigaben unlesbar ({e}) — nichts freigegeben"))),
    };
    let Some(obj) = v.get("module").and_then(|m| m.as_object()) else {
        return (out, Some("Freigaben ohne \"module\" — nichts freigegeben".into()));
    };
    for (name, e) in obj {
        let sha = e.get("sha256").and_then(|x| x.as_str()).unwrap_or("").trim();
        if sha.is_empty() {
            // Ein Eintrag ohne Summe kann nichts freigeben — er wird
            // uebergangen, nicht als "frei" gelesen.
            continue;
        }
        let rechte = e
            .get("rechte")
            .and_then(|x| x.as_array())
            .map(|a| a.iter().filter_map(|x| x.as_str()).map(|s| s.to_string()).collect())
            .unwrap_or_default();
        let freigegeben = e
            .get("freigegeben")
            .and_then(|x| x.as_str())
            .unwrap_or("")
            .to_string();
        out.insert(
            name.clone(),
            Eintrag { sha256: sha.to_string(), rechte, freigegeben },
        );
    }
    (out, None)
}

/// Die Freigaben schreiben — **atomar** (erst daneben, dann umbenennen).
///
/// Ein halb geschriebenes JSON waere beim naechsten Start unlesbar, und dann
/// gilt **nichts** — also liefen alle nachgelegten Module nicht mehr, ohne
/// dass jemand weiss warum.
pub fn schreiben(p: &Path, m: &BTreeMap<String, Eintrag>) -> Result<(), String> {
    let mut obj = Map::new();
    for (name, e) in m {
        obj.insert(
            name.clone(),
            serde_json::json!({
                "sha256": e.sha256,
                "rechte": e.rechte,
                "freigegeben": e.freigegeben,
            }),
        );
    }
    // Aussenform ist {"module": {...}} -- dieselbe, die `lesen` erwartet.
    // Ohne diese Ebene schrieb die Ablage etwas, das sie selbst nicht mehr
    // deuten konnte; der Rundlauf-Test hat es gefunden.
    let mut aussen = Map::new();
    aussen.insert("module".to_string(), Value::Object(obj));
    let text = serde_json::to_string_pretty(&Value::Object(aussen))
        .map_err(|e| format!("Freigaben nicht serialisierbar: {e}"))?;
    if let Some(dir) = p.parent() {
        std::fs::create_dir_all(dir).map_err(|e| format!("{}: {e}", dir.display()))?;
    }
    let temp = p.with_extension("json.neu");
    std::fs::write(&temp, text + "\n").map_err(|e| format!("{}: {e}", temp.display()))?;
    #[cfg(unix)]
    {
        use std::os::unix::fs::PermissionsExt;
        let _ = std::fs::set_permissions(&temp, std::fs::Permissions::from_mode(0o600));
    }
    std::fs::rename(&temp, p).map_err(|e| format!("{}: {e}", p.display()))?;
    Ok(())
}

/// Ist dieses Modul **in genau diesem Stand** freigegeben?
///
/// Gibt den Grund zurueck, wenn nicht — "nicht freigegeben" ohne Grund
/// zwingt den Nutzer zum Raten, und ein Raten endet beim Abschalten der
/// Pruefung.
pub fn pruefen(
    m: &BTreeMap<String, Eintrag>,
    name: &str,
    sha: &str,
    verlangt: &[String],
) -> Result<(), String> {
    let Some(e) = m.get(name) else {
        return Err(format!("{name}: nicht freigegeben"));
    };
    if e.sha256 != sha {
        return Err(format!(
            "{name}: Inhalt geaendert (freigegeben {}, jetzt {}) — die Freigabe gilt nur fuer den geprueften Stand",
            kurz(&e.sha256),
            kurz(sha)
        ));
    }
    let fehlend: Vec<&str> = verlangt
        .iter()
        .filter(|r| !e.rechte.iter().any(|x| x == *r))
        .map(|s| s.as_str())
        .collect();
    if !fehlend.is_empty() {
        return Err(format!(
            "{name}: Recht nicht mit freigegeben: {}",
            fehlend.join(", ")
        ));
    }
    Ok(())
}

/// Erste acht Zeichen — genug zum Vergleichen von Auge, kurz genug fuer Logs.
pub fn kurz(sha: &str) -> String {
    sha.chars().take(8).collect()
}

/// Kurzform fuer Logs und Meldungen.
pub fn digest_kurz(d: &[u8]) -> String {
    let ctx = digest::digest(&digest::SHA256, d);
    ctx.as_ref().iter().take(4).map(|b| format!("{b:02x}")).collect()
}

#[cfg(test)]
mod tests {
    use super::*;

    fn tmp(name: &str) -> PathBuf {
        let d = std::env::temp_dir().join(format!("freigabe-{name}-{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&d);
        std::fs::create_dir_all(&d).unwrap();
        d
    }

    fn m() -> BTreeMap<String, Eintrag> {
        let mut m = BTreeMap::new();
        m.insert(
            "test".into(),
            Eintrag {
                sha256: "a".repeat(64),
                rechte: vec!["chat".into(), "status".into()],
                freigegeben: "2026-12-03T10:00:00Z".into(),
            },
        );
        m
    }

    #[test]
    fn freigabe_haelt_nur_fuer_den_geprueften_stand() {
        let e = m();
        assert!(pruefen(&e, "test", &"a".repeat(64), &["chat".into()]).is_ok());
        let err = pruefen(&e, "test", &"b".repeat(64), &["chat".into()]).unwrap_err();
        assert!(err.contains("Inhalt geaendert"), "{err}");
        assert!(err.contains("8") || err.contains("aaaaaaaa"), "Grund nennt beide Staende: {err}");
    }

    #[test]
    fn unbekanntes_modul_ist_nicht_freigegeben() {
        let err = pruefen(&m(), "fremd", &"a".repeat(64), &[]).unwrap_err();
        assert!(err.contains("nicht freigegeben"), "{err}");
    }

    #[test]
    fn neues_recht_nach_der_freigabe_verfaellt() {
        // Gleiche Summe, aber das Modul verlangt jetzt ein Recht, dem der
        // Mensch nie zugestimmt hat -- das darf nicht durchgehen.
        let err = pruefen(&m(), "test", &"a".repeat(64),
                          &["chat".into(), "ssh-schreiben".into()]).unwrap_err();
        assert!(err.contains("Recht nicht mit freigegeben"), "{err}");
        assert!(err.contains("ssh-schreiben"), "{err}");
    }

    #[test]
    fn schreiben_und_lesen_ist_ein_kreis() {
        let d = tmp("kreis");
        let p = pfad(&d);
        let e = m();
        schreiben(&p, &e).unwrap();
        let (zurueck, hinweis) = lesen(&p);
        assert_eq!(hinweis, None);
        assert_eq!(zurueck, e, "gleicher Inhalt nach dem Lesen");
        #[cfg(unix)]
        {
            use std::os::unix::fs::PermissionsExt;
            let mode = std::fs::metadata(&p).unwrap().permissions().mode() & 0o777;
            assert_eq!(mode, 0o600, "Freigaben sind nicht fuer andere lesbar");
        }
        let _ = std::fs::remove_dir_all(&d);
    }

    #[test]
    fn fehlende_datei_ist_kein_fehler_sondern_leer() {
        let d = tmp("leer");
        let (m, hinweis) = lesen(&pfad(&d));
        assert!(m.is_empty());
        assert_eq!(hinweis, None, "fehlende Ablage ist normal, kein Grund");
        let _ = std::fs::remove_dir_all(&d);
    }

    #[test]
    fn kaputte_datei_gibt_nichts_frei_und_sagt_warum() {
        let d = tmp("kaputt");
        let p = pfad(&d);
        std::fs::create_dir_all(p.parent().unwrap()).unwrap();
        std::fs::write(&p, "{ kein json").unwrap();
        let (m, hinweis) = lesen(&p);
        assert!(m.is_empty(), "nichts freigegeben");
        assert!(hinweis.unwrap().contains("unlesbar"));
        let _ = std::fs::remove_dir_all(&d);
    }

    #[test]
    fn eintrag_ohne_summe_gibt_nichts_frei() {
        // Sonst waere ein halb geschriebener Eintrag eine Freigabe.
        let d = tmp("ohne-summe");
        let p = pfad(&d);
        std::fs::create_dir_all(p.parent().unwrap()).unwrap();
        std::fs::write(&p, r#"{"module":{"x":{"rechte":["chat"]}}}"#).unwrap();
        let (m, hinweis) = lesen(&p);
        assert!(m.is_empty(), "ohne Summe keine Freigabe");
        assert_eq!(hinweis, None);
        let _ = std::fs::remove_dir_all(&d);
    }
}
