$c = "C:\Program Files (x86)\Steam\steamapps\common\Counter-Strike Global Offensive"
Get-Content "$c\game\csgo\console.log" -EA 0 | Select-String "CommandLine\]  |-dx11|-vulkan|RenderSystem\].*(Device|Adapter|device)|MAINMENU|GPU Memory|ERROR" | select -First 14 | % { $_.Line.Substring(0,[Math]::Min(180,$_.Line.Length)) }
Get-Process cs2 -EA 0 | % { $_.Modules | ? { $_.ModuleName -match "aurora|d3d11|vulkan" } | % ModuleName }
Get-Content C:\Users\<usuario>\dbm\d3d11.log -Tail 4 -EA 0
