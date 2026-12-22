# DualBootM4 · diagnóstico D6 de GPU (sonda 0.1.902, StopAfter <= 6, Flags 8 = sin escrituras AXI2AF) · lo corre el portátil por SSH.
# -Fase estado : GPU0, clave del controlador, valores y copia .reg (sin escribir nada en el registro de GPU0).
# -Fase armar  : valores de la sesión (REG_DWORD), AgxwBootArm el último, restart-device de GPU0, lectura de Outcome/Trace.
param([ValidateSet("estado","armar")][string]$Fase = "estado", [ValidateRange(1,6)][int]$StopAfter = 6, [ValidateSet(8)][int]$Flags = 8)
$ErrorActionPreference = "Stop"
$dir = "C:\Users\<usuario>\dbm"; New-Item -ItemType Directory -Force -Path $dir | Out-Null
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
"GPU0 $id | estado $($devs[0].Status) problema $prob | $inf $ver | clave $drv"
function Show-Values {
  $k = Get-Item $key
  foreach ($n in $k.GetValueNames()) {
    if ($n -notlike "Agxw*") { continue }
    $v = $k.GetValue($n, $null, "DoNotExpandEnvironmentNames"); $t = $k.GetValueKind($n)
    if ($t -eq "Binary") { "  $n [Binary $($v.Length) B] " + (($v | ForEach-Object { $_.ToString("x2") }) -join "") }
    elseif ($t -eq "DWord") { "  $n [DWord] 0x" + ([uint32]$v).ToString("x8") }
    else { "  $n [$t] $v" }
  }
}
Show-Values
$regpath = "HKLM\SYSTEM\CurrentControlSet\Control\Class\$drv"
reg export $regpath "$dir\gpu0-$Fase-$ts.reg" /y | Out-Null
"copia: $dir\gpu0-$Fase-$ts.reg"
if ($Fase -eq "estado") { exit 0 }

# --- armar
if ($ver -ne "0.1.902.0") { "GPU0 lleva $ver, no la sonda 0.1.902.0: una sonda antigua ignora el bit 3 y escribiría AXI2AF; no armo"; exit 6 }
if ((Get-Item $key).GetValueNames() -contains "AgxwBootArm") { "AgxwBootArm ya existe (armado residual): no sigo"; exit 4 }
$want = [ordered]@{ AgxwStartMode = 0x47313642; AgxwDiagnosticHardwareProfile = 12; AgxwG16StopAfter = $StopAfter; AgxwG16Flags = $Flags }
foreach ($n in $want.Keys) { New-ItemProperty -Path $key -Name $n -PropertyType DWord -Value ([int]$want[$n]) -Force | Out-Null }
if ((Get-Item $key).GetValueNames() -contains "AgxwG16TimebaseHz") { Remove-ItemProperty -Path $key -Name AgxwG16TimebaseHz }
$k = Get-Item $key
foreach ($n in $want.Keys) {
  if ($k.GetValueKind($n) -ne "DWord" -or [uint32]$k.GetValue($n) -ne [uint32]$want[$n]) { "valor $n incorrecto tras escribir: no armo"; exit 5 }
}
"valores comprobados; armo (AgxwBootArm = 0x47313642, el último) y reinicio GPU0"
New-ItemProperty -Path $key -Name AgxwBootArm -PropertyType DWord -Value 0x47313642 -Force | Out-Null
$t0 = Get-Date
pnputil /restart-device "$id" | Out-String
Start-Sleep -Seconds 8
"tras restart-device ($([int]((Get-Date)-$t0).TotalSeconds) s): estado $((Get-PnpDevice -InstanceId $id).Status) problema $((Get-PnpDeviceProperty -InstanceId $id -KeyName DEVPKEY_Device_ProblemCode).Data)"
"AgxwBootArm presente después: " + ((Get-Item $key).GetValueNames() -contains "AgxwBootArm")
Show-Values
reg export $regpath "$dir\gpu0-despues-$ts.reg" /y | Out-Null
Write-VolumeCache C
"copia: $dir\gpu0-despues-$ts.reg"
