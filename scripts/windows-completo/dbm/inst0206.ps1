$ErrorActionPreference = 'Stop'
$pkg = 'C:\Users\<usuario>\dbm-windows\deck\G16R-0206'
pnputil /add-driver "$pkg\AppleAgxWddm.inf" /install | Select-Object -Last 6
$d = Get-PnpDevice -InstanceId 'ACPI\AURA8132\0'
$drv = (Get-PnpDeviceProperty -InstanceId $d.InstanceId -KeyName DEVPKEY_Device_Driver).Data
$k = "HKLM:\SYSTEM\CurrentControlSet\Control\Class\$drv"
New-ItemProperty -Path $k -Name AgxwG16rWorkOnce -PropertyType DWord -Value 0x4a313346 -Force | Out-Null
"clave $drv AgxwG16rWorkOnce = 0x{0:x8}" -f (Get-ItemProperty $k).AgxwG16rWorkOnce
Get-CimInstance Win32_PnPSignedDriver | ? DeviceID -eq 'ACPI\AURA8132\0' | % { "driver $($_.DriverVersion) $($_.InfName)" }
