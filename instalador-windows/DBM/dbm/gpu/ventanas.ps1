# Permiso del escritorio (dwm.exe) para abrir en la GPU las ventanas de los juegos. Sin el, un juego que dibuja en nuestra GPU se ve negro. ASCII, PowerShell 5.1.
#   -Pon: lo da ahora y en cada arranque, despues de encender la GPU (deja la marca gpu\ventanas-siempre.txt).   -Quita: lo retira y borra la marca.
#   -Retira: solo ahora (antes de encender la GPU: rearmar.ps1 no la enciende con el escritorio permitido).   -Repon: lo devuelve si esta la marca.   Sin nada: dice como esta.
param([switch]$Pon, [switch]$Quita, [switch]$Retira, [switch]$Repon)
$ErrorActionPreference = 'Stop'; $marca = "$PSScriptRoot\ventanas-siempre.txt"; $k = 'HKLM:\SYSTEM\CurrentControlSet\Control\Class\' + (Get-PnpDeviceProperty -InstanceId 'ACPI\AURA8132\0' -KeyName DEVPKEY_Device_Driver).Data
function Lista { @("$((Get-Item $k).GetValue('AgxwFirstDrawExes'))" -split ';' | Where-Object { $_ }) }
function Deja([bool]$con) { $l = Lista; if (-not $l) { throw 'no hay lista de programas permitidos' }; if (($l -contains 'dwm.exe') -ne $con) { $l = @($l | Where-Object { $_ -ne 'dwm.exe' }); if ($con) { $l += 'dwm.exe' }; Set-ItemProperty $k -Name AgxwFirstDrawExes -Type String -Value ($l -join ';') } }
if ($Pon) { Set-Content $marca 'el escritorio abre las ventanas de la GPU en cada arranque; se quita con ventanas.ps1 -Quita' -Encoding ascii; Deja $true }
elseif ($Quita) { Remove-Item $marca -Force -ErrorAction SilentlyContinue; Deja $false }
elseif ($Retira) { Deja $false }
elseif ($Repon) { if (Test-Path $marca) { Deja $true } }
"escritorio con permiso: $((Lista) -contains 'dwm.exe'); en cada arranque: $(Test-Path $marca)"
