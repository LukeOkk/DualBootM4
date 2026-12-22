Set-Location C:\Users\<usuario>\dbm
$drv = (Get-PnpDeviceProperty -InstanceId 'ACPI\AURA8132\0' -KeyName DEVPKEY_Device_Driver).Data
$k = Get-Item ('HKLM:\SYSTEM\CurrentControlSet\Control\Class\' + $drv)
'exes=' + $k.GetValue('AgxwFirstDrawExes') + ' all=' + ('{0:X}' -f $k.GetValue('AgxwFirstDrawAll'))
'--- vulkan arm64'; .\vk-fill.exe 2>&1 | select-string 'RESULTADO'
'--- d3d12'; .\dx12-clear.exe 2>&1 | select-string 'RESULTADO'
'--- d3d11 arm64'; .\dx11-clear.exe 2>&1 | select -Last 1
'--- d3d11 tri arm64'; .\dx11-tri.exe 2>&1 | select -Last 3
'--- d3d11 x64'; .\dx11-clear-x64.exe 2>&1 | select -Last 2
'--- d3d11 tri x64'; .\dx11-tri-x64.exe 2>&1 | select -Last 3
'--- umd x64'; .\fwd\umdname-x64.exe | select -First 4
