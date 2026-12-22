"--- Modern Standby / reposo (506 entra, 507 sale, 42, 107, 187) últimos 2 días"
Get-WinEvent -FilterHashtable @{LogName='System'; ProviderName='Microsoft-Windows-Kernel-Power'; Id=506,507,42,107,187,566; StartTime=(Get-Date).AddDays(-2)} -ErrorAction SilentlyContinue | Sort-Object TimeCreated | Select-Object -Last 30 | ForEach-Object { $m = ($_.Message -split "`n")[0]; "{0:MM-dd HH:mm:ss} {1} {2}" -f $_.TimeCreated, $_.Id, $m.Substring(0, [Math]::Min(90, $m.Length)) }
"--- tiempos (AC) monitor / reposo"
powercfg /q SCHEME_CURRENT SUB_VIDEO VIDEOIDLE | Select-String "Índice de configuración de corriente alterna actual|Current AC"
powercfg /q SCHEME_CURRENT SUB_SLEEP STANDBYIDLE | Select-String "Índice de configuración de corriente alterna actual|Current AC"
