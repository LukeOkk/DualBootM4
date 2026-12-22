Get-PnpDevice -PresentOnly | Where-Object { $_.InstanceId -match 'VID_31E3' } | ForEach-Object { "{0} {1} {2}" -f $_.Status, $_.InstanceId, $_.FriendlyName }
"--- xhci"
Get-PnpDevice -PresentOnly -Class USB | Where-Object { $_.FriendlyName -match 'xHCI|eXtensible|Host' } | ForEach-Object { "{0} {1}" -f $_.Status, $_.FriendlyName }
"--- audio"
Get-Content C:\ProgramData\DualBootM4\audio-arranque.log -Tail 3
