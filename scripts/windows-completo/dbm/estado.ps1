"BOOT " + (Get-CimInstance Win32_OperatingSystem).LastBootUpTime
Get-PnpDevice -Class Display | ft -auto Status,FriendlyName,InstanceId | Out-String -Width 200
Get-CimInstance Win32_PnPSignedDriver | ? DeviceClass -eq 'DISPLAY' | ft -auto DeviceName,DriverVersion,InfName | Out-String -Width 200
$k='HKLM:\SYSTEM\CurrentControlSet\Services\AppleAgxWddm'
Get-ChildItem $k -Recurse -EA 0 | % { $p=$_; $p.GetValueNames() | ? {$_ -like 'Agxw*'} | % { "$($p.Name)\$_ = $($p.GetValue($_))" } }
(Get-ItemProperty $k -EA 0).PSObject.Properties | ? Name -like 'Agxw*' | % { "$k\$($_.Name) = $($_.Value)" }
