Get-PnpDevice -PresentOnly | Where-Object { $_.InstanceId -match 'NTAS|AURA' } | ForEach-Object { "{0} {1} {2}" -f $_.Status, $_.InstanceId, $_.FriendlyName }
"--- NTAS0033:"
Get-PnpDevice | Where-Object { $_.InstanceId -match 'NTAS0033' } | ForEach-Object { "{0} {1}" -f $_.Status, $_.InstanceId }
pnputil /enum-drivers | Select-String -Pattern 'spmi' -Context 1,3 | Out-String
