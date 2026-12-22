$key = "HKLM:\SYSTEM\CurrentControlSet\Enum\ACPI\NTAS0081\0\Device Parameters"
[IO.File]::WriteAllBytes("C:\Users\<usuario>\dbm\estado.bin", (Get-ItemProperty -LiteralPath $key).T8132Status)
$s = Get-Item -LiteralPath "$key\T8132SinceBoot" -ErrorAction SilentlyContinue
if ($s) { $s.Property | ForEach-Object { "$_=" + $s.GetValue($_) } }
