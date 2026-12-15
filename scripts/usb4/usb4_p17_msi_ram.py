#!/usr/bin/env python3
"""USB4 paso 17 (M7): ¿genera el NVMe la escritura MSI-X? Vector 0 = (RAM del proxy, dato 0x5a5a00nn): la MSI es una
escritura DMA normal, que pasa por los puentes ASM2464 y el DART identidad y debe aparecer en RAM. Después, vector 0 =
(0xfffff000, dato D), y se mira INTSTAT del puerto (MSI_ERR bit 18, MSI_BAD_DATA bit 19) y el error del DART.
Solo Get Features (FID 7), sin escrituras al disco. Uso: python usb4_p17_msi_ram.py SALIDA"""
import json, os, struct, sys, time
from aura.j773g_readonly import connect
out = sys.argv[1]; os.makedirs(out, exist_ok=True)
p, u0 = connect()
from aura.proxyutils import ProxyUtils
u = ProxyUtils(p); iface = u.iface; r, w = p.read32, p.write32
P0, CFG, BAR, DART = 0x404020000, 0x1c50000000, 0xa00100000, 0x404000000
NV = CFG + (3 << 20); rep = {"pruebas": []}
def save(): json.dump(rep, open(os.path.join(out, "msi-ram.json"), "w"), indent=1)
if not r(P0 + 0x208) & 1 or r(NV) != 0x50181987: print("sin enlace o sin NVMe: paro"); sys.exit(2)
pm = r(NV + 0xfc)
if pm & 3: w(NV + 0xfc, pm & ~3 & 0xffff); time.sleep(0.02)
w(NV + 4, 0x0406)
def rdy(v, t=30):
    t0 = time.time() + t
    while time.time() < t0:
        if (r(BAR + 0x1c) & 1) == v: return True
        time.sleep(0.005)
    return False
w(BAR + 0x14, 0); assert rdy(0), "CSTS.RDY no baja"
buf = u.memalign(0x4000, 0x8000); iface.writemem(buf, b"\0" * 0x8000); p.dc_cvac(buf, 0x8000)
ASQ, ACQ, MSIB, QN = buf, buf + 0x1000, buf + 0x4000, 16
w(BAR + 0x24, ((QN - 1) << 16) | (QN - 1)); w(BAR + 0x28, ASQ & 0xffffffff); w(BAR + 0x2c, ASQ >> 32)
w(BAR + 0x30, ACQ & 0xffffffff); w(BAR + 0x34, ACQ >> 32)
cap = r(NV + 0xd0); w(NV + 0xd0, ((((cap >> 16) | 0x8000) & ~0x4000) << 16) | (cap & 0xffff))
w(BAR + 0x200c, 1)
w(BAR + 0x14, (4 << 20) | (6 << 16) | 1); assert rdy(1), "CSTS.RDY no sube"
rep["msix_ctl"] = hex(r(NV + 0xd0) >> 16); rep["buf"] = hex(buf); print("listo", rep, flush=True)
rep["dart_mask_antes"] = hex(r(DART + 0x4060)); w(DART + 0x4060, 0)   # DART 2.2: máscara de errores en 0x4060
rep["dart_err_en_antes"] = [hex(r(DART + o)) for o in (0x700, 0x704, 0x720)]
w(DART + 0x720, 0xffffffff); w(DART + 0x704, 0xffffffff); w(DART + 0x700, 0xffffffff)
rep["dart_mask"] = hex(r(DART + 0x4060)); print("DART mask", rep["dart_mask_antes"], "->", rep["dart_mask"], flush=True)
rep["sid1_inicial"] = [hex(r(DART + 0x8000 + 0x40 + o)) for o in (0, 4, 8)]
st = r(DART + 0x8000 + 0x40)
if st: w(DART + 0x8000 + 0x40, st)
rep["sid1_inicial_ack"] = hex(r(DART + 0x8000 + 0x40)); print("SID1 inicial", rep["sid1_inicial"], rep["sid1_inicial_ack"], flush=True)
if os.environ.get("DART_MSI", "1") == "1":
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); from dart_msi_bypass import dart_msi_bypass
    rep["bypass"] = dart_msi_bypass(p); print("bypass", rep["bypass"], flush=True)
tail, head, phase, cid = 0, 0, 1, 0
PRUEBAS = [("doorbell", 0xfffff000, 0x60), ("doorbell", 0xfffff000, 0x0), ("ram", MSIB, 0x5a5a0001), ("doorbell", 0xfffff000, 0x61)]
if os.environ.get("P17_SOLO_NOMAP"): PRUEBAS = PRUEBAS[:2]
for kind, addr, data in PRUEBAS:
    w(P0 + 0x100, 0xffffffff)
    w(BAR + 0x2000, addr & 0xffffffff); w(BAR + 0x2004, addr >> 32); w(BAR + 0x2008, data); w(BAR + 0x200c, 0)
    t = {"tipo": kind, "addr": hex(addr), "dato": hex(data), "intstat_antes": hex(r(P0 + 0x100))}
    cid += 1; sqe = struct.pack("<IIQQQQIIIIII", 0x0A | (cid << 16), 0, 0, 0, 0, 0, 0x07, 0, 0, 0, 0, 0)
    iface.writemem(ASQ + 64 * tail, sqe); p.dc_cvac(ASQ + 64 * tail, 64); tail = (tail + 1) % QN; w(BAR + 0x1000, tail)
    t0 = time.time() + 2; cqe = None
    while time.time() < t0:
        a = ACQ + 16 * head; p.dc_ivac(a, 16); d = struct.unpack("<IIII", iface.readmem(a, 16))
        if (d[3] >> 16) & 1 == phase: cqe = d; break
    if cqe:
        head = (head + 1) % QN; phase ^= (head == 0); w(BAR + 0x1004, head)
    time.sleep(0.01)
    t["cqe"] = [hex(x) for x in cqe] if cqe else None
    if kind == "ram":
        p.dc_ivac(addr & ~0x3f, 64); t["ram"] = hex(struct.unpack("<I", iface.readmem(addr, 4))[0])
        t["llego"] = int(t["ram"], 16) == data
    t["intstat"] = hex(r(P0 + 0x100)); t["dart_err"] = hex(r(DART + 0x100))
    t["dart_addr"] = hex(r(DART + 0x170) | r(DART + 0x174) << 32); t["dart_irq_st"] = hex(r(DART + 0x704)); t["dart_exc0"] = hex(r(DART + 0x4000)); t["exc7"] = hex(r(DART + 0x401c)); t["sid255"] = [hex(r(DART + 0x8000 + 0x40 * 255 + o)) for o in (0, 4, 8, 0xc)]; t["dart_sid1"] = [hex(r(DART + 0x8000 + 0x40 * 1 + o)) for o in (0, 4, 8, 0xc)]
    w(DART + 0x704, 0xffffffff)
    for _ in range(3):
        st = r(DART + 0x8000 + 0x40)
        if not st: break
        w(DART + 0x8000 + 0x40, st)
    t["sid1_tras_ack"] = hex(r(DART + 0x8000 + 0x40))
    if t["dart_err"] != "0x0": w(DART + 0x100, int(t["dart_err"], 16))
    w(BAR + 0x200c, 1); rep["pruebas"].append(t); save(); print("prueba", t, flush=True)
w(BAR + 0x14, 0); rdy(0, 5); cap = r(NV + 0xd0); w(NV + 0xd0, (((cap >> 16) & ~0x8000) << 16) | (cap & 0xffff)); w(NV + 4, 0x0400)
w(DART + 0x4060, int(rep["dart_mask_antes"], 16)); [w(DART + o, int(v, 16)) for o, v in zip((0x700, 0x720), (rep["dart_err_en_antes"][0], rep["dart_err_en_antes"][2]))]; print("fin", flush=True); save()
