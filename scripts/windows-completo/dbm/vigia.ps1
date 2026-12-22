param([int]$Segundos = 400)
$t0 = Get-Date; $i = 0
while (((Get-Date) - $t0).TotalSeconds -lt $Segundos) {
  $tag = 'vig' + ($i % 3); $i++
  & powershell -NoProfile -ExecutionPolicy Bypass -File C:\Users\<usuario>\dbm\regdump.ps1 -Tag $tag | Out-Null
  Add-Content C:\Users\<usuario>\dbm\vigia.txt ((Get-Date).ToString('HH:mm:ss') + ' ' + $tag)
  Start-Sleep 4
}
