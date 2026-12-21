$a = New-ScheduledTaskAction -Execute "powershell.exe" -Argument "-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File C:\Users\<usuario>\dbm\shot.ps1"
$p = New-ScheduledTaskPrincipal -UserId "<usuario>" -LogonType Interactive
Register-ScheduledTask -TaskName "dbm-shot" -Action $a -Principal $p -Force | Out-Null
Start-ScheduledTask -TaskName "dbm-shot"; Start-Sleep 12; Get-Item C:\Users\<usuario>\dbm\shot.png -EA 0 | % Length
