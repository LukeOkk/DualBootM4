#!/usr/bin/env python3
"""USB4 paso 13 (solo lectura): estado que dejó Windows en el túnel tras un 0x7B (M7). NVMe (BAR0, ECAM, MSI/MSI-X),
puentes, DART (error, TTBR, TCR) y MSIMAP. No imprime Identify ni números de serie.
Uso (cwd=proxyclient): python usb4_p13_forense.py SALIDA_DIR"""
import json, os, sys
from aura.j773g_readonly import connect
out = sys.argv[1]; os.makedirs(out, exist_ok=True)
p, u = connect(); P0, CFG, DART, BAR, SID = 0x404020000, 0x1c50000000, 0x404000000, 0xa00100000, 1
r = p.read32; rep = {}
rep["enlace_208"] = hex(r(P0 + 0x208)); print("port0+0x208", rep["enlace_208"], flush=True)
if not r(P0 + 0x208) & 1: print("sin enlace: paro"); json.dump(rep, open(os.path.join(out, "forense.json"), "w")); sys.exit(2)
def cfg(b, d, f, o): return r(CFG + (b << 20) + (d << 15) + (f << 12) + o)
for b in range(4):
    base = {k: hex(cfg(b, 0, 0, o)) for k, o in (("id", 0), ("cmd_sts", 4), ("clase", 8), ("bus", 0x18), ("ventana", 0x20), ("bar0", 0x10), ("bar1", 0x14))}
    caps = {}; ptr = cfg(b, 0, 0, 0x34) & 0xfc; n = 0
    while ptr and n < 16:
        w = cfg(b, 0, 0, ptr); cid = w & 0xff; caps[hex(cid)] = {"off": hex(ptr), "w0": hex(w)}
        if cid == 0x10: caps[hex(cid)].update(devctl_sts=hex(cfg(b, 0, 0, ptr + 8)), lnk=hex(cfg(b, 0, 0, ptr + 0x10)))
        if cid == 0x05: caps[hex(cid)].update(addr=hex(cfg(b, 0, 0, ptr + 4)), w2=hex(cfg(b, 0, 0, ptr + 8)), w3=hex(cfg(b, 0, 0, ptr + 0xc)))
        if cid == 0x11: caps[hex(cid)].update(tabla=hex(cfg(b, 0, 0, ptr + 4)), pba=hex(cfg(b, 0, 0, ptr + 8)))
        ptr = (w >> 8) & 0xfc; n += 1
    base["caps"] = caps; rep[f"{b:02x}:00.0"] = base; print(f"{b:02x}:00.0", base, flush=True)
nv = {k: hex(r(BAR + o)) for k, o in (("cap_lo", 0), ("cap_hi", 4), ("vs", 8), ("intms", 0xc), ("cc", 0x14), ("csts", 0x1c), ("aqa", 0x24), ("asq_lo", 0x28), ("asq_hi", 0x2c), ("acq_lo", 0x30), ("acq_hi", 0x34))}
rep["nvme"] = nv; print("NVMe", nv, flush=True)
mx = rep["03:00.0"]["caps"].get("0x11")
if mx:
    t = int(mx["tabla"], 16); off = t & ~7; bir = t & 7; ctl = int(mx["w0"], 16) >> 16
    rep["msix"] = {"ctl": hex(ctl), "habilitado": bool(ctl & 0x8000), "mascara_global": bool(ctl & 0x4000), "tam": (ctl & 0x7ff) + 1, "bir": bir, "off": hex(off)}
    if bir == 0 and off + 16 * 12 <= 0x4000:
        rep["msix"]["entradas"] = [[hex(r(BAR + off + 16 * i + k)) for k in (0, 4, 8, 12)] for i in range(12)]
    print("MSI-X", rep["msix"], flush=True)
rep["dart"] = {k: hex(r(DART + o)) for k, o in (("error", 0x100), ("err_mask", 0x104), ("err_addr_lo", 0x170), ("err_addr_hi", 0x174), ("tcr", 0x1000 + 4 * SID), ("ttbr", 0x1400 + 4 * SID), ("enable0", 0xc00))}
print("DART", rep["dart"], flush=True)
rep["msimap"] = {"0": hex(r(P0 + 0x3800)), "1": hex(r(P0 + 0x3804)), "0x5f": hex(r(P0 + 0x3800 + 4 * 0x5f)), "0x60": hex(r(P0 + 0x3800 + 4 * 0x60))}
rep["port0"] = {k: hex(r(P0 + o)) for k, o in (("msiaddr", 0x168), ("100", 0x100), ("104", 0x104), ("210", 0x210), ("rid2sid0", 0x828))}
print("MSIMAP", rep["msimap"], "port0", rep["port0"], flush=True)
json.dump(rep, open(os.path.join(out, "forense.json"), "w"), indent=1)
print("fin", flush=True)
