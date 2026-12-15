#!/usr/bin/env python3
"""USB4 paso 15 (M7): ¿llegan al AIC las MSI del PCIe-C? El NVMe (03:00.0) completa Get Features (FID 7, sin datos)
con MSI-X vector 0 = (0xfffff000, dato D). Para D en DATOS se desenmascara la línea AIC 1506+D, se lanza la orden y se
mira EVENT/HW_STATE del AIC3 (0x381000000: IRQ_CFG +0x10000, MASK_SET +0x14400, MASK_CLR +0x14600, HW_STATE +0x14800,
EVENT +0x40000). Solo órdenes de administración sin escritura al disco. Uso: python usb4_p15_msi_prueba.py SALIDA [D...]"""
import json, os, struct, sys, time
from aura.j773g_readonly import connect
out = sys.argv[1]; os.makedirs(out, exist_ok=True); DATOS = [int(x, 0) for x in sys.argv[2:]] or [0, 0x60]
p, u0 = connect()
from aura.proxyutils import ProxyUtils
u = ProxyUtils(p); iface = u.iface; r, w = p.read32, p.write32
P0, CFG, BAR, DART = 0x404020000, 0x1c50000000, 0xa00100000, 0x404000000
AIC = 0x381000000; CFGR, MSET, MCLR, HWST, EVT = AIC + 0x10000, AIC + 0x14400, AIC + 0x14600, AIC + 0x14800, AIC + 0x40000
NV = CFG + (3 << 20); rep = {"pruebas": []}
def save(): json.dump(rep, open(os.path.join(out, "msi-prueba.json"), "w"), indent=1)
if not r(P0 + 0x208) & 1 or r(NV) != 0x50181987: print("sin enlace o sin NVMe: paro"); sys.exit(2)
def drena(n=64):
    ev = []
    for _ in range(n):
        e = r(EVT)
        if not e: break
        ev.append(hex(e))
    return ev
rep["eventos_previos"] = drena(); print("eventos previos", rep["eventos_previos"], flush=True)
GCFG = AIC + 0x14; gcfg0 = r(GCFG); rep["aic_config_antes"] = hex(gcfg0); print("AIC CONFIG", hex(gcfg0), flush=True)
TARGET = int(os.environ.get("AIC_TARGET", "1"), 0)
if not gcfg0 & 1: w(GCFG, gcfg0 | 1)
pm = r(NV + 0xfc)
if pm & 3: w(NV + 0xfc, pm & ~3 & 0xffff); time.sleep(0.02)
w(NV + 4, 0x0406)                       # MEM | BM | INTx disable; Status 0 (W1C intacto)
def rdy(v, t=30):
    t0 = time.time() + t
    while time.time() < t0:
        if (r(BAR + 0x1c) & 1) == v: return True
        time.sleep(0.005)
    return False
w(BAR + 0x14, 0); assert rdy(0), "CSTS.RDY no baja"
buf = u.memalign(0x4000, 0x8000); iface.writemem(buf, b"\0" * 0x8000); p.dc_cvac(buf, 0x8000)
ASQ, ACQ, QN = buf, buf + 0x1000, 16
w(BAR + 0x24, ((QN - 1) << 16) | (QN - 1)); w(BAR + 0x28, ASQ & 0xffffffff); w(BAR + 0x2c, ASQ >> 32)
w(BAR + 0x30, ACQ & 0xffffffff); w(BAR + 0x34, ACQ >> 32)
cap = r(NV + 0xd0); w(NV + 0xd0, ((((cap >> 16) | 0x8000) & ~0x4000) << 16) | (cap & 0xffff))
w(BAR + 0x2000, 0xfffff000); w(BAR + 0x2004, 0); w(BAR + 0x2008, 0); w(BAR + 0x200c, 1)   # vector 0 enmascarado hasta la prueba
w(BAR + 0x14, (4 << 20) | (6 << 16) | 1); assert rdy(1), "CSTS.RDY no sube"
print("controlador listo; MSI-X ctl", hex(r(NV + 0xd0) >> 16), flush=True)
tail, head, phase, cid = 0, 0, 1, 0
for D in DATOS:
    line = 1506 + D; wd, bit = line // 32, 1 << (line % 32)
    w(BAR + 0x2008, D); w(BAR + 0x200c, 0)
    t = {"dato": hex(D), "linea": line, "irq_cfg": hex(r(CFGR + 4 * line)), "hw_antes": hex(r(HWST + 4 * wd) & bit)}
    cfg0 = r(CFGR + 4 * line); w(CFGR + 4 * line, (cfg0 & ~0xf) | TARGET); t["irq_cfg_prueba"] = hex(r(CFGR + 4 * line))
    t["eventos_antes"] = drena(); w(MCLR + 4 * wd, bit)
    cid += 1; sqe = struct.pack("<IIQQQQIIIIII", 0x0A | (cid << 16), 0, 0, 0, 0, 0, 0x07, 0, 0, 0, 0, 0)
    iface.writemem(ASQ + 64 * tail, sqe); p.dc_cvac(ASQ + 64 * tail, 64); tail = (tail + 1) % QN; w(BAR + 0x1000, tail)
    t0 = time.time() + 2; cqe = None
    while time.time() < t0:
        a = ACQ + 16 * head; p.dc_ivac(a, 16); d = struct.unpack("<IIII", iface.readmem(a, 16))
        if (d[3] >> 16) & 1 == phase: cqe = d; break
    if cqe:
        head = (head + 1) % QN; phase ^= (head == 0); w(BAR + 0x1004, head)
    time.sleep(0.002)
    t["cqe"] = [hex(x) for x in cqe] if cqe else None
    t["hw_despues"] = hex(r(HWST + 4 * wd) & bit); t["eventos"] = drena()
    t["llego"] = any((int(e, 16) & 0xffff) == line and ((int(e, 16) >> 16) & 0xff) == 1 for e in t["eventos"])
    w(MSET + 4 * wd, bit); w(BAR + 0x200c, 1); w(CFGR + 4 * line, cfg0)
    rep["pruebas"].append(t); save(); print("prueba", t, flush=True)
w(GCFG, gcfg0); rep["aic_config_despues"] = hex(r(GCFG))
rep["dart"] = {"error": hex(r(DART + 0x100)), "addr": hex(r(DART + 0x170) | r(DART + 0x174) << 32)}
w(BAR + 0x14, 0); rdy(0, 5); cap = r(NV + 0xd0); w(NV + 0xd0, (((cap >> 16) & ~0x8000) << 16) | (cap & 0xffff)); w(NV + 4, 0x0400)
print("DART", rep["dart"], "fin", flush=True); save()
