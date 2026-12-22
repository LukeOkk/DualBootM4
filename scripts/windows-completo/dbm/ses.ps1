$drv = (Get-PnpDeviceProperty -InstanceId 'ACPI\AURA8132\0' -KeyName DEVPKEY_Device_Driver).Data
$k = Get-Item ('HKLM:\SYSTEM\CurrentControlSet\Control\Class\' + $drv)
'AgxwG16rSession=' + $k.GetValue('AgxwG16rSession') + ' AgxwBootStep=' + $k.GetValue('AgxwBootStep') + ' StartMode=0x' + [Convert]::ToString([int64]$k.GetValue('AgxwStartMode'),16)
