$cs = Get-CimInstance Win32_ComputerSystem
if ($cs.AutomaticManagedPagefile) { Set-CimInstance -InputObject $cs -Property @{AutomaticManagedPagefile = $false} }
$pf = Get-CimInstance Win32_PageFileSetting -EA 0 | ? { $_.Name -like 'C:*' }
if ($pf) { Set-CimInstance -InputObject $pf -Property @{InitialSize = [uint32]16384; MaximumSize = [uint32]32768} }
else { New-CimInstance -ClassName Win32_PageFileSetting -Property @{Name = 'C:\pagefile.sys'; InitialSize = [uint32]16384; MaximumSize = [uint32]32768} | Out-Null }
Start-Sleep 3
Get-CimInstance Win32_PageFileSetting | % { "config: " + $_.Name + " ini=" + $_.InitialSize + " max=" + $_.MaximumSize }
Get-CimInstance Win32_PageFileUsage | % { "uso: " + $_.Name + " asignado=" + $_.AllocatedBaseSize + "MB" }
$o = Get-CimInstance Win32_OperatingSystem; "commit total MB=" + [int]($o.TotalVirtualMemorySize/1024) + " libre=" + [int]($o.FreeVirtualMemory/1024)
