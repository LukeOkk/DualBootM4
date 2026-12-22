# Arma un arranque del modo render G16R: AgxwRenderArm (obligatorio por arranque) y, con -Trabajo, AgxwG16rWorkOnce.
param([switch]$Trabajo)
$drv = (Get-PnpDeviceProperty -InstanceId 'ACPI\AURA8132\0' -KeyName DEVPKEY_Device_Driver).Data
$k = 'HKLM:\SYSTEM\CurrentControlSet\Control\Class\' + $drv
if ($Trabajo) { New-ItemProperty -Path $k -Name AgxwG16rWorkOnce -PropertyType DWord -Value 0x4a313346 -Force | Out-Null }
New-ItemProperty -Path $k -Name AgxwRenderArm -PropertyType DWord -Value 0x47313652 -Force | Out-Null
$p = Get-ItemProperty $k
'AgxwRenderArm=' + [Convert]::ToString([int64]$p.AgxwRenderArm, 16) + ' AgxwG16rWorkOnce=' + [Convert]::ToString([int64]$p.AgxwG16rWorkOnce, 16) + ' AgxwG16rSession=' + $p.AgxwG16rSession + ' version=' + $p.DriverVersion
