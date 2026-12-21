# Prueba la composición por GPU de la pantalla HDMI durante unos segundos y vuelve a WARP.
# Deja en C:\ProgramData\DualBootM4: idd.log (traza de la IDD) y d3d11log.txt (registro del UMD, legible por dwm).
param([int]$Segundos = 16, [switch]$Mantener)
$d = 'C:\ProgramData\DualBootM4'; Set-Location C:\Users\<usuario>\dbm
$drv = (Get-PnpDeviceProperty -InstanceId 'ACPI\AURA8132\0' -KeyName DEVPKEY_Device_Driver).Data; $k = 'HKLM:\SYSTEM\CurrentControlSet\Control\Class\' + $drv
Set-ItemProperty $k -Name AgxwFirstDrawLog -Type String -Value "$d\d3d11log.txt"
Remove-Item "$d\d3d11log.txt" -EA 0
powershell -NoProfile -ExecutionPolicy Bypass -File exes3.ps1 | Out-Null
Set-Content "$d\idd-hw-render" '1'; Set-Content "$d\idd.log" '' -NoNewline
$dwm0 = (Get-Process dwm).Id
Disable-PnpDevice -InstanceId 'ROOT\DISPLAY\0000' -Confirm:$false; Start-Sleep 5
Enable-PnpDevice -InstanceId 'ROOT\DISPLAY\0000' -Confirm:$false; Start-Sleep 10
Start-ScheduledTask -TaskName dbm-dsw; Start-Sleep $Segundos
'dwm: ' + $dwm0 + ' -> ' + ((Get-Process dwm -EA 0 | % Id) -join ',') + ' | warp en dwm=' + [bool]((tasklist /m d3d10warp.dll) -match 'dwm') + ' | umd en: ' + ((tasklist /m AuroraD3D11_a64.dll | select -Skip 3 | % { ($_ -split '\s+')[0] }) -join ',')
$dc = "C:\Users\<usuario>\dbm-windows\build\AppleDisplayExt-20261220-195356\AppleDisplayExt\dispext_ctl.exe"
$s1 = [int]((& $dc status | sls 'SwapCount') -replace '.*SwapCount=(\d+).*','$1')
powershell -NoProfile -ExecutionPolicy Bypass -File caph.ps1 | Out-Null; Copy-Item cap.png cap-hw.png -Force -EA 0
$s2 = [int]((& $dc status | sls 'SwapCount') -replace '.*SwapCount=(\d+).*','$1')
'cuadros enviados al monitor durante la captura: ' + ($s2 - $s1) + ' | ' + ((& $dc status | select -First 1))
$t = Get-Content "$d\idd.log"
'--- IDD'; $t | select -Last 22 | % { ($_ -split ' ',2)[1] }
'--- contadores GPU'; powershell -NoProfile -ExecutionPolicy Bypass -File cnt.ps1 | sls 'Recover|Loses|Fault|Refus' | % Line | select -First 6
if (-not $Mantener) {
  Remove-Item "$d\idd-hw-render", "$d\idd.log" -EA 0
  powershell -NoProfile -ExecutionPolicy Bypass -File exes2.ps1 | Out-Null
  Disable-PnpDevice -InstanceId 'ROOT\DISPLAY\0000' -Confirm:$false; Start-Sleep 5
  Enable-PnpDevice -InstanceId 'ROOT\DISPLAY\0000' -Confirm:$false; Start-Sleep 10
  Start-ScheduledTask -TaskName dbm-dsw; Start-Sleep 14
  powershell -NoProfile -ExecutionPolicy Bypass -File runmodos.ps1 -Set 2560x1440@120 | sls 'cambio' | % Line
  Remove-ItemProperty $k -Name AgxwFirstDrawLog -EA 0
}
'--- d3d11log (' + (Get-Item "$d\d3d11log.txt" -EA 0).Length + ' bytes)'
Get-Content "$d\d3d11log.txt" -EA 0 | select -First 40 | % { $_.Substring(0, [Math]::Min(200, $_.Length)) }
