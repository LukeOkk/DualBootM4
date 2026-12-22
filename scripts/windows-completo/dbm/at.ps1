Add-Type -TypeDefinition @"
using System; using System.Runtime.InteropServices;
public static class WM {
  [DllImport("winmm.dll")] public static extern uint waveInGetNumDevs();
  [DllImport("winmm.dll")] public static extern uint waveOutGetNumDevs();
  [StructLayout(LayoutKind.Sequential, CharSet=CharSet.Auto)] public struct WAVEINCAPS { public ushort wMid; public ushort wPid; public uint vDriverVersion; [MarshalAs(UnmanagedType.ByValTStr, SizeConst=32)] public string szPname; public uint dwFormats; public ushort wChannels; public ushort wReserved1; }
  [DllImport("winmm.dll", CharSet=CharSet.Auto)] public static extern uint waveInGetDevCaps(UIntPtr id, ref WAVEINCAPS c, uint sz);
  [DllImport("winmm.dll", CharSet=CharSet.Auto)] public static extern uint waveOutGetDevCaps(UIntPtr id, ref WAVEINCAPS c, uint sz);
}
"@
"Add-Type OK; in=" + [WM]::waveInGetNumDevs() + " out=" + [WM]::waveOutGetNumDevs() + " sesion=" + [Diagnostics.Process]::GetCurrentProcess().SessionId
for ($i=0; $i -lt [WM]::waveInGetNumDevs(); $i++) { $c = New-Object WM+WAVEINCAPS; [void][WM]::waveInGetDevCaps(([UIntPtr][uint32]$i), [ref]$c, [Runtime.InteropServices.Marshal]::SizeOf($c)); "in  $i : $($c.szPname)" }
for ($i=0; $i -lt [WM]::waveOutGetNumDevs(); $i++) { $c = New-Object WM+WAVEINCAPS; [void][WM]::waveOutGetDevCaps(([UIntPtr][uint32]$i), [ref]$c, [Runtime.InteropServices.Marshal]::SizeOf($c)); "out $i : $($c.szPname)" }
