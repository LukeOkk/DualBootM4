Get-Process cs2 -EA 0 | Stop-Process -Force; Start-Sleep 5
& C:\Users\<usuario>\dbm\swapvk.ps1
Remove-Item C:\Users\<usuario>\dbm\hkmem.txt -EA 0
