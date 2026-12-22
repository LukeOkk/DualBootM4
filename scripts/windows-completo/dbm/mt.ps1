$t = [datetime]'2026-12-19T20:05:30'
$r = 'C:\Users\<usuario>\dbm-windows\deck\render-20261219-200502'
Get-ChildItem -Recurse -File $r | ? { $_.LastWriteTime -gt $t -and $_.FullName -notmatch '\\visible-' } | sort LastWriteTime | % { $_.LastWriteTime.ToString('HH:mm:ss') + ' ' + $_.FullName.Substring($r.Length) }
'--- visible'
Get-ChildItem "$r\visible-*" -Recurse -File | select -First 12 | % { $_.LastWriteTime.ToString('HH:mm:ss') + ' ' + $_.FullName.Substring($r.Length) }
'--- 0205 sys'
(Get-FileHash "$r\visible-20261219-202628\AppleAgxWddm.sys" -EA 0).Hash
