Add-Type -AssemblyName System.Windows.Forms, System.Drawing
$b = [System.Windows.Forms.SystemInformation]::VirtualScreen
$bmp = New-Object System.Drawing.Bitmap $b.Width, $b.Height
$g = [System.Drawing.Graphics]::FromImage($bmp); $g.CopyFromScreen($b.Left, $b.Top, 0, 0, $bmp.Size)
$s = New-Object System.Drawing.Bitmap $bmp, ([int]($b.Width/2)), ([int]($b.Height/2))
$s.Save('C:\Users\<usuario>\dbm\cap.png', [System.Drawing.Imaging.ImageFormat]::Png)
$c = New-Object System.Drawing.Bitmap 1280, 720; $gc = [System.Drawing.Graphics]::FromImage($c); $gc.CopyFromScreen(640, 360, 0, 0, $c.Size)
$c.Save('C:\Users\<usuario>\dbm\capcs2.png', [System.Drawing.Imaging.ImageFormat]::Png)
"ok " + $b.Width + "x" + $b.Height
