param([switch]$Restaurar)
$drv = (Get-PnpDeviceProperty -InstanceId 'ACPI\AURA8132\0' -KeyName DEVPKEY_Device_Driver).Data
$j = (Get-ItemProperty ('HKLM:\SYSTEM\CurrentControlSet\Control\Class\' + $drv)).VulkanDriverName
$f = Join-Path (Split-Path $j[0]) 'vulkan_aurora_x64.dll'; $bak = 'C:\Users\<usuario>\dbm\vulkan_aurora_x64.store-original.dll'
if (-not (Test-Path $bak)) { Copy-Item $f $bak }
takeown /f $f | Out-Null; icacls $f /grant '*S-1-5-32-544:F' | Out-Null
$new = 'C:\Users\<usuario>\dbm-windows\mesa-out-x64\src\aurora\vulkan\vulkan_aurora.dll'
'traza en dll nueva: ' + [bool](Select-String -Path $new -Pattern 'vkerr.txt' -SimpleMatch -List)
if ($Restaurar) { Copy-Item $bak $f -Force; 'restaurado' } else { Copy-Item $new $f -Force; 'instrumentada' }
