#!/bin/bash
# Laboratorio audio-01: sonda de reposo del ADMAC (BAN2) sin Windows ni sonido (codex/audio-01, t8132_idle_probe.py).
# con el Mac en el residente de aura. Espera a que el vigilante de Windows salga (PARAR-WINDOWS), y al final reinicia
# el Mac (el AOP queda vivo tras C2 y hace DMA a su arena) y relanza el vigilante.
set -u
I=/home/deck/dualbootm4-runner/iterations/20261215-r3-windows-04
U=/home/deck/dualbootm4-tareas/t06/usb4
PC=$U/proxyclient-m7e; DBM=$I/dbm-tools-bundle/dbm-tools/dbm_proxy.py
PY=/home/deck/dualbootm4-kit/.venv/bin/python
OUT=/home/deck/dualbootm4-logs/directo/$(date -u +%Y%m%dT%H%M%SZ)-audio-idle; mkdir -p "$OUT"
log() { echo "$(date -u +%T) $*" | tee -a "$OUT/audio.log"; }
dev() { ls /dev/serial/by-id/usb-Aurora_Silicon_aura_uartproxy_*-if0${1:-0} 2>/dev/null | head -1; }
volver() {
  log "final: reinicio del Mac y vigilante de Windows de vuelta"
  D=$(dev); [ -n "$D" ] && timeout 40 $PY $DBM --pc $PC --dev "$D" reboot >> "$OUT/audio.log" 2>&1
  rm -f $U/PARAR-WINDOWS; sleep 5
  systemctl --user start dualbootm4-windows-siempre
  echo "$(date -u +%FT%TZ) laboratorio audio-idle terminado ($OUT); vigilante relanzado" >> /home/deck/dualbootm4-logs/directo/windows-siempre.log
}
para() { log "PARO: $*"; volver; exit 1; }

touch $U/PARAR-WINDOWS
log "esperando a que termine la sesión de Windows (PARAR-WINDOWS puesto)"
while systemctl --user is-active -q dualbootm4-windows-siempre; do sleep 5; done
log "vigilante parado"
[ -f /home/deck/dualbootm4-runner/PAUSED ] || para "el runner no está en pausa"

# 1. reinicio al residente (igual que usb4_m6.sh)
D=$(dev); [ -n "$D" ] || { sleep 60; D=$(dev); }; [ -n "$D" ] || para "sin gadget"
timeout 40 $PY $DBM --pc $PC --dev "$D" reboot >> "$OUT/audio.log" 2>&1; sleep 5
t0=$(date +%s); gone=0; poked=0
while [ $(( $(date +%s) - t0 )) -lt 300 ]; do
  if [ -z "$(dev)" ]; then gone=1
  elif [ $gone = 1 ]; then break
  elif [ $poked = 0 ]; then poked=1; (cd $PC && AURADEVICE=$(dev) timeout 20 $PY -c "from aura.j773g_readonly import connect; connect()" >/dev/null 2>&1); fi
  sleep 1
done
[ $gone = 1 ] && [ -n "$(dev)" ] || para "el reinicio no volvió"
sleep 6; D=$(dev); log "residente de vuelta: $(basename "$D")"

# 3. Sonda de reposo: arranque del AOP, start silencioso de cout (sin PLAY), stop a idle y muestras cada 30 s
#    (PS, G, TX2/RX2/TX3 con exc_guard, estados EPIC). La sonda rearma el WDT (178 s) en cada muestra.
timeout 40 $PY $DBM --pc $PC --dev "$D" wdt-arm --seconds 178 >> "$OUT/audio.log" 2>&1 || para "wdt-arm sonda"
( cd $PC && AURADEVICE="$D" PYTHONPATH=$PC:$PC/experiments timeout 2400 $PY experiments/t8132_idle_probe.py --live \
    --samples ${MUESTRAS:-60} ${EXTRA:-} ) > "$OUT/sonda.jsonl" 2> "$OUT/sonda.err"
rc=$?; log "sonda rc=$rc: $(tail -1 "$OUT/sonda.jsonl")"
D=$(dev); [ -n "$D" ] && timeout 25 $PY $DBM --pc $PC --dev "$D" wdt-off >> "$OUT/audio.log" 2>&1
volver
log "fin (sonda rc=$rc)"
