# drr-fijo.ps1: la pantalla sale por la GPU a 4K y 120 Hz (o a 1080p y 240 Hz o mas, si el monitor esta en ese modo) con el refresco dinámico de Windows (DRR) y se queda así, vigilada.
#   -Registra        crea las tres tareas y los dos iconos del escritorio
#   -Corre           tarea «DualBootM4 DRR», icono «PONER DRR»: toma la pantalla, pregunta la primera vez si se ve bien y vigila mientras dure
#   -Corre -Inicio   tarea «DualBootM4 DRR inicio»: lo mismo en cada arranque; la lanza gpu-inicio.ps1 cuando la GPU ha encendido bien
#   -Fuera           tarea «DualBootM4 DRR fuera», icono «PANTALLA NORMAL», Ctrl+Alt+P: vuelve a la IDD y ya no se pone en los arranques
# Vuelve sola a la IDD si la GPU tiene un fallo, si el controlador deja de latir o si la pantalla deja de recibir el escritorio.
# si-ANCHOxALTO-MONITOR.txt: la persona dijo que se ve bien con ese modo de ese monitor.  no.txt: no ponerlo en los arranques.  en-marcha.txt: la GPU tiene la pantalla («nuevo» los 3 primeros minutos, luego «estable»).
# juegos.txt: un programa por línea, sin .exe. Mientras haya abierto uno de ellos manda la pantalla normal, y al cerrarlo vuelve el DRR. Con ! delante (!cs2): ese juego se ve bien con el DRR y no se quita; el CS2 se ve desde el 31-dic, con AgxwHdmiRgba=2.
param([switch]$Registra, [switch]$Corre, [switch]$Inicio, [switch]$Fuera, [int]$Espera = 0, [int]$Latido = 0)
$ErrorActionPreference = 'Continue'; if (-not $Espera) { $Espera = if ($Inicio) { 600 } else { 90 } }; $d = $PSScriptRoot; $w = Split-Path (Split-Path $d); $n = 'DualBootM4 DRR'
$ctl = "$w\hdmi\dispext_ctl.exe"; $py = "$w\python\python.exe"; $ps = "$env:SystemRoot\System32\WindowsPowerShell\v1.0\powershell.exe"
$idd = $(if ($cual = (Get-ItemProperty 'HKLM:\SOFTWARE\DualBootM4\Idd' -ErrorAction SilentlyContinue).Instancia) { $cual } else { 'ROOT\DISPLAY\0000' }); $gpu = 'ACPI\AURA8132\0'; $queda = "$d\se-queda.txt"; $marca = "$d\en-marcha.txt"; $sal = "$d\sal.txt"; $no = "$d\no.txt"; $juegos = "$d\juegos.txt"
$ruta = 'HKLM:\SYSTEM\CurrentControlSet\Control\Class\' + (Get-PnpDeviceProperty -InstanceId $gpu -KeyName DEVPKEY_Device_Driver).Data

function Di([string]$t) { $l = '{0:yyyy-MM-dd HH:mm:ss} {1}' -f (Get-Date), $t; [Console]::WriteLine($l); Add-Content "$d\drr.log" $l -Encoding utf8 }
function Aviso([string]$t) { Di "aviso: $t"; [void](New-Object -ComObject WScript.Shell).Popup($t, 60, 'Refresco dinámico (DRR)', 4160) }
function Hijo([string]$guion, [string]$que) {
    $o = & $ps -NoProfile -ExecutionPolicy Bypass -File $guion $que.Split(' ') 2>&1 | Out-String; $rc = $LASTEXITCODE
    Di "  $(Split-Path $guion -Leaf) $que`: rc=$rc $(($o -split "`r?`n") | Where-Object { $_.Trim() } | Select-Object -Last 1)"; $rc
}
# El programa del controlador, con tiempo máximo: si el driver no contesta, quien vigila no se queda colgado con él
function Ctl([string]$que, [int]$seg = 10) {
    $p = [Diagnostics.Process]::Start((New-Object Diagnostics.ProcessStartInfo $ctl, $que -Property @{ UseShellExecute = $false; CreateNoWindow = $true; RedirectStandardOutput = $true; RedirectStandardError = $true }))
    $o = $p.StandardOutput.ReadToEndAsync(); $e = $p.StandardError.ReadToEndAsync(); if (-not $p.WaitForExit($seg * 1000)) { try { $p.Kill() } catch { }; $script:mudo++; return '' }; $script:mudo = 0; "$($o.Result)$($e.Result)"
}
function Num($q, [string]$v) { $x = $q.GetValue($v); if ($null -eq $x) { 0 } else { [long]$x } }
function Foto {
    $q = Get-Item $ruta; $b = [byte[]]$q.GetValue('AgxwHdmi'); if (-not $b -or $b.Length -lt 144) { $b = New-Object byte[] 176 }
    [pscustomobject]@{ Mal = (Num $q 'AgxwG15Recoveries') + (Num $q 'AgxwGpuOnlyLost') + (Num $q 'AgxwPagingUndone'); Pide = (Num $q 'AgxwG16Display'); Ban = [BitConverter]::ToInt32($b, 8); Mon = [BitConverter]::ToString($b, 52, 12); Res = "$([BitConverter]::ToUInt32($b, 28))x$([BitConverter]::ToUInt32($b, 32))"; Lat = [BitConverter]::ToUInt32($b, 4 * $Latido) }
}
# El modelo del monitor, sin número de serie: que se vea bien con uno no vale para otro
function Modelo { "$((Get-PnpDevice -Class Monitor -PresentOnly -Status OK -ErrorAction SilentlyContinue | Where-Object { (Get-PnpDeviceProperty -InstanceId $_.InstanceId -KeyName DEVPKEY_Device_Parent).Data -in $idd, $gpu } | Select-Object -First 1).InstanceId)".Split('\')[1] }
function Fallo {
    $x = Foto; $y = Get-Date
    if ($x.Mal -ne $base.Mal) { return 'la GPU ha tenido un fallo' }
    if ($x.Pide -ne 2) { return 'algo devolvió la pantalla' }
    if ($x.Lat -ne $script:lat) { $script:lat = $x.Lat; $script:tl = $y } elseif ($Latido -and ($y - $script:tl).TotalSeconds -gt 20) { return 'el controlador no contesta' }
    if (($x.Ban -band 0x1f) -eq 0x1f) { $script:tb = $y; $script:callado = 0 } elseif (($y - $script:tb).TotalSeconds -gt 8) {
        # monitor apagado o cambiando de modo (4K / 1080p): se espera a que vuelva, y desde entonces tiene 30 s
        $s = Ctl 'status'; if (-not $s) { $script:callado++; if ($script:callado -ge 3) { return 'el controlador HDMI no contesta' }; return }; $script:callado = 0
        if ($s -notmatch '\bHpd=1\b') { $script:tb = $y.AddSeconds(-8); return }
        if (($y - $script:tb).TotalSeconds -gt 38) { return ('la pantalla no recibe el escritorio (0x{0:x})' -f $x.Ban) }
    }
}
function Vuelve([string]$por, [bool]$hz = $true) {      # $hz: la pantalla normal vuelve a 60 Hz; se le pone el refresco fijo que tenia antes del DRR
    Di "vuelvo a la pantalla normal: $por"
    Set-ItemProperty $ruta -Name AgxwG16Display -Type DWord -Value 1; $fin = (Get-Date).AddSeconds(8); do { Start-Sleep 1 } while (((Foto).Ban -band 1) -and (Get-Date) -lt $fin); Start-Sleep 2
    for ($i = 0; $i -lt 2; $i++) { [void](Hijo "$w\hdmi\drr\idd.ps1" '-Enciende'); if ("$((Get-PnpDevice -InstanceId $idd).Status)" -eq 'OK') { break }; Start-Sleep 5 }
    [void](Hijo "$d\vuelve-idd.ps1" '-Quita'); Remove-Item $marca, $queda, $sal -Force -ErrorAction SilentlyContinue; Write-VolumeCache C; Di "IDD: $((Get-PnpDevice -InstanceId $idd).Status)"
    if ($hz) { Di "  $((& $py -X utf8 "$d\drr.py" fijo 2>&1 | Out-String).Trim())" }
}
function Juego {
    $l = @(Get-Content $juegos -ErrorAction SilentlyContinue | ForEach-Object { $_.Trim() } | Where-Object { $_ -and $_ -notmatch '^#' })
    $s = @($l -notmatch '^!'); $p = if ($s) { Get-Process $s -ErrorAction SilentlyContinue | Select-Object -First 1 }
    if (-not $p) { $i = [Ven]::Entera(); if ($i) { $p = Get-Process -Id $i -ErrorAction SilentlyContinue; if ($p -and "!$($p.Name)" -in $l) { $p = $null }; if ($p) { Add-Content $juegos $p.Name -Encoding utf8; Di "juego nuevo a pantalla completa: $($p.Name)" } } }
    if ($p) { $p.Name }
}
function Partida([string]$j) {
    if ((Foto).Pide -eq 2) { Vuelve "hay un juego abierto, $j" } else { Remove-Item $marca -Force -ErrorAction SilentlyContinue; Di "espero a que se cierre $j para poner el DRR" }
    $q = 0; while ($q -lt 3) { Start-Sleep 2; if ((Test-Path $sal) -or (Test-Path $no)) { Remove-Item $sal -Force -ErrorAction SilentlyContinue; Di 'la persona quiere la pantalla normal'; exit 0 }; if (Juego) { $q = 0 } else { $q++ } }
    Di "se cerró $j"; Set-Content $marca "nuevo $(Get-Date -Format s)"; Write-VolumeCache C; Entra
}
# idd.ps1 no apaga la pantalla normal con uno de estos juegos abierto, tampoco con los que se ven bien con el DRR: se espera a que se cierre
function Libre {
    $a = Get-Process cs2, ffxvi -ErrorAction SilentlyContinue | Select-Object -First 1; if (-not $a) { return }
    Di "espero a que se cierre $($a.Name): con él abierto no se cambia de pantalla"; Remove-Item $marca -Force -ErrorAction SilentlyContinue; $q = 0
    while ($q -lt 3) { Start-Sleep 2; if ((Test-Path $sal) -or (Test-Path $no)) { Remove-Item $sal -Force -ErrorAction SilentlyContinue; Di 'la persona quiere la pantalla normal'; exit 0 }; if (Get-Process cs2, ffxvi -ErrorAction SilentlyContinue) { $q = 0 } else { $q++ } }
    Di "se cerró $($a.Name)"; Set-Content $marca "nuevo $(Get-Date -Format s)"; Write-VolumeCache C
}
function Toma([int]$red) {
    Libre
    Di "  $((& $py -X utf8 "$d\drr.py" guarda 2>&1 | Out-String).Trim())"
    if ((Hijo "$d\vuelve-idd.ps1" "-Pon -Seg $red") -ne 0) { Di 'sin red de seguridad: no sigo'; return $false }
    if ((Hijo "$w\hdmi\drr\idd.ps1" '-Apaga') -ne 0) { Di 'la pantalla normal no se apagó: no sigo'; return $false }
    # Disable-PnpDevice apaga la IDD tambien para los arranques siguientes: se quita esa marca, para que el proximo empiece con la IDD, como siempre
    $e = "HKLM:\SYSTEM\CurrentControlSet\Enum\$idd"; $cf = [int](Get-ItemProperty $e).ConfigFlags
    if ($cf -band 1) { $r = [Cfg]::Pon($idd, [uint32]($cf -band -2)); Di "la IDD se queda apagada solo hasta el proximo arranque: rc=$r, ConfigFlags=$((Get-ItemProperty $e).ConfigFlags)" }
    # 2: Windows ofrece a los juegos imagenes RGBA ademas de BGRA (KMD 0.2.2.41 y Ext 0.1.57.0). El CS2 acaba cada cuadro con una copia RGBA: con un lienzo BGRA Windows no la hace y sale negro. Va antes de tomar la pantalla
    Set-ItemProperty $ruta -Name AgxwHdmiRgba -Type DWord -Value 2; Set-ItemProperty $ruta -Name AgxwG16Display -Type DWord -Value 2
    $fin = (Get-Date).AddSeconds(25); do { Start-Sleep -Milliseconds 500; $x = Foto } while (($x.Ban -band 0xf) -ne 0xf -and (Get-Date) -lt $fin)
    if (($x.Ban -band 0xf) -ne 0xf) { Di ('la GPU no tomo la pantalla: 0x{0:x}' -f $x.Ban); return $false }
    Start-Sleep 3; [void](& $py -X utf8 "$d\topologia.py" gpu 2>&1); Ajusta
}
function Ajusta {
    $o = & $py -X utf8 "$d\drr.py" mejor 2>&1 | Out-String; $script:img = $LASTEXITCODE -ne 1; Start-Sleep 1
    $m = (& $py -X utf8 "$d\drr.py" mira 2>&1 | Out-String).Trim(); Di "  $(($o -split "`r?`n" | Where-Object { $_ -match 'imagen|ofrece|comprobar|aplicar' }) -join ' | ')"; Di "  $m"
    # tras cerrar el CS2 (30-dic, 23:54) Windows lo acepto y lo quito en menos de 1 s: se repite hasta 3 veces
    for ($i = 0; $i -lt 3 -and $script:img -and $m -notmatch 'PUESTO'; $i++) { Start-Sleep 4; $o = & $py -X utf8 "$d\drr.py" pon 60 2>&1 | Out-String; Start-Sleep 2; $m = (& $py -X utf8 "$d\drr.py" mira 2>&1 | Out-String).Trim(); Di "  otra vez: $(($o -split "`r?`n" | Where-Object { $_ -match 'comprobar|aplicar' }) -join ' | ') $m" }
    $m -match 'PUESTO'
}
function Corte { $t = Ctl 'events'; if ($script:mudo) { return [int]$script:ultimo }; $c = [regex]::Matches($t, '(?m)^\s*(\d+)\s+\S+\s+HPD\s+high after (\d+) ms'); if ($c.Count) { [int]$c[$c.Count - 1].Groups[1].Value } else { 0 } }
# Toma la pantalla y, la primera vez con cada resolucion, pregunta si se ve bien. Nada = se queda; si no, dice por que no
function Entra {
    if (-not (Toma ($Espera + 120)) -or -not $script:img) { return 'el DRR no entra con este modo del monitor' }
    $script:tb = Get-Date; $res = (Foto).Res; $visto = "$d\si-$res-$(Modelo).txt"; $m = $null
    if (Test-Path $visto) { for ($i = 0; $i -lt 30 -and -not $m; $i++) { Start-Sleep 1; $m = if (Test-Path $sal) { 'lo pidió la persona' } else { Fallo } } }
    else { $r = Pregunta; Di "respuesta con $res`: $r"; if ($r -eq 'si') { Set-Content $visto (Get-Date -Format s) } else { $m = $r } }
    if ($m) { return $m }
    Set-Content $queda 'se queda'; Start-Sleep 3; [void](Hijo "$d\vuelve-idd.ps1" '-Quita'); Remove-Item $queda -Force -ErrorAction SilentlyContinue
    $script:ultimo = Corte; $script:mon = (Foto).Mon; $script:desde = Get-Date; $script:estable = $false; Di "BIEN: DRR puesto con $res; vigilo"
}
# El boton de modo del monitor (4K / 1080p) corta la señal 1 s y lo repite cada 7 s hasta recibir otra. Con la GPU de dueña nadie lo atiende: la pantalla vuelve a la IDD, que si lo sabe hacer, y cuando la imagen esta quieta pasa otra vez a la GPU
# Si la IDD llega despues del ultimo corte, nadie ha leido la lista de modos nueva: el monitor recibe uno que no sabe mostrar y se ven rayas (31-dic, 00:03). Se nota en que la lista no cambia. 1080p a 60 Hz se ve en los dos modos
function Lista { [int][regex]::Match((Ctl 'iomfb info'), 'Lists: (\d+) timings').Groups[1].Value }
function Firme([int]$c) { $q = 0; $fin = (Get-Date).AddSeconds(70); do { Start-Sleep 1; $u = Corte; if ($u -ne $c) { $c = $u; $q = 0 }; if ((Ctl 'signal 1') -match 'lanes yes') { $q++ } else { $q = 0 } } while ($q -lt 5 -and (Get-Date) -lt $fin); if ($q -ge 5) { $c } else { -1 } }
function Boton([int]$c) {
    $antes = Lista; $corto = (Ctl 'events') -match "(?m)^\s*$c\s+\S+\s+HPD\s+high after (9\d\d|10\d\d) ms"
    Di "la señal se cortó (suceso $c)"; Vuelve 'cambio de modo del monitor, o apagado y encendido' $false; $c = Firme $c; if ($c -lt 0) { return 'el monitor no recibe imagen' }
    if ($corto -and (Lista) -eq $antes) {
        Di "la lista de modos sigue siendo la de antes ($antes): $((& $py -X utf8 "$d\drr.py" sesenta 2>&1 | Out-String).Trim())"; Aviso 'El monitor cambió de modo y el PC no se enteró. Apaga el monitor con su botón de encendido y vuelve a encenderlo: el DRR se pondrá solo.'
        $fin = (Get-Date).AddMinutes(10); while ((Corte) -eq $c -and (Get-Date) -lt $fin -and -not (Test-Path $sal)) { Start-Sleep 1 }; if ((Corte) -eq $c) { Di 'nadie apagó el monitor: me quedo en la pantalla normal'; exit 0 }
        $c = Firme (Corte); if ($c -lt 0) { return 'el monitor no recibe imagen' }
    }
    Set-Content $marca "nuevo $(Get-Date -Format s)"; Entra
}
function Pregunta {
    Add-Type -AssemblyName System.Windows.Forms, System.Drawing; [Windows.Forms.Application]::EnableVisualStyles(); $script:resp = 'sin respuesta'; $script:reloj = [Diagnostics.Stopwatch]::StartNew()
    $v = New-Object Windows.Forms.Form -Property @{ Text = 'Refresco dinámico (DRR)'; TopMost = $true; StartPosition = 'CenterScreen'; FormBorderStyle = 'FixedDialog'; ControlBox = $false; ClientSize = (New-Object Drawing.Size(600, 290)); Font = (New-Object Drawing.Font('Segoe UI', 13)) }
    $e = New-Object Windows.Forms.Label -Property @{ Left = 24; Top = 20; Width = 552; Height = 190 }
    $b1 = New-Object Windows.Forms.Button -Property @{ Text = 'Sí, se ve bien'; Left = 60; Top = 222; Width = 220; Height = 50 }; $b2 = New-Object Windows.Forms.Button -Property @{ Text = 'No, vuelve'; Left = 320; Top = 222; Width = 220; Height = 50 }
    $b1.Add_Click({ $script:resp = 'si'; $v.Close() }); $b2.Add_Click({ $script:resp = 'no'; $v.Close() }); $v.Controls.AddRange(@($e, $b1, $b2))
    $late = { $script:quedan = [Math]::Max(0, $Espera - [int]$script:reloj.Elapsed.TotalSeconds); $e.Text = "¿Se ve bien la pantalla?`n`nSí: el DRR se queda puesto con este modo del monitor.`nNo: vuelve la pantalla normal (también con Ctrl+Alt+P).`n`nSi no contestas, vuelve sola en $([Math]::Floor($script:quedan / 60)):$('{0:00}' -f ($script:quedan % 60))."
        $m = Fallo; if (Test-Path $sal) { $m = 'lo pidió la persona' }; if ($m) { $script:resp = $m; $v.Close() } elseif ($script:quedan -le 0) { $v.Close() } }
    $t = New-Object Windows.Forms.Timer -Property @{ Interval = 1000 }; $t.Add_Tick($late); & $late; $t.Start(); [void]$v.ShowDialog(); $t.Stop(); $v.Dispose(); $script:resp
}

if ($Registra) {
    $quien = New-ScheduledTaskPrincipal -UserId "$env:COMPUTERNAME\$env:USERNAME" -LogonType Interactive -RunLevel Highest
    $como = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit ([TimeSpan]::Zero) -MultipleInstances IgnoreNew
    foreach ($x in @($n, '-Corre'), @("$n inicio", '-Corre -Inicio'), @("$n fuera", '-Fuera')) { $a = New-ScheduledTaskAction -Execute $ps -Argument "-NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File `"$PSCommandPath`" $($x[1])"; Register-ScheduledTask -TaskName $x[0] -Action $a -Principal $quien -Settings $como -Force | Out-Null; "$($x[0]): $((Get-ScheduledTask $x[0]).State)" }
    $sh = New-Object -ComObject WScript.Shell
    foreach ($x in @('PONER DRR', $n, ''), @('PANTALLA NORMAL', "$n fuera", 'CTRL+ALT+P')) { $l = $sh.CreateShortcut("$([Environment]::GetFolderPath('Desktop'))\$($x[0]).lnk"); $l.TargetPath = "$env:SystemRoot\System32\schtasks.exe"; $l.Arguments = "/run /tn `"$($x[1])`""; $l.WindowStyle = 7; if ($x[2]) { $l.Hotkey = $x[2] }; $l.Save(); "icono: $($x[0]) $($x[2])" }
    exit 0
}
if ($Fuera) {
    if (Test-Path "$w\hdmi\sin-probar.txt") { Aviso 'La pantalla HDMI nativa está sin aprobar: se prueba con el icono PROBAR PANTALLA HDMI.'; exit 0 }
    Set-Content $no 'la persona volvio a la pantalla normal'; $otro = $null
    if ([Threading.Mutex]::TryOpenExisting('Local\dbm-drr', [ref]$otro)) { $otro.Dispose(); Set-Content $sal 'sal'; Di 'icono: se lo pido al que vigila'
        $fin = (Get-Date).AddSeconds(20); while ((Test-Path $sal) -and (Foto).Pide -eq 2 -and (Get-Date) -lt $fin) { Start-Sleep 1 }
        if (-not (Test-Path $sal) -or (Foto).Pide -ne 2) { exit 0 }; Di 'el que vigila no contesta en 20 s: lo hago yo' }
    if ((Foto).Pide -eq 2 -or "$((Get-PnpDevice -InstanceId $idd).Status)" -ne 'OK') { Vuelve 'icono' } else { Di 'icono: ya estaba la pantalla normal' }; exit 0
}
if (-not $Corre) { Get-Content $PSCommandPath -TotalCount 7 -Encoding utf8; exit 1 }

$creada = $false; $mx = New-Object Threading.Mutex($true, 'Local\dbm-drr', [ref]$creada); if (-not $creada) { Di 'ya hay otro vigilando'; exit 0 }
Add-Type 'using System.Runtime.InteropServices; public static class Cfg { [DllImport("cfgmgr32", CharSet = CharSet.Unicode)] static extern int CM_Locate_DevNodeW(out uint h, string id, uint f); [DllImport("cfgmgr32")] static extern int CM_Set_DevNode_Registry_PropertyW(uint h, uint p, ref uint v, uint n, uint f); public static int Pon(string id, uint v) { uint h; int r = CM_Locate_DevNodeW(out h, id, 1); return r != 0 ? r : CM_Set_DevNode_Registry_PropertyW(h, 0xB, ref v, 4, 0); } }'
Add-Type 'using System; using System.Runtime.InteropServices; public static class Ven { [DllImport("shell32")] static extern int SHQueryUserNotificationState(out int s); [DllImport("user32")] static extern IntPtr GetForegroundWindow(); [DllImport("user32")] static extern uint GetWindowThreadProcessId(IntPtr h, out uint p); public static uint Entera() { int s; uint p; if (SHQueryUserNotificationState(out s) != 0 || s != 3) return 0; GetWindowThreadProcessId(GetForegroundWindow(), out p); return p; } }'      # 3: algo tiene la pantalla entera para el solo (Direct3D)
Remove-Item $sal, $queda -Force -ErrorAction SilentlyContinue; Di "--- empieza$(if ($Inicio) { ' (arranque)' })"
if ($Inicio) {
    if (Test-Path $marca) {      # se apago con la pantalla en la GPU: si fue un corte o un cuelgue, no se repite sin mas
        $antes = Get-Content $marca -First 1; $ini = (Get-CimInstance Win32_OperatingSystem).LastBootUpTime; $otro = (Get-Item $marca).LastWriteTime -lt $ini; Remove-Item $marca -Force      # $otro: la marca es de otro arranque, no de otra sesión de este
        if ($otro -and (Get-WinEvent -FilterHashtable @{ LogName = 'System'; ProviderName = 'Microsoft-Windows-Kernel-Power'; Id = 41; StartTime = $ini } -MaxEvents 1 -ErrorAction SilentlyContinue)) {
            if ($antes -match 'nuevo') { Set-Content $no 'corte en los 3 primeros minutos' }; Di "el arranque anterior acabo de golpe con la pantalla en la GPU ($antes): en este no la pongo"; exit 0
        }
    }
    if (Test-Path $no) { Di "no.txt: $(Get-Content $no -First 1)"; exit 0 }
} else { Remove-Item $no -Force -ErrorAction SilentlyContinue }
$ya = $false; $v31 = @((Get-Item 'HKLM:\SYSTEM\CurrentControlSet\Services\AppleAgxWddm').GetValue('AgxwDdiPicked')); $base = Foto; $por = ''
if ("$((Get-PnpDevice -InstanceId $gpu).Status)" -ne 'OK' -or $v31.Count -lt 2 -or $v31[1] -ne 0x31) { $por = 'la gráfica no está encendida en el modo que lo permite. Tras un arranque tarda unos 7 minutos' }
elseif ($base.Pide -eq 2 -and ($base.Ban -band 0x1f) -eq 0x1f -and -not $base.Mal) { $ya = $true }      # otro la dejo puesta: solo se vigila
elseif ($base.Pide -ne 1 -or $base.Mal -or "$((Get-PnpDevice -InstanceId $idd).Status)" -ne 'OK') { $por = 'la pantalla o la gráfica no están como hace falta. Reinicia el PC' }
if ($por) { Aviso "No puedo poner el DRR ahora: $por."; exit 1 }
if ($Inicio -and -not $ya -and -not (Test-Path "$d\si-*-$(Modelo).txt")) {      # nadie lo ha aprobado con este monitor: se pregunta antes, en la pantalla que sí se ve
    $r = (New-Object -ComObject WScript.Shell).Popup("La gráfica ya está encendida. ¿Pruebo ahora el refresco dinámico (DRR)?`n`nLa imagen se irá unos segundos. Si después no se ve nada, no toques nada: vuelve sola en unos dos minutos.", 600, 'Refresco dinámico (DRR)', 4132)
    if ($r -eq 7) { Set-Content $no 'la persona no quiso probarlo' }; if ($r -ne 6) { Di "sin probar: $(if ($r -eq 7) { 'no quiso' } else { 'nadie contestó' })"; exit 0 }; $Espera = 90
}
function Motivo([string]$m) { if ($m -notin 'no', 'sin respuesta', 'lo pidió la persona') { Aviso "La pantalla es la normal, sin DRR: $m.`n`nPara que no lo intente en cada arranque: icono PANTALLA NORMAL. Para probar otra vez: PONER DRR." } }
Set-Content $marca "nuevo $(Get-Date -Format s)"; Write-VolumeCache C; $script:tb = $script:tl = Get-Date; $script:lat = $null; $script:img = $true
if ($ya) { Di 'la GPU ya tenia la pantalla: solo vigilo'; $ultimo = Corte; $mon = (Foto).Mon; $desde = Get-Date; $estable = $false }
else { $j = Juego; if (-not $j -and -not $Inicio -and (Get-Process cs2, ffxvi -ErrorAction SilentlyContinue)) { Aviso 'El DRR se pondrá solo cuando cierres el juego.' }; $m = if ($j) { if (-not $Inicio) { Aviso 'El DRR se pondrá solo cuando cierres el juego.' }; Partida $j } else { Entra }; if ($m) { if ($m -eq 'no' -and (Foto).Res -eq '3840x2160') { Set-Content $no 'la persona dijo que no se ve bien a 4K' }; Vuelve $m; Motivo $m; exit 0 } }
while ($true) {
    Start-Sleep 2; $c = Corte; $m = if (Test-Path $sal) { 'lo pidió la persona' } elseif ($script:mudo -ge 3) { 'el controlador HDMI no contesta' } elseif ($j = Juego) { Partida $j } elseif ($c -gt $ultimo) { Boton $c } else { Fallo }
    if ($m) { Vuelve $m; Motivo $m; exit 0 }
    if (-not $estable -and ((Get-Date) - $desde).TotalSeconds -gt 180) { Set-Content $marca "estable $(Get-Date -Format s)"; $estable = $true }
}
