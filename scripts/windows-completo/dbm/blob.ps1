param([string]$Name)
$drv = (Get-PnpDeviceProperty -InstanceId 'ACPI\AURA8132\0' -KeyName DEVPKEY_Device_Driver).Data
[Convert]::ToBase64String((Get-Item ('HKLM:\SYSTEM\CurrentControlSet\Control\Class\' + $drv)).GetValue($Name))
