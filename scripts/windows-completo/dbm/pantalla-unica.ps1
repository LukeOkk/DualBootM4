# Deja una sola pantalla en Windows: apaga el adaptador básico de Microsoft (marco de arranque)
# SOLO hasta el próximo reinicio (sin CM_DISABLE_PERSIST), para que siga sirviendo de respaldo
# al arrancar o en el perfil base. -Volver lo reactiva ya.
param([switch]$Volver)
Add-Type -Namespace Dbm -Name Cm -MemberDefinition @'
[DllImport("cfgmgr32.dll", CharSet = CharSet.Unicode)] public static extern int CM_Locate_DevNodeW(out uint dev, string id, uint flags);
[DllImport("cfgmgr32.dll")] public static extern int CM_Disable_DevNode(uint dev, uint flags);
[DllImport("cfgmgr32.dll")] public static extern int CM_Enable_DevNode(uint dev, uint flags);
[DllImport("cfgmgr32.dll")] public static extern int CM_Get_DevNode_Status(out uint status, out uint problem, uint dev, uint flags);
'@
$dev = 0; $st = 0; $pr = 0
$r = [Dbm.Cm]::CM_Locate_DevNodeW([ref]$dev, 'ROOT\BASICDISPLAY\0000', 0)
if ($r -ne 0) { "basico: no localizado ($r)"; exit 1 }
if ($Volver) { $r = [Dbm.Cm]::CM_Enable_DevNode($dev, 0) }
else {
    $idd = Get-PnpDevice -InstanceId 'ROOT\DISPLAY\0000' -EA 0
    if ($idd.Status -ne 'OK') { 'basico: se deja (la salida HDMI no esta activa)'; exit 0 }
    $r = [Dbm.Cm]::CM_Disable_DevNode($dev, 4)   # CM_DISABLE_UI_NOT_OK, no persistente
}
[void][Dbm.Cm]::CM_Get_DevNode_Status([ref]$st, [ref]$pr, $dev, 0)
'basico: cr=' + $r + ' estado=0x' + $st.ToString('x') + ' problema=' + $pr
