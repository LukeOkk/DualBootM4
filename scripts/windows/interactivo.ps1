$ErrorActionPreference='Stop'
$d="$env:USERPROFILE\dbm"
$f="$d\prueba-directa.txt"
if(Test-Path $f){Move-Item $f "$f.$(Get-Date -Format yyyyMMddHHmmss)"}
$a=New-ScheduledTaskAction -Execute "$env:SystemRoot\System32\cmd.exe" -Argument '/d /c HDMI-Directo.cmd auto' -WorkingDirectory $d
$p=New-ScheduledTaskPrincipal -UserId $env:USERNAME -LogonType Interactive -RunLevel Limited
$n="dbm-HDMI-$PID"
Register-ScheduledTask -TaskName $n -Action $a -Principal $p|Out-Null
try{
 Start-ScheduledTask $n
 for($i=0;$i -lt 40;$i++){
  Start-Sleep 1
  if((Test-Path $f) -and (Select-String -Path $f -Pattern '^Resultado ' -Quiet)){Get-Content $f;exit 0}
 }
 throw 'Sin resultado interactivo'
}finally{Unregister-ScheduledTask $n -Confirm:$false}
