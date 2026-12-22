# Corre casos de vk-subida con un acaparador de RAM activo. Uso: presion.ps1 -MiB 8200 -Casos "a;b"
param([int]$MiB = 8200, [string]$Casos = '0 local 4 rgba 8 3', [string]$Exe = 'vk-subida-x64.exe')
Set-Location C:\Users\<usuario>\dbm
function Libre { [int]((Get-CimInstance Win32_OperatingSystem).FreePhysicalMemory/1024) }
function Cnt { $drv = (Get-PnpDeviceProperty -InstanceId 'ACPI\AURA8132\0' -KeyName DEVPKEY_Device_Driver).Data; $p = Get-ItemProperty ('HKLM:\SYSTEM\CurrentControlSet\Control\Class\' + $drv)
  'faltas=' + $p.AgxwG15ContextFaults + ' recuperaciones=' + $p.AgxwG15Recoveries + ' rechazos=' + $p.AgxwRefusalCount + ' slabsVivos=' + $p.AgxwUmaSlabsLive + ' copiasPag=' + $p.AgxwShadowCopyPages }
Get-Process acaparar -EA 0 | Stop-Process -Force
$a = Libre; $h = $null
if ($MiB -gt 0) { $h = Start-Process -FilePath .\acaparar.exe -ArgumentList "$MiB 900" -PassThru -WindowStyle Hidden; Start-Sleep 20 }
"RAM libre: $a -> $(Libre) MiB (acaparador $MiB) | $(Cnt)"
powershell -NoProfile -ExecutionPolicy Bypass -File subidas.ps1 -Casos $Casos -Exe $Exe
"RAM libre al final: $(Libre) | $(Cnt)"
if ($h) { Stop-Process -Id $h.Id -Force -EA 0 }
