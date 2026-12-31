#!/bin/bash
# DualBootM4 · arranque con HDMI nativo + GPU render + D3D11 (secuencia verificada el 21-dic-2026).
# Uso: hdmi-arranque.sh [MODO]   (MODO por defecto 2560x1440@120; p. ej. 1920x1080@120, 3840x2160@60)
# Requiere el monitor en su modo de alta resolución (framebuffer de arranque 2560x1440); si no, el lanzador
# rechaza el perfil (rc=21) y el supervisor vuelve al perfil base.
set -u
U=/home/deck/dualbootm4-tareas/t06/usb4; L=/home/deck/dualbootm4-logs/directo; MODO=${1:-2560x1440@120}
echo "$MODO" > $U/hdmi-modo.txt
ip_win() { for n in 12 35 34 33 30 $(seq 2 80); do timeout 1 bash -c "echo > /dev/tcp/<RED-LOCAL>.$n/22" 2>/dev/null || continue
  [ "$(timeout 10 ssh -n -o ConnectTimeout=5 -o BatchMode=yes -o StrictHostKeyChecking=yes -o HostName=<RED-LOCAL>.$n dbm-windows hostname 2>/dev/null | tr -d '\r')" = J773G-WIN ] && { echo <RED-LOCAL>.$n; return; }; done; }
IP=$(ip_win); [ -n "$IP" ] || { echo "Windows no responde"; exit 2; }
S="ssh -o HostName=$IP -o StrictHostKeyChecking=yes dbm-windows"
# 1) pantalla indirecta apagada y render sin armar antes de reiniciar (reiniciar la GPU con la IDD activa da 0xCE)
$S 'Disable-PnpDevice -InstanceId "ROOT\DISPLAY\0000" -Confirm:$false -EA 0; powershell -NoProfile -Command "$d=(Get-PnpDeviceProperty -InstanceId ''ACPI\AURA8132\0'' -KeyName DEVPKEY_Device_Driver).Data; Remove-ItemProperty -Path (''HKLM:\SYSTEM\CurrentControlSet\Control\Class\'' + $d) -Name AgxwRenderArm -EA 0"' >/dev/null 2>&1
P=$(basename "$(ls -d $L/*-usb4-m6 | sort | tail -1)")
cp $U/windows-siempre.env.used-125 $U/windows-siempre.env && : > $U/gpu-power.armar
$S 'shutdown /r /t 5 /c "DualBootM4: perfil HDMI"' >/dev/null 2>&1
for i in $(seq 1 60); do sleep 10; N=$(ls -d $L/*-usb4-m6 | sort | tail -1)
  [ "$(basename $N)" != "$P" ] && grep -a -q 'gpu-power: antes\|lanzador terminó' $N/boot_windows.stdout.log $N/m6.log 2>/dev/null && break; done
grep -a -q 'layout differs' $N/boot_windows.stdout.log 2>/dev/null && { echo "perfil HDMI rechazado: el monitor no arrancó a 2560x1440"; exit 3; }
grep -a -q 'gpu-power: antes' $N/boot_windows.stdout.log || { echo "sin gpu-power en $N"; exit 4; }
IP=""; for i in $(seq 1 30); do IP=$(ip_win); [ -n "$IP" ] && break; sleep 10; done; [ -n "$IP" ] || { echo "Windows no volvió"; exit 5; }
S="ssh -o HostName=$IP -o StrictHostKeyChecking=yes dbm-windows"; echo "IP=$IP"
# 2) armar render, reiniciar solo la GPU, activar la IDD, dejarla como pantalla única y fijar el modo
$S "powershell -NoProfile -ExecutionPolicy Bypass -File dbm\\armar-render.ps1 -Trabajo | Out-Null; pnputil /restart-device 'ACPI\\AURA8132\\0' | Out-Null; Start-Sleep 20; powershell -NoProfile -ExecutionPolicy Bypass -File dbm\\exes2.ps1 | Out-Null; Enable-PnpDevice -InstanceId 'ROOT\\DISPLAY\\0000' -Confirm:\$false; Start-Sleep 10; Start-ScheduledTask -TaskName dbm-dsw; Start-Sleep 12; powershell -NoProfile -ExecutionPolicy Bypass -File dbm\\runmodos.ps1 -Set $MODO | sls 'cambio' | % Line; Start-Sleep 5; powershell -NoProfile -ExecutionPolicy Bypass -File dbm\\gpuestado.ps1 | select -First 3; powershell -NoProfile -ExecutionPolicy RemoteSigned -File dbm\\comprobar121.ps1 2>&1 | sls 'State=|Active=' | % Line" 2>&1 | grep -v -E 'CLIXML|<Objs'
