#!/bin/bash
# DualBootM4 · tras una sesión GPU armada (y exportado el .reg): reinicio inmediato con el env de audio, para no
# dejar el firmware de la GPU vivo y sin drenar (diseño 0.1.904 §9.3; cuelgue del arranque 57 a los ~35 min).
set -u
U=/home/deck/dualbootm4-tareas/t06/usb4; L=/home/deck/dualbootm4-logs/directo
cp $U/windows-siempre.env.audio-r0-20261218 $U/windows-siempre.env
[ -f $U/gpu-power.armar ] && mv $U/gpu-power.armar $U/gpu-power.armar.retirado-$(date -u +%Y%m%dT%H%M%SZ)
P=$(ls -d $L/*-usb4-m6 | sort | tail -1)
echo "reinicio tras sesión GPU $(date -u +%T) (ref $(basename $P))"
timeout 30 ssh dbm-windows 'shutdown /r /t 5 /c "DualBootM4: reinicio tras sesion GPU"' >/dev/null 2>&1
sleep 60
for i in $(seq 1 60); do r=$(timeout 12 ssh -o ConnectTimeout=8 -o BatchMode=yes dbm-windows 'cmd /c echo vivo' 2>/dev/null | tr -d '\r'); [ "$r" = vivo ] && break; sleep 10; done
echo "windows: ${r:-sin respuesta} $(date -u +%T); sesión $(basename $(ls -d $L/*-usb4-m6 | sort | tail -1))"
