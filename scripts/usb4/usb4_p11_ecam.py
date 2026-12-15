#!/usr/bin/env python3
"""USB4 paso 11 (solo lectura de config): ¿el ECAM de apciec0 tolera dispositivos/funciones/buses ausentes?
Lee, de menos a más arriesgado, VID/DID de BDF que no existen tras el paso 8. Imprime ANTES de cada lectura (si hay SError
el último 'leo' dice cuál fue). Uso (cwd=proxyclient): python usb4_p11_ecam.py SALIDA_DIR"""
import json, os, sys, time
from aura.j773g_readonly import connect
out = sys.argv[1]; os.makedirs(out, exist_ok=True)
p, u = connect(); CFG, P0 = 0x1c50000000, 0x404020000
if not p.read32(P0 + 0x208) & 1: print("sin enlace PCIe-C"); sys.exit(2)
res = {}
def rd(b, d, f, why):
    print(f"leo {b:02x}:{d:02x}.{f} ({why})", flush=True)
    t = time.time(); v = p.read32(CFG + (b << 20) + (d << 15) + (f << 12)); dt = time.time() - t
    res[f"{b:02x}:{d:02x}.{f}"] = {"v": hex(v), "ms": round(dt * 1000, 1), "por": why}
    print(f"   = {v:#010x} en {dt * 1000:.1f} ms", flush=True)
    json.dump(res, open(os.path.join(out, "ecam.json"), "w"), indent=1)
for b, d, f, why in ((3, 0, 1, "función 1 del NVMe"), (3, 0, 7, "función 7 del NVMe"), (2, 1, 0, "bus interno del switch, dev 1"),
                     (1, 0, 1, "función 1 del switch up"), (0, 0, 1, "función 1 del root port"),
                     (3, 1, 0, "dev 1 tras el puerto de bajada (enlace)"), (1, 1, 0, "dev 1 tras el root port (enlace)"),
                     (0, 1, 0, "dev 1 del bus raíz"), (0, 31, 0, "dev 31 del bus raíz"),
                     (4, 0, 0, "bus 4 (sin puente que lo cubra)"), (0x80, 0, 0, "bus 0x80 (límite de bus-range)")):
    rd(b, d, f, why)
print("fin", flush=True)
