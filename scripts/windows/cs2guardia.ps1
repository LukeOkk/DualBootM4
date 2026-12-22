# Vigila la primera falta de GPU durante una tanda de CS2: guarda el registro del driver y cierra CS2 antes del 3.er paro.
param([int]$Segundos = 400, [switch]$NoCerrar)
Set-Location C:\Users\<usuario>\dbm
$drv = (Get-PnpDeviceProperty -InstanceId 'ACPI\AURA8132\0' -KeyName DEVPKEY_Device_Driver).Data
$k = 'HKLM:\SYSTEM\CurrentControlSet\Control\Class\' + $drv
function Est { $p = Get-ItemProperty $k; [pscustomobject]@{ f = [int]$p.AgxwG15ContextFaults; r = [int]$p.AgxwG15Recoveries; hi = [int64]$p.AgxwFaultAddrHi; lo = [int64]$p.AgxwFaultAddrLo; pid_ = $p.AgxwFaultPid; fen = [int]$p.AgxwRefusedFenceSeen; ren = [int64]$p.AgxwHwRenderCount } }
$e0 = Est; $t0 = Get-Date; $ult = $e0.ren; $visto = $false
"inicio: faltas=$($e0.f) recuperaciones=$($e0.r)"
while (((Get-Date) - $t0).TotalSeconds -lt $Segundos) {
  Start-Sleep -Milliseconds 700
  $e = Est
  if ($e.f -ne $e0.f -or $e.r -ne $e0.r) {
    $s = [int]((Get-Date) - $t0).TotalSeconds
    ("FALTA a los {0} s: faltas={1} recuperaciones={2} direccion=0x{3:X}{4:X8} pid={5}" -f $s, $e.f, $e.r, $e.hi, $e.lo, $e.pid_)
    Copy-Item cs2v6.log cs2v6-falta.log -Force -EA 0
    if (-not $NoCerrar) { Get-Process cs2 -EA 0 | Stop-Process -Force; 'cs2 cerrado' }
    $visto = $true; break
  }
  if (-not (Get-Process cs2 -EA 0) -and ((Get-Date) - $t0).TotalSeconds -gt 60) { 'cs2 ya no está'; break }
}
if (-not $visto) { "sin faltas en $([int]((Get-Date) - $t0).TotalSeconds) s; trabajos de render +$((Est).ren - $e0.ren)" }
'registro: ' + (Get-Item cs2v6.log -EA 0).Length + ' bytes'
