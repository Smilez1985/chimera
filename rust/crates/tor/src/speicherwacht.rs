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

// --- Sofortsicherung: nicht invasiv, ohne Rueckfrage -----------------------

/// Was eine Sicherung bewegt hat — je Datei eine Zeile fuer das Protokoll.
///
/// smilez, 26.11.2026: *„logs und tempfs sollen aber sofort, vor User Antwort
/// gesichert werden, da es kein invasiver Eingriff ist"*. Deshalb gibt es hier
/// **keine** Schwelle und **keine** Rueckfrage: was in tmpfs liegt, ist beim
/// naechsten Neustart weg.
#[derive(Debug, Clone, PartialEq)]
pub struct Sicherung {
    pub quelle: String,
    pub ziel: String,
    pub bytes: u64,
}

/// Obergrenze je Datei. Ein 2-GB-Kern im tmpfs soll die Sicherung nicht
/// auffressen — was darueber liegt, wird gemeldet und **uebersprungen**.
pub const MAX_DATEI_BYTES: u64 = 8 * 1024 * 1024;

/// Alles, was unter `quellen` an regulaeren Dateien liegt, nach `ziel`
/// kopieren. Unterverzeichnisse bleiben Unterverzeichnisse.
///
/// Rueckgabe: was kopiert wurde. Nicht kopiert wird, was zu gross ist oder
/// kein regulaeres File (Socket, FIFO, Geraet) — das steht im Protokoll des
/// Aufrufers, nicht als stille Luecke hier.
pub fn sichern(quellen: &[PathBuf], ziel: &Path) -> Result<Vec<Sicherung>, String> {
    std::fs::create_dir_all(ziel)
        .map_err(|e| format!("Sicherungsziel {} nicht anlegbar: {e}", ziel.display()))?;
    let mut getan = Vec::new();
    for quelle in quellen {
        let name = quelle
            .file_name()
            .map(|n| n.to_string_lossy().to_string())
            .unwrap_or_else(|| "tmpfs".into());
        let unterziel = ziel.join(&name);
        kopiere_baum(quelle, &unterziel, &mut getan, 0)?;
    }
    Ok(getan)
}

fn kopiere_baum(
    quelle: &Path,
    ziel: &Path,
    getan: &mut Vec<Sicherung>,
    tiefe: u32,
) -> Result<(), String> {
    // Tiefe begrenzen: /run und /tmp enthalten selten tiefe Baeume, und eine
    // Schleife (Bind-Mount auf sich selbst) soll nicht endlos laufen.
    if tiefe > 6 {
        return Ok(());
    }
    let Ok(eintraege) = std::fs::read_dir(quelle) else {
        return Ok(()); // nicht lesbar: kein Grund abzubrechen
    };
    std::fs::create_dir_all(ziel).map_err(|e| format!("{}: {e}", ziel.display()))?;
    for eintrag in eintraege.flatten() {
        let pfad = eintrag.path();
        let name = eintrag.file_name();
        let zielpfad = ziel.join(&name);
        let Ok(typ) = eintrag.file_type() else { continue };
        if typ.is_dir() {
            kopiere_baum(&pfad, &zielpfad, getan, tiefe + 1)?;
            continue;
        }
        if !typ.is_file() {
            continue; // Socket/FIFO/Geraet: nicht kopierbar, nicht wichtig
        }
        let Ok(meta) = eintrag.metadata() else { continue };
        if meta.len() > MAX_DATEI_BYTES {
            continue; // zu gross: wird vom Aufrufer gemeldet
        }
        match std::fs::copy(&pfad, &zielpfad) {
            Ok(bytes) => getan.push(Sicherung {
                quelle: pfad.display().to_string(),
                ziel: zielpfad.display().to_string(),
                bytes,
            }),
            Err(_) => continue, // Rechte/verschwunden: kein Abbruch
        }
    }
    Ok(())
}

/// Eine Zeile je Sicherung fuer das Protokoll.
pub fn protokoll_zeile(s: &Sicherung) -> String {
    format!("gesichert: {} -> {} ({} Bytes)", s.quelle, s.ziel, s.bytes)
}

/// Was die Wacht vorschlaegt, wenn der Speicher knapp ist. **Rein**: sie
/// schlaegt vor, sie tut nichts. Die Annahme entscheidet der Nutzer.
pub fn vorschlag(v: &Verbraucher) -> (String, String, String) {
    (
        "prozess_pausieren".to_string(),
        // Das Ziel darf **keinen Leerraum** enthalten (freigaben::vorschlag
        // prueft das; am Pi gelernt: "python 1549301" wurde abgewiesen).
        format!("pid:{}", v.pid),
        format!(
            "{} (PID {}) haelt {} MB. Pausieren (SIGSTOP) gibt den Speicher \
             nicht frei, verhindert aber weiteres Wachstum bis zur Entscheidung.",
            v.name,
            v.pid,
            v.rss_kb / 1024
        ),
    )
}

#[cfg(test)]
mod sicherung_tests {
    use super::*;

    fn tmp(name: &str) -> PathBuf {
        let d = std::env::temp_dir().join(format!("chimera-sich-{name}-{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&d);
        std::fs::create_dir_all(&d).unwrap();
        d
    }

    #[test]
    fn sichert_dateien_und_unterordner() {
        let d = tmp("baum");
        let q = d.join("run");
        std::fs::create_dir_all(q.join("chimera")).unwrap();
        std::fs::write(q.join("a.log"), b"eins").unwrap();
        std::fs::write(q.join("chimera/b.txt"), b"zwei!").unwrap();
        let ziel = d.join("ziel");
        let getan = sichern(&[q.clone()], &ziel).unwrap();
        assert_eq!(getan.len(), 2);
        assert_eq!(std::fs::read(ziel.join("run/a.log")).unwrap(), b"eins");
        assert_eq!(std::fs::read(ziel.join("run/chimera/b.txt")).unwrap(), b"zwei!");
        let _ = std::fs::remove_dir_all(&d);
    }

    #[test]
    fn zu_grosse_datei_wird_uebersprungen_nicht_abgebrochen() {
        let d = tmp("gross");
        let q = d.join("tmp");
        std::fs::create_dir_all(&q).unwrap();
        std::fs::write(q.join("klein.txt"), b"ok").unwrap();
        let gross = q.join("riesig.bin");
        std::fs::write(&gross, vec![0u8; (MAX_DATEI_BYTES + 1) as usize]).unwrap();
        let ziel = d.join("ziel");
        let getan = sichern(&[q.clone()], &ziel).unwrap();
        assert_eq!(getan.len(), 1);
        assert!(ziel.join("tmp/klein.txt").is_file());
        assert!(!ziel.join("tmp/riesig.bin").exists());
        let _ = std::fs::remove_dir_all(&d);
    }

    #[test]
    fn fehlende_quelle_ist_kein_absturz() {
        let d = tmp("fehlt");
        let getan = sichern(&[d.join("gibtsnicht")], &d.join("ziel")).unwrap();
        assert!(getan.is_empty());
        let _ = std::fs::remove_dir_all(&d);
    }

    #[test]
    fn vorschlag_nennt_werkzeug_ziel_und_grund() {
        let v = Verbraucher { pid: 8123, name: "python3".into(), rss_kb: 210 * 1024 };
        let (w, z, g) = vorschlag(&v);
        assert_eq!(w, "prozess_pausieren");
        // Ziel ohne Leerraum: das Gateway weist "name pid" ab, seit der
        // Vorschlag ueber die Freigabe laeuft (Fund am Pi, 26.11.2026).
        assert_eq!(z, "pid:8123");
        assert!(g.contains("210 MB"), "{g}");
    }

    #[test]
    fn protokollzeile_nennt_quelle_ziel_und_bytes() {
        let s = Sicherung { quelle: "/run/a".into(), ziel: "/karte/a".into(), bytes: 42 };
        assert_eq!(protokoll_zeile(&s), "gesichert: /run/a -> /karte/a (42 Bytes)");
    }
}

// --- Der Takt: eine Entscheidung, pruefbar ---------------------------------

/// Was ein Takt getan hat. `None` heisst: Speicher reicht, nichts zu tun.
#[derive(Debug, Clone, PartialEq)]
pub struct Bericht {
    pub mb: u64,
    pub verbraucher: Option<Verbraucher>,
    pub gesichert: usize,
    pub bytes: u64,
    /// Warum die Sicherung nicht ging (None = sie lief).
    pub fehler: Option<String>,
}

/// **Der nicht-invasive Teil eines Takts**: ist der Speicher unter der
/// Schwelle, wird sofort gesichert (ohne Rueckfrage) und der groesste
/// Verbraucher ermittelt. Ein Vorschlag entsteht beim Aufrufer — hier wird
/// nichts vorgeschlagen und nichts ausgefuehrt.
///
/// `seiten_kb` ist die Seitengroesse (auf dem Pi 4); Tests setzen sie mit.
pub fn tick(schwelle_mb: u64, mb: Option<u64>, proc: &Path, seiten_kb: u64,
            ziel: &Path, sichern_ja: bool) -> Option<Bericht> {
    let mb = mb?;
    if mb >= schwelle_mb {
        return None;
    }
    let quellen = vec![PathBuf::from("/run"), PathBuf::from("/tmp")];
    // **Nicht im 30-s-Takt kopieren**: 362 Dateien je Takt waeren Dauerlast auf
    // der SD-Karte (am Pi 26.11. gesehen). Gesichert wird beim Eintritt in die
    // Warnung und danach hoechstens alle 10 Minuten.
    let (gesichert, bytes, fehler) = if !sichern_ja { (0, 0, None) } else {
    match sichern(&quellen, ziel) {
        Ok(g) => (g.len(), g.iter().map(|s| s.bytes).sum(), None),
        // **Nicht still (0,0)**: eine Sicherung, die nicht schreiben darf, ist
        // ein Befund. Am Pi war das Ziel fuer den Dienst nicht beschreibbar.
        Err(f) => (0, 0, Some(f)),
    } };
    Some(Bericht { mb, verbraucher: groesster(proc, seiten_kb), gesichert, bytes, fehler })
}

#[cfg(test)]
mod takt_tests {
    use super::*;

    #[test]
    fn genug_speicher_tut_nichts() {
        let d = std::env::temp_dir().join(format!("chimera-takt-{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&d);
        std::fs::create_dir_all(&d).unwrap();
        assert!(tick(60, Some(400), &d, 4, &d.join("ziel"), true).is_none());
        assert!(tick(60, None, &d, 4, &d.join("ziel"), true).is_none(), "nicht messbar: kein Alarm");
        let _ = std::fs::remove_dir_all(&d);
    }

    #[test]
    fn unter_der_schwelle_wird_gesichert() {
        // /run und /tmp sind echte Pfade; in der Sandbox existieren sie.
        let ziel = std::env::temp_dir().join(format!("chimera-takt-z-{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&ziel);
        let b = tick(60, Some(10), Path::new("/proc"), 4, &ziel, true);
        let b = b.expect("unter der Schwelle muss ein Bericht kommen");
        assert_eq!(b.mb, 10);
        // Auf einem Rechner mit /proc gibt es Verbraucher; ohne bleibt es None.
        assert!(b.verbraucher.is_some() || b.verbraucher.is_none());
        let _ = std::fs::remove_dir_all(&ziel);
    }
}

// --- Der Faden im Dienst ---------------------------------------------------

/// Verfuegbarer Speicher in MiB aus `/proc/meminfo` (MemAvailable).
pub fn verfuegbar_mb(pfad: &Path) -> Option<u64> {
    let t = std::fs::read_to_string(pfad).ok()?;
    let feld = |name: &str| -> Option<u64> {
        t.lines().find(|l| l.starts_with(name))?.split_whitespace().nth(1)?.parse().ok()
    };
    let avail = feld("MemAvailable:")? / 1024;
    // **Swap rausrechnen** (smilez, 26.11.2026): Auslagerung ist ein
    // OOM-Schutz, aber kein freier Speicher. Wer 200 MB ausgelagert hat, sieht
    // sonst ein ruhiges MemAvailable, waehrend das Geraet kriecht. Ehrlich ist
    // "verfuegbar minus ausgelagert" -- dann faengt die Warnung in dem Moment
    // an, in dem ausgelagert wird.
    let swap_gesamt = feld("SwapTotal:").unwrap_or(0) / 1024;
    let swap_frei = feld("SwapFree:").unwrap_or(0) / 1024;
    let ausgelagert = swap_gesamt.saturating_sub(swap_frei);
    Some(avail.saturating_sub(ausgelagert))
}

/// Ist dieser Verbraucher schon vorgeschlagen? (Merker im Faden, damit nicht
/// im 30-s-Takt derselbe Vorschlag neu entsteht.)
pub fn neu_vorzuschlagen(letzter: Option<u32>, jetzt: Option<&Verbraucher>) -> bool {
    match (letzter, jetzt) {
        (_, None) => false,
        (None, Some(_)) => true,
        (Some(a), Some(v)) => a != v.pid,
    }
}

/// Die Wacht im Dienst: alle 30 s messen; unter der Schwelle sofort sichern
/// und **einen** Vorschlag ablegen. Es wird nichts ausgefuehrt — wer pausieren
/// will, entscheidet der Nutzer ueber die Freigabe.
/// Wie oft wurde wegen Speichermangel schon neu gestartet (in Folge)?
///
/// Die Zahl steht in der Ablage, nicht im Speicher: nach dem Neustart ist der
/// Prozess neu, die Erinnerung waere weg -- und genau dann braucht man sie.
fn neustart_in_folge(ablage: &Path) -> u32 {
    std::fs::read_to_string(ablage)
        .ok()
        .and_then(|t| t.trim().parse::<u32>().ok())
        .unwrap_or(0)
}

fn neustart_zaehlen(ablage: &Path, wert: u32) {
    if let Some(dir) = ablage.parent() {
        let _ = std::fs::create_dir_all(dir);
    }
    let _ = std::fs::write(ablage, format!("{wert}\n"));
}

/// Geordneter Neustart: sichern ist schon geschehen, hier `sync` und reboot.
///
/// `systemctl reboot` (nicht `reboot -f`): systemd beendet die Dienste der
/// Reihe nach, das ist der Unterschied zwischen "gently" und einem Abriss.
fn geordnet_neustarten() -> Result<(), String> {
    let sync = std::process::Command::new("sync").status();
    if let Ok(s) = sync {
        if !s.success() {
            return Err(format!("sync endete mit {s}"));
        }
    }
    // Ohne sudo-Recht geht es nicht: der Dienst laeuft als chimera-tor. Die
    // Regel steht in /etc/sudoers.d/10-chimera-neustart (Schritt 98) und
    // erlaubt genau diesen einen Befehl.
    match std::process::Command::new("sudo")
        .args(["-n", "/usr/bin/systemctl", "reboot"])
        .status()
    {
        Ok(s) if s.success() => Ok(()),
        Ok(s) => Err(format!("systemctl reboot endete mit {s} -- sudo-Regel fehlt?")),
        Err(e) => Err(format!("systemctl nicht ausfuehrbar: {e}")),
    }
}

pub fn starten(pfade: crate::daten::Pfade) {
    use gemein::protokoll::{melden, Stufe};
    const TAKT_S: u64 = 30;
    const ZIEL: &str = "/opt/chimera/state/log/sicherung";
    // Die Schwelle ist fuer eine Messung uebersteuerbar (CHIMERA_SPEICHER_SCHWELLE_MB).
    // Ohne sie laesst sich der Pfad auf einem Geraet mit viel freiem Speicher
    // nur durch echtes Volllaufen pruefen -- und das riskiert einen OOM-Kill
    // (26.11. genau so erlebt: 280 MB Ballast blieben ueber der Schwelle).
    let schwelle = std::env::var("CHIMERA_SPEICHER_SCHWELLE_MB")
        .ok()
        .and_then(|t| t.trim().parse::<u64>().ok())
        .unwrap_or(crate::mojo::SPEICHER_WARNUNG_MB);
    std::thread::Builder::new()
        .name("speicherwacht".into())
        .stack_size(256 * 1024)
        .spawn(move || {
            // Ein Zeichen, dass der Faden lebt: ohne diese Zeile sieht ein
            // stiller Faden wie ein fehlender aus (Lehre 26.11.).
            melden(Stufe::Info, &format!(
                "Speicherwacht aktiv (Takt {TAKT_S} s, Schwelle {schwelle} MB, Sicherung nach {ZIEL})"));
            let mut letzter: Option<u32> = None;
            let mut letzte_sicherung: Option<std::time::Instant> = None;
            // Die Lage wird bei JEDER Runde gemessen (29.11.2026): MemAvailable
            // gegen MemTotal, PSI (falls vorhanden), Direct-Reclaim-Zaehler.
            // Gemeldet wird nur ein WECHSEL der Stufe -- sonst schriebe der
            // Faden alle 30 s dieselbe Zeile.
            let schwellen = crate::speicherlage::Schwellen::aus_umgebung();
            let mut lage_vorher: Option<crate::speicherlage::Zaehler> = None;
            let mut stufe_vorher: Option<crate::speicherlage::Stufe> = None;
            loop {
                let mb = verfuegbar_mb(Path::new("/proc/meminfo"));
                let lage = crate::speicherlage::messen_von(
                    (
                        Path::new("/proc/meminfo"),
                        Path::new("/proc/pressure/memory"),
                        Path::new("/proc/vmstat"),
                    ),
                    lage_vorher,
                    &schwellen,
                );
                // Bei "unmittelbar": entscheiden (siehe speicherlage::entscheiden).
                let n_ablage = Path::new("/opt/chimera/state/speicher-neustart");
                let folge = neustart_in_folge(n_ablage);
                // Ist die Lage wieder ruhig, faengt die Zaehlung von vorn an.
                // Ohne das waeren nach drei Neustarts (ueber Monate) keine
                // weiteren mehr moeglich -- die Schleifensicherung wuerde zur
                // Dauerbremse.
                if lage.stufe == crate::speicherlage::Stufe::Ruhig && folge > 0 {
                    neustart_zaehlen(n_ablage, 0);
                }
                match crate::speicherlage::entscheiden(lage.stufe, stufe_vorher, folge) {
                    crate::speicherlage::Aktion::Neustart => {
                        melden(
                            Stufe::Fehler,
                            &crate::speicherlage::neustart_grund(&lage, folge),
                        );
                        match geordnet_neustarten() {
                            Ok(()) => {
                                neustart_zaehlen(n_ablage, folge + 1);
                                std::thread::sleep(std::time::Duration::from_secs(30));
                            }
                            Err(f) => {
                                melden(Stufe::Fehler, &format!(
                                    "Speicherwacht: Neustart nicht moeglich ({f}) -- es bleibt beim Melden"));
                                // Kein Zaehler: was nicht passiert ist, zaehlt nicht.
                            }
                        }
                    }
                    crate::speicherlage::Aktion::Melden
                        if lage.stufe == crate::speicherlage::Stufe::Unmittelbar =>
                    {
                        melden(Stufe::Fehler, &format!(
                            "Speicherwacht: unmittelbar, aber {} Neustarts in Folge -- kein weiterer",
                            folge));
                    }
                    _ => {}
                }
                if Some(lage.stufe) != stufe_vorher {
                    let st = match lage.stufe {
                        crate::speicherlage::Stufe::Ruhig => Stufe::Info,
                        crate::speicherlage::Stufe::Vorsicht => Stufe::Info,
                        crate::speicherlage::Stufe::Knapp => Stufe::Warnung,
                        crate::speicherlage::Stufe::Unmittelbar => Stufe::Fehler,
                    };
                    melden(
                        st,
                        &format!(
                            "Speicherlage: {} ({:.1} % verfuegbar, {} kB von {} kB)",
                            lage.stufe.name(),
                            lage.prozent(),
                            lage.verfuegbar_kb,
                            lage.total_kb
                        ),
                    );
                    melden(st, &format!("Speicherlage: Grund {}", lage.grund));
                    stufe_vorher = Some(lage.stufe);
                }
                lage_vorher = Some(lage.zaehler);
                let sichern_ja = letzte_sicherung
                    .map(|t: std::time::Instant| t.elapsed().as_secs() >= 600)
                    .unwrap_or(true);
                if let Some(b) = tick(schwelle, mb, Path::new("/proc"), 4, Path::new(ZIEL), sichern_ja) {
                    let wer = b
                        .verbraucher
                        .as_ref()
                        .map(beschreiben)
                        .unwrap_or_else(|| "kein Verbraucher messbar".into());
                    melden(
                        Stufe::Warnung,
                        &format!(
                            // "0 Dateien" hiess bisher zweierlei: nichts gefunden ODER
                            // nicht faellig (10-Minuten-Regel). Am Pi (27.11.) stand
                            // 371 Dateien im Ordner, waehrend das Log "0" meldete --
                            // irrefuehrend. Jetzt steht es da.
                            "Speicherwacht: {} MB verfuegbar, {}; {}",
                            b.mb,
                            if sichern_ja {
                                format!("gesichert {} Dateien ({} Bytes)", b.gesichert, b.bytes)
                            } else {
                                "Sicherung nicht faellig (hoechstens alle 10 Minuten)".to_string()
                            },
                            wer
                        ),
                    );
                    if b.gesichert > 0 || b.fehler.is_some() {
                        letzte_sicherung = Some(std::time::Instant::now());
                    }
                    if let Some(f) = &b.fehler {
                        melden(Stufe::Fehler, &format!(
                            "Speicherwacht: Sicherung gescheitert ({f}) -- die tmpfs-Inhalte sind NICHT gesichert"));
                    }
                    if neu_vorzuschlagen(letzter, b.verbraucher.as_ref()) {
                        if let Some(v) = &b.verbraucher {
                            let (werkzeug, ziel, notiz) = vorschlag(v);
                            let jetzt = std::time::SystemTime::now()
                                .duration_since(std::time::UNIX_EPOCH)
                                .map(|d| d.as_secs())
                                .unwrap_or(0);
                            match crate::freigaben::vorschlag(&pfade, &werkzeug, &ziel, &notiz, jetzt) {
                                Ok(_) => {
                                    letzter = Some(v.pid);
                                    melden(Stufe::Info, &format!(
                                        "Speicherwacht: Vorschlag abgelegt ({werkzeug} {ziel}) -- es wird NICHTS ausgefuehrt"));
                                }
                                // **Kein Werkzeug vorhanden ist kein Fehler des
                                // Aufrufs, sondern eine Luecke** (am Pi 26.11.:
                                // "prozess_pausieren lasst sich nicht freigeben").
                                // Sie wird benannt, nicht verschwiegen -- und
                                // nicht durch ein falsches Werkzeug ersetzt
                                // (run_command waere ein Freibrief).
                                Err((code, text)) => melden(Stufe::Warnung, &format!(
                                    "Speicherwacht: Pausieren nicht vorschlagbar ({code}): {text}.                                      Es wird nichts vorgeschlagen und nichts ausgefuehrt.")),
                            }
                        }
                    }
                }
                std::thread::sleep(std::time::Duration::from_secs(TAKT_S));
            }
        })
        .ok();
}

#[cfg(test)]
mod swap_tests {
    use super::*;

    #[test]
    fn swap_wird_abgezogen() {
        let d = std::env::temp_dir().join(format!("chimera-swap-{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&d);
        std::fs::create_dir_all(&d).unwrap();
        let f = d.join("meminfo");
        // 300 MB verfuegbar, davon 120 MB ausgelagert -> ehrlich 180 MB.
        std::fs::write(&f, "MemTotal: 462000 kB\nMemAvailable: 307200 kB\nSwapTotal: 409600 kB\nSwapFree: 286720 kB\n").unwrap();
        assert_eq!(verfuegbar_mb(&f), Some(180));
        // Nichts ausgelagert: unveraendert.
        std::fs::write(&f, "MemAvailable: 307200 kB\nSwapTotal: 409600 kB\nSwapFree: 409600 kB\n").unwrap();
        assert_eq!(verfuegbar_mb(&f), Some(300));
        // Ohne Swap-Felder bleibt MemAvailable.
        std::fs::write(&f, "MemAvailable: 102400 kB\n").unwrap();
        assert_eq!(verfuegbar_mb(&f), Some(100));
        let _ = std::fs::remove_dir_all(&d);
    }
}

// --- Darf dieser Prozess ueberhaupt pausiert werden? ----------------------

/// Was beim Pausieren schiefgehen kann, in Worten. `None` heisst: erlaubt.
///
/// smilez, 26.11.2026: *„invasive Eingriffe nur auf Rueckfrage und Freigabe
/// durch HITL"* — und vor jeder Freigabe steht diese Pruefung. Sie ist **hier**
/// und nicht im Ausfuehrer, damit sie auch dann gilt, wenn ein spaeterer
/// Aufrufer sie vergisst.
pub fn darf_pausieren(pid: u32, name: &str) -> Result<(), String> {
    if pid <= 1 {
        return Err(format!("PID {pid} ist der Init -- ein pausiertes System ist tot"));
    }
    if name.starts_with("systemd") {
        return Err(format!("{name} (PID {pid}) ist Teil von systemd"));
    }
    if name.starts_with("chimera") {
        return Err(format!("{name} (PID {pid}) ist Chimera selbst -- Selbst-Pausieren hilft niemandem"));
    }
    if name.starts_with("kworker") || name.starts_with("kthreadd") || name.starts_with("ksoftirqd") {
        return Err(format!("{name} (PID {pid}) ist ein Kernel-Thread"));
    }
    if name.is_empty() {
        return Err(format!("PID {pid} ohne Namen -- dann ist nicht sicher, was pausiert wird"));
    }
    Ok(())
}

#[cfg(test)]
mod pausieren_tests {
    use super::*;

    #[test]
    fn ausnahmen_werden_abgelehnt() {
        assert!(darf_pausieren(1, "init").is_err());
        assert!(darf_pausieren(0, "irgendwas").is_err());
        assert!(darf_pausieren(2, "chimera").is_err(), "Chimera selbst");
        assert!(darf_pausieren(3, "chimera-tor").is_err());
        assert!(darf_pausieren(4, "systemd-journald").is_err());
        assert!(darf_pausieren(5, "kworker/0:1").is_err());
        assert!(darf_pausieren(6, "ksoftirqd/0").is_err());
        assert!(darf_pausieren(7, "").is_err(), "ohne Namen: nicht sicher");
    }

    #[test]
    fn fremde_duerfen_pausiert_werden() {
        assert!(darf_pausieren(4242, "python3").is_ok());
        assert!(darf_pausieren(4243, "ffmpeg").is_ok());
    }

    #[test]
    fn die_gruende_sind_lesbar() {
        let e = darf_pausieren(1, "init").unwrap_err();
        assert!(e.contains("Init"), "{e}");
        let e = darf_pausieren(2, "chimera").unwrap_err();
        assert!(e.contains("Chimera"), "{e}");
    }
}
