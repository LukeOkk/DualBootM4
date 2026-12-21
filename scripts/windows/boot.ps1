(Get-CimInstance Win32_OperatingSystem).LastBootUpTime.ToString("HH:mm:ss")
Get-ChildItem C:\Windows\Minidump | sort LastWriteTime | select -Last 1 | % { $_.Name + " " + $_.LastWriteTime.ToString("HH:mm:ss") }
