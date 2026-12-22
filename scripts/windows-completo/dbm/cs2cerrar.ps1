$c = 'C:\Program Files (x86)\Steam\steamapps\common\Counter-Strike Global Offensive\game\csgo\shadercache\vulkan'
$p = Get-Process cs2 -EA 0
if ($p) { [void]$p.CloseMainWindow(); for ($i = 0; $i -lt 60 -and -not $p.HasExited; $i++) { Start-Sleep 2; $p.Refresh() } ; 'cerrado limpio=' + $p.HasExited }
if (Get-Process cs2 -EA 0) { Get-Process cs2 | Stop-Process -Force; 'forzado' }
Get-ChildItem $c -EA 0 | % { $_.Name + ' ' + $_.Length + ' ' + $_.LastWriteTime.ToString('HH:mm:ss') }
