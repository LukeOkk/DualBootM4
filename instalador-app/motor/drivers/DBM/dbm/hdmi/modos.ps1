param([string]$Set = '', [switch]$Prueba)      # -Prueba: sin guardarlo, se olvida al apagar la pantalla
Add-Type @"
using System; using System.Runtime.InteropServices;
public class DM {
  [StructLayout(LayoutKind.Sequential, CharSet=CharSet.Unicode)] public struct DEVMODE {
    [MarshalAs(UnmanagedType.ByValTStr, SizeConst=32)] public string dmDeviceName; public short dmSpecVersion, dmDriverVersion, dmSize, dmDriverExtra; public int dmFields;
    public int dmPositionX, dmPositionY, dmDisplayOrientation, dmDisplayFixedOutput; public short dmColor, dmDuplex, dmYResolution, dmTTOption, dmCollate;
    [MarshalAs(UnmanagedType.ByValTStr, SizeConst=32)] public string dmFormName; public short dmLogPixels; public int dmBitsPerPel, dmPelsWidth, dmPelsHeight, dmDisplayFlags, dmDisplayFrequency, a, b, c, d, e, f, g, h; }
  [StructLayout(LayoutKind.Sequential, CharSet=CharSet.Unicode)] public struct DISPLAY_DEVICE { public int cb;
    [MarshalAs(UnmanagedType.ByValTStr, SizeConst=32)] public string DeviceName; [MarshalAs(UnmanagedType.ByValTStr, SizeConst=128)] public string DeviceString; public int StateFlags;
    [MarshalAs(UnmanagedType.ByValTStr, SizeConst=128)] public string DeviceID; [MarshalAs(UnmanagedType.ByValTStr, SizeConst=128)] public string DeviceKey; }
  [DllImport("user32.dll", CharSet=CharSet.Unicode)] public static extern bool EnumDisplayDevices(string d, uint i, ref DISPLAY_DEVICE dd, uint f);
  [DllImport("user32.dll", CharSet=CharSet.Unicode)] public static extern bool EnumDisplaySettings(string d, int i, ref DEVMODE m);
  [DllImport("user32.dll", CharSet=CharSet.Unicode)] public static extern int ChangeDisplaySettingsEx(string d, ref DEVMODE m, IntPtr h, uint f, IntPtr p);
  public static string Run(string set, uint guarda) {
    var sb = new System.Text.StringBuilder();
    for (uint i = 0; i < 8; i++) {
      var dd = new DISPLAY_DEVICE(); dd.cb = Marshal.SizeOf(typeof(DISPLAY_DEVICE));
      if (!EnumDisplayDevices(null, i, ref dd, 0)) break;
      sb.AppendFormat("{0} | {1} | flags=0x{2:x}\n", dd.DeviceName, dd.DeviceString, dd.StateFlags);
      var m = new DEVMODE(); m.dmSize = (short)Marshal.SizeOf(typeof(DEVMODE));
      if (EnumDisplaySettings(dd.DeviceName, -1, ref m)) sb.AppendFormat("   actual: {0}x{1}@{2}\n", m.dmPelsWidth, m.dmPelsHeight, m.dmDisplayFrequency);
      var seen = new System.Collections.Generic.SortedSet<string>();
      for (int j = 0; EnumDisplaySettings(dd.DeviceName, j, ref m); j++) seen.Add(string.Format("{0,5}x{1,4}@{2,3}", m.dmPelsWidth, m.dmPelsHeight, m.dmDisplayFrequency));
      if (seen.Count > 0) sb.AppendFormat("   modos ({0}): {1}\n", seen.Count, string.Join(" ", seen).Replace("  ", " "));
      if (!string.IsNullOrEmpty(set) && (dd.StateFlags & 1) != 0) {
        var p = set.Split('x', '@'); m.dmPelsWidth = int.Parse(p[0]); m.dmPelsHeight = int.Parse(p[1]); m.dmDisplayFrequency = int.Parse(p[2]); m.dmFields = 0x580000;
        sb.AppendFormat("   cambio a {0} -> {1}\n", set, ChangeDisplaySettingsEx(dd.DeviceName, ref m, IntPtr.Zero, guarda, IntPtr.Zero));
      }
    }
    return sb.ToString();
  }
}
"@
[DM]::Run($Set, $(if ($Prueba) { 0 } else { 1 }))
