#!/bin/bash
set -eu
cd "$(dirname "$0")"
for i in {1..180};do
 if timeout 10 ssh -o HostName=<IP-DEL-PORTATIL> -o BatchMode=yes -o StrictHostKeyChecking=yes -n dbm-windows 'if(Test-Path dbm\resultado123.txt){gc dbm\resultado123.txt}else{exit 1}' > resultado123.tmp 2>/dev/null && grep -qE 'TestResult=|Active=|CreateFile' resultado123.tmp;then
  mv resultado123.tmp resultado123.log
  if mountpoint -q /run/media/deck/<disco>;then cp resultado123.log /run/media/deck/<disco>/DualBootM4/HDMI-0126/Ext-01263/;fi
  exit 0
 fi
 sleep 15
done
