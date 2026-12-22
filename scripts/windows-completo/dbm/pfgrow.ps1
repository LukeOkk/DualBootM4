Set-Location C:\Users\<usuario>\dbm
$env:PATH = 'C:\msys64\clangarm64\bin;' + $env:PATH
cmd /c "C:\msys64\clangarm64\bin\clang.exe -O2 -w -o pfgrow.exe pfgrow.c -lntdll -ladvapi32 2>&1" | select -Last 5
cmd /c "pfgrow.exe 8192 24576 2>&1"
$o = Get-CimInstance Win32_OperatingSystem
"limite de commit ahora MB=" + [int]($o.TotalVirtualMemorySize/1024) + " usado MB=" + [int](($o.TotalVirtualMemorySize - $o.FreeVirtualMemory)/1024)
Get-CimInstance Win32_PageFileUsage | % { "pagefile " + $_.Name + " asignado=" + $_.AllocatedBaseSize + " MB" }
