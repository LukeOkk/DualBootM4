#!/bin/bash
# SPDX-License-Identifier: MIT
# DualBootM4 (beta): pone los drivers de Windows en el disco externo, desde macOS.
#   bash instalar.command             pone los drivers
#   bash instalar.command --ensayo    lo hace todo sin escribir en el disco
cd "$(dirname "$0")" || exit 1
export PATH=/opt/homebrew/bin:/usr/bin:/bin:/usr/sbin:/sbin
PY=/usr/bin/python3
parar() { echo; echo "PARADO: $1"; exit 1; }
ENSAYO=0; [ "$1" = "--ensayo" ] && ENSAYO=1

echo "DualBootM4 · drivers de Windows 11 ARM64 para el Mac mini M4 (beta)"; echo
[ "$(sysctl -n hw.model)" = "Mac16,10" ] || parar "este paquete es solo para el Mac mini M4 (Mac16,10)."
shasum -a 256 -c SHA256SUMS >/dev/null 2>&1 || parar "falta algún archivo o está dañado: vuelve a descargar el paquete."
"$PY" -c 'import sys; sys.exit(sys.version_info < (3, 9))' 2>/dev/null || parar "falta Python. Ejecuta: xcode-select --install"
for t in qemu-system-aarch64 qemu-img wimlib-imagex mformat mcopy; do
    command -v "$t" >/dev/null || parar "falta $t. Con Homebrew: brew install qemu wimlib mtools"
done

# 1. El disco: nunca se elige por /dev/diskN, sino por su número de serie.
DISCOS=$("$PY" -I poner_drivers.py --lista) || parar "no pude leer los discos."
[ -n "$DISCOS" ] || parar "no veo un disco externo NVMe con Windows instalado por este proyecto."
if [ "$(printf '%s\n' "$DISCOS" | wc -l)" -gt 1 ]; then
    echo "Discos externos con Windows:"; printf '%s\n' "$DISCOS" | awk -F'\t' '{print "  " NR ") " $2 ", " $3 " GB, serie " $1}'
    read -r -p "Número del disco: " N; case "$N" in ''|*[!0-9]*) parar "no elegiste disco.";; esac
    DISCOS=$(printf '%s\n' "$DISCOS" | sed -n "${N}p"); [ -n "$DISCOS" ] || parar "ese número no está en la lista."
fi
SERIE=$(printf '%s' "$DISCOS" | cut -f1); echo "Disco: $(printf '%s' "$DISCOS" | cut -f2), $(printf '%s' "$DISCOS" | cut -f3) GB"

# 2. La ISO de Windows 11 ARM64: solo se usa su WinPE para copiar los archivos.
ISO=""
for v in /Volumes/*; do [ -f "$v/sources/boot.wim" ] && [ -f "$v/efi/boot/bootaa64.efi" ] && ISO="$v"; done
if [ -z "$ISO" ]; then
    read -r -p "Arrastra aquí la ISO de Windows 11 ARM64 y pulsa Intro: " F
    F=$(printf '%s' "$F" | sed -e 's/^ *//' -e 's/ *$//' -e 's/\\\(.\)/\1/g'); [ -f "$F" ] || parar "no encuentro ese archivo."
    ISO=$(hdiutil attach -readonly -nobrowse "$F" | sed -n 's/.*\(\/Volumes\/.*\)$/\1/p' | tail -1)
    [ -f "$ISO/sources/boot.wim" ] && [ -f "$ISO/efi/boot/bootaa64.efi" ] || parar "esa ISO no es de Windows 11 ARM64."
fi
echo "Windows: $ISO"

# 3. El driver de GPU y Python para Windows están publicados aparte: se descargan y se comprueban.
bajar() (
    # nombre, archivo esperado, carpeta dentro de DBM, dirección, SHA-256
    temp=$(mktemp -d ./pieza.XXXXXXXX) || parar "no pude preparar la descarga."
    trap 'rm -rf "$temp"' EXIT
    origen="${4##*/}"
    if [ -f "$origen" ]; then
        cp "$origen" "$temp/archivo.zip" || parar "no pude leer $origen."
    else
        echo "Descargo $1…"
        curl -fL --progress-bar -o "$temp/archivo.zip" "$4" || parar "no pude descargar $1."
    fi
    echo "$5  $temp/archivo.zip" | shasum -a 256 -c - >/dev/null || parar "$1 no coincide con su suma."
    unzip -qo "$temp/archivo.zip" -d "$temp/nuevo" && [ -f "$temp/nuevo/$2" ] || parar "no pude abrir $1."
    mkdir -p "$(dirname "DBM/$3")" || parar "no pude crear la carpeta para $1."
    if [ -e "DBM/$3" ]; then
        mv "DBM/$3" "$temp/anterior" || parar "no pude sustituir $1."
    fi
    if ! mv "$temp/nuevo" "DBM/$3"; then
        if [ -e "$temp/anterior" ]; then
            mv "$temp/anterior" "DBM/$3" || { trap - EXIT; parar "la copia anterior se conserva en $temp/anterior."; }
        fi
        parar "no pude instalar $1."
    fi
)
bajar "el driver de GPU (37 MB)" AppleAgxWddm.sys drivers/8-gpu \
    https://github.com/LukeOkk/DualBootM4/releases/download/v0.2.2.41-gpu/AppleAgxWddm-g16r-0.2.2.41-win-arm64.zip \
    4cf1c6fdc9c5fa7217e1ecb8c67c2ce94261685e84164e85765b1b5195290494 || exit 1
bajar "Python para Windows (11 MB)" python.exe dbm/python \
    https://www.python.org/ftp/python/3.13.17/python-3.13.17-embed-arm64.zip \
    7b58787a047b400edbfcb539aa3cdb4e2ed77bf0f22cae42b7c01cedd7dd6614 || exit 1

# 4. Wi-Fi y Bluetooth: el firmware y la calibración salen de ESTE Mac y no se envían a ningún sitio.
if [ ! -f DBM/firmware/wifi/SHA256SUMS ] || [ ! -f DBM/firmware/bluetooth/SHA256SUMS ]; then
    echo "Preparo el firmware de Wi-Fi y Bluetooth de este Mac…"
    T=$(mktemp -d); S=tools/stage-apple-bcm-wireless-firmware.py; M=tools/make-apple-bcm-wireless-device-manifest.py
    FD=/System/Volumes/Hardware/FactoryData/System/Library/Caches/com.apple.factorydata
    if { "$PY" -I $S stage --board J773g --output "$T/superset" &&
         "$PY" -I $S capture-macos --board J773g --output "$T/otp.json" &&
         "$PY" -I tools/apple_factory_data.py extract --factory-dir "$FD" --output "$T/cal" &&
         "$PY" -I $S resolve --board J773g --superset "$T/superset" --otp "$T/otp.json" --factory-cal "$T/cal" --wifi-cal fdr --output "$T/package" &&
         "$PY" -I $S validate "$T/package/manifest.json" &&
         "$PY" -I $M --package "$T/package" --output "$T/wifi" &&
         "$PY" -I $M --package "$T/package" --output "$T/bluetooth" --device-root '\??\C:\NTASI\wireless-bt'; } >"$T/registro.txt" 2>&1
    then
        rm -rf DBM/firmware && mkdir -p DBM/firmware && mv "$T/wifi" "$T/bluetooth" DBM/firmware/ && rm -rf "$T"
    else
        echo "AVISO: no pude preparar el firmware; Wi-Fi y Bluetooth no funcionarán. Registro: $T/registro.txt"
    fi
fi

# 5. Instalar.
echo
if [ $ENSAYO = 1 ]; then
    echo "ENSAYO: no se escribe nada en el disco. macOS te pedirá tu contraseña para poder leerlo."
    sudo "$PY" -I poner_drivers.py --serie "$SERIE" --iso "$ISO"; RC=$?
else
    echo "Se añadirán los drivers al Windows de ese disco. No se borra nada. Tarda unos 2 minutos: no lo desconectes."
    read -r -p "Escribe SI para seguir: " R; [ "$R" = "SI" ] || parar "no se cambió nada."
    echo "macOS te pedirá tu contraseña para poder escribir en el disco."
    sudo "$PY" -I poner_drivers.py --serie "$SERIE" --confirmar "$SERIE" --iso "$ISO"; RC=$?
fi
echo
if [ $RC = 0 ]; then echo "LISTO."; else echo "NO TERMINÓ (código $RC). Registro: ~/DualBootM4-registros"; fi
exit $RC
