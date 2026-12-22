param([switch]$Restaurar)
$drv = (Get-PnpDeviceProperty -InstanceId 'ACPI\AURA8132\0' -KeyName DEVPKEY_Device_Driver).Data
$orig = (Get-ItemProperty ('HKLM:\SYSTEM\CurrentControlSet\Control\Class\' + $drv)).UserModeDriverName
$f = $orig[1]; $bak = 'C:\Users\<usuario>\dbm\AuroraD3D11.store-original.dll'
if (-not (Test-Path $bak)) { Copy-Item $f $bak; 'copia original: ' + (Get-FileHash $bak).Hash.Substring(0,16) }
takeown /f $f | Out-Null; icacls $f /grant '*S-1-5-32-544:F' | Out-Null
if ($Restaurar) { Copy-Item $bak $f -Force; 'restaurado ' + (Get-FileHash $f).Hash.Substring(0,16) }
else { Copy-Item 'C:\Users\<usuario>\dbm-windows\mesa-out-g16-d3d\src\gallium\targets\aurora_d3d11\AuroraD3D11.dll' $f -Force; 'instrumentada ' + (Get-FileHash $f).Hash.Substring(0,16) }
