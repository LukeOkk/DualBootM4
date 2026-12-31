# La primera vez que se enciende la pantalla HDMI nativa en este PC. Pregunta antes, la enciende, pregunta si se ve y, si nadie contesta, vuelve sola a la imagen del arranque.
#   sin nada   tarea «DualBootM4 primera vez», al iniciar sesión: una sola prueba; si se cortó o no se vio, no insiste
#   -Icono     icono «PROBAR PANTALLA HDMI»: otra vez, cuando la persona quiera
#   -Red SEG   lo lanza este mismo guion: si a los SEG segundos la prueba sigue sin terminar, apaga la pantalla
# sin-probar.txt: nadie ha dicho que se ve bien (lo ponen instalar-drivers.ps1 y volver.ps1; mientras exista, gpu-inicio.ps1 no enciende la gráfica).
# intentado.txt: ya hubo una prueba.   en-prueba.txt: hay una ahora mismo.   modo-preferido.txt: el modo con el que se vio bien.   salida-entera.txt: ya se pidió una vez la salida entera (al final).
# Mientras no haya un sí, la pantalla está marcada como apagada para el arranque siguiente: después de un corte Windows vuelve con la imagen del arranque.
param([switch]$Icono, [int]$Red = 0, [int]$Antes = 90, [int]$Despues = 45)
. "$PSScriptRoot\drr\comun-drr.ps1"; $h = $PSScriptRoot; $ps = "$env:SystemRoot\System32\WindowsPowerShell\v1.0\powershell.exe"
$sin = "$h\sin-probar.txt"; $intento = "$h\intentado.txt"; $prueba = "$h\en-prueba.txt"; $pref = "$h\modo-preferido.txt"; $mejor = '3840x2160@120'
$titulo = 'Pantalla HDMI del Mac mini'; $entera = "$h\salida-entera.txt"
function Di([string]$t) { $l = '{0:yyyy-MM-dd HH:mm:ss} {1}' -f (Get-Date), $t; [Console]::WriteLine($l); Add-Content "$h\primera-vez.log" $l -Encoding UTF8 }
function Encendida { "$((Get-PnpDevice -InstanceId $Idd).Status)" -eq 'OK' }
function Aviso([string]$t) { Di "aviso: $t"; [void](New-Object -ComObject WScript.Shell).Popup($t, 60, $titulo, 4160) }
if (-not (Test-Path $sin)) { if ($Icono) { Aviso 'La pantalla HDMI nativa ya está puesta: no hay nada que probar.' }; exit 0 }
if ($Red) {
    $mia = Get-Content $prueba -First 1 -ErrorAction SilentlyContinue; function Mia { $mia -and (Get-Content $prueba -First 1 -ErrorAction SilentlyContinue) -eq $mia }      # la de otra prueba posterior tiene su propia red
    $fin = (Get-Date).AddSeconds($Red); while ((Mia) -and (Get-Date) -lt $fin) { Start-Sleep 1 }
    if (Mia) {
        Di "red: la prueba no terminó en $Red s: apago la pantalla nativa"
        for ($i = 0; $i -lt 6 -and (Encendida) -and (Mia); $i++) { if ($i) { Start-Sleep 10 }; Disable-PnpDevice -InstanceId $Idd -Confirm:$false -ErrorAction SilentlyContinue }
        Di "red: $(if (Encendida) { 'sigue encendida; en el próximo arranque de Windows no se enciende' } else { 'apagada' })"; if (Mia) { Remove-Item $prueba -Force -ErrorAction SilentlyContinue }
    }
    exit 0
}
$creada = $false; $mx = New-Object Threading.Mutex($true, 'Global\dbm-primera-vez', [ref]$creada); if (-not $creada) { exit 0 }
if ((Test-Path $intento) -and -not $Icono) {      # si la prueba se cortó antes de dejarla apagada para este arranque, la pantalla está encendida sin que nadie lo aprobara
    if (Encendida) { Di 'la prueba se cortó y la pantalla nativa quedó encendida sin un sí: la apago'; Disable-PnpDevice -InstanceId $Idd -Confirm:$false }
    exit 0
}
Add-Type -AssemblyName System.Windows.Forms, System.Drawing; [Windows.Forms.Application]::EnableVisualStyles()
Add-Type 'using System.Runtime.InteropServices; public static class Cfg { [DllImport("cfgmgr32", CharSet = CharSet.Unicode)] static extern int CM_Locate_DevNodeW(out uint h, string id, uint f); [DllImport("cfgmgr32")] static extern int CM_Set_DevNode_Registry_PropertyW(uint h, uint p, ref uint v, uint n, uint f); public static int Pon(string id, uint v) { uint h; int r = CM_Locate_DevNodeW(out h, id, 1); return r != 0 ? r : CM_Set_DevNode_Registry_PropertyW(h, 0xB, ref v, 4, 0); } }'
# Devuelve 'si', 'no' o 'nada' (nadie contestó en ese tiempo)
function Pregunta([string]$texto, [string]$si, [string]$no, [int]$seg) {
    $script:resp = 'nada'; $script:quedan = $seg
    $v = New-Object Windows.Forms.Form -Property @{ Text = $titulo; TopMost = $true; StartPosition = 'CenterScreen'; FormBorderStyle = 'FixedDialog'; ControlBox = $false; ClientSize = (New-Object Drawing.Size(640, 350)); Font = (New-Object Drawing.Font('Segoe UI', 13)) }
    $e = New-Object Windows.Forms.Label -Property @{ Left = 24; Top = 20; Width = 592; Height = 250 }
    $b1 = New-Object Windows.Forms.Button -Property @{ Text = $si; Left = 50; Top = 282; Width = 250; Height = 50 }; $b2 = New-Object Windows.Forms.Button -Property @{ Text = $no; Left = 340; Top = 282; Width = 250; Height = 50 }
    $b1.Add_Click({ $script:resp = 'si'; $v.Close() }); $b2.Add_Click({ $script:resp = 'no'; $v.Close() }); $v.Controls.AddRange(@($e, $b1, $b2))
    $late = { $e.Text = $texto.Replace('{0}', "$script:quedan"); if ($script:quedan-- -le 0) { $v.Close() } }
    $t = New-Object Windows.Forms.Timer -Property @{ Interval = 1000 }; $t.Add_Tick($late); & $late; $t.Start(); [void]$v.ShowDialog(); $t.Stop(); $v.Dispose(); $script:resp
}
function Hijo([string]$que) { $o = & $ps -NoProfile -ExecutionPolicy Bypass -File "$h\drr\idd.ps1" $que 2>&1 | Out-String; $rc = $LASTEXITCODE; Di "  idd.ps1 $que`: rc=$rc $(($o -split "`r?`n") | Where-Object { $_.Trim() } | Select-Object -Last 1)"; $rc }

Di "--- empieza$(if ($Icono) { ' (icono)' })"
$segunda = Test-Path $intento; if (Encendida) { [void](Hijo '-Apaga') }      # encendida sin aprobar
$fin = (Get-Date).AddSeconds($Antes); do { $s = Invoke-Ctl 'status'; $listo = $s -match 'State=3\b[\s\S]*Adopt=3\b'; if (-not $listo) { Start-Sleep 3 } } while (-not $listo -and (Get-Date) -lt $fin)
if (-not $listo) { Di "el driver HDMI no está listo: $(($s -split "`n")[0].Trim())"; if ($Icono) { Aviso 'La pantalla HDMI nativa no está lista en este arranque. Reinicia el Mac y prueba otra vez.' }; exit 1 }
$r = Pregunta "Voy a encender la pantalla HDMI con el driver nativo del Mac: $(if ($segunda) { 'esta vez en el modo que elija Windows' } else { '4K a 120 Hz si el monitor puede' }), y la gráfica a partir del próximo reinicio.`n`nLa imagen se irá unos segundos. Si después no se ve nada, no toques nada: vuelve sola a esta en menos de tres minutos.`n`nEsta ventana se cierra en {0} s." 'Probar ahora' 'Ahora no' 60
if ($r -ne 'si') { Di "antes de probar: $r"; exit 0 }      # sin tocar nada: se vuelve a preguntar en el próximo inicio de sesión

# --- la prueba. Las marcas van al disco antes de tocar la pantalla, para que un corte no la repita solo
Set-Content $intento "$(Get-Date -Format s)"; Set-Content $prueba "$(Get-Date -Format s)"; Write-VolumeCache C
Start-Process $ps "-NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File `"$PSCommandPath`" -Red 150" -WindowStyle Hidden
# Dice si ha vuelto de verdad. Si no se apagó, en-prueba.txt se queda y la red (-Red) lo sigue intentando
function Vuelve([string]$por) { Di "vuelvo a la imagen del arranque: $por"; [void](Hijo '-Apaga'); $bien = -not (Encendida); if ($bien) { Remove-Item $prueba -Force -ErrorAction SilentlyContinue }; Write-VolumeCache C | Out-Null; $bien }
function Imagen([int]$seg) { $f = (Get-Date).AddSeconds($seg); do { if ((Invoke-Ctl 'status') -match 'State=4\b') { return $true }; Start-Sleep 1 } while ((Get-Date) -lt $f); $false }
$modo = ''
try {
    $rc = Hijo '-Enciende'; Di "  hasta que alguien diga que sí, apagada para el próximo arranque: rc=$([Cfg]::Pon($Idd, 1))"
    if (-not (Encendida)) { throw 'la pantalla nativa no arrancó' }
    & "$env:SystemRoot\System32\DisplaySwitch.exe" /internal; Start-Sleep 6      # solo la nativa: con dos pantallas, la mitad de las ventanas saldrían en la que no se ve
    if (-not $segunda) {      # si la primera vez no se vio, la segunda va con el modo que elija Windows
        $o = & "$h\modos.ps1" -Set $mejor -Prueba | Out-String; if ($o -match [regex]::Escape("cambio a $mejor -> 0")) { $modo = $mejor }; Di "  modo $mejor`: $(if ($modo) { 'puesto' } else { 'el monitor no lo ofrece' })"; Start-Sleep 3
    }
    $m = Get-Monitor; Di "  $((Invoke-Ctl 'status') -split "`n" | Select-Object -First 1) | $($m.Texto)"
    if (-not (Imagen 10)) { throw 'la pantalla nativa no llegó a dar imagen' }      # la pregunta saldría en la de reserva, y un sí aprobaría una pantalla que nadie ha visto
    $r = Pregunta "¿Se ve bien la pantalla?`n`nSí: se queda así en todos los arranques.`nNo: vuelve la imagen de antes.`n`nSi no contestas, vuelve sola en {0} s." 'Sí, se ve bien' 'No, vuelve' $Despues
    if ($r -eq 'si' -and -not ((Test-Path $prueba) -and (Encendida) -and (Imagen 5))) { throw 'la pantalla nativa ya no estaba puesta: la apagó Ctrl+Alt+F9 o la red de seguridad' }
} catch { $r = "$($_.Exception.Message)" }
if ($r -ne 'si') {
    if (Vuelve $r) { Aviso 'Ha vuelto la imagen del arranque. Para probar otra vez: el icono PROBAR PANTALLA HDMI del escritorio. La segunda vez usa el modo que elija Windows.' }
    else { Aviso 'No he podido apagar la pantalla nativa. Si no se ve bien, reinicia el Mac: en ese arranque vuelve la imagen de antes.' }
    exit 1
}

# --- se ve bien: encendida en todos los arranques. Fabric e Iomfb: desde el próximo, el driver lleva la salida entera (10 bits y refresco variable). El driver la deja si
# falla su firmware, y dbm-guardian si el driver dice que no hay imagen; que el monitor la enseñe no lo sabe ninguno de los dos. Para eso está Ctrl+Alt+F9 (volver.ps1), que
# la quita. Por eso, si ya se pidió una vez, aquí se pregunta antes de pedirla otra.
Remove-Item $sin, $intento, $prueba -Force -ErrorAction SilentlyContinue; Di "se ve bien: encendida en todos los arranques, rc=$([Cfg]::Pon($Idd, 0))"
if ($modo) { [void](& "$h\modos.ps1" -Set $modo); Set-Content $pref $modo -Encoding ASCII } else { Remove-Item $pref -Force -ErrorAction SilentlyContinue }      # el de otro monitor no vale
if (-not (Test-Path "$Svc\Parameters")) { New-Item "$Svc\Parameters" -Force | Out-Null }
$nodrr = "$(Split-Path $h)\gpu\drr\no.txt"; $pone = -not (Test-Path $entera) -or (Pregunta "La otra vez, desde el reinicio, el driver llevaba la salida completa: 10 bits y refresco dinámico (DRR).`n`n¿Se veía bien después de reiniciar?`n`nSí: la vuelvo a poner desde el próximo arranque.`nNo: se queda la sencilla, que es la que ves ahora, sin DRR.`n`nSi no contestas en {0} s, se queda la sencilla." 'Sí, se veía bien' 'No se veía' 60) -eq 'si'
if ($pone) {
    Set-ItemProperty "$Svc\Parameters" -Name Fabric -Type DWord -Value 3; Set-ItemProperty "$Svc\Parameters" -Name Iomfb -Type DWord -Value ([int]0x80070007); Set-Content $entera (Get-Date -Format s)
    # la cuenta de fallos del driver y la marca del guardián: con ellas puestas no la usaría, o no la vigilaría
    Remove-Item "$env:SystemRoot\System32\drivers\DriverData\AppleDisplayExt.tries", 'C:\ProgramData\DualBootM4\guardian-reinicio.txt' -Force -ErrorAction SilentlyContinue
    if ((Test-Path $nodrr) -and (Get-Content $nodrr -First 1) -like 'salida sencilla*') { Remove-Item $nodrr -Force }
} else {
    Remove-ItemProperty "$Svc\Parameters" -Name Fabric, Iomfb -ErrorAction SilentlyContinue; Set-Content $nodrr 'salida sencilla: no tiene refresco variable'
}
Write-VolumeCache C; Di "salida entera desde el próximo arranque: $pone"
Aviso "Listo. Reinicia Windows cuando quieras: desde ese arranque se enciende sola la gráfica$(if ($pone) { ', con el refresco dinámico (DRR)' }), unos 7 minutos después de iniciar sesión."
exit 0
