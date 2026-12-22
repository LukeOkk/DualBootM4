param([int]$HalfDb = 0)
$key = "HKLM:\SYSTEM\CurrentControlSet\Enum\ACPI\NTAS0081\0\Device Parameters"
if ($HalfDb -gt 24 -or $HalfDb -lt -120) { throw "fuera de rango" }
New-ItemProperty -LiteralPath $key -Name T8132DacHalfDb -PropertyType DWord -Value ([uint32]([int32]$HalfDb -band 0xffffffff)) -Force | Out-Null
"T8132DacHalfDb=" + [int32](Get-ItemProperty -LiteralPath $key).T8132DacHalfDb
