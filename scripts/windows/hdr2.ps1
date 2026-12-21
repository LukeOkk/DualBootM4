$f="C:\Users\<usuario>\dbm-windows\toolchain\deps\wdk-arm64-26100.6584\package\c\Include\10.0.26100.0\um\d3d10umddi.h"
(Get-Content $f)[1300..1330] -join "`n"
"-----"
(Get-Content $f)[1755..1772] -join "`n"
Get-ChildItem "C:\Users\<usuario>\dbm-windows\toolchain\deps\wdk-arm64-26100.6584\package\c\Include\10.0.26100.0" -Recurse -Filter d3dukmdt.h | % { Select-String -Path $_.FullName -Pattern "CrossAdapter" -Context 12,2 | select -First 1 | % { $_.Context.PreContext -join "`n"; $_.Line } }
