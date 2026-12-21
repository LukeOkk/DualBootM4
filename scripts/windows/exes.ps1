$drv = (Get-PnpDeviceProperty -InstanceId 'ACPI\AURA8132\0' -KeyName DEVPKEY_Device_Driver).Data
$k = 'HKLM:\SYSTEM\CurrentControlSet\Control\Class\' + $drv
Set-ItemProperty $k -Name AgxwFirstDrawExes -Type String -Value 'cs2.exe;dx11-clear.exe;dx11-tri.exe;dx11-clear-x64.exe;dx11-tri-x64.exe'
Set-Location C:\Users\<usuario>\dbm
.\dx11-tri-x64.exe 2>&1 | select -Last 4
