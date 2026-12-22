$t = (Get-CimInstance Win32_OperatingSystem).LastBootUpTime
Get-WinEvent -FilterHashtable @{LogName='System'; StartTime=$t; Level=1,2,3} -EA 0 | select -First 25 | % { "$($_.TimeCreated.ToString('HH:mm:ss')) [$($_.ProviderName) $($_.Id)] " + (($_.Message -replace '\s+',' ') + '').Substring(0, [Math]::Min(220, (($_.Message -replace '\s+',' ') + '').Length)) }
