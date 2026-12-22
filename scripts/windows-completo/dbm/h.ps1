Get-ChildItem C:\Users\<usuario>\dbm-windows\build\AppleAopAudio-20261216-225401 | ForEach-Object { (Get-FileHash $_.FullName).Hash.Substring(0,8) + " " + $_.Name }
