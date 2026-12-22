Get-Content C:\Users\<usuario>\dbm\hkmem.txt -EA 0 | Select-Object -First 3
"..."
Get-Content C:\Users\<usuario>\dbm\hkmem.txt -EA 0 -Tail 8
"---"
Get-Content C:\Users\<usuario>\dbm\cs2long.txt | Select-Object -Index 5,20,36
Get-Process cs2 -EA 0 | Stop-Process -Force
