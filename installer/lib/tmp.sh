#!/bin/sh
# shellcheck shell=sh
# Chimera -- /tmp-Deckel (Modul 26).
#
# Entscheidung smilez, 27.11.2026: *"/tmp hoechstens 128 MB"*.
#
# Warum ueberhaupt: auf dem Pi ist /tmp eine tmpfs mit **8,2 GiB** Obergrenze
# auf einem Geraet mit **462 MiB** RAM. Ein einzelner Fehlgriff (ein Programm,
# das in /tmp schreibt, bis es nicht mehr geht) fuellt damit erst den RAM und
# dann die Auslagerung -- der OOM-Killer trifft dann irgendwen, nicht den
# Verursacher.
#
# **Gemessen (27.11.2026, Pi):** eine tmpfs mit `size=128M` nimmt genau
# 128 MiB auf; der naechste Schreibversuch endet mit ENOSPC (dd blieb bei
# 134 217 728 Byte stehen). `size=` begrenzt die Dateigroesse, **nicht** die
# Lage der Seiten -- "was drueber geht, geht in den Swap" ist mit tmpfs nicht
# zu haben. Deshalb ist das hier ein **harter** Deckel; smilez hat ihn nach
# dieser Messung bewusst so gewaehlt (Variante "hart 128M").
#
# Was hier passiert:
#   1. die fstab-Zeile fuer /tmp (nur wenn sie eine tmpfs ist) bekommt
#      `size=<N>M`, alle anderen Optionen bleiben,
#   2. die alte Zeile steht im Manifest (Rueckbau),
#   3. `mount -o remount,size=<N>M /tmp` wirkt sofort (kein Neustart),
#   4. nachgesehen wird in /proc/mounts -- nicht geglaubt, sondern gelesen.
#
# Ist /tmp **keine** tmpfs (z. B. auf der Karte), wird nichts angefasst: einen
# tmpfs anzulegen ist nicht unsere Aufgabe, und ein /tmp auf der Karte ist
# eine gueltige Entscheidung des Nutzers.
#
# Logik hier, pruefbar ohne Hardware (tests/test-tmp.sh): Systemdateien ueber
# rootpath, `mount` als Aufruf, den ein Test ersetzt.

: "${CHIMERA_TMP_MB:=128}"
TMP_FSTAB=/etc/fstab
TMP_PUNKT=/tmp

# Die fstab-Zeile fuer /tmp, wenn sie eine tmpfs ist. Ausgabe "<nr>\t<zeile>".
tmp_zeile() {
	_tz_f="$(rootpath "$TMP_FSTAB")"
	[ -f "$_tz_f" ] || return 1
	awk -v p="$TMP_PUNKT" '
		$1 !~ /^#/ && $2 == p && $3 == "tmpfs" { print NR "\t" $0; exit }
	' "$_tz_f"
}

# Groesse in Bytes aus einem fstab-Optionsfeld, oder leer.
# Versteht size=128M, size=131072k, size=134217728.
tmp_groesse_bytes() {
	printf '%s' "${1:-}" | tr ',' '\n' | awk -F= '
		$1 == "size" {
			v = $2; u = ""
			if (v ~ /[kKmMgG]$/) { u = substr(v, length(v), 1); v = substr(v, 1, length(v) - 1) }
			if (v !~ /^[0-9]+$/) next
			if (u ~ /[kK]/) v = v * 1024
			else if (u ~ /[mM]/) v = v * 1024 * 1024
			else if (u ~ /[gG]/) v = v * 1024 * 1024 * 1024
			printf "%.0f", v
			exit
		}'
}

# Groesse, die /tmp laut /proc/mounts hat (in Bytes), oder leer.
tmp_ist_bytes() {
	_ti_f="$(rootpath /proc/mounts)"
	[ -f "$_ti_f" ] || return 1
	_ti_o="$(awk -v p="$TMP_PUNKT" '$1 !~ /^#/ && $2 == p { print $4; exit }' "$_ti_f" 2>/dev/null)"
	[ -n "$_ti_o" ] || return 1
	tmp_groesse_bytes "$_ti_o"
}

# --- Einrichten -----------------------------------------------------------
tmp_deckel_einrichten() {
	_de_soll=$((CHIMERA_TMP_MB * 1024 * 1024))

	_de_z="$(tmp_zeile)" || true
	if [ -z "$_de_z" ]; then
		info "/tmp ist keine tmpfs -- es gibt nichts zu deckeln (nicht angefasst)."
		return 0
	fi
	_de_nr="${_de_z%%	*}"
	_de_alt="${_de_z#*	}"
	_de_opt="$(printf '%s\n' "$_de_alt" | awk '{ print $4 }')"
	_de_ist="$(tmp_groesse_bytes "$_de_opt")"

	if [ -n "$_de_ist" ] && [ "$_de_ist" -eq "$_de_soll" ]; then
		info "/tmp ist schon auf ${CHIMERA_TMP_MB} MiB gedeckelt -- nichts zu tun."
		return 0
	fi

	info "fstab: /tmp von '${_de_ist:-ohne Grenze}' auf ${CHIMERA_TMP_MB} MiB (${_de_soll} Bytes)"
	if is_dry_run; then
		info "[wuerde] fstab-Zeile ${_de_nr} aendern und /tmp neu einhaengen"
		return 0
	fi

	if ! manifest_record fstab "$TMP_FSTAB" "$_de_alt"; then
		warn "Die alte Zeile steht nicht im Manifest -- ein Rueckbau waere nicht moeglich."
	fi

	# Ersetzen statt neu bauen: alle anderen Optionen (nodev, nosuid, mode)
	# bleiben, wo sie stehen. Eine neu getippte Zeile waere eine zweite
	# Wahrheit ueber dieselbe Datei.
	_de_datei="$(rootpath "$TMP_FSTAB")"
	_de_neu="$(awk -v nr="$_de_nr" -v gr="$CHIMERA_TMP_MB" '
		NR == nr {
			if ($4 ~ /(^|,)size=/) sub(/size=[^,]*/, "size=" gr "M", $4)
			else $4 = $4 ",size=" gr "M"
		}
		{ print }
	' "$_de_datei")" || {
		err "fstab nicht lesbar: $TMP_FSTAB"
		return 2
	}
	printf '%s\n' "$_de_neu" >"$_de_datei.neu" || { err "fstab nicht schreibbar"; return 2; }
	mv -f "$_de_datei.neu" "$_de_datei" || { err "fstab nicht ersetzbar"; return 2; }
	info "fstab-Zeile ${_de_nr} geaendert."

	# Sofort wirken, ohne Neustart. Ein verkleinertes Remount ist erlaubt;
	# bereits geschriebene Dateien bleiben (nur neue Schreiber treffen die
	# Grenze).
	if is_dry_run; then
		info "[wuerde] mount -o remount,size=${CHIMERA_TMP_MB}M $TMP_PUNKT"
		return 0
	fi
	if ! mount -o "remount,size=${CHIMERA_TMP_MB}M" "$TMP_PUNKT" 2>/dev/null; then
		err "mount -o remount,size=${CHIMERA_TMP_MB}M $TMP_PUNKT ist gescheitert."
		err "  Die fstab ist geaendert; beim naechsten Start gilt der Deckel."
		return 1
	fi

	# Nachsehen, nicht glauben (Regel: stiller Erfolg ist die gefaehrlichste
	# Fehlerart). /proc/mounts ist die Wahrheit des laufenden Systems.
	_de_jetzt="$(tmp_ist_bytes)" || true
	if [ "$_de_jetzt" != "$_de_soll" ]; then
		err "/tmp meldet ${_de_jetzt:-nichts} Bytes statt ${_de_soll} -- Deckel nicht wirksam."
		return 1
	fi
	info "/proc/mounts: /tmp ist auf ${CHIMERA_TMP_MB} MiB (${_de_soll} Bytes)."
	return 0
}

# --- Rueckbau -------------------------------------------------------------
# Stellt die alte fstab-Zeile wieder her und haengt /tmp neu ein. Ohne
# Manifest-Eintrag bleibt alles, wie es ist -- und das wird gesagt.
tmp_deckel_rueckbau() {
	_rb_alt="$(manifest_list_von fstab "$CHIMERA_STEP" | cut -f2 | head -n1)"
	if [ -z "$_rb_alt" ]; then
		info "Kein Deckel im Manifest -- nichts zurueckzubauen."
		return 0
	fi
	_rb_z="$(tmp_zeile)" || true
	if [ -z "$_rb_z" ]; then
		warn "/tmp ist keine tmpfs mehr -- die Zeile wird nicht zurueckgeschrieben."
		return 1
	fi
	_rb_nr="${_rb_z%%	*}"
	_rb_datei="$(rootpath "$TMP_FSTAB")"
	if is_dry_run; then
		info "[wuerde] fstab-Zeile ${_rb_nr} zuruecksetzen: $_rb_alt"
		return 0
	fi
	_rb_neu="$(awk -v nr="$_rb_nr" -v neu="$_rb_alt" 'NR == nr { print neu; next } { print }' "$_rb_datei")" || return 2
	printf '%s\n' "$_rb_neu" >"$_rb_datei.neu" && mv -f "$_rb_datei.neu" "$_rb_datei" || {
		err "fstab nicht zurueckzuschreiben"; return 2; }
	info "fstab-Zeile ${_rb_nr} zurueckgesetzt."
	# Zum Remount die Groesse im Original-Format ("8423M") -- ein nacktes
	# Byte-Feld liest mount als Bytes, aber ein Mensch soll es wiedererkennen.
	_rb_gr="$(printf '%s\n' "$_rb_alt" | awk '{ print $4 }' | tr ',' '\n' |
		sed -n 's/^size=//p' | head -n1)"
	if [ -n "$_rb_gr" ] && mount -o "remount,size=$_rb_gr" "$TMP_PUNKT" 2>/dev/null; then
		info "/tmp neu einghaengt (${_rb_gr} Bytes)."
	else
		warn "Neueinbindung nicht bestaetigt -- gilt beim naechsten Start."
	fi
	return 0
}
