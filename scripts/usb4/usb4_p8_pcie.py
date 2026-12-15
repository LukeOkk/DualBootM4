#!/usr/bin/env python3
"""USB4 paso 8 = M3 (túnel PCIe completo + PCIe-C del host + ECAM). Base: paso 7 = M3a (J773g, acio0): túnel PCIe por USB4 hasta la caja (lado USB4; el PCIe-C del host va aparte).
Idempotente sobre el estado de M2 (si el enlace ya está en CL0 y la palabra de cable puesta, no la repite).
M3a (Linux tb.c:1441-1504, switch.c:2689-2740, usb4.c:243-335,1208-1228, tunnel.c:23-29,471-560, path.c tb_path_activate,
tb_regs.h:276-277,494-499,537-562): enumerar el router de la caja (CS_1..4 depth 1, route = puerto), CS_5 |= PTO(24),
&= ~CNS(23), esperar CS_6 RR(24); PORT_CS_19 PC(3) en ambos extremos; CS_5 |= CV(31), esperar CS_6 CR(25);
rutas PCIe hop 8 (abajo: PCIe bajada host -> carril host -> carril caja -> PCIe subida caja; arriba al revés),
prioridad 3, peso 1, créditos 16 en carriles, egress_fc salvo en el último salto, ingress_fc en carriles;
activar ADP_PCIE_CS_0 PE(31) primero en la caja y luego en el host; vigilar LA(16) y LTSSM(28:25).
Antes (M2):
Parte común = paso 4 (M1). Requiere el paso 3 con --swap si el ACE3 dice conector al revés.
M2 (Linux tb.c/switch.c/usb4.c/cap.c/apple.c): enumerar el host (ROUTER_CS_1..4, CS_3 bit31 V, CS_4 cmuv 0x10),
desbloquear los adaptadores de carril (ADP_CS_4 bit31 LCK), escribir la palabra de cable en la VSE de Apple
(cap 5, vsec 0) + 1: PRESENT b0 | REVERSE b1 | ACTIVE b2 | 20GBPS b4 (apple.c:561-569,4806-4826) y esperar
LANE_ADP_CS_1 estado (29:26) = 2 (CL0). Eventos de enchufe (PDF 5) se confirman con PDF 3 error 7, pg 2.
Antes (M1):
Requiere el paso 3 hecho en esta misma sesión de aura (PHY en CIO + ACIO «FW IS READY», rc+0xa8 estado 1).
HECHOS usados (reimplementados):
  NHI acio0 reg[0] 0x401f00000 (ADT), pdf reg[1] 0x401db0000. HOP_COUNT +0x0 (9:0). Anillo TX hop h en
  +0x10000+h*0x4000, RX en +0x80000+h*0x4000: +0 desc lo, +4 hi, +8 prod<<16 (TX) / cons (RX), +0xc tamaño
  (RX: marco<<16|tamaño), +0x10 opciones (ENABLE bit31 | RAW bit30), +0x14 TX: créditos (hop 0 = 2) /
  RX: sof<<16|eof; pdf+h*0x4000 = sof<<16|eof (Linux apple.c:396-409,1979-2019,2944-2951; nhi.c:209-240,769-773;
  nhi_regs.h:15-45). Descriptor: u64 dirección, u32 longitud:12|eof:4|sof:4|flags:12 (COMPLETED 0x2,
  POSTED 0x4, INTERRUPT 0x8), u32 0.
  DART dart-acio0 (t8110) reg[0] 0x401a80000; anillo 0 TX = SID 0 (mapper-acio0-tx-0 reg 0), RX = SID 16
  (mapper-acio0-rx-0 reg 16), del ADT.
  Paquete de control (tb_msgs.h:43-63, ctl.c:661-664): palabras LE empaquetadas y enviadas en big-endian:
  [route_hi:22|unknown:10] [route_lo] [offset:13|length:6|port:6|space:2|seq:2|0:3], + CRC32C (~crc32c(~0))
  en big-endian. PDF READ = 1. Espacio SWITCH = 2.
Uso (cwd=proxyclient): python usb4_p8_pcie.py SALIDA_DIR [--vigilar S]"""
import json, os, struct, sys, time
from aura.j773g_readonly import connect

out = sys.argv[1]; os.makedirs(out, exist_ok=True)
rep = {"paso": "usb4-p8-m3", "t0": time.time(), "eventos": []}
def save(): json.dump(rep, open(os.path.join(out, "usb4-p8.json"), "w"), indent=1, default=str)
def ev(*a):
    s = " ".join(str(x) for x in a); print(s, flush=True); rep["eventos"].append(s)

p, u0 = connect(); dt = u0.adt
ACIO, CPU, NUB = "/arm-io/acio0", "/arm-io/acio-cpu0", "/arm-io/acio-cpu0/iop-acio0-nub"
nhi = dt[ACIO].get_reg(0)[0]; pdf = dt[ACIO].get_reg(1)[0]; rc = dt[ACIO].get_reg(2)[0]
mbox = dt[CPU].get_reg(0)[0]
dart_base = dt["/arm-io/dart-acio0"].get_reg(0)[0]
seg = struct.unpack("<8Q", bytes(dt[NUB]._properties["segment-ranges"]))
DATA, DATA_IOVA, DATA_SZ = seg[4], seg[5], seg[7] & 0xffffffff
TX_SID = dt["/arm-io/dart-acio0/mapper-acio0-tx-0"]._properties["reg"]
RX_SID = dt["/arm-io/dart-acio0/mapper-acio0-rx-0"]._properties["reg"]
ev(f"nhi {nhi:#x} pdf {pdf:#x} dart {dart_base:#x} SID tx {TX_SID} rx {RX_SID}")

byname = {d.name: d for d in dt["/arm-io/pmgr"].devices}
for n in ("ATC0_CIO", "ATC0_CIO_PCIE", "ATC0_CIO_USB"):
    if (p.read32(dt.pmgr_dev_get_addr(byname[n])) >> 4) & 0xf != 0xf:
        ev("ACIO sin energía: hace falta el paso 3 en esta sesión"); save(); sys.exit(2)
st = p.read32(rc + 0xa8)
ev(f"rc+0xa8 {st:#x}")
if st & (1 << 31) or ((st >> 24) & 0x7f) != 1:
    ev("firmware ACIO no listo: paro"); save(); sys.exit(2)

# --- RTKit: atender syslog del M3 mientras trabajamos (lectura de SRAM solo con 32 bits) ---
I2A_CTRL, A2I_CTRL = mbox + 0x114, mbox + 0x110
SYSLOG = {"buf": None, "entry": 80}
def sram_read(iova, size):
    if not (DATA_IOVA <= iova and iova + size <= DATA_IOVA + DATA_SZ): return b""
    a = DATA + iova - DATA_IOVA
    return b"".join(struct.pack("<I", p.read32(a + 4 * i)) for i in range((size + 3) // 4))[:size]
def pump(limit=50):
    for _ in range(limit):
        if p.read32(I2A_CTRL) & (1 << 17): return
        m0 = p.read64(mbox + 0x830); ep = p.read64(mbox + 0x838) & 0xff
        t = (m0 >> 52) & 0xff
        if ep == 2 and t == 5:
            if SYSLOG["buf"] is None:
                SYSLOG["buf"] = 0x1000f044     # del paso 3 (petición de búfer del syslog)
            stride = 0x20 + SYSLOG["entry"]
            raw = sram_read(SYSLOG["buf"] + (m0 & 0xff) * stride, stride)
            txt = raw[32:].split(b"\0")[0].decode("ascii", "replace").rstrip() if raw else "?"
            ev(f"  syslog M3: [{raw[8:32].split(b'\\0')[0].decode('ascii','replace') if raw else ''}] {txt}")
        else:
            ev(f"  rtkit ep{ep:#x} tipo {t:#x} {m0:#018x}")
        if not (ep == 1 and t != 1):
            while p.read32(A2I_CTRL) & (1 << 16): pass
            p.write64(mbox + 0x800, m0); p.write64(mbox + 0x808, ep)
pump()

# --- NHI ---
hop_count = p.read32(nhi + 0x0) & 0x3ff
ev(f"HOP_COUNT {hop_count}")
rep["hop_count"] = hop_count; save()
if hop_count != 12:
    ev("HOP_COUNT inesperado (Linux espera = número de IRQ de anillos, 12): paro"); save(); sys.exit(3)
TXR, RXR = nhi + 0x10000, nhi + 0x80000
rep["rings_antes"] = {k: hex(p.read32(b + o)) for k, b in (("tx", TXR), ("rx", RXR)) for o in (0, 4, 8, 0xc, 0x10, 0x14)
                      for k in [f"{k}+{o:#x}"]}
ev("anillos antes", rep["rings_antes"])

# --- DART: tablas propias para los SID 0 y 16 ---
from aura.proxyutils import ProxyUtils
u = ProxyUtils(p)
from aura.hw.dart8110 import DART8110, DART8110Regs, R_TCR
regs = DART8110Regs(u, dart_base)
info = {"params": [hex(regs.PARAMS_0.val), hex(regs.PARAMS_4.val), hex(regs.PARAMS_8.val), hex(regs.PARAMS_C.val)] if hasattr(regs, "PARAMS_0") else None,
        "tcr": {s: hex(regs.TCR[s].val) for s in (TX_SID, RX_SID, 15)},
        "ttbr": {s: hex(regs.TTBR[s].val) for s in (TX_SID, RX_SID)},
        "enable0": hex(regs.ENABLE_STREAMS[0].val), "error": hex(regs.ERROR.val)}
info["protect"] = [hex(p.read32(dart_base + o)) for o in (0x200, 0x204, 0x208, 0x20c)]
ev("DART antes", info); rep["dart_antes"] = info; save()
dart = DART8110(u.iface, regs, u)
for s in (TX_SID, RX_SID):
    regs.TCR[s].reg = R_TCR(TRANSLATE_ENABLE=1)
    regs.TTBR[s].val = 0
dart.invalidate_streams((1 << TX_SID) | (1 << RX_SID))
NTX, NRX, FR = 8, 8, 0x100
mem = u.memalign(0x4000, 0x8000)
iface = u.iface
iface.writemem(mem, b"\0" * 0x8000)
IOVA = 0x80000000
dart.iomap_at(TX_SID, IOVA, mem, 0x8000)
dart.iomap_at(RX_SID, IOVA, mem, 0x8000)
dart.invalidate_streams((1 << TX_SID) | (1 << RX_SID))
TXD, RXD, TXB, RXB = 0x0, 0x400, 0x1000, 0x4000      # desplazamientos dentro de mem / IOVA
ev(f"DMA mem {mem:#x} -> iova {IOVA:#x}; DART después tcr={regs.TCR[TX_SID].val:#x}/{regs.TCR[RX_SID].val:#x} ttbr={regs.TTBR[TX_SID].val:#x}/{regs.TTBR[RX_SID].val:#x}")

def desc(addr, length=0, eof=0, sof=0, flags=0x4 | 0x8):
    return struct.pack("<QII", addr, (length & 0xfff) | (eof & 0xf) << 12 | (sof & 0xf) << 16 | (flags & 0xfff) << 20, 0)
# RX: postear NRX-1 búferes
for i in range(NRX):
    iface.writemem(mem + RXD + 16 * i, desc(IOVA + RXB + FR * i))
# TX: vacío
for i in range(NTX):
    iface.writemem(mem + TXD + 16 * i, struct.pack("<QII", 0, 0, 0))
def w32(a, v): p.write32(a, v & 0xffffffff)
for _b in (TXR, RXR):                      # ring_stop de Linux (nhi.c:841-843)
    for _o in (0x10, 0x0, 0x4, 0x8, 0xc): w32(_b + _o, 0)
w32(TXR + 0x0, IOVA + TXD); w32(TXR + 0x4, (IOVA + TXD) >> 32); w32(TXR + 0xc, NTX)
w32(TXR + 0x14, 2)
w32(TXR + 0x10, (1 << 31) | (1 << 30))
w32(RXR + 0x0, IOVA + RXD); w32(RXR + 0x4, (IOVA + RXD) >> 32); w32(RXR + 0xc, (FR << 16) | NRX)
w32(RXR + 0x14, 0xffffffff); w32(pdf + 0x0, 0xffffffff)
w32(RXR + 0x10, (1 << 31) | (1 << 30))
w32(RXR + 0x8, NRX - 1)          # índice de búferes posteados (Linux ring_iowrite_cons)
rep["rings_despues"] = {f"{k}+{o:#x}": hex(p.read32(b + o)) for k, b in (("tx", TXR), ("rx", RXR)) for o in (0, 4, 8, 0xc, 0x10, 0x14)}
ev("anillos configurados", rep["rings_despues"]); save()

# --- CRC32C (Castagnoli, reflejado) ---
def crc32c(data, crc=0xffffffff):
    for b in data:
        crc ^= b
        for _ in range(8):
            crc = (crc >> 1) ^ (0x82f63b78 if crc & 1 else 0)
    return crc
def tb_crc(b): return crc32c(b) ^ 0xffffffff     # = ~crc32c(~0) de Linux = CRC32C estándar
def pkt_read(route, space, port, offset, length, seq):
    words = [(route >> 32) & 0x3fffff, route & 0xffffffff,
             (offset & 0x1fff) | (length & 0x3f) << 13 | (port & 0x3f) << 19 | (space & 3) << 25 | (seq & 3) << 27]
    b = b"".join(struct.pack(">I", w) for w in words)
    return b + struct.pack(">I", tb_crc(b))
tx_i = 0; rx_i = 0
def send(frame, pdf_type):
    global tx_i
    iface.writemem(mem + TXB + FR * tx_i, frame)
    iface.writemem(mem + TXD + 16 * tx_i, desc(IOVA + TXB + FR * tx_i, len(frame), pdf_type, pdf_type))
    tx_i = (tx_i + 1) % NTX
    w32(TXR + 0x8, tx_i << 16)
    d = mem + TXD + 16 * ((tx_i - 1) % NTX)
    t = time.time() + 0.5
    while time.time() < t:
        w2 = struct.unpack("<I", iface.readmem(d + 8, 4))[0]
        if (w2 >> 20) & 0x2: return True, hex(w2)
    return False, hex(struct.unpack("<I", iface.readmem(d + 8, 4))[0])
def recv(timeout=0.5):
    global rx_i
    t = time.time() + timeout
    while time.time() < t:
        d = mem + RXD + 16 * rx_i
        w2 = struct.unpack("<I", iface.readmem(d + 8, 4))[0]
        if (w2 >> 20) & 0x2:
            ln, eof, sof = w2 & 0xfff, (w2 >> 12) & 0xf, (w2 >> 16) & 0xf
            data = iface.readmem(mem + RXB + FR * rx_i, ln or FR)
            iface.writemem(d, desc(IOVA + RXB + FR * rx_i))     # repostear
            w32(RXR + 0x8, rx_i)
            rx_i = (rx_i + 1) % NRX
            return {"len": ln, "eof": eof, "sof": sof, "data": data}
        pump(5)
    return None
def decode(frame):
    d = frame["data"][:frame["len"]]
    words = [struct.unpack(">I", d[i:i + 4])[0] for i in range(0, len(d) - len(d) % 4, 4)]
    ok = len(d) >= 8 and struct.unpack(">I", d[-4:])[0] == tb_crc(d[:-4])
    return words, ok


CABLE = int(sys.argv[sys.argv.index("--cable") + 1], 0) if "--cable" in sys.argv else None
SEQ = [0]
EVENTOS = []
def hdr(route):
    return [(route >> 32) & 0x3fffff, route & 0xffffffff]
def frame(words):
    b = b"".join(struct.pack(">I", w & 0xffffffff) for w in words)
    return b + struct.pack(">I", tb_crc(b))
def addr_word(space, port, offset, length, seq):
    return (offset & 0x1fff) | (length & 0x3f) << 13 | (port & 0x3f) << 19 | (space & 3) << 25 | (seq & 3) << 27
def ack_plug(route, port, unplug):
    send(frame(hdr(route) + [7 | (port & 0x3f) << 8 | (3 if unplug else 2) << 30]), 3)
def handle_other(r, words):
    route = ((words[0] & 0x3fffff) << 32) | words[1]
    if r["eof"] == 5 and len(words) >= 3:
        port, unplug = words[2] & 0x3f, bool(words[2] >> 31)
        EVENTOS.append({"t": round(time.time() - rep["t0"], 3), "route": hex(route), "port": port, "unplug": unplug})
        ev(f"  EVENTO enchufe route {route:#x} puerto {port} {'desenchufe' if unplug else 'enchufe'} -> ack")
        ack_plug(route, port, unplug)
        return
    ev(f"  paquete pdf={r['eof']} {[hex(w) for w in words]}")
def xact(route, pdf, words_body, timeout=1.0):
    """Envía una petición (pdf 1 lectura, 2 escritura) y espera su respuesta; devuelve (ok, palabras|error)."""
    seq = SEQ[0]; SEQ[0] = (seq + 1) & 3
    body = words_body(seq)
    ok, w2 = send(frame(hdr(route) + body), pdf)
    if not ok: return False, f"TX sin completar {w2}"
    t = time.time() + timeout
    while time.time() < t:
        r = recv(max(0.05, t - time.time()))
        if r is None: break
        words, crc_ok = decode(r)
        if not crc_ok: ev("  CRC malo", r["eof"], [hex(w) for w in words]); continue
        rroute = ((words[0] & 0x3fffff) << 32) | words[1]
        if r["eof"] == 3 and rroute == route:
            return False, f"error {words[2] & 0xff} puerto {(words[2] >> 8) & 0x3f} ({[hex(w) for w in words[:-1]]})"
        if r["eof"] == pdf and rroute == route and len(words) >= 3 and ((words[2] >> 27) & 3) == seq:
            return True, words[3:-1]
        handle_other(r, words)
    return False, "sin respuesta"
def rd(route, space, port, off, n):
    return xact(route, 1, lambda s: [addr_word(space, port, off, n, s)])
def wr(route, space, port, off, vals):
    return xact(route, 2, lambda s: [addr_word(space, port, off, len(vals), s)] + list(vals))
def drain(t=0.2):
    end = time.time() + t
    while time.time() < end:
        r = recv(max(0.02, end - time.time()))
        if r is None: return
        words, ok = decode(r)
        handle_other(r, words)

SW, PORT, HOPS = 2, 1, 0
rep["m3a"] = m3 = {}
def must(okv, what, code):
    ok, v = okv
    if not ok: ev(f"{what}: {v}"); save(); sys.exit(code)
    return v
def port_caps(route, pn, first):
    caps, off = {}, first
    for _ in range(10):
        if not off: break
        ok, w = rd(route, PORT, pn, off, 1)
        if not ok: break
        caps.setdefault((w[0] >> 8) & 0xff, off); off = w[0] & 0xff
    return caps
def scan_ports(route, maxp):
    ports = {}
    for pn in range(1, maxp + 1):
        ok, ph = rd(route, PORT, pn, 0, 8)
        if not ok: ports[pn] = {"error": ph}; continue
        d = {"type": ph[2] & 0xffffff, "first_cap": ph[1] & 0xff, "adp_cs4": ph[4], "hop5": ph[5]}
        d["caps"] = port_caps(route, pn, d["first_cap"])
        ports[pn] = d
    ev(f"puertos route {route:#x}:", {pn: {"type": hex(d.get("type", 0)), "caps": {hex(k): hex(v) for k, v in d.get("caps", {}).items()}} for pn, d in ports.items()})
    return ports
def wait_bit(route, off, bit, ms):
    t = time.time() + ms / 1000
    while time.time() < t:
        ok, w = rd(route, SW, 0, off, 1)
        if ok and w[0] >> bit & 1: return True, hex(w[0])
    return False, hex(w[0]) if ok else w

# ===================== M3 =====================
# PCIe-C del túnel (apciec0), hechos de Linux aurora (pcie-apple.c 1578-1597, 1607-1668, 1744-1820, 3927-4029, 8176-8340;
# apple.c 2021-2052; tunables de t8132-pciec-tunables.dtsi / t8132-usb4.dtsi = ADT atc-apcie-*-tunables,
# apcie-config-tunables, apciec0-piodma) verificados contra el ADT. Tabla de reset del puerto: la de Linux para T8132
# (base heredada de t8103/t600x con los 3 ajustes de T8132: 124=0x100, sin 128, sin 810, 130=0x03020208).
AP = dt["/arm-io/apciec0"]
CFG, P0, FAB, DBG, I2A = AP.get_reg(0)[0], AP.get_reg(2)[0], AP.get_reg(3)[0], AP.get_reg(4)[0], AP.get_reg(7)[0]
OEF = dt["/arm-io/apciec0-piodma"].get_reg(3)[0]
assert (CFG, P0, FAB, DBG, I2A, OEF) == (0x1c50000000, 0x404020000, 0x404038000, 0x404060000, 0x404028000, 0x40403c000), "geometría ADT inesperada"
m = rep["m3"] = {"pcie": {}}
def r(a): return p.read32(a)
def w(a, v): p.write32(a, v & 0xffffffff)
def tun(base, entries, name):
    n = 0
    for off, mask, val in entries:
        o = r(base + off); nv = (o & ~mask) | val
        if nv != o: w(base + off, nv); n += 1
    m["pcie"][f"tun_{name}"] = n
FABRIC = [(0x4,0x3f003f,0x200020),(0x8,1,1),(0xc,1,1),(0x10,0x801f,4),(0x18,0x1ff,0x1c0),(0x1c,1,1),(0x20,0x801f,4),
  (0x28,0x1f,0x10),(0x2c,0x801f,4),(0x34,0x3f,0x20),(0x38,0x801f,4),(0x40,0x3f,0x20),(0x44,0x801f,4),(0x4c,0x10001,0x10001),
  (0x50,1,1),(0x54,1,1),(0x58,0x801f,4),(0x60,0x7f007f,0x450045),(0x64,0x801f,4),(0x6c,0x1f001f,0x100010),(0x70,0xf1,1),
  (0x74,0x801f,4),(0x7c,0x801f,4),(0x84,1,1),(0x88,1,1),(0x8c,0x801f,4),(0x94,1,1),(0x98,0x801f,4),(0xa0,1,1),(0xa4,0x801f,4),
  (0xac,1,1),(0xb0,1,1),(0xb4,0x801f,4),(0xbc,0x801f,4),(0xc4,0x801f,4)]
RC_TUN = [(0x78,0x7000,0),(0x718,0x7c000,0),(0x814,0xffffffff,0x2000f060),(0x8bc,1,0)]
OE_TUN = [(0x4,0x70007,0x40004),(0xc,1,1),(0x10,1,1),(0x14,0x801f,4),(0x1c,0x801f,4),(0x24,0x801f,4)]
RESET_TBL = [(0x08c,0x110),(0x100,~0),(0x148,~0),(0x210,~0),(0x080,0),(0x084,0),(0x104,~0),(0x124,0x100),(0x168,0),
  (0x13c,0x10),(0x800,0x00100100),(0x808,0x00100045),(0x814,0),(0x130,0x03020208),(0x140,0x10),(0x144,0x00253770),
  (0x21c,0),(0x81c,0),(0x824,0)]
def poll(a, mask, want, ms):
    t = time.time() + ms / 1000; v = r(a)
    while (v & mask) != want and time.time() < t: v = r(a)
    return (v & mask) == want, v
def pciec_bringup():
    pc = m["pcie"]; t0 = time.time()
    w(I2A + 0x80, 1)                                   # pulso Intr2AXI (no releer)
    v804 = r(P0 + 0x804); pc["p0_804_antes"] = hex(v804)
    if not v804 & 1:
        tun(DBG, [(0x1000, 1, 0)], "debug")
        tun(FAB, FABRIC, "fabric")
        for off, val in RESET_TBL: w(P0 + off, val)
        bad = 0
        for i in range(256):
            w(P0 + 0x828 + 4 * i, 0)
            if r(P0 + 0x828 + 4 * i): bad += 1
        for i in range(256): w(P0 + 0x3800 + 4 * i, 0)
        pc["rid2sid_no_cero"] = bad
        tun(P0, [(0x140, 1, 1)], "port")
        w(P0 + 0x814, r(P0 + 0x814) | 1); w(P0 + 0x800, r(P0 + 0x800) | 1)     # PERST_OFF, APPCLK_EN
        w(P0 + 0x800, r(P0 + 0x800) & ~(1 << 8))                             # CGDIS
        tun(OEF, OE_TUN, "oe_fabric")
        tun(CFG, RC_TUN, "rc")
        w(P0 + 0x4020, 3); w(P0 + 0x100, ~0); w(P0 + 0x210, ~0)
        pc["ready"] = [poll(P0 + 0x804, 1, 1, 250)[0], hex(r(P0 + 0x804))]
        pc["busy208"] = [poll(P0 + 0x208, 4, 0, 250)[0], hex(r(P0 + 0x208))]
    ev(f"PCIe-C frío: {pc} en {time.time() - t0:.2f}s")
    # probe
    w(P0 + 0x104, ~0); w(P0 + 0x100, ~0); w(P0 + 0x210, ~0)
    w(P0 + 0x168, 0xfffff000); w(P0 + 0x16c, 0)
    for i in range(32): w(P0 + 0x3800 + 4 * (0x60 + i), (1 << 31) | (0x60 + i))
    w(P0 + 0x124, 1)
    # enlace
    tun(P0, [(0x140, 1, 1)], "port2"); time.sleep(0.00001); tun(CFG, RC_TUN, "rc2"); time.sleep(0.00001)
    w(P0 + 0x1088, 0); pc["tunstat"] = [poll(P0 + 0x108c, 1, 0, 250)[0], hex(r(P0 + 0x108c))]
    up = False
    for intento in range(3):
        w(P0 + 0x80, 1)
        t = time.time() + 0.5
        while time.time() < t:
            i100, s208 = r(P0 + 0x100), r(P0 + 0x208)
            if i100 & (1 << 12) or s208 & 1: up = True; break
        pc[f"ltssm_intento{intento}"] = {"0x100": hex(i100), "0x208": hex(s208), "0x80": hex(r(P0 + 0x80))}
        if up: break
    pc["link_up"] = up; pc["t_link"] = round(time.time() - t0, 3)
    ev(f"PCIe-C enlace: {up} {pc}")
    return up
def cfga(b, d, f, reg): return CFG + (b << 20) + (d << 15) + (f << 12) + reg
def pcie_type(b, d, f):
    ptr = r(cfga(b, d, f, 0x34)) & 0xfc
    for _ in range(16):
        if not ptr: return None
        h = r(cfga(b, d, f, ptr))
        if h & 0xff == 0x10: return (h >> 20) & 0xf
        ptr = (h >> 8) & 0xfc
    return None
def scan(bus, nxt, full, out, depth=0):
    for d in (range(32) if full else [0]):
        v = r(cfga(bus, d, 0, 0))
        if v in (0xffffffff, 0): continue
        cls = r(cfga(bus, d, 0, 8)); hdr = (r(cfga(bus, d, 0, 0xc)) >> 16) & 0x7f; pt = pcie_type(bus, d, 0)
        e = {"bdf": f"{bus:02x}:{d:02x}.0", "id": f"{v & 0xffff:04x}:{v >> 16:04x}", "class": hex(cls >> 8), "hdr": hdr, "pcie_type": pt}
        out.append(e); ev("  PCI", e)
        if hdr == 1 and depth < 6:
            sec = nxt; nxt += 1
            w(cfga(bus, d, 0, 0x18), (0x7f << 16) | (sec << 8) | bus)
            nxt = scan(sec, nxt, pt == 5, out, depth + 1)
            w(cfga(bus, d, 0, 0x18), ((nxt - 1) << 16) | (sec << 8) | bus)
    return nxt
# ---- host / enlace ----
cs = must(rd(0, SW, 0, 0, 8), "host CS", 10)
cs1, cs4 = cs[1], cs[4]; hmax = (cs1 >> 14) & 0x3f
if not cs[3] >> 31:
    must(wr(0, SW, 0, 1, [cs1, 0, 1 << 31, (cs4 & ~0xff00) | (0x10 << 8)]), "enumerar host", 11)
hports = scan_ports(0, hmax)
lanes = [pn for pn, d in hports.items() if d.get("type") == 1 and 1 in d["caps"]]; lane0 = lanes[0]
cap_apple, off = None, cs1 & 0xff
for _ in range(16):
    if not off: break
    ww = must(rd(0, SW, 0, off, 2), "cap", 12)
    cap, vsec, ln = (ww[0] >> 8) & 0xff, (ww[0] >> 16) & 0xff, (ww[0] >> 24) & 0xff
    if cap == 5 and vsec == 0: cap_apple = off; break
    off = (ww[0] & 0xff) if (cap != 5 or ln) else (ww[1] & 0xffff)
def lane_state():
    ok, l = rd(0, PORT, lane0, hports[lane0]["caps"][1], 2)
    return (l[1] >> 26) & 0xf if ok else -1
CAB = CABLE if CABLE is not None else 0x13
if lane_state() != 2:
    for intento in range(3):
        for pn in lanes:
            v = hports[pn]["adp_cs4"]
            if v >> 31: wr(0, PORT, pn, 4, [v & ~(1 << 31)])
        wr(0, SW, 0, cap_apple + 1, [0]); t0 = time.time()
        while time.time() - t0 < 1.0: drain(0.1)
        wr(0, SW, 0, cap_apple + 1, [CAB]); t0 = time.time()
        while time.time() - t0 < 6 and lane_state() != 2: drain(0.1)
        ev(f"enlace intento {intento}: estado {lane_state()} en {time.time() - t0:.2f}s")
        if lane_state() == 2: break
if lane_state() != 2: ev("sin enlace USB4: paro"); save(); sys.exit(16)
drain(0.3)
# ---- caja + túnel, sin pausas ----
T0 = time.time(); R = lane0
dcs = must(rd(R, SW, 0, 0, 8), "caja CS", 20); d1, d4 = dcs[1], dcs[4]; dmax, dup = (d1 >> 14) & 0x3f, (d1 >> 8) & 0x3f
if not dcs[3] >> 31:
    must(wr(R, SW, 0, 1, [(d1 & ~(7 << 20)) | (1 << 20), R, 1 << 31, (d4 & ~0xff00) | (0x10 << 8)]), "enumerar caja", 21)
    cs5 = must(rd(R, SW, 0, 5, 1), "CS_5", 22)[0]
    must(wr(R, SW, 0, 5, [(cs5 | (1 << 24)) & ~(1 << 23)]), "CS_5 PTO", 23)
    wait_bit(R, 6, 24, 500)
dports = scan_ports(R, dmax)
for route, pn, ports in ((0, lane0, hports), (R, dup, dports)):
    c = ports.get(pn, {}).get("caps", {}).get(6)
    if c:
        v = must(rd(route, PORT, pn, c + 0x13, 1), "PORT_CS_19", 24)[0]
        if not v & 8: wr(route, PORT, pn, c + 0x13, [v | 8])
cs5 = must(rd(R, SW, 0, 5, 1), "CS_5", 25)[0]
if not cs5 >> 31:
    must(wr(R, SW, 0, 5, [cs5 | (1 << 31)]), "CS_5 CV", 25); wait_bit(R, 6, 25, 500)
hd = [pn for pn, d in hports.items() if d.get("type") == 0x100101][0]
du = [pn for pn, d in dports.items() if d.get("type") == 0x100102][0]
def hop_write(route, in_port, out_port, lane_in, last, HOP=8):
    ww = must(rd(route, HOPS, in_port, 2 * HOP, 2), "hop", 31)
    w0 = (HOP & 0x7ff) | (out_port & 0x3f) << 11 | (1 << 31)
    w1 = 1 | (3 << 8) | (0x7ff << 12) | ((0 if last else 1) << 25)
    if lane_in: w0 |= 16 << 17; w1 |= 1 << 24
    else: w0 |= ww[0] & (0x7f << 17); w1 |= ww[1] & ((1 << 24) | (1 << 26))
    return wr(route, HOPS, in_port, 2 * HOP, [w0, w1])[0]
hops_ok = [hop_write(0, hd, lane0, False, False), hop_write(R, dup, du, True, True),
           hop_write(R, du, dup, False, False), hop_write(0, lane0, hd, True, True)]
def adp(route, pn, ports): return must(rd(route, PORT, pn, ports[pn]["caps"][4], 1), "ADP_PCIE", 32)[0]
for route, pn, ports in ((R, du, dports), (0, hd, hports)):
    wr(route, PORT, pn, ports[pn]["caps"][4], [adp(route, pn, ports) | (1 << 31)])
m["tunel"] = {"t_desde_enumerar": round(time.time() - T0, 3), "hops_ok": hops_ok,
              "adp_caja": hex(adp(R, du, dports)), "adp_host": hex(adp(0, hd, hports))}
ev("túnel USB4 listo", m["tunel"]); save()
# ---- PCIe-C ----
up = pciec_bringup(); save()
m["adp_tras_ltssm"] = {"caja": hex(adp(R, du, dports)), "host": hex(adp(0, hd, hports))}
ev("adaptadores tras LTSSM", m["adp_tras_ltssm"])
if up:
    t0 = time.time()
    while time.time() - t0 < 1.0: drain(0.1)
    rp = r(cfga(0, 0, 0, 0)); ev(f"puerto raíz 00:00.0 id {rp & 0xffff:04x}:{rp >> 16:04x} clase {r(cfga(0, 0, 0, 8)) >> 8:#x}")
    m["pci"] = []; w(cfga(0, 0, 0, 0x18), (0x7f << 16) | (1 << 8) | 0)
    nb = scan(1, 2, False, m["pci"])
    w(cfga(0, 0, 0, 0x18), ((nb - 1) << 16) | (1 << 8) | 0)
    m["root_port"] = hex(rp); save()
VIG = float(sys.argv[sys.argv.index("--vigilar") + 1]) if "--vigilar" in sys.argv else 15
t0 = time.time(); last = None; hist = []
while time.time() - t0 < VIG:
    vals = (lane_state(), hex(r(P0 + 0x208)))
    if vals != last: hist.append({"t": round(time.time() - t0, 2), "carril": vals[0], "p0_208": vals[1]}); ev("  vigilar", hist[-1]); last = vals
    drain(0.5); pump(10)
m["vigilar"] = hist; m["eventos"] = EVENTOS
pump(); rep["t1"] = time.time(); save(); ev("fin")
