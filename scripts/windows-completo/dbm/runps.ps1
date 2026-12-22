param([string]$Script, [string]$Salida = 'C:\Users\<usuario>\dbm\runps.txt')
Remove-Item $Salida -EA 0
$a = New-ScheduledTaskAction -Execute 'cmd.exe' -Argument "/c powershell -NoProfile -ExecutionPolicy Bypass -File C:\Users\<usuario>\dbm\$Script > $Salida 2>&1"
$p = New-ScheduledTaskPrincipal -UserId <usuario> -LogonType Interactive
Register-ScheduledTask -TaskName dbm-runps -Action $a -Principal $p -Force | Out-Null; Start-ScheduledTask -TaskName dbm-runps
for ($i = 0; $i -lt 30 -and (Get-ScheduledTask -TaskName dbm-runps).State -eq 'Running'; $i++) { Start-Sleep 1 }
Start-Sleep 1; Get-Content $Salida -EA 0
