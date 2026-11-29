#!/bin/sh
# shellcheck shell=sh
# Chimera -- Bootkonfiguration: temp_limit setzen (Modul 29).
#
# Warum: Der SoC drosselt bei `temp_limit` (Vorgabe 80/85 Grad C, je Modell).
# Auf dem Pi steht seit mindestens 4.11.2026 `temp_limit=65` unter
# "Overclock" -- eine bewusste Einstellung, die aber zu frueh drosselt:
# gemessen lag das Geraet bei 39 Grad C im Ruhezustand, und die Code-Schwellen
# (Hitze ab 60/70, kritisch ab 80) lagen damit oberhalb der Drosselung.
# **Entscheidung smilez, 29.11.2026: 75 Grad C** -- drosseln, wenn es warm wird,
# nicht schon bei 65.
#
# **Das ist eine Bootdatei.** Ein kaputtes `config.txt` heisst kein Start.
# Darum:
#   - **zeilenweise** arbeiten, nie die Datei neu schreiben. `config.txt` ist
#     mehrzeilig (97 Zeilen, mit Abschnitten und Kommentaren) -- der Text
#     ausserhalb der einen Zeile bleibt Zeichen fuer Zeichen stehen.
#   - **nur aktive Zeilen** zaehlen: `#temp_limit=75` ist ein Kommentar und
#     heisst "der Nutzer will das nicht".
#   - **genau eine** aktive Zeile ersetzen. Stehen mehrere, ist es unklar
#     welche gilt (Firmware nimmt die erste oder die letzte, je Modell) --
#     dann wird nicht angefasst.
#   - **vorher sichern** (`backup_file`, Zeitstempel + Manifest), auch wenn
#     ersetzt statt angehaengt wird.
#   - **nachsehen, nicht glauben**: nach dem Schreiben wird die Datei gelesen.
#
# Zwei Faelle, zwei Vermerke im Manifest:
#   Zeile fehlt            -> anhaengen, `manifest_line` vermerkt `neu:`
#                             (der allgemeine Rueckbau entfernt sie)
#   Zeile steht (anders)   -> Wert ersetzen, `zeile_getauscht` vermerkt die
#                             ALTE Zeile; nur der Rueckbau dieses Moduls
#                             setzt sie wieder ein.
#
# Der Rueckbau stellt genau diese eine Zeile wieder her -- nicht die Datei aus
# der Sicherung, sonst gingen spaetere Aenderungen des Nutzers verloren.

: "${CHIMERA_TEMP_LIMIT:=75}"
BOOTCFG_KEY=temp_limit

# Wo die Bootkonfiguration liegt (Bookworm: /boot/firmware, aelter: /boot).
bootcfg_datei() {
	for _bd_p in /boot/firmware/config.txt /boot/config.txt; do
		[ -f "$(rootpath "$_bd_p")" ] || continue
		printf '%s' "$_bd_p"
		return 0
	done
	return 1
}

# Aktive Zeilen mit dem Schluessel. Ausgabe "<nr>\t<zeile>", eine je Treffer.
# Auskommentierte zaehlen nicht.
bootcfg_zeilen_datei() { # $1 echter Pfad
	[ -f "${1:-}" ] || return 1
	awk -v k="$BOOTCFG_KEY" '
		{ z = $0; sub(/\r$/, "", z) }
		z ~ "^[ \t]*" k "=" { print NR "\t" z }
	' "$1"
}

bootcfg_zeilen() { # $1 Pfad im System
	bootcfg_zeilen_datei "$(rootpath "$1")"
}

# Wert der einen aktiven Zeile, oder leer.
bootcfg_wert() { # $1 "<nr>\t<zeile>"
	_bw_z="${1#*	}"
	printf '%s' "${_bw_z#*=}"
}

# --- Setzen ---------------------------------------------------------------
# rc 0 in Ordnung (auch: nichts zu tun), 1 Befund, 2 abgebrochen.
temp_limit_setzen() {
	_ts_datei="$(bootcfg_datei)" || {
		info "Keine Bootkonfiguration gefunden -- nichts zu tun."
		return 0
	}
	_ts_pfad="$(rootpath "$_ts_datei")"
	_ts_soll="$CHIMERA_TEMP_LIMIT"

	_ts_l="$(bootcfg_zeilen "$_ts_datei")" || {
		err "$_ts_datei nicht lesbar -- nicht angefasst."
		return 2
	}
	_ts_n=0
	[ -z "$_ts_l" ] || _ts_n="$(printf '%s\n' "$_ts_l" | wc -l | tr -d ' ')"
	_ts_erste="$(printf '%s\n' "$_ts_l" | head -n1)"

	case "$_ts_n" in
	0)
		if is_dry_run; then
			info "[wuerde] $_ts_datei ergaenzen um: $BOOTCFG_KEY=$_ts_soll (Sicherung vorher)"
			return 0
		fi
		if ! backup_file "$_ts_pfad"; then
			err "Sicherung von $_ts_datei nicht anlegbar -- nicht angefasst."
			return 2
		fi
		manifest_line "$_ts_pfad" "$BOOTCFG_KEY=$_ts_soll" || {
			# manifest_line sagt selbst, was schiefging.
			return 2
		}
		_ts_art="ergaenzt"
		;;
	1)
		_ts_wert="$(bootcfg_wert "$_ts_erste")"
		if [ "$_ts_wert" = "$_ts_soll" ]; then
			info "$BOOTCFG_KEY=$_ts_soll steht schon in $_ts_datei -- nichts zu tun."
			return 0
		fi
		_ts_nr="${_ts_erste%%	*}"
		_ts_alt="${_ts_erste#*	}"
		if is_dry_run; then
			info "[wuerde] $_ts_datei Zeile $_ts_nr ersetzen: '$_ts_alt' -> '$BOOTCFG_KEY=$_ts_soll'"
			return 0
		fi
		if ! backup_file "$_ts_pfad"; then
			err "Sicherung von $_ts_datei nicht anlegbar -- nicht angefasst."
			return 2
		fi
		# Den alten Wert festhalten, BEVOR geschrieben wird: ohne ihn kann
		# der Rueckbau nur raten.
		manifest_record zeile_getauscht "$_ts_pfad" "alt:$_ts_alt" || {
			err "Alte Zeile nicht festgehalten -- nicht angefasst."
			return 2
		}
		_ts_neu="$(awk -v nr="$_ts_nr" -v k="$BOOTCFG_KEY" -v w="$_ts_soll" '
			NR == nr { print k "=" w; next } { print }
		' "$_ts_pfad")" || {
			err "$_ts_datei nicht lesbar -- nicht angefasst."
			return 2
		}
		if ! printf '%s\n' "$_ts_neu" | write_atomic "$_ts_pfad"; then
			err "$_ts_datei nicht schreibbar."
			return 2
		fi
		_ts_art="ersetzt"
		;;
	*)
		err "$_ts_datei hat $_ts_n aktive '$BOOTCFG_KEY='-Zeilen -- welche gilt, ist nicht zu sagen."
		err "  Deshalb wird nichts angefasst. Gefunden:"
		printf '%s\n' "$_ts_l" | while IFS= read -r _ts_z; do
			info "    Zeile ${_ts_z%%	*}: ${_ts_z#*	}"
		done
		return 2
		;;
	esac

	# Nachsehen, nicht glauben.
	_ts_ist="$(bootcfg_zeilen "$_ts_datei")" || _ts_ist=""
	_ts_ist_n=0
	[ -z "$_ts_ist" ] || _ts_ist_n="$(printf '%s\n' "$_ts_ist" | wc -l | tr -d ' ')"
	if [ "$_ts_ist_n" != 1 ] || [ "$(bootcfg_wert "$_ts_ist")" != "$_ts_soll" ]; then
		err "$_ts_datei liest sich nach dem Schreiben anders als geschrieben."
		err "  erwartet: genau eine Zeile '$BOOTCFG_KEY=$_ts_soll'"
		err "  gelesen:  ${_ts_ist:-nichts}"
		return 1
	fi
	info "$_ts_datei: $BOOTCFG_KEY=$_ts_soll $_ts_art."
	info "Wirksam ab dem naechsten Start (Firmware-Parameter)."
	return 0
}

# --- Rueckbau -------------------------------------------------------------
# rc 0 in Ordnung, 1 Befund, 2 abgebrochen.
temp_limit_rueckbau() {
	_rb_datei="$(bootcfg_datei)" || {
		info "Keine Bootkonfiguration gefunden -- nichts zurueckzubauen."
		return 0
	}
	_rb_pfad="$(rootpath "$_rb_datei")"

	# 1. Ein ersetzter Wert: die alte Zeile kommt genau dorthin zurueck.
	_rb_ersetzt="$(manifest_list_von zeile_getauscht "$CHIMERA_STEP" 2>/dev/null | head -n1)"
	if [ -n "$_rb_ersetzt" ]; then
		_rb_alt="${_rb_ersetzt#*	}"
		_rb_alt="${_rb_alt#alt:}"
		_rb_l="$(bootcfg_zeilen "$_rb_datei")" || _rb_l=""
		_rb_n=0
		[ -z "$_rb_l" ] || _rb_n="$(printf '%s\n' "$_rb_l" | wc -l | tr -d ' ')"
		if [ "$_rb_n" != 1 ]; then
			warn "$_rb_datei hat $_rb_n aktive '$BOOTCFG_KEY='-Zeilen -- Rueckbau uebersprungen."
			return 1
		fi
		_rb_nr="${_rb_l%%	*}"
		if is_dry_run; then
			info "[wuerde] $_rb_datei Zeile $_rb_nr zuruecksetzen auf: $_rb_alt"
			return 0
		fi
		_rb_neu="$(awk -v nr="$_rb_nr" -v alt="$_rb_alt" 'NR == nr { print alt; next } { print }' "$_rb_pfad")" || {
			err "$_rb_datei nicht lesbar."
			return 2
		}
		if ! printf '%s\n' "$_rb_neu" | write_atomic "$_rb_pfad"; then
			err "$_rb_datei nicht schreibbar."
			return 2
		fi
		_rb_ist="$(bootcfg_zeilen "$_rb_datei")" || _rb_ist=""
		if [ "${_rb_ist#*	}" != "$_rb_alt" ]; then
			err "Rueckbau in $_rb_datei nicht bestaetigt (gelesen: ${_rb_ist:-nichts})."
			return 1
		fi
		info "$_rb_datei: Zeile zurueckgesetzt auf '$_rb_alt'."
		return 0
	fi

	# 2. Eine von uns angehaengte Zeile: entfernen.
	_rb_neu_e="$(manifest_list_von zeile "$CHIMERA_STEP" 2>/dev/null | head -n1)"
	if [ -z "$_rb_neu_e" ]; then
		info "Kein Eintrag von $CHIMERA_STEP -- nichts zurueckzubauen."
		return 0
	fi
	_rb_zeile="${_rb_neu_e#*	}"
	_rb_zeile="${_rb_zeile#neu:}"
	_rb_l="$(bootcfg_zeilen "$_rb_datei")" || _rb_l=""
	if [ -z "$_rb_l" ]; then
		info "'$BOOTCFG_KEY=' steht nicht (mehr) in $_rb_datei -- nichts zu tun."
		return 0
	fi
	_rb_nr="${_rb_l%%	*}"
	if is_dry_run; then
		info "[wuerde] $_rb_datei Zeile $_rb_nr entfernen: $_rb_zeile"
		return 0
	fi
	_rb_neu="$(awk -v nr="$_rb_nr" 'NR == nr { next } { print }' "$_rb_pfad")" || return 2
	if ! printf '%s\n' "$_rb_neu" | write_atomic "$_rb_pfad"; then
		err "$_rb_datei nicht schreibbar."
		return 2
	fi
	_rb_ist="$(bootcfg_zeilen "$_rb_datei")" || _rb_ist=""
	if [ -n "$_rb_ist" ]; then
		err "Rueckbau in $_rb_datei nicht bestaetigt (gelesen: $_rb_ist)."
		return 1
	fi
	info "$_rb_datei: '$BOOTCFG_KEY=$CHIMERA_TEMP_LIMIT' entfernt."
	return 0
}
