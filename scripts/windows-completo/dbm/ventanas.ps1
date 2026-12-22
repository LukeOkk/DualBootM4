Add-Type @"
using System; using System.Text; using System.Runtime.InteropServices;
public class WN { public delegate bool CB(IntPtr h, IntPtr l);
 [DllImport("user32.dll")] public static extern bool EnumWindows(CB cb, IntPtr l);
 [DllImport("user32.dll")] public static extern uint GetWindowThreadProcessId(IntPtr h, out uint pid);
 [DllImport("user32.dll")] public static extern bool IsWindowVisible(IntPtr h);
 [DllImport("user32.dll")] public static extern bool IsIconic(IntPtr h);
 [DllImport("user32.dll", CharSet=CharSet.Unicode)] public static extern int GetWindowText(IntPtr h, StringBuilder s, int n);
 [DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr h, out RECT r);
 public struct RECT { public int L, T, R, B; }
 public static string Run(uint pid) { var sb = new StringBuilder(); EnumWindows((h, l) => { uint p; GetWindowThreadProcessId(h, out p); if (p == pid) { var t = new StringBuilder(200); GetWindowText(h, t, 200); RECT r; GetWindowRect(h, out r);
   sb.AppendFormat("hwnd={0:x} visible={1} minimizada={2} rect={3},{4} {5}x{6} titulo='{7}'\n", h.ToInt64(), IsWindowVisible(h), IsIconic(h), r.L, r.T, r.R - r.L, r.B - r.T, t); } return true; }, IntPtr.Zero); return sb.ToString(); } }
"@
$p = Get-Process cs2 -EA 0 | select -First 1; if (-not $p) { 'cs2 no esta' } else { [WN]::Run([uint32]$p.Id) }
