Get-Process cs2 -EA 0 | Stop-Process -Force
foreach ($t in "dbm-cs2","dbm-shot","dbm-shotw") { Unregister-ScheduledTask -TaskName $t -Confirm:$false -EA 0 }
"ok"
