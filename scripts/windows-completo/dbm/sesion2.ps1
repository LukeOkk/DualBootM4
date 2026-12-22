# Ejecuta un .ps1 dentro de la sesión interactiva de <usuario> (tarea programada interactiva) y devuelve su salida.
param([Parameter(Mandatory=$true)][string]$Script, [string]$ScriptArgs = "", [int]$TimeoutS = 120)
$out = "C:\Users\<usuario>\dbm\sesion2-salida.txt"
Remove-Item $out -ErrorAction SilentlyContinue
$arg = "-NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -Command `"& '$Script' $ScriptArgs *> '$out'`""
$a = New-ScheduledTaskAction -Execute "powershell.exe" -Argument $arg
$p = New-ScheduledTaskPrincipal -UserId "<usuario>" -LogonType Interactive -RunLevel Highest
Register-ScheduledTask -TaskName "DualBootM4 Sesion2" -Action $a -Principal $p -Force | Out-Null
Start-ScheduledTask -TaskName "DualBootM4 Sesion2"
$t0 = Get-Date
Start-Sleep -Seconds 3
while ((Get-ScheduledTask -TaskName "DualBootM4 Sesion2").State -eq "Running" -and ((Get-Date) - $t0).TotalSeconds -lt $TimeoutS) { Start-Sleep 2 }
if (Test-Path $out) { Get-Content $out } else { "sin salida" }
