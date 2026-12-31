# Al iniciar sesion enciende la GPU sola, una vez por arranque, con el driver que ya este instalado (lo hace rearmar.ps1; la pantalla nativa se va algo mas de un minuto).
#   -Pon: crea la tarea 'DualBootM4 GPU'.   -Quita: la borra.   -Ensayo: solo mira si ahora podria.
# Espera a que la GPU lleve 5 min con corriente, a que haya imagen y a que nadie este probando la pantalla. Se anula con gpu\no-gpu.txt o C:\ProgramData\DualBootM4\PARAR-GPU.
# Si el encendido de otro arranque no llego a terminar (pantallazo o cuelgue) NO lo repite solo: pregunta. Con dos fallos seguidos sin cuelgue, tambien pregunta.
param([switch]$Pon, [switch]$Quita, [switch]$Ensayo, [int]$Minutos = 20)
$ErrorActionPreference = 'Stop'; $g = $PSScriptRoot; $n = 'DualBootM4 GPU'; $reg = "$g\gpu-inicio.log"; $marcha = "$g\inicio-en-marcha.txt"; $fallos = "$g\inicio-fallos.txt"; $ps = "$env:SystemRoot\System32\WindowsPowerShell\v1.0\powershell.exe"
if ($Quita) { Unregister-ScheduledTask -TaskName $n -Confirm:$false -ErrorAction SilentlyContinue; 'quitada'; exit 0 }
if ($Pon) {
    $a = New-ScheduledTaskAction -Execute $ps -Argument "-NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File `"$PSCommandPath`""
    $o = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit (New-TimeSpan -Hours 1) -MultipleInstances IgnoreNew
    $p = New-ScheduledTaskPrincipal -UserId "$env:COMPUTERNAME\$env:USERNAME" -LogonType Interactive -RunLevel Highest
    Register-ScheduledTask -TaskName $n -Trigger (New-ScheduledTaskTrigger -AtLogOn -User "$env:COMPUTERNAME\$env:USERNAME") -Action $a -Principal $p -Settings $o -Force | Out-Null; "tarea '$n': $((Get-ScheduledTask $n).State)"; exit 0
}
$ErrorActionPreference = 'Continue'      # con 'Stop', PowerShell 5.1 toma por fallo propio lo que un programa escribe por stderr
function Di([string]$t) { $l = '{0:yyyy-MM-dd HH:mm:ss} {1}' -f (Get-Date), $t; $l; if (-not $Ensayo) { Add-Content $reg $l -Encoding utf8 } }
function Ventana([string]$t, [int]$seg, [int]$tipo) { if ($Ensayo) { return 0 }; (New-Object -ComObject WScript.Shell).Popup($t, $seg, 'Gráfica del Mac mini', $tipo) }
function Aviso([string]$t) { Di "aviso: $t"; [void](Ventana $t 60 4160) }
function Otra([string]$por) {      # la grafica no insiste sola; si la persona dice que si, otra vez
    Di $por | Out-Host; $r = (Ventana "La gráfica está apagada: $por.`n`n¿La enciendo en este arranque? La imagen se irá algo más de un minuto.`n`nSi nadie contesta, sigue apagada." 120 4388) -eq 6
    Di $(if ($r) { 'la persona quiere que lo intente' } else { 'no lo intento: en el proximo inicio de sesion vuelvo a preguntar' }) | Out-Host; $r
}
function Escribe([string]$f, [string]$t) { $b = [Text.Encoding]::ASCII.GetBytes($t); $s = New-Object IO.FileStream($f, 'Create', 'Write', 'Read', 4096, 'WriteThrough'); try { $s.Write($b, 0, $b.Length); $s.Flush($true) } finally { $s.Close() } }
$ini = (Get-CimInstance Win32_OperatingSystem).LastBootUpTime; $este = $ini.ToString('yyyy-MM-dd HH:mm:ss'); Di "arranque $este$(if ($Ensayo) { ' (ensayo)' })"
if (-not (Get-PnpDevice -PresentOnly -InstanceId 'ACPI\AURA8132\0' -ErrorAction SilentlyContinue)) { Di 'este equipo no tiene la grafica: nada que hacer'; exit 0 }
if (Test-Path "$(Split-Path $g)\hdmi\sin-probar.txt") { Di 'la pantalla HDMI nativa esta sin aprobar (hdmi\primera-vez.ps1): no toco nada'; exit 0 }
if (-not $Ensayo) {      # si se apago con la pantalla en la GPU (gpu\drr\drr-fijo.ps1), este arranque empieza como siempre: la pantalla es de la IDD
    $kd = 'HKLM:\SYSTEM\CurrentControlSet\Control\Class\' + (Get-PnpDeviceProperty -InstanceId 'ACPI\AURA8132\0' -KeyName DEVPKEY_Device_Driver).Data; if ((Get-Item $kd).GetValue('AgxwG16Display') -eq 2) { Set-ItemProperty $kd -Name AgxwG16Display -Type DWord -Value 1; Di 'AgxwG16Display seguia en 2: puesto en 1' }
    if ("$((Get-PnpDevice -InstanceId $(if ($cual = (Get-ItemProperty 'HKLM:\SOFTWARE\DualBootM4\Idd' -ErrorAction SilentlyContinue).Instancia) { $cual } else { 'ROOT\DISPLAY\0000' })).Status)" -ne 'OK') { Di "la IDD estaba apagada: $(& $ps -NoProfile -ExecutionPolicy Bypass -File "$(Split-Path $g)\hdmi\drr\idd.ps1" -Enciende 2>&1 | Select-Object -Last 1)" }
    Add-Type -AssemblyName System.Windows.Forms      # con un monitor nuevo Windows reparte el escritorio entre la pantalla nativa y la del arranque, que no se ve
    if ([Windows.Forms.Screen]::AllScreens.Count -gt 1 -and "$((Get-PnpDevice -InstanceId $(if ($cual = (Get-ItemProperty 'HKLM:\SOFTWARE\DualBootM4\Idd' -ErrorAction SilentlyContinue).Instancia) { $cual } else { 'ROOT\DISPLAY\0000' })).Status)" -eq 'OK') { Di 'dos pantallas: dejo solo la nativa'; & "$env:SystemRoot\System32\DisplaySwitch.exe" /internal; Start-Sleep 6 }
}
if ((Test-Path "$g\no-gpu.txt") -or (Test-Path 'C:\ProgramData\DualBootM4\PARAR-GPU')) { Di 'anulada (no-gpu.txt o PARAR-GPU)'; exit 0 }
if (Test-Path $marcha) { if (-not (Otra "el último encendido, en el arranque del $(Get-Content $marcha -First 1), se cortó antes de terminar")) { exit 2 }; Remove-Item $marcha -Force }
$f = if (Test-Path $fallos) { [int](Get-Content $fallos -First 1) } else { 0 }; if ($f -ge 2) { if (-not (Otra "los $f últimos encendidos han fallado")) { exit 2 }; Remove-Item $fallos -Force; $f = 0 }
if (-not $Ensayo -and -not $f -and "$((Get-PnpDevice -InstanceId 'ACPI\AURA8132\0').Status)" -eq 'OK') {      # otro inicio de sesion en el mismo arranque: la grafica sigue encendida y el DRR se fue con la sesion anterior
    Di "la GPU ya estaba encendida en este arranque; $(& "$g\ventanas.ps1" -Repon)"; Start-ScheduledTask -TaskName 'DualBootM4 DRR inicio' -ErrorAction SilentlyContinue; exit 0
}
if (-not $Ensayo) { Di "$(& "$g\ventanas.ps1" -Retira)" }      # rearmar.ps1 no enciende la GPU con el escritorio permitido
$fin = (Get-Date).AddMinutes($Minutos); $era = ''; $listo = $false
while (-not $listo -and (Get-Date) -lt $fin) {
    $t = if ((Test-Path 'C:\ProgramData\DualBootM4\pantalla-en-pruebas') -and (Get-Item 'C:\ProgramData\DualBootM4\pantalla-en-pruebas').LastWriteTime -gt $ini) { 'se esta probando la pantalla' } elseif (Test-Path "$g\no-gpu.txt") { 'anulada' }
    else { $x = & $ps -NoProfile -ExecutionPolicy Bypass -File "$g\rearmar.ps1" -Ensayo 2>&1 | Out-String; if ($x -match 'todo listo') { $listo = $true; 'todo listo' } else { (($x -split "`r?`n") | Where-Object { $_ -match '\S' -and $_ -notmatch 'enlace: vivo' } | Select-Object -First 1) -replace '^.*rearmar\.ps1 : ', '' } }
    if ($t -ne $era) { Di "$t"; $era = $t }
    if (-not $Ensayo -and -not $dicho -and -not $listo -and ("$x" -replace '\s') -match 'noestaenelmodoquehacefalta:.*?State=4') {      # imagen hay, pero no en 4K a 120 o 144
        $dicho = $true
        if ((Ventana "La gráfica se enciende con la pantalla en 4K a 120 o 144 Hz, lo único que está probado, y ahora está en otro modo.`n`nSí: enciéndela con la imagen que hay, ahora y en los próximos arranques.`nNo: espera a que yo cambie el modo (un cuarto de hora)." 300 4388) -eq 6) { Remove-Item "$(Split-Path $g)\hdmi\modo-preferido.txt" -Force -ErrorAction SilentlyContinue; Di 'la persona quiere encenderla con el modo que hay' }
    }
    if ($t -match 'codigo 12|ya se intento|hay un arme puesto|quedo puesto|no esta en codigo 43|DisableAuto|anulada') { Di 'esto no se arregla esperando: lo dejo'; if ($t -ne 'anulada') { Aviso "La gráfica no se enciende en este arranque: $($t -replace '^powershell\.exe : ')." }; exit 1 }
    if (-not $listo) { if ($Ensayo) { exit 1 }; Start-Sleep 10 }
}
if (-not $listo) { Di "en $Minutos minutos no se dieron las condiciones: lo dejo"; Aviso "La gráfica no se ha encendido: $($era -replace '^powershell\.exe : ').`n`nPara intentarlo otra vez, cierra la sesión y vuelve a entrar."; exit 1 }
if ($Ensayo) { Di 'ENSAYO: aqui la encenderia'; exit 0 }
Escribe $marcha $este; Write-VolumeCache C; $t0 = Get-Date
$x = & $ps -NoProfile -ExecutionPolicy Bypass -File "$g\rearmar.ps1" -Espera 1 2>&1 | Out-String; $rc = $LASTEXITCODE; $bien = $x -match 'FIN clear=0 tri=0'
if ($bien) { Remove-Item $fallos -Force -ErrorAction SilentlyContinue; Di "$(& "$g\ventanas.ps1" -Repon)" } elseif ((Get-Item "$g\intento.txt" -ErrorAction SilentlyContinue).LastWriteTime -ge $t0) { Escribe $fallos "$($f + 1)" }      # solo cuenta si rearmar.ps1 llego a armar la grafica
Remove-Item $marcha -Force -ErrorAction SilentlyContinue; Write-VolumeCache C
if ($bien) { Start-ScheduledTask -TaskName 'DualBootM4 DRR inicio' -ErrorAction SilentlyContinue }      # la pantalla pasa a la GPU con el DRR, si la persona no lo ha quitado
Di "$(if ($bien) { 'BIEN: GPU encendida' } else { 'NO quedo encendida' }) (rc=$rc): $((($x -split "`r?`n") | Where-Object { $_ -match 'FIN ' } | Select-Object -Last 1))"; if (-not $bien) { Aviso 'La gráfica no ha quedado encendida en este arranque. El detalle está en dbm\gpu\gpu-inicio.log y en dbm\gpu\rearmar.log.' }; exit $(if ($bien) { 0 } else { 1 })
