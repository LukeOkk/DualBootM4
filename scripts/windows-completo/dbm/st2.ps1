$c = 'C:\Program Files (x86)\Steam\steamapps\common\Counter-Strike Global Offensive'
Get-Process cs2 -EA 0 | % { 'cs2 pid=' + $_.Id + ' ws=' + [int]($_.WorkingSet64/1MB) + 'MB resp=' + $_.Responding + ' hwnd=' + $_.MainWindowHandle }
Get-Content "$c\game\csgo\console.log" -EA 0 -Tail 12 | % { $_.Substring(0,[Math]::Min(200,$_.Length)) }
'--- vkerr'; Get-Content C:\Users\<usuario>\dbm\vkerr.txt -EA 0 | select -Last 4
'--- d3d11.log'; Get-Content C:\Users\<usuario>\dbm\d3d11.log -Tail 5 -EA 0
