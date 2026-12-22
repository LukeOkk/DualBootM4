$drv = (Get-PnpDeviceProperty -InstanceId 'ACPI\AURA8132\0' -KeyName DEVPKEY_Device_Driver -EA 0).Data
$k = 'HKLM:\SYSTEM\CurrentControlSet\Control\Class\' + $drv
$p = Get-ItemProperty $k
$p.PSObject.Properties | ? { $_.Name -like 'Agxw*' } | % { $v = $_.Value; $n = if ($v -is [byte[]]) { "bin " + $v.Length } else { "$v" }; "{0} = {1}" -f $_.Name, $n }
