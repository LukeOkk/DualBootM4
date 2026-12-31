# Apaga o enciende la pantalla nativa (IDD) sin tocar la Ext. Nunca reinicia.   Orden de cada prueba: idd -Apaga, prueba, idd -Enciende
#   -Apaga      la imagen pasa a la de reserva; bien = Ext en State=3 y Adopt=3.   Para antes el servicio de CEC, que habla con la Ext.
#   -Enciende   la vuelve a poner; bien = State=4 y el monitor dice que recibe imagen.   -Completo: con encender-auto.ps1 (fija el modo guardado y vigila 30 s)
param([switch]$Apaga, [switch]$Enciende, [switch]$Completo)
. "$PSScriptRoot\comun-drr.ps1"; $ps = "$env:SystemRoot\System32\WindowsPowerShell\v1.0\powershell.exe"
function Espera([string]$re, [int]$seg) { $fin = (Get-Date).AddSeconds($seg); do { $s = Invoke-Ctl 'status'; if ($s -match $re -or $Rc -eq 'SIN RESPUESTA') { break }; Start-Sleep -Milliseconds 500 } while ((Get-Date) -lt $fin); $s }
function Primera([string]$s) { ($s -split "`n")[0].Trim() }
function Cambia([string]$como) { $t = Invoke-ConTiempo $ps "-NoProfile -Command `"$como-PnpDevice -InstanceId '$Idd' -Confirm:`$false`"" 45; if ($Rc -ne 0) { Write-Paso "$como la IDD: rc=$Rc $t"; return $false }; $true }
$ya = "$((Get-PnpDevice -InstanceId $Idd).Status)"
if ($Apaga) {
    if (Get-Process cs2, ffxvi -ErrorAction SilentlyContinue) { throw 'hay un juego abierto' }
    Stop-Service AppleHdmiCec -ErrorAction SilentlyContinue; Write-Paso 'IDD: apagar'; if ($ya -eq 'OK' -and -not (Cambia 'Disable')) { exit 1 }
    $s = Espera 'State=3[\s\S]*Adopt=3\b' 40; Write-Paso (Primera $s); if ($s -match 'State=3[\s\S]*Adopt=3\b') { Write-Paso 'IDD APAGADA, Ext lista'; exit 0 }; Write-Paso 'la Ext no quedo en State=3'; exit 1
}
if ($Enciende) {
    if ($Completo) { & "$H\encender-auto.ps1" -SinEnlace | Out-Host; $rc = $LASTEXITCODE; Start-Service AppleHdmiCec -ErrorAction SilentlyContinue; exit $rc }
    Write-Paso 'IDD: encender'; if ($ya -ne 'OK' -and -not (Cambia 'Enable')) { exit 1 }
    $s = Espera 'State=4\b[\s\S]*Active=\d{3,}' 12; if ($s -notmatch 'State=4\b') { Write-Paso 'Windows no la eligio sola: DisplaySwitch /internal'; & "$env:SystemRoot\System32\DisplaySwitch.exe" /internal; $s = Espera 'State=4\b[\s\S]*Active=\d{3,}' 15 }
    ($s -split "`n")[0, 3] | ForEach-Object { Write-Paso "$_".Trim() }; $m = Get-Monitor; for ($i = 0; $i -lt 5 -and -not $m.Bien; $i++) { Start-Sleep 1; $m = Get-Monitor }; Write-Paso $m.Texto
    Start-Service AppleHdmiCec -ErrorAction SilentlyContinue
    if ($s -match 'State=4\b' -and $m.Bien) { Write-Paso 'IDD ENCENDIDA y el monitor recibe imagen'; exit 0 }; Write-Paso 'IDD encendida, pero SIN prueba de imagen'; exit 1
}
"IDD $ya | $(Primera (Invoke-Ctl 'status')) | $((Get-Monitor).Texto)"
