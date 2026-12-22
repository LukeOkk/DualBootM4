Get-ChildItem C:\Users\<usuario>\dbm-windows\deck\render-20261219-200502\visible-* -Force | % {
  '=== ' + $_.FullName + ' dir=' + $_.PSIsContainer
  if ($_.PSIsContainer) { Get-ChildItem $_.FullName -Recurse -Force | % { $_.FullName + ' ' + $_.Length } }
  else { Get-Content $_.FullName -TotalCount 60 }
}
