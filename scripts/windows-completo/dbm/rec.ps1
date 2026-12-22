param([string]$Dev = "USB Audio CODEC", [int]$Seconds = 3, [string]$Wav = "C:\Users\<usuario>\dbm\rec.wav")
Add-Type -TypeDefinition @"
using System; using System.Runtime.InteropServices; using System.Threading;
public static class Rec {
  [StructLayout(LayoutKind.Sequential)] public struct WAVEFORMATEX { public ushort wFormatTag, nChannels; public uint nSamplesPerSec, nAvgBytesPerSec; public ushort nBlockAlign, wBitsPerSample, cbSize; }
  [StructLayout(LayoutKind.Sequential)] public struct WAVEHDR { public IntPtr lpData; public uint dwBufferLength, dwBytesRecorded; public IntPtr dwUser; public uint dwFlags, dwLoops; public IntPtr lpNext, reserved; }
  [StructLayout(LayoutKind.Sequential, CharSet=CharSet.Unicode)] public struct WAVEINCAPS { public ushort wMid, wPid; public uint vDriverVersion; [MarshalAs(UnmanagedType.ByValTStr, SizeConst=32)] public string szPname; public uint dwFormats; public ushort wChannels, wReserved1; }
  [DllImport("winmm.dll")] static extern uint waveInGetNumDevs();
  [DllImport("winmm.dll", CharSet=CharSet.Unicode)] static extern uint waveInGetDevCapsW(UIntPtr id, ref WAVEINCAPS c, uint sz);
  [DllImport("winmm.dll")] static extern uint waveInOpen(out IntPtr h, UIntPtr id, ref WAVEFORMATEX f, IntPtr cb, IntPtr inst, uint fl);
  [DllImport("winmm.dll")] static extern uint waveInPrepareHeader(IntPtr h, IntPtr hdr, uint sz);
  [DllImport("winmm.dll")] static extern uint waveInAddBuffer(IntPtr h, IntPtr hdr, uint sz);
  [DllImport("winmm.dll")] static extern uint waveInStart(IntPtr h);
  [DllImport("winmm.dll")] static extern uint waveInReset(IntPtr h);
  [DllImport("winmm.dll")] static extern uint waveInUnprepareHeader(IntPtr h, IntPtr hdr, uint sz);
  [DllImport("winmm.dll")] static extern uint waveInClose(IntPtr h);
  public static string Find(string sub) { for (uint i = 0; i < waveInGetNumDevs(); i++) { var c = new WAVEINCAPS(); waveInGetDevCapsW((UIntPtr)i, ref c, (uint)Marshal.SizeOf(c)); if (c.szPname.Contains(sub)) return i + ":" + c.szPname; } return null; }
  public static short[] Record(uint id, int seconds) {
    var f = new WAVEFORMATEX { wFormatTag = 1, nChannels = 1, nSamplesPerSec = 48000, wBitsPerSample = 16, nBlockAlign = 2, nAvgBytesPerSec = 96000 };
    IntPtr h; uint r = waveInOpen(out h, (UIntPtr)id, ref f, IntPtr.Zero, IntPtr.Zero, 0); if (r != 0) throw new Exception("waveInOpen " + r);
    int bytes = 96000 * seconds; IntPtr buf = Marshal.AllocHGlobal(bytes);
    var hdr = new WAVEHDR { lpData = buf, dwBufferLength = (uint)bytes }; int hs = Marshal.SizeOf(hdr); IntPtr ph = Marshal.AllocHGlobal(hs); Marshal.StructureToPtr(hdr, ph, false);
    waveInPrepareHeader(h, ph, (uint)hs); waveInAddBuffer(h, ph, (uint)hs); waveInStart(h);
    for (int t = 0; t < seconds * 20 + 40; t++) { Thread.Sleep(50); hdr = (WAVEHDR)Marshal.PtrToStructure(ph, typeof(WAVEHDR)); if ((hdr.dwFlags & 1) != 0) break; }
    waveInReset(h); hdr = (WAVEHDR)Marshal.PtrToStructure(ph, typeof(WAVEHDR)); waveInUnprepareHeader(h, ph, (uint)hs); waveInClose(h);
    var s = new short[hdr.dwBytesRecorded / 2]; Marshal.Copy(buf, s, 0, s.Length); Marshal.FreeHGlobal(buf); Marshal.FreeHGlobal(ph); return s;
  }
}
"@
$d = [Rec]::Find($Dev); if (-not $d) { "no encuentro '$Dev'"; exit 2 }
$id = [uint32]($d.Split(":")[0]); $s = [Rec]::Record($id, $Seconds)
$sum = 0.0; $pk = 0; foreach ($v in $s) { $sum += [double]$v * $v; if ([Math]::Abs([int]$v) -gt $pk) { $pk = [Math]::Abs([int]$v) } }
$rms = [Math]::Sqrt($sum / [Math]::Max(1, $s.Length)); $db = if ($rms -gt 0) { 20 * [Math]::Log10($rms / 32768) } else { -999 }
$fs = [IO.File]::Create($Wav); $bw = New-Object IO.BinaryWriter($fs); $n = $s.Length * 2
$bw.Write([Text.Encoding]::ASCII.GetBytes("RIFF")); $bw.Write([int](36 + $n)); $bw.Write([Text.Encoding]::ASCII.GetBytes("WAVEfmt ")); $bw.Write([int]16); $bw.Write([int16]1); $bw.Write([int16]1); $bw.Write([int]48000); $bw.Write([int]96000); $bw.Write([int16]2); $bw.Write([int16]16); $bw.Write([Text.Encoding]::ASCII.GetBytes("data")); $bw.Write([int]$n); foreach ($v in $s) { $bw.Write([int16]$v) }; $bw.Close()
"{0} | muestras {1} | rms {2:N1} dBFS | pico {3}" -f $d, $s.Length, $db, $pk
