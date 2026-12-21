#!/bin/bash
# M6 (Tarea 06): Mu ve el Corsair por el túnel USB4/PCIe del trasero 1 y arranca su bootmgfw.
# A mano, con el runner en pausa. Pasos: reinicio -> ANS para la SART (como el runner) -> chainload del
# portador r3 con HDMI + nvme.sart= -> ANS -> túnel (p3 --swap -> p2, p8) -> p9 --entrega (DART de apciec0 en
# identidad sobre la DRAM, tablas en la reserva usb4-dart-identity del perfil, NVMe apagado, registro) ->
# dbm_launch (vigilancia 178 s) + /chosen/aura,usb4-nvme-j773g-v1 -> Mu (J773gUsb4NvmeDxe + NvmExpressDxe).
# Uso: usb4_m6.sh PERFIL.json [boot_max_s]
set -u
PERFIL=$(readlink -f "$1"); BOOT_MAX=${2:-1500}
I=/home/deck/dualbootm4-runner/iterations/20261215-r3-windows-04; LOC=/home/deck/dualbootm4-runner/local/20261215-r3-windows-04
PC=${PC_OVERRIDE:-$I/proxyclient-bundle/proxyclient}; TOOLS=${TOOLS_OVERRIDE:-$I/dbm-tools-bundle/dbm-tools}; DBM=$TOOLS/dbm_proxy.py
PY=/home/deck/dualbootm4-kit/.venv/bin/python; U=/home/deck/dualbootm4-tareas/t06/usb4; P=/home/deck/dualbootm4-tareas/paso-proxy.sh
TUNEL=${TUNEL:-py}; TABLAS=0x10210000000
if [ "$TUNEL" = c ]; then CARRIER=${CARRIER:-/home/deck/dualbootm4-tareas/codex/usb4-m5/aura-proxy.bin}; else CARRIER=${CARRIER:-$LOC/aura-hdmi-bgra.bin}; fi
OUT=/home/deck/dualbootm4-logs/directo/$(date -u +%Y%m%dT%H%M%SZ)-usb4-m6; mkdir -p "$OUT"
log() { echo "$(date -u +%T) $*" | tee -a "$OUT/m6.log"; }
dev() { ls /dev/serial/by-id/usb-Aurora_Silicon_aura_uartproxy_*-if0${1:-0} 2>/dev/null | head -1; }
para() { log "PARO: $*"; exit 1; }
[ -f /home/deck/dualbootm4-runner/PAUSED ] || para "el runner no está en pausa"
[ -s "$PERFIL" ] || para "falta el perfil"
log "salida $OUT, perfil $PERFIL, túnel $TUNEL, portador $CARRIER ($(sha256sum < "$CARRIER" | cut -c1-12))"

# 1. reinicio al residente (se aplica al abrir la conexión siguiente)
D=$(dev); [ -n "$D" ] || para "sin gadget"
timeout 40 $PY $DBM --pc $PC --dev "$D" reboot >> "$OUT/m6.log" 2>&1; sleep 5
t0=$(date +%s); gone=0; poked=0
while [ $(( $(date +%s) - t0 )) -lt 300 ]; do
  if [ -z "$(dev)" ]; then gone=1
  elif [ $gone = 1 ]; then break
  elif [ $poked = 0 ]; then poked=1; (cd $PC && AURADEVICE=$(dev) timeout 20 $PY -c "from aura.j773g_readonly import connect; connect()" >/dev/null 2>&1); fi
  sleep 1
done
[ $gone = 1 ] && [ -n "$(dev)" ] || para "el reinicio no volvió"
sleep 6; D=$(dev); log "residente de vuelta: $(basename "$D")"

# 2. ANS + SART (el residente la necesita para el portador; ANS sigue oculto a Windows)
timeout 120 $PY $DBM --pc $PC --dev "$D" nvme-init > "$OUT/nvme1.log" 2>&1 || para "nvme-init 1: $(tail -1 "$OUT/nvme1.log")"
timeout 120 $PY $DBM --pc $PC --dev "$D" sart --out "$OUT/sart.json" --var "$OUT/sart.var" > "$OUT/sart.log" 2>&1 || para "sart: $(tail -1 "$OUT/sart.log")"
[ -s "$CARRIER" ] || para "falta el portador $CARRIER"
cp "$CARRIER" "$OUT/chainload-image.bin" && cat "$OUT/sart.var" >> "$OUT/chainload-image.bin" || para "no pude montar la imagen"
# HDMI (objetivo 2): aura acepta display=<modo> detrás del binario (payload.c -> display_configure)
[ "${HDMI:-1}" = 1 ] && { printf 'display=%s\n' "${HDMI_MODO:-1920x1080@60}" >> "$OUT/chainload-image.bin"; log "HDMI: display=${HDMI_MODO:-1920x1080@60}"; }
[ $(stat -c %s "$OUT/chainload-image.bin") -gt 1000000 ] || para "imagen de chainload demasiado pequeña"

# 3. chainload del portador con el watchdog armado durante el vector
timeout 40 $PY $DBM --pc $PC --dev "$D" wdt-arm --seconds 178 > "$OUT/wdt-chainload.log" 2>&1 || para "wdt-arm"
( cd $PC && AURADEVICE="$D" PYTHONPATH=$PC timeout 600 $PY tools/chainload.py --stub $I/chainload-stub.bin --raw "$OUT/chainload-image.bin" ) > "$OUT/chainload.log" 2>&1
grep -q "Reloading into stub at" "$OUT/chainload.log" || { timeout 25 $PY $DBM --pc $PC --dev "$D" wdt-off >/dev/null 2>&1; para "chainload sin vector: $(tail -2 "$OUT/chainload.log" | tr '\n' ' ')"; }
t0=$(date +%s)
while [ $(( $(date +%s) - t0 )) -lt 120 ]; do N=$(dev); [ -n "$N" ] && [ "$N" != "$D" ] && break; sleep 1; done
[ -n "$N" ] && [ "$N" != "$D" ] || para "el portador no enumeró"
sleep 4; D=$N; log "portador: $(basename "$D")"
timeout 120 $PY $DBM --pc $PC --dev "$D" nvme-init > "$OUT/nvme2.log" 2>&1 || para "nvme-init 2: $(tail -1 "$OUT/nvme2.log")"

# 4. túnel USB4 -> PCIe -> NVMe y entrega para Mu (todo seguido: la caja cae a USB3 a los ~10 s sin PCIe)
if [ "$TUNEL" = c ]; then
$P usb4-m6c-etapas $U/usb4_m5_etapas.py {out} nvme-check > "$OUT/etapas.txt" 2>&1
S=$(ls -dt /home/deck/dualbootm4-logs/directo/*usb4-m6c-etapas | head -1); cp "$S/salida.log" "$OUT/etapas.log" 2>/dev/null
python3 - "$S/m5.json" "$OUT/usb4-nvme-registro.json" <<'EOP' || para "servicio C sin registro válido ($S)"
import json, sys
m = json.load(open(sys.argv[1])); r = m.get("registro") or {}
assert r.get("ok") and all(e["rc"] == e["i"] for e in m["etapas"]) and len(m["etapas"]) == 10
json.dump({"propiedad": "aura,usb4-nvme-j773g-v1", "hex": r["hex"], "flags": 7, "gpt_ok": True}, open(sys.argv[2], "w"))
EOP
if [ "${MSI:-1}" = 1 ]; then
  $P usb4-m6c-p12 $U/usb4_p12_msi.py {out} > "$OUT/p12.txt" 2>&1
  S2=$(ls -dt /home/deck/dualbootm4-logs/directo/*usb4-m6c-p12 | head -1); grep -a -q -E 'identidad 0..0x7f OK|desplazado 0x60 0..0x1f OK' "$S2/salida.log" || para "MSIMAP sin identidad ($S2)"
  log "MSIMAP OK (MSI_DESPL=${MSI_DESPL:-0})"
fi
log "túnel C y entrega OK: $(grep -a 'USB4: ' "$S/salida.log" | sed 's/.*USB4: //' | tr '\n' ';' | cut -c1-400)"
else
$P usb4-m6-p3 $U/usb4_p3_phy_cio.py {out} --swap > "$OUT/p3.txt" 2>&1
S=$(ls -dt /home/deck/dualbootm4-logs/directo/*usb4-m6-p3 | head -1); grep -a -q 'rc+0xa8 = 0x1000000' "$S/salida.log" || para "p3/p2 sin firmware listo ($S)"
$P usb4-m6-p8 $U/usb4_p8_pcie.py {out} --vigilar 3 > "$OUT/p8.txt" 2>&1
S=$(ls -dt /home/deck/dualbootm4-logs/directo/*usb4-m6-p8 | head -1); grep -a -q "1987:5018" "$S/salida.log" || para "p8 sin NVMe en el bus ($S)"
$P usb4-m6-p10 $U/usb4_p9_nvme.py {out} --entrega $TABLAS > "$OUT/p10.txt" 2>&1
S=$(ls -dt /home/deck/dualbootm4-logs/directo/*usb4-m6-p10 | head -1); [ -s "$S/usb4-nvme-registro.json" ] || para "p9 --entrega sin registro ($S)"
cp "$S/usb4-nvme-registro.json" "$OUT/"; log "túnel y entrega OK: $(grep -a -E '^(GPT|registro)' "$S/salida.log" | cut -c1-160 | tr '\n' ' ')"
fi

# 5. Mu + Windows del Corsair bajo el HV de aura, con vigilancia
G=$(dev 2); [ -n "$G" ] || para "sin if02 para la serie del invitado"
cat > "$OUT/launch-spec.json" <<EOS
{"ram_patches": [], "log": "$OUT/ram-patches.jsonl",
 "vigil": {"period_s": 178, "feed_every_s": 40, "answer_s": 30, "log": "$OUT/vigil.jsonl"}}
EOS
log "lanzo Mu (hasta $BOOT_MAX s)"
( cd $PC && AURADEVICE="$D" PYTHONPATH=$PC timeout -s INT -k 60 $BOOT_MAX $PY $U/usb4_m6_lanzar.py "$OUT/usb4-nvme-registro.json" $TOOLS \
    --pc $PC --spec "$OUT/launch-spec.json" -- boot --profile "$PERFIL" --device "$D" --out "$OUT/boot" --guest-serial-device "$G" ) \
    > "$OUT/boot_windows.stdout.log" 2>&1
log "lanzador terminó rc=$?"
grep -a -h -E 'J773g PCIe|J773g USB4 NVMe|NvmExpress|J773g winboot|guest bugcheck|SYSTEM_RESET|ExitBootServices|bootmgfw|Windows ESP|BugCheck|ASSERT' \
    "$OUT/boot/guest-serial.log" "$OUT/boot/console.log" "$OUT/boot_windows.stdout.log" 2>/dev/null | cut -c1-220 | head -40 | tee -a "$OUT/m6.log"
