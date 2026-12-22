$k = 'HKLM:\SYSTEM\CurrentControlSet\Control\Session Manager\Memory Management'
$antes = (Get-ItemProperty $k).PagingFiles
"antes: " + ($antes -join ' | ')
Set-ItemProperty $k -Name PagingFiles -Type MultiString -Value @('C:\pagefile.sys 8192 24576')
"ahora: " + ((Get-ItemProperty $k).PagingFiles -join ' | ') + "  (efectivo tras reiniciar)"
