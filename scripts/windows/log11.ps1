$drv = (Get-PnpDeviceProperty -InstanceId 'ACPI\AURA8132\0' -KeyName DEVPKEY_Device_Driver).Data
$k = 'HKLM:\SYSTEM\CurrentControlSet\Control\Class\' + $drv
New-ItemProperty -Path $k -Name AgxwFirstDrawLog -PropertyType String -Value 'C:\Users\<usuario>\dbm\d3d11.log' -Force | Out-Null
Remove-Item C:\Users\<usuario>\dbm\d3d11.log -EA 0
Set-Location C:\Users\<usuario>\dbm
$env:AURORA_VERBOSE_LOG = '1'
.\dx11-clear.exe 2>&1 | select -Last 3
Get-Content C:\Users\<usuario>\dbm\d3d11.log -EA 0 | select -Last 40
