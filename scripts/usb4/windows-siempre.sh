#!/bin/bash
# Mantiene Windows (Corsair por USB4) arrancado en el Mac desde el portátil: si Windows se reinicia
# (SYSTEM_RESET), cae (bugcheck) o la sesión llega al límite, vuelve a lanzar usb4_m6.sh.
# Para: crear ~/dualbootm4-tareas/t06/usb4/PARAR-WINDOWS, o apagar Windows (SYSTEM_OFF).
# Corta solo si hay 3 fallos seguidos sin llegar a ExitBootServices (cable, -71, etc.).
set -u
U=/home/deck/dualbootm4-tareas/t06/usb4; DIR=/home/deck/dualbootm4-logs/directo; LOG=$DIR/windows-siempre.log
PERFIL=${PERFIL:-$U/perfil-m7c.json}; CARRIER=${CARRIER:-$U/aura-m7-kpp.bin}; MODO=${HDMI_MODO:-2560x1440@120}
log() { echo "$(date -u +%FT%TZ) $*" | tee -a "$LOG"; }
fallos=0; n=0
log "inicio: perfil $(basename "$PERFIL"), portador $(basename "$CARRIER"), HDMI $MODO"
while :; do
  [ -e "$U/PARAR-WINDOWS" ] && { log "PARAR-WINDOWS presente: fin"; exit 0; }
  [ -f /home/deck/dualbootm4-runner/PAUSED ] || { log "el runner no está en pausa: fin (no peleo con él)"; exit 1; }
  n=$((n+1)); log "arranque $n"
  HDMI_MODO="$MODO" MSI=0 TUNEL=c HDMI=1 CARRIER="$CARRIER" "$U/usb4_m6.sh" "$PERFIL" 20000 > "$DIR/usb4-m7-ultimo.txt" 2>&1 < /dev/null
  R=$(ls -dt $DIR/*-usb4-m6 | head -1); B="$R/boot_windows.stdout.log"
  if grep -a -q 'requested SYSTEM_OFF' "$B" 2>/dev/null; then log "Windows se apagó (SYSTEM_OFF) en $(basename "$R"): fin"; exit 0; fi
  why=$(grep -a -h -o -E 'guest bugcheck 0x[0-9a-f]+ \([^)]*\)|requested SYSTEM_RESET|PARO: .*' "$B" "$R/m6.log" 2>/dev/null | tail -1)
  if grep -a -q 'ExitBootServices observed' "$B" 2>/dev/null; then fallos=0; else fallos=$((fallos+1)); fi
  log "fin del arranque $n ($(basename "$R")): ${why:-sin motivo en el log}; fallos seguidos $fallos"
  [ $fallos -ge 3 ] && { log "3 fallos seguidos antes de Windows: fin (revisar cable/Mac)"; exit 2; }
  sleep 10
done
