#!/bin/bash
# DualBootM4 · arranque del driver render G16R sin carrera con el encendido de GFX.
# El host enciende GFX ~120 s DESPUÉS de entrar en Windows; si el driver arranca antes (armado) ve PS 0x0f002300 y
# falla en la etapa POWER, y el marcador de inicio único obliga a reiniciar. Por eso:
#  1) ciclo en frío con GFX (gpu-ciclo.sh) SIN AgxwRenderArm (el primer inicio falla inocuo, antes del marcador);
#  2) esperar en el log del host "gpu-power: antes" de la sesión nueva;
#  3) armar AgxwRenderArm (+ AgxwG16rWorkOnce con -t) y pnputil /restart-device.
set -u
T=/home/deck/dualbootm4-tareas/t06; L=/home/deck/dualbootm4-logs/directo
ARG=""; [ "${1:-}" = "-t" ] && ARG="-Trabajo"
ssh dbm-windows 'powershell -NoProfile -Command "$d=(Get-PnpDeviceProperty -InstanceId ''ACPI\AURA8132\0'' -KeyName DEVPKEY_Device_Driver).Data; Remove-ItemProperty -Path (''HKLM:\SYSTEM\CurrentControlSet\Control\Class\''+$d) -Name AgxwRenderArm -EA 0"' >/dev/null 2>&1
bash $T/gpu-ciclo.sh | tail -1
S=$(ls -d $L/*-usb4-m6 | sort | tail -1)
for i in $(seq 1 60); do grep -a -q 'gpu-power: antes' $S/boot_windows.stdout.log 2>/dev/null && break; sleep 10; done
grep -a -q 'gpu-power: antes' $S/boot_windows.stdout.log || { echo "sin gpu-power en $S"; exit 2; }
for i in $(seq 1 30); do timeout 8 ssh -o ConnectTimeout=5 dbm-windows 'echo up' 2>/dev/null | grep -q up && break; sleep 10; done
sleep 5
ssh dbm-windows "powershell -NoProfile -ExecutionPolicy Bypass -File dbm\\armar-render.ps1 $ARG" 2>&1 | grep -v -E 'CLIXML|<Objs|^\s*$'
ssh dbm-windows 'pnputil /restart-device "ACPI\AURA8132\0"' 2>&1 | tail -1
sleep 20
ssh dbm-windows 'powershell -NoProfile -ExecutionPolicy Bypass -File dbm\prob.ps1; powershell -NoProfile -ExecutionPolicy Bypass -File dbm\ver.ps1' 2>&1 | grep -v -E 'CLIXML|<Objs|^\s*$'
