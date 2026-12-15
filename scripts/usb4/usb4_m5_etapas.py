#!/usr/bin/env python3
"""M5: etapas del servicio C de aura (P_HV_WINDOWS_J773G_USB4 = 0xc93) una a una, hasta HASTA (por defecto nvme-check),
y lectura del registro U4NV. Uso (cwd=proxyclient): python usb4_m5_etapas.py SALIDA_DIR [HASTA]"""
import json, os, struct, sys, time, zlib
from aura.j773g_readonly import connect
out = sys.argv[1]; hasta = sys.argv[2] if len(sys.argv) > 2 else "nvme-check"; os.makedirs(out, exist_ok=True)
STEPS = ("status", "pmgr", "ace3", "phy", "acio", "nhi", "host", "link", "pciec", "ecam", "nvme-check", "record")
p, u = connect(); dev = p.iface.dev; dev.timeout = 150
def u4(i): return p.request(0xc93, i, signed=True)
res = {"etapas": []}
def guarda(): json.dump(res, open(os.path.join(out, "m5.json"), "w"), indent=1)
r0 = u4(0); print(f"status = {r0}", flush=True); res["status0"] = r0; guarda()
for i in range(1, STEPS.index(hasta) + 1):
    print(f"etapa {i} {STEPS[i]} ...", flush=True)
    t = time.time(); r = u4(i); dt = time.time() - t
    print(f"   = {r} en {dt:.2f} s", flush=True)
    res["etapas"].append({"i": i, "nombre": STEPS[i], "rc": r, "s": round(dt, 2)}); guarda()
    if r != i: print(f"PARO en {STEPS[i]}: rc {r}", flush=True); sys.exit(1)
if hasta == "nvme-check":
    a = u4(11); print(f"record -> {a:#x}" if a > 0 else f"record -> {a}", flush=True)
    if a > 0:
        raw = p.iface.readmem(a, 48); f = struct.unpack("<IHHQIHHQQII", raw)
        ok = f[:-1] == (0x564e3455, 1, 48, 0xa00100000, 0x4000, 0x300, 7, 0x1c50000000, 0x404000000, 1) and \
             f[-1] == zlib.crc32(raw[:44] + bytes(4))
        res["registro"] = {"hex": raw.hex(), "ok": ok}; print(f"registro {raw.hex()} ok={ok}", flush=True)
    res["ecam_03"] = hex(p.read32(0x1c50000000 + (3 << 20))); res["enlace"] = hex(p.read32(0x404020000 + 0x208))
    print(f"ECAM 03:00.0 {res['ecam_03']}  port0+0x208 {res['enlace']}", flush=True); guarda()
print("fin", flush=True)
