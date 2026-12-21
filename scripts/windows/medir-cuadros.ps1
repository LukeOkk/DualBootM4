# Mide cuántos cuadros por segundo llegan al monitor (SwapCount del controlador HDMI) mientras una ventana D3D11 anima.
param([int]$Segundos = 8, [string]$Dc = 'C:\Users\<usuario>\dbm-windows\build\EXT-0126-5\AppleDisplayExt\dispext_ctl.exe')
Set-Location C:\Users\<usuario>\dbm
function Swaps { [int]((& $Dc status | sls 'SwapCount') -replace '.*SwapCount=(\d+).*','$1') }
# estímulo por CPU: una consola que desplaza texto sin parar (no depende de la GPU)
$a = New-ScheduledTaskAction -Execute 'cmd.exe' -Argument '/c mode con cols=160 lines=50 & for /l %i in (1,1,60000) do @echo linea %i ---- prueba de cuadros ---- 0123456789 abcdefghijklmnopqrstuvwxyz ----'
$p = New-ScheduledTaskPrincipal -UserId <usuario> -LogonType Interactive -RunLevel Limited
Register-ScheduledTask -TaskName dbm-swap -Action $a -Principal $p -Force | Out-Null; Start-ScheduledTask -TaskName dbm-swap
Start-Sleep 3
$c0 = (Get-Process WUDFHost, dwm -EA 0 | measure CPU -Sum).Sum
$s1 = Swaps; $t = Get-Date; Start-Sleep $Segundos; $s2 = Swaps; $dt = ((Get-Date) - $t).TotalSeconds
$c1 = (Get-Process WUDFHost, dwm -EA 0 | measure CPU -Sum).Sum
Stop-ScheduledTask -TaskName dbm-swap -EA 0; Get-Process cmd -EA 0 | ? { $_.MainWindowTitle -match 'cmd' } | Out-Null
'cuadros/s al monitor: {0:N1} | CPU de dwm+WUDFHost: {1:N2} nucleos' -f (($s2 - $s1) / $dt), (($c1 - $c0) / $dt)
