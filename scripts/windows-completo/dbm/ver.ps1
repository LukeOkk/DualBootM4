$drv = (Get-PnpDeviceProperty -InstanceId 'ACPI\AURA8132\0' -KeyName DEVPKEY_Device_Driver).Data
$k = Get-Item ('HKLM:\SYSTEM\CurrentControlSet\Control\Class\' + $drv)
foreach ($n in 'AgxwRenderArm','AgxwG16rWorkOnce','AgxwG16rSession') { $n + '=' + ($(if ($k.GetValueNames() -contains $n) { [Convert]::ToString([int64]$k.GetValue($n),16) } else { 'AUSENTE' })) }
