# DualBootM4 · activa el jack y el altavoz interno (AppleAopAudio, T8132BootPolicy=1) en cada arranque.
# Lo lanza la tarea programada "DualBootM4 Audio" (SYSTEM, al iniciar + 45 s).
# Seguridad: el driver nunca ejecuta RUN en el primer arranque del dispositivo, y si un RUN o
# un primer stream anterior quedó a medias (cuelgue), T8132RunArmed/T8132StreamArmed lo bloquean
# hasta que alguien los borre: no puede haber bucle de reinicios.
$ErrorActionPreference = "Continue"
$id  = "ACPI\NTAS0081\0"
$dp  = "HKLM:\SYSTEM\CurrentControlSet\Enum\ACPI\NTAS0081\0\Device Parameters"
$log = "C:\ProgramData\DualBootM4\audio-arranque.log"
function L($m) { "$((Get-Date).ToString('s')) $m" | Add-Content -Path $log }
L "inicio"
$d = Get-PnpDevice -InstanceId $id -ErrorAction SilentlyContinue
if (-not $d) { L "NTAS0081 no existe; salgo"; exit 1 }
$ver = (Get-PnpDeviceProperty -InstanceId $id -KeyName DEVPKEY_Device_DriverVersion).Data
L "NTAS0081 $($d.Status) driver $ver"
$v = $null; if (-not [version]::TryParse([string]$ver, [ref]$v) -or $v.Major -ne 0 -or $v.Minor -ne 2 -or $v -lt [version]"0.2.13.10") { L "versión inesperada ($ver; se pide 0.2.x >= 0.2.13.10); no activo"; exit 2 }
$p = Get-ItemProperty -Path $dp -ErrorAction SilentlyContinue
L "altavoz: Allow=$($p.SpeakerAllowRenderJ773g) Audible=$($p.SpeakerAudibleJ773g) Ceiling=$($p.SpeakerCeilingJ773g)"
if ($p.T8132RunArmed -or $p.T8132StreamArmed) { L "marcas de cuelgue previas (RunArmed=$($p.T8132RunArmed) StreamArmed=$($p.T8132StreamArmed)); no activo"; exit 3 }
# El driver instala el altavoz interno cerrado. Se abre una sola vez y con el límite de volumen propio del
# driver (SpeakerCeilingJ773g no se toca). Si alguien lo calla después (altavoz.ps1 -Quita), se respeta.
if ($null -eq $p.SpeakerAllowRenderJ773g -and $null -eq $p.SpeakerAudibleJ773g) {
    foreach ($n in "SpeakerAllowRenderJ773g", "SpeakerAudibleJ773g") { New-ItemProperty -Path $dp -Name $n -PropertyType DWord -Value 1 -Force | Out-Null }
    L "altavoz: abierto por primera vez"
}
New-ItemProperty -Path $dp -Name T8132BootPolicy -PropertyType DWord -Value 1 -Force | Out-Null
pnputil /restart-device "$id" | Out-Null
Start-Sleep -Seconds 15
$p = Get-ItemProperty -Path $dp -ErrorAction SilentlyContinue
$s = $p.T8132Status
if ($s) { L ("stage " + [BitConverter]::ToUInt32($s, 12) + " last_error 0x" + [BitConverter]::ToInt32($s, 16).ToString("x8")) }
Get-PnpDevice -PresentOnly -Class AudioEndpoint | Where-Object { ($_.FriendlyName -like "*Apple AOP*" -or $_.FriendlyName -like "*Altavoz*") } | ForEach-Object { L "endpoint $($_.Status) $($_.FriendlyName)" }
Write-VolumeCache C
