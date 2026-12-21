param([switch]$Restaurar)
$f = Get-ChildItem "C:\Program Files (x86)\Steam\userdata" -Recurse -Filter cs2_video.txt -EA 0 | Select-Object -First 1
$bk = 'C:\Users\<usuario>\dbm\cs2_video.txt.original'
if ($Restaurar) { if (Test-Path $bk) { $d = Get-ChildItem "C:\Program Files (x86)\Steam\userdata" -Recurse -Directory -Filter cfg -EA 0 | ? { $_.FullName -like '*\730\local\cfg' } | Select-Object -First 1; Copy-Item $bk (Join-Path $d.FullName 'cs2_video.txt') -Force; "restaurado" }; return }
if ($f) { if (-not (Test-Path $bk)) { Copy-Item $f.FullName $bk }; Remove-Item $f.FullName; "apartado (copia en dbm)" } else { "no habia cs2_video.txt" }
