# DualBootM4 · pasos tras el arranque con el perfil HDMI. Idempotente: solo hace lo que falte.
#   -Gpu   : el proxy encendió el dominio GFX en este arranque (el host lo comprueba en el log); sin él no se arma el render.
#   -Modo  : modo a fijar cuando se acaba de activar la pantalla HDMI (no se toca si ya estaba activa).
param([switch]$Gpu, [string]$Modo = '2560x1440@120')
Set-Location C:\Users\<usuario>\dbm
$idd = 'ROOT\DISPLAY\0000'; $agx = 'ACPI\AURA8132\0'
powershell -NoProfile -ExecutionPolicy Bypass -File ajustes-clave.ps1
function GpuOk { [bool]((cmd /c "dx11-clear.exe 2>&1" | select -Last 1) -match 'RESULTADO OK') }
$ok = GpuOk
if (-not $ok -and $Gpu) {
  if ((Get-PnpDevice -InstanceId $idd -EA 0).Status -eq 'OK') { Disable-PnpDevice -InstanceId $idd -Confirm:$false -EA 0; Start-Sleep 6 }   # reiniciar la GPU con la IDD activa da 0xCE
  powershell -NoProfile -ExecutionPolicy Bypass -File armar-render.ps1 -Trabajo | Out-Null
  pnputil /restart-device $agx | Out-Null; Start-Sleep 20
  powershell -NoProfile -ExecutionPolicy Bypass -File exes2.ps1 | Out-Null
  $ok = GpuOk; 'gpu: armada -> ' + $ok
} else { 'gpu: ' + $(if ($ok) { 'ya funcionaba' } else { 'sin encendido del proxy en este arranque: no se arma' }) }
if ((Get-PnpDevice -InstanceId $idd -EA 0).Status -ne 'OK') {
  Enable-PnpDevice -InstanceId $idd -Confirm:$false; Start-Sleep 10
  Start-ScheduledTask -TaskName dbm-dsw; Start-Sleep 12
  powershell -NoProfile -ExecutionPolicy Bypass -File runmodos.ps1 -Set $Modo | sls 'cambio' | % Line
  'pantalla: activada'
} else { 'pantalla: ya estaba activa' }
$d = Get-PnpDevice -InstanceId $agx; 'ESTADO gpu=' + $ok + ' ' + $d.Status + ' pantalla=' + (Get-PnpDevice -InstanceId $idd).Status
