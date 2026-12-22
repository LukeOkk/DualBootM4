$p = Get-ItemProperty "HKLM:\SYSTEM\CurrentControlSet\Enum\ACPI\NTAS0081\0\Device Parameters"
$h = if ($p.T8132Status) { ($p.T8132Status | ForEach-Object { $_.ToString("x2") }) -join "" } else { "sin-estado" }
$q = (quser 2>$null | Select-Object -Skip 1) -join " "
"$h | $q"
