param([string]$Name)
$drv = (Get-PnpDeviceProperty -InstanceId 'ACPI\AURA8132\0' -KeyName DEVPKEY_Device_Driver -EA 0).Data
$k = 'HKLM:\SYSTEM\CurrentControlSet\Control\Class\' + $drv
$v = (Get-ItemProperty $k).$Name
if ($v -is [byte[]]) { ($v | % { $_.ToString('x2') }) -join '' } else { $v }
