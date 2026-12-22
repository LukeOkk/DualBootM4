# Matriz de vk-subida: cada caso es "argumentos|variable=valor" (o sin la segunda parte)
param([string]$Casos, [string]$Exe = 'vk-subida-x64.exe')
Set-Location C:\Users\<usuario>\dbm
foreach ($c in ($Casos -split ";")) { $p = $c -split '\|'; $e = if ($p.Count -gt 1) { $p[1] } else { 'nada' }
  $o = powershell -NoProfile -ExecutionPolicy Bypass -File correr-subida.ps1 -Args_ $p[0] -Env_ $e -Exe $Exe
  ($o | ? { $_ -match '^\[' }) + ' => ' + (($o | ? { $_ -cmatch 'RESULTADO|FALLO' }) -join ' ').Trim()
  $o | ? { $_ -cmatch ': MAL' } | % { $_.Substring(0, [Math]::Min(190, $_.Length)) } }
