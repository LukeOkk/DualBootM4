param([string]$Render = "USB Audio CODEC", [string]$Capture = "USB Audio CODEC", [int]$Hz = 1000, [double]$Dbfs = -20, [int]$Seconds = 2)
. C:\Users\<usuario>\dbm\rec-lib.ps1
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
function Goertzel($s, $f) { return [Play]::Goertzel($s, $f) }
function GoertzelViejo($s, $f) { $w = 2 * [Math]::PI * $f / 48000; $c = 2 * [Math]::Cos($w); $q1 = 0.0; $q2 = 0.0; foreach ($v in $s) { $q0 = $c * $q1 - $q2 + $v; $q2 = $q1; $q1 = $q0 }; [Math]::Sqrt([Math]::Max(0, $q1*$q1 + $q2*$q2 - $c*$q1*$q2)) / $s.Length }
$r = [Play]::Find($Render); $c = [Rec]::Find($Capture)
"salidas: " + [Play]::List()
"buscado render=[$Render] captura=[$Capture] -> $r / $c"
if (-not $r) { "no encuentro render '$Render' (hay: $([Play]::List()))"; exit 2 }; if (-not $c) { "no encuentro captura '$Capture'"; exit 2 }
$cid = [uint32]($c.Split(":")[0]); $rid = [uint32]($r.Split(":")[0])
$fondo = [Rec]::Record($cid, $Seconds)
$pcm = [Play]::Tone($Hz, $Dbfs, $Seconds + 1)
$ph = [IntPtr]::Zero; $h = [Play]::Start($rid, $pcm, [ref]$ph); Start-Sleep -Milliseconds 300
$con = [Rec]::Record($cid, $Seconds); [Play]::Stop($h, $ph)
$gf = Goertzel $fondo $Hz; $gc = Goertzel $con $Hz; $vec = ((Goertzel $con ($Hz * 0.8)) + (Goertzel $con ($Hz * 1.25))) / 2
function Db($x) { if ($x -gt 0) { 20 * [Math]::Log10($x / 32768.0) } else { -160 } }
function Rms($a) { $t = 0.0; foreach ($v in $a) { $t += [double]$v * $v }; if ($a.Length) { [Math]::Sqrt($t / $a.Length) } else { 0 } }
$fl = [Math]::Max((Db $gf), -160); $cl = [Math]::Max((Db $gc), -160); $vl = [Math]::Max((Db $vec), -160)
$snr = $cl - $fl; $vs = $cl - $vl
[pscustomobject]@{ render = $r; capture = $c; hz = $Hz; dbfs = $Dbfs; render_ok = ($h -ne [IntPtr]::Zero); fondo_rms_dbfs = [Math]::Round((Db (Rms $fondo)), 1); con_rms_dbfs = [Math]::Round((Db (Rms $con)), 1); tono_en_captura_dbfs = [Math]::Round($cl, 1); snr_db = [Math]::Round($snr, 1); sobre_vecinos_db = [Math]::Round($vs, 1); detectado = ($snr -ge 10 -and $vs -ge 10 -and $cl -gt -120) } | ConvertTo-Json -Compress
