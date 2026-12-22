$drv = (Get-PnpDeviceProperty -InstanceId 'ACPI\AURA8132\0' -KeyName DEVPKEY_Device_Driver -EA 0).Data
$k = 'HKLM:\SYSTEM\CurrentControlSet\Control\Class\' + $drv
$p = Get-ItemProperty $k
$p.PSObject.Properties | ? { $_.Name -match 'Halt|Timeout|Drop|Tdr|Lost|Fault|Last|Diag|Hang|Stall|Job' } | % { $v = $_.Value; if ($v -is [byte[]]) { $v = ($v[0..([Math]::Min(63,$v.Length-1))] | % { $_.ToString('x2') }) -join '' }; $_.Name + " = " + $v }
