Set-Location C:\Users\<usuario>\dbm
$env:PATH = 'C:\msys64\clangarm64\bin;' + $env:PATH
Remove-Item vk-atlas.exe -EA 0
cmd /c "C:\msys64\clangarm64\bin\clang.exe -O2 -w -o vk-atlas.exe vk-atlas.c 2>&1" | select -Last 8
foreach ($c in @(@('hv','1024 wc 0'), @('hv','1024 wc 40'), @('wb','1024 wc 40'))) {
  $env:ATLAS_IMG = $c[0]
  "--- ATLAS_IMG=$($c[0]) vk-atlas $($c[1])"; cmd /c "vk-atlas.exe $($c[1]) 2>&1" | ? { $_ -notmatch '^MESA\[|^agxw-v6' } | select -Skip 1 -First 14
}
