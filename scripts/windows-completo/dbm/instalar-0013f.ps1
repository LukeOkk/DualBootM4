$ErrorActionPreference = "Stop"
$id = "ACPI\NTAS0081\0"
$key = "HKLM:\SYSTEM\CurrentControlSet\Enum\$id\Device Parameters"
$pkg = "C:\Users\<usuario>\dbm-windows\build\AppleAopAudio-20261217-152948"
$old = Get-CimInstance Win32_PnPSignedDriver | Where-Object { $_.DeviceID -eq $id }
"antes: $($old.DriverVersion) $($old.InfName)"
$backup = "C:\Users\<usuario>\dbm-windows\respaldo-0013e"
if (-not (Test-Path "$backup\*\*.inf") -and -not (Test-Path "$backup\*.inf")) {
  New-Item -ItemType Directory -Force $backup | Out-Null
  pnputil.exe /export-driver $old.InfName $backup | Out-Null
  if ($LASTEXITCODE -ne 0) { throw "fallo exportando 0013e" }
}
Get-ChildItem -Recurse $backup -Include *.inf,*.sys | ForEach-Object { $_.FullName + " " + (Get-FileHash $_.FullName).Hash.Substring(0,8) }
foreach ($n in 'SpeakerAllowRenderJ773g','SpeakerAudibleJ773g') { New-ItemProperty -LiteralPath $key -Name $n -PropertyType DWord -Value 0 -Force | Out-Null }
New-ItemProperty -LiteralPath $key -Name SpeakerCeilingJ773g -PropertyType DWord -Value 80 -Force | Out-Null
$o = pnputil.exe /add-driver "$pkg\AppleAopAudio.inf" /install 2>&1
$o | Select-Object -Last 6
"rc=$LASTEXITCODE"
$new = Get-CimInstance Win32_PnPSignedDriver | Where-Object { $_.DeviceID -eq $id }
"despues: $($new.DriverVersion) $($new.InfName)"
