$c = 'C:\Program Files (x86)\Steam\steamapps\common\Counter-Strike Global Offensive'
Get-Process cs2 -EA 0 | % { 'cs2 ws=' + [int]($_.WorkingSet64/1MB) + 'MB priv=' + [int]($_.PrivateMemorySize64/1MB) + ' resp=' + $_.Responding + ' cpu=' + [int]$_.CPU }
$o = Get-CimInstance Win32_OperatingSystem; 'libreMB=' + [int]($o.FreePhysicalMemory/1024) + ' commitLibreMB=' + [int]($o.FreeVirtualMemory/1024)
Get-Content "$c\game\csgo\console.log" -EA 0 | Select-String 'ERROR|Error|error|fail|Fail|map|Map' | ? { $_.Line -notmatch 'SteamNetSockets|Localiz|image data' } | select -Last 12 | % { $_.Line.Substring(0,[Math]::Min(190,$_.Line.Length)) }
Get-Content C:\Users\<usuario>\dbm\vkerr.txt -EA 0 | select -Last 3
