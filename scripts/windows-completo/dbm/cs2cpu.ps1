param([int]$Seg = 20)
$p = Get-Process cs2 -EA 0 | select -First 1; if (-not $p) { 'cs2 no esta'; exit }
$u0 = $p.UserProcessorTime; $k0 = $p.PrivilegedProcessorTime; $w0 = Get-Date
$t0 = @{}; foreach ($t in $p.Threads) { $t0[$t.Id] = @($t.UserProcessorTime.TotalSeconds, $t.PrivilegedProcessorTime.TotalSeconds) }
Start-Sleep $Seg; $p.Refresh(); $dt = ((Get-Date) - $w0).TotalSeconds
"prioridad={0} hilos={1} usuario={2:n1} nucleo={3:n1} (nucleos de CPU)" -f $p.PriorityClass, $p.Threads.Count, (($p.UserProcessorTime - $u0).TotalSeconds / $dt), (($p.PrivilegedProcessorTime - $k0).TotalSeconds / $dt)
$rows = foreach ($t in $p.Threads) { if ($t0.ContainsKey($t.Id)) { [pscustomobject]@{ Id = $t.Id; U = ($t.UserProcessorTime.TotalSeconds - $t0[$t.Id][0]) / $dt; K = ($t.PrivilegedProcessorTime.TotalSeconds - $t0[$t.Id][1]) / $dt } } }
$rows | sort { $_.U + $_.K } -Descending | select -First 12 | % { "hilo {0}: usuario={1:p0} nucleo={2:p0}" -f $_.Id, $_.U, $_.K }
