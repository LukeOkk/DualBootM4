#!/bin/bash
set -eu
cd "$(dirname "$0")"
for ((i=0;i<50;i++));do
 for host in <IP-DEL-PORTATIL> <IP-DEL-PORTATIL>; do
  opts=(-o HostName=$host -o ConnectTimeout=4 -o StrictHostKeyChecking=yes -o BatchMode=yes)
  if ssh -n "${opts[@]}" dbm-windows hostname 2>/dev/null|tr -d '\r'|grep -iqx J773G-WIN;then
   echo "$host"
   scp -q "${opts[@]}" Selector-HDMI.exe comprobar121.ps1 hdmi.cpp probe.ps1 HDMI-ARM64.exe HDMI-Directo.cmd interactivo.ps1 dbm-windows:dbm/ || continue
   ssh -n "${opts[@]}" dbm-windows 'powershell -NoProfile -ExecutionPolicy RemoteSigned -File dbm\comprobar121.ps1' |tee estado121.log
   ssh -n "${opts[@]}" dbm-windows 'powershell -NoProfile -ExecutionPolicy RemoteSigned -File dbm\probe.ps1' > modos121.log 2>&1
   exit 0
  fi
 done
 sleep 5
done
