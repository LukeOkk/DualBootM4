# Lanza dx11-espera-x64 en la sesión interactiva con varias combinaciones y muestra el resultado.
param([string[]]$Casos = @('0 1','1 1','0 0','1 0'), [int]$Segs = 6, [string]$Tam = '1280 960')
Set-Location C:\Users\<usuario>\dbm
foreach ($c in $Casos) {
  Remove-Item espera.txt -EA 0
  $a = New-ScheduledTaskAction -Execute 'cmd.exe' -Argument "/c C:\Users\<usuario>\dbm\dx11-espera-x64.exe C:\Users\<usuario>\dbm\espera.txt $Segs $c $Tam" -WorkingDirectory C:\Users\<usuario>\dbm
  $p = New-ScheduledTaskPrincipal -UserId <usuario> -LogonType Interactive -RunLevel Limited
  Register-ScheduledTask -TaskName dbm-swap -Action $a -Principal $p -Force | Out-Null; Start-ScheduledTask -TaskName dbm-swap
  Start-Sleep ($Segs + 5)
  "[intervalo espera = $c] " + ((Get-Content espera.txt -EA 0 | select -Skip 2) -join "`n   ")
}
