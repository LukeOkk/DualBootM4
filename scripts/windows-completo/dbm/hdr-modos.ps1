# Recorre modos y, en cada uno, enciende y apaga HDR comprobando el modo de color del enlace y el estado del controlador.
param([string[]]$Modos = @('3840x2160@60','1920x1080@120','2560x1440@60','2560x1440@120'))
Set-Location C:\Users\<usuario>\dbm
function Hdr([string]$acc) {
  $a = New-ScheduledTaskAction -Execute 'cmd.exe' -Argument "/c C:\Users\<usuario>\dbm\hdrctl.exe $acc > C:\Users\<usuario>\dbm\hdr-x.txt 2>&1"
  $p = New-ScheduledTaskPrincipal -UserId <usuario> -LogonType Interactive
  Register-ScheduledTask -TaskName dbm-hdr -Action $a -Principal $p -Force | Out-Null; Start-ScheduledTask -TaskName dbm-hdr; Start-Sleep 14
  (Get-Content hdr-x.txt | select -Last 1) -replace '.*(soportado=\d+ activo=\d+).*bits=(\d+).*','$1 bits=$2'
}
function Enlace { $c = (.\dispext_ctl.exe colors); $h = $c | select -First 1; $m = ($c | sls '\*' | % { $_.Line.Trim() }); (($h -replace 'ColorInfo: ','') -replace ' Count=\d+','') + ' | ' + $m + ' | ' + ((.\dispext_ctl.exe status | select -First 1) -replace '.*State=(\d+ \([A-Z_]+\)).*','$1') }
foreach ($m in $Modos) {
  $r = (powershell -NoProfile -ExecutionPolicy Bypass -File runmodos.ps1 -Set $m | sls 'cambio' | % Line); Start-Sleep 4
  "== $m ($r)"
  '   HDR on : ' + (Hdr 'on');  '            ' + (Enlace)
  '   HDR off: ' + (Hdr 'off'); '            ' + (Enlace)
}
