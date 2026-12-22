$cs = Get-CimInstance Win32_ComputerSystem
"AutomaticManagedPagefile=" + $cs.AutomaticManagedPagefile + "  RAM_MB=" + [int]($cs.TotalPhysicalMemory/1MB)
Get-CimInstance Win32_PageFileUsage | % { "uso: " + $_.Name + " asignado=" + $_.AllocatedBaseSize + "MB usado=" + $_.CurrentUsage + " pico=" + $_.PeakUsage }
Get-CimInstance Win32_PageFileSetting -EA 0 | % { "config: " + $_.Name + " ini=" + $_.InitialSize + " max=" + $_.MaximumSize }
$o = Get-CimInstance Win32_OperatingSystem
"commit total MB=" + [int]($o.TotalVirtualMemorySize/1024) + " libre=" + [int]($o.FreeVirtualMemory/1024)
Get-PSDrive -PSProvider FileSystem | ? { $_.Name -in 'C','N' } | % { $_.Name + ": libre GB=" + [int]($_.Free/1GB) }
