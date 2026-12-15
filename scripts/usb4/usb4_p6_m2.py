#!/usr/bin/env python3
"""USB4 paso 6 = hito M2 (J773g, acio0): enlace USB4 con la caja y lectura de su router.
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
Uso (cwd=proxyclient): python usb4_p6_m2.py SALIDA_DIR [--cable 0x13]"""
import json, os, struct, sys, time
from aura.j773g_readonly import connect

out = sys.argv[1]; os.makedirs(out, exist_ok=True)
rep = {"paso": "usb4-p6-m2", "t0": time.time(), "eventos": []}
def save(): json.dump(rep, open(os.path.join(out, "usb4-p6.json"), "w"), indent=1, default=str)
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
SW, PORT = 2, 1
rep["m2"] = m2 = {}
ok, cs = rd(0, SW, 0, 0, 8)
if not ok: ev("host CS_0..7:", cs); save(); sys.exit(10)
cs1, cs4 = cs[1], cs[4]
first_cap, up_port, max_port = cs1 & 0xff, (cs1 >> 8) & 0x3f, (cs1 >> 14) & 0x3f
m2["host_cs"] = [hex(w) for w in cs]
ev(f"host CS {m2['host_cs']} first_cap {first_cap:#x} up_port {up_port} max_port {max_port} ver {cs4 >> 24:#x}")
# capacidades del router
caps, off, cap_apple = [], first_cap, None
for _ in range(16):
    if not off: break
    ok, w = rd(0, SW, 0, off, 2)
    if not ok: ev("cap", hex(off), w); break
    cap, vsec, ln = (w[0] >> 8) & 0xff, (w[0] >> 16) & 0xff, (w[0] >> 24) & 0xff
    if cap == 5:
        nxt = (w[0] & 0xff) if ln else (w[1] & 0xffff); size = ln if ln else (w[1] >> 16)
    else:
        nxt, size = w[0] & 0xff, None
    caps.append({"off": hex(off), "cap": hex(cap), "vsec": hex(vsec), "len": size, "w": [hex(x) for x in w]})
    if cap == 5 and vsec == 0 and cap_apple is None: cap_apple = off
    off = nxt if nxt < 0xffff else 0
m2["caps"] = caps; m2["cap_apple"] = hex(cap_apple) if cap_apple else None
ev("caps router", caps); save()
if cap_apple is None: ev("sin VSE de Apple: paro"); save(); sys.exit(11)
ok, vse = rd(0, SW, 0, cap_apple, 4); m2["vse_apple_antes"] = [hex(x) for x in vse] if ok else vse
ev("VSE Apple antes", m2["vse_apple_antes"])
# enumerar el host (tb_switch_configure, USB4, route 0)
cs4_new = (cs4 & ~0xffff) | (0x10 << 8) | (cs4 & 0xff)
ok, r = wr(0, SW, 0, 1, [cs1, 0, 1 << 31, cs4_new]); ev("enumerar host CS_1..4:", ok, r)
ok, cs = rd(0, SW, 0, 0, 8); ev("host CS tras enumerar", [hex(w) for w in cs] if ok else cs)
m2["host_cs_enumerado"] = [hex(w) for w in cs] if ok else cs
# puertos
ports = {}
for pn in range(0, max_port + 1):
    ok, ph = rd(0, PORT, pn, 0, 8)
    if not ok: ports[pn] = {"error": ph}; continue
    t = ph[2] & 0xffffff
    d = {"type": hex(t), "hdr": [hex(x) for x in ph], "first_cap": ph[1] & 0xff, "adp_cs4": hex(ph[4])}
    if t == 1:
        off, pcaps = ph[1] & 0xff, []
        for _ in range(8):
            if not off: break
            ok, w = rd(0, PORT, pn, off, 1)
            if not ok: break
            pcaps.append((off, (w[0] >> 8) & 0xff))
            if (w[0] >> 8) & 0xff == 1: d["cap_phy"] = off
            if (w[0] >> 8) & 0xff == 6: d["cap_usb4"] = off
            off = w[0] & 0xff
        d["caps"] = [(hex(a), hex(b)) for a, b in pcaps]
        if "cap_phy" in d:
            ok, l = rd(0, PORT, pn, d["cap_phy"], 2)
            if ok: d["lane_cs"] = [hex(x) for x in l]; d["estado"] = (l[1] >> 26) & 0xf
    ports[pn] = d
    ev(f"puerto {pn}: {d}")
m2["ports"] = ports; save()
lanes = [pn for pn, d in ports.items() if d.get("type") == "0x1" and "cap_phy" in d]
if not lanes: ev("sin adaptadores de carril"); save(); sys.exit(12)
ev("carriles", lanes)
# desbloquear carriles
for pn in lanes:
    v = int(ports[pn]["adp_cs4"], 16)
    if v >> 31:
        ok, r = wr(0, PORT, pn, 4, [v & ~(1 << 31)])
        ok2, w = rd(0, PORT, pn, 4, 1)
        ev(f"desbloquear puerto {pn}: {ok} {r} -> ADP_CS_4 {[hex(x) for x in w] if ok2 else w}")
drain(0.2); save()
# palabra de cable
if CABLE is None:
    ace = None
    try:
        prev = json.load(open(os.path.join(os.path.dirname(out.rstrip('/')), sorted(
            x for x in os.listdir(os.path.dirname(out.rstrip('/'))) if x.endswith('usb4-p5'))[-1], "usb4-p5.json")))
        ace = prev
    except Exception as e:
        ev("sin paso 5 previo:", e)
    ds = int.from_bytes(bytes.fromhex(ace["regs"]["DATA_STATUS"]["hex"])[:4], "little") if ace else 0
    eudo = int.from_bytes(bytes.fromhex(ace["regs"]["USB4_STATUS"]["hex"])[1:5], "little") if ace else 0
    CABLE = 1
    if (eudo >> 19) & 3: CABLE |= 1 << 2
    spd = (eudo >> 21) & 7
    if spd >= 4: CABLE |= 1 << 11
    elif spd >= 3: CABLE |= 1 << 4
    if ds & 2: CABLE |= 1 << 1
    ev(f"ACE3: data_status {ds:#x} eudo {eudo:#x} -> palabra de cable {CABLE:#x}")
m2["cable"] = hex(CABLE)
t_cable = time.time()
ok, r = wr(0, SW, 0, cap_apple + 1, [CABLE]); ev(f"palabra de cable {CABLE:#x} -> VSE+1: {ok} {r}")
ok, vse = rd(0, SW, 0, cap_apple, 4); ev("VSE Apple después", [hex(x) for x in vse] if ok else vse)
# esperar enlace
lane0 = lanes[0]; cap = ports[lane0]["cap_phy"]; hist = []; last = None
while time.time() - t_cable < 6.0:
    ok, l = rd(0, PORT, lane0, cap, 2, ) if True else None
    if ok:
        st = (l[1] >> 26) & 0xf
        if (st, l[1]) != last:
            hist.append({"t": round(time.time() - t_cable, 3), "cs0": hex(l[0]), "cs1": hex(l[1]), "estado": st})
            ev(f"  t+{time.time() - t_cable:.3f}s puerto {lane0} LANE_ADP_CS_1 {l[1]:#x} estado {st}")
            last = (st, l[1])
        if st == 2: break
    else:
        ev("  lectura carril:", l)
    drain(0.1)
m2["enlace"] = hist; save()
for pn in lanes[1:]:
    ok, l = rd(0, PORT, pn, ports[pn]["cap_phy"], 2)
    ev(f"puerto {pn} LANE_ADP_CS_1 {[hex(x) for x in l] if ok else l}")
if last and last[0] == 2:
    ok, dcs = rd(lane0, SW, 0, 0, 8)
    m2["router_caja"] = [hex(x) for x in dcs] if ok else dcs
    if ok:
        ev(f"ROUTER DE LA CAJA (route {lane0:#x}): CS_0 {dcs[0]:#010x} vendor {dcs[0] & 0xffff:#06x} device {dcs[0] >> 16:#06x}; CS {[hex(x) for x in dcs]}")
    else:
        ev("router de la caja:", dcs)
drain(0.5)
m2["eventos"] = EVENTOS
pump(); rep["t1"] = time.time(); save(); ev("fin")
