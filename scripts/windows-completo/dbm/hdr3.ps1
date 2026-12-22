$f="C:\Users\<usuario>\dbm-windows\toolchain\deps\wdk-arm64-26100.6584\package\c\Include\10.0.26100.0\um\d3d10umddi.h"
Select-String -Path $f -Pattern "CrossAdapter" -Context 14,3 | % { "=== " + $_.LineNumber; $_.Context.PreContext -join "`n"; ">> " + $_.Line; $_.Context.PostContext -join "`n" }
