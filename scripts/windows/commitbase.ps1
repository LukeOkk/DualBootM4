$o = Get-CimInstance Win32_OperatingSystem
"commit usado MB=" + [int](($o.TotalVirtualMemorySize - $o.FreeVirtualMemory)/1024) + " de " + [int]($o.TotalVirtualMemorySize/1024) + "; RAM libre MB=" + [int]($o.FreePhysicalMemory/1024)
$m = Get-CimInstance Win32_PerfFormattedData_PerfOS_Memory
"pool paginado MB=" + [int]($m.PoolPagedBytes/1MB) + " no paginado MB=" + [int]($m.PoolNonpagedBytes/1MB) + " cache MB=" + [int]($m.CacheBytes/1MB) + " commit MB=" + [int]($m.CommittedBytes/1MB)
Get-Process | Sort-Object PrivateMemorySize64 -Descending | Select-Object -First 12 | % { "{0,-28} {1,6} MB" -f $_.ProcessName, [int]($_.PrivateMemorySize64/1MB) }
"suma privados MB=" + [int]((Get-Process | Measure-Object PrivateMemorySize64 -Sum).Sum/1MB)
