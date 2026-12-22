# Lista las pantallas que forman el escritorio de la sesión interactiva (lanzar con runps.ps1).
Add-Type -AssemblyName System.Windows.Forms
[System.Windows.Forms.Screen]::AllScreens | % { $_.DeviceName + ' ' + $_.Bounds.X + ',' + $_.Bounds.Y + ' ' + $_.Bounds.Width + 'x' + $_.Bounds.Height + ' primaria=' + $_.Primary }
