$i='ACPI\AURA8132\0'
foreach ($k in 'DEVPKEY_Device_ProblemCode','DEVPKEY_Device_ProblemStatus') { "$k = " + (Get-PnpDeviceProperty -InstanceId $i -KeyName $k).Data }
Get-WinEvent -FilterHashtable @{LogName='System'; StartTime=(Get-Date).AddMinutes(-10)} -EA 0 | ? { $_.ProviderName -match 'Display|dxgk|AppleAgx|Kernel-PnP' -or $_.Message -match 'AURA8132|AppleAgx' } | select -First 8 | % { "$($_.TimeCreated.ToString('HH:mm:ss')) $($_.ProviderName) $($_.Id): " + ($_.Message -replace '\s+',' ').Substring(0,[Math]::Min(200,($_.Message -replace '\s+',' ').Length)) }
