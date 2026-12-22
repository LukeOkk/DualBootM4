Get-Process cs2 -EA 0 | % { "cs2 pid=" + $_.Id + " MB=" + [int]($_.PrivateMemorySize64/1MB) + " resp=" + $_.Responding }
Get-ChildItem C:\Users\<usuario>\dbm\*.png | Sort-Object LastWriteTime | Select-Object -Last 1 | % { $_.Name + " " + $_.LastWriteTime.ToString("HH:mm:ss") + " " + $_.Length }
