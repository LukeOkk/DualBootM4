# Traza ETW de dxgkrnl/DWM mientras se activa la IDD pidiendo la GPU Apple como adaptador de render. Restaura WARP al final.
$d = 'C:\ProgramData\DualBootM4'; Set-Location C:\Users\<usuario>\dbm
Remove-Item "$d\dxg.etl", "$d\dxg.csv", "$d\dxg.xml", "$d\dxg.tgz" -EA 0
powershell -NoProfile -ExecutionPolicy Bypass -File exes3.ps1 | Out-Null
Set-Content "$d\idd-hw-render" '1'; Set-Content "$d\idd.log" '' -NoNewline
Disable-PnpDevice -InstanceId 'ROOT\DISPLAY\0000' -Confirm:$false; Start-Sleep 5
logman start dbmdxg -p Microsoft-Windows-DxgKrnl 0xFFFFFFFFFFFFFFFF 5 -o "$d\dxg.etl" -bs 1024 -nb 64 256 -ets | Out-Null
logman update dbmdxg -p Microsoft-Windows-Dwm-Core 0xFFFFFFFFFFFFFFFF 3 -ets | Out-Null
logman update dbmdxg -p Microsoft-Windows-Direct3D11 0xFFFFFFFFFFFFFFFF 5 -ets | Out-Null
logman update dbmdxg -p Microsoft-Windows-Win32k 0x0000000000800000 4 -ets | Out-Null
logman update dbmdxg -p Microsoft-Windows-DXGI 0xFFFFFFFFFFFFFFFF 5 -ets | Out-Null
Enable-PnpDevice -InstanceId 'ROOT\DISPLAY\0000' -Confirm:$false; Start-Sleep 10
Start-ScheduledTask -TaskName dbm-dsw; Start-Sleep 14
logman stop dbmdxg -ets | Out-Null
$t = Get-Content "$d\idd.log"
# restaurar WARP
Remove-Item "$d\idd-hw-render", "$d\idd.log" -EA 0
powershell -NoProfile -ExecutionPolicy Bypass -File exes2.ps1 | Out-Null
Disable-PnpDevice -InstanceId 'ROOT\DISPLAY\0000' -Confirm:$false; Start-Sleep 5
Enable-PnpDevice -InstanceId 'ROOT\DISPLAY\0000' -Confirm:$false; Start-Sleep 10
Start-ScheduledTask -TaskName dbm-dsw; Start-Sleep 14
powershell -NoProfile -ExecutionPolicy Bypass -File runmodos.ps1 -Set 2560x1440@120 | sls 'cambio' | % Line
'traza IDD: ' + (($t | sls 'prefer|Commit|Assign|SetDevice|Frame' | % { ($_.Line -split ' ',2)[1] }) -join ' ; ')
'etl: ' + (Get-Item "$d\dxg.etl").Length
'dwm pid: ' + (Get-Process dwm).Id + ' wudfhost: ' + ((Get-Process WUDFHost -EA 0 | % Id) -join ',')
tracerpt "$d\dxg.etl" -o "$d\dxg.xml" -of XML -y | Out-Null
'xml: ' + (Get-Item "$d\dxg.xml" -EA 0).Length
Set-Location $d; tar -czf dxg.tgz dxg.xml; 'tgz: ' + (Get-Item "$d\dxg.tgz").Length
