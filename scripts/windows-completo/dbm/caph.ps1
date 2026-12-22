# Captura sin ventana de consola visible: tarea que lanza powershell oculto
Remove-Item C:\Users\<usuario>\dbm\cap.png, C:\Users\<usuario>\dbm\capcs2.png -EA 0
$a = New-ScheduledTaskAction -Execute 'powershell.exe' -Argument '-NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -Command "Start-Sleep 3; & C:\Users\<usuario>\dbm\cap.ps1"'
$p = New-ScheduledTaskPrincipal -UserId <usuario> -LogonType Interactive
Register-ScheduledTask -TaskName dbm-cap -Action $a -Principal $p -Force | Out-Null; Start-ScheduledTask -TaskName dbm-cap
for ($i = 0; $i -lt 30 -and -not (Test-Path C:\Users\<usuario>\dbm\capcs2.png); $i++) { Start-Sleep 1 }
Start-Sleep 1; Test-Path C:\Users\<usuario>\dbm\capcs2.png
