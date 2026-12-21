Add-Type -AssemblyName System.Drawing
$bmp = New-Object System.Drawing.Bitmap 1280, 760
$g = [System.Drawing.Graphics]::FromImage($bmp); $g.CopyFromScreen(640, 350, 0, 0, $bmp.Size)
Remove-Item C:\Users\<usuario>\dbm\shotw.png -EA 0; $bmp.Save('C:\Users\<usuario>\dbm\shotw.png', [System.Drawing.Imaging.ImageFormat]::Png)
