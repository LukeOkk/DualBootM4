param([string]$Exe = 'dx11-swap.exe', [int]$Espera = 60, [int]$Segs = 2, [int]$Mask = 7, [int]$W = 1280, [int]$H = 720)
$out = "C:\Users\<usuario>\dbm\swap-" + [IO.Path]::GetFileNameWithoutExtension($Exe) + ".txt"
Remove-Item $out -EA 0
$a = New-ScheduledTaskAction -Execute "cmd.exe" -Argument "/c set AURORA_VERBOSE_LOG=1&& C:\Users\<usuario>\dbm\$Exe $out $Segs $Mask $W $H" -WorkingDirectory C:\Users\<usuario>\dbm
$p = New-ScheduledTaskPrincipal -UserId <usuario> -LogonType Interactive -RunLevel Limited
Register-ScheduledTask -TaskName dbm-swap -Action $a -Principal $p -Force | Out-Null
Start-ScheduledTask -TaskName dbm-swap
$t0 = Get-Date
do { Start-Sleep 2; $st = (Get-ScheduledTask -TaskName dbm-swap).State } while ($st -eq 'Running' -and ((Get-Date) - $t0).TotalSeconds -lt $Espera)
if ($st -eq 'Running') { Stop-ScheduledTask -TaskName dbm-swap; "TIEMPO AGOTADO" }
"resultado tarea: " + (Get-ScheduledTaskInfo -TaskName dbm-swap).LastTaskResult
Get-Content $out -EA 0
