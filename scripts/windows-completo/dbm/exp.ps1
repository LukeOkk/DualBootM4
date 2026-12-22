$drv = (Get-PnpDeviceProperty -InstanceId 'ACPI\AURA8132\0' -KeyName DEVPKEY_Device_Driver).Data
reg export ('HKLM\SYSTEM\CurrentControlSet\Control\Class\' + $drv) C:\Users\<usuario>\dbm\now.reg /y | Out-Null
