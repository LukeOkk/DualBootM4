$c = 'C:\Program Files (x86)\Steam\steamapps\common\Counter-Strike Global Offensive'
Get-Process cs2 -EA 0 | % { 'cs2 pid=' + $_.Id + ' ws=' + [int]($_.WorkingSet64/1MB) + 'MB cpu=' + [int]$_.CPU + 's resp=' + $_.Responding + ' title=' + $_.MainWindowTitle }
Get-Content "$c\game\csgo\console.log" -Tail 400 | Select-String -Pattern 'ERROR|DEVICE_LOST|Assert|fps|Host_|map|menu|Loaded|SignonState|failed' | select -Last 15 | % { $_.Line.Substring(0,[Math]::Min(200,$_.Line.Length)) }
Get-Content C:\Users\<usuario>\dbm\vkerr.txt -EA 0 | select -First 6
$a = New-ScheduledTaskAction -Execute 'powershell.exe' -Argument '-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File C:\Users\<usuario>\dbm\shot.ps1'
$p = New-ScheduledTaskPrincipal -UserId '<usuario>' -LogonType Interactive
Register-ScheduledTask -TaskName 'dbm-shot' -Action $a -Principal $p -Force | Out-Null; Start-ScheduledTask -TaskName 'dbm-shot'; Start-Sleep 8
'shot ' + (Get-Item C:\Users\<usuario>\dbm\shot.png -EA 0).Length
