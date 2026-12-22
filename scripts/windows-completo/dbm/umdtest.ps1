param([string]$Exe = 'dx11-clear.exe')
$drv = (Get-PnpDeviceProperty -InstanceId 'ACPI\AURA8132\0' -KeyName DEVPKEY_Device_Driver).Data
$k = 'HKLM:\SYSTEM\CurrentControlSet\Control\Class\' + $drv
$orig = (Get-ItemProperty $k).UserModeDriverName
$store = Split-Path $orig[1]
$u = 'C:\Users\<usuario>\dbm\umd'; New-Item -ItemType Directory -Force $u | Out-Null
Copy-Item "$store\*.dll" $u -Force
Copy-Item 'C:\Users\<usuario>\dbm-windows\mesa-out-g16-d3d\src\gallium\targets\aurora_d3d11\AuroraD3D11.dll' $u -Force
try {
  Set-ItemProperty $k -Name UserModeDriverName -Type MultiString -Value @($orig[0], "$u\AuroraD3D11.dll", "$u\AuroraD3D11.dll", $orig[3])
  Set-Location C:\Users\<usuario>\dbm
  & ".\$Exe" 2>&1 | select -Last 30
} finally {
  Set-ItemProperty $k -Name UserModeDriverName -Type MultiString -Value $orig
  'restaurado: ' + (((Get-ItemProperty $k).UserModeDriverName -join '|') -eq ($orig -join '|'))
}
