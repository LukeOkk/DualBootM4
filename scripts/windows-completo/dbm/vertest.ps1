foreach ($ver in "0.2.13.6","0.2.13.10","0.2.13.11","0.2.13.5","0.2.14.1","1.2.13.9","basura") {
  $vp = $ver -split "\."; $bad = ($vp.Count -ne 4 -or $vp[0] -ne "0" -or $vp[1] -ne "2" -or $vp[2] -ne "13" -or [int]$vp[3] -lt 6)
  "$ver -> " + $(if ($bad) { "rechazada" } else { "aceptada" })
}
