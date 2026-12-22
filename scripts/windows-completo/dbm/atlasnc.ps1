Set-Location C:\Users\<usuario>\dbm
"--- arm64 1024, ASAHI_MESA_DEBUG=nocompress"
$env:ASAHI_MESA_DEBUG = 'nocompress'
cmd /c "vk-atlas.exe 1024 2>&1" | ? { $_ -notmatch '^MESA\[|^agxw-v6' }
