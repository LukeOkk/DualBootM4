Add-Type -AssemblyName System.Windows.Forms, System.Drawing
Add-Type @"
using System; using System.Runtime.InteropServices;
public class W32 {
  [DllImport("user32.dll")] public static extern bool ShowWindow(IntPtr h, int c);
  [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr h);
  [DllImport("user32.dll")] public static extern bool BringWindowToTop(IntPtr h);
  [DllImport("user32.dll")] public static extern void keybd_event(byte k, byte s, uint f, UIntPtr e);
  [DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr h, out RECT r);
  public struct RECT { public int L, T, R, B; }
}
"@
$p = Get-Process cs2 -EA 0 | ? { $_.MainWindowHandle -ne 0 } | select -First 1
$rect = $null
if ($p) {
  $h = $p.MainWindowHandle
  [W32]::keybd_event(0x12, 0, 0, [UIntPtr]::Zero); [W32]::keybd_event(0x12, 0, 2, [UIntPtr]::Zero)
  [W32]::ShowWindow($h, 9) | Out-Null; [W32]::BringWindowToTop($h) | Out-Null; [W32]::SetForegroundWindow($h) | Out-Null
  Start-Sleep 3
  $r = New-Object W32+RECT; if ([W32]::GetWindowRect($h, [ref]$r)) { $rect = $r }
}
$b = [System.Windows.Forms.SystemInformation]::VirtualScreen
$bmp = New-Object System.Drawing.Bitmap $b.Width, $b.Height
$g = [System.Drawing.Graphics]::FromImage($bmp); $g.CopyFromScreen($b.Left, $b.Top, 0, 0, $bmp.Size)
$s = New-Object System.Drawing.Bitmap $bmp, ([int]($b.Width/2)), ([int]($b.Height/2))
Remove-Item C:\Users\<usuario>\dbm\shot.png, C:\Users\<usuario>\dbm\shotcs2.png -EA 0; $s.Save('C:\Users\<usuario>\dbm\shot.png', [System.Drawing.Imaging.ImageFormat]::Png)
if ($rect -and ($rect.R - $rect.L) -gt 100) {
  $w = $rect.R - $rect.L; $hh = $rect.B - $rect.T
  $c = New-Object System.Drawing.Bitmap $w, $hh
  $gc = [System.Drawing.Graphics]::FromImage($c); $gc.CopyFromScreen($rect.L, $rect.T, 0, 0, $c.Size)
  $c.Save('C:\Users\<usuario>\dbm\shotcs2.png', [System.Drawing.Imaging.ImageFormat]::Png)
}
