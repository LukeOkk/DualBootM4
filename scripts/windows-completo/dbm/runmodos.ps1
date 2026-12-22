param([string]$Set = '')
$o = 'C:\Users\<usuario>\dbm\modos.txt'; Remove-Item $o -EA 0
$a = New-ScheduledTaskAction -Execute 'cmd.exe' -Argument "/c powershell -NoProfile -ExecutionPolicy Bypass -File C:\Users\<usuario>\dbm\modos.ps1 $Set > $o 2>&1"
$p = New-ScheduledTaskPrincipal -UserId <usuario> -LogonType Interactive
Register-ScheduledTask -TaskName dbm-modos -Action $a -Principal $p -Force | Out-Null
Start-ScheduledTask -TaskName dbm-modos
for ($i = 0; $i -lt 20 -and (Get-ScheduledTask -TaskName dbm-modos).State -eq 'Running'; $i++) { Start-Sleep 1 }
Start-Sleep 1; Get-Content $o -EA 0
