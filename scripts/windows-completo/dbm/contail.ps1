$f = "C:\Program Files (x86)\Steam\steamapps\common\Counter-Strike Global Offensive\game\csgo\console.log"
Get-Content $f | Select-String -Pattern 'error|fail|vulkan|crash|assert|fatal|device|shader|Shutdown|quit' | Select-Object -Last 25 | % { $_.Line.Substring(0, [Math]::Min(200, $_.Line.Length)) }
