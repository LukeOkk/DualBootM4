#!/bin/bash
# DualBootM4 · un ciclo de GPU: arranque con GFX encendido (env gpu-d6 + gpu-power.armar) y vuelta al env de audio
# en cuanto el lanzador NUEVO (por nombre, que es la marca de tiempo) haya encendido GFX. Imprime la sesión.
set -u
U=/home/deck/dualbootm4-tareas/t06/usb4; L=/home/deck/dualbootm4-logs/directo
last() { ls -d $L/*-usb4-m6 | sort | tail -1; }
P=$(basename "$(last)")
cp $U/windows-siempre.env.gpu-d6-20261218 $U/windows-siempre.env && : > $U/gpu-power.armar
echo "referencia $P; reinicio $(date -u +%T)"
timeout 30 ssh dbm-windows 'shutdown /r /t 5 /c "DualBootM4: ciclo GPU (aprobado)"' >/dev/null 2>&1
D=""
for i in $(seq 1 60); do
  sleep 10; N=$(last)
  if [ "$(basename $N)" != "$P" ] && grep -a -q -E 'gpu-power: (antes|sin |estado inesperado|el ADT)' $N/boot_windows.stdout.log 2>/dev/null; then D=$N; break; fi
  if [ "$(basename $N)" != "$P" ] && grep -a -q 'lanzador terminó' $N/m6.log 2>/dev/null; then D=$N; break; fi
done
cp $U/windows-siempre.env.audio-r0-20261218 $U/windows-siempre.env
[ -f $U/gpu-power.armar ] && mv $U/gpu-power.armar $U/gpu-power.armar.retirado-$(date -u +%Y%m%dT%H%M%SZ)
echo "sesión ${D:-ninguna} $(date -u +%T)"
[ -n "$D" ] && grep -a -E 'gpu-power: (antes|DBM)|gpu-epoch|ASCTimeout|lanzador terminó|No space' $D/boot_windows.stdout.log $D/m6.log | cut -c1-160
for i in $(seq 1 40); do r=$(timeout 12 ssh -o ConnectTimeout=8 -o BatchMode=yes dbm-windows 'cmd /c echo vivo' 2>/dev/null | tr -d '\r'); [ "$r" = vivo ] && break; sleep 8; done
echo "windows: $r $(date -u +%T)"
