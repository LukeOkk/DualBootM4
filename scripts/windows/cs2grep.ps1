$c = "C:\Program Files (x86)\Steam\steamapps\common\Counter-Strike Global Offensive"
Get-Content "$c\game\csgo\console.log" -EA 0 | Select-String "MAINMENU|SwapChain|swapchain|Swap chain|present|Present|fps|hitch|Hitch|stall|Stall|wait|Wait" | select -First 14 | % { $_.Line.Substring(0,[Math]::Min(190,$_.Line.Length)) }
