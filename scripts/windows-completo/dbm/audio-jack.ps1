# DualBootM4 · prueba del jack (AppleAopAudio 0.2.13.4 / 0013c) · lo corre el portátil por SSH.
# -Fase estado   : versión del driver, estado de NTAS0081, T8132Status en hex y endpoints de audio.
# -Fase instalar : pnputil /add-driver de la 0.2.13.6 (0013e, inf b4a69411…) /install, y después estado.
# -Fase run      : T8132BootPolicy=1 en Device Parameters, restart-device de NTAS0081, y después estado.
# -Fase codec-off / codec-on : deshabilita o habilita el USB Audio CODEC (08BB:2902).
param([ValidateSet("estado","instalar","run","codec-off","codec-on")][string]$Fase = "estado")
$ErrorActionPreference = "Stop"
$id = "ACPI\NTAS0081\0"
$dp = "HKLM:\SYSTEM\CurrentControlSet\Enum\ACPI\NTAS0081\0\Device Parameters"
$inf = "C:\Users\<usuario>\dbm-windows\build\AppleAopAudio-20261216-225401\AppleAopAudio.inf"
function Estado {
  $d = Get-PnpDevice -InstanceId $id
  $ver = (Get-PnpDeviceProperty -InstanceId $id -KeyName DEVPKEY_Device_DriverVersion).Data
  $prob = (Get-PnpDeviceProperty -InstanceId $id -KeyName DEVPKEY_Device_ProblemCode).Data
  "NTAS0081: $($d.Status) problema $prob | driver $ver | $($d.FriendlyName)"
  $p = Get-ItemProperty -Path $dp -ErrorAction SilentlyContinue
  "T8132BootPolicy = $($p.T8132BootPolicy)"
  if ($p.T8132Status) { "T8132Status " + (($p.T8132Status | ForEach-Object { $_.ToString("x2") }) -join "") }
  Get-PnpDevice -PresentOnly -Class AudioEndpoint | ForEach-Object { "  endpoint: $($_.Status) $($_.FriendlyName)" }
  Get-PnpDevice -PresentOnly | Where-Object { $_.InstanceId -like "USB\VID_08BB&PID_2902&MI_00*" } | ForEach-Object { "  codec USB: $($_.Status) $($_.InstanceId)" }
}
switch ($Fase) {
  "estado" { Estado }
  "instalar" {
    if ((Get-FileHash $inf).Hash.Substring(0,8) -ne "B4A69411") { "inf inesperado"; exit 2 }
    pnputil /add-driver "$inf" /install | Out-String
    Start-Sleep -Seconds 10
    Estado
  }
  "run" {
    New-ItemProperty -Path $dp -Name T8132BootPolicy -PropertyType DWord -Value 1 -Force | Out-Null
    "T8132BootPolicy=1 escrito; restart-device"
    $t0 = Get-Date
    pnputil /restart-device "$id" | Out-String
    Start-Sleep -Seconds 14
    "tras restart-device ($([int]((Get-Date)-$t0).TotalSeconds) s)"
    Estado
  }
  "codec-off" {
    Get-PnpDevice -PresentOnly | Where-Object { $_.InstanceId -like "USB\VID_08BB&PID_2902&MI_00*" } | Disable-PnpDevice -Confirm:$false
    Start-Sleep -Seconds 3; Estado
  }
  "codec-on" {
    Get-PnpDevice | Where-Object { $_.InstanceId -like "USB\VID_08BB&PID_2902&MI_00*" } | Enable-PnpDevice -Confirm:$false
    Start-Sleep -Seconds 3; Estado
  }
}
Write-VolumeCache C
