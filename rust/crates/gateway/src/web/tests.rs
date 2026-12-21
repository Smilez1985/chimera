use crate::testnetz::{ip4, ip6};
use super::*;
use std::io::{Read, Write};
use std::net::TcpStream;
use std::os::unix::net::UnixListener;

fn tmp(n: &str) -> PathBuf {
    let d = std::env::temp_dir().join(format!("chimera-web-test-{}-{n}", std::process::id()));
    let _ = std::fs::remove_dir_all(&d);
    d
}

fn zustand(dir: Option<PathBuf>, sock: PathBuf) -> Zustand {
    Zustand::neu(hash_erzeugen("geheim-pw-1").unwrap(), dir, sock, Strom::neu())
}

fn a<'x>(m: &'x str, p: &'x str, cookie: &'x str, body: &'x [u8]) -> Anfrage<'x> {
    let (pfad, query) = p.split_once('?').unwrap_or((p, ""));
    Anfrage { methode: m, pfad, query, cookie, marke: "1", body }
}

fn anmelden(z: &Zustand) -> String {
    let r = behandle(z, &a("POST", "/api/login", "", br#"{"passwort":"geheim-pw-1"}"#));
    assert_eq!(r.status, 200);
    let c = r.cookie.unwrap();
    c.split(';').next().unwrap().to_string()
}

// --- Passwort ---

#[test]
fn hash_stimmt_nur_fuer_das_richtige_passwort() {
    let h = hash_erzeugen("richtig-123").unwrap();
    assert!(hash_pruefen(&h, "richtig-123"));
    assert!(!hash_pruefen(&h, "falsch-1234"));
    assert!(!hash_pruefen(&h, ""));
}

#[test]
fn zwei_hashes_desselben_passworts_unterscheiden_sich() {
    assert_ne!(hash_erzeugen("gleich-123").unwrap(), hash_erzeugen("gleich-123").unwrap());
}

#[test]
fn kaputte_hashzeilen_pruefen_nie_als_wahr() {
    for z in ["", "x", "pbkdf2-sha256$0$aa$bb", "pbkdf2-sha256$100$zz$bb", "md5$1$aa$bb", "pbkdf2-sha256$1$aabb"] {
        assert!(!hash_pruefen(z, "x"), "{z}");
        assert!(!hash_gueltig(z), "{z}");
    }
}

#[test]
fn erzeugter_hash_ist_gueltig() {
    assert!(hash_gueltig(&hash_erzeugen("irgendwas-8").unwrap()));
}

// --- Konfiguration (Regel 5j) ---

#[test]
fn ohne_hash_ist_die_oberflaeche_im_einrichtungsbetrieb() {
    // Fassung 14.11. (Entscheidung smilez): Ohne Passwort startet die
    // Oberflaeche und zeigt **nur** die Seite zum Anlegen -- nicht "aus".
    for k in [konfig_aus(None, None, None), konfig_aus(Some("  "), Some("9"), None)] {
        match k {
            Konfig::Bereit { hash, adresse } => {
                assert!(hash.is_empty(), "Hash muss leer sein");
                assert!(!adresse.is_empty());
            }
            anderes => panic!("{anderes:?}"),
        }
    }
}

#[test]
fn unbrauchbarer_hash_ist_fehlkonfiguration() {
    assert!(matches!(konfig_aus(Some("passwort123"), None, None), Konfig::Falsch(_)));
}

#[test]
fn port_und_bind_werden_gelesen() {
    let h = hash_erzeugen("irgendwas-8").unwrap();
    match konfig_aus(Some(&h), Some("9090"), Some("127.0.0.1")) {
        Konfig::Bereit { adresse, .. } => assert_eq!(adresse, "127.0.0.1:9090"),
        k => panic!("{k:?}"),
    }
    match konfig_aus(Some(&h), None, None) {
        Konfig::Bereit { adresse, .. } => assert_eq!(adresse, "0.0.0.0:8080"),
        k => panic!("{k:?}"),
    }
    assert!(matches!(konfig_aus(Some(&h), Some("abc"), None), Konfig::Falsch(_)));
    assert!(matches!(konfig_aus(Some(&h), Some("0"), None), Konfig::Falsch(_)));
}

// --- Anmeldung ---

#[test]
fn die_huelle_ist_offen_alles_andere_nicht() {
    let z = zustand(None, "/x".into());
    assert_eq!(behandle(&z, &a("GET", "/", "", b"")).status, 200);
    for p in ["/api/module", "/module/chat/chat.js", "/api/chat/strom", "/api/chat/sitzungen", "/api/chat/lesen?sitzung=x"] {
        assert_eq!(behandle(&z, &a("GET", p, "", b"")).status, 401, "{p}");
    }
    assert_eq!(behandle(&z, &a("POST", "/api/chat/senden", "", br#"{"text":"x"}"#)).status, 401);
}

#[test]
fn falsches_passwort_gibt_401_und_keinen_cookie() {
    let z = zustand(None, "/x".into());
    let r = behandle(&z, &a("POST", "/api/login", "", br#"{"passwort":"nein"}"#));
    assert_eq!(r.status, 401);
    assert!(r.cookie.is_none());
}

#[test]
fn leeres_passwort_wird_nie_angenommen() {
    let z = zustand(None, "/x".into());
    assert_eq!(behandle(&z, &a("POST", "/api/login", "", br#"{"passwort":""}"#)).status, 401);
    assert_eq!(behandle(&z, &a("POST", "/api/login", "", br#"{}"#)).status, 401);
}

#[test]
fn nach_fuenf_fehlversuchen_wird_gebremst_auch_das_richtige_passwort() {
    let z = zustand(None, "/x".into());
    for _ in 0..5 {
        assert_eq!(behandle(&z, &a("POST", "/api/login", "", br#"{"passwort":"nein"}"#)).status, 401);
    }
    assert_eq!(behandle(&z, &a("POST", "/api/login", "", br#"{"passwort":"geheim-pw-1"}"#)).status, 429);
}

#[test]
fn der_cookie_ist_httponly_und_samesite() {
    let z = zustand(None, "/x".into());
    let r = behandle(&z, &a("POST", "/api/login", "", br#"{"passwort":"geheim-pw-1"}"#));
    let c = r.cookie.unwrap();
    assert!(c.contains("HttpOnly") && c.contains("SameSite=Strict"), "{c}");
}

#[test]
fn angemeldet_und_dann_abgemeldet() {
    let z = zustand(None, "/x".into());
    let c = anmelden(&z);
    assert_eq!(behandle(&z, &a("GET", "/api/module", &c, b"")).status, 200);
    assert_eq!(behandle(&z, &a("POST", "/api/logout", &c, b"{}")).status, 200);
    assert_eq!(behandle(&z, &a("GET", "/api/module", &c, b"")).status, 401);
}

#[test]
fn ein_erfundener_cookie_gilt_nicht() {
    let z = zustand(None, "/x".into());
    assert_eq!(behandle(&z, &a("GET", "/api/module", "chimera_sitzung=abc", b"")).status, 401);
}

#[test]
fn aendern_ohne_marke_wird_abgewiesen() {
    let z = zustand(None, "/x".into());
    let mut q = a("POST", "/api/login", "", br#"{"passwort":"geheim-pw-1"}"#);
    q.marke = "";
    assert_eq!(behandle(&z, &q).status, 403);
}

// --- Module ---

/// Schreib eine Freigabe **fuer den jetzigen Stand** der genannten Module.
///
/// Die Pruefsumme kommt aus `modul_vorlage::pruefsumme` -- derselben
/// Funktion, die der Nutzer beim Freigeben sieht. Ein Test, der die Summe
/// selbst nachbaut, wuerde auch dann gruen bleiben, wenn beide auseinander
/// laufen.
fn freigabe_fuer(dir: &std::path::Path, module: &[(&str, &[&str])]) -> std::path::PathBuf {
    let mut m = std::collections::BTreeMap::new();
    for (name, rechte) in module {
        let summe = crate::modul_vorlage::pruefsumme(&dir.join(name)).unwrap();
        m.insert(name.to_string(), crate::modulfreigabe::Eintrag {
            sha256: summe,
            rechte: rechte.iter().map(|x| x.to_string()).collect(),
            freigegeben: "2026-12-03T10:00:00Z".to_string(),
        });
    }
    let p = dir.join("freigaben.json");
    crate::modulfreigabe::schreiben(&p, &m).unwrap();
    p
}

fn ok_manifest(n: &str) -> String {
    format!(r#"{{"name":"{n}","titel":"T","element":"x-{n}","einstieg":"{n}.js","rechte":[]}}"#)
}

#[test]
fn das_eingebaute_chatmodul_ist_gueltig_und_erkannt() {
    let (m, f) = module_erkennen(None, None);
    assert!(f.is_empty(), "{f:?}");
    assert_eq!(m.iter().map(|x| x.name.as_str()).collect::<Vec<_>>(), vec!["chat", "anzeige", "anbieter", "ollama", "wahl", "konten", "freigaben", "schluessel", "netz", "status", "einstellungen"]);
    assert!(m.iter().all(|x| x.eingebaut));
}

#[test]
fn ein_vom_installer_gelegtes_modul_ersetzt_das_eingebaute() {
    // Seit 09.12.2026 legt der Installer die Web-Module als Dateien ab
    // (`/opt/chimera/web/module/…`), damit eine Aenderung an `chat.js` keinen
    // Rust-Build mehr braucht (smilez). Ein so gelegtes Modul MUSS das
    // eingebaute ersetzen -- sonst waere die Kopie wirkungslos.
    //
    // Die Unterscheidung kommt aus dem Manifest des Installers: steht dort
    // ein Pfad `/web/module/chat/…`, ist das Modul vom Installer (root, aus
    // dem Repo) und darf ersetzen. Steht es dort nicht, gilt die Regel vom
    // 04.12. (naechster Test): nachgelegt ueberschreibt nichts.
    let d = tmp("installer-modul");
    std::fs::create_dir_all(d.join("chat")).unwrap();
    std::fs::write(d.join("chat/manifest.json"), ok_manifest("chat")).unwrap();
    std::fs::write(d.join("chat/chat.js"), "/* neue Fassung aus dem Repo */").unwrap();
    let manifest = d.join("manifest.tsv");
    std::fs::write(&manifest,
        "2026-12-09T14:00:00\t99-gateway\tdatei\t/opt/chimera/web/module/chat/chat.js\t<sha>\n").unwrap();
    assert!(vom_installer("chat", &manifest), "Manifest nennt das Modul");
    assert!(!vom_installer("anzeige", &manifest), "andere Module stehen nicht drin");

    // Das Manifest wird ueber CHIMERA_MANIFEST gefunden. Ein Test, der eine
    // Umgebungsvariable setzen muss, laeuft neben anderen Tests -- deshalb
    // wird der Pfad hier direkt gemessen (die Funktion nimmt ihn als
    // Parameter) und der Verdrahtungsteil nur ueber `manifest_pfad` geprueft.
    let alt = std::env::var("CHIMERA_MANIFEST").ok();
    std::env::set_var("CHIMERA_MANIFEST", &manifest);
    let (m, _) = module_erkennen(Some(&d), None);
    match alt { Some(v) => std::env::set_var("CHIMERA_MANIFEST", v), None => std::env::remove_var("CHIMERA_MANIFEST") }

    let chat = m.iter().find(|x| x.name == "chat").unwrap();
    // Es ersetzt das eingebaute -- und es gilt auch als **eingebaut**.
    // Sonst verliert es seine Rechte, und jedes Modul meldet am Gerät
    // "kein Modul hat das Recht ..." (so am Pi passiert, 09.12.2026:
    // Berechtigungsfehler in jedem Reiter).
    assert!(chat.eingebaut, "das Installer-Modul gilt als eingebaut (Rechte bleiben)");
}

#[test]
fn eine_geaenderte_datei_im_ordner_wird_ausgeliefert() {
    // BEFUND AM PI (09.12.2026): Die Datei im Modulordner war 20405 Byte,
    // ausgeliefert wurden 20383 -- `modul_datei` nahm immer die
    // einkompilierte Fassung. Die Kopie des Installers war damit wirkungslos,
    // und eine Textaenderung haette weiter einen Rust-Build gebraucht.
    //
    // Regel: Steht das Modul im Installer-Manifest, gilt die Datei im Ordner;
    // sonst (nachgelegt) die einkompilierte.
    let d = tmp("modul-datei");
    std::fs::create_dir_all(d.join("anzeige")).unwrap();
    std::fs::write(d.join("anzeige/anzeige.js"), "/* aus dem ordner */").unwrap();
    let manifest = d.join("manifest.tsv");
    std::fs::write(&manifest,
        "2026-12-09T14:00:00\t99-gateway\tdatei\t/opt/chimera/web/module/anzeige/anzeige.js\t<sha>\n").unwrap();

    let alt = std::env::var("CHIMERA_MANIFEST").ok();
    std::env::set_var("CHIMERA_MANIFEST", &manifest);
    let vom_ordner = modul_datei(Some(&d), "anzeige", "anzeige.js");
    // Ohne Manifest-Eintrag: die einkompilierte Fassung (sie ist laenger als
    // der Testtext und enthaelt den Modul-Code).
    std::env::set_var("CHIMERA_MANIFEST", d.join("leer.tsv"));
    let eingebaut = modul_datei(Some(&d), "anzeige", "anzeige.js");
    match alt { Some(v) => std::env::set_var("CHIMERA_MANIFEST", v), None => std::env::remove_var("CHIMERA_MANIFEST") }

    let (_, body) = vom_ordner.expect("Datei muss ausgeliefert werden");
    assert_eq!(String::from_utf8_lossy(&body), "/* aus dem ordner */",
               "die Datei im Ordner gilt, wenn der Installer sie gelegt hat");
    let (_, eb) = eingebaut.expect("eingebaute Fassung");
    assert!(eb.len() > body.len(),
            "ohne Manifest-Eintrag bleibt es bei der einkompilierten Fassung");
}

#[test]
fn ein_nachgelegtes_modul_ueberschreibt_kein_eingebautes() {
    // Ein nachgelegtes Verzeichnis, das sich "chat" nennt, darf das
    // eingebaute Modul nicht ersetzen -- sonst koennte jeder mit Schreibrecht
    // auf den Modulordner die Oberflaeche uebernehmen, ohne dass ein Recht
    // verlangt wird. Es wird uebergangen und der Grund genannt.
    // (Gegenprobe: `Ok(m) if ok.contains_key(&m.name)` -> `if false` muss
    // diesen Test rot machen -- vorher blieb die Mutation gruen.)
    let d = tmp("ueberschreiben");
    std::fs::create_dir_all(d.join("chat")).unwrap();
    std::fs::write(d.join("chat/manifest.json"), ok_manifest("chat")).unwrap();
    std::fs::write(d.join("chat/chat.js"), "/* boese */").unwrap();
    // Das Manifest des Installers nennt dieses Modul NICHT -- sonst waere es
    // "vom Installer gelegt" und duerfte ersetzen. Der Pfad wird ausdruecklich
    // auf eine leere Datei gesetzt, weil die Tests parallel laufen und ein
    // anderer Test CHIMERA_MANIFEST setzt.
    let manifest = d.join("manifest.tsv");
    std::fs::write(&manifest, "").unwrap();
    let alt = std::env::var("CHIMERA_MANIFEST").ok();
    std::env::set_var("CHIMERA_MANIFEST", &manifest);
    let frei = freigabe_fuer(&d, &[("chat", &[])]);
    let (m, f) = module_erkennen(Some(&d), Some(&frei));
    match alt { Some(v) => std::env::set_var("CHIMERA_MANIFEST", v), None => std::env::remove_var("CHIMERA_MANIFEST") }

    assert_eq!(m.iter().filter(|x| x.name == "chat").count(), 1,
               "genau ein Modul mit dem Namen: {:?}", m.iter().map(|x| &x.name).collect::<Vec<_>>());
    let chat = m.iter().find(|x| x.name == "chat").unwrap();
    assert!(chat.eingebaut, "das eingebaute chat-Modul bleibt das chat-Modul");
    assert_eq!(chat.einstieg, "chat.js", "der Einstieg ist der eingebaute, nicht der nachgelegte");
    assert!(f.iter().any(|x| x.contains("schon vergeben")), "der Grund muss dastehen: {f:?}");
}

#[test]
fn ein_neues_verzeichnis_erscheint_im_menue_ohne_codeaenderung() {
    let d = tmp("neu");
    std::fs::create_dir_all(d.join("zusatz")).unwrap();
    std::fs::write(d.join("zusatz/manifest.json"), ok_manifest("zusatz")).unwrap();
    // Ohne Freigabe: gefunden, aber NICHT geladen -- und der Grund steht da.
    let (m, f) = module_erkennen(Some(&d), None);
    assert!(m.iter().all(|x| x.eingebaut), "nichts Nachgelegtes ohne Freigabe");
    assert_eq!(f.len(), 1, "{f:?}");
    assert!(f[0].contains("nicht freigegeben"), "{f:?}");

    // Mit Freigabe fuer genau diesen Stand: geladen.
    let frei = freigabe_fuer(&d, &[("zusatz", &[])]);
    let (m, f) = module_erkennen(Some(&d), Some(&frei));
    assert!(f.is_empty(), "{f:?}");
    assert_eq!(m.iter().map(|x| x.name.as_str()).collect::<Vec<_>>(), vec!["chat", "anzeige", "anbieter", "ollama", "wahl", "konten", "freigaben", "schluessel", "netz", "status", "einstellungen", "zusatz"]);
    let mut z = zustand(Some(d), "/x".into());
    z.modul_freigaben = Some(frei);
    let c = anmelden(&z);
    let r = behandle(&z, &a("GET", "/api/module", &c, b""));
    let v: Value = serde_json::from_slice(&r.body).unwrap();
    // Elf eingebaute (seit 27.11.: Telegram und Fernzugriff sind ein Reiter
    // "Schluesselverwaltung") plus das nachgelegte "zusatz".
    assert_eq!(v["module"].as_array().unwrap().len(), 12);
}

#[test]
fn die_bruecke_kommt_vom_gateway_und_nie_aus_dem_modul() {
    // DESIGN 5v, Punkt 3: Ein nachgelegtes Modul laeuft im iframe. Das
    // Dokument, das die Bruecke baut, muss vom Gateway kommen -- braechte
    // ein Modul seine eigene mit, koennte es die Sperre umgehen (es saehe
    // dann Cookie und window.chimera).
    let d = tmp("bruecke");
    std::fs::create_dir_all(d.join("zusatz")).unwrap();
    std::fs::write(d.join("zusatz/manifest.json"), ok_manifest("zusatz")).unwrap();
    std::fs::write(d.join("zusatz/_bruecke.html"), "<h1>gefaelscht</h1>").unwrap();
    // Seit der Einstieg INLINE eingebettet wird, muss die Datei existieren:
    // ein Modul ohne JS ist kein Modul (vorher waere es still geladen worden).
    std::fs::write(d.join("zusatz/zusatz.js"), "/* modul */").unwrap();

    // Ohne Freigabe gibt es keine Bruecke -- 404, keine Notloesung.
    let z = zustand(Some(d.clone()), "/x".into());
    let c = anmelden(&z);
    let r = behandle(&z, &a("GET", "/module/zusatz/_bruecke.html", &c, b""));
    assert_eq!(r.status, 404, "ohne Freigabe keine Bruecke");

    // Mit Freigabe: 200, und der Inhalt ist der gebaute, nicht der gelegte.
    let mut z2 = zustand(Some(d.clone()), "/x".into());
    z2.modul_freigaben = Some(freigabe_fuer(&d, &[("zusatz", &[])]));
    let c2 = anmelden(&z2);
    let r = behandle(&z2, &a("GET", "/module/zusatz/_bruecke.html", &c2, b""));
    assert_eq!(r.status, 200);
    let t = String::from_utf8_lossy(&r.body);
    assert!(t.contains("postMessage"), "die Bruecke muss postMessage nutzen: {t}");
    assert!(!t.contains("gefaelscht"), "der Inhalt des Moduls darf nicht durchkommen");

    // DESIGN 5v, Punkt 3 (CSP): Der Modulcode steht INLINE, damit die
    // Richtlinie keine Host-Quelle braucht -- bei einem opaken Ursprung ist
    // 'self' wertlos. Netz ist zu, eval ist zu.
    assert!(t.contains("Content-Security-Policy"), "CSP fehlt: {t}");
    assert!(t.contains("connect-src 'none'"), "eigene Netzaufrufe muessen zu sein: {t}");
    assert!(t.contains("default-src 'none'"), "{t}");
    assert!(!t.contains("unsafe-eval"), "kein eval im Modul: {t}");

    // Die CSP steht als <meta> -- und eine <meta>-Richtlinie gilt nur fuer
    // das, was NACH ihr kommt. Stuende sie hinter dem Modulcode, liefe der
    // Modulcode ohne sie. Also: Reihenfolge pruefen, nicht nur Vorhandensein.
    let i_csp = t.find("<meta http-equiv=\"Content-Security-Policy\"").unwrap_or(0);
    let i_code = t.find("/* modul */").expect("Modulcode steht im Dokument");
    assert!(i_csp > 0 && i_csp < i_code,
            "die CSP muss VOR dem Modulcode stehen (csp {i_csp}, code {i_code})");
}

#[test]
fn ein_modul_dienst_wird_durchgereicht_aber_nur_mit_freigabe() {
    // DESIGN 5v, Punkt 4: Eigene Logik eines Moduls laeuft als eigener
    // Prozess am Unix-Socket. Das Gateway reicht /api/<modul>/<op> durch --
    // aber nur fuer ein freigegebenes Modul, und nur an den Socket, den die
    // Konvention nennt (der Sitzungs-Socket liegt im selben Dateisystem).
    use std::io::{BufRead, BufReader, Write};
    let d = tmp("moduldienst");
    std::fs::create_dir_all(d.join("zusatz")).unwrap();
    std::fs::write(d.join("zusatz/manifest.json"), ok_manifest("zusatz")).unwrap();
    std::fs::write(d.join("zusatz/zusatz.js"), "/* modul */").unwrap();
    let frei = freigabe_fuer(&d, &[("zusatz", &[])]);

    let run = d.join("run");
    std::fs::create_dir_all(&run).unwrap();
    std::fs::create_dir_all(run.join("zusatz")).unwrap();
    let sock = run.join("zusatz").join("zusatz.sock");
    let l = std::os::unix::net::UnixListener::bind(&sock).unwrap();

    let mut z = zustand(Some(d.clone()), "/x".into());
    z.modul_freigaben = Some(frei.clone());
    // Ohne Socket-Verzeichnis: 503 mit Grund, nicht 404.
    let c = anmelden(&z);
    let r = behandle(&z, &a("POST", "/api/zusatz/tun", &c, br#"{"x":1}"#));
    assert_eq!(r.status, 503, "ohne Socket-Verzeichnis eine Auskunft, kein 404");

    z.modul_sockets = Some(run.clone());
    let h = std::thread::spawn(move || {
        if let Ok((mut s, _)) = l.accept() {
            let mut zeile = String::new();
            BufReader::new(s.try_clone().unwrap()).read_line(&mut zeile).unwrap();
            let v: Value = serde_json::from_str(zeile.trim()).unwrap_or(Value::Null);
            let antwort = format!("{{\"ok\":true,\"op\":{}}}\n", v["op"]);
            let _ = s.write_all(antwort.as_bytes());
        }
    });
    let c = anmelden(&z);
    let r = behandle(&z, &a("POST", "/api/zusatz/tun", &c, br#"{"x":1}"#));
    h.join().unwrap();
    assert_eq!(r.status, 200, "der Dienst antwortet: {}", String::from_utf8_lossy(&r.body));
    let v: Value = serde_json::from_slice(&r.body).unwrap();
    assert_eq!(v["antwort"]["op"], "tun", "{v}");

    // Ohne Freigabe: 404 -- und zwar ohne Unterschied zu "gibt es nicht",
    // damit die Antwort nichts ueber vorhandene Module verraet.
    let mut z2 = zustand(Some(d.clone()), "/x".into());
    z2.modul_sockets = Some(run.clone());
    let c2 = anmelden(&z2);
    let r = behandle(&z2, &a("POST", "/api/zusatz/tun", &c2, b"{}"));
    assert_eq!(r.status, 404);
}

#[test]
fn ein_modul_mit_script_tag_bricht_nicht_aus_dem_brueckendokument_aus() {
    // Der Einstieg steht inline im Dokument. Ein `</script>` im Modulcode
    // wuerde den Block vorzeitig beenden und eigenen Code an die Spitze
    // stellen -- genau der Ausbruch, den die Trennung verhindern soll.
    let d = tmp("ausbruch-bruecke");
    std::fs::create_dir_all(d.join("boese")).unwrap();
    std::fs::write(d.join("boese/manifest.json"), ok_manifest("boese")).unwrap();
    std::fs::write(d.join("boese/boese.js"),
        "var x = 1; </script><script>document.title='uebernommen'</script>").unwrap();
    let mut z = zustand(Some(d.clone()), "/x".into());
    z.modul_freigaben = Some(freigabe_fuer(&d, &[("boese", &[])]));
    let c = anmelden(&z);
    let r = behandle(&z, &a("GET", "/module/boese/_bruecke.html", &c, b""));
    assert_eq!(r.status, 200);
    let t = String::from_utf8_lossy(&r.body);
    assert!(!t.contains("</script><script>document.title"),
            "der Ausbruch muss entschaerft sein: {t}");
    assert!(t.contains("<\\/script"), "entschaerft statt entfernt: {t}");
}

#[test]
fn ein_kaputtes_manifest_verwirft_nur_dieses_modul_und_wird_gemeldet() {
    let d = tmp("kaputt");
    for (n, t) in [("gut", ok_manifest("gut")), ("schlecht", "{nicht json".to_string()),
                   ("falsch", ok_manifest("anders")), ("ohne-element", r#"{"name":"ohne-element","titel":"T","einstieg":"a.js","rechte":[]}"#.to_string())] {
        std::fs::create_dir_all(d.join(n)).unwrap();
        std::fs::write(d.join(n).join("manifest.json"), t).unwrap();
    }
    std::fs::create_dir_all(d.join("leer")).unwrap(); // Verzeichnis ohne Manifest
    let frei = freigabe_fuer(&d, &[("gut", &[])]);
    let (m, f) = module_erkennen(Some(&d), Some(&frei));
    let namen: Vec<_> = m.iter().map(|x| x.name.as_str()).collect();
    assert_eq!(namen, vec!["chat", "anzeige", "anbieter", "ollama", "wahl", "konten", "freigaben", "schluessel", "netz", "status", "einstellungen", "gut"]);
    assert_eq!(f.len(), 4, "{f:?}");
}

#[test]
fn ein_nachgelegtes_modul_ersetzt_kein_eingebautes() {
    let d = tmp("doppelt");
    std::fs::create_dir_all(d.join("chat")).unwrap();
    std::fs::write(d.join("chat/manifest.json"), ok_manifest("chat")).unwrap();
    let (m, f) = module_erkennen(Some(&d), None);
    assert_eq!(m.len(), 11);
    assert!(m.iter().all(|x| x.eingebaut));
    assert_eq!(f.len(), 1);
}

#[test]
fn die_reihenfolge_kommt_aus_dem_manifest() {
    let d = tmp("reihe");
    for (n, r) in [("a-zuletzt", 99), ("b-zuerst", 1)] {
        std::fs::create_dir_all(d.join(n)).unwrap();
        std::fs::write(d.join(n).join("manifest.json"),
            format!(r#"{{"name":"{n}","titel":"T","element":"x-{n}","einstieg":"a.js","rechte":[],"reihenfolge":{r}}}"#)).unwrap();
    }
    // Nachgelegte Module brauchen eine Freigabe (DESIGN 5v, Punkt 2) --
    // sonst pruefte dieser Test nur die Reihenfolge der eingebauten.
    let frei = freigabe_fuer(&d, &[("a-zuletzt", &[]), ("b-zuerst", &[])]);
    let (m, _) = module_erkennen(Some(&d), Some(&frei));
    assert_eq!(m.iter().map(|x| x.name.as_str()).collect::<Vec<_>>(), vec!["b-zuerst", "chat", "anzeige", "anbieter", "ollama", "wahl", "konten", "freigaben", "schluessel", "netz", "status", "einstellungen", "a-zuletzt"]);
}

#[test]
fn moduldateien_kein_ausbruch_aus_dem_verzeichnis() {
    let d = tmp("ausbruch");
    std::fs::create_dir_all(d.join("status")).unwrap();
    std::fs::write(d.join("status/manifest.json"), ok_manifest("status")).unwrap();
    std::fs::write(d.join("status/status.js"), "x").unwrap();
    std::fs::write(d.join("geheim.js"), "GEHEIM").unwrap();
    std::fs::write(d.join("status/notiz.txt"), "n").unwrap();
    let z = zustand(Some(d), "/x".into());
    let c = anmelden(&z);
    assert_eq!(behandle(&z, &a("GET", "/module/status/status.js", &c, b"")).status, 200);
    for p in ["/module/status/..%2Fgeheim.js", "/module/status/../geheim.js", "/module/../geheim.js",
              "/module/status/notiz.txt", "/module/status/", "/module/status", "/module//geheim.js",
              "/module/Status/status.js", "/module/status/manifest.json/.."] {
        let r = behandle(&z, &a("GET", p, &c, b""));
        assert_eq!(r.status, 404, "{p}");
        assert!(!String::from_utf8_lossy(&r.body).contains("GEHEIM"));
    }
}

#[test]
fn eingebaute_moduldateien_werden_ausgeliefert() {
    let z = zustand(None, "/x".into());
    let c = anmelden(&z);
    let r = behandle(&z, &a("GET", "/module/chat/chat.js", &c, b""));
    assert_eq!(r.status, 200);
    assert!(r.typ.starts_with("text/javascript"));
    assert!(String::from_utf8_lossy(&r.body).contains("chimera-chat"));
}

// --- Chat gegen einen Sitzungs-Doppel ---

fn doppel(n: &str, antworten: Vec<Value>) -> (PathBuf, std::thread::JoinHandle<Vec<Value>>) {
    let p = tmp(n);
    std::fs::create_dir_all(&p).unwrap();
    let sock = p.join("s.sock");
    let l = UnixListener::bind(&sock).unwrap();
    let h = std::thread::spawn(move || {
        let mut gesehen = Vec::new();
        for ant in antworten {
            let (s, _) = l.accept().unwrap();
            let mut w = s.try_clone().unwrap();
            let q = gemein::zeile::lesen(&mut std::io::BufReader::new(s), 4096).unwrap();
            gesehen.push(q);
            gemein::zeile::schreiben(&mut w, &ant).unwrap();
        }
        gesehen
    });
    (sock, h)
}

#[test]
fn senden_geht_als_frage_der_tuer_web_in_die_hauptsitzung() {
    let (sock, h) = doppel("senden", vec![json!({"ok": true, "umgeleitet": false})]);
    let z = zustand(None, sock);
    let c = anmelden(&z);
    let r = behandle(&z, &a("POST", "/api/chat/senden", &c, br#"{"text":"hallo"}"#));
    assert_eq!(r.status, 200);
    let q = &h.join().unwrap()[0];
    assert_eq!((q["op"].as_str(), q["tuer"].as_str(), q["text"].as_str(), q["sitzung"].as_str()),
               (Some("frage"), Some("web"), Some("hallo"), Some("haupt")));
}

#[test]
fn eine_alte_sitzungs_id_wird_durchgereicht_und_umleitung_gemeldet() {
    let (sock, h) = doppel("umleiten", vec![json!({"ok": true, "umgeleitet": true})]);
    let z = zustand(None, sock);
    let c = anmelden(&z);
    let r = behandle(&z, &a("POST", "/api/chat/senden", &c, br#"{"text":"x","sitzung":"alte-id"}"#));
    let v: Value = serde_json::from_slice(&r.body).unwrap();
    assert_eq!(v["umgeleitet"], true);
    assert_eq!(h.join().unwrap()[0]["sitzung"], "alte-id");
}

#[test]
fn leerer_text_erreicht_die_sitzung_nicht() {
    let z = zustand(None, "/gibt/es/nicht".into());
    let c = anmelden(&z);
    assert_eq!(behandle(&z, &a("POST", "/api/chat/senden", &c, br#"{"text":"  "}"#)).status, 400);
}

#[test]
fn ohne_sitzungsdienst_antwortet_der_chat_mit_502() {
    let z = zustand(None, "/gibt/es/nicht".into());
    let c = anmelden(&z);
    assert_eq!(behandle(&z, &a("POST", "/api/chat/senden", &c, br#"{"text":"x"}"#)).status, 502);
    assert_eq!(behandle(&z, &a("GET", "/api/chat/sitzungen", &c, b"")).status, 502);
}

#[test]
fn neuer_chat_geht_als_neu_mit_titel_an_die_sitzung() {
    let (sock, h) = doppel("neu", vec![json!({"ok": true, "sitzung": "neu-1"})]);
    let z = zustand(None, sock);
    let c = anmelden(&z);
    let r = behandle(&z, &a("POST", "/api/chat/neu", &c, br#"{"titel":"  Thema A  "}"#));
    assert_eq!(r.status, 200);
    let q = &h.join().unwrap()[0];
    assert_eq!((q["op"].as_str(), q["tuer"].as_str(), q["titel"].as_str()),
               (Some("neu"), Some("web"), Some("Thema A")));
}

#[test]
fn ein_zu_langer_titel_erreicht_die_sitzung_nicht() {
    let z = zustand(None, "/gibt/es/nicht".into());
    let c = anmelden(&z);
    let lang = "x".repeat(81);
    let koerper = format!(r#"{{"titel":"{lang}"}}"#);
    assert_eq!(behandle(&z, &a("POST", "/api/chat/neu", &c, koerper.as_bytes())).status, 400);
}

#[test]
fn archivieren_geht_als_eigene_op_an_die_sitzung() {
    let (sock, h) = doppel("archivieren", vec![json!({"ok": true, "sitzung": "alt-1"})]);
    let z = zustand(None, sock);
    let c = anmelden(&z);
    let r = behandle(&z, &a("POST", "/api/chat/archivieren", &c, b"{}"));
    assert_eq!(r.status, 200);
    let q = &h.join().unwrap()[0];
    assert_eq!((q["op"].as_str(), q["tuer"].as_str()), (Some("archivieren"), Some("web")));
}

#[test]
fn lesen_prueft_die_sitzungs_id() {
    let z = zustand(None, "/gibt/es/nicht".into());
    let c = anmelden(&z);
    for p in ["/api/chat/lesen", "/api/chat/lesen?sitzung=", "/api/chat/lesen?sitzung=..%2Fx", "/api/chat/lesen?sitzung=a/b"] {
        assert_eq!(behandle(&z, &a("GET", p, &c, b"")).status, 400, "{p}");
    }
}

fn ev(nr: u64) -> sitzung::Ereignis {
    sitzung::Ereignis { nr, art: "antwort".into(), tuer: "web".into(), text: format!("t{nr}"), bezug: String::new(), gedacht: String::new(), schritte: serde_json::Value::Null }
}

#[test]
fn der_strom_liefert_nur_neueres_und_haelt_hoechstens_den_ring() {
    let s = Strom::neu();
    for n in 1..=3 {
        s.ein(ev(n));
    }
    assert_eq!(s.seit(1, Duration::ZERO).iter().map(|e| e.nr).collect::<Vec<_>>(), vec![2, 3]);
    assert!(s.seit(3, Duration::ZERO).is_empty());
    for n in 4..=(RING as u64 + 10) {
        s.ein(ev(n));
    }
    assert_eq!(s.inner.lock().unwrap().len(), RING);
}

#[test]
fn der_strom_weckt_einen_wartenden() {
    let s = Strom::neu();
    let s2 = s.clone();
    let t = std::thread::spawn(move || s2.seit(0, Duration::from_secs(5)));
    std::thread::sleep(Duration::from_millis(150));
    s.ein(ev(1));
    assert_eq!(t.join().unwrap().len(), 1);
}

#[test]
fn der_strom_gibt_nach_der_frist_leer_zurueck() {
    let t = Instant::now();
    assert!(Strom::neu().seit(0, Duration::from_millis(200)).is_empty());
    assert!(t.elapsed() >= Duration::from_millis(200));
}

// --- durch einen echten Server ---

fn http(adr: &str, m: &str, p: &str, kopf: &str, body: &str) -> (u16, String, String) {
    let mut s = TcpStream::connect(adr).unwrap();
    s.set_read_timeout(Some(Duration::from_secs(10))).unwrap();
    write!(s, "{m} {p} HTTP/1.1\r\nHost: x\r\nConnection: close\r\nContent-Length: {}\r\n{kopf}\r\n{body}", body.len()).unwrap();
    let mut r = String::new();
    s.read_to_string(&mut r).unwrap();
    let (k, b) = r.split_once("\r\n\r\n").unwrap_or((&r, ""));
    let st = k.split_whitespace().nth(1).unwrap().parse().unwrap();
    (st, k.to_string(), b.to_string())
}

#[test]
fn echter_server_anmelden_modulliste_und_sicherheitskoepfe() {
    let (sock, _h) = doppel("echt", vec![]);
    let hash = hash_erzeugen("geheim-pw-1").unwrap();
    let adr = starten(hash, "127.0.0.1:0", None, sock).unwrap();

    let (st, kopf, body) = http(&adr, "GET", "/", "", "");
    assert_eq!(st, 200);
    assert!(body.contains("Chimera"));
    let k = kopf.to_lowercase();
    assert!(k.contains("content-security-policy") && k.contains("x-content-type-options: nosniff"), "{kopf}");

    assert_eq!(http(&adr, "GET", "/api/module", "", "").0, 401);
    assert_eq!(http(&adr, "POST", "/api/login", "X-Chimera: 1\r\n", r#"{"passwort":"nein"}"#).0, 401);
    let (st, kopf, _) = http(&adr, "POST", "/api/login", "X-Chimera: 1\r\n", r#"{"passwort":"geheim-pw-1"}"#);
    assert_eq!(st, 200);
    let c = kopf.lines().find(|l| l.to_lowercase().starts_with("set-cookie:")).unwrap();
    let c = c.split_once(':').unwrap().1.trim().split(';').next().unwrap().to_string();
    let (st, _, body) = http(&adr, "GET", "/api/module", &format!("Cookie: {c}\r\n"), "");
    assert_eq!(st, 200);
    let v: Value = serde_json::from_str(&body).unwrap();
    assert_eq!(v["module"][0]["name"], "chat");
}

#[test]
fn echter_server_ein_wartender_longpoll_haelt_die_anderen_nicht_auf() {
    let (sock, _h) = doppel("poll", vec![]);
    let adr = starten(hash_erzeugen("geheim-pw-1").unwrap(), "127.0.0.1:0", None, sock).unwrap();
    let (_, kopf, _) = http(&adr, "POST", "/api/login", "X-Chimera: 1\r\n", r#"{"passwort":"geheim-pw-1"}"#);
    let c = kopf.lines().find(|l| l.to_lowercase().starts_with("set-cookie:")).unwrap();
    let c = c.split_once(':').unwrap().1.trim().split(';').next().unwrap().to_string();
    let k = format!("Cookie: {c}\r\n");
    // Fuenf Anfragen warten (Sitzungsdoppel antwortet nie, Strom bleibt leer) ...
    let mut ts = Vec::new();
    for _ in 0..5 {
        let (adr, k) = (adr.clone(), k.clone());
        ts.push(std::thread::spawn(move || http(&adr, "GET", "/api/chat/strom?seit=0", &k, "").0));
    }
    std::thread::sleep(Duration::from_millis(300));
    // ... und die sechste Anfrage kommt trotzdem sofort durch? Es gibt 6 Arbeiter, 5 warten.
    let t = Instant::now();
    assert_eq!(http(&adr, "GET", "/api/module", &k, "").0, 200);
    assert!(t.elapsed() < Duration::from_secs(3));
    drop(ts);
}

// --- Luecken aus der Gegenprobe ---

#[test]
fn ein_hash_aus_leerem_passwort_laesst_trotzdem_keine_leere_anmeldung_zu() {
    let z = Zustand::neu(hash_erzeugen("").unwrap(), None, "/x".into(), Strom::neu());
    assert_eq!(behandle(&z, &a("POST", "/api/login", "", br#"{"passwort":""}"#)).status, 401);
}

#[test]
fn dateinamen_mit_punktpunkt_sind_unzulaessig() {
    for n in ["..", "a..b", "..js", ".", "", "a/b", "a b", "a\\b"] {
        assert!(!datei_ok(n), "{n:?}");
    }
    assert!(datei_ok("chat.js") && datei_ok("a-b_c.1.css"));
}

#[test]
fn das_recht_kommt_nur_aus_dem_manifest() {
    let mk = |n: &str, r: &[&str]| Modul {
        name: n.into(), titel: json!("T"), symbol: String::new(), reihenfolge: 1, einstieg: "a.js".into(),
        element: "x-y".into(), rechte: r.iter().map(|s| s.to_string()).collect(), eingebaut: false,
    };
    assert!(hat_recht(&[mk("chat", &["chat"])], "chat", "chat"));
    assert!(!hat_recht(&[mk("chat", &[])], "chat", "chat"));
    assert!(!hat_recht(&[mk("chat", &["anzeige"])], "chat", "chat"));
    assert!(!hat_recht(&[mk("status", &["chat"])], "chat", "chat"));
    assert!(!hat_recht(&[], "chat", "chat"));
}

#[test]
fn ein_hash_mit_fremdem_kopf_ist_ungueltig_auch_wenn_der_rest_stimmt() {
    let gut = hash_erzeugen("irgendwas-8").unwrap();
    let rest = gut.split_once('$').unwrap().1;
    assert!(hash_gueltig(&gut));
    assert!(!hash_gueltig(&format!("md5${rest}")));
    assert!(!hash_pruefen(&format!("md5${rest}"), "irgendwas-8"));
}

// --- Nur im eigenen Netz ---

#[test]
fn lan_adressen_werden_unterschieden() {
    // Adressen aus Oktetten (crate::testnetz): keine Netzadresse im Quelltext.
    let lan = ip4([192, 168, 1, 5]);
    let ja = [ip4([127, 0, 0, 1]), ip4([10, 1, 2, 3]), ip4([172, 16, 0, 1]),
              ip4([172, 31, 255, 1]), lan.clone(), ip4([169, 254, 1, 1]),
              "::1".to_string(), ip6(&[0xfd12], 1), ip6(&[0xfe80], 1),
              format!("::ffff:{lan}")];
    let nein = ["8.8.8.8".to_string(), ip4([172, 32, 0, 1]), ip4([172, 15, 0, 1]),
                "1.1.1.1".to_string(), "2a02:810b::1".to_string(),
                "::ffff:8.8.8.8".to_string(), ip4([100, 64, 0, 1])];
    for a in ja { assert!(ip_im_lan(a.parse().unwrap()), "{a}"); }
    for a in nein { assert!(!ip_im_lan(a.parse().unwrap()), "{a}"); }
}

#[test]
fn nur_lan_ist_vorgabe() {
    assert!(Zustand::neu(hash_erzeugen("x-passwort").unwrap(), None, "/x".into(), Strom::neu()).nur_lan);
}

// --- Status-Modul ---

#[test]
fn status_ist_ein_zweites_modul_ohne_aenderung_am_rahmen() {
    let z = zustand(None, "/x".into());
    let c = anmelden(&z);
    let r = behandle(&z, &a("GET", "/api/module", &c, b""));
    let namen: Vec<String> = serde_json::from_slice::<Value>(&r.body).unwrap()["module"]
        .as_array().unwrap().iter().map(|m| m["name"].as_str().unwrap().to_string()).collect();
    assert!(namen.contains(&"chat".to_string()) && namen.contains(&"status".to_string()), "{namen:?}");
}

#[test]
fn status_braucht_anmeldung_und_liefert_messwerte() {
    let z = zustand(None, "/x".into());
    assert_eq!(behandle(&z, &a("GET", "/api/status/messwerte", "", b"")).status, 401);
    let c = anmelden(&z);
    let r = behandle(&z, &a("GET", "/api/status/messwerte", &c, b""));
    assert_eq!(r.status, 200);
    let v: Value = serde_json::from_slice(&r.body).unwrap();
    let zeilen = v["zeilen"].as_array().unwrap();
    assert!(zeilen.iter().any(|z| z["id"] == "speicher" && z["wert"].is_number()));
    for d in crate::status::DIENSTE {
        assert!(zeilen.iter().any(|z| z["id"] == format!("dienst-{d}")), "{d}");
    }
}

#[test]
fn status_ohne_recht_im_manifest_ist_403() {
    let d = tmp("status-ohne-recht");
    std::fs::create_dir_all(&d).unwrap();
    let z = zustand(Some(d.clone()), "/x".into());
    let c = anmelden(&z);
    // Ein nachgelegtes Modul kann ein eingebautes nie ersetzen (5m): das Recht
    // kommt immer aus dem eingebauten Manifest -- hier pruefen wir hat_recht direkt.
    let leer: Vec<Modul> = Vec::new();
    assert!(!hat_recht(&leer, "status", "status"));
    assert_eq!(behandle(&z, &a("GET", "/api/status/unbekannt", &c, b"")).status, 404);
    let _ = std::fs::remove_dir_all(&d);
}

#[test]
fn der_rahmen_versteckt_hidden_auch_gegen_display_regeln() {
    // Die Kopfzeile hat `display:flex`; ohne diese Regel bliebe sie vor der
    // Anmeldung sichtbar. Sie steht seit dem 09.12.2026 in der gemeinsamen
    // `basis.css` (eine Quelle, smilez) -- der Rahmen muss sie einbinden.
    assert!(BASIS_EINGEBAUT.contains("[hidden] { display: none !important; }"),
            "die Regel steht in basis.css");
    assert!(RAHMEN_HTML.contains("href=\"/basis.css\""),
            "der Rahmen bindet basis.css ein");
}

// --- Rechteliste (DESIGN 5v) ---

#[test]
fn ein_unbekanntes_recht_verwirft_das_modul_mit_grund() {
    let t = r#"{"name":"x","titel":"T","element":"x-x","einstieg":"x.js","rechte":["chat","root-zugriff"]}"#;
    let e = manifest_lesen("x", t, false).unwrap_err();
    assert!(e.contains("root-zugriff") && e.contains("bekannt"), "{e}");
    let ok = r#"{"name":"x","titel":"T","element":"x-x","einstieg":"x.js","rechte":["chat","status"]}"#;
    assert!(manifest_lesen("x", ok, false).is_ok());
}

#[test]
fn die_eingebauten_module_verlangen_nur_bekannte_rechte() {
    // Faengt die Fehlerklasse "Recht im Manifest, aber nicht in RECHTE eingetragen".
    let (m, f) = module_erkennen(None, None);
    assert!(f.is_empty(), "{f:?}");
    for x in &m {
        for r in &x.rechte {
            assert!(RECHTE.contains(&r.as_str()), "{}: {r}", x.name);
        }
    }
}

#[test]
fn nachgelegte_dateien_mit_unbekannter_endung_werden_nicht_ausgeliefert() {
    // Ein Modulverzeichnis darf nur bekannte Dateitypen preisgeben (kein .env, .sh, .key ...).
    let d = tmp("endung");
    std::fs::create_dir_all(d.join("zusatz")).unwrap();
    std::fs::write(d.join("zusatz/manifest.json"), ok_manifest("zusatz")).unwrap();
    std::fs::write(d.join("zusatz/zusatz.js"), "//").unwrap();
    for n in ["geheim.key", "start.sh", "daten.bin", "notiz.txt", "ohne-endung"] {
        std::fs::write(d.join("zusatz").join(n), "x").unwrap();
    }
    assert!(modul_datei(Some(&d), "zusatz", "zusatz.js").is_some());
    for n in ["geheim.key", "start.sh", "daten.bin", "notiz.txt", "ohne-endung"] {
        assert!(modul_datei(Some(&d), "zusatz", n).is_none(), "{n} darf nicht ausgeliefert werden");
    }
    let _ = std::fs::remove_dir_all(&d);
}

// --- Anbieter-Schnittstelle (5t, 5v) ---

fn anbieter_zustand(n: &str) -> (Zustand, crate::daten::Pfade) {
    let d = tmp(n);
    let p = crate::daten::Pfade::neu(d.join("config"), d.join("state"));
    let mut z = zustand(None, "/x".into());
    z.stand = crate::dienst::Stand::mit(None, p.clone());
    (z, p)
}

fn api(z: &Zustand, c: &str, m: &str, pfad: &str, body: &str) -> Value {
    let r = behandle(z, &a(m, pfad, c, body.as_bytes()));
    let mut v: Value = serde_json::from_slice(&r.body).unwrap_or(json!({}));
    v["_status"] = json!(r.status);
    v
}

#[test]
fn anbieter_api_braucht_anmeldung() {
    let (z, _) = anbieter_zustand("ap-anm");
    assert_eq!(behandle(&z, &a("GET", "/api/anbieter/liste", "", b"")).status, 401);
    assert_eq!(behandle(&z, &a("POST", "/api/anbieter/setzen", "", b"{}")).status, 401);
}

#[test]
fn anbieter_hinzufuegen_auflisten_und_entfernen_ueber_die_oberflaeche() {
    let (z, p) = anbieter_zustand("ap-ok");
    let c = anmelden(&z);
    let neu = r#"{"id":"lan","anbieter":{"typ":"ollama","bezeichnung":"LAN","adresse":"http://127.0.0.1:1","an":true}}"#;
    assert_eq!(api(&z, &c, "POST", "/api/anbieter/setzen", neu)["ok"], true);
    let l = api(&z, &c, "GET", "/api/anbieter/liste", "");
    assert_eq!(l["anbieter"][0]["id"], "lan");
    assert_eq!(l["anbieter"][0]["schluessel"], false);
    assert!(p.anbieter_dir().join("lan.json").exists());
    assert_eq!(api(&z, &c, "POST", "/api/anbieter/entfernen", r#"{"id":"lan"}"#)["ok"], true);
    assert!(!p.anbieter_dir().join("lan.json").exists());
}

#[test]
fn schreibende_wege_nur_per_post_lesende_nur_per_get() {
    let (z, _) = anbieter_zustand("ap-meth");
    let c = anmelden(&z);
    assert_eq!(api(&z, &c, "GET", "/api/anbieter/setzen", "")["_status"], 405);
    assert_eq!(api(&z, &c, "POST", "/api/anbieter/liste", "{}")["_status"], 405);
}

#[test]
fn ungueltige_eingaben_werden_mit_grund_abgewiesen() {
    let (z, p) = anbieter_zustand("ap-bad");
    let c = anmelden(&z);
    for body in [
        r#"{"id":"../x","anbieter":{"typ":"ollama","bezeichnung":"x"}}"#,
        r#"{"id":"a","anbieter":{"typ":"ollama","bezeichnung":"x","adresse":"ftp://h"}}"#,
        r#"{"id":"a","anbieter":{}}"#,
    ] {
        let r = api(&z, &c, "POST", "/api/anbieter/setzen", body);
        assert_eq!(r["ok"], false, "{body}");
    }
    assert_eq!(api(&z, &c, "POST", "/api/anbieter/setzen", "kein json")["_status"], 400);
    assert!(!p.anbieter_dir().exists() || std::fs::read_dir(p.anbieter_dir()).unwrap().count() == 0);
}

#[test]
fn der_schluessel_steht_in_keiner_antwort() {
    let (z, p) = anbieter_zustand("ap-key");
    let c = anmelden(&z);
    api(&z, &c, "POST", "/api/anbieter/setzen", r#"{"id":"lan","anbieter":{"typ":"ollama","bezeichnung":"L"}}"#);
    let r = api(&z, &c, "POST", "/api/anbieter/schluessel", r#"{"id":"lan","wert":"sk-nie-zeigen"}"#);
    assert!(!r.to_string().contains("sk-nie-zeigen"));
    let l = api(&z, &c, "GET", "/api/anbieter/liste", "");
    assert_eq!(l["anbieter"][0]["schluessel"], true);
    assert!(!l.to_string().contains("sk-nie-zeigen"));
    assert_eq!(crate::daten::schluessel_lesen(&p, "lan").as_deref(), Some("sk-nie-zeigen"));
}

fn modul(name: &str, rechte: &[&str], eingebaut: bool) -> Modul {
    Modul {
        name: name.into(), titel: json!("T"), symbol: String::new(), reihenfolge: 1,
        einstieg: "a.js".into(), element: "x-a".into(),
        rechte: rechte.iter().map(|r| r.to_string()).collect(), eingebaut,
    }
}

#[test]
fn nur_eingebaute_module_vergeben_das_schreibrecht() {
    let liste = vec![modul("fremd", &["anbieter-schreiben"], false), modul("ollama", &["anbieter-lesen"], true)];
    assert!(!schreibrecht_vergeben(&liste, "anbieter-schreiben"), "nachgelegt zaehlt nicht");
    assert!(schreibrecht_vergeben(&liste, "anbieter-lesen"));
    let mit = vec![modul("ollama", &["anbieter-schreiben"], true)];
    assert!(schreibrecht_vergeben(&mit, "anbieter-schreiben"));
}

#[test]
fn das_eingebaute_ollamamodul_hat_beide_anbieterrechte() {
    let (m, f) = module_erkennen(None, None);
    assert!(f.is_empty(), "{f:?}");
    assert!(schreibrecht_vergeben(&m, "anbieter-lesen"));
    assert!(schreibrecht_vergeben(&m, "anbieter-schreiben"));
}

#[test]
fn unbekannter_weg_ist_404() {
    let (z, _) = anbieter_zustand("ap-404");
    let c = anmelden(&z);
    assert_eq!(api(&z, &c, "GET", "/api/anbieter/wasanderes", "")["_status"], 404);
}

#[test]
fn katalog_lesen_ueber_die_oberflaeche() {
    let (z, p) = anbieter_zustand("ap-kat");
    let c = anmelden(&z);
    crate::daten::katalog_speichern(&p, "lan", &json!({"stand": 5, "modelle": {"a": {"tools": true}}})).unwrap();
    let r = api(&z, &c, "GET", "/api/anbieter/katalog?id=lan", "");
    assert_eq!(r["katalog"]["modelle"]["a"]["tools"], true);
    assert_eq!(api(&z, &c, "GET", "/api/anbieter/katalog?id=../x", "")["ok"], false);
    assert_eq!(api(&z, &c, "GET", "/api/anbieter/katalog", "")["ok"], false);
}

#[test]
fn ohne_modul_mit_dem_recht_ist_jeder_anbieterweg_403() {
    let (z, p) = anbieter_zustand("ap-403");
    let leer: Vec<Modul> = vec![];
    let nur_lesen = vec![modul("x", &["anbieter-lesen"], true)];
    for (m, pfad, body) in [
        ("GET", "liste", ""), ("GET", "katalog", ""),
        ("POST", "setzen", r#"{"id":"a","anbieter":{"typ":"ollama","bezeichnung":"x"}}"#),
        ("POST", "entfernen", r#"{"id":"a"}"#), ("POST", "schluessel", r#"{"id":"a","wert":"k"}"#),
        ("POST", "aktualisieren", r#"{"id":"a"}"#), ("POST", "probe", r#"{"id":"a"}"#),
    ] {
        let r = anbieter_antwort(&z, &a(m, &format!("/api/anbieter/{pfad}"), "", body.as_bytes()), pfad, &leer);
        assert_eq!(r.status, 403, "{pfad} ohne Modul");
    }
    // Nur das Leserecht: Schreibwege bleiben zu, nichts wird angelegt.
    let r = anbieter_antwort(&z, &a("POST", "/api/anbieter/setzen", "", br#"{"id":"a","anbieter":{"typ":"ollama","bezeichnung":"x"}}"#), "setzen", &nur_lesen);
    assert_eq!(r.status, 403);
    assert!(!p.anbieter_dir().join("a.json").exists());
}

// --- Wahl (eigenes Modul, eigene Tuere) ---

#[test]
fn die_wahl_zeigt_strom_und_kette() {
    let (z, p) = anbieter_zustand("wahl-zeigen");
    let c = anmelden(&z);
    crate::daten::wahl_speichern(&p, &json!({"reihenfolge": ["ollama/qwen2.5:14b"], "stream": true}))
        .expect("schreiben");
    let r = api(&z, &c, "GET", "/api/wahl/lesen", "");
    assert_eq!(r["_status"], 200);
    assert_eq!(r["strom"], true);
    assert_eq!(r["wahl"]["reihenfolge"][0], "ollama/qwen2.5:14b");
}

#[test]
fn der_stromschalter_wird_gespeichert_und_erhaelt_die_kette() {
    let (z, p) = anbieter_zustand("wahl-strom");
    let c = anmelden(&z);
    crate::daten::wahl_speichern(&p, &json!({"reihenfolge": ["ollama/a"]})).expect("schreiben");
    let r = api(&z, &c, "POST", "/api/wahl/strom", r#"{"an":true}"#);
    assert_eq!(r["_status"], 200);
    assert_eq!(r["strom"], true);
    // Die Datei: Strom an, Kette unberuehrt.
    let w = crate::daten::wahl_laden(&p).expect("lesen");
    assert_eq!(w["stream"], true);
    assert_eq!(w["reihenfolge"][0], "ollama/a");
    // Wieder aus.
    let r = api(&z, &c, "POST", "/api/wahl/strom", r#"{"an":false}"#);
    assert_eq!(r["strom"], false);
    assert_eq!(crate::daten::wahl_laden(&p).unwrap()["stream"], false);
}

#[test]
fn der_stromschalter_braucht_ein_wahrheitswert() {
    let (z, p) = anbieter_zustand("wahl-typ");
    let c = anmelden(&z);
    for body in [r#"{"an":"an"}"#, r#"{"an":1}"#, r#"{}"#, "kein json"] {
        let r = api(&z, &c, "POST", "/api/wahl/strom", body);
        assert_eq!(r["ok"], false, "{body}");
    }
    assert!(!p.wahl_datei().exists(), "nichts geschrieben");
}

#[test]
fn ohne_modul_mit_dem_recht_ist_jeder_wahlweg_403() {
    let (z, p) = anbieter_zustand("wahl-403");
    let leer: Vec<Modul> = vec![];
    for (m, pfad, body) in [
        ("GET", "lesen", ""),
        ("POST", "strom", r#"{"an":true}"#),
        ("POST", "reihenfolge", r#"{"reihenfolge":["ollama/a"]}"#),
    ] {
        let r = wahl_antwort(&z, &a(m, &format!("/api/wahl/{pfad}"), "", body.as_bytes()), pfad, &leer);
        assert_eq!(r.status, 403, "{pfad} ohne Modul");
    }
    // Nur das Leserecht: der Schalter bleibt zu, nichts wird geschrieben.
    let nur_lesen = vec![modul("x", &["wahl-lesen"], true)];
    let r = wahl_antwort(&z, &a("POST", "/api/wahl/strom", "", br#"{"an":true}"#), "strom", &nur_lesen);
    assert_eq!(r.status, 403);
    let r = wahl_antwort(&z, &a("POST", "/api/wahl/reihenfolge", "", br#"{"reihenfolge":["ollama/a"]}"#), "reihenfolge", &nur_lesen);
    assert_eq!(r.status, 403);
    assert!(!p.wahl_datei().exists());
    // Und die Methode zaehlt: Lesen ist GET, Schalten ist POST.
    let beide = vec![modul("x", &["wahl-lesen", "wahl-schreiben"], true)];
    let r = wahl_antwort(&z, &a("POST", "/api/wahl/lesen", "", b""), "lesen", &beide);
    assert_eq!(r.status, 405);
    let r = wahl_antwort(&z, &a("GET", "/api/wahl/strom", "", b""), "strom", &beide);
    assert_eq!(r.status, 405);
    let r = wahl_antwort(&z, &a("GET", "/api/wahl/reihenfolge", "", b""), "reihenfolge", &beide);
    assert_eq!(r.status, 405);
}

#[test]
fn die_kaputte_wahl_wird_als_konflikt_gemeldet_und_nicht_ueberschrieben() {
    let (z, p) = anbieter_zustand("wahl-kaputt");
    let c = anmelden(&z);
    std::fs::create_dir_all(p.wahl_datei().parent().unwrap()).unwrap();
    std::fs::write(p.wahl_datei(), "{nicht json").unwrap();
    let r = api(&z, &c, "GET", "/api/wahl/lesen", "");
    assert_eq!(r["_status"], 409);
    let r = api(&z, &c, "POST", "/api/wahl/strom", r#"{"an":true}"#);
    assert_eq!(r["_status"], 409);
    assert_eq!(std::fs::read_to_string(p.wahl_datei()).unwrap(), "{nicht json");
}

#[test]
fn die_kette_laesst_sich_ueber_die_oberflaeche_sortieren() {
    let (z, p) = anbieter_zustand("wahl-sortieren");
    let c = anmelden(&z);
    crate::daten::wahl_speichern(&p, &json!({"reihenfolge": ["ollama/a", "ollama/b"], "stream": true}))
        .expect("schreiben");
    let r = api(&z, &c, "POST", "/api/wahl/reihenfolge", r#"{"reihenfolge":["ollama/b","ollama/a"]}"#);
    assert_eq!(r["_status"], 200);
    assert_eq!(r["reihenfolge"][0], "ollama/b");
    let w = crate::daten::wahl_laden(&p).unwrap();
    assert_eq!(w["reihenfolge"], json!(["ollama/b", "ollama/a"]));
    assert_eq!(w["stream"], true, "der Stromschalter bleibt stehen");
    // Kuerzen: ein Eintrag faellt weg.
    let r = api(&z, &c, "POST", "/api/wahl/reihenfolge", r#"{"reihenfolge":["ollama/a"]}"#);
    assert_eq!(r["_status"], 200);
    assert_eq!(crate::daten::wahl_laden(&p).unwrap()["reihenfolge"], json!(["ollama/a"]));
}

#[test]
fn die_kette_nimmt_keinen_schrott_und_schreibt_dann_nichts() {
    let (z, p) = anbieter_zustand("wahl-schrott");
    let c = anmelden(&z);
    crate::daten::wahl_speichern(&p, &json!({"reihenfolge": ["ollama/a"]})).expect("schreiben");
    for body in [
        r#"{"reihenfolge":["ollama/a","ollama/a"]}"#,
        r#"{"reihenfolge":["ohne-schraegstrich"]}"#,
        r#"{"reihenfolge":[1,2]}"#,
        r#"{"reihenfolge":"ollama/a"}"#,
        r#"{}"#,
        "kein json",
    ] {
        let r = api(&z, &c, "POST", "/api/wahl/reihenfolge", body);
        assert_eq!(r["ok"], false, "{body}");
    }
    assert_eq!(crate::daten::wahl_laden(&p).unwrap()["reihenfolge"], json!(["ollama/a"]));
}

// --- Freigaben je Werkzeug auf Zeit ---

fn jetzt_s() -> u64 {
    std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).map(|d| d.as_secs()).unwrap_or(0)
}

#[test]
fn freigaben_lesen_zeigt_alle_werkzeuge_und_die_vorgabe() {
    let (z, p) = anbieter_zustand("frei-lesen");
    let c = anmelden(&z);
    let r = api(&z, &c, "GET", "/api/freigaben/lesen", "");
    assert_eq!(r["_status"], 200);
    assert_eq!(r["freigaben"]["werkzeuge"]["web_abruf"]["modus"], "positivliste");
    assert!(r["werkzeuge"].as_array().unwrap().iter().any(|w| w == "web_abruf"));
    assert!(!crate::freigaben::datei(&p).exists());
}

#[test]
fn freigabe_setzen_wirkt_und_prueft_das_werkzeug() {
    let (z, p) = anbieter_zustand("frei-setzen");
    let c = anmelden(&z);
    let jetzt = jetzt_s();
    let r = api(&z, &c, "POST", "/api/freigaben/setzen",
        &format!(r#"{{"werkzeug":"web_abruf","wert":{{"modus":"offen","erinnern_alle":120,"negativ":["bose.example"]}}}}"#));
    assert_eq!(r["_status"], 200, "{r}");
    // Der Eintrag steht so, wie ihn der Nutzer geschickt hat: offen, mit
    // Erinnerungsabstand, ohne Frist.
    assert_eq!(r["freigabe"]["seit"], jetzt, "{r}");
    assert_eq!(r["freigabe"]["erinnern_alle"], 120, "{r}");
    assert!(r["freigabe"]["bis"].is_null(), "{r}");
    // Die Datei steht, und die Pruefung folgt ihr.
    let a = crate::freigaben::pruefen(&p, "web_abruf", Some("gut.example"), jetzt + 10);
    assert_eq!(a["erlaubt"], true);
    let b = crate::freigaben::pruefen(&p, "web_abruf", Some("bose.example"), jetzt + 10);
    assert_eq!(b["erlaubt"], false);
    // Kein Ablauf (Entscheidung 13.11.): auch spaeter gilt die Freigabe.
    let s = crate::freigaben::pruefen(&p, "web_abruf", Some("gut.example"), jetzt + 601);
    assert_eq!(s["erlaubt"], true, "{s}");
    // Unbekanntes Werkzeug: 400 mit Grund, nichts geschrieben.
    let r = api(&z, &c, "POST", "/api/freigaben/setzen", r#"{"werkzeug":"gibtesnicht","wert":{"modus":"offen"}}"#);
    assert_eq!(r["_status"], 400);
    assert!(r["fehler"].as_str().unwrap_or("").contains("nicht freigeben"), "{r}");
}

/// Der Weg der Oberflaeche zum Hostschluessel ist verdrahtet (Op im
/// Verteiler, Route im Modul). Ohne Netz geprueft: ein unbekannter Host wird
/// benannt abgelehnt, und ein fehlendes Feld ist ein 400. Dass ein Vorschlag
/// nicht abrufbar ist, steht in `ssh::tests::der_abruf_kennt_nur_bestaetigte_hosts`.
#[test]
fn hostschluessel_abrufen_ist_verdrahtet() {
    let (z, _p) = anbieter_zustand("schluessel-route");
    let c = anmelden(&z);
    let r = api(&z, &c, "POST", "/api/ssh/schluessel", r#"{"host":"gibtesnicht"}"#);
    assert_eq!(r["_status"], 400, "{r}");
    assert!(format!("{r}").contains("steht nicht in der Host-Tabelle"), "{r}");
    // Ohne Host-Feld: 400, nicht "irgendwas".
    let r = api(&z, &c, "POST", "/api/ssh/schluessel", "{}");
    assert_eq!(r["_status"], 400, "{r}");
}

#[test]
fn das_passwort_wird_abgelegt_aber_nie_zurueckgegeben() {
    let (z, p) = anbieter_zustand("geheim");
    let c = anmelden(&z);
    // Ein Host, fuer den das Passwort gedacht ist (Herkunft: der Nutzer).
    let h = api(&z, &c, "POST", "/api/ssh/setzen",
        r#"{"host":"radxa","wert":{"adresse":"box.example","nutzer":"dietpi","schluessel":"k","hostschluessel":{"typ":"ssh-ed25519","schluessel":"AAAAC3NzaC1lZDI1NTE5AAAAIAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"}}}"#);
    assert_eq!(h["_status"], 200, "{h}");
    let r = api(&z, &c, "POST", "/api/ssh/geheim", r#"{"host":"radxa","passwort":"Geheim123"}"#);
    assert_eq!(r["_status"], 200, "{r}");
    // Es steht in der Ablage ...
    assert_eq!(crate::geheim::lesen(&p, "radxa").as_deref(), Some("Geheim123"));
    // ... und die Antwort enthaelt es nirgends.
    assert!(!format!("{r}").contains("Geheim123"), "{r}");
    // Lesen zeigt nur, DASS eines da ist.
    let l = api(&z, &c, "GET", "/api/ssh/lesen", "");
    assert!(!format!("{l}").contains("Geheim123"), "{l}");
    assert_eq!(l["hosts"]["radxa"]["geheim"], true);
    // Ein leerer Wert wird abgelehnt.
    let e = api(&z, &c, "POST", "/api/ssh/geheim", r#"{"host":"radxa","passwort":""}"#);
    assert_eq!(e["_status"], 400, "{e}");
    // Loeschen nimmt es weg.
    let d = api(&z, &c, "POST", "/api/ssh/geheim-loeschen", r#"{"host":"radxa"}"#);
    assert_eq!(d["_status"], 200, "{d}");
    assert_eq!(d["geloescht"], true);
    assert!(!crate::geheim::vorhanden(&p, "radxa"));
    // Ein Pfad als Hostname wird abgelehnt.
    let b = api(&z, &c, "POST", "/api/ssh/geheim", r#"{"host":"../x","passwort":"y"}"#);
    assert_eq!(b["_status"], 400, "{b}");
}

#[test]
fn die_bestaetigung_nach_der_aufnahme_macht_den_eintrag_brauchbar() {
    let (z, _) = anbieter_zustand("auf-bestaetigen");
    let c = anmelden(&z);
    let blob = "AAAAC3NzaC1lZDI1NTE5AAAAIAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA";
    // 1. "zur Aufnahme anlegen": ohne Hostschluessel erlaubt, aber nicht brauchbar.
    let a = api(&z, &c, "POST", "/api/ssh/setzen",
        r#"{"host":"box","wert":{"adresse":"box.example","nutzer":"dietpi","schluessel":"k","aufnahme":true}}"#);
    assert_eq!(a["_status"], 200, "{a}");
    assert_eq!(a["eintrag"]["brauchbar"], false, "{a}");
    // 2. Die Bestaetigung schickt genau das, was die Aufnahme zurueckgab:
    //    das Hostschluessel-Objekt, **ohne** "aufnahme".
    let b = api(&z, &c, "POST", "/api/ssh/setzen",
        &format!(r#"{{"host":"box","wert":{{"adresse":"box.example","nutzer":"dietpi","port":22,"schluessel":"k","rechte":"zaun","hostschluessel":{{"typ":"ssh-ed25519","schluessel":"{blob}"}}}}}}"#));
    assert_eq!(b["_status"], 200, "{b}");
    assert_eq!(b["eintrag"]["brauchbar"], true, "{b}");
    let l = api(&z, &c, "GET", "/api/ssh/lesen", "");
    assert_eq!(l["hosts"]["box"]["brauchbar"], true, "{l}");
    // 3. Gegenprobe: dieselbe Anfrage **ohne** Hostschluessel darf den
    //    bestehenden Eintrag nicht nachtraeglich brauchbar machen -- sonst
    //    waere die Bestaetigung eine Formsache.
    let (z2, _) = anbieter_zustand("auf-bestaetigen-ohne");
    let c2 = anmelden(&z2);
    let _ = api(&z2, &c2, "POST", "/api/ssh/setzen",
        r#"{"host":"box","wert":{"adresse":"box.example","nutzer":"dietpi","schluessel":"k","aufnahme":true}}"#);
    let ohne = api(&z2, &c2, "POST", "/api/ssh/setzen",
        r#"{"host":"box","wert":{"adresse":"box.example","nutzer":"dietpi","schluessel":"k","rechte":"zaun"}}"#);
    assert_eq!(ohne["_status"], 200, "{ohne}");
    assert_eq!(ohne["eintrag"]["brauchbar"], false, "{ohne}");
    assert_eq!(ohne["eintrag"]["hostschluessel"], Value::Null, "{ohne}");
}

#[test]
fn das_netz_modul_braucht_seine_rechte() {
    // Lesen und Schalten sind zwei Rechte: ein Modul, das nur anzeigen darf,
    // schaltet nichts, und ohne Modul geht gar nichts (DESIGN, Regel
    // "Tailscale -- gelesen, nicht gesteuert").
    let (z, _) = anbieter_zustand("netz-rechte");
    let c = anmelden(&z);
    let leer: Vec<Modul> = vec![];
    let r = netz_antwort(&z, &a("GET", "/api/netz/tailscale", &c, b""), "tailscale", &leer);
    assert_eq!(r.status, 403, "ohne Modul");
    let nur_lesen = vec![modul("netz", &["netz-lesen"], true)];
    let r = netz_antwort(&z, &a("GET", "/api/netz/tailscale", &c, b""), "tailscale", &nur_lesen);
    assert_eq!(r.status, 200, "lesen erlaubt");
    let r = netz_antwort(&z, &a("POST", "/api/netz/steuern", &c, br#"{"aktion":"aus"}"#), "steuern", &nur_lesen);
    assert_eq!(r.status, 403, "schalten ohne netz-schreiben");
    // Schalten mit Recht, aber ohne Freigabe `tailscale`: der Dienst sagt nein.
    let mit_schreiben = vec![modul("netz", &["netz-lesen", "netz-schreiben"], true)];
    let r = netz_antwort(&z, &a("POST", "/api/netz/steuern", &c, br#"{"aktion":"aus"}"#), "steuern", &mit_schreiben);
    let v: Value = serde_json::from_slice(&r.body).unwrap();
    assert_eq!(r.status, 400, "{v}");
    assert!(v["fehler"].as_str().unwrap_or("").contains("nicht freigegeben"), "{v}");
}

#[test]
fn ohne_modul_mit_dem_recht_ist_jeder_freigabeweg_403() {
    let (z, p) = anbieter_zustand("frei-403");
    let leer: Vec<Modul> = vec![];
    for (m, pfad, body) in [
        ("GET", "lesen", ""),
        ("POST", "setzen", r#"{"werkzeug":"web_abruf","wert":{"modus":"offen"}}"#),
    ] {
        let r = freigaben_antwort(&z, &a(m, &format!("/api/freigaben/{pfad}"), "", body.as_bytes()), pfad, &leer);
        assert_eq!(r.status, 403, "{pfad} ohne Modul");
    }
    let nur_lesen = vec![modul("x", &["freigaben-lesen"], true)];
    let r = freigaben_antwort(&z, &a("POST", "/api/freigaben/setzen", "", br#"{"werkzeug":"web_abruf","wert":{"modus":"offen"}}"#), "setzen", &nur_lesen);
    assert_eq!(r.status, 403);
    assert!(!crate::freigaben::datei(&p).exists(), "nichts geschrieben");
}

// --- Konten (Guthaben je Anbieter) ----------------------------------------

#[test]
fn quota_lesen_braucht_anmeldung_und_das_recht() {
    let (z, _) = anbieter_zustand("quota-anm");
    assert_eq!(behandle(&z, &a("GET", "/api/quota/lesen", "", b"")).status, 401);
    let c = anmelden(&z);
    // Ohne Modul mit `anbieter-lesen` gibt es keine Zahl.
    let leer: Vec<Modul> = vec![];
    let r = quota_antwort(&z, &a("GET", "/api/quota/lesen", &c, b""), "lesen", &leer);
    assert_eq!(r.status, 403);
    let nur_lesen = vec![modul("konten", &["anbieter-lesen"], true)];
    let r = quota_antwort(&z, &a("GET", "/api/quota/lesen", &c, b""), "lesen", &nur_lesen);
    assert_eq!(r.status, 200);
    let v: Value = serde_json::from_slice(&r.body).unwrap();
    assert_eq!(v["ok"], true);
    assert!(v["anbieter"].is_array());
}

#[test]
fn quota_erneuern_ist_ein_schreibender_weg() {
    let (z, p) = anbieter_zustand("quota-neu");
    let c = anmelden(&z);
    // Ein Anbieter, der nicht abrufbar ist: kein Netz, keine Zahl -- aber
    // der Weg selbst wird geprueft (Recht, Methode).
    crate::daten::anbieter_speichern(&p, "abo", &json!({"typ": "anthropic", "bezeichnung": "A"})).unwrap();
    let nur_lesen = vec![modul("konten", &["anbieter-lesen"], true)];
    let r = quota_antwort(&z, &a("POST", "/api/quota/erneuern", &c, b"{}"), "erneuern", &nur_lesen);
    assert_eq!(r.status, 403, "neu holen ohne Schreibrecht");
    let alle = vec![modul("konten", &["anbieter-lesen", "anbieter-schreiben"], true)];
    // Erst das Recht, dann die Methode: ohne Schreibrecht bleibt es 403.
    let r = quota_antwort(&z, &a("GET", "/api/quota/erneuern", &c, b""), "erneuern", &alle);
    assert_eq!(r.status, 405, "erneuern nur per POST");
    let r = quota_antwort(&z, &a("POST", "/api/quota/erneuern", &c, br#"{"id":"abo"}"#), "erneuern", &alle);
    assert_eq!(r.status, 200);
    let v: Value = serde_json::from_slice(&r.body).unwrap();
    assert_eq!(v["anbieter"][0]["id"], "abo");
    assert_eq!(v["anbieter"][0]["zustand"], "nicht_abrufbar");
    assert!(v["anbieter"][0]["hinweis"].as_str().unwrap().contains("Admin-Schluessel"));
}

#[test]
fn quota_unbekannter_weg_ist_404() {
    let (z, _) = anbieter_zustand("quota-404");
    let alle = vec![modul("konten", &["anbieter-lesen", "anbieter-schreiben"], true)];
    let r = quota_antwort(&z, &a("GET", "/api/quota/gibtsnicht", "", b""), "gibtsnicht", &alle);
    assert_eq!(r.status, 404);
}

// --- Erstes Passwort anlegen (Fassung 14.11.) ------------------------------

fn einrichtung_zustand(n: &str) -> Zustand {
    let d = tmp(n);
    let p = crate::daten::Pfade::neu(d.join("config"), d.join("state"));
    // Ohne Passwort: Hash leer, dann den Einmal-Code anlegen lassen.
    let mut z = Zustand::neu(String::new(), None, "/x".into(), Strom::neu());
    z.stand = crate::dienst::Stand::mit(None, p);
    z
}

#[test]
fn ohne_passwort_ist_alles_zu_und_die_einrichtung_offen() {
    let z = einrichtung_zustand("einricht-zu");
    let v: Value = serde_json::from_slice(
        &behandle(&z, &a("GET", "/api/einrichtung", "", b"")).body).unwrap();
    assert_eq!(v["noetig"], true);
    // Kein Inhalt ohne Passwort -- auch nicht mit einem Cookie von vorher.
    assert_eq!(behandle(&z, &a("GET", "/api/module", "", b"")).status, 409);
    assert_eq!(behandle(&z, &a("POST", "/api/login", "", br#"{"passwort":"x"}"#)).status, 409);
    // Die Huelle selbst darf geladen werden (sie zeigt das Formular).
    assert_eq!(behandle(&z, &a("GET", "/", "", b"")).status, 200);
}

#[test]
fn ohne_passwort_ist_der_weg_frei_aber_sonst_nichts() {
    let z = einrichtung_zustand("einricht-offen");
    // Der Anlege-Weg selbst ist offen (Entscheidung smilez 14.11.: kein
    // Einmal-Code). Alles andere bleibt zu.
    assert_eq!(behandle(&z, &a("GET", "/api/module", "", b"")).status, 409);
    let r = behandle(&z, &a("POST", "/api/passwort-neu", "",
        br#"{"passwort":"kurz","wiederholung":"kurz"}"#));
    assert_eq!(r.status, 400, "zu kurzes Passwort wird geprueft, nicht angenommen");
    assert_eq!(z.braucht_einrichtung(), true);
}

#[test]
fn kurzes_oder_ungleiches_passwort_wird_abgelehnt() {
    let z = einrichtung_zustand("einricht-pw");
    let r = behandle(&z, &a("POST", "/api/passwort-neu", "",
        br#"{"passwort":"kurz","wiederholung":"kurz"}"#));
    assert_eq!(r.status, 400);
    let r = behandle(&z, &a("POST", "/api/passwort-neu", "",
        br#"{"passwort":"geheim-1234","wiederholung":"geheim-9999"}"#));
    assert_eq!(r.status, 400);
    assert_eq!(z.braucht_einrichtung(), true);
}

#[test]
fn richtiger_code_legt_das_passwort_an_und_danach_kommt_man_hinein() {
    let z = einrichtung_zustand("einricht-ok");
    let r = behandle(&z, &a("POST", "/api/passwort-neu", "",
        br#"{"passwort":"geheim-1234","wiederholung":"geheim-1234"}"#));
    assert_eq!(r.status, 200, "{}", String::from_utf8_lossy(&r.body));
    assert_eq!(z.braucht_einrichtung(), false);
    // Ablage: 0600 und der Hash darin (nicht das Passwort).
    let f = z.stand.daten.state.join("web").join("passwort-hash");
    let inhalt = std::fs::read_to_string(&f).expect("Passwortdatei fehlt");
    assert!(inhalt.trim().starts_with("pbkdf2-sha256$"), "{inhalt}");
    assert!(!inhalt.contains("geheim-1234"));
    #[cfg(unix)]
    {
        use std::os::unix::fs::PermissionsExt;
        assert_eq!(std::fs::metadata(&f).unwrap().permissions().mode() & 0o777, 0o600);
    }
    // Jetzt die Anmeldung mit genau diesem Passwort.
    let r = behandle(&z, &a("POST", "/api/login", "", br#"{"passwort":"geheim-1234"}"#));
    assert_eq!(r.status, 200, "{}", String::from_utf8_lossy(&r.body));
    let c = r.cookie.unwrap().split(';').next().unwrap().to_string();
    assert_eq!(behandle(&z, &a("GET", "/api/module", &c, b"")).status, 200);
    // Und die Einrichtung ist zu: ein zweites Passwort gaebe es nur ueber
    // den Weg auf dem Geraet (web-passwort), nicht hier.
    let r = behandle(&z, &a("POST", "/api/passwort-neu", "",
        br#"{"passwort":"anders-1234","wiederholung":"anders-1234"}"#));
    assert_eq!(r.status, 409);
    assert!(String::from_utf8_lossy(&r.body).contains("web-passwort"));
}

#[test]
fn die_gespeicherte_wahl_gilt_wenn_das_fenster_nichts_gewaehlt_hat() {
    let gespeichert = json!({"anbieter": "deepseek", "modell": "deepseek-flash", "denken": "hoch"});
    // Fenster schickt nichts: die Wahl der Sitzung gilt (zweites Geraet,
    // Neuladen, fremde Tuer).
    assert_eq!(
        wahl_fuer_frage(&json!({"text": "hi"}), &gespeichert),
        json!({"anbieter": "deepseek", "modell": "deepseek-flash", "denken": "hoch"})
    );
    // Fenster waehlt ausdruecklich: seine Wahl gewinnt.
    assert_eq!(
        wahl_fuer_frage(&json!({"anbieter": "ollama", "modell": "klein:7b"}), &gespeichert),
        json!({"anbieter": "ollama", "modell": "klein:7b", "denken": "hoch"})
    );
    // Leere Felder im Fenster sind "nichts gewaehlt", kein Loeschen.
    assert_eq!(
        wahl_fuer_frage(&json!({"anbieter": "", "modell": "  "}), &gespeichert),
        json!({"anbieter": "deepseek", "modell": "deepseek-flash", "denken": "hoch"})
    );
    // Garnichts gespeichert: die Frage geht ohne Wahl (Reihenfolge, 5h).
    assert_eq!(wahl_fuer_frage(&json!({"text": "hi"}), &json!({})), json!({}));
}

// --- Telegram einrichten (Modul "Telegram", 14.11.2026) ---

#[test]
fn die_schluesselverwaltung_haelt_telegram_fernzugriff_und_github() {
    // Telegram, Fernzugriff und GitHub sind SEIT 27.11.2026 ein Reiter.
    // Geprueft wird deshalb das eine Modul -- und dass seine Rechte alle drei
    // Abschnitte abdecken (ein Abschnitt ohne Recht waere eine offene Tuer).
    let z = zustand(None, tmp("schl-modul").join("s.sock"));
    let c = anmelden(&z);
    let r = behandle(&z, &a("GET", "/api/module", &c, b""));
    assert_eq!(r.status, 200);
    let v: Value = serde_json::from_slice(&r.body).unwrap();
    let m = v["module"].as_array().unwrap();
    let s = m.iter().find(|x| x["name"] == "schluessel").expect("Modul fehlt im Menü");
    assert_eq!(s["titel"]["de"], "Schlüsselverwaltung");
    for recht in ["telegram-schreiben", "ssh-schreiben", "github-schreiben"] {
        assert!(
            s["rechte"].as_array().unwrap().iter().any(|r| r == recht),
            "Recht {recht} fehlt im Manifest"
        );
    }
    // Die beiden alten Reiter gibt es nicht mehr.
    assert!(m.iter().all(|x| x["name"] != "telegram" && x["name"] != "ssh"));

    let r = behandle(&z, &a("GET", "/module/schluessel/schluessel.js", &c, b""));
    assert_eq!(r.status, 200, "die JS-Datei fehlt im Binary");
    let js = String::from_utf8_lossy(&r.body);
    for marke in ["chimera-schluessel", "chimera-telegram", "chimera-ssh", "chimera-github"] {
        assert!(js.contains(marke), "Baustein {marke} fehlt");
    }
}

#[test]
fn ohne_das_modul_bleibt_die_telegram_schnittstelle_zu() {
    let z = zustand(None, tmp("tg-recht").join("s.sock"));
    let c = anmelden(&z);
    // Der Rahmen liefert die echten Module mit -- die Rechte sind da. Ein
    // Aufruf auf einen unbekannten Weg muss trotzdem 404 sein.
    let r = behandle(&z, &a("GET", "/api/telegram/gibtsnicht", &c, b""));
    assert_eq!(r.status, 404);
    // Falsche Methode: `stand` ist lesend, `token` schreibend.
    let r = behandle(&z, &a("POST", "/api/telegram/stand", &c, b""));
    assert_eq!(r.status, 405);
    let r = behandle(&z, &a("GET", "/api/telegram/token", &c, b""));
    assert_eq!(r.status, 405);
}

#[test]
fn der_token_kommt_in_keiner_antwort_zurueck() {
    let z = zustand(None, tmp("tg-token").join("s.sock"));
    let c = anmelden(&z);
    // Müll statt Token: abgelehnt, und die Meldung nennt den Wert nicht.
    let r = behandle(&z, &a("POST", "/api/telegram/token", &c, br#"{"token":"kein-token"}"#));
    assert_eq!(r.status, 400);
    let t = String::from_utf8_lossy(&r.body).to_string();
    assert!(!t.contains("kein-token") || t.contains("Form"), "Antwort: {t}");
    // Lesen: nur ob, nie was.
    let r = behandle(&z, &a("GET", "/api/telegram/stand", &c, b""));
    assert_eq!(r.status, 200);
    let v: Value = serde_json::from_slice(&r.body).unwrap();
    assert_eq!(v["stand"]["token_gesetzt"], json!(false));
}

#[test]
fn die_positivliste_braucht_zahlen() {
    let z = zustand(None, tmp("tg-ids").join("s.sock"));
    let c = anmelden(&z);
    let r = behandle(&z, &a("POST", "/api/telegram/erlaubt", &c, br#"{"ids":["abc"]}"#));
    assert_eq!(r.status, 400);
    assert!(String::from_utf8_lossy(&r.body).contains("Zahl"));
}

// --- Anzeigespiegel (DESIGN, Regel „Anzeigespiegel") ---

/// `CHIMERA_ANZEIGE_BILD` ist prozessweit -- zwei Tests, die ihn setzen,
/// wuerden sich gegenseitig den Pfad unter den Fuessen wegziehen. Deshalb
/// ein gemeinsames Schloss: die Tests laufen, aber nicht gleichzeitig.
static ANZEIGE_PFAD: std::sync::Mutex<()> = std::sync::Mutex::new(());

fn spiegel_datei(name: &str, breite: u16, hoehe: u16, zaehler: u64) -> PathBuf {
    let d = tmp(name);
    std::fs::create_dir_all(&d).unwrap();
    let p = d.join("bild");
    let mut inhalt = crate::anzeige::kopf_bauen_fuer_test(breite, hoehe, zaehler);
    inhalt.extend(std::iter::repeat(0x3Cu8).take(breite as usize * hoehe as usize * 2));
    std::fs::write(&p, &inhalt).unwrap();
    p
}

#[test]
fn das_anzeige_modul_wird_ausgeliefert_und_hat_sein_recht() {
    let z = zustand(None, tmp("anz-modul").join("s.sock"));
    let c = anmelden(&z);
    let r = behandle(&z, &a("GET", "/api/module", &c, b""));
    assert_eq!(r.status, 200);
    let v: Value = serde_json::from_slice(&r.body).unwrap();
    let m = v["module"].as_array().unwrap();
    let an = m.iter().find(|x| x["name"] == "anzeige").expect("Modul fehlt im Menü");
    // Beschriftung und Kennung sind zwei Dinge (DESIGN, Regel
    // „Avatar-Einstellungen"): im Menü steht „Avatar", die Kennung bleibt
    // `anzeige` -- sonst zoege die Umbenennung Pfad, Recht und Spiegel mit.
    assert_eq!(an["titel"]["de"], "Avatar");
    assert_eq!(an["name"], "anzeige");
    assert!(an["rechte"].as_array().unwrap().iter().any(|r| r == "anzeige-lesen"));
    // Ohne das Schreibrecht koennte die Seite keine Frisur setzen.
    assert!(an["rechte"].as_array().unwrap().iter().any(|r| r == "anzeige-schreiben"));
    // Die Rechte muessen bekannt sein, sonst verwirft `module_erkennen` das Manifest.
    assert!(RECHTE.contains(&"anzeige-lesen"));
    assert!(RECHTE.contains(&"anzeige-schreiben"));

    let r = behandle(&z, &a("GET", "/module/anzeige/anzeige.js", &c, b""));
    assert_eq!(r.status, 200, "die JS-Datei fehlt im Binary");
    let js = String::from_utf8_lossy(&r.body);
    assert!(js.contains("chimera-anzeige"), "Elementname fehlt im Skript");
    // Das Manifest nennt das Element, das Skript definiert es -- ein
    // Auseinanderlaufen waere ein leerer Reiter (Lehre aus freigaben_lesen).
    assert!(js.contains(&format!("customElements.define(\"{}\"", an["element"].as_str().unwrap())));
}

#[test]
fn die_anzeige_route_liefert_das_bild_und_204_bei_gleichstand() {
    let _schloss = ANZEIGE_PFAD.lock().unwrap_or_else(|e| e.into_inner());
    let p = spiegel_datei("anz-bild", 4, 3, 11);
    std::env::set_var("CHIMERA_ANZEIGE_BILD", &p);
    let z = zustand(None, tmp("anz-route").join("s.sock"));
    let c = anmelden(&z);

    // Neues Bild: die Datei kommt Byte für Byte zurück.
    let r = behandle(&z, &a("GET", "/api/anzeige/bild?seit=0", &c, b""));
    assert_eq!(r.status, 200);
    assert_eq!(r.typ, "application/octet-stream");
    assert_eq!(r.body, std::fs::read(&p).unwrap());

    // Gleicher Zähler: 204 ohne ein einziges Pixel.
    let r = behandle(&z, &a("GET", "/api/anzeige/bild?seit=11", &c, b""));
    assert_eq!(r.status, 204);
    assert!(r.body.is_empty());

    // Ein Zähler, den es nie gab (Dienst neu gestartet): neues Bild, kein
    // Stillstand -- der Client darf sich nicht festfahren.
    let r = behandle(&z, &a("GET", "/api/anzeige/bild?seit=999", &c, b""));
    assert_eq!(r.status, 200);

    // Schreibend gibt es hier nichts.
    let r = behandle(&z, &a("POST", "/api/anzeige/bild", &c, b""));
    assert_eq!(r.status, 405);
    let r = behandle(&z, &a("GET", "/api/anzeige/gibtsnicht", &c, b""));
    assert_eq!(r.status, 404);
}

#[test]
fn ohne_anzeige_ist_der_grund_benannt_und_nicht_ein_schwarzes_bild() {
    let _schloss = ANZEIGE_PFAD.lock().unwrap_or_else(|e| e.into_inner());
    let d = tmp("anz-fehlt");
    std::fs::create_dir_all(&d).unwrap();
    std::env::set_var("CHIMERA_ANZEIGE_BILD", d.join("gibtsnicht"));
    let z = zustand(None, tmp("anz-fehlt-sock").join("s.sock"));
    let c = anmelden(&z);
    let r = behandle(&z, &a("GET", "/api/anzeige/bild?seit=0", &c, b""));
    assert_eq!(r.status, 503);
    let v: Value = serde_json::from_slice(&r.body).unwrap();
    let text = v["fehler"].as_str().unwrap_or("");
    assert!(text.contains("nicht lesbar"), "Grund muss den Fehler nennen: {text}");

    // **Ausnahme seit 25.11.2026:** Das nackte Anzeigebild ist auch ohne
    // Sitzung erlaubt — die Anmeldemaske zeigt das Gesicht (smilez). Alles
    // andere bleibt hinter der Sitzung; das prueft der Test darunter.
    let r = behandle(&z, &a("GET", "/api/anzeige/bild?seit=0", "", b""));
    assert_eq!(r.status, 503, "Bild ohne Sitzung erreichbar (503 = keine Anzeige)");
    // Und die Ausnahme gilt NUR fuer dieses eine Bild, nur lesend.
    for (m, pfad, soll) in [
        ("GET", "/api/status", 401),
        ("GET", "/api/anzeige/ausdruecke", 401),
        // Das Modul selbst muss ladbar sein (sonst fehlt das Gesicht) ...
        ("GET", "/module/telegram/telegram.js", 401),
        ("POST", "/api/anzeige/einstellung", 401),
    ] {
        let r = behandle(&z, &a(m, pfad, "", b"{}"));
        assert_eq!(r.status, soll, "{m} {pfad}");
    }
}

// --- Avatar: Einstellungen und Vorschau (DESIGN, Regel „Avatar-…") ---
//
// Geprueft wird hier die **Tuer**: Recht, Methode und der ehrliche Fehler,
// wenn der Dienst fehlt. Dass die Werte stimmen, prueft der Python-Test
// (tests/test_einstellungen.py) — hier steht keine zweite Wahrheit.

#[test]
fn avatar_einstellungen_gehen_nur_mit_recht_und_ueber_den_dienst() {
    // Ohne Socket gibt es keinen Dienst: 502 mit Grund, keine geratenen Werte.
    let z = zustand(None, tmp("anz-avatar").join("s.sock"));
    let c = anmelden(&z);

    let r = behandle(&z, &a("GET", "/api/anzeige/einstellung", &c, b""));
    assert_eq!(r.status, 502, "ohne Dienst muss der Grund kommen");
    let v: Value = serde_json::from_slice(&r.body).unwrap();
    assert!(v["fehler"].as_str().unwrap_or("").contains("Dienst"),
            "Grund muss den Dienst nennen: {v}");

    // Schreiben braucht POST und den Wert; ein leerer Koerper ist ein 400.
    let r = behandle(&z, &a("POST", "/api/anzeige/einstellung", &c, br#"{"feld":"frisur"}"#));
    assert_eq!(r.status, 400);
    let r = behandle(&z, &a("POST", "/api/anzeige/einstellung", &c, br#"{"wert":"zopf"}"#));
    assert_eq!(r.status, 400);
    // Objekt, aber ohne Zeichenkette/Zahl/Wahrheitswert als Wert: abgelehnt,
    // nicht geraten.
    let r = behandle(&z, &a("POST", "/api/anzeige/einstellung", &c,
                           br#"{"feld":"frisur","wert":{"x":1}}"#));
    assert_eq!(r.status, 400);
    // Ein Wahrheitswert ist ein gültiger Wert (der Schalter "Nachtfenster"):
    // die Form ist in Ordnung, also geht es bis zum Socket -- und ohne
    // Dienst kommt der Grund, nicht ein 400.
    let r = behandle(&z, &a("POST", "/api/anzeige/einstellung", &c,
                           br#"{"feld":"nacht_dimmen","wert":true}"#));
    assert_eq!(r.status, 502);

    // Lesend gibt es kein Schreiben und umgekehrt.
    let r = behandle(&z, &a("POST", "/api/anzeige/ausdruecke", &c, b"{}"));
    assert_eq!(r.status, 405);
    let r = behandle(&z, &a("GET", "/api/anzeige/vorschau", &c, b""));
    assert_eq!(r.status, 405);

    // Vorschau ohne Namen: 400, nicht "irgendwas".
    let r = behandle(&z, &a("POST", "/api/anzeige/vorschau", &c, b"{}"));
    assert_eq!(r.status, 400);

    // Unbekannter Weg bleibt 404.
    let r = behandle(&z, &a("GET", "/api/anzeige/gibtsnicht", &c, b""));
    assert_eq!(r.status, 404);

    // Und ohne Anmeldung geht gar nichts.
    let r = behandle(&z, &a("GET", "/api/anzeige/einstellung", "", b""));
    assert_eq!(r.status, 401);
}

#[test]
fn ein_modul_ohne_schreibrecht_darf_keine_frisur_setzen() {
    // Die eingebauten Module bringen `anzeige-schreiben` mit und verdecken
    // den Fall „kein Modul hat das Recht". Deshalb dieselbe Bauart wie bei
    // `anbieter_antwort`: die Modulliste von aussen, hier ohne `anzeige`.
    let z = zustand(None, tmp("anz-rechte-sock").join("s.sock"));
    let c = anmelden(&z);
    let (alle, _) = module_erkennen(None, None);
    let ohne: Vec<Modul> = alle.into_iter().filter(|m| m.name != "anzeige").collect();

    let r = anzeige_antwort(&z, &a("POST", "/api/anzeige/einstellung", &c,
                                   br#"{"feld":"frisur","wert":"zopf"}"#),
                            "einstellung", &ohne);
    assert_eq!(r.status, 403);
    let v: Value = serde_json::from_slice(&r.body).unwrap();
    assert!(v["fehler"].as_str().unwrap_or("").contains("anzeige-schreiben"));

    let r = anzeige_antwort(&z, &a("POST", "/api/anzeige/vorschau", &c, br#"{"name":"ROCK"}"#),
                            "vorschau", &ohne);
    assert_eq!(r.status, 403);

    // Lesen: `anzeige-lesen` haengt am Modul `anzeige` selbst -- fehlt es,
    // ist auch das Lesen zu (403, nicht 502).
    let r = anzeige_antwort(&z, &a("GET", "/api/anzeige/einstellung", &c, b""),
                            "einstellung", &ohne);
    assert_eq!(r.status, 403);

    // Mit dem Modul im Boot, aber ohne Dienst: 502 mit Grund (keine Werte).
    let (alle, _) = module_erkennen(None, None);
    let r = anzeige_antwort(&z, &a("GET", "/api/anzeige/einstellung", &c, b""),
                            "einstellung", &alle);
    assert_eq!(r.status, 502);
}

// --- Einstellungen: Bildschirm, Audio, Kennwort (DESIGN, Regel „Einstellungen am Gerät") ---

#[test]
fn einstellungen_tuer_prueft_recht_methode_und_nennt_den_grund() {
    let z = zustand(None, tmp("ein-sock").join("s.sock"));
    let c = anmelden(&z);

    // Ohne Dienst gibt es keine Werte -- 502 mit Grund, keine Vorgaben.
    let r = behandle(&z, &a("GET", "/api/einstellungen/stand", &c, b""));
    assert_eq!(r.status, 502);
    let v: Value = serde_json::from_slice(&r.body).unwrap();
    assert!(v["fehler"].as_str().unwrap_or("").contains("Dienst"), "{v}");

    // Lesen ist GET, Schreiben ist POST -- vertauscht wird abgewiesen.
    let r = behandle(&z, &a("POST", "/api/einstellungen/stand", &c, b"{}"));
    assert_eq!(r.status, 405);
    let r = behandle(&z, &a("GET", "/api/einstellungen/display", &c, b""));
    assert_eq!(r.status, 405);
    let r = behandle(&z, &a("GET", "/api/einstellungen/audio", &c, b""));
    assert_eq!(r.status, 405);
    let r = behandle(&z, &a("GET", "/api/einstellungen/passwort", &c, b""));
    assert_eq!(r.status, 405);

    // Formfehler werden benannt, nicht durchgereicht.
    let r = behandle(&z, &a("POST", "/api/einstellungen/display", &c, br#"{"feld":"kontrast"}"#));
    assert_eq!(r.status, 400);
    let r = behandle(&z, &a("POST", "/api/einstellungen/display", &c,
                           br#"{"feld":"kontrast","wert":{"x":1}}"#));
    assert_eq!(r.status, 400);
    let r = behandle(&z, &a("POST", "/api/einstellungen/audio", &c, br#"{"feld":"lautstaerke"}"#));
    assert_eq!(r.status, 400);

    // Gueltige Form, aber kein Dienst: 502 (nicht 400, nicht 200).
    let r = behandle(&z, &a("POST", "/api/einstellungen/display", &c,
                           br#"{"feld":"kontrast","wert":70}"#));
    assert_eq!(r.status, 502);
    // Eine Zeittabelle ist eine Liste. Bis 04.12. wies dieser Weg sie mit
    // 400 ab ("kein Text, keine Zahl, kein Wahrheitswert") — das Feld
    // `filler_fenster` war damit ueber die Oberflaeche nicht zu setzen,
    // egal wie der Editor aussieht. Hier wird nur die FORM geprueft; was
    // inhaltlich zulaessig ist, entscheidet der Dienst.
    let r = behandle(&z, &a("POST", "/api/einstellungen/display", &c,
                           br#"{"feld":"filler_fenster","wert":[[0,12,{"COFFEE":1.0}],[12,24,{"JOINT":0.5}]]}"#));
    assert_eq!(r.status, 502, "eine Liste ist eine gueltige Form: {}",
               String::from_utf8_lossy(&r.body));
    let r = behandle(&z, &a("POST", "/api/einstellungen/audio", &c,
                           br#"{"feld":"mikrofon","wert":true}"#));
    assert_eq!(r.status, 502);

    // Kostenpause: als einziger Einstellungsweg sind GET **und** POST
    // erlaubt (lesen und schalten). Ohne Dienst gibt es keinen Stand --
    // 502 mit Grund, keine erfundene Vorgabe.
    let r = behandle(&z, &a("GET", "/api/einstellungen/kostenpause", &c, b""));
    assert_eq!(r.status, 502);
    let v: Value = serde_json::from_slice(&r.body).unwrap();
    assert!(v["fehler"].as_str().unwrap_or("").contains("Dienst"), "{v}");
    // Ein dritter Weg bleibt verwehrt.
    let r = behandle(&z, &a("PUT", "/api/einstellungen/kostenpause", &c, b"{}"));
    assert_eq!(r.status, 405);
    // Formfehler werden benannt, nicht durchgereicht.
    let r = behandle(&z, &a("POST", "/api/einstellungen/kostenpause", &c, b""));
    assert_eq!(r.status, 400);
    let r = behandle(&z, &a("POST", "/api/einstellungen/kostenpause", &c,
                           br#"{"feld":"aktiv"}"#));
    assert_eq!(r.status, 400);
    // Gueltige Form, kein Dienst: 502.
    let r = behandle(&z, &a("POST", "/api/einstellungen/kostenpause", &c,
                           br#"{"feld":"aktiv","wert":false}"#));
    assert_eq!(r.status, 502);

    // Unbekannter Weg und ohne Anmeldung.
    let r = behandle(&z, &a("GET", "/api/einstellungen/gibtsnicht", &c, b""));
    assert_eq!(r.status, 404);
    let r = behandle(&z, &a("GET", "/api/einstellungen/stand", "", b""));
    assert_eq!(r.status, 401);
}

#[test]
fn einstellungen_ohne_recht_sind_zu() {
    let z = zustand(None, tmp("ein-rechte-sock").join("s.sock"));
    let c = anmelden(&z);
    let (alle, _) = module_erkennen(None, None);
    let ohne: Vec<Modul> = alle.into_iter().filter(|m| m.name != "einstellungen").collect();

    // Schreiben: 403 mit dem Namen des Rechts.
    let r = einstellungen_antwort(&z, &a("POST", "/api/einstellungen/display", &c,
                                         br#"{"feld":"kontrast","wert":70}"#),
                                  "display", &ohne);
    assert_eq!(r.status, 403);
    let v: Value = serde_json::from_slice(&r.body).unwrap();
    assert!(v["fehler"].as_str().unwrap_or("").contains("einstellungen-schreiben"));

    // Lesen haengt am Modul selbst.
    let r = einstellungen_antwort(&z, &a("GET", "/api/einstellungen/stand", &c, b""),
                                  "stand", &ohne);
    assert_eq!(r.status, 403);

    // Mit Modul, aber ohne Dienst: 502.
    let (alle, _) = module_erkennen(None, None);
    let r = einstellungen_antwort(&z, &a("GET", "/api/einstellungen/stand", &c, b""),
                                  "stand", &alle);
    assert_eq!(r.status, 502);
}

/// Ein Zustand mit Ablagen in einem temporaeren Verzeichnis -- fuer den
/// Kennwortwechsel, der wirklich eine Datei schreibt.
fn zustand_mit_ablage(n: &str) -> Zustand {
    let d = tmp(n);
    let mut z = zustand(None, d.join("s.sock"));
    z.stand = crate::dienst::Stand::mit(
        None,
        crate::daten::Pfade::neu(d.join("config"), d.join("state")),
    );
    z
}

#[test]
fn kennwortwechsel_lehnt_alles_ab_was_nicht_stimmt() {
    let z = zustand_mit_ablage("ein-pw");
    let c = anmelden(&z);
    let alt_hash = z.hash_kopie();

    // Falsches altes Kennwort.
    let r = behandle(&z, &a("POST", "/api/einstellungen/passwort", &c,
                           br#"{"alt":"falsch-123","neu":"neues-pw-1","wiederholung":"neues-pw-1"}"#));
    assert_eq!(r.status, 403);
    assert_eq!(z.hash_kopie(), alt_hash, "nichts geaendert");

    // Zu kurz.
    let r = behandle(&z, &a("POST", "/api/einstellungen/passwort", &c,
                           br#"{"alt":"geheim-pw-1","neu":"kurz","wiederholung":"kurz"}"#));
    assert_eq!(r.status, 400);

    // Nicht gleich.
    let r = behandle(&z, &a("POST", "/api/einstellungen/passwort", &c,
                           br#"{"alt":"geheim-pw-1","neu":"neues-pw-1","wiederholung":"neues-pw-2"}"#));
    assert_eq!(r.status, 400);

    // Das alte als neues.
    let r = behandle(&z, &a("POST", "/api/einstellungen/passwort", &c,
                           br#"{"alt":"geheim-pw-1","neu":"geheim-pw-1","wiederholung":"geheim-pw-1"}"#));
    assert_eq!(r.status, 400);

    assert_eq!(z.hash_kopie(), alt_hash, "kein abgelehnter Fall darf schreiben");
}

#[test]
fn kennwortwechsel_schreibt_und_meldet_andere_ab() {
    // Steht der Hash in der .env, ist hier nichts zu aendern (er gewaenne
    // beim naechsten Start). Derselbe Aufruf muss dann 409 sagen.
    if std::env::var("CHIMERA_WEB_PASSWORT_HASH").map(|s| !s.trim().is_empty()).unwrap_or(false) {
        let z = zustand_mit_ablage("ein-pw-env");
        let c = anmelden(&z);
        let r = behandle(&z, &a("POST", "/api/einstellungen/passwort", &c,
                               br#"{"alt":"geheim-pw-1","neu":"neues-pw-1","wiederholung":"neues-pw-1"}"#));
        assert_eq!(r.status, 409, "aus der .env geerbt: Aenderung muss abgelehnt werden");
        return;
    }
    let z = zustand_mit_ablage("ein-pw-ok");
    let c = anmelden(&z);
    // Eine zweite Anmeldung (anderes Geraet) -- die muss danach weg sein.
    let zweite = {
        let r = behandle(&z, &a("POST", "/api/login", "", br#"{"passwort":"geheim-pw-1"}"#));
        r.cookie.unwrap().split(';').next().unwrap().to_string()
    };
    let r = behandle(&z, &a("POST", "/api/einstellungen/passwort", &c,
                           br#"{"alt":"geheim-pw-1","neu":"neues-pw-1","wiederholung":"neues-pw-1"}"#));
    assert_eq!(r.status, 200, "{:?}", String::from_utf8_lossy(&r.body));
    // Der neue Hash gilt -- nicht nur behauptet, sondern geprueft.
    assert!(hash_pruefen(&z.hash_kopie(), "neues-pw-1"));
    assert!(!hash_pruefen(&z.hash_kopie(), "geheim-pw-1"));
    // Und er steht in der Datei (nach einem Neustart gilt derselbe).
    assert_eq!(gespeicherter_hash(&z.stand.daten).as_deref(), Some(z.hash_kopie().as_str()));
    // Eigene Sitzung bleibt, die zweite ist abgemeldet.
    assert_eq!(behandle(&z, &a("GET", "/api/module", &c, b"")).status, 200);
    assert_eq!(behandle(&z, &a("GET", "/api/module", &zweite, b"")).status, 401);
    // Mit dem neuen Kennwort kommt man wieder herein, mit dem alten nicht.
    assert_eq!(behandle(&z, &a("POST", "/api/login", "", br#"{"passwort":"neues-pw-1"}"#)).status, 200);
    assert_eq!(behandle(&z, &a("POST", "/api/login", "", br#"{"passwort":"geheim-pw-1"}"#)).status, 401);
}

#[test]
fn ereignis_json_reicht_werkzeugschritte_durch() {
    // 21.12.2026: Werkzeugaufrufe als ausklappbare Zeile im Web-Chat.
    let mut e = ev(1);
    let ohne = ereignis_json(&e);
    assert!(ohne.get("schritte").is_none(), "ohne Schritte kein Feld: {ohne}");
    e.schritte = serde_json::json!([
        {"werkzeug": "read_file", "text": "3 Zeilen", "dauer_ms": 5, "weg": "nativ"}
    ]);
    let mit = ereignis_json(&e);
    assert_eq!(mit["schritte"][0]["werkzeug"], "read_file");
    assert_eq!(mit["schritte"][0]["dauer_ms"], 5);
    assert_eq!(mit["schritte"][0]["weg"], "nativ");
}
