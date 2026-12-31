# Enciende la IDD en el modo de modo-preferido.txt y la vigila 30 s; si falla la apaga. Nunca reinicia ni pide nada.
param([switch]$SinEnlace) # el enlace USB con la portatil esta caido y ella dijo que en este arranque se puede
$ErrorActionPreference = "Stop"; . "$PSScriptRoot\comun.ps1"; if ($SinEnlace) { function Assert-Enlace { Write-Paso 'enlace: caido; permitido en este arranque por la portatil' } }; $h = $PSScriptRoot; $idd = $(if ($cual = (Get-ItemProperty 'HKLM:\SOFTWARE\DualBootM4\Idd' -ErrorAction SilentlyContinue).Instancia) { $cual } else { 'ROOT\DISPLAY\0000' }); $b = "C:\ProgramData\DualBootM4\instalar\dbm\build"; $iddLog = "C:\ProgramData\DualBootM4\idd.log"
function Get-Estado { & "$h\dispext_ctl.exe" status | Out-String }
function Stop-Nativa([string]$por) { (Get-Estado) -split "`n" | Select-Object -First 8 | % { Write-Paso $_.Trim() }; Write-Paso "FALLO: $por. Apago solo la IDD."; Disable-PnpDevice -InstanceId $idd -Confirm:$false; Write-VolumeCache C; exit 1 }
if ((Get-Estado) -notmatch "State=3[\s\S]*Adopt=3\b") { throw "Ext no esta lista" }
$c = if (Test-Path $iddLog) { (Get-Content $iddLog).Count } else { 0 }; Assert-Enlace; Write-Paso 'encender la IDD'; Enable-PnpDevice -InstanceId $idd -Confirm:$false
$fin = (Get-Date).AddSeconds(20); do { Start-Sleep 1; if (Test-Path $iddLog) { $n = Get-Content $iddLog | Select-Object -Skip $c } else { $n = @(); if ((Get-Estado) -match 'State=4\b') { break } } } while (-not ($n -match 'MonitorArrival') -and (Get-Date) -lt $fin)
$n | Select-Object -First 25 | Out-Host
if (-not ($n -match 'MonitorArrival= 0x0+$') -and (Get-Estado) -notmatch 'State=4\b') { Stop-Nativa 'el monitor no llego a Windows' } # desde la 0.1.47.0 el registro lo escribe otro hilo y puede ir con retraso
& "$env:SystemRoot\System32\DisplaySwitch.exe" /internal; Start-Sleep 8
if (Test-Path "$h\modo-preferido.txt") { & "$h\modos.ps1" -Set ((Get-Content "$h\modo-preferido.txt" -TotalCount 1).Trim()) | ? { $_ -notmatch 'modos \(' } | Out-Host }; Start-Sleep 3
$m = Start-Process "$b\medir.exe" -ArgumentList 36 -PassThru -WindowStyle Normal -RedirectStandardOutput "$h\salto-final-medir.txt"
$v = @(); for ($i = 0; $i -lt 16; $i++) {
    $s = Get-Estado; $k = [int][regex]::Match($s, 'SwapCount=(\d+)').Groups[1].Value; $v += $k
    if ($s -notmatch 'State=4\b' -or $s -notmatch 'LastError=0\b') { if (-not $m.HasExited) { $m.Kill() }; Write-Paso ($s -split "`n")[0].Trim(); Stop-Nativa "vigilancia, muestra $i" }
    Start-Sleep 2
}
Write-Paso "SwapCount en 30 s: $($v -join ' ')"; ($s -split "`n")[0..4] | Out-Host
if ($v[-1] -le $v[0]) { Stop-Nativa 'SwapCount no sube con movimiento' }
Write-Paso 'NATIVA ENCENDIDA y estable 30 s'; Write-VolumeCache C; exit 0
