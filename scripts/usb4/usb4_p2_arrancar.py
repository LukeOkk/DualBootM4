#!/usr/bin/env python3
"""USB4 paso 2 (J773g, acio0 = trasero 1): reconfig de CIO (arranca el M3 desde su SRAM precargada),
RTKit, LSTX y espera de «firmware listo». Reimplementación de HECHOS de Linux (aurora-linux 38a7210):
  - T8132 = t6000-cio-reset: pmgr_cio(0x380780000)+0x8; INIT_REQ(port)=BIT(port), BUSY=BIT(16+port);
    esperar !BUSY, escribir REQ, esperar !BUSY, 100 µs/100 ms   (drivers/reset/reset-apple-cio.c:172-210,
    t8132-usb4.dtsi:25-37; este archivo es GPL-2.0-only OR MIT)
  - T8132: skip_run (no se escribe RUN en MxWrap), lstx_after_boot, strict_fw_ready
    (drivers/thunderbolt/apple.c:298-312)
  - rc NO se toca antes del reconfig: en el paso 1 rc+0x0c dio «Exception: SYNC» y colgó el proxy.
  - búferes RTKit preasignados por el firmware en SRAM: iova>=0x10000000 -> SRAM DATA; se responde
    con el mismo mensaje (apple.c:411,1717-1751; drivers/soc/apple/rtkit.c:708-830)
  - LSTX: rc+0x0c = ENABLE(bit1) [| LEVEL(bit0) solo si estaba alto; en frío bajo] y pin AOP 17 a la
    función 1 (apple.c:135-138,3920-3945; t8132-usb4.dtsi:20-21,64-66)
  - firmware listo: rc+0xa8, estado = bits 30:24 == 1; bit 31 = assert con código 23:0; 500 ms
    (apple.c:139-143,4364-4380)
Uso (cwd=proxyclient): python usb4_p2_arrancar.py SALIDA_DIR [--sin-lstx]"""
import json, os, struct, sys, time
from aura.j773g_readonly import connect

out = sys.argv[1]
SIN_LSTX = "--sin-lstx" in sys.argv
os.makedirs(out, exist_ok=True)
rep = {"paso": "usb4-p2-arrancar", "t0": time.time(), "eventos": []}
def save():
    with open(os.path.join(out, "usb4-p2.json"), "w") as fh:
        json.dump(rep, fh, indent=1, default=str)
def ev(*a):
    s = " ".join(str(x) for x in a)
    print(s, flush=True)
    rep["eventos"].append([round(time.time() - rep["t0"], 4), s])

p, u = connect()
dt = u.adt
ACIO, CPU, NUB, PMGR, AOPG = "/arm-io/acio0", "/arm-io/acio-cpu0", "/arm-io/acio-cpu0/iop-acio0-nub", "/arm-io/pmgr", "/arm-io/aop-gpio"
rc = dt[ACIO].get_reg(2)[0]
mbox = dt[CPU].get_reg(0)[0]
cpu = dt[CPU].get_reg(1)[0]
seg = struct.unpack("<8Q", bytes(dt[NUB]._properties["segment-ranges"]))
DATA, DATA_IOVA, DATA_SZ = seg[4], seg[5], seg[7]
pmgr_cio = [a for a, s in (dt[PMGR].get_reg(i) for i in range(len(dt[PMGR].reg))) if a == 0x380780000][0]
aopg = dt[AOPG].get_reg(0)[0]
PORT = 0   # acio0: resets = <&cio_reset 0>
byname = {d.name: d for d in dt[PMGR].devices}

# --- 1. dominios (idempotente) ---
for n in ("ATC0_CIO", "ATC0_CIO_PCIE", "ATC0_CIO_USB"):
    i = dt.pmgr_dev_get_id(byname[n])
    rv = p.pmgr_power_enable(i)
    w = p.read32(dt.pmgr_dev_get_addr(byname[n]))
    ev(f"pmgr {n}({i}) rv={rv} word={w:#x}")
    if (w >> 4) & 0xf != 0xf:
        ev("dominio no encendido: paro"); save(); sys.exit(2)
# --- 1b. PCIe del túnel (Linux apple.c:4209-4258, pmgr-pwrstate.c:876-962): ATC0_PCIE (+ ATC0_USB_AON, padre de
#     AUSB0_AONPCIE-V, power-gate 348 de apciec0 en el ADT) encendidos y pulso de reset de ATC0_PCIE antes del M3 ---
if "--sin-pcie" not in sys.argv:
    for n in ("ATC0_USB_AON", "ATC0_PCIE"):
        i = dt.pmgr_dev_get_id(byname[n]); rv = p.pmgr_power_enable(i)
        w = p.read32(dt.pmgr_dev_get_addr(byname[n])); ev(f"pmgr {n}({i}) rv={rv} word={w:#x}")
        if (w >> 4) & 0xf != 0xf: ev("dominio no encendido: paro"); save(); sys.exit(2)
    ps = dt.pmgr_dev_get_addr(byname["ATC0_PCIE"])
    p.write32(ps, p.read32(ps) | (1 << 10))                       # DEV_DISABLE
    t = time.time() + 0.005
    while p.read32(ps) & (1 << 11) and time.time() < t: pass      # BUSY
    b = p.read32(ps)
    p.write32(ps, b | (1 << 31)); time.sleep(0.00002)             # RESET 20 us
    p.write32(ps, p.read32(ps) & ~(1 << 31))
    p.write32(ps, p.read32(ps) & ~(1 << 10))
    ev(f"reset ATC0_PCIE: busy-wait {b:#x} -> {p.read32(ps):#x}")
save()

# --- 2. reconfig ---
RESET = pmgr_cio + 0x8
REQ, BUSY = 1 << PORT, 1 << (16 + PORT)
def poll(addr, cond, timeout, step=0.0001):
    t = time.time() + timeout
    while True:
        v = p.read32(addr)
        if cond(v): return v, True
        if time.time() > t: return v, False
        time.sleep(step)
v = p.read32(RESET); ev(f"cio_reset antes {v:#x}")
v, ok = poll(RESET, lambda x: not (x & BUSY), 0.1)
if not ok: ev(f"aviso: BUSY antes de la petición ({v:#x})")
p.write32(RESET, REQ); ev(f"cio_reset <- {REQ:#x}")
t0 = time.time()
v, ok = poll(RESET, lambda x: not (x & BUSY), 0.1)
ev(f"cio_reset después {v:#x} ok={ok} en {1000*(time.time()-t0):.1f} ms")
rep["reconfig"] = {"ok": ok, "val": hex(v)}; save()
if not ok:
    ev("reconfig sin completar: no toco ACIO"); sys.exit(3)

# --- 3. RTKit por el mailbox v4 (A2I 0x800/0x808, I2A 0x830/0x838, CTRL 0x110/0x114) ---
A2I_CTRL, I2A_CTRL = mbox + 0x110, mbox + 0x114
EMPTY, FULL = 1 << 17, 1 << 16
ev(f"MxWrap cpu+0x28={p.read32(cpu + 0x28):#x} cpu+0x44={p.read32(cpu + 0x44):#x} A2I_CTRL={p.read32(A2I_CTRL):#x} I2A_CTRL={p.read32(I2A_CTRL):#x}")
save()
def recv():
    if p.read32(I2A_CTRL) & EMPTY: return None
    m0 = p.read64(mbox + 0x830); m1 = p.read64(mbox + 0x838)
    return m0, m1 & 0xff
def send(ep, m0):
    t = time.time() + 0.2
    while p.read32(A2I_CTRL) & FULL:
        if time.time() > t: raise TimeoutError("A2I lleno")
    p.write64(mbox + 0x800, m0); p.write64(mbox + 0x808, ep)
def typ(m0): return (m0 >> 52) & 0xff
def sram(iova, size):
    if not (DATA_IOVA <= iova and iova + size <= DATA_IOVA + DATA_SZ): return None
    return u.iface.readmem(DATA + iova - DATA_IOVA, size)
EPN = {0: "mgmt", 1: "crashlog", 2: "syslog", 3: "debug", 4: "ioreport", 8: "oslog", 0xa: "tracekit"}
st = {"eps": [], "iop": None, "ap": None, "syslog": None, "bufs": {}, "crash": False}
logs = []
def handle(m0, ep):
    t = typ(m0)
    if ep == 0:
        if t == 1:   # HELLO
            mn, mx = m0 & 0xffff, (m0 >> 16) & 0xffff
            ver = min(mx, 12)
            ev(f"HELLO versiones {mn}..{mx} -> {ver}")
            send(0, (2 << 52) | (ver << 16) | ver)
        elif t == 8:  # EPMAP
            base, last, bm = (m0 >> 32) & 7, (m0 >> 51) & 1, m0 & 0xffffffff
            for i in range(32):
                if bm & (1 << i): st["eps"].append(32 * base + i)
            send(0, (8 << 52) | (last << 51) | (base << 32) | (0 if last else 1))
            if last:
                ev("EPMAP " + ", ".join(f"{e:#x}" for e in st["eps"]))
                for e in st["eps"]:
                    if e in (1, 2, 3, 4, 8, 0xa):
                        send(0, (5 << 52) | (e << 32) | 2)   # START_EP, flag 2
                # Linux rtkit: tras el EPMAP espera el IOP power ON y entonces pide el AP ON
        elif t == 7:
            st["iop"] = m0 & 0xffff; ev(f"IOP power {st['iop']:#x}")
            if st["iop"] == 0x20 and not st.get("ap_sent"):
                st["ap_sent"] = True; send(0, (0xb << 52) | 0x20)   # AP power ON
        elif t == 0xb:
            st["ap"] = m0 & 0xffff; ev(f"AP power {st['ap']:#x}")
        else:
            ev(f"mgmt tipo {t:#x} {m0:#018x}")
        return
    name = EPN.get(ep, f"ep{ep:#x}")
    if ep in (1, 2, 4) and t == 1:   # petición de búfer: SIZE 51:44 (páginas), IOVA 43:0
        size, iova = ((m0 >> 44) & 0xff) << 12, m0 & ((1 << 44) - 1)
        st["bufs"][name] = [hex(iova), hex(size), sram(iova, 4) is not None]
        ev(f"{name}: búfer {iova:#x} +{size:#x} (en SRAM: {sram(iova, 4) is not None})")
        send(ep, m0)                 # preasignado: se devuelve igual
        return
    if ep == 8 and t == 1:
        ev(f"oslog: búfer {m0:#018x} (eco)"); send(ep, m0); return
    if ep == 2 and t == 8:
        st["syslog"] = {"count": m0 & 0xffff, "entry": (m0 >> 24) & 0xffff}
        ev(f"syslog init {st['syslog']}"); send(ep, m0); return
    if ep == 2 and t == 5:
        idx = m0 & 0xff
        b = st["bufs"].get("syslog"); txt = "?"
        if b and st["syslog"]:
            stride = 0x20 + st["syslog"]["entry"]
            raw = sram(int(b[0], 16) + idx * stride, stride)
            if raw:
                ctx = raw[8:32].split(b"\0")[0].decode("ascii", "replace")
                msg = raw[32:].split(b"\0")[0].decode("ascii", "replace").rstrip()
                txt = f"[{ctx}] {msg}"
        logs.append(txt); ev(f"syslog {txt}")
        send(ep, m0); return
    if ep == 1:
        st["crash"] = True; ev(f"CRASHLOG {m0:#018x}"); return
    ev(f"{name} tipo {t:#x} {m0:#018x} (eco)"); send(ep, m0)

def pump(cond, timeout):
    t = time.time() + timeout
    while time.time() < t:
        m = recv()
        if m:
            handle(*m); save()
            if cond(): return True
        elif cond():
            return True
        else:
            time.sleep(0.001)
    return cond()
ok = pump(lambda: st["iop"] == 0x20 and st["ap"] == 0x20, 2.5)
if not ok and not st["eps"]:
    ev("sin HELLO en 2,5 s: envío SET_IOP_POWER 0x220 (wake)")
    send(0, (6 << 52) | 0x220)
    ok = pump(lambda: st["iop"] == 0x20 and st["ap"] == 0x20, 4.0)
rep["rtkit"] = {"ok": ok, **{k: v for k, v in st.items()}}; save()
ev(f"RTKit ok={ok} iop={st['iop']} ap={st['ap']}")
if not ok:
    ev("RTKit no arrancó"); rep["syslog"] = logs; save(); sys.exit(4)

# --- 4. LSTX ---
pin = aopg + 17 * 4
w = p.read32(pin); ev(f"AOP pin17 antes {w:#x} (PERIPH={(w >> 5) & 3})")
rep["lstx"] = {"pin_antes": hex(w)}
if not SIN_LSTX:
    p.write32(rc + 0x0c, 0x2); ev("rc+0x0c <- 0x2 (LSTX ENABLE, nivel bajo)")
    if (w >> 5) & 3 != 1:
        nw = (w & ~(3 << 5)) | (1 << 5) | (1 << 9)   # PERIPH=1 | INPUT_ENABLE (pinctrl-apple-gpio)
        p.write32(pin, nw); ev(f"AOP pin17 <- {nw:#x}")
    rep["lstx"]["pin_despues"] = hex(p.read32(pin))
save()

# --- 5. firmware listo ---
t0 = time.time(); state = None
while time.time() - t0 < 0.5:
    pump(lambda: False, 0.005)
    state = p.read32(rc + 0xa8)
    if state & (1 << 31) or ((state >> 24) & 0x7f) == 1: break
ev(f"rc+0xa8 = {state:#x} en {1000*(time.time()-t0):.0f} ms")
ready = bool(state is not None and not (state & (1 << 31)) and ((state >> 24) & 0x7f) == 1)
if state & (1 << 31): ev(f"ASSERT del firmware, código {state & 0xffffff:#08x}")
rep["fw_ready"] = {"ok": ready, "state": hex(state)}
if ready and "--sin-pcie" not in sys.argv:
    # apple,tunable-pcie-adapter tras el firmware listo (apple.c:4385-4388); ADT acio0 pcie_adapter_regs_tunables:
    # reg[5] (pcie-adapter) + 0x1008, máscara 0x6, valor 0x6
    pa = dt[ACIO].get_reg(5)[0]
    v = p.read32(pa + 0x1008); p.write32(pa + 0x1008, (v & ~6) | 6)
    ev(f"pcie-adapter {pa:#x}+0x1008: {v:#x} -> {p.read32(pa + 0x1008):#x}")
pump(lambda: False, 1.0)   # vaciar syslog
rep["syslog"] = logs
rep["final"] = {"rc+0x0c": hex(p.read32(rc + 0x0c)), "rc+0xa8": hex(p.read32(rc + 0xa8)),
                "cpu+0x44": hex(p.read32(cpu + 0x44))}
ev("final", rep["final"])
rep["t1"] = time.time(); save()
sys.exit(0 if ready else 5)
