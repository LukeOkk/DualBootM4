$p = Get-Process cs2 -EA 0
if (-not $p) { "cs2 no esta"; return }
"cs2 pid=" + $p.Id + " responde=" + $p.Responding + " hilos=" + $p.Threads.Count + " privMB=" + [int]($p.PrivateMemorySize64/1MB)
Stop-Process -Id $p.Id -Force -EA 0
cmd /c "taskkill /F /T /PID $($p.Id) 2>&1"
for ($i = 0; $i -lt 30; $i++) { Start-Sleep 1; if (-not (Get-Process -Id $p.Id -EA 0)) { "terminado tras $i s"; break } }
$q = Get-Process -Id $p.Id -EA 0
if ($q) { "SIGUE VIVO: hilos=" + $q.Threads.Count + " privMB=" + [int]($q.PrivateMemorySize64/1MB) }
$o = Get-CimInstance Win32_OperatingSystem
"commit usado MB=" + [int](($o.TotalVirtualMemorySize - $o.FreeVirtualMemory)/1024) + " de " + [int]($o.TotalVirtualMemorySize/1024)
