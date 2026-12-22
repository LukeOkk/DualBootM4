# Corre vk-subida en la sesión interactiva (Vulkan x64 no enumera por SSH) con los argumentos dados
param([string]$Args_ = '0 local 8 rgba 6', [string]$Exe = 'vk-subida-x64.exe', [string]$Env_ = '', [int]$Espera = 150)
Set-Location C:\Users\<usuario>\dbm; Get-Process vk-subida-x64, vk-subida -EA 0 | Stop-Process -Force; Start-Sleep 1; Remove-Item subida.txt -EA 0
$set = if ($Env_ -and $Env_ -ne "nada") { "set $Env_&& " } else { '' }
$a = New-ScheduledTaskAction -Execute 'cmd.exe' -Argument "/c $set C:\Users\<usuario>\dbm\$Exe $Args_ > C:\Users\<usuario>\dbm\subida.txt 2>&1" -WorkingDirectory C:\Users\<usuario>\dbm
$p = New-ScheduledTaskPrincipal -UserId <usuario> -LogonType Interactive -RunLevel Limited
$st = New-ScheduledTaskSettingsSet -Priority 4
Register-ScheduledTask -TaskName dbm-subida -Action $a -Principal $p -Settings $st -Force | Out-Null; Start-ScheduledTask -TaskName dbm-subida
for ($i = 0; $i -lt $Espera; $i++) { Start-Sleep 2; if ((Get-ScheduledTask dbm-subida).State -ne 'Running') { break } }
"[$Args_ $Env_]" ; Get-Content subida.txt -EA 0 | ? { $_ -notmatch '^MESA|^tipo \d' } | % { '   ' + $_ }
