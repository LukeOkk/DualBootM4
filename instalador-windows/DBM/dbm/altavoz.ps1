# El altavoz interno del Mac mini queda activado en el primer arranque. Como administrador:
#   -Quita   lo calla desde el próximo arranque.   -Pon   lo deja sonar otra vez.   Sin nada: dice cómo está.
# Solo se ha probado en un Mac mini M4. El driver limita el volumen y vigila la temperatura del altavoz: esos topes no se tocan aquí.
param([switch]$Pon, [switch]$Quita)
$ErrorActionPreference = 'Stop'; $k = 'HKLM:\SYSTEM\CurrentControlSet\Enum\ACPI\NTAS0081\0\Device Parameters'
if (-not (Test-Path $k)) { throw 'este equipo no tiene el sonido interno del Mac mini M4, o su driver no está puesto' }
if ($Pon -or $Quita) { foreach ($n in 'SpeakerAllowRenderJ773g', 'SpeakerAudibleJ773g') { Set-ItemProperty $k -Name $n -Type DWord -Value ([int][bool]$Pon) } }
$q = Get-Item $k; "altavoz interno: $(if ($q.GetValue('SpeakerAllowRenderJ773g') -eq 1 -and $q.GetValue('SpeakerAudibleJ773g') -eq 1) { 'suena' } else { 'callado' })$(if ($Pon -or $Quita) { ', desde el próximo arranque' })"
