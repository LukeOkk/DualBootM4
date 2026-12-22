Get-Volume | ? DriveLetter | Sort-Object DriveLetter | % { "{0}: {1,-12} {2,-6} libre={3,7:N1} GB de {4,7:N1} GB" -f $_.DriveLetter, $_.FileSystemLabel, $_.FileSystem, ($_.SizeRemaining/1GB), ($_.Size/1GB) }
Get-CimInstance Win32_PageFileUsage | % { "pagefile " + $_.Name + " asignado=" + $_.AllocatedBaseSize + " MB uso actual=" + $_.CurrentUsage + " pico=" + $_.PeakUsage }
"AutomaticManagedPagefile=" + (Get-CimInstance Win32_ComputerSystem).AutomaticManagedPagefile
Get-Disk | % { "disco " + $_.Number + " " + $_.FriendlyName + " bus=" + $_.BusType + " removible=" + $_.IsRemovable + " sistema=" + $_.IsSystem + " boot=" + $_.IsBoot }
