#!/bin/bash
set -u
cd "$(dirname "$0")"
for i in {1..65}; do
  for host in <IP-DEL-PORTATIL> <IP-DEL-PORTATIL>;do
   if timeout 7 ssh -n -o HostName=$host -o ConnectTimeout=4 -o BatchMode=yes -o StrictHostKeyChecking=yes dbm-windows 'if(Test-Path dbm\resultado123.txt){Get-Content dbm\resultado123.txt |select -First 28}else{hostname}' 2>/dev/null |tee enlace123.log|grep -qE 'J773G-WIN|Ethernet|HDMI|Broadcom';then
    echo $host;head -28 enlace123.log;exit 0
   fi
  done
  sleep 6
done
