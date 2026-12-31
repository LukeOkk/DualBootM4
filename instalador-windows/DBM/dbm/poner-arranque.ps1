# Deja puesto lo que enciende y vigila la pantalla, la gráfica y el sonido en cada inicio de sesión: tareas, iconos y energía.
# Como administrador. Lo llama instalar-drivers.ps1 y se puede repetir.   -Quita: borra las tareas y los iconos.
# Las tareas son del grupo Administradores, no de una cuenta: valen para cualquier administrador que inicie sesión y se pueden crear antes de que exista la cuenta.
# El rescate (Ctrl+Alt+F9) corre como SYSTEM: tiene que valer también en una cuenta normal.
param([switch]$Quita)
$ErrorActionPreference = 'Stop'; $d = $PSScriptRoot; $sys = "$env:SystemRoot\System32"; $ps = "$sys\WindowsPowerShell\v1.0\powershell.exe"
$mesa = [Environment]::GetFolderPath('CommonDesktopDirectory'); $menu = "$([Environment]::GetFolderPath('CommonPrograms'))\DualBootM4"

# nombre, archivo y opciones, al iniciar sesión, límite en horas (0 = sin límite), prioridad, veces que se vuelve a lanzar si se cae
$tareas = @(
    @('DualBootM4 primera vez', 'hdmi\primera-vez.ps1', $true, 1, 7, 0),
    @('DualBootM4 probar pantalla', 'hdmi\primera-vez.ps1 -Icono', $false, 1, 7, 0),
    @('DualBootM4-Volver', 'hdmi\volver.ps1', $false, 1, 7, 0),
    @('DualBootM4 sonido HDMI', 'hdmi\sonido-inicio.ps1', $true, 1, 7, 0),
    @('DualBootM4 GPU', 'gpu\gpu-inicio.ps1', $true, 1, 7, 0),
    @('DualBootM4 DRR', 'gpu\drr\drr-fijo.ps1 -Corre', $false, 0, 7, 0),
    @('DualBootM4 DRR inicio', 'gpu\drr\drr-fijo.ps1 -Corre -Inicio', $false, 0, 7, 0),
    @('DualBootM4 DRR fuera', 'gpu\drr\drr-fijo.ps1 -Fuera', $false, 0, 7, 0),
    @('dbm-guardian', 'hdmi\drr\guardian.ps1', $true, 0, 5, 3),
    @('dbm-memoria-juegos', 'build\memoria-juegos.exe', $true, 0, 6, 0))
# icono, carpeta, tarea que lanza, tecla
$iconos = @(
    @('PROBAR PANTALLA HDMI', $mesa, 'DualBootM4 probar pantalla', ''),
    @('PONER DRR', $mesa, 'DualBootM4 DRR', ''),
    @('PANTALLA NORMAL', $mesa, 'DualBootM4 DRR fuera', 'CTRL+ALT+P'),
    @('VOLVER A LA IMAGEN DEL ARRANQUE', $menu, 'DualBootM4-Volver', 'CTRL+ALT+F9'))

if ($Quita) {
    foreach ($t in $tareas) { Unregister-ScheduledTask -TaskName $t[0] -Confirm:$false -ErrorAction SilentlyContinue }
    foreach ($i in $iconos) { Remove-Item "$($i[1])\$($i[0]).lnk" -Force -ErrorAction SilentlyContinue }
    'tareas e iconos quitados'; exit 0
}
$quien = New-ScheduledTaskPrincipal -GroupId 'S-1-5-32-544' -RunLevel Highest; $sistema = New-ScheduledTaskPrincipal -UserId 'S-1-5-18' -LogonType ServiceAccount -RunLevel Highest
$srv = New-Object -ComObject Schedule.Service; $srv.Connect(); $carpeta = $srv.GetFolder('\')
foreach ($t in $tareas) {
    $archivo, $opciones = $t[1] -split ' ', 2
    if (-not (Test-Path "$d\$archivo")) { throw "falta $archivo" }
    $x = if ($archivo -like '*.exe') { New-ScheduledTaskAction -Execute "$d\$archivo" } else { New-ScheduledTaskAction -Execute $ps -Argument "-NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File `"$d\$archivo`" $opciones".TrimEnd() }
    $como = @{ AllowStartIfOnBatteries = $true; DontStopIfGoingOnBatteries = $true; MultipleInstances = $(if ($t[0] -eq 'dbm-guardian') { 'Parallel' } else { 'IgnoreNew' }); ExecutionTimeLimit = [TimeSpan]::FromHours($t[3]); Priority = $t[4] }
    # guardián: uno por sesión (él mismo impide dos en la misma y se aparta si la suya no es la que se ve)
    if ($t[5]) { $como.RestartCount = $t[5]; $como.RestartInterval = New-TimeSpan -Minutes 1 }
    $r = @{ TaskName = $t[0]; Action = $x; Principal = $(if ($t[0] -eq 'DualBootM4-Volver') { $sistema } else { $quien }); Settings = (New-ScheduledTaskSettingsSet @como); Force = $true }
    if ($t[2]) { $r.Trigger = New-ScheduledTaskTrigger -AtLogOn }
    Register-ScheduledTask @r | Out-Null
    # las que lanza un icono las puede pedir quien está delante sin que Windows pregunte por permisos; cambiarlas, solo un administrador.
    # La P quita lo heredado: Windows da todo el control a la cuenta que crea la tarea, también a sus programas sin permisos elevados
    $pide = if ($iconos | Where-Object { $_[2] -eq $t[0] }) { '(A;;GRGX;;;IU)' }; $carpeta.GetTask($t[0]).SetSecurityDescriptor("O:BAG:BAD:P(A;;FA;;;BA)(A;;FA;;;SY)$pide", 0)
    "tarea: $($t[0])"
}
New-Item -ItemType Directory -Force $menu | Out-Null; $sh = New-Object -ComObject WScript.Shell
foreach ($i in $iconos) {
    # con conhost --headless no se abre ninguna ventana: schtasks solo se la pide a Windows Terminal, y si este no contesta el icono se queda colgado
    $l = $sh.CreateShortcut("$($i[1])\$($i[0]).lnk"); $l.TargetPath = "$sys\conhost.exe"; $l.Arguments = "--headless $sys\schtasks.exe /run /tn `"$($i[2])`""; $l.WindowStyle = 7; if ($i[3]) { $l.Hotkey = $i[3] }; $l.Save(); "icono: $($i[0]) $($i[3])"
}

# Energía. La pantalla y el Mac no se apagan solos: volver de ese reposo no está resuelto. Sin inicio rápido, para que apagar sea apagar.
& "$sys\powercfg.exe" /change monitor-timeout-ac 0; & "$sys\powercfg.exe" /change standby-timeout-ac 0
# Con la sesión bloqueada Windows usa otro plazo, de un minuto, que esas dos órdenes no cambian
& "$sys\powercfg.exe" /setacvalueindex SCHEME_CURRENT 7516b95f-f776-4464-8c53-06167f40cc99 8ec4b3a5-6868-48c2-be75-4f3044be88a7 0
Set-ItemProperty 'HKLM:\SYSTEM\CurrentControlSet\Control\Session Manager\Power' HiberbootEnabled 0 -Type DWord
# El disco no entra en reposo entre lecturas: quitaba paradas de más de un segundo en los juegos. Para volver: powercfg /restoredefaultschemes
foreach ($a in 'fc95af4d-40e7-4b6d-835a-56d131dbc80e', 'dbc9e238-6de9-49e3-92cd-8c2b4946b472') { & "$sys\powercfg.exe" /setacvalueindex SCHEME_CURRENT 0012ee47-9041-4b5d-9b77-535fba8b1442 $a 0 }
& "$sys\powercfg.exe" /setactive SCHEME_CURRENT
'arranque puesto'; exit 0
