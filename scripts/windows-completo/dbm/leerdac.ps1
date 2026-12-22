$key = "HKLM:\SYSTEM\CurrentControlSet\Enum\ACPI\NTAS0081\0\Device Parameters"
$p = Get-ItemProperty -LiteralPath $key
"T8132DacHalfDb=$($p.T8132DacHalfDb) SpeakerCeiling=$($p.SpeakerCeilingJ773g) BootPolicy=$($p.T8132BootPolicy)"
$p.PSObject.Properties | Where-Object { $_.Name -like "T8132*" -or $_.Name -like "Speaker*" } | Where-Object { $_.Value -is [int] -or $_.Value -is [uint32] } | ForEach-Object { "$($_.Name)=$($_.Value)" }
