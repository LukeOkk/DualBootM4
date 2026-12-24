#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-only
#
# j773g-1tr.sh: enrola la Stage 1 de aura para el volumen stub del Mac mini M4 (J773g), desde
# el recoveryOS emparejado con ese stub (1TR). Plantilla: tools/j773g/j773g_stage1.py kit
# escribe los valores de abajo; el guion se niega a correr con la plantilla sin rellenar.
#
#   bash /Volumes/<stub>/aura-j773g/j773g-1tr.sh --check     solo comprobaciones
#   bash /Volumes/<stub>/aura-j773g/j773g-1tr.sh             comprobaciones y enrolamiento
#   bash /Volumes/<stub>/aura-j773g/j773g-1tr.sh --disable   vuelve el stub a Seguridad total
#
# Hace lo mismo que el paso 2 de aurora-installer (Recovery: BootSelection.swift,
# RecoveryActions.swift): `bputil -nc -v <grupo del stub>` (Seguridad permisiva y Kernel CTRR
# apagado, SOLO para el grupo de volúmenes del stub) y `kmutil configure-boot -c <objeto>
# --compress -v <volumen System del stub>`. No toca el disco de arranque por defecto (no
# ejecuta bless ni nvram): lo dejó elegido el instalador desde macOS.
#
# recoveryOS tiene bash 3.2 y pocas herramientas: este guion usa solo builtins de bash y md5,
# sed, tee, date, sync, script, diskutil, bputil y kmutil (docs/recovery-enroll.md).

STUB_GROUP='@STUB_GROUP@'
STUB_SYSTEM='@STUB_SYSTEM@'
STUB_LABEL='@STUB_LABEL@'
ESP_PARTUUID='@ESP_PARTUUID@'
OBJ_MD5='@OBJ_MD5@'
KCRZ='@KCRZ@'
STAGE2_PATH='@STAGE2_PATH@'

MODE=enroll
case "${1:-}" in
    "") ;;
    --check) MODE=check ;;
    --disable) MODE=disable ;;
    -h|--help)
        echo "uso: bash j773g-1tr.sh [--check | --disable]"
        exit 0 ;;
    *) echo "opción desconocida: $1 (uso: bash j773g-1tr.sh [--check | --disable])"; exit 2 ;;
esac

case "$STUB_GROUP$STUB_SYSTEM$STUB_LABEL$ESP_PARTUUID$OBJ_MD5$KCRZ" in
    *@*)
        echo "PARADO: plantilla sin rellenar: usa la copia que j773g_stage1.py kit dejó en el stub."
        echo "No se cambió nada."
        exit 1 ;;
esac

case "$0" in
    */*) DIR="${0%/*}" ;;
    *) DIR=. ;;
esac
DIR=$(cd "$DIR" && pwd)
OBJ="$DIR/stage1-j773g.macho"
# recoveryOS monta el volumen del stub en solo lectura (2026-12-11: `script` no pudo abrir el
# registro y bputil no llegó a correr). El registro va a /tmp y, al salir, se copia a la ESP
# del proyecto (aurora/j773g/1tr-logs/) para leerlo luego desde macOS.
LOG="${TMPDIR:-/tmp}/j773g-1tr.log"
BP="${TMPDIR:-/tmp}/j773g-1tr-bputil.txt"
echo "=== j773g-1tr.sh $MODE $(date)" >> "$LOG"

save_log() {
    local info dev mnt here=0 dest
    info=$(diskutil info "$ESP_PARTUUID" 2>/dev/null)
    dev=$(echo "$info" | sed -n 's/^ *Device Identifier: *//p' | sed -n '1p')
    mnt=$(echo "$info" | sed -n 's/^ *Mount Point: *//p' | sed -n '1p')
    [ -n "$dev" ] || return 0
    if [ -z "$mnt" ]; then
        diskutil mount "$dev" > /dev/null 2>&1 && here=1
        mnt=$(diskutil info "$dev" 2>/dev/null | sed -n 's/^ *Mount Point: *//p' | sed -n '1p')
    fi
    if [ -n "$mnt" ] && [ -d "$mnt" ]; then
        dest="$mnt/aurora/j773g/1tr-logs"
        if mkdir -p "$dest" 2>/dev/null; then
            cp "$LOG" "$dest/j773g-1tr-$(date +%Y%m%d-%H%M%S)-$MODE.log" 2>/dev/null
            [ -f "$BP" ] && cp "$BP" "$dest/" 2>/dev/null
        fi
        sync
    fi
    [ $here = 1 ] && diskutil unmount "$dev" > /dev/null 2>&1
    return 0
}
trap save_log EXIT

CHANGED=""
say() { echo "$*" | tee -a "$LOG"; }
fail() {
    say ""
    say "PARADO: $*"
    if [ -z "$CHANGED" ]; then
        say "No se cambió nada. Registro: $LOG"
    else
        say "Ya cambió: $CHANGED. Para volver a macOS: botón de encendido pulsado y Macintosh HD. Registro: $LOG"
    fi
    sync
    exit 1
}
# Busca un texto fijo en un archivo, sin grep.
has() { [ -n "$(sed -n "/$1/p" "$2")" ]; }
field() { echo "$2" | sed -n "s/^ *$1: *//p" | sed -n '1p'; }

say "== Comprobaciones (todavía no cambia nada)"

# 1. El volumen System del stub, por su UUID, con su grupo y su nombre.
info=$(diskutil info "$STUB_SYSTEM" 2>&1)
group=$(field "APFS Volume Group" "$info")
name=$(field "Volume Name" "$info")
mnt=$(field "Mount Point" "$info")
[ "$group" = "$STUB_GROUP" ] ||
    fail "el volumen $STUB_SYSTEM no está o no es del grupo $STUB_GROUP (diskutil dice: '$group')."
[ "$name" = "$STUB_LABEL" ] || fail "el volumen $STUB_SYSTEM se llama '$name', no '$STUB_LABEL'."
if [ -z "$mnt" ] || [ ! -d "$mnt" ]; then
    diskutil mount "$(field "Device Identifier" "$info")" >> "$LOG" 2>&1
    info=$(diskutil info "$STUB_SYSTEM" 2>&1)
    mnt=$(field "Mount Point" "$info")
fi
[ -n "$mnt" ] && [ -d "$mnt" ] || fail "no se pudo montar el volumen $STUB_LABEL ($STUB_SYSTEM)."
say "  ok  stub $STUB_LABEL montado en $mnt, grupo $STUB_GROUP"

if [ "$MODE" != disable ]; then
    # 2. El objeto de arranque: MD5 y lo que kmutil registrará.
    [ -f "$OBJ" ] || fail "falta $OBJ."
    [ "$(md5 -q "$OBJ")" = "$OBJ_MD5" ] || fail "el MD5 de $OBJ no es $OBJ_MD5 (copia dañada)."
    say "  ok  $OBJ, MD5 $OBJ_MD5"
    props=$(kmutil inspect -z -B "$OBJ" --show-mach-boot-properties 2>&1)
    echo "$props" >> "$LOG"
    kcbz=$(echo "$props" | sed -n 's/^.*kcbz *: *//p' | sed -n '1p')
    kcrz=$(echo "$props" | sed -n 's/^.*kcrz *: *//p' | sed -n '1p')
    [ "$kcbz" = 0 ] || fail "kmutil dice kcbz '$kcbz' (debe ser 0, o iBoot arrancaría SPTM)."
    if [ -n "$kcrz" ] && [ "$((kcrz))" != "$KCRZ" ]; then
        fail "kmutil dice kcrz $kcrz; este objeto acolchado debe dar $KCRZ."
    fi
    say "  ok  kcbz 0, kcrz ${kcrz:-?} (esperado $KCRZ)"

    # 3. La ESP del proyecto (solo aviso: la Stage 2 se puede copiar luego desde macOS).
    einfo=$(diskutil info "$ESP_PARTUUID" 2>&1)
    emnt=$(field "Mount Point" "$einfo")
    mounted_here=0
    if [ "$(field "Partition Type" "$einfo")" != EFI ]; then
        say "  AVISO: no hay partición EFI con PARTUUID $ESP_PARTUUID; Stage 1 busca ahí la Stage 2."
    else
        edev=$(field "Device Identifier" "$einfo")
        if [ -z "$emnt" ] && [ -n "$edev" ]; then
            # diskutil mount wants the device, not a lowercase PARTUUID
            diskutil mount readOnly "$edev" >> "$LOG" 2>&1 && mounted_here=1
            einfo=$(diskutil info "$edev" 2>&1)
            emnt=$(field "Mount Point" "$einfo")
        fi
        ename=$(field "Volume Name" "$einfo")
        if [ "$ename" != J773GESP ]; then
            say "  AVISO: la ESP $ESP_PARTUUID se llama '$ename', no J773GESP."
        elif [ -n "$emnt" ] && [ -f "$emnt/$STAGE2_PATH" ]; then
            say "  ok  ESP J773GESP ($ESP_PARTUUID) tiene $STAGE2_PATH"
        else
            say "  AVISO: la ESP J773GESP no tiene $STAGE2_PATH todavía: cópiala desde macOS"
            say "         antes de probar el arranque (make-esp-stage2.sh; docs/j773g-install.md)."
        fi
        [ $mounted_here = 1 ] && diskutil unmount "$edev" >> "$LOG" 2>&1
    fi
fi

# 4. Que esto sea el 1TR emparejado con el stub.
bputil -d -v "$STUB_GROUP" > "$BP" 2>&1
tee -a "$LOG" < "$BP" > /dev/null
if has "Can't get local policy" "$BP" || has 'Failed to obtain values' "$BP"; then
    say "  bputil: $(sed -n '1,2p' "$BP")"
    fail "$STUB_LABEL todavía no tiene política de arranque (esto no dice si estás en 1TR o no). Haz una foto y vuelve a macOS."
fi
has '[Oo]ne [Tt]rue [Rr]ecovery[Oo][Ss]' "$BP" ||
    fail "esto no es 1TR. Apaga, mantén pulsado el botón de encendido hasta 'Cargando opciones de arranque' y elige $STUB_LABEL."
if has ': *Unpaired' "$BP" || has ': *Not Paired' "$BP" || ! has ': *Paired' "$BP"; then
    fail "este recoveryOS no está emparejado con $STUB_LABEL. Usa Apagar (no Reiniciar), mantén pulsado el botón y elige $STUB_LABEL. Si se repite, haz una foto."
fi
say "  ok  1TR emparejado con $STUB_LABEL"

need_bputil=1
if has 'Kernel CTRR Status: *Disabled' "$BP"; then
    need_bputil=0
    say "  ok  Kernel CTRR ya está desactivado para el stub"
fi

if [ "$MODE" = check ]; then
    say ""
    say "Todo en orden (--check). No se cambió nada."
    sync
    exit 0
fi

run_logged() {
    if command -v script > /dev/null 2>&1; then
        script -q -a "$LOG" "$@"
    else
        "$@"
    fi
}

if [ "$MODE" = disable ]; then
    say ""
    say "Se va a ejecutar: bputil -f -v $STUB_GROUP (Seguridad total para el stub: deja de"
    say "arrancar aura; macOS no cambia)."
    read -r -p "Escribe DESACTIVAR para seguir: " answer
    echo "respuesta: $answer" >> "$LOG"
    [ "$answer" = DESACTIVAR ] || fail "no confirmado"
    run_logged bputil -f -v "$STUB_GROUP"
    rc=$?
    say "bputil terminó con $rc"
    sync
    exit $rc
fi

say ""
say "Se va a ejecutar, solo para el stub $STUB_LABEL (grupo $STUB_GROUP):"
[ $need_bputil = 1 ] && say "  bputil -nc -v $STUB_GROUP"
say "  kmutil configure-boot -c $OBJ --compress -v $mnt"
say "macOS no se toca: para entrar, botón de encendido pulsado y elegir Macintosh HD."
read -r -p "Escribe ENROLAR para seguir: " answer
echo "respuesta: $answer" >> "$LOG"
[ "$answer" = ENROLAR ] || fail "no confirmado"

if [ $need_bputil = 1 ]; then
    say ""
    say "== bputil: pide un usuario administrador de este Mac (dueño) y su contraseña."
    run_logged bputil -nc -v "$STUB_GROUP"
    rc=$?
    say "bputil terminó con $rc"
    [ $rc = 0 ] || fail "bputil falló ($rc). Si dice 'pairing (17)', sal y entra de nuevo eligiendo $STUB_LABEL."
    CHANGED="la política del stub (bputil -nc: Seguridad permisiva, Kernel CTRR apagado)"
    bputil -d -v "$STUB_GROUP" > "$BP" 2>&1
    tee -a "$LOG" < "$BP" > /dev/null
    has 'Kernel CTRR Status: *Disabled' "$BP" ||
        fail "tras bputil, Kernel CTRR no figura como desactivado; revisa el registro."
    say "  ok  Seguridad permisiva y Kernel CTRR desactivado para el stub"
fi

say ""
say "== kmutil: pide la contraseña del dueño y puede preguntar qué instalación: elige $STUB_LABEL."
run_logged kmutil configure-boot -c "$OBJ" --compress -v "$mnt"
rc=$?
say "kmutil terminó con $rc"
sync
[ $rc = 0 ] || fail "kmutil falló ($rc); normalmente deja el estado anterior. Registro: $LOG"
bputil -d -v "$STUB_GROUP" >> "$LOG" 2>&1
say ""
say "LISTO. Apaga (menú Apple > Apagar) y enciende con una pulsación corta: el Mac se queda"
say "esperando al portátil Linux conectado por USB. Para entrar en macOS: mantén pulsado el"
say "botón de encendido y elige Macintosh HD."
sync
exit 0
