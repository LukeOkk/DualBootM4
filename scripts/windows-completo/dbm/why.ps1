$c = "C:\Program Files (x86)\Steam\steamapps\common\Counter-Strike Global Offensive"
Get-Content "$c\game\csgo\console.log" -EA 0 | Select-String "CommandLine\]  |ERROR|Error|fatal|Fatal|vulkan|Vulkan|MAINMENU" | select -Last 10 | % { $_.Line.Substring(0,[Math]::Min(200,$_.Line.Length)) }
Get-Content C:\Users\<usuario>\dbm\vkerr.txt -EA 0 | select -Last 3
Get-Content C:\Users\<usuario>\dbm\cs2long.txt | select -First 8
