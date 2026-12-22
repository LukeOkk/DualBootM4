$drv = (Get-PnpDeviceProperty -InstanceId 'ACPI\AURA8132\0' -KeyName DEVPKEY_Device_Driver).Data
$b = (Get-Item ('HKLM:\SYSTEM\CurrentControlSet\Control\Class\' + $drv)).GetValue('AgxwDdiJournal')
[Convert]::ToBase64String($b)
