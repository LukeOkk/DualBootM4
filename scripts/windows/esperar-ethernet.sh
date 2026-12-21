#!/bin/bash
set -eu
cd "$(dirname "$0")"
for ((i=0;i<90;i++)); do
 for host in <IP-DEL-PORTATIL> <IP-DEL-PORTATIL> J773G-WIN.local; do
  args=(-o HostName=$host -o StrictHostKeyChecking=yes -o BatchMode=yes -o ConnectTimeout=5 -o ServerAliveInterval=10 -o ServerAliveCountMax=2)
  if timeout 10 ssh -n "${args[@]}" dbm-windows hostname 2>/dev/null|tr -d '\r'|grep -iqx J773G-WIN;then
    scp -q "${args[@]}" Recuperar-Ethernet.ps1 dbm-windows:dbm/ || continue
    ssh -n "${args[@]}" dbm-windows 'powershell -NoProfile -ExecutionPolicy RemoteSigned -File dbm\Recuperar-Ethernet.ps1' >ethernet-post.log 2>&1
    exit 0
  fi
 done
 sleep 30
done
exit 1
