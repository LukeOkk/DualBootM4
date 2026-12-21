$c = "C:\Program Files (x86)\Steam\steamapps\common\Counter-Strike Global Offensive"
Get-Content "$c\game\csgo\console.log" -EA 0 -Tail 14 | % { $_.Substring(0,[Math]::Min(200,$_.Length)) }
Get-Process firefox,THX* -EA 0 | % { $_.ProcessName + " " + $_.StartTime.ToString("HH:mm:ss") } | select -First 3
(Get-CimInstance Win32_OperatingSystem).LastBootUpTime.ToString("HH:mm:ss")
