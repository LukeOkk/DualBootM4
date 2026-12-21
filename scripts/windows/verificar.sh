#!/bin/bash
set -eu
cd "$(dirname "$0")"
dst=/run/media/deck/<disco>/DualBootM4/HDMI-0126
for ((i=0;i<90;i++));do
 if timeout 8 ssh -n -o BatchMode=yes -o StrictHostKeyChecking=yes dbm-windows hostname | tr -d '\r' |grep -iqx J773G-WIN;then
  scp -q hdmi.cpp probe.ps1 dbm-windows:dbm/
  ssh -n dbm-windows 'Get-CimInstance Win32_PnPSignedDriver |where DeviceID -in "ACPI\AURA8182\0","ROOT\DISPLAY\0000"|ft DeviceName,DriverVersion,InfName;Get-PnpDevice -PresentOnly -Class Display,Monitor|ft FriendlyName,Problem; $ctl="dbm-windows\build\AppleDisplayExt-20261218-085531\AppleDisplayExt\dispext_ctl.exe"; & $ctl status|select -First 8; powershell -NoProfile -ExecutionPolicy Bypass -File dbm\probe.ps1; & $ctl status|select -First 4' > pantalla.log 2>&1
  if mountpoint -q /run/media/deck/<disco>; then
    mkdir -p "$dst/Ext-01263"
    scp -q 'dbm-windows:dbm-windows/build/AppleDisplayExt-20261220-195356/AppleDisplayExt/AppleDisplayExt.*' "$dst/Ext-01263/" || true
    cp pantalla.log build-ext.ps1 ext-build.log "$dst/Ext-01263/"
  fi
  for ((j=0;j<45;j++));do
    if ssh -n dbm-windows 'if((Get-PnpDevice -InstanceId "ACPI\AURA8132\0").Status -ne "OK"){exit 1}' ;then
     ssh -n dbm-windows 'cd dbm; .\dx11-tri-x64.exe' > d3d-post.log 2>&1
     exit 0
    fi
    sleep 10
  done
  exit 2
 fi
 sleep 10
done
exit 1
