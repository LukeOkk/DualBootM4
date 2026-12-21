$o=Get-CimInstance Win32_OperatingSystem
"total MB " + [int]($o.TotalVisibleMemorySize/1024) + " libre MB " + [int]($o.FreePhysicalMemory/1024) + " commit total MB " + [int]($o.TotalVirtualMemorySize/1024) + " commit libre MB " + [int]($o.FreeVirtualMemory/1024)
