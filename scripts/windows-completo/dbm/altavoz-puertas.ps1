param([int]$Allow = 0, [int]$Audible = 0, [int]$Ceiling = 80, [switch]$Presente)
$key = "HKLM:\SYSTEM\CurrentControlSet\Enum\ACPI\NTAS0081\0\Device Parameters"
if ($Ceiling -lt 60 -and -not $Presente) { throw "techo menor que 60 solo con el usuario presente (-Presente)" }
if ($Ceiling -lt 8) { throw "techo menor que 8 no permitido" }
New-ItemProperty -LiteralPath $key -Name SpeakerCeilingJ773g -PropertyType DWord -Value $Ceiling -Force | Out-Null
New-ItemProperty -LiteralPath $key -Name SpeakerAllowRenderJ773g -PropertyType DWord -Value $Allow -Force | Out-Null
New-ItemProperty -LiteralPath $key -Name SpeakerAudibleJ773g -PropertyType DWord -Value $Audible -Force | Out-Null
$p = Get-ItemProperty -LiteralPath $key
"Allow=$($p.SpeakerAllowRenderJ773g) Audible=$($p.SpeakerAudibleJ773g) Ceiling=$($p.SpeakerCeilingJ773g) RunArmed=$($p.T8132RunArmed) StreamArmed=$($p.T8132StreamArmed) BootPolicy=$($p.T8132BootPolicy)"
