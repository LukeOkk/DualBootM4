param([string]$Set = "", [double]$Level = -1, [int]$Unmute = 0)
Add-Type -TypeDefinition @"
using System; using System.Runtime.InteropServices;
[Guid("A95664D2-9614-4F35-A746-DE8DB63617E6"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)] interface IMMDeviceEnumerator { int EnumAudioEndpoints(int dataFlow, int mask, out IMMDeviceCollection c); }
[Guid("0BD7A1BE-7A1A-44DB-8397-CC5392387B5E"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)] interface IMMDeviceCollection { int GetCount(out int n); int Item(int i, out IMMDevice d); }
[Guid("D666063F-1587-4E43-81F1-B948E807363F"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)] interface IMMDevice { int Activate(ref Guid iid, int ctx, IntPtr p, [MarshalAs(UnmanagedType.IUnknown)] out object o); int OpenPropertyStore(int access, out IPropertyStore ps); int GetId([MarshalAs(UnmanagedType.LPWStr)] out string id); }
[Guid("886d8eeb-8cf2-4446-8d02-cdba1dbdcf99"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)] interface IPropertyStore { int GetCount(out int n); int GetAt(int i, out PROPERTYKEY k); int GetValue(ref PROPERTYKEY k, out PROPVARIANT v); }
[StructLayout(LayoutKind.Sequential)] struct PROPERTYKEY { public Guid fmtid; public int pid; }
[StructLayout(LayoutKind.Sequential)] struct PROPVARIANT { public ushort vt, r1, r2, r3; public IntPtr p; public IntPtr p2; }
[Guid("5CDF2C82-841E-4546-9722-0CF74078229A"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)] interface IAudioEndpointVolume { int RegisterControlChangeNotify(IntPtr n); int UnregisterControlChangeNotify(IntPtr n); int GetChannelCount(out int c); int SetMasterVolumeLevel(float l, ref Guid g); int SetMasterVolumeLevelScalar(float l, ref Guid g); int GetMasterVolumeLevel(out float l); int GetMasterVolumeLevelScalar(out float l); int SetChannelVolumeLevel(int c, float l, ref Guid g); int SetChannelVolumeLevelScalar(int c, float l, ref Guid g); int GetChannelVolumeLevel(int c, out float l); int GetChannelVolumeLevelScalar(int c, out float l); int SetMute(bool m, ref Guid g); int GetMute(out bool m); }
[ComImport, Guid("BCDE0395-E52F-467C-8E3D-C4579291692E")] class MMDeviceEnumeratorCo { }
public static class Vol {
  public static string Run(string set, double level, bool unmute) {
    var e = (IMMDeviceEnumerator)(new MMDeviceEnumeratorCo()); IMMDeviceCollection c; e.EnumAudioEndpoints(2, 1, out c); int n; c.GetCount(out n); string s = "";
    var pk = new PROPERTYKEY { fmtid = new Guid("a45c254e-df1c-4efd-8020-67d146a850e0"), pid = 14 }; var iid = typeof(IAudioEndpointVolume).GUID; var g = Guid.Empty;
    for (int i = 0; i < n; i++) { IMMDevice d; c.Item(i, out d); IPropertyStore ps; d.OpenPropertyStore(0, out ps); PROPVARIANT v; ps.GetValue(ref pk, out v); string name = Marshal.PtrToStringUni(v.p);
      object o; d.Activate(ref iid, 23, IntPtr.Zero, out o); var av = (IAudioEndpointVolume)o;
      if (set != "" && name.Contains(set)) { if (level >= 0) av.SetMasterVolumeLevelScalar((float)level, ref g); if (unmute) av.SetMute(false, ref g); }
      float l, db; bool m; av.GetMasterVolumeLevelScalar(out l); av.GetMasterVolumeLevel(out db); av.GetMute(out m); s += string.Format("{0} | vol {1:P0} ({2:N1} dB) | mute {3}\n", name, l, db, m); }
    return s; } }
"@
[Vol]::Run($Set, $Level, [bool]$Unmute)
