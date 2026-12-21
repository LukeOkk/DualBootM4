$drv = (Get-PnpDeviceProperty -InstanceId 'ACPI\AURA8132\0' -KeyName DEVPKEY_Device_Driver).Data
$k = 'HKLM:\SYSTEM\CurrentControlSet\Control\Class\' + $drv
Set-ItemProperty $k -Name AgxwFirstDrawAll -Type DWord -Value 0x4631334A
Set-Location C:\Users\<usuario>\dbm
'--- vulkan'; .\vk-fill.exe 2>&1 | select-string 'RESULTADO'
'--- d3d12'; .\dx12-clear.exe 2>&1 | select-string 'RESULTADO|pixel0'
'--- d3d11'; .\dx11-clear.exe 2>&1 | select -Last 3
$b = (Get-Item $k).GetValue('AgxwDdiJournal'); [IO.File]::WriteAllBytes('C:\Users\<usuario>\dbm\j.bin', $b)
