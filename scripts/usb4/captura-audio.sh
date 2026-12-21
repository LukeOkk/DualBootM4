#!/bin/bash
# Capturas de audio C1 (censo, solo lectura + DEVID por I2C) y C2+C3 (arranque del AOP + loopback interno, sin sonido)
# con el Mac en el residente de aura. Espera a que el vigilante de Windows salga (PARAR-WINDOWS), y al final reinicia
# el Mac (el AOP queda vivo tras C2 y hace DMA a su arena) y relanza el vigilante.
set -u
I=/home/deck/dualbootm4-runner/iterations/20261215-r3-windows-04
U=/home/deck/dualbootm4-tareas/t06/usb4
PC=$U/proxyclient-m7e; DBM=$I/dbm-tools-bundle/dbm-tools/dbm_proxy.py
PY=/home/deck/dualbootm4-kit/.venv/bin/python
OUT=/home/deck/dualbootm4-logs/directo/$(date -u +%Y%m%dT%H%M%SZ)-audio; mkdir -p "$OUT"
log() { echo "$(date -u +%T) $*" | tee -a "$OUT/audio.log"; }
dev() { ls /dev/serial/by-id/usb-Aurora_Silicon_aura_uartproxy_*-if0${1:-0} 2>/dev/null | head -1; }
volver() {
  log "final: reinicio del Mac y vigilante de Windows de vuelta"
  D=$(dev); [ -n "$D" ] && timeout 40 $PY $DBM --pc $PC --dev "$D" reboot >> "$OUT/audio.log" 2>&1
  rm -f $U/PARAR-WINDOWS; sleep 5
  systemctl --user start dualbootm4-windows-siempre
  echo "$(date -u +%FT%TZ) captura de audio terminada ($OUT); vigilante relanzado" >> /home/deck/dualbootm4-logs/directo/windows-siempre.log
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

# 1b. HPM (controladores Type-C) de los traseros, solo lectura: el usuario ve un USB-C trasero sin VBUS
timeout 40 $PY $DBM --pc $PC --dev "$D" wdt-arm --seconds 178 >> "$OUT/audio.log" 2>&1 || para "wdt-arm HPM"
( cd $PC && AURADEVICE="$D" PYTHONPATH=$PC timeout 120 $PY $U/hpm_estado.py "$OUT/hpm-estado.json" ) > "$OUT/hpm.log" 2>&1
log "HPM rc=$?: $(tr '\n' ' ' < "$OUT/hpm.log" | cut -c1-600)"
D=$(dev); [ -n "$D" ] || para "el Mac no responde tras HPM"
timeout 25 $PY $DBM --pc $PC --dev "$D" wdt-off >> "$OUT/audio.log" 2>&1

# 2. C1: censo de solo lectura + DEVID del CS42L84 (enciende I2C1/I2C3 por PMGR: las únicas escrituras)
timeout 40 $PY $DBM --pc $PC --dev "$D" wdt-arm --seconds 178 >> "$OUT/audio.log" 2>&1 || para "wdt-arm C1"
( cd $PC && AURADEVICE="$D" PYTHONPATH=$PC timeout 170 $PY -m aura.j773g_probe_audio --i2c --out "$OUT/c1-probe.json" ) > "$OUT/c1.log" 2>&1
rc=$?; log "C1 rc=$rc: $(tail -1 "$OUT/c1.log")"
D=$(dev); [ -n "$D" ] || para "el Mac no responde tras C1"
timeout 25 $PY $DBM --pc $PC --dev "$D" wdt-off >> "$OUT/audio.log" 2>&1
[ $rc = 0 ] || para "C1 falló"

# 3. C2 + C3: arranque del AOP, AudioProbeDevice y loopback interno (SDZ del altavoz abajo todo el rato)
timeout 40 $PY $DBM --pc $PC --dev "$D" wdt-arm --seconds 178 >> "$OUT/audio.log" 2>&1 || para "wdt-arm C2"
( cd $PC && AURADEVICE="$D" PYTHONPATH=$PC timeout 170 $PY experiments/t8132_aop_audio.py --out "$OUT/c2" \
    --steps boot,probe-devices,loopback ) > "$OUT/c2.log" 2>&1
rc=$?; log "C2+C3 rc=$rc: $(tail -1 "$OUT/c2.log")"
D=$(dev); [ -n "$D" ] && timeout 25 $PY $DBM --pc $PC --dev "$D" wdt-off >> "$OUT/audio.log" 2>&1
volver
log "fin (C2 rc=$rc)"
