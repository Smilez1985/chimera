#!/bin/sh
# shellcheck shell=sh
# Chimera -- Kernel-Kommandozeile: PSI einschalten (Modul 28).
#
# Warum: `speicherlage.rs` misst den Speicherdruck ueber
# `/proc/pressure/memory` (PSI). Die Datei gibt es nur, wenn der Kernel mit
# `psi=1` gestartet wurde -- sonst liefert sie nichts, und die Messung faellt
# still auf den Notbehelf (MemAvailable) zurueck. Seit 29.11.2026 steht
# `psi=1` auf dem Pi von Hand in `/boot/firmware/cmdline.txt` (mit Sicherung
# daneben); ein frisch aufgesetztes Geraet hat es nicht. Deshalb dieser
# Schritt.
#
# **Das ist eine Bootdatei.** Ein zerstoertes `cmdline.txt` heisst: kein
# Start, und auf einem Geraet ohne Bildschirm heisst das SD-Karte ausbauen.
# Darum gilt hier:
#   - **nur anhaengen**, nie umschreiben: der bestehende Text bleibt Zeichen
#     fuer Zeichen vorne stehen, `psi=1` kommt hinten dazu. Unbekannte
#     Parameter ignoriert der Kernel -- ein alter Kernel nimmt `psi=1`
#     einfach nicht an, statt nicht zu starten.
#   - **vorher sichern** (`backup_file`, mit Zeitstempel und Manifest-
#     Eintrag), damit der Rueckweg belegt ist und nicht behauptet.
#   - **genau eine Zeile** voraussetzen: hat die Datei mehr, ist sie schon
#     kaputt oder absichtlich anders -- dann wird sie nicht angefasst.
#   - **nachsehen, nicht glauben**: nach dem Schreiben wird die Datei
#     gelesen und gegen den erwarteten Inhalt gehalten.
#   - `--dry-run` zeigt nur, was passieren wuerde.
#
# Der Schritt ist idempotent: steht `psi=1` schon da (etwa von Hand gesetzt),
# passiert nichts und es wird auch nichts gesichert.
#
# Rueckweg: `cmdline_psi_rueckbau` nimmt **nur das Wort** wieder heraus, nicht
# die ganze Datei -- andere Aenderungen des Nutzers bleiben so stehen. Die
# Sicherung bleibt als Datei liegen und wird benannt.

CMDLINE_PSI_WORT="psi=1"

# Wo die Kommandozeile liegt. Bookworm/Raspberry Pi OS: /boot/firmware,
# aeltere Installationen: /boot. Leer = es gibt keine (kein Pi, Container).
cmdline_datei() {
	for _cd_p in /boot/firmware/cmdline.txt /boot/cmdline.txt; do
		[ -f "$(rootpath "$_cd_p")" ] || continue
		printf '%s' "$_cd_p"
		return 0
	done
	return 1
}

# Steht das Wort schon in der Zeile? Wortweise, nicht als Teilstring:
# `nopsi=1` darf nicht als Treffer gelten.
#
# Zwei Varianten, weil der Rueckbau den Pfad aus dem Manifest bekommt und
# der ist bereits aufgeloest: `cmdline_hat_psi` nimmt einen Systempfad und
# haengt die Wurzel an, `cmdline_psi_in_datei` nimmt einen echten Pfad.
# Beides in einer Funktion zu vermischen hiesse, die Wurzel zweimal
# anzuhaengen ($R$R/boot/...) -- im Test faellt das auf, auf dem Geraet
# waere die Wurzel leer und es fiele nie auf.
cmdline_psi_in_datei() { # $1 echter Pfad
	[ -f "${1:-}" ] || return 1
	tr ' \t' '\n\n' <"$1" | grep -qx "$CMDLINE_PSI_WORT"
}

cmdline_hat_psi() { # $1 Pfad im System (wird ueber rootpath aufgeloest)
	[ -n "${1:-}" ] || return 1
	cmdline_psi_in_datei "$(rootpath "$1")"
}

# Die eine Zeile der Datei, ohne Zeilenende. Leer + rc 1, wenn die Datei
# fehlt oder mehr als eine (nicht-leere) Zeile hat.
cmdline_zeile_datei() { # $1 echter Pfad
	[ -f "${1:-}" ] || return 1
	[ "$(grep -c . "$1" 2>/dev/null || true)" = 1 ] || return 1
	awk 'NF { sub(/\r$/, ""); print }' "$1"
}

cmdline_zeile() { # $1 Pfad im System
	cmdline_zeile_datei "$(rootpath "$1")"
}

# --- Einrichten -----------------------------------------------------------
# rc 0 in Ordnung (auch: nichts zu tun), 1 Befund, 2 abgebrochen.
cmdline_psi_einrichten() {
	_ei_datei="$(cmdline_datei)" || {
		info "Keine Kernel-Kommandozeile gefunden -- nichts zu tun."
		return 0
	}
	if cmdline_hat_psi "$_ei_datei"; then
		info "$CMDLINE_PSI_WORT steht schon in $_ei_datei -- nichts zu tun."
		return 0
	fi

	_ei_alt="$(cmdline_zeile "$_ei_datei")" || {
		err "$_ei_datei hat nicht genau eine Zeile -- wird nicht angefasst."
		err "  (Eine Bootdatei mit mehreren Zeilen ist schon beschaedigt oder"
		err "   absichtlich anders; raten waere hier das Schlechteste.)"
		return 2
	}
	if [ -z "$_ei_alt" ]; then
		err "$_ei_datei ist leer -- wird nicht angefasst."
		return 2
	fi
	_ei_neu="$_ei_alt $CMDLINE_PSI_WORT"

	if is_dry_run; then
		info "[wuerde] $_ei_datei um '$CMDLINE_PSI_WORT' ergaenzen (Sicherung vorher)"
		return 0
	fi

	# Sicherung mit Zeitstempel, im Manifest festgehalten (Rueckbau-Nachweis).
	if ! backup_file "$(rootpath "$_ei_datei")"; then
		err "Sicherung von $_ei_datei nicht anlegbar -- nicht angefasst."
		return 2
	fi

	_ei_pfad="$(rootpath "$_ei_datei")"
	if ! printf '%s\n' "$_ei_neu" | write_atomic "$_ei_pfad"; then
		err "$_ei_datei nicht schreibbar."
		return 2
	fi

	# Nachsehen, nicht glauben: genau eine Zeile, der alte Anfang unveraendert,
	# das Wort am Ende.
	_ei_ist="$(cmdline_zeile "$_ei_datei")" || _ei_ist=""
	if [ "$_ei_ist" != "$_ei_neu" ]; then
		err "$_ei_datei liest sich nach dem Schreiben anders als geschrieben."
		err "  erwartet: $_ei_neu"
		err "  gelesen:  ${_ei_ist:-nichts}"
		err "  Die Sicherung daneben ist der Rueckweg."
		return 1
	fi
	case "$_ei_ist" in
	"$_ei_alt "*) : ;;
	*) err "$_ei_datei beginnt nicht mehr mit dem alten Inhalt -- Rueckweg: Sicherung."
	   return 1 ;;
	esac
	info "$_ei_datei: '$CMDLINE_PSI_WORT' ergaenzt."
	info "Wirksam ab dem naechsten Start (PSI ist eine Startoption)."
	return 0
}

# --- Rueckbau -------------------------------------------------------------
# Nimmt nur das Wort heraus. rc 0 in Ordnung, 1 Befund, 2 abgebrochen.
cmdline_psi_rueckbau() {
	_rb_beleg="$(manifest_list_von sicherung "$CHIMERA_STEP" 2>/dev/null | head -n1)"
	if [ -z "$_rb_beleg" ]; then
		info "Kein Sicherungs-Eintrag von $CHIMERA_STEP -- nichts zurueckzubauen."
		return 0
	fi
	_rb_sicherung="${_rb_beleg%%	*}"
	_rb_orig="${_rb_beleg#*	}"

	if [ ! -f "$_rb_orig" ]; then
		warn "Datei nicht mehr da: $_rb_orig (Sicherung: $_rb_sicherung)"
		return 0
	fi
	if ! cmdline_psi_in_datei "$_rb_orig"; then
		info "$CMDLINE_PSI_WORT steht nicht (mehr) in $_rb_orig -- nichts zu tun."
		return 0
	fi

	_rb_alt="$(cmdline_zeile_datei "$_rb_orig")" || {
		err "$_rb_orig hat nicht genau eine Zeile -- wird nicht angefasst."
		err "  Rueckweg von Hand: $_rb_sicherung nach $_rb_orig kopieren."
		return 2
	}
	# Wortweise entfernen: jedes Feld, das genau das Wort ist, faellt weg.
	_rb_neu="$(printf '%s\n' "$_rb_alt" | tr ' ' '\n' |
		awk -v w="$CMDLINE_PSI_WORT" '$0 != w' | paste -sd' ' -)"
	if [ -z "$_rb_neu" ]; then
		err "$_rb_orig waere danach leer -- nicht angefasst."
		return 2
	fi

	if is_dry_run; then
		info "[wuerde] '$CMDLINE_PSI_WORT' aus $_rb_orig entfernen"
		return 0
	fi
	if ! printf '%s\n' "$_rb_neu" | write_atomic "$_rb_orig"; then
		err "$_rb_orig nicht schreibbar."
		return 2
	fi
	_rb_ist="$(cmdline_zeile_datei "$_rb_orig")" || _rb_ist=""
	if [ "$_rb_ist" != "$_rb_neu" ] || cmdline_psi_in_datei "$_rb_orig"; then
		err "Rueckbau in $_rb_orig nicht bestaetigt."
		err "  Sicherung: $_rb_sicherung"
		return 1
	fi
	info "$_rb_orig: '$CMDLINE_PSI_WORT' entfernt (wirksam ab dem naechsten Start)."
	info "Sicherung bleibt liegen: $_rb_sicherung"
	return 0
}
