Get-ChildItem C:\Windows\Minidump -EA 0 | sort LastWriteTime | select -Last 3 | % { $_.Name + ' ' + $_.LastWriteTime }
Get-WinEvent -FilterHashtable @{LogName='System'; Id=1001,41,6008,1074} -MaxEvents 6 -EA 0 | % { $_.TimeCreated.ToString('dd HH:mm:ss') + ' ' + $_.Id + ' ' + ($_.Message -replace '\s+',' ').Substring(0,[Math]::Min(260,($_.Message -replace '\s+',' ').Length)) }
