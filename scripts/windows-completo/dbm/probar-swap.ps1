# Lanza dx11-swap (x64) con una máscara (1 flip, 2 flip-seq, 4 blt) en la sesión interactiva, captura la pantalla
# a mitad y cuenta los cuadros que llegan al monitor.
param([int]$Mask = 1, [int]$W = 1024, [int]$H = 768, [string]$Tag = 'a')
Set-Location C:\Users\<usuario>\dbm
$dc = 'C:\Users\<usuario>\dbm\dispext_ctl.exe'
function Swaps { [int]((& $dc status | sls 'SwapCount') -replace '.*SwapCount=(\d+).*','$1') }
Remove-Item "swap-$Tag.txt" -EA 0
$a = New-ScheduledTaskAction -Execute 'cmd.exe' -Argument "/c C:\Users\<usuario>\dbm\dx11-swap-x64.exe C:\Users\<usuario>\dbm\swap-$Tag.txt 14 $Mask $W $H" -WorkingDirectory C:\Users\<usuario>\dbm
$p = New-ScheduledTaskPrincipal -UserId <usuario> -LogonType Interactive -RunLevel Limited
Register-ScheduledTask -TaskName dbm-swap -Action $a -Principal $p -Force | Out-Null; Start-ScheduledTask -TaskName dbm-swap
Start-Sleep 4
$s1 = Swaps; Start-Sleep 4; $s2 = Swaps
powershell -NoProfile -ExecutionPolicy Bypass -File caph.ps1 | Out-Null
Copy-Item cap.png "cap-swap-$Tag.png" -Force -EA 0
Start-Sleep 8
"mascara $Mask ${W}x${H}: cuadros/s al monitor = " + (($s2 - $s1) / 4)
Get-Content "swap-$Tag.txt" -EA 0 | select -Last 5 | % { $_.Substring(0, [Math]::Min(170, $_.Length)) }
