# Estado de los puertos de cada root hub xHCI (solo lectura, IOCTL de usbhub).
# Uso: powershell -NoProfile -ExecutionPolicy Bypass -File usb-puertos.ps1
$src = @'
using System;
using System.Runtime.InteropServices;
using System.Text;
using Microsoft.Win32.SafeHandles;
public static class UsbProbe2 {
  [DllImport("kernel32.dll", SetLastError=true, CharSet=CharSet.Unicode)]
  static extern SafeFileHandle CreateFile(string n, uint acc, uint share, IntPtr sa, uint disp, uint flags, IntPtr t);
  [DllImport("kernel32.dll", SetLastError=true)]
  static extern bool DeviceIoControl(SafeFileHandle h, uint code, byte[] inb, int inl, byte[] outb, int outl, out int ret, IntPtr ov);
  const uint GENERIC_WRITE = 0x40000000, FILE_SHARE_WRITE = 2, OPEN_EXISTING = 3;
  const uint IOCTL_USB_GET_ROOT_HUB_NAME = 0x220408, IOCTL_USB_GET_NODE_INFORMATION = 0x220408;
  const uint IOCTL_GET_HCD_DRIVERKEY_NAME = 0x220424;
  const uint IOCTL_USB_GET_NODE_CONNECTION_INFORMATION_EX = 0x220448;
  const uint IOCTL_USB_GET_PORT_CONNECTOR_PROPERTIES = 0x220450;
  const uint IOCTL_USB_GET_NODE_CONNECTION_INFORMATION_EX_V2 = 0x22045C;
  static SafeFileHandle Open(string p) { return CreateFile(p, GENERIC_WRITE, FILE_SHARE_WRITE, IntPtr.Zero, OPEN_EXISTING, 0, IntPtr.Zero); }
  static string Name(SafeFileHandle h, uint code) {
    var b = new byte[2048]; int r;
    if (!DeviceIoControl(h, code, b, b.Length, b, b.Length, out r, IntPtr.Zero)) return null;
    return Encoding.Unicode.GetString(b, 4, Math.Max(0, r - 4)).TrimEnd('\0');
  }
  static readonly string[] St = {"NoDeviceConnected","DeviceConnected","DeviceFailedEnumeration","DeviceGeneralFailure",
    "DeviceCausedOvercurrent","DeviceNotEnoughPower","DeviceNotEnoughBandwidth","DeviceHubNestedTooDeeply",
    "DeviceInLegacyHub","DeviceEnumerating","DeviceReset"};
  static readonly string[] Sp = {"Low","Full","High","Super"};
  public static string Run() {
    var sb = new StringBuilder();
    for (int i = 0; i < 10; i++) {
      using (var hc = Open("\\\\.\\HCD" + i)) {
        if (hc.IsInvalid) continue;
        string drv = Name(hc, IOCTL_GET_HCD_DRIVERKEY_NAME);
        string rh = Name(hc, IOCTL_USB_GET_ROOT_HUB_NAME);
        sb.AppendFormat("HCD{0} driverkey={1}\n  roothub={2}\n", i, drv, rh);
        if (rh == null) continue;
        using (var h = Open("\\\\.\\" + rh)) {
          if (h.IsInvalid) { sb.AppendFormat("  (no abre el root hub: {0})\n", Marshal.GetLastWin32Error()); continue; }
          var ni = new byte[256]; int r;
          int nports = 0;
          if (DeviceIoControl(h, IOCTL_USB_GET_NODE_INFORMATION, ni, ni.Length, ni, ni.Length, out r, IntPtr.Zero)) nports = ni[6];
          sb.AppendFormat("  puertos={0}\n", nports);
          for (int p = 1; p <= Math.Max(nports, 1); p++) {
            var b = new byte[512]; BitConverter.GetBytes(p).CopyTo(b, 0);
            string line = "  puerto " + p + ": ";
            if (DeviceIoControl(h, IOCTL_USB_GET_NODE_CONNECTION_INFORMATION_EX, b, b.Length, b, b.Length, out r, IntPtr.Zero)) {
              int st = BitConverter.ToInt32(b, 31); int spd = b[23];
              ushort vid = BitConverter.ToUInt16(b, 4 + 8), pid = BitConverter.ToUInt16(b, 4 + 10);
              line += (st >= 0 && st < St.Length ? St[st] : st.ToString());
              if (st != 0) line += string.Format(" speed={0} vid={1:X4} pid={2:X4} addr={3}", spd < 4 ? Sp[spd] : spd.ToString(), vid, pid, BitConverter.ToUInt16(b, 25));
            } else line += "conn_info error " + Marshal.GetLastWin32Error();
            var v2 = new byte[16]; BitConverter.GetBytes(p).CopyTo(v2, 0); BitConverter.GetBytes(16).CopyTo(v2, 4); BitConverter.GetBytes(7).CopyTo(v2, 8);
            if (DeviceIoControl(h, IOCTL_USB_GET_NODE_CONNECTION_INFORMATION_EX_V2, v2, v2.Length, v2, v2.Length, out r, IntPtr.Zero)) {
              uint proto = BitConverter.ToUInt32(v2, 4), fl = BitConverter.ToUInt32(v2, 12);
              line += string.Format(" | proto={0}{1}{2} flags=0x{3:X}", (proto & 1) != 0 ? "1.1 " : "", (proto & 2) != 0 ? "2.0 " : "", (proto & 4) != 0 ? "3.0 " : "", fl);
            }
            var cp = new byte[64]; BitConverter.GetBytes(p).CopyTo(cp, 0);
            if (DeviceIoControl(h, IOCTL_USB_GET_PORT_CONNECTOR_PROPERTIES, cp, cp.Length, cp, cp.Length, out r, IntPtr.Zero)) {
              uint pp = BitConverter.ToUInt32(cp, 8); ushort comp = BitConverter.ToUInt16(cp, 12), cport = BitConverter.ToUInt16(cp, 14);
              line += string.Format(" | conector user={0} companion={1}:{2} typec={3}", (pp & 1) != 0, comp, cport, (pp & 8) != 0);
            }
            sb.AppendLine(line);
          }
        }
      }
    }
    return sb.ToString();
  }
}
'@
if (-not ('UsbProbe2' -as [type])) { Add-Type -TypeDefinition $src -Language CSharp }
[UsbProbe2]::Run()
