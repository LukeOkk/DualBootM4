#requires -Version 5.1
# SPDX-License-Identifier: MIT
# WASAPI compartido. Se ejecuta en la sesion SSH sin UI ni cambio de dispositivo predeterminado.
[CmdletBinding()]
param(
    [ValidateNotNullOrEmpty()][string]$Render = 'Altavoz interno',
    [ValidateNotNullOrEmpty()][string]$Capture = 'USB Audio CODEC',
    [ValidateRange(20.0, 20000.0)][double]$Hz = 1000,
    [ValidateRange(-80.0, 0.0)][double]$Dbfs = -20,
    [ValidateRange(0.5, 60.0)][double]$Seconds = 2,
    [string]$OutDir = (Join-Path (Get-Location) ('speaker-' + (Get-Date -Format 'yyyyMMdd-HHmmss-fff')))
)
$ErrorActionPreference = 'Stop'
if ([string]::IsNullOrWhiteSpace($Render) -or [string]::IsNullOrWhiteSpace($Capture)) {
    throw 'Indique nombres de render y captura no vacios.'
}
if (-not ('J773g.AudioTest' -as [type])) {
    Add-Type -Language CSharp -TypeDefinition @'
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Runtime.InteropServices;
using System.Text;
using System.Threading;

namespace J773g {
    [ComImport, Guid("BCDE0395-E52F-467C-8E3D-C4579291692E")]
    class EnumeratorClass {}

    // IUnknown slots in native order. Preserve HRESULTs, including buffer-empty success.
    [ComImport, Guid("A95664D2-9614-4F35-A746-DE8DB63617E6"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    interface Enumerator {
        [PreserveSig] int EnumAudioEndpoints(int flow, uint state, out Devices result);
    }
    [ComImport, Guid("0BD7A1BE-7A1A-44DB-8397-CC5392387B5E"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    interface Devices {
        [PreserveSig] int GetCount(out uint count);
        [PreserveSig] int Item(uint index, out Device device);
    }
    [ComImport, Guid("D666063F-1587-4E43-81F1-B948E807363F"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    interface Device {
        [PreserveSig] int Activate(ref Guid iid, uint ctx, IntPtr args, [MarshalAs(UnmanagedType.IUnknown)] out object client);
        [PreserveSig] int OpenPropertyStore(uint access, out Properties store);
    }
    [StructLayout(LayoutKind.Sequential)]
    struct PropertyKey { public Guid fmt; public uint pid; }
    [StructLayout(LayoutKind.Explicit, Size=24)]
    struct Variant {
        [FieldOffset(0)] public ushort type;
        [FieldOffset(8)] public IntPtr text;
    }
    [ComImport, Guid("886D8EEB-8CF2-4446-8D02-CDBA1DBDCF99"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    interface Properties {
        [PreserveSig] int GetCount(out uint n);
        [PreserveSig] int GetAt(uint index, out PropertyKey key);
        [PreserveSig] int GetValue(ref PropertyKey key, out Variant value);
    }
    [StructLayout(LayoutKind.Sequential, Pack=2)]
    struct WaveFormat {
        public ushort tag, channels;
        public uint rate, bytesPerSec;
        public ushort align, bits, extra;
    }
    [ComImport, Guid("1CB9AD4C-DBFA-4C32-B178-C2F568A703B2"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    interface AudioClient {
        [PreserveSig] int Initialize(int mode, uint flags, long duration, long period, ref WaveFormat format, IntPtr session);
        [PreserveSig] int GetBufferSize(out uint frames);
        [PreserveSig] int GetStreamLatency(out long hns);
        [PreserveSig] int GetCurrentPadding(out uint frames);
        [PreserveSig] int IsFormatSupported(int mode, IntPtr fmt, IntPtr closest);
        [PreserveSig] int GetMixFormat(out IntPtr fmt);
        [PreserveSig] int GetDevicePeriod(out long normal, out long min);
        [PreserveSig] int Start();
        [PreserveSig] int Stop();
        [PreserveSig] int Reset();
        [PreserveSig] int SetEventHandle(IntPtr handle);
        [PreserveSig] int GetService(ref Guid iid, [MarshalAs(UnmanagedType.IUnknown)] out object service);
    }
    [ComImport, Guid("F294ACFC-3146-4483-A7BF-ADDCA7C260E2"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    interface RenderClient {
        [PreserveSig] int GetBuffer(uint frames, out IntPtr data);
        [PreserveSig] int ReleaseBuffer(uint frames, uint flags);
    }
    [ComImport, Guid("C8ADBD64-E71E-48A0-A4DE-185C395CD317"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    interface CaptureClient {
        [PreserveSig] int GetBuffer(out IntPtr data, out uint frames, out uint flags, out ulong pos, out ulong qpc);
        [PreserveSig] int ReleaseBuffer(uint frames);
        [PreserveSig] int GetNextPacketSize(out uint frames);
    }

    public sealed class Levels {
        public double fondo_dbfs, tono_dbfs, vecinos_fondo_dbfs, vecinos_tono_dbfs, sobre_vecinos_db;
        public double hz, dbfs_solicitado, segundos, vecino_inferior_hz, vecino_superior_hz;
        public int canales_captura, discontinuidades;
    }
    public sealed class Result {
        public string render, capture;
        public double snr_db;
        public bool detectado;
        public Levels niveles = new Levels();
    }
    public static class AudioTest {
        const int Rate = 48000;
        const int Window = Rate / 5;
        [DllImport("ole32.dll")] static extern int PropVariantClear(ref Variant pv);
        static void Check(int hr, string operation) {
            if (hr < 0) throw new COMException(operation + " (HRESULT 0x" + hr.ToString("X8") + ")", hr);
        }
        static void Release(object obj) {
            if (obj != null && Marshal.IsComObject(obj)) Marshal.ReleaseComObject(obj);
        }
        static string Name(Device d) {
            Properties store = null;
            Variant pv = new Variant();
            PropertyKey key = new PropertyKey { fmt = new Guid("A45C254E-DF1C-4EFD-8020-67D146A850E0"), pid = 14 };
            try {
                Check(d.OpenPropertyStore(0, out store), "OpenPropertyStore");
                Check(store.GetValue(ref key, out pv), "PKEY_Device_FriendlyName");
                return pv.type == 31 ? Marshal.PtrToStringUni(pv.text) : "";
            } finally { PropVariantClear(ref pv); Release(store); }
        }
        static AudioClient Open(Enumerator e, int flow, string search, out string selected, out int channels) {
            Devices list = null;
            Device device = null;
            AudioClient client = null;
            selected = "";
            List<string> names = new List<string>();
            try {
                uint count;
                Check(e.EnumAudioEndpoints(flow, 1, out list), "EnumAudioEndpoints");
                Check(list.GetCount(out count), "GetCount");
                int found = -1;
                for (uint i=0; i<count; i++) {
                    Device d = null;
                    try {
                        Check(list.Item(i, out d), "Item");
                        string name = Name(d);
                        names.Add(name);
                        if (name.IndexOf(search, StringComparison.OrdinalIgnoreCase) >= 0) {
                            if (found >= 0)
                                throw new InvalidOperationException("Nombre ambiguo: " + selected + " / " + name);
                            found = (int)i;
                            selected = name;
                        }
                    } finally { Release(d); }
                }
                if (found < 0) throw new InvalidOperationException("No se encuentra " + search +
                    ". Activos: " + String.Join(" | ", names.ToArray()));
                Check(list.Item((uint)found, out device), "Item");
                Guid iid = typeof(AudioClient).GUID;
                object instance;
                Check(device.Activate(ref iid, 23, IntPtr.Zero, out instance), "Activate " + selected);
                client = (AudioClient)instance;
                channels = 2;
                if (flow == 1) {
                    IntPtr mix;
                    Check(client.GetMixFormat(out mix), "GetMixFormat");
                    try { if (Marshal.ReadInt16(mix, 2) == 1) channels = 1; }
                    finally { Marshal.FreeCoTaskMem(mix); }
                }
                WaveFormat f = new WaveFormat { tag=1, channels=(ushort)channels, rate=Rate,
                    bytesPerSec=(uint)(Rate*2*channels), align=(ushort)(2*channels), bits=16, extra=0 };
                // Shared PCM16, AUTOCONVERTPCM | SRC_DEFAULT_QUALITY | NOPERSIST. 200 ms buffer.
                Check(client.Initialize(0, 0x88080000u, 2000000, 0, ref f, IntPtr.Zero), "Initialize " + selected);
                return client;
            } catch { Release(client); throw; }
            finally { Release(device); Release(list); }
        }
        static object Service(AudioClient c, Type t) {
            Guid iid = t.GUID;
            object result;
            Check(c.GetService(ref iid, out result), "GetService " + t.Name);
            return result;
        }
        static short[] Tone(int frames, double hz, double db) {
            short[] data = new short[2*frames];
            double amplitude = 32767.0 * Math.Pow(10, db/20.0);
            for (int i=0; i<frames; i++) {
                double gain = Math.Min(1.0, Math.Min(i,frames-1-i)/(0.020*Rate));
                short sample = (short)Math.Round(amplitude*gain*Math.Sin(2*Math.PI*hz*i/Rate));
                data[2*i] = data[2*i+1] = sample;
            }
            return data;
        }
        static bool Feed(AudioClient audio, RenderClient render, uint capacity, short[] tone, ref int sent) {
            uint pending;
            Check(audio.GetCurrentPadding(out pending), "GetCurrentPadding");
            if (sent == tone.Length) return pending == 0;
            int n = Math.Min((tone.Length-sent)/2, (int)(capacity-pending));
            if (n > 0) {
                IntPtr p;
                Check(render.GetBuffer((uint)n, out p), "Render.GetBuffer");
                try { Marshal.Copy(tone, sent, p, n*2); }
                finally { Check(render.ReleaseBuffer((uint)n, 0), "Render.ReleaseBuffer"); }
                sent += n*2;
            }
            return false;
        }
        static void Read(CaptureClient input, short[] dst, int channels, ref int used, ref int gaps) {
            uint n;
            while (used < dst.Length) {
                Check(input.GetNextPacketSize(out n), "GetNextPacketSize");
                if (n == 0) break;
                IntPtr p;
                uint flags;
                ulong pos, qpc;
                Check(input.GetBuffer(out p, out n, out flags, out pos, out qpc), "Capture.GetBuffer");
                if (n == 0) break;
                try {
                    int take = Math.Min(dst.Length-used, checked((int)n*channels));
                    if ((flags & 1) != 0 && used != 0) gaps++;
                    if ((flags & 2) == 0) Marshal.Copy(p, dst, used, take);
                    // SILENT packets leave zeros even if p is null.
                    used += take;
                } finally { Check(input.ReleaseBuffer(n), "Capture.ReleaseBuffer"); }
            }
        }
        static void Wav(string path, int channels, short[] pcm) {
            using (BinaryWriter w = new BinaryWriter(File.Create(path))) {
                w.Write(Encoding.ASCII.GetBytes("RIFF")); w.Write(36+2*pcm.Length);
                w.Write(Encoding.ASCII.GetBytes("WAVEfmt ")); w.Write(16);
                w.Write((short)1); w.Write((short)channels); w.Write(Rate); w.Write(Rate*channels*2);
                w.Write((short)(2*channels)); w.Write((short)16);
                w.Write(Encoding.ASCII.GetBytes("data")); w.Write(2*pcm.Length);
                foreach (short x in pcm) w.Write(x);
            }
        }

        // 200 ms Hann windows, 50% overlap. Average powers, never signed channel sums.
        // Normalization gives 0 dBFS for a peak full-scale sine. Bin spacing is 5 Hz.
        static double Power(short[] pcm, int channels, int first, int end, double hz) {
            double coeff = 2*Math.Cos(2*Math.PI*hz/Rate);
            double[] window = new double[Window];
            double sum = 0, total = 0;
            int count = 0;
            for (int i=0; i<Window; i++) {
                window[i] = 0.5 - 0.5*Math.Cos(2*Math.PI*i/Window);
                sum += window[i];
            }
            for (int start=first; start+Window<=end; start+=Window/2) {
                for (int ch=0; ch<channels; ch++) {
                    double a=0, b=0;
                    for (int i=0; i<Window; i++) {
                        double v = pcm[(start+i)*channels+ch] * window[i] / 32768.0 + coeff*a - b;
                        b=a; a=v;
                    }
                    total += Math.Max(0, a*a+b*b-coeff*a*b);
                    count++;
                }
            }
            if (count == 0) throw new InvalidOperationException("Grabacion demasiado corta");
            return 4*total/(count*sum*sum);
        }
        static double Db(double power) { return 10*Math.Log10(Math.Max(1e-16, power)); }
        static double Neighbors(short[] pcm, int ch, int first, int end, double hz) {
            return Db((Power(pcm,ch,first,end,hz-15) + Power(pcm,ch,first,end,hz+15))/2);
        }
        public static void Analyze(Result r, short[] background, short[] recorded, int ch, double hz, int frames) {
            // Skip startup, the driver queue and the final ramp. Compare the same frequency.
            int first = Rate/10, end = frames-Rate/50;
            Levels l = r.niveles;
            l.canales_captura = ch;
            l.hz = hz;
            l.vecino_inferior_hz = hz-15;
            l.vecino_superior_hz = hz+15;
            l.fondo_dbfs = Db(Power(background, ch, 0, background.Length/ch, hz));
            l.tono_dbfs = Db(Power(recorded, ch, first, end, hz));
            l.vecinos_fondo_dbfs = Neighbors(background, ch, 0, background.Length/ch, hz);
            l.vecinos_tono_dbfs = Neighbors(recorded, ch, first, end, hz);
            l.sobre_vecinos_db = l.tono_dbfs-l.vecinos_tono_dbfs;
            r.snr_db = l.tono_dbfs-l.fondo_dbfs;
            r.detectado = r.snr_db >= 10.0;
        }
        public static Result Run(string render, string capture, double hz, double db, double seconds, string dir) {
            Result r = new Result();
            int frames = (int)Math.Round(Rate*seconds);
            short[] tone = Tone(frames, hz, db);
            short[] background, recorded;
            int channels, outChannels, used=0, sent=0, gaps=0;
            Enumerator e = (Enumerator)new EnumeratorClass();
            AudioClient rx=null, tx=null;
            CaptureClient input=null;
            RenderClient output=null;
            bool rxStarted=false, txStarted=false;
            try {
                rx = Open(e, 1, capture, out r.capture, out channels);
                tx = Open(e, 0, render, out r.render, out outChannels);
                input = (CaptureClient)Service(rx, typeof(CaptureClient));
                output = (RenderClient)Service(tx, typeof(RenderClient));
                uint capacity;
                Check(tx.GetBufferSize(out capacity), "GetBufferSize");
                background = new short[2*Rate*channels];
                recorded = new short[(frames+Rate/4)*channels]; // include the acoustic tail
                Stopwatch clock = Stopwatch.StartNew();
                Check(rx.Start(), "Capture.Start");
                rxStarted=true;
                while (used < background.Length) {
                    Read(input, background, channels, ref used, ref gaps);
                    if (clock.ElapsedMilliseconds > 8000) throw new TimeoutException("Sin captura de fondo");
                    if (used < background.Length) Thread.Sleep(4);
                }
                used = 0;
                Feed(tx, output, capacity, tone, ref sent);
                clock.Restart();
                Check(tx.Start(), "Render.Start");
                txStarted=true;
                bool drained = false;
                while (used < recorded.Length || !drained) {
                    Read(input, recorded, channels, ref used, ref gaps);
                    if (!drained) drained = Feed(tx, output, capacity, tone, ref sent);
                    if (clock.Elapsed.TotalSeconds > seconds+6) throw new TimeoutException("Audio detenido");
                    Thread.Sleep(4);
                }
            } finally {
                if (txStarted) tx.Stop();
                if (rxStarted) rx.Stop();
                Release(output); Release(input); Release(tx); Release(rx); Release(e);
            }
            Wav(Path.Combine(dir,"fondo.wav"), channels, background);
            Wav(Path.Combine(dir,"tono.wav"), channels, recorded);
            r.niveles.discontinuidades = gaps;
            r.niveles.dbfs_solicitado = db;
            r.niveles.segundos = seconds;
            Analyze(r, background, recorded, channels, hz, frames);
            return r;
        }
    }
}
'@
}
$folder = [IO.Path]::GetFullPath($ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($OutDir))
[void][IO.Directory]::CreateDirectory($folder)
$result = [J773g.AudioTest]::Run($Render, $Capture, $Hz, $Dbfs, $Seconds, $folder)
$json = $result | ConvertTo-Json -Depth 4
[IO.File]::WriteAllText((Join-Path $folder 'resultado.json'), $json, [Text.UTF8Encoding]::new($false))
Write-Verbose "Archivos en $folder"
$json
