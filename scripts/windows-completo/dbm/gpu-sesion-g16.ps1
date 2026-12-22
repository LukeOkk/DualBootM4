# DualBootM4 · sesión G16 de GPU. Reiniciar en frío antes y justo después de exportar el .reg.
# 0 o 8 (8 solo hasta 6) en 0.1.902..905. Flags 18 desde 0.1.903, obligatorio para 12..15.
# StopAfter 13..15 desde 0.1.904. Para 16..19 solo 0.1.905.0 con Flags 50 (0x32)
# o 114 (0x72, mantener el drenaje). La etapa 19 comprueba el contrato y no envía trabajo.
# -Fase estado : GPU0, clave del controlador, valores y copia .reg (sin escribir nada en el registro de GPU0).
# -Fase armar  : valores de la sesión (REG_DWORD), AgxwBootArm el último, restart-device de GPU0, lectura de Outcome/Trace.
param([ValidateSet("estado","armar")][string]$Fase = "estado", [ValidateRange(1,19)][int]$StopAfter = 6, [ValidateSet(0,8,18,50,114)][int]$Flags = 8)
$ErrorActionPreference = "Stop"
$dir = Join-Path $env:USERPROFILE "dbm"; New-Item -ItemType Directory -Force -Path $dir | Out-Null
$ts = (Get-Date).ToUniversalTime().ToString("yyyyMMddTHHmmssZ")
$devs = @(Get-PnpDevice | Where-Object { $_.InstanceId -like "ACPI\AURA8132*" })
if ($devs.Count -ne 1) { "GPU0: se esperaba 1 instancia ACPI\AURA8132, hay $($devs.Count)"; $devs | Format-Table -AutoSize Status,InstanceId | Out-String; exit 2 }
$id = $devs[0].InstanceId
$drv = (Get-PnpDeviceProperty -InstanceId $id -KeyName DEVPKEY_Device_Driver).Data
$prob = (Get-PnpDeviceProperty -InstanceId $id -KeyName DEVPKEY_Device_ProblemCode).Data
$inf = (Get-PnpDeviceProperty -InstanceId $id -KeyName DEVPKEY_Device_DriverInfPath).Data
$ver = (Get-PnpDeviceProperty -InstanceId $id -KeyName DEVPKEY_Device_DriverVersion).Data
if (-not $drv -or $drv -notlike "{4d36e968-e325-11ce-bfc1-08002be10318}\*") { "GPU0 sin clave de controlador Display: '$drv'"; exit 3 }
$key = "HKLM:\SYSTEM\CurrentControlSet\Control\Class\$drv"
"GPU0 $id | estado $($devs[0].Status) problema $prob | $inf ${ver} | clave $drv"
function Show-Values {
  $k = Get-Item $key
  foreach ($n in $k.GetValueNames()) {
    if ($n -notlike "Agxw*") { continue }
    $v = $k.GetValue($n, $null, "DoNotExpandEnvironmentNames"); $t = $k.GetValueKind($n)
    if ($n -eq "AgxwG16CrashLog") {
      "  $n [$t $($v.Length) B] contenido omitido, comprobar sesión y SHA-256 en el .reg"
      continue
    }
    if ($t -eq "Binary") { "  $n [Binary $($v.Length) B] " + (($v | ForEach-Object { $_.ToString("x2") }) -join "") }
    elseif ($t -eq "DWord") { "  $n [DWord] 0x" + $v.ToString("x8") }
    else { "  $n [$t] $v" }
  }
}
Show-Values
$regpath = "HKLM\SYSTEM\CurrentControlSet\Control\Class\$drv"
reg export $regpath "$dir\gpu0-$Fase-$ts.reg" /y | Out-Null
if ($LASTEXITCODE -ne 0) { "Falló la copia del registro de GPU0. No armo."; exit 8 }
"copia: $dir\gpu0-$Fase-$ts.reg"
if ($Fase -eq "estado") { exit 0 }

# --- armar
if ($StopAfter -ge 16) {
  if ($ver -ne "0.1.905.0") { "GPU0 lleva ${ver}. StopAfter 16..19 requiere 0.1.905.0. No armo."; exit 6 }
  if ($Flags -notin 50,114) { "StopAfter 16..19 solo con Flags 50 o 114"; exit 7 }
  if ($Flags -eq 114) {
    $svc = (Get-PnpDeviceProperty -InstanceId $id -KeyName DEVPKEY_Device_Service).Data
    if ($svc -ne "AppleAgxWddmJ773gProbe") { "Servicio '${svc}' incompatible con Flags 114. No armo."; exit 6 }
  }
  if ($StopAfter -eq 19) { "Etapa 19 sin envío. Se espera UNSUPPORTED." }
} else {
  if ($Flags -in 50,114) { "Flags 50 o 114 solo con StopAfter 16..19"; exit 7 }
  if ($Flags -eq 8 -and $StopAfter -gt 6) { "Flags 8 solo vale hasta StopAfter 6"; exit 7 }
  if ($StopAfter -ge 12 -and $Flags -ne 18) { "StopAfter 12..15 solo con Flags 18 (0x12)"; exit 7 }
  $versiones = @("0.1.904.0", "0.1.905.0")
  if ($StopAfter -le 12) { $versiones += "0.1.903.0" }
  if ($Flags -ne 18) { $versiones += "0.1.902.0" }
  if ($ver -notin $versiones) { "GPU0 lleva ${ver}. Se requiere una de $versiones. No armo."; exit 6 }
}
if ((Get-Item $key).GetValueNames() -contains "AgxwBootArm") { "AgxwBootArm ya existe (armado residual): no sigo"; exit 4 }
if ($ver -eq "0.1.905.0" -and (Test-Path -LiteralPath "HKLM:\SYSTEM\CurrentControlSet\Control\AppleAgxWddmG16Probe")) {
  "La sonda ya tomó este arranque. No reinicio GPU0. Reiniciar en frío."
  exit 4
}
$want = [ordered]@{ AgxwStartMode = 0x47313642; AgxwDiagnosticHardwareProfile = 12; AgxwG16StopAfter = $StopAfter; AgxwG16Flags = $Flags }
foreach ($n in $want.Keys) { New-ItemProperty -Path $key -Name $n -PropertyType DWord -Value ([int]$want[$n]) -Force | Out-Null }
if ((Get-Item $key).GetValueNames() -contains "AgxwG16TimebaseHz") { Remove-ItemProperty -Path $key -Name AgxwG16TimebaseHz }
$k = Get-Item $key
foreach ($n in $want.Keys) {
  if ($k.GetValueKind($n) -ne "DWord" -or [uint32]$k.GetValue($n) -ne [uint32]$want[$n]) { "valor $n incorrecto tras escribir: no armo"; exit 5 }
}
# AgxwG16ConsumeArm incrementa el DWORD y salta el cero. GetValue lo lee como Int32.
$anterior = 0L
if ($k.GetValueNames() -contains "AgxwG16Session" -and $k.GetValueKind("AgxwG16Session") -eq "DWord") {
  $anterior = [long]$k.GetValue("AgxwG16Session")
}
$sesion = ($anterior + 1L) -band 4294967295L
if ($sesion -eq 0) { $sesion = 1L }
"valores comprobados; armo (AgxwBootArm = 0x47313642, el último) y reinicio GPU0"
New-ItemProperty -Path $key -Name AgxwBootArm -PropertyType DWord -Value 0x47313642 -Force | Out-Null
$t0 = Get-Date
pnputil /restart-device "$id" | Out-String
$restart = $LASTEXITCODE
if ($restart -ne 0) { "FALLO G16 restart-device ($restart). Exporto para diagnóstico." }
Start-Sleep -Seconds 8
# G16O v2, struct agxw_g16_outcome en agxw_g16_boot.h. El registro puede seguir
# mostrando el resultado anterior incluso después de consumirse el armado.
$espera = 8
while ($true) {
  $k = Get-Item $key
  $o = $k.GetValue("AgxwG16BootOutcome")
  $actual = ($o -is [byte[]] -and $o.Length -eq 240 -and
             [BitConverter]::ToUInt32($o, 0) -eq 0x4f363147 -and
             [BitConverter]::ToUInt32($o, 176) -eq 2 -and
             [BitConverter]::ToUInt32($o, 180) -eq 240 -and
             [BitConverter]::ToUInt64($o, 200) -eq $sesion)
  if ($actual -and $k.GetValueNames() -notcontains "AgxwBootArm") { break }
  if ($espera -ge 60) {
    "TIMEOUT G16 tras 60 s. Falta Outcome de la sesión $sesion o sigue presente AgxwBootArm. Exporto para diagnóstico."
    break
  }
  Start-Sleep -Seconds 2
  $espera += 2
}
"tras restart-device ($([int]((Get-Date)-$t0).TotalSeconds) s): estado $((Get-PnpDevice -InstanceId $id).Status) problema $((Get-PnpDeviceProperty -InstanceId $id -KeyName DEVPKEY_Device_ProblemCode).Data)"
"AgxwBootArm presente después: " + ((Get-Item $key).GetValueNames() -contains "AgxwBootArm")
Show-Values
reg export $regpath "$dir\gpu0-despues-$ts.reg" /y | Out-Null
if ($LASTEXITCODE -ne 0) { "FALLO G16 al exportar. Reiniciar en frío AHORA."; exit 8 }
Write-VolumeCache C
"copia: $dir\gpu0-despues-$ts.reg"
if ($StopAfter -ge 8) { "Reiniciar en frío AHORA, incluso si se solicitó drenaje continuo." }
