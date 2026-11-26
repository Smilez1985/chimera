//! Wer hält den Speicher? Die Messung für die Speicherwacht.
//!
//! smilez, 26.11.2026: *„wir brauchen einen für RAM voll / oom Warner … den
//! Prozess pausiert der RAM durch loops füllt"* und *„invasive Eingriffe nur
//! auf Rückfrage und Freigabe durch HITL"*.
//!
//! Diese Datei **misst nur**. Sie sagt, welcher Prozess wie viel RSS hält und
//! ob er überhaupt in Frage kommt (Ausnahmen). Was daraus folgt — sichern,
//! fragen, pausieren — entscheidet die Wacht, nicht die Messung.
//!
//! **Gemessen wird am Ergebnis, nicht an einer Zahl, die jemand behauptet:**
//! RSS kommt aus `/proc/<pid>/statm` (Feld 2, Seiten) mal Seitengröße, der
//! Name aus `/proc/<pid>/comm`. Eine unlesbare Datei ist kein Grund
//! abzubrechen — Prozesse verschwinden zwischen zwei Aufrufen ständig.

use std::path::{Path, PathBuf};

/// Was ein Prozess gerade belegt.
#[derive(Debug, Clone, PartialEq)]
pub struct Verbraucher {
    pub pid: u32,
    pub name: String,
    pub rss_kb: u64,
}

/// Diese Prozesse werden **nie** als Verbraucher genannt (smilez: „PID 1,
/// chimera.service, chimera-tor.service, systemd-*").
///
/// Der Grund ist nicht Höflichkeit: wer sie pausiert, hält das Gerät an.
/// Deshalb steht die Ausnahme hier und nicht im Aufrufer — sonst müsste sie
/// an jeder Stelle neu bedacht werden.
pub fn ist_ausgenommen(pid: u32, name: &str) -> bool {
    pid <= 1
        || name == "chimera"
        || name == "chimera-tor"
        || name == "chimera-sohelper"
        || name.starts_with("systemd")
        || name.starts_with("kworker")
        || name.starts_with("kthreadd")
}

/// Die Seitenzahl aus `statm` (zweites Feld = resident).
pub fn rss_seiten(statm: &str) -> Option<u64> {
    statm.split_whitespace().nth(1)?.parse().ok()
}

/// Alle Prozesse unter `wurzel` (in der Regel `/proc`) nach RSS sortiert,
/// ohne die Ausnahmen. Leer, wenn nichts lesbar ist.
pub fn verbraucher(wurzel: &Path, seiten_kb: u64) -> Vec<Verbraucher> {
    let mut raus = Vec::new();
    let Ok(eintraege) = std::fs::read_dir(wurzel) else {
        return raus;
    };
    for eintrag in eintraege.flatten() {
        let name = eintrag.file_name();
        let Some(pid) = name.to_string_lossy().parse::<u32>().ok() else {
            continue;
        };
        let verzeichnis: PathBuf = eintrag.path();
        let comm = std::fs::read_to_string(verzeichnis.join("comm"))
            .map(|t| t.trim().to_string())
            .unwrap_or_default();
        if ist_ausgenommen(pid, &comm) {
            continue;
        }
        let Ok(statm) = std::fs::read_to_string(verzeichnis.join("statm")) else {
            continue; // zwischen zwei Aufrufen verschwunden — kein Befund
        };
        let Some(seiten) = rss_seiten(&statm) else {
            continue;
        };
        raus.push(Verbraucher {
            pid,
            name: comm,
            rss_kb: seiten * seiten_kb,
        });
    }
    raus.sort_by(|a, b| b.rss_kb.cmp(&a.rss_kb).then(a.pid.cmp(&b.pid)));
    raus
}

/// Der größte Verbraucher — oder `None`, wenn keiner übrig bleibt.
pub fn groesster(wurzel: &Path, seiten_kb: u64) -> Option<Verbraucher> {
    verbraucher(wurzel, seiten_kb).into_iter().next()
}

/// Ein Satz für Protokoll und Statuszeile: „Name (PID 1234): 210 MB".
pub fn beschreiben(v: &Verbraucher) -> String {
    format!("{} (PID {}): {} MB", v.name, v.pid, v.rss_kb / 1024)
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::fs;

    fn bau(wurzel: &Path, pid: u32, name: &str, seiten: u64) {
        let d = wurzel.join(pid.to_string());
        fs::create_dir_all(&d).unwrap();
        fs::write(d.join("comm"), format!("{name}\n")).unwrap();
        // statm: size resident shared ... — nur das zweite Feld zaehlt.
        fs::write(d.join("statm"), format!("{seiten} {seiten} 0 0 0 0 0\n")).unwrap();
    }

    fn tmp(name: &str) -> PathBuf {
        let d = std::env::temp_dir().join(format!("chimera-sw-{name}-{}", std::process::id()));
        let _ = fs::remove_dir_all(&d);
        fs::create_dir_all(&d).unwrap();
        d
    }

    #[test]
    fn ausnahmen_werden_nie_genannt() {
        assert!(ist_ausgenommen(1, "init"));
        assert!(ist_ausgenommen(2, "chimera"));
        assert!(ist_ausgenommen(3, "chimera-tor"));
        assert!(ist_ausgenommen(4, "systemd-journald"));
        assert!(ist_ausgenommen(5, "kworker/0:1"));
        assert!(!ist_ausgenommen(4242, "python3"));
    }

    #[test]
    fn der_groesste_zaehlt_und_die_ausnahmen_fallen_weg() {
        let d = tmp("top");
        bau(&d, 100, "python3", 60_000);       // ~234 MB bei 4 KiB
        bau(&d, 200, "chromium", 10_000);
        bau(&d, 2, "chimera", 900_000);        // Ausnahme: groesser, aber nie genannt
        bau(&d, 4, "systemd-journald", 500_000);
        let v = groesster(&d, 4).unwrap();
        assert_eq!((v.pid, v.name.as_str()), (100, "python3"));
        assert_eq!(v.rss_kb, 240_000);
        // Und die Liste nennt die Ausnahmen an keiner Stelle.
        let alle = verbraucher(&d, 4);
        assert_eq!(alle.len(), 2);
        assert!(alle.iter().all(|x| !ist_ausgenommen(x.pid, &x.name)));
        let _ = fs::remove_dir_all(&d);
    }

    #[test]
    fn leeres_oder_kaputtes_proc_ist_kein_absturz() {
        let d = tmp("leer");
        assert!(groesster(&d, 4).is_none());
        assert!(verbraucher(Path::new("/gibt/es/nicht"), 4).is_empty());
        let _ = fs::remove_dir_all(&d);
    }

    #[test]
    fn statm_ohne_zweites_feld_zaehlt_nicht() {
        assert_eq!(rss_seiten("100 250 0"), Some(250));
        assert_eq!(rss_seiten("100"), None);
        assert_eq!(rss_seiten(""), None);
    }

    #[test]
    fn unlesbares_statm_wird_uebergangen() {
        let d = tmp("halb");
        let p = d.join("77");
        fs::create_dir_all(&p).unwrap();
        fs::write(p.join("comm"), "irgendwas\n").unwrap();
        // keine statm -> faellt raus, kein Absturz
        assert!(groesster(&d, 4).is_none());
        let _ = fs::remove_dir_all(&d);
    }

    #[test]
    fn beschreibung_nennt_name_pid_und_megabyte() {
        let v = Verbraucher { pid: 1234, name: "python3".into(), rss_kb: 210 * 1024 };
        assert_eq!(beschreiben(&v), "python3 (PID 1234): 210 MB");
    }
}
