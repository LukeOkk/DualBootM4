param([double]$Dbfs = -6, [double]$Seconds = 2, [string]$Out = "C:\Users\<usuario>\dbm\medida-01")
& C:\Users\<usuario>\dbm\speaker-selftest.ps1 -Render "Altavoces (Apple AOP" -Capture "Apple AOP" -Hz 1000 -Dbfs $Dbfs -Seconds $Seconds -OutDir $Out
