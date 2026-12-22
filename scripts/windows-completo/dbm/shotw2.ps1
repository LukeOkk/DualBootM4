$a = New-ScheduledTaskAction -Execute 'powershell.exe' -Argument '-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File C:\Users\<usuario>\dbm\shotw.ps1'
$p = New-ScheduledTaskPrincipal -UserId '<usuario>' -LogonType Interactive
Register-ScheduledTask -TaskName 'dbm-shotw' -Action $a -Principal $p -Force | Out-Null; Start-ScheduledTask -TaskName 'dbm-shotw'; Start-Sleep 10
Get-Item C:\Users\<usuario>\dbm\shotw.png -EA 0 | % Length
