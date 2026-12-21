# Graba N segundos de perfil de CPU (wpr) y deja en dbm\perfil.txt las muestras (PID, TID, IP) y las imágenes cargadas.
param([int]$Seg = 8)
Set-Location C:\Users\<usuario>\dbm; Remove-Item perfil.etl, perfil.csv, perfil.txt -EA 0
wpr -cancel 2>$null | Out-Null
wpr -start CPU -filemode 2>&1 | select -First 2
Start-Sleep $Seg
wpr -stop C:\Users\<usuario>\dbm\perfil.etl 2>&1 | select -Last 1
"etl " + (Get-Item perfil.etl).Length
tracerpt perfil.etl -o perfil.csv -of CSV -y 2>&1 | select -Last 2
"csv " + (Get-Item perfil.csv).Length
$cs2 = (Get-Process cs2 -EA 0 | select -First 1).Id; "cs2pid=$cs2" | Set-Content perfil.txt
Select-String -Path perfil.csv -Pattern '^\s*(PerfInfo,\s*SampleProf|Image,\s*(Load|DCStart|DCEnd))' | % { $_.Line } | Add-Content perfil.txt
"lineas " + (Get-Content perfil.txt).Count
