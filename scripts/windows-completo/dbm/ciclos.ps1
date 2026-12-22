param([string]$Render = "Altavoces+Apple", [int]$Ciclos = 100, [int]$Ms = 120)
Add-Type -TypeDefinition @"
using System; using System.Runtime.InteropServices; using System.Threading;
public static class Play {
  [StructLayout(LayoutKind.Sequential)] public struct WAVEFORMATEX { public ushort wFormatTag, nChannels; public uint nSamplesPerSec, nAvgBytesPerSec; public ushort nBlockAlign, wBitsPerSample, cbSize; }
  [StructLayout(LayoutKind.Sequential)] public struct WAVEHDR { public IntPtr lpData; public uint dwBufferLength, dwBytesRecorded; public IntPtr dwUser; public uint dwFlags, dwLoops; public IntPtr lpNext, reserved; }
  [StructLayout(LayoutKind.Sequential, CharSet=CharSet.Unicode)] public struct WAVEOUTCAPS { public ushort wMid, wPid; public uint vDriverVersion; [MarshalAs(UnmanagedType.ByValTStr, SizeConst=32)] public string szPname; public uint dwFormats; public ushort wChannels, wReserved1; public uint dwSupport; }
  [DllImport("winmm.dll")] static extern uint waveOutGetNumDevs();
  [DllImport("winmm.dll", CharSet=CharSet.Unicode)] static extern uint waveOutGetDevCapsW(UIntPtr id, ref WAVEOUTCAPS c, uint sz);
  [DllImport("winmm.dll")] static extern uint waveOutOpen(out IntPtr h, UIntPtr id, ref WAVEFORMATEX f, IntPtr cb, IntPtr inst, uint fl);
  [DllImport("winmm.dll")] static extern uint waveOutPrepareHeader(IntPtr h, IntPtr hdr, uint sz);
  [DllImport("winmm.dll")] static extern uint waveOutWrite(IntPtr h, IntPtr hdr, uint sz);
  [DllImport("winmm.dll")] static extern uint waveOutReset(IntPtr h);
  [DllImport("winmm.dll")] static extern uint waveOutUnprepareHeader(IntPtr h, IntPtr hdr, uint sz);
  [DllImport("winmm.dll")] static extern uint waveOutClose(IntPtr h);
  public static string Find(string sub) { for (uint i = 0; i < waveOutGetNumDevs(); i++) { var c = new WAVEOUTCAPS(); waveOutGetDevCapsW((UIntPtr)i, ref c, (uint)Marshal.SizeOf(c)); if (c.szPname != null && System.Array.TrueForAll(sub.Split((char)43), p => c.szPname.Contains(p))) return i + ":" + c.szPname; } return null; }
  public static string List() { var s = ""; for (uint i = 0; i < waveOutGetNumDevs(); i++) { var c = new WAVEOUTCAPS(); waveOutGetDevCapsW((UIntPtr)i, ref c, (uint)Marshal.SizeOf(c)); s += i + ":" + c.szPname + "; "; } return s; }
  public static IntPtr Start(uint id, short[] pcm, out IntPtr ph) {
    var f = new WAVEFORMATEX { wFormatTag = 1, nChannels = 1, nSamplesPerSec = 48000, wBitsPerSample = 16, nBlockAlign = 2, nAvgBytesPerSec = 96000 };
    IntPtr h; uint r = waveOutOpen(out h, (UIntPtr)id, ref f, IntPtr.Zero, IntPtr.Zero, 0); if (r != 0) throw new Exception("waveOutOpen " + r);
    IntPtr buf = Marshal.AllocHGlobal(pcm.Length * 2); Marshal.Copy(pcm, 0, buf, pcm.Length);
    var hdr = new WAVEHDR { lpData = buf, dwBufferLength = (uint)(pcm.Length * 2) }; int hs = Marshal.SizeOf(hdr); ph = Marshal.AllocHGlobal(hs); Marshal.StructureToPtr(hdr, ph, false);
    waveOutPrepareHeader(h, ph, (uint)hs); waveOutWrite(h, ph, (uint)hs); return h;
  }
  public static short[] Tone(int hz, double dbfs, int seconds) { int n = 48000 * seconds; var p = new short[n]; double a = 32767 * Math.Pow(10, dbfs / 20); for (int i = 0; i < n; i++) { double g = Math.Min(1.0, Math.Min(i, n - i) / 960.0); p[i] = (short)(a * g * Math.Sin(2 * Math.PI * hz * i / 48000.0)); } return p; }
  public static double Goertzel(short[] s, double f) { double w = 2 * Math.PI * f / 48000, c = 2 * Math.Cos(w), q1 = 0, q2 = 0; foreach (short v in s) { double q0 = c * q1 - q2 + v; q2 = q1; q1 = q0; } return Math.Sqrt(Math.Max(0, q1 * q1 + q2 * q2 - c * q1 * q2)) / s.Length; }
  public static void Stop(IntPtr h, IntPtr ph) { waveOutReset(h); waveOutUnprepareHeader(h, ph, (uint)Marshal.SizeOf(typeof(WAVEHDR))); waveOutClose(h); }
}
"@
function Mem { $m = Get-CimInstance Win32_PerfRawData_PerfOS_Memory; [pscustomobject]@{ Pte = [int64]$m.FreeSystemPageTableEntries; Np = [int64]$m.PoolNonpagedBytes; Pg = [int64]$m.PoolPagedBytes } }
$r = [Play]::Find($Render)
if (-not $r) { "no encuentro '$Render' (hay: $([Play]::List()))"; exit 2 }
$rid = [uint32]($r.Split(":")[0])
$a = New-Object 'int16[]' ([int](48 * $Ms))
Start-Sleep -Seconds 3
$m0 = Mem; $t = Get-Date; $ok = 0
for ($i = 0; $i -lt $Ciclos; $i++) {
  $ph = [IntPtr]::Zero; $h = [Play]::Start($rid, $a, [ref]$ph)
  if ($h -ne [IntPtr]::Zero) { $ok++ }
  Start-Sleep -Milliseconds ($Ms + 60)
  [Play]::Stop($h, $ph)
  Start-Sleep -Milliseconds 40
}
$dt = ((Get-Date) - $t).TotalSeconds
Start-Sleep -Seconds 12
$m1 = Mem
"ciclos $Ciclos ok $ok en $([math]::Round($dt,1)) s | PTE libres $($m0.Pte) -> $($m1.Pte) delta $($m1.Pte - $m0.Pte) | pool no paginado $($m0.Np) -> $($m1.Np) delta $($m1.Np - $m0.Np) | paginado delta $($m1.Pg - $m0.Pg)"
