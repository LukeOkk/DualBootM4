Set-Location C:\Users\<usuario>\dbm
foreach ($par in @('8192 49152', '8192 65536', '16384 131072')) {
  $a = $par.Split(' ')
  cmd /c "pfgrow.exe $($a[0]) $($a[1]) 2>&1" | Select-String NtCreate
  $o = Get-CimInstance Win32_OperatingSystem
  "   limite de commit MB=" + [int]($o.TotalVirtualMemorySize/1024)
  if ([int]($o.TotalVirtualMemorySize/1024) -gt 17000) { break }
}
Get-CimInstance Win32_PageFileUsage | % { "pagefile " + $_.Name + " asignado=" + $_.AllocatedBaseSize + " MB" }
