$key = "HKLM:\SYSTEM\CurrentControlSet\Enum\ACPI\NTAS0081\0\Device Parameters"
$p = Get-ItemProperty -LiteralPath $key
if ($p.T8132Epic) { [IO.File]::WriteAllBytes("C:\Users\<usuario>\dbm\epic.bin", $p.T8132Epic); "T8132Epic " + $p.T8132Epic.Length } else { "sin T8132Epic"; $p.PSObject.Properties.Name -join " " }
[IO.File]::WriteAllBytes("C:\Users\<usuario>\dbm\estado.bin", $p.T8132Status)
