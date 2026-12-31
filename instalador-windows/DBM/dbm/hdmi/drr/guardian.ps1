# Guardian residente (nota 261, punto 3). Vive en la sesion de la persona. Solo actua si el monitor esta enchufado (HPD = 1), alguien toco teclado o raton en el ultimo minuto y pasan -Negro segundos seguidos sin estado 4.
#   Entonces: 'iomfb log' a un archivo -> 'iomfb boot' (el servicio de arranque) -> 30 s. Si sigue sin imagen o el firmware no contesta: Iomfb = 0 y UN reinicio, con marca en disco para que nunca haya un segundo.
#   -Pon: tarea al iniciar sesion, y en marcha ya.   -Quita.   -Ensayo: no reinicia ni toca el registro.   Se aparta mientras alguien prueba la pantalla, se enciende la GPU o la IDD esta apagada a proposito.
param([switch]$Pon, [switch]$Quita, [switch]$Ensayo, [int]$Negro = 40, [int]$Paso = 10, [int]$Tras = 30, [int]$Vueltas = 0)
. "$PSScriptRoot\comun-drr.ps1"; $n = 'dbm-guardian'; $reg = "$PSScriptRoot\guardian.log"; $marca = if ($Ensayo) { "$H\guardian-reinicio.txt" } else { 'C:\ProgramData\DualBootM4\guardian-reinicio.txt' }
function Di([string]$t) { $l = '{0:yyyy-MM-dd HH:mm:ss} {1}' -f (Get-Date), $t; $l; $b = [Text.Encoding]::UTF8.GetBytes("$l`r`n"); $f = New-Object IO.FileStream($reg, 'Append', 'Write', 'ReadWrite', 4096, 'WriteThrough'); try { $f.Write($b, 0, $b.Length); $f.Flush($true) } finally { $f.Close() } }
if ($Quita) { Stop-ScheduledTask -TaskName $n -ErrorAction SilentlyContinue; Unregister-ScheduledTask -TaskName $n -Confirm:$false -ErrorAction SilentlyContinue; 'quitado'; exit 0 }
if ($Pon) {
    $yo = [Security.Principal.WindowsIdentity]::GetCurrent().Name; $a = New-ScheduledTaskAction -Execute "$env:SystemRoot\System32\WindowsPowerShell\v1.0\powershell.exe" -Argument "-NoProfile -NonInteractive -WindowStyle Hidden -ExecutionPolicy Bypass -File `"$PSCommandPath`""
    $o = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -Priority 5 -ExecutionTimeLimit ([TimeSpan]::Zero) -MultipleInstances IgnoreNew -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 1)
    Register-ScheduledTask -TaskName $n -Trigger (New-ScheduledTaskTrigger -AtLogOn -User $yo) -Action $a -Principal (New-ScheduledTaskPrincipal -UserId $yo -LogonType Interactive -RunLevel Highest) -Settings $o -Force | Out-Null
    Start-ScheduledTask -TaskName $n; Start-Sleep 4; "guardian: $((Get-ScheduledTask $n).State)"; Get-Content $reg -Tail 1; exit 0
}
if (-not ('Quieto' -as [type])) { Add-Type 'using System; using System.Runtime.InteropServices; public static class Quieto { [StructLayout(LayoutKind.Sequential)] struct L { public uint n, t; } [DllImport("user32")] static extern bool GetLastInputInfo(ref L l); [DllImport("kernel32")] static extern uint GetTickCount(); [DllImport("kernel32")] static extern uint WTSGetActiveConsoleSessionId(); public static bool Otra() { return WTSGetActiveConsoleSessionId() != (uint)System.Diagnostics.Process.GetCurrentProcess().SessionId; } public static double Seg() { L l = new L(); l.n = 8; return GetLastInputInfo(ref l) ? unchecked(GetTickCount() - l.t) / 1000.0 : 1e9; } }' }
if (-not (Get-Command Get-Quieto -ErrorAction SilentlyContinue)) { function Get-Quieto { [Quieto]::Seg() } }      # el ensayo trae la suya
function Aparte { [Quieto]::Otra() -or (Test-Path "$H\sin-probar.txt") -or (Test-Path $EnPruebas) -or ((Test-Path $GpuEnMarcha) -and (Get-Item $GpuEnMarcha).LastWriteTime -gt $ini) }      # alguien prueba la pantalla o se enciende la GPU
# Mientras el guardian mira y espera, la persona puede haber vuelto a la imagen del arranque (Ctrl+Alt+F9): se comprueba otra vez antes de tocar el driver y antes de reiniciar
function Rescatada { if ((Aparte) -or "$((Get-PnpDevice -InstanceId $Idd).Status)" -ne 'OK') { Di 'mientras miraba, alguien quito la pantalla nativa o la esta probando: no toco nada' | Out-Host; $true } }
$creada = $false; $mx = New-Object Threading.Mutex($true, "Local\dbm-guardian$(if ($Ensayo) { "-$PID" })", [ref]$creada); if (-not $creada) { Di 'ya hay otro: salgo'; exit 0 }
Di "en marcha: Ext $(Get-VerViva)$(if (Test-Path $marca) { '; ya hubo un reinicio mio: no hare otro' })"; $desde = $null; $harto = $false; $k = 0; $ult = Get-Date; $ini = (Get-CimInstance Win32_OperatingSystem).LastBootUpTime
while (-not $Vueltas -or $k -lt $Vueltas) { $k++; Start-Sleep $Paso
    try {
        $y = Get-Date; if (($y - $ult).TotalSeconds -gt $Paso + 15) { $desde = $null }; $ult = $y      # Windows estuvo suspendido: ese rato no cuenta como negro
        if ((Get-Quieto) -gt 60 -or (Aparte)) { $desde = $null; continue }
        $s = Invoke-Ctl 'status' 10; $mudo = $Rc -eq 'SIN RESPUESTA'; if ($s -match 'State=4\b') { $desde = $null; $harto = $false; continue }; if (-not $mudo -and $s -notmatch '\bHpd=1\b') { $desde = $null; continue }      # apagado o desenchufado: nada que hacer
        if (-not $desde) { $desde = Get-Date; continue }; if ($harto -or ((Get-Date) - $desde).TotalSeconds -lt $Negro) { continue }
        if ("$((Get-PnpDevice -InstanceId $Idd).Status)" -ne 'OK') { Di 'sin estado 4, pero la IDD esta apagada: la imagen es la de reserva, no toco nada'; $harto = $true; continue }
        Di "NEGRO $Negro s con alguien delante: $(($s -split "`n")[0].Trim())"; [void](New-Item -ItemType Directory -Force "$PSScriptRoot\fotos"); [IO.File]::WriteAllText("$PSScriptRoot\fotos\$('{0:HHmmss}' -f (Get-Date))-guardian.txt", "$s`r`n=== events`r`n$(Invoke-Ctl 'events' 10)`r`n=== iomfb info`r`n$(Invoke-Ctl 'iomfb info' 10)`r`n=== iomfb log`r`n$(Invoke-Ctl 'iomfb log' 15)")
        if (Rescatada) { $desde = $null; continue }      # sin rendirse: si solo fue un cambio de sesion y al volver sigue en negro, hay que rescatarla
        $r = if ($mudo) { 'el driver no contesta' } else { Invoke-Ctl 'iomfb boot' 20 }; Di "iomfb boot: rc=$Rc $(($r -split "`n")[-1].Trim())"; $fin = (Get-Date).AddSeconds($Tras); $bien = 0
        while ($bien -lt 2 -and (Get-Date) -lt $fin) { Start-Sleep 2; if ((Invoke-Ctl 'status' 10) -match 'State=4\b' -and (Get-Monitor).Senal) { $bien++ } else { $bien = 0 } }
        if ($bien -ge 2) { Di 'BIEN: ha vuelto la imagen'; $desde = $null; continue }; $s = Invoke-Ctl 'status' 10; if ($s -match 'State=4\b') { Di 'la imagen ha vuelto al final: no reinicio'; $desde = $null; continue }; if ($s -notmatch '\bHpd=1\b' -and $Rc -ne 'SIN RESPUESTA') { Di 'han apagado el monitor: lo dejo'; $desde = $null; continue }
        if (Rescatada) { $desde = $null; continue }
        if (Test-Path $marca) { Di "sigue en negro y ya reinicie una vez ($(Get-Content $marca -First 1)): no hago otro"; $harto = $true; continue }
        [IO.File]::WriteAllText($marca, ('{0:yyyy-MM-dd HH:mm:ss}' -f (Get-Date))); if (-not (Test-Path $marca)) { Di 'no pude dejar la marca: NO reinicio'; $harto = $true; continue }
        if ($Ensayo) { Di 'ENSAYO: aqui Iomfb = 0 y un reinicio'; $harto = $true; continue }
        Set-ItemProperty "$Svc\Parameters" -Name Iomfb -Value 0 -Type DWord; Di "Iomfb = $((Get-Item "$Svc\Parameters").GetValue('Iomfb')); reinicio UNA vez, por el camino de siempre"; Write-VolumeCache C; & "$env:SystemRoot\System32\shutdown.exe" /r /f /t 0; exit 0
    } catch { Di "ERROR: $($_.Exception.Message)" }
}
