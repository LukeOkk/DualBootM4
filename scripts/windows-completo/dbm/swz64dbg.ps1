Set-Location C:\Users\<usuario>\dbm
Remove-Item vkerr.txt -EA 0
$env:MESA_DEBUG = '1'; $env:HK_DEBUG = 'startup'
cmd /c "vk-swz-x64.exe 2>&1" | Select-String -NotMatch 'MESA\[10\]|MESA\[1\]|MESA\[100\]' | Select-Object -First 10
"--- vkerr"; Get-Content vkerr.txt -EA 0 | Select-Object -First 6
"--- stderr"; Get-Content stderr.txt -EA 0 | Select-Object -Last 6
