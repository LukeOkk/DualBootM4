Set-Location C:\Users\<usuario>\dbm
$env:PATH = 'C:\msys64\clangarm64\bin;' + $env:PATH
Remove-Item vk-atlas.exe -EA 0
cmd /c "C:\msys64\clangarm64\bin\clang.exe -O2 -w -o vk-atlas.exe vk-atlas.c 2>&1" | select -Last 8
foreach ($a in @('1024 cached 40 antes', '1024 cached 40', '1024 wc 40 antes')) {
  "--- vk-atlas $a"; cmd /c "vk-atlas.exe $a 2>&1" | ? { $_ -notmatch '^MESA\[|^agxw-v6' } | select -Skip 1 -First 13
}
