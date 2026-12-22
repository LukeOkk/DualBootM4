param([int]$Slots = -1, [int]$Carveout = -1, [int]$Frame = -2)
$key = "HKLM:\SYSTEM\CurrentControlSet\Enum\ACPI\NTAS0081\0\Device Parameters"
function Pon($n, $v) { if ($v -lt 0) { Remove-ItemProperty -LiteralPath $key -Name $n -ErrorAction SilentlyContinue } else { New-ItemProperty -LiteralPath $key -Name $n -PropertyType DWord -Value $v -Force | Out-Null } }
if ($Slots -ne -1) { Pon "SpeakerSlotsJ773g" $(if ($Slots -eq 0) { -1 } else { $Slots }) }
if ($Carveout -ne -1) { Pon "SpeakerCarveoutJ773g" $(if ($Carveout -eq 0) { -1 } else { $Carveout }) }
if ($Frame -ne -2) { Pon "SpeakerFrameJ773g" $Frame }
$p = Get-ItemProperty -LiteralPath $key
"Slots=$($p.SpeakerSlotsJ773g) Carveout=$($p.SpeakerCarveoutJ773g) Frame=$($p.SpeakerFrameJ773g) Ceiling=$($p.SpeakerCeilingJ773g)"
