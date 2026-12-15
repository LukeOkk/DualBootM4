#!/bin/bash
# M5 en el Mac: reinicio -> ANS + SART -> chainload del proxy de Codex (servicio USB4 en C) -> etapas por 0xc93.
# Uso: usb4_m5_c.sh [HASTA]   (runner en pausa; HASTA = etapa final, por defecto nvme-check)
set -u
HASTA=${1:-nvme-check}
I=/home/deck/dualbootm4-runner/iterations/20261215-r3-windows-04
PC=$I/proxyclient-bundle/proxyclient; DBM=$I/dbm-tools-bundle/dbm-tools/dbm_proxy.py
PY=/home/deck/dualbootm4-kit/.venv/bin/python; U=/home/deck/dualbootm4-tareas/t06/usb4; P=/home/deck/dualbootm4-tareas/paso-proxy.sh
CARRIER=${CARRIER:-/home/deck/dualbootm4-tareas/codex/usb4-m5/aura-proxy.bin}
SHA=${SHA:-094547e94b5c0f63f90099107d06c2d6fcfdb1f4e63d23cfa80546ecaaa0d267}
OUT=/home/deck/dualbootm4-logs/directo/$(date -u +%Y%m%dT%H%M%SZ)-usb4-m5c; mkdir -p "$OUT"
log() { echo "$(date -u +%T) $*" | tee -a "$OUT/m5.log"; }
dev() { ls /dev/serial/by-id/usb-Aurora_Silicon_aura_uartproxy_*-if0${1:-0} 2>/dev/null | head -1; }
para() { log "PARO: $*"; exit 1; }
[ -f /home/deck/dualbootm4-runner/PAUSED ] || para "el runner no está en pausa"
[ "$(sha256sum < "$CARRIER" 2>/dev/null | cut -c1-64)" = "$SHA" ] || para "portador ausente o con otro sha: $CARRIER"
log "salida $OUT, portador $CARRIER ($(sha256sum "$CARRIER" | cut -c1-12))"
D=$(dev); [ -n "$D" ] || para "sin gadget"
timeout 40 $PY $DBM --pc $PC --dev "$D" reboot >> "$OUT/m5.log" 2>&1; sleep 5
t0=$(date +%s); gone=0; poked=0
while [ $(( $(date +%s) - t0 )) -lt 300 ]; do
  if [ -z "$(dev)" ]; then gone=1
  elif [ $gone = 1 ]; then break
  elif [ $poked = 0 ]; then poked=1; (cd $PC && AURADEVICE=$(dev) timeout 20 $PY -c "from aura.j773g_readonly import connect; connect()" >/dev/null 2>&1); fi
  sleep 1
done
[ $gone = 1 ] && [ -n "$(dev)" ] || para "el reinicio no volvió"
sleep 6; D=$(dev); log "residente de vuelta: $(basename "$D")"
timeout 120 $PY $DBM --pc $PC --dev "$D" nvme-init > "$OUT/nvme1.log" 2>&1 || para "nvme-init 1: $(tail -1 "$OUT/nvme1.log")"
timeout 120 $PY $DBM --pc $PC --dev "$D" sart --out "$OUT/sart.json" --var "$OUT/sart.var" > "$OUT/sart.log" 2>&1 || para "sart: $(tail -1 "$OUT/sart.log")"
cp "$CARRIER" "$OUT/chainload-image.bin" && cat "$OUT/sart.var" >> "$OUT/chainload-image.bin" || para "no pude montar la imagen"
[ $(stat -c %s "$OUT/chainload-image.bin") -gt 1000000 ] || para "imagen de chainload demasiado pequeña"
timeout 40 $PY $DBM --pc $PC --dev "$D" wdt-arm --seconds 178 > "$OUT/wdt-chainload.log" 2>&1 || para "wdt-arm"
( cd $PC && AURADEVICE="$D" PYTHONPATH=$PC timeout 600 $PY tools/chainload.py --stub $I/chainload-stub.bin --raw "$OUT/chainload-image.bin" ) > "$OUT/chainload.log" 2>&1
grep -q "Reloading into stub at" "$OUT/chainload.log" || { timeout 25 $PY $DBM --pc $PC --dev "$D" wdt-off >/dev/null 2>&1; para "chainload sin vector: $(tail -2 "$OUT/chainload.log" | tr '\n' ' ')"; }
t0=$(date +%s)
while [ $(( $(date +%s) - t0 )) -lt 120 ]; do N=$(dev); [ -n "$N" ] && [ "$N" != "$D" ] && break; sleep 1; done
[ -n "$N" ] && [ "$N" != "$D" ] || para "el proxy de Codex no enumeró (el watchdog reinicia en <178 s)"
sleep 4; D=$N; log "proxy C: $(basename "$D")"
timeout 25 $PY $DBM --pc $PC --dev "$D" wdt-off > "$OUT/wdt-off1.log" 2>&1
$P usb4-m5c-etapas $U/usb4_m5_etapas.py {out} $HASTA > "$OUT/etapas.txt" 2>&1
S=$(ls -dt /home/deck/dualbootm4-logs/directo/*usb4-m5c-etapas | head -1); cp "$S/salida.log" "$OUT/etapas.log" 2>/dev/null
log "etapas: $(grep -a -E '= |PARO|registro|ECAM|fin' "$S/salida.log" | tr '\n' ' ' | cut -c1-900)"
