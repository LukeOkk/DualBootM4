#!/bin/bash
set -u
for i in {1..45}; do
 for ip in <IP-DEL-PORTATIL> <IP-DEL-PORTATIL>;do
  if timeout 8 ssh -n -o StrictHostKeyChecking=yes -o HostName=$ip dbm-windows 'if(Test-Path dbm\resultado125.txt){gc dbm\resultado125.txt}' 2>/dev/null > leer125.tmp && grep -q 'TestResult=' leer125.tmp; then
   mv leer125.tmp resultado125.log
   echo $ip
   grep -E 'State=|Active=|HDMI estado|flags=|Resultado|TestResult|restaurado|Prueba' resultado125.log
   exit 0
  fi
 done
 sleep 6
done
