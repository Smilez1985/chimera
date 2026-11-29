//! `chimera-neustart` — der Knopf als Kapsel.
//!
//! **Was das Programm tut:** Es startet **genau einen** systemd-Dienst neu,
//! nämlich den, dessen Name ihm beim Aufruf als *ein* Argument übergeben
//! wurde. Der Name muss in der hier **einkompilierten** Liste stehen; alles
//! andere wird abgelehnt, bevor irgendetwas passiert.
//!
//! **Was es nicht tut — und das ist der Punkt:** Es liest keine Datei, kein
//! Socket-Inhalt, keine Umgebungsvariable, keine Konfiguration. Es gibt
//! nichts, was man im Betrieb umschreiben könnte, und nichts, was ein
//! Aufrufer als Befehl einschleusen könnte. Die Argumentliste für `systemctl`
//! wird **hier** gebaut: festes Programm, festes Verb (`restart`), `--` vor
//! dem Namen. Kein `sh -c`, keine Shell, kein `PATH`.
//!
//! **Wie es root bekommt, ohne `setuid`:** Über systemd. Je Dienst gibt es
//! eine `.socket`-Einheit (root-eigen, Modus 0660, Gruppe `chimera-tor`) und
//! eine `.service`-Einheit, die dieses Programm mit **einem festen Argument**
//! startet. Der „Knopf" in der Oberfläche ist ein Verbindungsaufbau zu genau
//! diesem Socket — es wird nichts gesendet. Damit steht der Befehl in einer
//! root-eigenen Unit, nicht in der Anfrage.
//!
//! **Missbrauchsbremse:** `StartLimitBurst`/`StartLimitIntervalSec` in der
//! Unit — systemd zählt selbst, das Programm braucht keine Zustandsdatei.
//!
//! Aufruf: `chimera-neustart <dienst>` mit `dienst` aus [`ERLAUBT`].

use std::process::Command;

/// Die einzigen Dienste, die dieses Programm kennt.
///
/// **Einkompiliert, nicht konfigurierbar** (smilez, 29.11.2026: „der Button
/// macht genau diesen Befehl ... nicht möglich, das im laufenden Betrieb
/// umzumappen"). Wer einen Dienst hinzufügen will, ändert diese Liste und
/// baut neu — und der Beleg dafür ist ein Commit, kein Zustand auf dem Gerät.
pub const ERLAUBT: &[&str] = &[
    "chimera.service",
    "chimera-tor.service",
    "chimera-runner.service",
    "chimera-sohelper.service",
];

/// Der Pfad zu `systemctl` — fest, nicht aus `PATH`. Ein untergeschobenes
/// `systemctl` im `PATH` wäre sonst genau der Weg, den diese Kapsel
/// verhindern soll.
pub const SYSTEMCTL: &str = "/bin/systemctl";

/// Ist der Name einer der erlaubten Dienste? Gibt den kanonischen Namen
/// zurück oder den Grund.
pub fn pruefen(name: &str) -> Result<&'static str, String> {
    let n = name.trim();
    if n.is_empty() {
        return Err("Kein Dienst angegeben.".into());
    }
    // Exakter Vergleich gegen die einkompilierte Liste. Kein Muster, kein
    // Präfix, kein `*`: „chimera" ist nicht „chimera-tor".
    match ERLAUBT.iter().find(|e| **e == n) {
        Some(e) => Ok(e),
        None => Err(format!(
            "Dienst {n:?} steht nicht in der Liste (erlaubt: {}).",
            ERLAUBT.join(", ")
        )),
    }
}

/// Die Argumentliste für `systemctl` für einen geprüften Namen.
pub fn argumente(dienst: &str) -> Vec<String> {
    // `--` trennt Optionen von Namen: ein Name, der mit `-` beginnt, kann so
    // nicht als Schalter gelesen werden. (Die Liste oben lässt ihn ohnehin
    // nicht durch — zwei Riegel, weil der zweite nichts kostet.)
    vec!["restart".to_string(), "--".to_string(), dienst.to_string()]
}

/// Neu starten. Gibt den Text von systemctl zurück oder den Grund.
pub fn neu_starten(dienst: &str) -> Result<String, String> {
    let dienst = pruefen(dienst)?;
    let args = argumente(dienst);
    let ausgabe = Command::new(SYSTEMCTL)
        .args(&args)
        .env_clear()
        .env("PATH", "/usr/sbin:/usr/bin:/sbin:/bin")
        .env("LANG", "C")
        .stdin(std::process::Stdio::null())
        .output()
        .map_err(|e| format!("{SYSTEMCTL} laesst sich nicht starten: {e}"))?;
    let text = String::from_utf8_lossy(&ausgabe.stdout).trim().to_string();
    let fehler = String::from_utf8_lossy(&ausgabe.stderr).trim().to_string();
    if !ausgabe.status.success() {
        return Err(if fehler.is_empty() {
            format!("systemctl restart {dienst} endete mit {:?}", ausgabe.status.code())
        } else {
            fehler
        });
    }
    Ok(if text.is_empty() {
        format!("{dienst} neu gestartet.")
    } else {
        text
    })
}

fn main() {
    let mut args = std::env::args().skip(1);
    let (Some(dienst), None) = (args.next(), args.next()) else {
        eprintln!("Aufruf: chimera-neustart <dienst>");
        eprintln!("Erlaubt: {}", ERLAUBT.join(", "));
        std::process::exit(2);
    };
    // Dieselbe Form wie beim Gateway und beim Ausfuehrer ("<programm> <VERSION>"):
    // das Ablege-Werkzeug prueft damit, ob das Binary zur VERSION im Repo passt.
    if dienst == "--version" || dienst == "-V" {
        println!("chimera-neustart {}", gemein::version());
        return;
    }
    match neu_starten(&dienst) {
        Ok(text) => {
            println!("{text}");
        }
        Err(grund) => {
            // Der Grund geht nach stderr und in den Exitcode — beides sieht
            // das Journal, und niemand muss raten, warum nichts passierte.
            eprintln!("{grund}");
            std::process::exit(1);
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn nur_die_vier_dienste_gehen_durch() {
        for d in ERLAUBT {
            assert_eq!(pruefen(d).unwrap(), *d, "{d}");
        }
        // Der Praefix-Fall: „chimera" ist ein eigener Dienst, kein Muster.
        assert!(pruefen("chimera").is_err(), "chimera ohne Endung");
        assert!(pruefen("chimera-tor").is_err(), "ohne .service");
    }

    #[test]
    fn alles_andere_wird_abgelehnt() {
        for (name, grund) in [
            ("", "leer"),
            ("   ", "nur Leerzeichen"),
            ("sshd.service", "fremder Dienst"),
            ("chimera.service; reboot", "Semikolon"),
            ("chimera.service\n reboot", "Zeilenumbruch"),
            ("--force", "Schalter"),
            ("chimera-tor.service ", "Leerzeichen am Ende ist erlaubt, wird getrimmt"),
        ] {
            let r = pruefen(name);
            if grund.starts_with("Leerzeichen am Ende") {
                assert!(r.is_ok(), "{grund}: {r:?}");
            } else {
                assert!(r.is_err(), "{grund} haette abgelehnt werden muessen");
            }
        }
    }

    #[test]
    fn die_argumentliste_hat_ein_trennzeichen() {
        let a = argumente("chimera.service");
        assert_eq!(a, vec!["restart", "--", "chimera.service"]);
    }

    #[test]
    fn ein_fremder_name_kommt_nicht_bis_zum_prozess() {
        // `neu_starten` prueft VOR dem Aufruf: der Fehler ist der Prueffehler,
        // nicht ein Startfehler.
        let e = neu_starten("sshd.service").unwrap_err();
        assert!(e.contains("steht nicht in der Liste"), "{e}");
    }
}
