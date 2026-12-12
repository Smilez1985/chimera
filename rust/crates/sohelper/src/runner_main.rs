// Einstieg des BEFEHLSLAEUFERS (smilez, 12.12.2026: „Es muessen bei 3
// Diensten auch 3 binarys sein").
//
// Warum eine eigene Datei und nicht derselbe Pfad wie `chimera-sohelper`:
// Zwei `[[bin]]`-Einträge mit **einem** `path` baut Cargo nur EINMAL — beide
// Ziele teilen sich das Artefakt, und die Feature-Gates fallen still weg
// (gemessen: beide Dateien md5-gleich, known_hosts im Runner). Eine eigene
// Einstiegsdatei macht aus jedem Ziel ein eigenes Crate-Root.
//
// Der Quelltext ist derselbe; WAS daraus kompiliert wird, entscheidet das
// Feature `laeufer` — der Schlüssel-Code (`ssh.rs`) ist im Runner nicht
// enthalten, nicht nur gesperrt.
include!("main.rs");
