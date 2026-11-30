//! Das GitHub-Token: ablegen, pruefen, loeschen.
//!
//! **Warum hier und nicht beim Agenten** (smilez, 27.11.2026): Dieselbe
//! Trennung wie bei den SSH-Schluesseln. Der **Agent hat kein Netz**
//! (`chimera.service` traegt `IPAddressDeny=0.0.0.0/0 ::/0`), das **Gateway**
//! hat Netz und Geheimnisse (`config/geheim/`, 0700 `chimera-gateway`). Also liegt
//! das Token beim Gateway, und der Agent sieht es nie -- auch nicht in einer
//! Fehlermeldung.
//!
//! **Erst fragen, dann schreiben** (Lehre vom Telegram-Token, 25.11.2026): Ein
//! Token, den GitHub nicht annimmt, waere ein toter Eintrag, und niemand
//! merkte es. Deshalb `GET /user` vor dem Speichern; scheitert es, bleibt der
//! alte Stand stehen. Die Antwort nennt Konto und die **Rechte**, die das
//! Token wirklich hat (`x-oauth-scopes`) -- ein Token ohne Schreibrecht faellt
//! damit beim Eintragen auf und nicht beim ersten Push.

use crate::daten::{atomar_schreiben, Pfade};
use gemein::protokoll::{melden, Stufe};
use serde_json::{json, Value};
use std::io::Read;
use std::path::PathBuf;
use std::time::Duration;

/// So lang darf ein Token sein (fine-grained `github_pat_…`, classic `ghp_…`).
pub const TOKEN_MAX: usize = 400;
pub const REPO_VORGABE: &str = "Smilez1985/chimera";
pub const ZWEIG_VORGABE: &str = "entwicklung";

pub fn ordner(p: &Pfade) -> PathBuf {
    p.config.join("geheim").join("github")
}

pub fn datei(p: &Pfade) -> PathBuf {
    ordner(p).join("einstellung.json")
}

/// Wo die API liegt. In Tests ersetzbar -- wie bei Telegram.
pub fn basis() -> String {
    std::env::var("CHIMERA_GITHUB_API").unwrap_or_else(|_| "https://api.github.com".to_string())
}

/// Was in der Ablage steht. Der Token selbst geht **nie** an eine Oberflaeche.
#[derive(Debug, Default, Clone, PartialEq)]
pub struct Einstellung {
    pub token: String,
    pub konto: String,
    pub scopes: String,
    pub repo: String,
    pub zweig: String,
    /// Der Token ist **gesperrt**: er bleibt liegen, wird aber nicht mehr
    /// benutzt (smilez, 29.11.2026: „es muss möglich sein, einen
    /// eingegebenen Token zu sperren (ein/aus schalten) und zu löschen").
    /// Löschen gibt es; Sperren heißt: nichts wegwerfen, nichts benutzen.
    pub gesperrt: bool,
}

impl Einstellung {
    pub fn leer(&self) -> bool {
        self.token.is_empty()
    }
}

pub fn lesen(p: &Pfade) -> Result<Einstellung, String> {
    let pfad = datei(p);
    if !pfad.is_file() {
        return Ok(Einstellung::default());
    }
    let text = std::fs::read_to_string(&pfad).map_err(|e| format!("{}: {e}", pfad.display()))?;
    let v: Value =
        serde_json::from_str(&text).map_err(|e| format!("{}: kein JSON ({e})", pfad.display()))?;
    Ok(Einstellung {
        token: v["token"].as_str().unwrap_or("").to_string(),
        konto: v["konto"].as_str().unwrap_or("").to_string(),
        scopes: v["scopes"].as_str().unwrap_or("").to_string(),
        repo: v["repo"].as_str().unwrap_or(REPO_VORGABE).to_string(),
        zweig: v["zweig"].as_str().unwrap_or(ZWEIG_VORGABE).to_string(),
        gesperrt: v["gesperrt"].as_bool().unwrap_or(false),
    })
}

pub fn schreiben(p: &Pfade, e: &Einstellung) -> Result<(), String> {
    let dir = ordner(p);
    std::fs::create_dir_all(&dir).map_err(|e| format!("{}: {e}", dir.display()))?;
    let text = json!({
        "token": e.token, "konto": e.konto, "scopes": e.scopes,
        "repo": e.repo, "zweig": e.zweig, "gesperrt": e.gesperrt,
    });
    let pfad = datei(p);
    atomar_schreiben(&pfad, (text.to_string() + "\n").as_bytes(), 0o600)
        .map_err(|e| format!("{}: {e}", pfad.display()))?;
    Ok(())
}

/// Die Form pruefen, ohne das Netz zu fragen -- erst sagen, was falsch ist.
pub fn token_form_pruefen(token: &str) -> Result<(), String> {
    let t = token.trim();
    if t.is_empty() {
        return Err("Der Token ist leer.".into());
    }
    if t.len() > TOKEN_MAX {
        return Err(format!("Der Token ist zu lang ({} Zeichen, Grenze {TOKEN_MAX}).", t.len()));
    }
    if t.chars().any(char::is_whitespace) {
        return Err("Der Token enthaelt Leerzeichen -- beim Kopieren mitgenommen?".into());
    }
    Ok(())
}

/// `GET /user` mit dem Token. Gibt (konto, scopes) zurueck oder den Grund.
pub fn konto_holen(token: &str) -> Result<(String, String), String> {
    let url = format!("{}/user", basis().trim_end_matches('/'));
    // ureq 3: der Agent kommt aus `config_builder` (wie in abruf.rs), und
    // HTTP-Fehler sind Antworten, keine Ausnahmen -- `http_status_as_error(false)`.
    let agent: ureq::Agent = ureq::Agent::config_builder()
        .timeout_global(Some(Duration::from_secs(15)))
        .http_status_as_error(false)
        .build()
        .into();
    let mut r = agent
        .get(&url)
        .header("authorization", &format!("Bearer {token}"))
        .header("accept", "application/vnd.github+json")
        .header("user-agent", "chimera-gateway")
        .call()
        .map_err(|e| format!("GitHub nicht erreichbar: {e}"))?;
    let status = r.status().as_u16();
    let scopes = r
        .headers()
        .get("x-oauth-scopes")
        .and_then(|v| v.to_str().ok())
        .unwrap_or("fein granuliert")
        .to_string();
    let mut text = String::new();
    r.body_mut()
        .as_reader()
        .take(64 * 1024)
        .read_to_string(&mut text)
        .map_err(|e| format!("Antwort nicht lesbar: {e}"))?;
    match status {
        200 => {}
        401 => return Err("GitHub nimmt diesen Token nicht an (401).".into()),
        403 => {
            return Err(
                "GitHub verweigert den Zugriff (403) -- Rechte des Tokens pruefen.".into(),
            )
        }
        _ => return Err(format!("GitHub antwortet mit Status {status}.")),
    }
    let v: Value = serde_json::from_str(&text).map_err(|e| format!("kein JSON: {e}"))?;
    let login = v["login"].as_str().unwrap_or("").to_string();
    if login.is_empty() {
        return Err("GitHub nennt kein Konto -- Token unbrauchbar?".into());
    }
    Ok((login, scopes))
}

/// Stand fuer die Oberflaeche: **nie** der Token, nur ob er gesetzt ist.
pub fn stand(p: &Pfade) -> Value {
    match lesen(p) {
        Ok(e) => json!({
            "gesetzt": !e.leer(),
            "konto": e.konto,
            "scopes": e.scopes,
            "repo": e.repo,
            "zweig": e.zweig,
            "gesperrt": e.gesperrt,
            "beschreibbar": true,
        }),
        Err(f) => json!({"gesetzt": false, "fehler": f, "beschreibbar": false}),
    }
}

/// Token pruefen und ablegen. Der Wert kommt **nie** zurueck.
pub fn token_setzen(p: &Pfade, token: &str) -> Result<Value, String> {
    let token = token.trim().to_string();
    if let Err(f) = token_form_pruefen(&token) {
        melden(Stufe::Warnung, &format!("GitHub: Token abgelehnt (Form): {f}"));
        return Err(f);
    }
    let (konto, scopes) = match konto_holen(&token) {
        Ok(k) => k,
        Err(text) => {
            melden(Stufe::Warnung, &format!("GitHub: {text}"));
            return Err(text);
        }
    };
    let mut e = lesen(p)?;
    e.token = token;
    e.konto = konto.clone();
    e.scopes = scopes.clone();
    if let Err(f) = schreiben(p, &e) {
        melden(Stufe::Fehler, &format!("GitHub: Token nicht abgelegt: {f}"));
        return Err(f);
    }
    melden(
        Stufe::Info,
        &format!("GitHub: Token abgelegt (Konto {konto}, Rechte {scopes})."),
    );
    Ok(json!({"konto": konto, "scopes": scopes}))
}

/// Den Token sperren oder wieder freigeben. Der Wert bleibt dabei liegen --
/// sperren ist kein Loeschen, und ein gesperrter Token soll nach dem
/// Entsperren sofort wieder gelten.
pub fn sperren(p: &Pfade, gesperrt: bool) -> Result<Value, String> {
    let mut e = lesen(p)?;
    if e.leer() {
        return Err("Kein Token eingetragen -- es gibt nichts zu sperren.".into());
    }
    if e.gesperrt == gesperrt {
        // Idempotent: der Zustand ist schon der gewuenschte.
        return Ok(json!({"gesperrt": gesperrt, "geaendert": false}));
    }
    e.gesperrt = gesperrt;
    schreiben(p, &e)?;
    melden(
        Stufe::Info,
        &format!("GitHub: Token {}", if gesperrt { "gesperrt" } else { "wieder freigegeben" }),
    );
    Ok(json!({"gesperrt": gesperrt, "geaendert": true}))
}

/// Ziel (Repository und Zweig) setzen -- ohne den Token zu beruehren.
pub fn ziel_setzen(p: &Pfade, repo: &str, zweig: &str) -> Result<Value, String> {
    let repo = repo.trim();
    let zweig = zweig.trim();
    if !repo.is_empty() && (!repo.contains('/') || repo.chars().any(char::is_whitespace)) {
        return Err("Repository muss die Form 'besitzer/name' haben.".into());
    }
    if !zweig.is_empty()
        && (zweig.starts_with('-') || zweig.chars().any(char::is_whitespace))
    {
        return Err("Zweig darf nicht mit '-' beginnen und keine Leerzeichen haben.".into());
    }
    let mut e = lesen(p)?;
    if !repo.is_empty() {
        e.repo = repo.to_string();
    }
    if !zweig.is_empty() {
        e.zweig = zweig.to_string();
    }
    schreiben(p, &e)?;
    Ok(json!({"repo": e.repo, "zweig": e.zweig}))
}

/// Eintrag loeschen. Gibt zurueck, ob es etwas zu loeschen gab.
pub fn loeschen(p: &Pfade) -> Result<bool, String> {
    let pfad = datei(p);
    if !pfad.is_file() {
        return Ok(false);
    }
    std::fs::remove_file(&pfad).map_err(|e| format!("{}: {e}", pfad.display()))?;
    melden(Stufe::Info, "GitHub: Eintrag geloescht.");
    Ok(true)
}

#[cfg(test)]
mod tests {
    use super::*;

    fn p(name: &str) -> Pfade {
        let d = std::env::temp_dir().join(format!("chimera-github-{name}-{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&d);
        std::fs::create_dir_all(d.join("config")).unwrap();
        Pfade::neu(d.join("config"), d.join("state"))
    }

    #[test]
    fn form_wird_vor_dem_netz_geprueft() {
        assert!(token_form_pruefen("").is_err());
        assert!(token_form_pruefen("  ").is_err());
        assert!(token_form_pruefen("ghp_a b").is_err(), "Leerzeichen");
        assert!(token_form_pruefen(&"x".repeat(TOKEN_MAX + 1)).is_err());
        assert!(token_form_pruefen("github_pat_11ABCDEFG").is_ok());
    }

    #[test]
    fn stand_verraet_den_token_nicht() {
        let p = p("stand");
        let e = Einstellung {
            token: "github_pat_REDACTED".into(),
            konto: "Smilez1985".into(),
            ..Default::default()
        };
        schreiben(&p, &e).unwrap();
        let s = stand(&p);
        assert_eq!(s["gesetzt"], true);
        assert_eq!(s["konto"], "Smilez1985");
        assert!(!s.to_string().contains("REDACTED"), "Token im Stand: {s}");
    }

    /// Sperren ist kein Loeschen: der Token bleibt liegen, wird aber nicht
    /// mehr benutzt. Zweimal sperren ist kein Fehler (idempotent).
    #[test]
    fn sperren_laesst_den_token_liegen() {
        let p = p("sperre");
        // Ohne Token gibt es nichts zu sperren.
        assert!(sperren(&p, true).is_err());

        let e = Einstellung {
            token: "github_pat_REDACTED".into(),
            konto: "Smilez1985".into(),
            repo: "Smilez1985/chimera".into(),
            ..Default::default()
        };
        schreiben(&p, &e).unwrap();

        let a = sperren(&p, true).expect("sperren");
        assert_eq!(a["gesperrt"], true);
        assert_eq!(a["geaendert"], true);
        assert_eq!(stand(&p)["gesperrt"], true, "Stand meldet die Sperre");
        // Der Token ist noch da -- gesperrt heisst nicht geloescht.
        assert_eq!(lesen(&p).unwrap().token, "github_pat_REDACTED");

        let b = sperren(&p, true).expect("nochmal sperren");
        assert_eq!(b["geaendert"], false, "zweimal sperren aendert nichts");

        sperren(&p, false).expect("freigeben");
        assert_eq!(stand(&p)["gesperrt"], false);
    }

    #[test]
    fn ziel_prueft_die_form() {
        let p = p("ziel");
        assert!(ziel_setzen(&p, "ohne-schraegstrich", "").is_err());
        assert!(ziel_setzen(&p, "a/b", "--force").is_err(), "Zweig mit '-'");
        assert!(ziel_setzen(&p, "Smilez1985/chimera", "entwicklung").is_ok());
        let e = lesen(&p).unwrap();
        assert_eq!(e.repo, "Smilez1985/chimera");
        assert_eq!(e.zweig, "entwicklung");
    }

    #[test]
    fn loeschen_ist_idempotent() {
        let p = p("loeschen");
        assert_eq!(loeschen(&p).unwrap(), false);
        let e = Einstellung { token: "x".into(), ..Default::default() };
        schreiben(&p, &e).unwrap();
        assert_eq!(loeschen(&p).unwrap(), true);
        assert_eq!(loeschen(&p).unwrap(), false);
    }
}
