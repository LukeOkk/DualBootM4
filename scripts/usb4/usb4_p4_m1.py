#!/usr/bin/env python3
"""USB4 paso 4 = hito M1 (J773g, acio0): leer el router del HOST por el anillo 0 del NHI.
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
Uso (cwd=proxyclient): python usb4_p4_m1.py SALIDA_DIR"""
import json, os, struct, sys, time
from aura.j773g_readonly import connect

out = sys.argv[1]; os.makedirs(out, exist_ok=True)
rep = {"paso": "usb4-p4-m1", "t0": time.time(), "eventos": []}
def save(): json.dump(rep, open(os.path.join(out, "usb4-p4.json"), "w"), indent=1, default=str)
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
w32(TXR + 0x10, 0); w32(RXR + 0x10, 0)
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

rep["lecturas"] = []
for seq, (space, port, off, ln, name) in enumerate(((2, 0, 0, 5, "ROUTER_CS_0..4"), (2, 0, 5, 3, "ROUTER_CS_5..7"))):
    frame = pkt_read(0, space, port, off, ln, seq)
    ok, w2 = send(frame, 1)
    ev(f"TX {name}: completado={ok} desc={w2} ({frame.hex()})")
    r = recv(1.0)
    if r is None:
        ev("  sin respuesta"); rep["lecturas"].append({"name": name, "tx": ok, "rx": None}); save()
        rep["tx_ring"] = {f"+{o:#x}": hex(p.read32(TXR + o)) for o in (0, 8, 0xc, 0x10)}
        rep["rx_ring"] = {f"+{o:#x}": hex(p.read32(RXR + o)) for o in (0, 8, 0xc, 0x10)}
        rep["dart_error"] = hex(regs.ERROR.val); rep["nhi_irq_status"] = hex(p.read32(nhi + 0xd0000))
        ev("  estado", rep["tx_ring"], rep["rx_ring"], "dart.error", rep["dart_error"], "irq", rep["nhi_irq_status"])
        continue
    words, crc_ok = decode(r)
    ev(f"  RX pdf={r['eof']} len={r['len']} crc_ok={crc_ok} palabras={[hex(w) for w in words]}")
    rep["lecturas"].append({"name": name, "tx": ok, "pdf": r["eof"], "len": r["len"], "crc_ok": crc_ok,
                            "words": [hex(w) for w in words]})
    if name.startswith("ROUTER_CS_0") and len(words) > 3:
        cs0 = words[3]
        ev(f"  ROUTER_CS_0 = {cs0:#010x}: vendor {cs0 & 0xffff:#06x} device {cs0 >> 16:#06x} "
           f"(ADT acio0 vid-did = {dt[ACIO]._properties.get('vid-did', 0):#010x})")
        rep["router_cs0"] = hex(cs0)
    save()
pump()
rep["t1"] = time.time(); save(); ev("fin")
