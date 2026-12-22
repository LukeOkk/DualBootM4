Set-Location C:\Users\<usuario>\dbm
$b = 'C:\Users\<usuario>\dbm-windows\toolchain\llvm-mingw-20261117-ucrt-aarch64\bin'
# (compilado)
$cd = Join-Path $env:LOCALAPPDATA 'mesa_shader_cache'
foreach ($i in 1,2) { $t = Measure-Command { $o = cmd /c "vk-tex-x64.exe 2>&1" }; "run $i " + [int]$t.TotalMilliseconds + " ms: " + (($o | Select-String 'RESULTADO').Line) }
Get-ChildItem $cd -Recurse -File -EA 0 | Measure-Object Length -Sum | % { "cache: " + $_.Count + " archivos " + $_.Sum + " bytes" }
