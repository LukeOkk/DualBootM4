# vuelve-idd.ps1: red de seguridad para la prueba de la pantalla en la GPU.
# Si pasados -Seg segundos no existe el archivo -Queda, devuelve la salida (AgxwG16Display de 2 a 1) y enciende la IDD con idd.ps1 -Enciende.
#   -Pon     la registra como tarea de esta sesion y la arranca, para que siga viva aunque se cierre quien la lanza. Se ve su ventana.
#   -Quita   borra la tarea
param([switch]$Pon, [switch]$Quita, [int]$Seg = 60, [string]$Queda = 'C:\ProgramData\DualBootM4\instalar\dbm\gpu\drr\se-queda.txt')
$tarea = 'dbm-vuelve-idd'
$registro = 'C:\ProgramData\DualBootM4\instalar\dbm\gpu\drr\vuelve.log'
$idd = $(if ($cual = (Get-ItemProperty 'HKLM:\SOFTWARE\DualBootM4\Idd' -ErrorAction SilentlyContinue).Instancia) { $cual } else { 'ROOT\DISPLAY\0000' })

function Di([string]$texto) {
    $linea = '{0:HH:mm:ss.fff} {1}' -f (Get-Date), $texto
    $linea
    Add-Content -LiteralPath $registro -Value $linea -Encoding UTF8
}

if ($Quita) { Unregister-ScheduledTask -TaskName $tarea -Confirm:$false -ErrorAction SilentlyContinue; exit 0 }

if ($Pon) {
    $accion = New-ScheduledTaskAction -Execute 'powershell.exe' -Argument "-NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File $PSCommandPath -Seg $Seg -Queda $Queda"
    $quien = New-ScheduledTaskPrincipal -UserId "$env:USERDOMAIN\$env:USERNAME" -LogonType Interactive -RunLevel Highest
    $como = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit (New-TimeSpan -Minutes 15)
    Register-ScheduledTask -TaskName $tarea -Action $accion -Principal $quien -Settings $como -Force | Out-Null
    Start-ScheduledTask -TaskName $tarea
    Start-Sleep 2
    $estado = "$((Get-ScheduledTask -TaskName $tarea).State)"
    Di "puesta para dentro de $Seg s: $estado"
    if ($estado -eq 'Running') { exit 0 } else { exit 1 }
}

$fin = (Get-Date).AddSeconds($Seg)
while ((Get-Date) -lt $fin) {
    if (Test-Path -LiteralPath $Queda) { Di 'se queda como esta: no hago nada'; exit 0 }
    Start-Sleep -Milliseconds 500
}
$clave = 'HKLM:\SYSTEM\CurrentControlSet\Control\Class\' + (Get-PnpDeviceProperty -InstanceId 'ACPI\AURA8132\0' -KeyName DEVPKEY_Device_Driver).Data
if ((Get-ItemProperty $clave).AgxwG16Display -eq 2) {
    Set-ItemProperty $clave -Name AgxwG16Display -Type DWord -Value 1
    Di 'AgxwG16Display seguia en 2: puesto en 1'
    Start-Sleep 3
}
$estado = "$((Get-PnpDevice -InstanceId $idd).Status)"
if ($estado -eq 'OK') { Di 'la IDD ya esta encendida: nada que hacer'; exit 0 }
Di "la IDD esta en $estado`: la enciendo"
& 'C:\ProgramData\DualBootM4\instalar\dbm\hdmi\drr\idd.ps1' -Enciende | ForEach-Object { Di "  $_" }
Di "termino: IDD $((Get-PnpDevice -InstanceId $idd).Status)"
