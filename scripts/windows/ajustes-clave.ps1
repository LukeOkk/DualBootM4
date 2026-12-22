# DualBootM4 · valores de la clave del driver de GPU que una reinstalación borra. Idempotente.
#   AgxwFirstDrawUmd      : admite a dwm.exe en el UMD de D3D11 (composición por GPU cuando se activa)
#   UserModeDriverName[0] : DLL solo-versión, para que dxgkrnl informe la «versión del driver de usuario»
$drv = (Get-PnpDeviceProperty -InstanceId 'ACPI\AURA8132\0' -KeyName DEVPKEY_Device_Driver).Data
$k = 'HKLM:\SYSTEM\CurrentControlSet\Control\Class\' + $drv
$p = Get-ItemProperty $k; $c = @()
if ($p.AgxwFirstDrawUmd -ne 0x4631334A) { Set-ItemProperty $k -Name AgxwFirstDrawUmd -Type DWord -Value 0x4631334A; $c += 'FirstDrawUmd' }
$stub = 'C:\ProgramData\DualBootM4\AgxwUmdVersion.dll'; $u = $p.UserModeDriverName
if ($u -and $u.Count -ge 4 -and $u[0] -ne $stub -and (Test-Path $stub)) {
  Set-ItemProperty $k -Name UserModeDriverName -Type MultiString -Value (@($stub) + $u[1..($u.Count - 1)]); $c += 'UmdVersion' }
'clave: ' + $(if ($c) { $c -join ',' } else { 'sin cambios' }) + ' | pool=' + $p.AgxwLocalPoolState + '/' + $p.AgxwLocalPoolMb + ' MiB'
