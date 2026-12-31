# Enciende la GPU con el driver ya instalado (la que haya, o la de -Version), sin instalar nada (uno solo por arranque de Windows). Pantalla nativa apagada mientras dura. Nunca reinicia Windows.
#   -Ensayo: solo comprueba.   Se cancela creando gpu\no-gpu.txt durante la espera.
param([int]$Espera = 5, [switch]$Ensayo, [switch]$SinEnlace, [string]$Version)
$ErrorActionPreference = 'Stop'; $g = $PSScriptRoot; $p = "$g\pruebas"; $h = 'C:\ProgramData\DualBootM4\instalar\dbm\hdmi'; . "$h\comun.ps1"
# -SinEnlace: el enlace USB con la portatil esta caido y la portatil dijo que en este arranque se puede (el hipervisor sirve la configuracion PCI)
if ($SinEnlace) { function Assert-Enlace { Write-Paso 'enlace: caido; permitido en este arranque por la portatil' } }
$idd = $(if ($cual = (Get-ItemProperty 'HKLM:\SOFTWARE\DualBootM4\Idd' -ErrorAction SilentlyContinue).Instancia) { $cual } else { 'ROOT\DISPLAY\0000' }); $gpu = 'ACPI\AURA8132\0'; $reg = "$g\rearmar.log"; $v = if ($Version) { $Version } else { (Get-PnpDeviceProperty -InstanceId $gpu -KeyName DEVPKEY_Device_DriverVersion).Data }
function Dato($k) { (Get-PnpDeviceProperty -InstanceId $gpu -KeyName $k -ErrorAction SilentlyContinue).Data }
function Anota($t) { $l = '{0:HH:mm:ss.fff} {1}' -f (Get-Date), $t; if (-not $Ensayo) { Add-Content $reg $l -Encoding utf8 }; $l }
function Fija($f) { try { $s = [IO.File]::Open($f, 'Open', 'ReadWrite', 'ReadWrite'); $s.Flush($true); $s.Dispose() } catch { } }
function Estado { & "$h\dispext_ctl.exe" status | Out-String }
function Ruta { 'HKLM:\SYSTEM\CurrentControlSet\Control\Class\' + (Dato 'DEVPKEY_Device_Driver') }
function Clave { Get-Item (Ruta) }
function Foto($n) { $f = "$g\estado-$n.txt"; try { & "$p\estado-gpu.ps1" *> $f } catch { Anota "estado-gpu: $($_.Exception.Message)" }; Get-Content $f | select -First 16 | % { Anota "   $_" } }
function Prueba($exe) {
    $o = "$g\$exe.txt"; $x = Start-Process "$p\$exe.exe" -WorkingDirectory $p -PassThru -NoNewWindow -RedirectStandardOutput $o -RedirectStandardError "$o.err"; $null = $x.Handle
    if ($x.WaitForExit(40000)) { $rc = $x.ExitCode } else { $rc = 'SIN TERMINAR en 40 s' }
    Anota "$exe rc=$rc | $((Get-Content $o -Tail 2) -join ' | ')"; "$rc"
}
function Volver { try { & "$h\encender-auto.ps1" -SinEnlace *>> "$g\idd-vuelta.txt"; Anota "pantalla nativa rc=$LASTEXITCODE $(((Estado) -split "`n")[0].Trim())" } catch { Anota "pantalla nativa: $($_.Exception.Message)" }; Write-VolumeCache C }
# El driver borra el arme al arrancar, antes de tocar nada. Si sigue puesto es que no llego a arrancar, y lo gastaria el arranque siguiente de Windows sin mirar la corriente ni no-gpu.txt
function Desarma { foreach ($n in 'AgxwRenderArm', 'AgxwG16rWorkOnce') { try { if ((Clave).GetValueNames() -contains $n) { Remove-ItemProperty (Ruta) -Name $n; Anota "OJO: $n seguia puesto, borrado" } } catch { Anota "$n`: $($_.Exception.Message)" } } }
$fuera = $false      # con la pantalla nativa ya apagada, un error cualquiera la devuelve antes de salir: sin esto se quedaba la imagen de reserva hasta reiniciar
trap { if (-not $fuera) { break }; $fuera = $false; Anota "ERROR: $($_.Exception.Message)"; Desarma; Volver; Anota "FIN $(if ((Test-Path $marca) -and (Get-Content $marca -First 1) -eq $este) { 'error' } else { 'sin-tocar' })"; exit 1 }
# --- antes de tocar nada
$de = Dato 'DEVPKEY_Device_DriverVersion'
if ($de -ne $v) { throw "version de partida: $de" }
$cod0 = Dato 'DEVPKEY_Device_ProblemCode'; if ($cod0 -eq 12) { throw 'codigo 12: Windows no pudo asignar el pozo' }
if ((Dato 'DEVPKEY_Device_ProblemCode') -ne 43) { throw 'la GPU no esta en codigo 43' }
if ((Clave).GetValueNames() -contains 'AgxwRenderArm') { throw 'hay un arme puesto: no sigo' }
$ini = (Get-CimInstance Win32_OperatingSystem).LastBootUpTime
$w = Invoke-WebRequest -UseBasicParsing -TimeoutSec 5 "$Portatil/gpu/encendida.txt"
if ($w.Content -notmatch '^encendida (\d\d:\d\d:\d\d)(?:\s+(\S+))?(?:\s+(\d+))?') { throw "el portatil no dice que la GPU tenga corriente: $($w.Content)" }
# el cuarto dato, si viene, son los segundos que lleva con corriente: asi da igual que reloj tenga cada equipo
$ses = $Matches[2]; if ($Matches[3]) { $hora = (Get-Date).AddSeconds(-[int]$Matches[3]) } else { $hora = [datetime]::ParseExact($Matches[1], 'HH:mm:ss', $null); if ($hora -gt (Get-Date).AddMinutes(1)) { $hora = $hora.AddDays(-1) } }
if ($hora -lt $ini) { throw "la corriente es de otro arranque: $hora, arranque $ini" }
if (((Get-Date) - $hora).TotalMinutes -lt 5) { throw 'la GPU lleva menos de 5 min con corriente' }
if ((Get-ItemProperty 'HKLM:\SYSTEM\CurrentControlSet\Control\GraphicsDrivers').DisableAutoAcpiPostDeivce -ne 1) { throw 'falta DisableAutoAcpiPostDeivce=1' }
if ((Get-Item "$g\post-fijo.txt").LastWriteTime -gt $ini) { throw 'el ajuste se puso despues de este arranque' }
$marca = "$g\intento.txt"; $este = $ini.ToString('yyyy-MM-dd HH:mm:ss'); if ((Test-Path $marca) -and (Get-Content $marca -First 1) -eq $este) { throw 'ya se intento en este arranque' }
if ("$((Get-PnpDevice -InstanceId 'ROOT\BASICDISPLAY\0000').Status)" -ne 'OK') { throw 'sin imagen de reserva' }
# 4K a 120 o 144 es lo unico probado. Sin modo-preferido.txt el monitor no ofrece 4K a 120: vale la imagen que haya
$modo = if (Test-Path "$h\modo-preferido.txt") { '3840x2160@(120|144)' } else { '\d{3,}x\d{3,}@\d+' }; $s = Estado; if ($s -notmatch "State=4\b[\s\S]*Active=$modo\b" -or $s -notmatch 'Adopt=3\b') { throw "la pantalla nativa no esta en el modo que hace falta: $(($s -split "`n")[0])" }
Assert-Enlace
if ((Clave).GetValue('AgxwFirstDrawExes') -match '(^|;)dwm\.exe') { throw 'dwm.exe sigue permitido: quitalo antes' }
if ((Clave).GetValueNames() -contains 'AgxwRenderUnits') { throw 'AgxwRenderUnits quedo puesto de un encendido que no acabo: no sigo' }  # solo vive mientras gpu-023x.ps1 enciende
if (Get-Process cs2 -EA SilentlyContinue) { throw 'CS2 abierto' }
if ($Ensayo) { "todo listo: arranque $ini, corriente $hora ($ses), partida $de"; exit 0 }
Set-Content $reg '' -Encoding utf8; Set-Content "$g\idd-vuelta.txt" '' -Encoding utf8
Write-VolumeCache C; Anota "comprobado; espero $Espera s"
$fin = (Get-Date).AddSeconds($Espera); while ((Get-Date) -lt $fin) { if (Test-Path "$g\no-gpu.txt") { Anota 'CANCELADO'; exit 3 }; Start-Sleep 1 }
Assert-Enlace; if (Test-Path "$g\no-gpu.txt") { Anota 'CANCELADO'; exit 3 }
# --- pantalla a la reserva
Write-VolumeCache C; Anota 'IDD: apagar'; $fuera = $true; Disable-PnpDevice -InstanceId $idd -Confirm:$false
$fin = (Get-Date).AddSeconds(15); do { Start-Sleep 1; $s = Estado } while ($s -notmatch 'State=3\b' -and (Get-Date) -lt $fin); Anota ($s -split "`n")[0].Trim()
if ($s -notmatch 'State=3[\s\S]*Adopt=3\b' -or "$((Get-PnpDevice -InstanceId $idd).Status)" -eq 'OK') { Anota 'la IDD o la Ext no quedaron como hace falta: no toco la GPU'; Volver; Anota 'FIN sin-instalar'; exit 1 }
# --- armar y arrancar
Assert-Enlace; Set-Content $marca $este -Encoding ascii; Anota ((& "$p\armar-render.ps1" -Trabajo) -join ' ')
foreach ($n in 'AgxwLocalPoolMb', 'AgxwLocalPoolState', 'AgxwJobReserveMb', 'AgxwJobReserveUsedMb', 'AgxwJobOpenMs', 'AgxwJobOpenStatus') { Remove-ItemProperty (Ruta) -Name $n -ErrorAction SilentlyContinue }; Set-ItemProperty (Ruta) -Name 'HardwareInformation.qwMemorySize' -Type QWord -Value 0  # que lo que se lea sea de este encendido
# wddm31.txt: esta carga dice ser WDDM 3.1, que es lo que pide el DRR (AgxwDdiOnce vale para una carga). La GPU no toma la pantalla aqui: la toma despues gpu\drr\drr-fijo.ps1
$s31 = 'HKLM:\SYSTEM\CurrentControlSet\Services\AppleAgxWddm'; if (Test-Path "$g\wddm31.txt") { Set-ItemProperty $s31 -Name AgxwDdiOnce -Type DWord -Value 0x3100 }; if ((Clave).GetValue('AgxwG16Display') -eq 2) { Set-ItemProperty (Ruta) -Name AgxwG16Display -Type DWord -Value 1 }
Write-VolumeCache C; Anota "sesion $ses; restart-device: empieza"
$o = pnputil /restart-device $gpu | Out-String; $rc = $LASTEXITCODE; Anota "restart-device rc=$rc $(($o -replace '\s+', ' ').Trim())"
$bien = 0; $fin = (Get-Date).AddSeconds(20); do { Start-Sleep 1; $c = Dato 'DEVPKEY_Device_ProblemCode'; if ($c -eq 0 -or $null -eq $c) { $bien++ } else { $bien = 0 } } while ($bien -lt 2 -and (Get-Date) -lt $fin)
$q31 = Get-Item $s31; Anota "version dicha: $(@($q31.GetValue('AgxwDdiPicked')) -join ' ')"; if ($q31.GetValueNames() -contains 'AgxwDdiOnce') { Remove-ItemProperty $s31 -Name AgxwDdiOnce; Anota 'OJO: AgxwDdiOnce seguia puesto, borrado' }
Anota "GPU: codigo $c, $((Get-PnpDevice -InstanceId $gpu).Status)"; Foto 'inicio'; Fija $reg; Fija "$g\estado-inicio.txt"
if ($bien -lt 2) {
    Desarma
    Get-WinEvent -FilterHashtable @{ LogName = 'Microsoft-Windows-DxgKrnl-Admin'; StartTime = (Get-Date).AddMinutes(-2) } -EA SilentlyContinue | select -First 3 | % { Anota "   evento $($_.Id) $(($_.Message -replace '\s+', ' '))" }
    Volver; Anota 'FIN no-arranco'; exit 1
}
$fin = (Get-Date).AddSeconds(15); do { $q = Clave; $poz = [int]$q.GetValue('AgxwLocalPoolMb'); $seg = [int]([long]$q.GetValue('HardwareInformation.qwMemorySize') / 1MB); if ($poz -and $seg -and $null -ne $q.GetValue('AgxwLocalPoolState')) { break }; Start-Sleep -Milliseconds 250 } while ((Get-Date) -lt $fin)
if ($q.GetValue('AgxwLocalPoolState') -ne 3 -or ([int]$q.GetValue('AgxwGlobalLoses')) -ne 0) { Anota "reserva=$($q.GetValue('AgxwLocalPoolState')) perdidas=$($q.GetValue('AgxwGlobalLoses')): no dibujo"; Desarma; Volver; Anota 'FIN arranco-con-dudas'; exit 1 }
# Antes de dibujar solo vale esto (LEEME de la 0.2.2.28): pozo menos segmento 2 = lo apartado para el primer trabajo. AgxwJobReserveMb puede decir 0 hasta el primer dibujo
$res = if ($poz -and $seg) { $poz - $seg } else { 0 }; Anota "pozo $poz MiB, segmento 2 de $seg MiB: apartados $res MiB para el primer trabajo"
if ($res -lt 800) {
    Anota 'OJO: sin reserva, el primer trabajo pide sus trozos a Windows'
    $t = @(& "$g\mias\memoria\tramos-mem.exe" --vacia); $t | % { Anota "memoria: $_" }; $hay = 0; foreach ($l in $t) { if ($l -match 'se puede mover (\d+)') { $hay = [int]$Matches[1] } }
    if ($hay -lt 230) { Anota "sin reserva y solo $hay trozos de 4 MiB (hacen falta 230): no abro la GPU"; Volver; Anota 'FIN sin-memoria'; exit 1 }
}
$a = Prueba 'dx11-clear'; $a | select -SkipLast 1; if ($a[-1] -eq '0') { $b = Prueba 'dx11-tri'; $b | select -SkipLast 1 }
$q = Clave; Anota "primer trabajo: $((@('AgxwJobOpenMs', 'AgxwJobOpenFails', 'AgxwJobOpenStatus', 'AgxwJobReserveMb', 'AgxwJobReserveUsedMb', 'AgxwJobResult') | % { "$_=$($q.GetValue($_))" }) -join ' ')"; Foto 'tras-dibujar'; Write-VolumeCache C; Volver; Anota "FIN clear=$($a[-1]) tri=$(if ($b) { $b[-1] })"
