$pf = Get-WmiObject Win32_PageFileSetting | ? { $_.Name -like 'C:*' }
$pf.InitialSize = 8192; $pf.MaximumSize = 16384
try { $pf.Put() | Out-Null; "put ok" } catch { "put fallo: " + $_.Exception.Message }
Start-Sleep 3
Get-WmiObject Win32_PageFileSetting | % { "config: " + $_.Name + " ini=" + $_.InitialSize + " max=" + $_.MaximumSize }
Get-CimInstance Win32_PageFileUsage | % { "uso: " + $_.Name + " asignado=" + $_.AllocatedBaseSize + "MB" }
$o = Get-CimInstance Win32_OperatingSystem; "commit total MB=" + [int]($o.TotalVirtualMemorySize/1024) + " libre=" + [int]($o.FreeVirtualMemory/1024)
(Get-ItemProperty 'HKLM:\SYSTEM\CurrentControlSet\Control\Session Manager\Memory Management').PagingFiles
