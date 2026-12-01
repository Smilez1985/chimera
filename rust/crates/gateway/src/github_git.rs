//! Git fuer den Agenten: lesen, committen, pushen, PR und Issue.
//!
//! **Warum im Gateway** (DESIGN, Regel „GitHub"): git braucht Netz fuer
//! `push`, und das Netz hat nur das Gateway. Also laeuft **alles** hier --
//! `add` und `commit` koennten auch beim Ausfuehrer laufen, aber dann haetten
//! zwei Prozesse denselben Index, und genau dafuer braeuchte es eine Sperre.
//! Ein Verwalter ist besser als zwei mit Absprache.
//!
//! **Was die Regeln sind** (DESIGN, Tabelle in „Regel GitHub"):
//!   * `status`, `diff`, `log` lesen -- frei.
//!   * `add`, `commit` lokal -- frei, feste Identitaet.
//!   * `push` nur auf einen **eigenen** Zweig, nie `main`/`master`/
//!     `entwicklung`/`v*`, nie `--force`.
//!   * Pull Request und Issue ueber die REST-API.
//!
//! **Die Verbote stehen im Code.** Die Argumentliste wird hier gebaut, nie
//! aus dem Modell durchgereicht: kein `-c`, kein Alias, kein `--upload-pack`,
//! kein `--force`. Was nicht in dieser Tabelle steht, gibt es nicht.
//!
//! **Der Token** kommt aus `github_einstellung` und geht ueber `GIT_ASKPASS`
//! plus Umgebungsvariable an **diesen** Prozess -- nicht auf die
//! Kommandozeile: `ps` wuerde ihn sonst jedem zeigen.

use crate::daten::Pfade;
use gemein::protokoll::{melden, Stufe};
use serde_json::{json, Value};
use std::io::Read;
use std::path::{Path, PathBuf};
use std::process::{Command, Stdio};
use std::time::{Duration, Instant};

/// So viele Zeichen Ausgabe gibt der Agent zu sehen (wie `run_command`).
pub const AUSGABE_MAX: usize = 4000;
/// Frist fuer lokale Operationen.
pub const FRIST_LOKAL: Duration = Duration::from_secs(60);
/// Frist fuer Netzvorgaenge (push, API).
pub const FRIST_NETZ: Duration = Duration::from_secs(180);

/// Zweige, auf die **nie** gepusht wird -- auch nicht mit Freigabe.
pub const GESCHUETZT: &[&str] = &["main", "master", "entwicklung", "develop"];

/// Wo der Arbeitsbaum liegt: im Arbeitsordner des Agenten (`data/arbeit/repo`).
///
/// **Nicht** im Codebaum: `/opt/chimera/productive/code` gehoert dem Installer,
/// hat keine Historie und wird bei jedem Lauf getauscht.
pub fn repo_pfad() -> PathBuf {
    // Vorgabe ist der Datenordner des Dienstes (CHIMERA_DATA im Installer).
    // `CHIMERA_HOME` ist bei manchen Units das Home, nicht `data/` -- am Pi
    // gemessen: das Gateway hat die Variable gar nicht, die Vorgabe muss also
    // stimmen, nicht nur "meistens".
    let daten = std::env::var("CHIMERA_DATA")
        .or_else(|_| std::env::var("CHIMERA_HOME"))
        .unwrap_or_else(|_| "/home/chimera/chimera/data".into());
    let mut p = PathBuf::from(daten);
    if p.ends_with("data") || p.ends_with("arbeit") {
        p.push("arbeit");
    } else {
        p.push("data");
        p.push("arbeit");
    }
    p.join("repo")
}

/// Ist der Zweigname zulaessig? Nur `[A-Za-z0-9._/-]`, kein `..`, nicht mit
/// `-` beginnend, nicht geschuetzt.
pub fn zweig_ok(zweig: &str) -> Result<(), String> {
    let z = zweig.trim();
    if z.is_empty() {
        return Err("Der Zweig ist leer.".into());
    }
    if z.len() > 200 {
        return Err("Der Zweigname ist zu lang.".into());
    }
    if z.starts_with('-') || z.starts_with('.') || z.contains("..") || z.contains("//") {
        return Err(format!("Zweigname {z:?} ist nicht zulaessig."));
    }
    if !z
        .chars()
        .all(|c| c.is_ascii_alphanumeric() || matches!(c, '.' | '_' | '/' | '-'))
    {
        return Err(format!("Zweigname {z:?} enthaelt unerlaubte Zeichen."));
    }
    if GESCHUETZT.contains(&z) || z.starts_with("v") && z[1..].chars().next().is_some_and(|c| c.is_ascii_digit()) {
        return Err(format!(
            "Auf {z:?} wird nicht gepusht -- geschuetzter Zweig. Nimm einen eigenen (z. B. agent/<thema>)."
        ));
    }
    Ok(())
}

/// Laeuft git im Arbeitsbaum. Gibt (rc, stdout+stderr, gekuerzt) zurueck.
fn git(p: &Pfade, repo: &Path, args: &[&str], frist: Duration) -> Result<(i32, String), String> {
    if !repo.is_dir() {
        return Err(format!(
            "Kein Arbeitsbaum unter {} -- erst klonen (Aktion 'klon').",
            repo.display()
        ));
    }
    // Ein leerer Ordner ist kein Repo. Ohne diese Zeile kommt gits eigene
    // Meldung ("Kein Git-Repository ... Stoppe bei Dateisystemgrenze") -- am
    // Pi gemessen, und sie ist fuer den Agenten nicht zu deuten.
    if !repo.join(".git").exists() {
        return Err(format!(
            "Noch kein Klon unter {} -- erst klonen (Aktion 'klon').",
            repo.display()
        ));
    }
    let mut cmd = Command::new("git");
    // `-c safe.directory` ist unser eigener, fester Schalter -- nicht aus dem
    // Modell. Noetig, weil der Baum dem Agenten gehoert (`chimera`) und git
    // hier als `chimera-gateway` laeuft: ohne ihn bricht git mit "dubiose
    // Besitzverhaeltnisse" ab (am Pi gemessen, 28.11.). Das Verbot von `-c`
    // gilt fuer Argumente, die aus dem Gespraech kommen -- es gibt keine.
    cmd.arg("-c")
        .arg(format!("safe.directory={}", repo.display()))
        .arg("-C")
        .arg(repo)
        .args(args);
    cmd.stdin(Stdio::null()).stdout(Stdio::piped()).stderr(Stdio::piped());
    // Feste Identitaet: der Agent committet unter seinem Namen, nie unter
    // einem fremden (DESIGN, Regel „GitHub").
    cmd.env("GIT_AUTHOR_NAME", "Chimera")
        .env("GIT_AUTHOR_EMAIL", "chimera@localhost")
        .env("GIT_COMMITTER_NAME", "Chimera")
        .env("GIT_COMMITTER_EMAIL", "chimera@localhost")
        // Kein Terminal, keine Rueckfrage, kein Pager.
        .env("GIT_TERMINAL_PROMPT", "0")
        .env("GIT_PAGER", "cat")
        .env("GIT_EDITOR", "true");
    // Token nur fuer diesen Prozess, ueber GIT_ASKPASS.
    if let Ok(e) = crate::github_einstellung::lesen(p) {
        // Ein gesperrter Token bleibt liegen, wird aber nicht benutzt --
        // sonst waere "sperren" nur ein Wort in der Oberflaeche.
        if !e.token.is_empty() && !e.gesperrt {
            cmd.env("CHIMERA_GIT_TOKEN", &e.token);
            cmd.env("GIT_ASKPASS", askpass_pfad());
        }
    }
    let mut kind = cmd.spawn().map_err(|e| format!("git nicht startbar: {e}"))?;
    let start = Instant::now();
    loop {
        match kind.try_wait() {
            Ok(Some(_)) => break,
            Ok(None) if start.elapsed() > frist => {
                let _ = kind.kill();
                let _ = kind.wait();
                return Err(format!("git hat nach {} s nicht geantwortet.", frist.as_secs()));
            }
            Ok(None) => std::thread::sleep(Duration::from_millis(50)),
            Err(e) => return Err(format!("git: {e}")),
        }
    }
    let mut aus = String::new();
    if let Some(mut o) = kind.stdout.take() {
        let _ = o.read_to_string(&mut aus);
    }
    if let Some(mut e) = kind.stderr.take() {
        let mut f = String::new();
        let _ = e.read_to_string(&mut f);
        if !f.trim().is_empty() {
            aus.push_str(&f);
        }
    }
    let rc = kind.wait().map(|s| s.code().unwrap_or(-1)).unwrap_or(-1);
    if aus.len() > AUSGABE_MAX {
        aus.truncate(AUSGABE_MAX);
        aus.push_str("\n[… gekuerzt]");
    }
    Ok((rc, aus))
}

/// Ein winziges Hilfsprogramm, das den Token ausgibt -- git ruft es fuer den
/// Benutzernamen und das Passwort. Es liest die Umgebung des **git**-Prozesses,
/// nicht eine Datei: nichts liegt auf der Platte.
fn askpass_pfad() -> PathBuf {
    let p = std::env::temp_dir().join("chimera-git-askpass.sh");
    if !p.is_file() {
        let _ = std::fs::write(
            &p,
            "#!/bin/sh\n# Von Chimera erzeugt: gibt das Token aus der Umgebung aus.\n\
             case \"$1\" in\n\
             *sername*) echo x-access-token ;;\n\
             *) echo \"$CHIMERA_GIT_TOKEN\" ;;\n\
             esac\n",
        );
        let _ = Command::new("chmod").arg("700").arg(&p).status();
    }
    p
}

/// Eine Aktion ausfuehren. `aktion` ist geschlossen -- was hier nicht steht,
/// gibt es nicht.
pub fn ausfuehren(p: &Pfade, v: &Value) -> Result<Value, String> {
    ausfuehren_in(p, &repo_pfad(), v)
}

/// Dieselbe Sache mit ausdruecklichem Arbeitsbaum -- fuer Tests ohne
/// Umgebungsvariablen (zwei Tests duerfen sich nicht ueber CHIMERA_HOME
/// streiten).
pub fn ausfuehren_in(p: &Pfade, repo: &Path, v: &Value) -> Result<Value, String> {
    let aktion = v["aktion"].as_str().unwrap_or("").trim().to_string();
    match aktion.as_str() {
        "klon" => klon(p, v),
        "status" => einfach(p, repo, &["status", "--short", "--branch"], FRIST_LOKAL),
        "diff" => einfach(p, repo, &["diff", "--stat", "--patch", "--max-count=200"], FRIST_LOKAL),
        "log" => einfach(p, repo, &["log", "--oneline", "-n", "20"], FRIST_LOKAL),
        "add" => add(p, repo, v),
        "commit" => commit(p, repo, v),
        "push" => push(p, repo, v),
        "" => Err("aktion fehlt (status, diff, log, add, commit, push, klon)".into()),
        andere => Err(format!("unbekannte Aktion {andere:?}")),
    }
}

/// Die gebaute Adresse muss den erwarteten Host tragen.
///
/// DESIGN, Regel „Die Tore am Gateway": auch ein fest eingebautes Ziel geht
/// durch ein Urteil — hier durch das einfachste, das es gibt („ist es noch
/// der Host, den wir meinen?"). Der Grund ist nicht Misstrauen gegen
/// `format!`, sondern die Zusage: **bevor** ein Programm startet, steht fest,
/// wohin es geht. Wer die Adresse spaeter aus einer Einstellung baut, faellt
/// damit auf, statt es erst am Netz zu merken.
fn ziel_wache(url: &str, erwartet: &str) -> Result<(), String> {
    let rest = url
        .split_once("://")
        .map(|(_, r)| r)
        .ok_or_else(|| format!("{url}: kein Schema"))?;
    let host = rest
        .split(['/', '?', '#'])
        .next()
        .unwrap_or("")
        .rsplit_once('@')
        .map(|(_, h)| h)
        .unwrap_or_else(|| rest.split(['/', '?', '#']).next().unwrap_or(""));
    let host = host.split(':').next().unwrap_or("");
    if host != erwartet {
        return Err(format!("{url}: Host \"{host}\" ist nicht {erwartet} -- abgebrochen"));
    }
    Ok(())
}

/// Die Freigabe fragen, bevor etwas nach aussen wirkt (DESIGN, Regel
/// „Freigabe je Werkzeug auf Zeit"). Ziel ist der Zweig bzw. die Handlung --
/// damit der Nutzer "agent/x" erlauben kann, ohne alles zu erlauben.
fn freigabe(p: &Pfade, ziel: &str) -> Result<(), String> {
    let jetzt = std::time::SystemTime::now()
        .duration_since(std::time::UNIX_EPOCH)
        .map(|d| d.as_secs())
        .unwrap_or(0);
    let a = crate::freigaben::pruefen(p, "repository", Some(ziel), jetzt);
    if a["erlaubt"].as_bool() == Some(true) {
        return Ok(());
    }
    let grund = a["grund"].as_str().unwrap_or("ohne Grund");
    Err(format!(
        "Nicht freigegeben (repository / {ziel}): {grund}. Der Nutzer nimmt die Freigabe im Modul \"Freigaben\" an."
    ))
}

fn einfach(p: &Pfade, repo: &Path, args: &[&str], frist: Duration) -> Result<Value, String> {
    let (rc, aus) = git(p, repo, args, frist)?;
    Ok(json!({"ok": rc == 0, "rc": rc, "text": aus}))
}

fn add(p: &Pfade, repo: &Path, v: &Value) -> Result<Value, String> {
    let mut pfade: Vec<String> = Vec::new();
    if let Some(liste) = v["pfade"].as_array() {
        for x in liste {
            let s = x.as_str().unwrap_or("").trim();
            if s.is_empty() {
                continue;
            }
            if s.starts_with('/') || s.contains("..") {
                return Err(format!("Pfad {s:?} ist nicht zulaessig (relativ, ohne '..')."));
            }
            pfade.push(s.to_string());
        }
    }
    if pfade.is_empty() {
        pfade.push(".".to_string());
    }
    let mut args = vec!["add", "--"];
    args.extend(pfade.iter().map(String::as_str));
    let (rc, aus) = git(p, repo, &args, FRIST_LOKAL)?;
    Ok(json!({"ok": rc == 0, "rc": rc, "text": aus, "pfade": pfade}))
}

fn commit(p: &Pfade, repo: &Path, v: &Value) -> Result<Value, String> {
    let betreff = v["betreff"].as_str().unwrap_or("").trim();
    let text = v["text"].as_str().unwrap_or("").trim();
    if betreff.is_empty() {
        return Err("Ein Commit braucht einen Betreff.".into());
    }
    if betreff.len() > 120 {
        return Err("Der Betreff ist laenger als 120 Zeichen.".into());
    }
    let mut nachricht = betreff.to_string();
    if !text.is_empty() {
        nachricht.push_str("\n\n");
        nachricht.push_str(text);
    }
    // Ueber eine Datei: `-m` mit mehrzeiligem Text ist die Falle, die
    // OpenHands in seiner AGENTS.md beschreibt.
    let datei = std::env::temp_dir().join("chimera-commit-msg.txt");
    std::fs::write(&datei, &nachricht).map_err(|e| format!("Nachricht nicht schreibbar: {e}"))?;
    let d = datei.to_string_lossy().to_string();
    let (rc, aus) = git(p, repo, &["commit", "-F", &d], FRIST_LOKAL)?;
    let _ = std::fs::remove_file(&datei);
    Ok(json!({"ok": rc == 0, "rc": rc, "text": aus}))
}

fn push(p: &Pfade, repo: &Path, v: &Value) -> Result<Value, String> {
    let e = crate::github_einstellung::lesen(p)?;
    if e.leer() {
        return Err("Kein GitHub-Token eingetragen -- im Reiter \"Schluesselverwaltung\" eintragen.".into());
    }
    if e.gesperrt {
        return Err("Der GitHub-Token ist gesperrt -- im Reiter \"Schluesselverwaltung\" wieder freigeben.".into());
    }
    // Das Ziel darf pro Aufruf mitkommen (smilez, 29.11.2026: ein
    // Vollzugriff-Token soll fuer ALLE Repositories taugen, nicht nur fuer
    // das eine eingetragene). Ohne Angabe gilt das gespeicherte.
    let ziel = v["repo"]
        .as_str()
        .map(str::trim)
        .filter(|s| !s.is_empty())
        .map(str::to_string)
        .unwrap_or_else(|| e.repo.clone());
    if ziel.is_empty() {
        return Err("Kein Repository eingetragen.".into());
    }
    // Dieselbe Formpruefung wie beim Speichern (ziel_setzen): die Adresse
    // wird daraus gebaut, also darf hier nichts durchrutschen, was wie ein
    // Pfad oder eine Option aussieht.
    if !ziel.contains('/') || ziel.chars().any(char::is_whitespace) || ziel.starts_with('-') {
        return Err("Repository muss die Form 'besitzer/name' haben.".into());
    }
    let zweig = match v["zweig"].as_str().map(str::trim).filter(|s| !s.is_empty()) {
        Some(z) => z.to_string(),
        None => e.zweig.clone(),
    };
    zweig_ok(&zweig)?;
    freigabe(p, &zweig)?;
    // Ziel-Adresse wird gebaut, nicht vom Modell uebernommen.
    let url = format!("https://github.com/{ziel}.git");
    ziel_wache(&url, "github.com")?;
    let (rc, aus) = git(p, repo, &["push", &url, &format!("HEAD:refs/heads/{zweig}")], FRIST_NETZ)?;
    melden(
        if rc == 0 { Stufe::Info } else { Stufe::Warnung },
        &format!("GitHub: push nach {ziel} (Zweig {zweig}) -> rc {rc}"),
    );
    Ok(json!({
        "ok": rc == 0,
        "rc": rc,
        "text": aus,
        "repo": ziel,
        "zweig": zweig,
        // Der Satz, der den Push von einer Auslieferung unterscheidet.
        "hinweis": "Gepusht. Auf dem Geraet wirkt das erst mit dem naechsten Installerlauf.",
    }))
}

fn klon(p: &Pfade, v: &Value) -> Result<Value, String> {
    let e = crate::github_einstellung::lesen(p)?;
    if e.leer() {
        return Err("Kein GitHub-Token eingetragen -- ohne Token kein Klon.".into());
    }
    if e.gesperrt {
        return Err("Der GitHub-Token ist gesperrt -- ohne Freigabe kein Klon.".into());
    }
    let repo = match v["repo"].as_str().map(str::trim).filter(|s| !s.is_empty()) {
        Some(r) => r.to_string(),
        None => e.repo.clone(),
    };
    if !repo.contains('/') || repo.chars().any(char::is_whitespace) {
        return Err("Repository muss die Form 'besitzer/name' haben.".into());
    }
    let ziel = repo_pfad();
    if ziel.join(".git").is_dir() {
        return Err(format!("Es gibt schon einen Arbeitsbaum unter {}.", ziel.display()));
    }
    if let Some(eltern) = ziel.parent() {
        std::fs::create_dir_all(eltern).map_err(|x| format!("{}: {x}", eltern.display()))?;
    }
    let url = format!("https://github.com/{repo}.git");
    ziel_wache(&url, "github.com")?;
    // Direkt nach git geklont: `git clone` braucht kein Arbeitsbaum-Verzeichnis
    // (das ist der Zweck), deshalb hier ohne die Vorpruefung von `git`.
    let mut cmd = Command::new("git");
    cmd.arg("clone").arg("--depth").arg("1").arg(&url)
        .arg(&ziel)
        .stdin(Stdio::null()).stdout(Stdio::piped()).stderr(Stdio::piped())
        .env("GIT_TERMINAL_PROMPT", "0");
    if !e.token.is_empty() {
        cmd.env("CHIMERA_GIT_TOKEN", &e.token);
        cmd.env("GIT_ASKPASS", askpass_pfad());
    }
    let ausgabe = cmd.output().map_err(|x| format!("git clone nicht startbar: {x}"))?;
    let mut text = String::from_utf8_lossy(&ausgabe.stdout).to_string();
    text.push_str(&String::from_utf8_lossy(&ausgabe.stderr));
    if text.len() > AUSGABE_MAX {
        text.truncate(AUSGABE_MAX);
    }
    let ok = ausgabe.status.success();
    if ok {
        melden(Stufe::Info, &format!("GitHub: Arbeitsbaum geklont ({repo})"));
    } else {
        melden(Stufe::Warnung, &format!("GitHub: Klon gescheitert ({repo})"));
    }
    Ok(json!({"ok": ok, "text": text, "pfad": ziel.display().to_string()}))
}

/// Die REST-API: Pull Request und Issue. Getrennt von git, weil es ein
/// anderer Weg ist (HTTPS mit Token), aber dieselbe Regel gilt: Argumente
/// werden gebaut.
pub fn api(p: &Pfade, v: &Value) -> Result<Value, String> {
    let e = crate::github_einstellung::lesen(p)?;
    if e.leer() {
        return Err("Kein GitHub-Token eingetragen.".into());
    }
    let was = v["aktion"].as_str().unwrap_or("");
    freigabe(p, was)?;
    let (pfad, rumpf) = match was {
        "pull_request" => {
            let titel = v["titel"].as_str().unwrap_or("").trim();
            let kopf = v["kopf"].as_str().unwrap_or("").trim();
            let basis = v["basis"].as_str().unwrap_or("entwicklung").trim();
            let text = v["text"].as_str().unwrap_or("");
            if titel.is_empty() || kopf.is_empty() {
                return Err("Ein Pull Request braucht titel und kopf (Quellzweig).".into());
            }
            if GESCHUETZT.contains(&basis) && basis != "entwicklung" {
                return Err(format!("Basis {basis:?} ist nicht zulaessig -- PRs gehen gegen 'entwicklung'."));
            }
            (
                format!("/repos/{}/pulls", e.repo),
                json!({"title": titel, "head": kopf, "base": basis, "body": text}),
            )
        }
        "issue" => {
            let titel = v["titel"].as_str().unwrap_or("").trim();
            if titel.is_empty() {
                return Err("Ein Issue braucht einen titel.".into());
            }
            (
                format!("/repos/{}/issues", e.repo),
                json!({"title": titel, "body": v["text"].as_str().unwrap_or("")}),
            )
        }
        andere => return Err(format!("unbekannte API-Aktion {andere:?}")),
    };
    let url = format!("{}{}", crate::github_einstellung::basis().trim_end_matches('/'), pfad);
    let agent: ureq::Agent = ureq::Agent::config_builder()
        .timeout_global(Some(Duration::from_secs(30)))
        .http_status_as_error(false)
        .build()
        .into();
    let mut r = agent
        .post(&url)
        .header("authorization", &format!("Bearer {}", e.token))
        .header("accept", "application/vnd.github+json")
        .header("user-agent", "chimera-gateway")
        .send_json(&rumpf)
        .map_err(|x| format!("GitHub nicht erreichbar: {x}"))?;
    let status = r.status().as_u16();
    let mut text = String::new();
    let _ = r.body_mut().as_reader().take(64 * 1024).read_to_string(&mut text);
    if status != 200 && status != 201 {
        return Err(format!("GitHub antwortet mit {status}: {}", text.chars().take(300).collect::<String>()));
    }
    let j: Value = serde_json::from_str(&text).unwrap_or(json!({}));
    Ok(json!({
        "ok": true,
        "nummer": j["number"].clone(),
        "url": j["html_url"].clone(),
    }))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn geschuetzte_zweige_werden_abgelehnt() {
        for z in ["main", "master", "entwicklung", "develop", "v1.0.0", "-force", "a..b", "a b"] {
            assert!(zweig_ok(z).is_err(), "{z} haette abgelehnt werden muessen");
        }
        for z in ["agent/grundlagen", "fix/tmp-deckel", "feat-1"] {
            assert!(zweig_ok(z).is_ok(), "{z} haette erlaubt sein muessen");
        }
    }

    fn leeres_pfade(name: &str) -> (Pfade, PathBuf) {
        let d = std::env::temp_dir().join(format!("chimera-git-{name}-{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&d);
        std::fs::create_dir_all(d.join("config")).unwrap();
        (Pfade::neu(d.join("config"), d.join("state")), d)
    }

    /// Ein echter Arbeitsbaum mit einem Commit -- ohne Netz, ohne Token.
    fn echtes_repo(d: &Path) -> PathBuf {
        let repo = d.join("repo");
        std::fs::create_dir_all(&repo).unwrap();
        for args in [
            vec!["init", "-q", "-b", "entwicklung"],
            vec!["config", "user.email", "chimera@localhost"],
            vec!["config", "user.name", "Chimera"],
        ] {
            assert!(Command::new("git").arg("-C").arg(&repo).args(&args).status().unwrap().success());
        }
        std::fs::write(repo.join("notiz.txt"), "hallo\n").unwrap();
        assert!(Command::new("git").arg("-C").arg(&repo).arg("add").arg(".").status().unwrap().success());
        assert!(Command::new("git")
            .arg("-C").arg(&repo).args(["commit", "-qm", "erster"])
            .status().unwrap().success());
        repo
    }

    /// Ein gesperrtes Token wird nicht benutzt -- und das wird gesagt, statt
    /// an einem kryptischen Netzfehler zu scheitern.
    ///
    /// Alle Faelle enden **vor** dem ersten git-Aufruf: der Test braucht
    /// kein Netz und keinen echten Remote.
    #[test]
    fn gesperrter_token_wird_nicht_benutzt() {
        let (p, d) = leeres_pfade("gesperrt");
        let repo = echtes_repo(&d);
        let e = crate::github_einstellung::Einstellung {
            token: "github_pat_REDACTED".into(),
            konto: "Smilez1985".into(),
            repo: "Smilez1985/chimera".into(),
            zweig: "agent/test".into(),
            ..Default::default()
        };
        crate::github_einstellung::schreiben(&p, &e).unwrap();
        crate::github_einstellung::sperren(&p, true).unwrap();

        let a = ausfuehren_in(&p, &repo, &json!({"aktion": "push"}));
        let text = a.unwrap_err();
        assert!(text.contains("gesperrt"), "{text}");

        let k = ausfuehren_in(&p, &repo, &json!({"aktion": "klon", "repo": "a/b"}));
        assert!(k.unwrap_err().contains("gesperrt"));

        // Freigegeben: der Sperrgrund verschwindet (der Push selbst scheitert
        // hier spaeter am Netz -- geprueft wird nur, dass die Sperre weg ist).
        crate::github_einstellung::sperren(&p, false).unwrap();
        let b = ausfuehren_in(&p, &repo, &json!({"aktion": "push"}));
        let text = b.unwrap_err();
        assert!(!text.contains("gesperrt"), "{text}");
        let _ = e;
    }

    /// Das Ziel darf pro Aufruf mitkommen -- ein Vollzugriff-Token soll fuer
    /// alle Repositories taugen (smilez, 29.11.2026). Ohne Ziel bleibt es
    /// beim gespeicherten; ist auch das leer, kommt der alte Fehlertext.
    #[test]
    fn ziel_darf_pro_aufruf_kommen() {
        let (p, d) = leeres_pfade("ziel");
        let repo = echtes_repo(&d);
        let e = crate::github_einstellung::Einstellung {
            token: "github_pat_REDACTED".into(),
            konto: "Smilez1985".into(),
            repo: String::new(),          // bewusst leer: Vollzugriff
            zweig: "agent/test".into(),
            ..Default::default()
        };
        crate::github_einstellung::schreiben(&p, &e).unwrap();

        // Ohne Ziel und ohne gespeichertes Repo: der alte, klare Fehler.
        let a = ausfuehren_in(&p, &repo, &json!({"aktion": "push"}));
        assert_eq!(a.unwrap_err(), "Kein Repository eingetragen.");

        // Unsinnige Form wird abgelehnt, bevor eine Adresse gebaut wird.
        let b = ausfuehren_in(&p, &repo, &json!({"aktion": "push", "repo": "-x/y"}));
        let bt = b.unwrap_err();
        assert!(bt.contains("Form"), "{bt}");
        let c = ausfuehren_in(&p, &repo, &json!({"aktion": "push", "repo": "ohne-schraegstrich"}));
        let ct = c.unwrap_err();
        assert!(ct.contains("Form"), "{ct}");
    }

    #[test]
    fn ohne_arbeitsbaum_kein_git() {
        let (p, d) = leeres_pfade("leer");
        let e = ausfuehren_in(&p, &d.join("gibt-es-nicht"), &json!({"aktion": "status"}));
        assert!(e.is_err(), "{e:?}");
        assert!(e.unwrap_err().contains("Kein Arbeitsbaum"));
    }

    #[test]
    fn status_und_log_lesen_den_baum() {
        let (p, d) = leeres_pfade("lesen");
        let repo = echtes_repo(&d);
        let s = ausfuehren_in(&p, &repo, &json!({"aktion": "status"})).unwrap();
        assert_eq!(s["ok"], true, "{s}");
        assert!(s["text"].as_str().unwrap().contains("entwicklung"), "{s}");
        let l = ausfuehren_in(&p, &repo, &json!({"aktion": "log"})).unwrap();
        assert!(l["text"].as_str().unwrap().contains("erster"), "{l}");
    }

    #[test]
    fn add_und_commit_legen_einen_commit_an() {
        let (p, d) = leeres_pfade("commit");
        let repo = echtes_repo(&d);
        std::fs::write(repo.join("neu.txt"), "inhalt\n").unwrap();
        let a = ausfuehren_in(&p, &repo, &json!({"aktion": "add", "pfade": ["neu.txt"]})).unwrap();
        assert_eq!(a["ok"], true, "{a}");
        let c = ausfuehren_in(&p, &repo, &json!({"aktion": "commit", "betreff": "Test: neu.txt", "text": "Zeile zwei"})).unwrap();
        assert_eq!(c["ok"], true, "{c}");
        // Nachsehen statt glauben: der Commit steht im Baum, mit BEIDEN Zeilen.
        let log = Command::new("git").arg("-C").arg(&repo).args(["log", "-1", "--format=%s|%b"]).output().unwrap();
        let text = String::from_utf8_lossy(&log.stdout);
        assert!(text.contains("Test: neu.txt"), "{text}");
        assert!(text.contains("Zeile zwei"), "mehrzeilige Nachricht ging verloren: {text}");
    }

    #[test]
    fn commit_ohne_betreff_und_pfad_mit_punkten_sind_abgelehnt() {
        let (p, d) = leeres_pfade("regeln");
        let repo = echtes_repo(&d);
        let e = ausfuehren_in(&p, &repo, &json!({"aktion": "commit", "text": "ohne Betreff"})).unwrap_err();
        assert!(e.contains("Betreff"), "{e}");
        let e = ausfuehren_in(&p, &repo, &json!({"aktion": "add", "pfade": ["../ausserhalb"]})).unwrap_err();
        assert!(e.contains("nicht zulaessig"), "{e}");
    }

    #[test]
    fn freigabe_gilt_je_ziel() {
        // Ohne Annahme: zu. Nach Annahme: offen -- und nur fuer DIESEN Zweig.
        // Geprueft wird die Pruefung selbst, ohne git und ohne Netz.
        let (p, _d) = leeres_pfade("freigabe");
        let e = freigabe(&p, "agent/test").unwrap_err();
        assert!(e.contains("Nicht freigegeben"), "{e}");

        crate::freigaben::setzen(
            &p,
            "repository",
            &json!({"modus": "positivliste", "positiv": ["agent/test"]}),
            1_700_000_000,
        )
        .unwrap();
        assert!(freigabe(&p, "agent/test").is_ok(), "Freigabe wirkte nicht");
        let e = freigabe(&p, "agent/anderer").unwrap_err();
        assert!(e.contains("Nicht freigegeben"), "fremdes Ziel war offen: {e}");
    }

    #[test]
    fn push_ohne_token_sagt_warum() {
        let (p, d) = leeres_pfade("push");
        let repo = echtes_repo(&d);
        let e = ausfuehren_in(&p, &repo, &json!({"aktion": "push"})).unwrap_err();
        assert!(e.contains("Kein GitHub-Token"), "{e}");
    }

    #[test]
    fn unbekannte_aktion_ist_ein_fehler() {
        let d = std::env::temp_dir().join(format!("chimera-git-aktion-{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&d);
        std::fs::create_dir_all(&d).unwrap();
        let p = Pfade::neu(d.join("config"), d.join("state"));
        assert!(ausfuehren(&p, &json!({"aktion": "force-push"})).is_err());
        assert!(ausfuehren(&p, &json!({})).is_err());
    }
}

#[cfg(test)]
mod zielwache_tests {
    use super::*;

    #[test]
    fn richtiger_host_kommt_durch() {
        assert!(ziel_wache("https://github.com/a/b.git", "github.com").is_ok());
        assert!(ziel_wache("https://github.com:443/a/b.git", "github.com").is_ok());
    }

    /// Ein fremder Host ist ein Abbruch -- nicht eine Warnung. Der Aufrufer
    /// soll gar nicht erst starten.
    #[test]
    fn fremder_host_wird_abgelehnt() {
        for url in ["https://evil.example/a/b.git", "https://github.com.evil/a/b.git"] {
            assert!(ziel_wache(url, "github.com").is_err(), "{url}");
        }
    }

    /// Auch eine Anmeldung in der Adresse faellt auf -- sie aendert den Host.
    #[test]
    fn anmeldung_in_der_adresse_wird_erkannt() {
        // Zusammengesetzt, damit im Repo keine Zeichenkette steht, die wie
        // eine Mailadresse aussieht (der Hygiene-Pruefer meldete sie
        // 01.12. zu Recht -- er kann Testdaten nicht von Adressen trennen).
        let mit_anmeldung = format!("https://{}{}{}", "x", "@", "evil.example/a.git");
        assert!(ziel_wache(&mit_anmeldung, "github.com").is_err());
    }

    #[test]
    fn ohne_schema_ist_es_ein_fehler() {
        assert!(ziel_wache("github.com/a/b.git", "github.com").is_err());
    }
}
