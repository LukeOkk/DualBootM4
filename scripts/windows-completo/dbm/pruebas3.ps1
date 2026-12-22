Set-Location C:\Users\<usuario>\dbm
'--- vulkan arm64'; .\vk-fill.exe 2>&1 | select-string 'RESULTADO|FALLO'
'--- d3d12'; .\dx12-clear.exe 2>&1 | select-string 'RESULTADO|FALLO'
'--- d3d11 arm64'; .\dx11-clear.exe 2>&1 | select -Last 1
'--- d3d11 tri arm64'; .\dx11-tri.exe 2>&1 | select -Last 3
'--- d3d11 x64'; .\dx11-clear-x64.exe 2>&1 | select -Last 1
'--- d3d11 tri x64'; .\dx11-tri-x64.exe 2>&1 | select -Last 3
