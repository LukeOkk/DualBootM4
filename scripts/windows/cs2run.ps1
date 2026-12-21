param([string]$Api = '-dx11')
$c = 'C:\Program Files (x86)\Steam\steamapps\common\Counter-Strike Global Offensive'
Remove-Item "$c\game\csgo\console.log" -EA 0
$a = New-ScheduledTaskAction -Execute 'C:\Program Files (x86)\Steam\steam.exe' -Argument "-applaunch 730 $Api -windowed -w 1280 -h 720 -novid -condebug"
$p = New-ScheduledTaskPrincipal -UserId '<usuario>' -LogonType Interactive
Register-ScheduledTask -TaskName 'dbm-cs2' -Action $a -Principal $p -Force | Out-Null
Start-ScheduledTask -TaskName 'dbm-cs2'
Start-Sleep 90
Get-Process cs2 -EA 0 | % { 'cs2 pid=' + $_.Id + ' ses=' + $_.SessionId + ' ws=' + [int]($_.WorkingSet64/1MB) + 'MB resp=' + $_.Responding }
$m = Get-Process cs2 -EA 0 | % { $_.Modules } | ? { $_.ModuleName -match 'Aurora|vulkan|d3d11|dxgi|warp' } | % ModuleName
'modulos: ' + ($m -join ',')
if (Test-Path "$c\game\csgo\console.log") { Get-Content "$c\game\csgo\console.log" | Select-String -Pattern 'adapter|Adapter|GPU|D3D|dx11|Vulkan|render|Render|error|Error|fail' | select -First 25 | % Line }
Get-Content C:\Users\<usuario>\dbm\d3d11.log -Tail 4 -EA 0
Get-Content C:\Users\<usuario>\dbm\vkerr.txt -EA 0 | select -First 20
