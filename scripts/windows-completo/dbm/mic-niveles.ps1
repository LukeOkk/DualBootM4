# DualBootM4 · niveles del micrófono del jack (Apple AOP Audio). Solo calcula pico y RMS cada 100 ms:
# no guarda ni envía audio. Captura WASAPI en modo compartido, sin tocar el volumen.
# Uso: mic-niveles.ps1 [-Segundos 20] [-Id '{0.0.1.00000000}.{guid}']  (sin -Id: el endpoint «Micrófono (Apple AOP Audio)»)
param([int]$Segundos = 20, [string]$Id = "")
$ErrorActionPreference = "Stop"
$src = @"
using System;
using System.Runtime.InteropServices;
using System.Threading;
using System.Text;
[ComImport, Guid("BCDE0395-E52F-467C-8E3D-C4579291692E")] class DbmMMDeviceEnumerator {}
[Guid("A95664D2-9614-4F35-A746-DE8DB63617E6"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
interface IDbmMMDeviceEnumerator {
  int EnumAudioEndpoints(int dataFlow, int stateMask, out IntPtr devices);
  int GetDefaultAudioEndpoint(int dataFlow, int role, out IDbmMMDevice endpoint);
  int GetDevice([MarshalAs(UnmanagedType.LPWStr)] string id, out IDbmMMDevice device);
}
[Guid("D666063F-1587-4E43-81F1-B948E807363F"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
interface IDbmMMDevice {
  int Activate(ref Guid iid, int clsCtx, IntPtr activationParams, [MarshalAs(UnmanagedType.IUnknown)] out object iface);
  int OpenPropertyStore(int access, out IntPtr props);
  int GetId([MarshalAs(UnmanagedType.LPWStr)] out string id);
  int GetState(out int state);
}
[Guid("1CB9AD4C-DBFA-4c32-B178-C2F568A703B2"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
interface IDbmAudioClient {
  int Initialize(int shareMode, uint streamFlags, long bufferDuration, long periodicity, IntPtr format, IntPtr sessionGuid);
  int GetBufferSize(out uint frames);
  int GetStreamLatency(out long latency);
  int GetCurrentPadding(out uint padding);
  int IsFormatSupported(int shareMode, IntPtr format, out IntPtr closest);
  int GetMixFormat(out IntPtr format);
  int GetDevicePeriod(out long def, out long min);
  int Start();
  int Stop();
  int Reset();
  int SetEventHandle(IntPtr h);
  int GetService(ref Guid iid, [MarshalAs(UnmanagedType.IUnknown)] out object service);
}
[Guid("C8ADBD64-E71E-48a0-A4DE-185C395CD317"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
interface IDbmAudioCaptureClient {
  int GetBuffer(out IntPtr data, out uint frames, out uint flags, out ulong devPos, out ulong qpcPos);
  int ReleaseBuffer(uint frames);
  int GetNextPacketSize(out uint frames);
}
public static class DbmMic {
  static void Ck(int hr, string what) { if (hr < 0) throw new Exception(string.Format("{0}: 0x{1:x8}", what, hr)); }
  static string Db(double v) { return v <= 0 ? "-inf" : (20.0 * Math.Log10(v)).ToString("0.0"); }
  public static string Run(string id, int seconds) {
    StringBuilder o = new StringBuilder();
    IDbmMMDeviceEnumerator en = (IDbmMMDeviceEnumerator)(new DbmMMDeviceEnumerator());
    IDbmMMDevice dev; Ck(en.GetDevice(id, out dev), "GetDevice");
    int st; Ck(dev.GetState(out st), "GetState");
    Guid iidClient = new Guid("1CB9AD4C-DBFA-4c32-B178-C2F568A703B2");
    object o1; Ck(dev.Activate(ref iidClient, 23, IntPtr.Zero, out o1), "Activate");
    IDbmAudioClient ac = (IDbmAudioClient)o1;
    IntPtr fmt; Ck(ac.GetMixFormat(out fmt), "GetMixFormat");
    int tag = Marshal.ReadInt16(fmt, 0) & 0xffff, ch = Marshal.ReadInt16(fmt, 2), rate = Marshal.ReadInt32(fmt, 4);
    int bits = Marshal.ReadInt16(fmt, 14), cb = Marshal.ReadInt16(fmt, 16);
    bool isFloat = tag == 3;
    if (tag == 0xFFFE && cb >= 22) {
      byte[] g = new byte[16]; Marshal.Copy(new IntPtr(fmt.ToInt64() + 24), g, 0, 16);
      isFloat = new Guid(g) == new Guid("00000003-0000-0010-8000-00aa00389b71");
    }
    o.AppendFormat("endpoint estado {0}; formato tag 0x{1:x} {2} canales {3} Hz {4} bits {5}\n", st, tag, ch, rate, bits, isFloat ? "float" : "pcm");
    if (!(isFloat && bits == 32) && !(!isFloat && bits == 16)) throw new Exception("formato no soportado por esta herramienta");
    Ck(ac.Initialize(0, 0, 10000000, 0, fmt, IntPtr.Zero), "Initialize");
    Guid iidCap = new Guid("C8ADBD64-E71E-48a0-A4DE-185C395CD317");
    object o2; Ck(ac.GetService(ref iidCap, out o2), "GetService");
    IDbmAudioCaptureClient cap = (IDbmAudioCaptureClient)o2;
    Ck(ac.Start(), "Start");
    int bpf = ch * bits / 8, win = rate / 10;
    double peak = 0, sq = 0, allPeak = 0; long n = 0, total = 0, silentPkts = 0, pkts = 0, glitches = 0; int w = 0;
    DateTime end = DateTime.UtcNow.AddSeconds(seconds);
    try {
      while (DateTime.UtcNow < end) {
        uint next; Ck(cap.GetNextPacketSize(out next), "GetNextPacketSize");
        if (next == 0) { Thread.Sleep(5); continue; }
        IntPtr data; uint frames, flags; ulong dp, qp;
        Ck(cap.GetBuffer(out data, out frames, out flags, out dp, out qp), "GetBuffer");
        pkts++; if ((flags & 2) != 0) silentPkts++; if ((flags & 1) != 0) glitches++;
        int count = (int)frames * ch;
        if ((flags & 2) == 0 && count > 0) {
          if (isFloat) { float[] b = new float[count]; Marshal.Copy(data, b, 0, count);
            for (int i = 0; i < count; i++) { double v = Math.Abs(b[i]); if (v > peak) peak = v; sq += v * v; } }
          else { short[] b = new short[count]; Marshal.Copy(data, b, 0, count);
            for (int i = 0; i < count; i++) { double v = Math.Abs(b[i] / 32768.0); if (v > peak) peak = v; sq += v * v; } }
        }
        n += count; total += frames;
        Ck(cap.ReleaseBuffer(frames), "ReleaseBuffer");
        if (n >= (long)win * ch) {
          w++; if (peak > allPeak) allPeak = peak;
          o.AppendFormat("{0,5:0.0} s  pico {1,6} dBFS  rms {2,6} dBFS\n", w / 10.0, Db(peak), Db(Math.Sqrt(sq / n)));
          peak = 0; sq = 0; n = 0;
        }
      }
    } finally { ac.Stop(); }
    o.AppendFormat("total {0} tramas ({1:0.00} s), paquetes {2}, silenciosos {3}, discontinuidades {4}, pico máximo {5} dBFS\n",
      total, total / (double)rate, pkts, silentPkts, glitches, Db(allPeak));
    Marshal.FreeCoTaskMem(fmt);
    return o.ToString();
  }
}
"@
Add-Type -TypeDefinition $src -Language CSharp
if (-not $Id) {
  $e = @(Get-PnpDevice -Class AudioEndpoint -PresentOnly | Where-Object { $_.FriendlyName -like "*Apple AOP*" -and $_.InstanceId -like "*{0.0.1.*" })
  if ($e.Count -ne 1) { "se esperaba 1 endpoint de captura Apple AOP, hay $($e.Count)"; $e | ForEach-Object { $_.FriendlyName + " " + $_.InstanceId }; exit 2 }
  $Id = $e[0].InstanceId -replace '^SWD\\MMDEVAPI\\', ''
  "endpoint: " + $e[0].FriendlyName + " " + $e[0].Status
}
[DbmMic]::Run($Id, $Segundos)
