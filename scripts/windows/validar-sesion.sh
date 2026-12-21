#!/bin/bash
set -eu
cd "$(dirname "$0")"
session=20261220T232639Z-usb4-m6
root=~/dualbootm4-logs/directo
out=$PWD/$session
mkdir -p "$out"
for ((i=0;i<100;i++)); do
 [[ $(ls -d "$root"/*-usb4-m6 |tail -1) == "$root/$session" ]] || exit 0
 for host in <IP-DEL-PORTATIL> <IP-DEL-PORTATIL> J773G-WIN.local;do
  opts=(-o HostName=$host -o BatchMode=yes -o ConnectTimeout=5 -o StrictHostKeyChecking=yes -o ServerAliveInterval=8 -o ServerAliveCountMax=2)
  remote(){ ssh -n "${opts[@]}" dbm-windows "$@"; }
  if ! remote hostname 2>/dev/null|tr -d '\r'|grep -ixq J773G-WIN;then continue;fi
  echo "Conectado por $host"
  if [[ ! -f "$out/copiado" ]];then
   scp -q "${opts[@]}" Selector-HDMI.exe HDMI-ARM64.exe HDMI-Directo.cmd interactivo.ps1 comprobar121.ps1 dbm-windows:dbm/ || continue
   touch "$out/copiado"
  fi
  remote 'powershell -NoProfile -ExecutionPolicy RemoteSigned -File dbm\comprobar121.ps1' > "$out/estado.txt" || continue
  if grep -q '(STREAMING)' "$out/estado.txt" && [[ ! -f "$out/intento" ]];then
   touch "$out/intento"
   remote 'powershell -NoProfile -ExecutionPolicy RemoteSigned -File dbm\interactivo.ps1' > "$out/prueba.txt" 2>&1 || true
  fi
  if [[ ! -f "$out/d3d11.txt" ]] && remote 'if((Get-PnpDevice -InstanceId "ACPI\AURA8132\0").Status -ne "OK"){exit 1}';then
   remote 'cd dbm; .\dx11-tri-x64.exe' > "$out/d3d11.txt" 2>&1 || true
  fi
  [[ ! -f "$out/intento" || ! -s "$out/d3d11.txt" ]] || exit 0
  break
 done
 sleep 25
done
