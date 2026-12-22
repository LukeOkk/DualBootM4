param([string]$Accion = '')
Set-Location C:\Users\<usuario>\dbm
cmd /c "hdrctl.exe $Accion 2>&1"
