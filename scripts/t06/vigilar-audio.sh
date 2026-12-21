#!/bin/bash
# Cada 60 s guarda en el portátil el T8132Status del jack (hex) + sesión/inactividad de Windows.
# Si Windows se cuelga, el último registro dice qué hacía el audio justo antes.
L=/home/deck/dualbootm4-logs/directo/audio-estado.log
while true; do
  o=$(timeout 25 ssh -o ConnectTimeout=5 -o BatchMode=yes dbm-windows 'powershell -NoProfile -ExecutionPolicy Bypass -File C:\Users\<usuario>\dbm\est.ps1' 2>/dev/null | tr -d '\r' | tr '\n' ' ')
  echo "$(date -u +%FT%TZ) ${o:-sin-respuesta}" >> $L
  sleep 60
done
