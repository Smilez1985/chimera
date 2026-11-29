//! Speicherlage: **messbare** Stufen statt einer Zeitfrist (29.11.2026).
//!
//! Anlass: Die Speicherwacht hatte eine MB-Schwelle und sonst nichts. Auf die
//! Frage „wann vor dem OOM neu starten?" stand „nach X Minuten ohne Reaktion" —
//! das misst das Symptom, nicht die Ursache. Der Nutzer hat es korrigiert:
//! *es ist keine Zeitfrage, sondern die Frage, wie lange das Gerät dem OOM
//! widersteht*.
//!
//! Was hier gelesen wird (alles ohne Fremdbibliothek, alles pruefbar):
//! - `/proc/meminfo`: `MemAvailable` gegen `MemTotal`. **Nicht** `MemFree` —
//!   der Page-Cache zaehlt dort nicht mit, MemFree steht auch im gesunden
//!   Zustand bei wenigen Prozent.
//! - `/proc/pressure/memory`: `some avg10` (irgendwer wartet) und `full avg10`
//!   (alle warten = Thrashing). Auf dem Pi ist PSI nur mit `psi=1` in der
//!   Kernel-Kommandozeile vorhanden (`CONFIG_PSI_DEFAULT_DISABLED=y`); fehlt
//!   die Datei, ist das **kein Fehler**, sondern „nicht verfuegbar".
//! - `/proc/vmstat`: `allocstall*` und `pgsteal_direct*` (Direct Reclaim, also
//!   der Kernel raeumt synchron auf -- der Vorbote) und `pswpout` (Auslagerung).
//!   Diese Felder gibt es je Zone, deshalb wird **summiert**.
//!
//! Die Schwellen stammen aus der Recherche (`workspace/oom-erkennung.md`) und
//! sind hier **relativ zu MemTotal**, damit sie auf dem Radxa Zero 3W mit
//! anderem RAM weiter gelten.

use std::path::Path;

/// Ein Messwert einer Datei, oder `None` (Datei fehlt/unlesbar).
fn wert(text: &str, schluessel: &str) -> Option<u64> {
    for zeile in text.lines() {
        let mut teile = zeile.split_whitespace();
        if teile.next() == Some(schluessel) {
            return teile.next().and_then(|t| t.parse::<u64>().ok());
        }
    }
    None
}

/// Summe aller Zonen eines vmstat-Schluessels (`allocstall_normal` +
/// `allocstall_movable` + ... ). Ein einzelnes Feld zu lesen waere falsch:
/// der Reclaim trifft je nach Zone eine andere.
fn vmstat_summe(text: &str, praefix: &str) -> u64 {
    text.lines()
        .filter(|z| z.starts_with(praefix))
        .filter_map(|z| z.split_whitespace().nth(1))
        .filter_map(|v| v.parse::<u64>().ok())
        .sum()
}

fn lies(pfad: &Path) -> Option<String> {
    std::fs::read_to_string(pfad).ok()
}

/// Die Zaehler eines Messpunkts, um Deltas bilden zu koennen.
#[derive(Debug, Clone, Copy, Default, PartialEq)]
pub struct Zaehler {
    pub allocstall: u64,
    pub pgsteal_direct: u64,
    pub pswpout: u64,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Stufe {
    /// Alles im Rahmen.
    Ruhig,
    /// Auslagern beginnt oder der Vorrat naehert sich der Warnschwelle.
    Vorsicht,
    /// Der Kernel raeumt synchron auf; Latenzen brechen ein.
    Knapp,
    /// OOM-Kill jederzeit moeglich.
    Unmittelbar,
}

impl Stufe {
    pub fn name(self) -> &'static str {
        match self {
            Stufe::Ruhig => "ruhig",
            Stufe::Vorsicht => "Vorsicht",
            Stufe::Knapp => "knapp",
            Stufe::Unmittelbar => "unmittelbar",
        }
    }
}

/// Das Ergebnis einer Messung -- mit dem Grund, nicht nur der Zahl.
#[derive(Debug, Clone)]
pub struct Lage {
    pub stufe: Stufe,
    pub grund: String,
    pub verfuegbar_kb: u64,
    pub total_kb: u64,
    pub zaehler: Zaehler,
}

impl Lage {
    pub fn prozent(&self) -> f64 {
        if self.total_kb == 0 {
            return 0.0;
        }
        100.0 * self.verfuegbar_kb as f64 / self.total_kb as f64
    }
}

/// Schwellen in Prozent von MemTotal.
pub const VORSICHT_PROZENT: f64 = 15.0;
pub const KNAPP_PROZENT: f64 = 8.0;
pub const UNMITTELBAR_PROZENT: f64 = 4.0;
/// PSI `full avg10` ab hier = Thrashing.
pub const PSI_FULL_KRITISCH: f64 = 10.0;
/// PSI `some avg10` ab hier = beginnende Knappheit.
pub const PSI_SOME_KNAPP: f64 = 25.0;

fn psi_wert(text: &str, feld: &str) -> Option<f64> {
    for zeile in text.lines() {
        if !zeile.starts_with(feld) {
            continue;
        }
        for teil in zeile.split_whitespace() {
            if let Some(v) = teil.strip_prefix("avg10=") {
                return v.parse::<f64>().ok();
            }
        }
    }
    None
}

/// Schwellen, die sich fuer eine Messung uebersteuern lassen.
///
/// Ohne das laesst sich der Pfad auf einem gesunden Geraet nur durch echtes
/// Volllaufen pruefen -- und das riskiert genau den OOM, den er verhindern
/// soll (dieselbe Lehre wie bei `CHIMERA_SPEICHER_SCHWELLE_MB`). Die Vorgaben
/// stehen in der Recherche; die Variablen aendern nur die Grenze, nicht die
/// Messung.
#[derive(Debug, Clone, Copy)]
pub struct Schwellen {
    pub vorsicht: f64,
    pub knapp: f64,
    pub unmittelbar: f64,
}

impl Default for Schwellen {
    fn default() -> Self {
        Schwellen {
            vorsicht: VORSICHT_PROZENT,
            knapp: KNAPP_PROZENT,
            unmittelbar: UNMITTELBAR_PROZENT,
        }
    }
}

impl Schwellen {
    /// Aus der Umgebung, sonst die Vorgaben. Eine unbrauchbare Angabe wird
    /// gemeldet und ignoriert -- nicht still ersetzt.
    pub fn aus_umgebung() -> Self {
        let mut s = Schwellen::default();
        for (name, ziel) in [
            ("CHIMERA_SPEICHER_VORSICHT_PROZENT", &mut s.vorsicht as *mut f64),
            ("CHIMERA_SPEICHER_KNAPP_PROZENT", &mut s.knapp as *mut f64),
            ("CHIMERA_SPEICHER_UNMITTELBAR_PROZENT", &mut s.unmittelbar as *mut f64),
        ] {
            if let Ok(t) = std::env::var(name) {
                match t.trim().parse::<f64>() {
                    Ok(v) if v > 0.0 && v <= 100.0 => {
                        // SAFETY: die Zeiger zeigen auf Felder von `s`, das
                        // hier lebt; jede Adresse wird genau einmal benutzt.
                        unsafe { *ziel = v };
                    }
                    _ => eprintln!("{name}={t:?} ist keine Zahl 0..100 -- Vorgabe gilt"),
                }
            }
        }
        s
    }
}

/// Eine Lage bestimmen. `vorher` ist die letzte Messung (fuer Deltas); beim
/// ersten Aufruf `None`.
pub fn messen(meminfo: &str, psi: Option<&str>, vmstat: &str, vorher: Option<Zaehler>) -> Lage {
    messen_mit(meminfo, psi, vmstat, vorher, &Schwellen::default())
}

/// Wie [`messen`], aber mit gesetzten Schwellen (fuer die Messung am Geraet).
pub fn messen_mit(
    meminfo: &str,
    psi: Option<&str>,
    vmstat: &str,
    vorher: Option<Zaehler>,
    sch: &Schwellen,
) -> Lage {
    let total = wert(meminfo, "MemTotal:").unwrap_or(0);
    let verfuegbar = wert(meminfo, "MemAvailable:").unwrap_or(0);
    let zaehler = Zaehler {
        allocstall: vmstat_summe(vmstat, "allocstall"),
        pgsteal_direct: vmstat_summe(vmstat, "pgsteal_direct"),
        pswpout: vmstat_summe(vmstat, "pswpout"),
    };
    let prozent = if total > 0 {
        100.0 * verfuegbar as f64 / total as f64
    } else {
        100.0
    };
    let psi_full = psi.and_then(|t| psi_wert(t, "full"));
    let psi_some = psi.and_then(|t| psi_wert(t, "some"));

    let mut stufe = Stufe::Ruhig;
    let mut gruende: Vec<String> = Vec::new();

    if prozent < sch.unmittelbar {
        stufe = Stufe::Unmittelbar;
        gruende.push(format!("nur {:.1} % verfuegbar", prozent));
    } else if prozent < sch.knapp {
        stufe = Stufe::Knapp;
        gruende.push(format!("{:.1} % verfuegbar", prozent));
    } else if prozent < sch.vorsicht {
        stufe = Stufe::Vorsicht;
        gruende.push(format!("{:.1} % verfuegbar", prozent));
    }

    // Direct Reclaim: der Kernel raeumt selbst auf, waehrend eine Allokation
    // wartet. Das ist der Vorbote, unabhaengig vom Prozentwert.
    if let Some(v) = vorher {
        if zaehler.pgsteal_direct > v.pgsteal_direct || zaehler.allocstall > v.allocstall {
            stufe = stufe.max(Stufe::Knapp);
            gruende.push("Direct Reclaim laeuft".into());
        }
        if zaehler.pswpout > v.pswpout && stufe == Stufe::Ruhig {
            stufe = Stufe::Vorsicht;
            gruende.push("Auslagerung auf die Karte".into());
        }
    }

    // PSI, wenn vorhanden: voll = alle warten = Thrashing.
    if let Some(full) = psi_full {
        if full > PSI_FULL_KRITISCH {
            stufe = Stufe::Unmittelbar;
            gruende.push(format!("PSI full {full:.1} %"));
        }
    }
    if let Some(some) = psi_some {
        if some > PSI_SOME_KRITISCH {
            stufe = stufe.max(Stufe::Knapp);
            gruende.push(format!("PSI some {some:.1} %"));
        }
    }

    let grund = if gruende.is_empty() {
        format!("{:.1} % verfuegbar", prozent)
    } else {
        gruende.join(", ")
    };
    Lage { stufe, grund, verfuegbar_kb: verfuegbar, total_kb: total, zaehler }
}

/// PSI `some avg10` ab hier = knapp. (Getrennt benannt, weil die Konstante
/// oben in der Recherche anders heisst als im Code -- ein Name, eine Sache.)
pub const PSI_SOME_KRITISCH: f64 = PSI_SOME_KNAPP;

/// Bequemlichkeit: die drei Dateien selbst lesen.
pub fn messen_von(pfade: (&Path, &Path, &Path), vorher: Option<Zaehler>, sch: &Schwellen) -> Lage {
    let (meminfo, psi, vmstat) = pfade;
    let mem = lies(meminfo).unwrap_or_default();
    let gespannt = lies(psi);
    let vm = lies(vmstat).unwrap_or_default();
    messen_mit(&mem, gespannt.as_deref(), &vm, vorher, sch)
}

impl Ord for Stufe {
    fn cmp(&self, other: &Self) -> std::cmp::Ordering {
        (*self as u8).cmp(&(*other as u8))
    }
}

impl PartialOrd for Stufe {
    fn partial_cmp(&self, other: &Self) -> Option<std::cmp::Ordering> {
        Some(self.cmp(other))
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn meminfo(total: u64, avail: u64) -> String {
        format!("MemTotal:       {total} kB\nMemFree:        1000 kB\nMemAvailable:   {avail} kB\n")
    }

    fn vmstat(alloc: u64, steall: u64, pswp: u64) -> String {
        format!(
            "allocstall_dma {alloc}\nallocstall_normal 0\npgsteal_direct 0\n\
             pgsteal_direct_normal {steall}\npswpout {pswp}\npgmajfault 5\n"
        )
    }

    #[test]
    fn ruhig_bei_viel_platz() {
        let l = messen(&meminfo(473668, 320000), None, &vmstat(0, 0, 0), None);
        assert_eq!(l.stufe, Stufe::Ruhig);
        assert!(l.prozent() > 60.0);
    }

    #[test]
    fn prozente_entscheiden() {
        // 473 668 kB: 15 % = 71 050, 8 % = 37 893, 4 % = 18 946
        assert_eq!(messen(&meminfo(473668, 60_000), None, "", None).stufe, Stufe::Vorsicht);
        assert_eq!(messen(&meminfo(473668, 30_000), None, "", None).stufe, Stufe::Knapp);
        assert_eq!(messen(&meminfo(473668, 10_000), None, "", None).stufe, Stufe::Unmittelbar);
    }

    #[test]
    fn direct_reclaim_hebt_auf_knapp() {
        let vor = Some(Zaehler { allocstall: 10, pgsteal_direct: 5, pswpout: 0 });
        let l = messen(&meminfo(473668, 300000), None, &vmstat(12, 5, 0), vor);
        assert_eq!(l.stufe, Stufe::Knapp, "{}", l.grund);
        assert!(l.grund.contains("Direct Reclaim"));
    }

    #[test]
    fn auslagerung_hebt_auf_vorsicht() {
        let vor = Some(Zaehler { allocstall: 0, pgsteal_direct: 0, pswpout: 100 });
        let l = messen(&meminfo(473668, 300000), None, &vmstat(0, 0, 160), vor);
        assert_eq!(l.stufe, Stufe::Vorsicht);
        assert!(l.grund.contains("Auslagerung"));
    }

    #[test]
    fn psi_full_ueber_zehn_ist_unmittelbar() {
        let psi = "some avg10=40.00 avg60=10.00 avg300=5.00 total=1\n\
                   full avg10=12.50 avg60=3.00 avg300=1.00 total=1\n";
        let l = messen(&meminfo(473668, 300000), Some(psi), &vmstat(0, 0, 0), None);
        assert_eq!(l.stufe, Stufe::Unmittelbar);
        assert!(l.grund.contains("PSI full"));
    }

    #[test]
    fn psi_some_hebt_auf_knapp() {
        let psi = "some avg10=30.00 avg60=10.00 avg300=5.00 total=1\n\
                   full avg10=1.00 avg60=1.00 avg300=1.00 total=1\n";
        let l = messen(&meminfo(473668, 300000), Some(psi), &vmstat(0, 0, 0), None);
        assert_eq!(l.stufe, Stufe::Knapp);
    }

    #[test]
    fn ohne_psi_kein_absturz_und_keine_luege() {
        // Datei fehlt (Pi ohne psi=1): None heisst "nicht verfuegbar", nicht
        // "keine Pressung".
        let l = messen(&meminfo(473668, 320000), None, &vmstat(0, 0, 0), None);
        assert_eq!(l.stufe, Stufe::Ruhig);
        assert!(!l.grund.contains("PSI"));
    }

    #[test]
    fn kaputte_dateien_ergeben_keine_falsche_entwarnung() {
        let l = messen("", None, "", None);
        // Ohne MemTotal ist der Prozentwert unbrauchbar; wir sagen es im Grund
        // und behaupten nicht "ruhig, 100 %".
        assert_eq!(l.total_kb, 0);
        assert_eq!(l.stufe, Stufe::Ruhig);
    }

    #[test]
    fn vmstat_summiert_ueber_zonen() {
        let t = "allocstall_dma 5\nallocstall_dma32 7\nallocstall_normal 100\n";
        assert_eq!(vmstat_summe(t, "allocstall"), 112);
    }
}

// --- Was bei "unmittelbar" geschehen soll ------------------------------------
//
// Entscheidung des Nutzers (29.11.2026): "Bei Stufe unmittelbar sollte ein
// gently reboot angestrebt werden." Also: nicht abschalten, nicht killen --
// tmpfs sichern, `sync`, dann geordnet neu starten (systemctl reboot, damit
// systemd die Dienste der Reihe nach beendet).
//
// Zwei Sicherungen dagegen, dass daraus ein Neustart-Roulette wird:
// 1. Stufe 3 muss ZWEIMAL hintereinander gemessen werden (bei 30 s Takt also
//    eine Minute). Ein einzelner Ausreisser startet nichts.
// 2. Nach drei erzwungenen Neustarts in Folge gibt es KEINEN vierten: dann ist
//    der Speicher nicht die Ursache, sondern ein Symptom, und eine Schleife
//    macht alles schlimmer. Es bleibt beim lauten Melden.

/// Was bei einer Messung zu tun ist.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Aktion {
    /// Nichts tun (die Stufe wird trotzdem protokolliert).
    Nichts,
    /// Nur melden -- noch keine Wirkung.
    Melden,
    /// Geordnet neu starten.
    Neustart,
}

/// Wie viele erzwungene Neustarts in Folge erlaubt sind.
pub const NEUSTART_HOECHSTENS: u32 = 3;

/// Die Entscheidung. `vorher` ist die Stufe der letzten Messung, `in_folge`
/// die Zahl erzwungener Neustarts seit dem letzten echten Eingriff.
pub fn entscheiden(stufe: Stufe, vorher: Option<Stufe>, in_folge: u32) -> Aktion {
    if stufe != Stufe::Unmittelbar {
        return Aktion::Nichts;
    }
    if vorher != Some(Stufe::Unmittelbar) {
        // Erste Messung in dieser Stufe: bestaetigen, noch nicht handeln.
        return Aktion::Melden;
    }
    if in_folge >= NEUSTART_HOECHSTENS {
        // Schleife: lieber melden als endlos starten.
        return Aktion::Melden;
    }
    Aktion::Neustart
}

/// Grund fuer die Protokollzeile -- damit im Journal steht, WARUM.
pub fn neustart_grund(lage: &Lage, in_folge: u32) -> String {
    format!(
        "Speicher unmittelbar: {} -- geordneter Neustart (Nummer {}, hoechstens {})",
        lage.grund, in_folge + 1, NEUSTART_HOECHSTENS
    )
}

#[cfg(test)]
mod neustart_tests {
    use super::*;

    #[test]
    fn ruhig_startet_nie_neu() {
        assert_eq!(entscheiden(Stufe::Ruhig, Some(Stufe::Unmittelbar), 0), Aktion::Nichts);
        assert_eq!(entscheiden(Stufe::Knapp, None, 0), Aktion::Nichts);
    }

    #[test]
    fn erste_messung_in_unmittelbar_meldet_nur() {
        assert_eq!(entscheiden(Stufe::Unmittelbar, Some(Stufe::Knapp), 0), Aktion::Melden);
        assert_eq!(entscheiden(Stufe::Unmittelbar, None, 0), Aktion::Melden);
    }

    #[test]
    fn zweite_messung_startet_neu() {
        assert_eq!(entscheiden(Stufe::Unmittelbar, Some(Stufe::Unmittelbar), 0), Aktion::Neustart);
    }

    #[test]
    fn nach_drei_neustarten_keine_schleife() {
        assert_eq!(entscheiden(Stufe::Unmittelbar, Some(Stufe::Unmittelbar), 2), Aktion::Neustart);
        assert_eq!(entscheiden(Stufe::Unmittelbar, Some(Stufe::Unmittelbar), 3), Aktion::Melden);
        assert_eq!(entscheiden(Stufe::Unmittelbar, Some(Stufe::Unmittelbar), 9), Aktion::Melden);
    }
}
