# Vuelca todos los contadores numéricos del driver de GPU (nombre=valor por línea) a un archivo
param([string]$Out = 'C:\Users\<usuario>\dbm\cnt-a.txt')
$drv = (Get-PnpDeviceProperty -InstanceId 'ACPI\AURA8132\0' -KeyName DEVPKEY_Device_Driver).Data
$p = Get-ItemProperty ('HKLM:\SYSTEM\CurrentControlSet\Control\Class\' + $drv)
$p.PSObject.Properties | ? { $_.Name -like 'Agxw*' -and $_.Value -isnot [byte[]] -and $_.Value -isnot [string] } | % { $_.Name + '=' + $_.Value } | Set-Content $Out
