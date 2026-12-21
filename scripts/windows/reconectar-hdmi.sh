#!/bin/bash
set -eu
cd "$(dirname "$0")"
for ((i=0;i<120;i++));do
 for ip in <IP-DEL-PORTATIL> <IP-DEL-PORTATIL>;do
  opts=(-o HostName=$ip -o StrictHostKeyChecking=yes -o BatchMode=yes -o ConnectTimeout=4 -o ServerAliveInterval=10 -o ServerAliveCountMax=2)
  if ssh -n "${opts[@]}" dbm-windows hostname 2>/dev/null|tr -d '\r'|grep -iqx J773G-WIN;then
   scp -q "${opts[@]}" HDMI-ARM64.exe HDMI-Directo.cmd interactivo.ps1 dbm-windows:dbm/ || continue
   ssh -n "${opts[@]}" dbm-windows 'powershell -NoProfile -ExecutionPolicy Bypass -File dbm\interactivo.ps1' > prueba-directa.log 2>&1 || continue
   cat prueba-directa.log
   exit 0
  fi
 done
 sleep 25
done
exit 1
