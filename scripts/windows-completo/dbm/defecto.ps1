Add-Type -TypeDefinition @"
using System; using System.Runtime.InteropServices;
[ComImport, Guid("BCDE0395-E52F-467C-8E3D-C4579291692E")] class MMDE {}
[Guid("A95664D2-9614-4F35-A746-DE8DB63617E6"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
interface IMMDE { int NotImpl1(); [PreserveSig] int GetDefaultAudioEndpoint(int flow, int role, out IMMD dev); }
[Guid("D666063F-1587-4E43-81F1-B948E807363F"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
interface IMMD { int NotImpl1(); int OpenPropertyStore(int access, out IPS ps); [PreserveSig] int GetId([MarshalAs(UnmanagedType.LPWStr)] out string id); }
[Guid("886d8eeb-8cf2-4446-8d02-cdba1dbdcf99"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
interface IPS { int GetCount(out int c); int GetAt(int i, out PK k); [PreserveSig] int GetValue(ref PK k, out PV v); }
[StructLayout(LayoutKind.Sequential)] struct PK { public Guid f; public int p; }
[StructLayout(LayoutKind.Explicit)] struct PV { [FieldOffset(0)] public short vt; [FieldOffset(8)] public IntPtr p; }
public static class Def {
  public static string Name(int flow) {
    var e = (IMMDE)new MMDE(); IMMD d; if (e.GetDefaultAudioEndpoint(flow, 1, out d) != 0) return "(ninguno)";
    IPS ps; d.OpenPropertyStore(0, out ps); var k = new PK { f = new Guid("a45c254e-df1c-4efd-8020-67d146a850e0"), p = 14 }; PV v; ps.GetValue(ref k, out v);
    return Marshal.PtrToStringUni(v.p);
  }
}
"@
"salida predeterminada: " + [Def]::Name(0)
"entrada predeterminada: " + [Def]::Name(1)
