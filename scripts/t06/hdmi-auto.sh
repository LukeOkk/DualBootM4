#!/bin/bash
# DualBootM4 · HDMI nativo permanente (21-dic-2026). Servicio de usuario dualbootm4-hdmi-auto.
# Mientras el perfil de arranque sea el de HDMI (windows-siempre.env == .used-125), tras CADA arranque de Windows:
#   - espera a que Windows responda por SSH y ejecuta dbm\hdmi-post.ps1 (arma el render si el proxy encendió la GPU,
#     activa la pantalla HDMI y fija el modo de hdmi-modo.txt);
#   - si la GPU quedó funcionando, deja armado gpu-power.armar para el arranque SIGUIENTE.
# Seguridad: el encendido de la GPU desde el proxy sigue siendo de un solo uso; solo se rearma después de un
# arranque comprobado bueno, así que un cuelgue en ese paso no se repite. Parar: touch usb4/HDMI-AUTO-PARAR.
U=/home/deck/dualbootm4-tareas/t06/usb4; L=/home/deck/dualbootm4-logs/directo; LOG=$L/hdmi-auto.log
log() { echo "$(date -u +%FT%TZ) $*" >> "$LOG"; }
ip_win() { for n in 12 $(seq 30 60) $(seq 2 29) $(seq 61 80); do timeout 1 bash -c "echo > /dev/tcp/<RED-LOCAL>.$n/22" 2>/dev/null || continue
  [ "$(timeout 10 ssh -n -o ConnectTimeout=5 -o BatchMode=yes -o StrictHostKeyChecking=yes -o HostName=<RED-LOCAL>.$n dbm-windows hostname 2>/dev/null | tr -d '\r')" = J773G-WIN ] && { echo <RED-LOCAL>.$n; return; }; done; }
hecho=""; log "inicio"
while :; do
  sleep 20
  [ -e "$U/HDMI-AUTO-PARAR" ] && { log "HDMI-AUTO-PARAR presente: fin"; exit 0; }
  cmp -s "$U/windows-siempre.env" "$U/windows-siempre.env.used-125" || continue
  pgrep -f 'hdmi-arranque.sh|gpu-ciclo.sh|gpu-render-arranque.sh|ciclo-cs2.sh' > /dev/null && continue
  N=$(ls -d $L/*-usb4-m6 2>/dev/null | sort | tail -1); [ -n "$N" ] && [ "$N" != "$hecho" ] || continue
  head -3 "$N/m6.log" 2>/dev/null | grep -q 'hdmi-stage/perfil.json' || continue
  grep -a -q 'lanzo Mu' "$N/m6.log" 2>/dev/null || continue
  IP=""; for i in $(seq 1 24); do IP=$(ip_win); [ -n "$IP" ] && break; sleep 10; done
  [ "$(ls -d $L/*-usb4-m6 | sort | tail -1)" = "$N" ] || continue          # hubo otro arranque mientras esperaba
  [ -n "$IP" ] || { log "$(basename $N): Windows no respondió por SSH; no rearmo"; hecho=$N; continue; }
  # El encendido de la GPU desde el proxy ocurre ~3 min después de lanzar (Windows ya responde): esperar su resultado.
  for i in $(seq 1 42); do grep -a -q '\[DBM\] gpu-power: \(antes\|sin \)\|gpu-power: .*nada escrito' "$N/boot_windows.stdout.log" 2>/dev/null && break; sleep 10; done
  [ "$(ls -d $L/*-usb4-m6 | sort | tail -1)" = "$N" ] || continue
  gpu=""; grep -a -q 'gpu-power: antes' "$N/boot_windows.stdout.log" 2>/dev/null && gpu="-Gpu"
  modo=$(cat "$U/hdmi-modo.txt" 2>/dev/null); modo=${modo:-2560x1440@120}
  R=$(timeout 240 ssh -n -o HostName=$IP -o StrictHostKeyChecking=yes dbm-windows "powershell -NoProfile -ExecutionPolicy Bypass -File dbm\\hdmi-post.ps1 $gpu -Modo $modo" 2>&1 | grep -v -E 'CLIXML|<Objs' | tr -d '\r' | tr '\n' ';')
  log "$(basename $N) ip=$IP ${gpu:-sin-gpu}: $R"
  echo "$R" | grep -q 'ESTADO gpu=True' && [ ! -e "$U/gpu-power.armar" ] && { : > "$U/gpu-power.armar"; log "gpu-power.armar listo para el arranque siguiente"; }
  hecho=$N
done
