$f = 'C:\Users\<usuario>\dbm-windows\mesa-out-g16-d3d\meson-logs\meson-log.txt'
(Get-Content $f -TotalCount 4)[2]
Get-Content $f | Select-String -Pattern 'Run-time dependency|Found pkg-config|cross|Native files|Cross files' | select -First 25 | % Line
