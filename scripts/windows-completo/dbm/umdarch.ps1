$drv = (Get-PnpDeviceProperty -InstanceId 'ACPI\AURA8132\0' -KeyName DEVPKEY_Device_Driver).Data
$k = Get-Item ('HKLM:\SYSTEM\CurrentControlSet\Control\Class\' + $drv)
$k.GetValueNames() | ? { $_ -match 'UserMode|Vulkan|OpenGL|Wow|D3D' } | % { $_ + ' = ' + (($k.GetValue($_)) -join ' | ') }
function Arch($f) { $b = [IO.File]::ReadAllBytes($f); $pe = [BitConverter]::ToInt32($b,0x3c); '{0:X4}' -f [BitConverter]::ToUInt16($b,$pe+4) }
$store = Split-Path ($k.GetValue('UserModeDriverName'))[1]
Get-ChildItem $store -Filter *.dll | % { $_.Name + ' ' + (Arch $_.FullName) + ' ' + $_.Length }
Get-ChildItem $store -Filter *.json -EA 0 | % Name
