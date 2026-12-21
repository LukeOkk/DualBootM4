$k = 'HKCU:\Software\Microsoft\DirectX\UserGpuPreferences'
if (-not (Test-Path $k)) { New-Item $k -Force | Out-Null }
foreach ($e in 'C:\Program Files (x86)\Steam\steamapps\common\Counter-Strike Global Offensive\game\bin\win64\cs2.exe', 'C:\Users\<usuario>\dbm\dx11-swap-x64.exe') {
  Set-ItemProperty $k -Name $e -Value 'GpuPreference=2;' -Type String
}
Get-ItemProperty $k | Format-List | Out-String -Width 300
