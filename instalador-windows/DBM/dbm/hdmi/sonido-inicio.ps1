# Al iniciar sesion: espera la nativa (State=4) con señal confirmada 30 s seguidos y solo entonces enciende el sonido HDMI una vez, sin tono. Mode queda en 0 para el arranque.
$h=$PSScriptRoot; $c="$h\dispext_ctl.exe"; $o="$h\sonido-inicio.log"; $p='HKLM:\SYSTEM\CurrentControlSet\Services\AppleHdmiAudio\Parameters'
function Decir($t){ Add-Content $o ("{0:yyyy-MM-dd HH:mm:ss} {1}" -f (Get-Date),$t) -Encoding utf8 }
function Get-Son { Get-ItemProperty HKLM:\HARDWARE\AppleHdmiAudio -EA SilentlyContinue }
if((Test-Path "$h\no-sonido-inicio.txt") -or (Get-Son).SioState -in 1,2){ Decir 'nada que hacer'; exit 0 }
$fin=(Get-Date).AddMinutes(4); $bien=0
while($bien -lt 10){ if((Get-Date) -gt $fin){ Decir 'sin imagen estable en 4 min: no enciendo'; exit 1 }
  $s=& $c status | Out-String; $g=& $c signal | Out-String; if($s -match 'State=4\b' -and $s -match 'Adopt=3\b' -and $g -match 'lanes yes yes yes' -and $g -notmatch 'NO SIGNAL'){ $bien++ } else { $bien=0 }; Start-Sleep 3 }
Set-ItemProperty $p Mode 1 -Type DWord; Write-VolumeCache C; pnputil /restart-device 'ACPI\NTAS0013\0' | Out-Null; $rc=$LASTEXITCODE
for($i=0;$i -lt 20 -and (Get-Son).Flows -ne 1;$i++){ Start-Sleep 2 }; $k=Get-Son; if((Get-ItemProperty $p).Mode -ne 0){ Set-ItemProperty $p Mode 0 -Type DWord }
Decir "rc=$rc SIO=$($k.SioState) flows=$($k.Flows) mudos=$($k.Silences) seg=$($k.Seconds) error=$($k.SioError) | $((& $c signal | Out-String).Trim())"
