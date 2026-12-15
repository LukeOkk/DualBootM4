#!/usr/bin/env python3
"""USB4 paso 14 (casi solo lectura): tras un 0x7B, enciende SOLO la decodificación de memoria del NVMe (Command bit 1;
sin bus master), lee registros, la tabla MSI-X que programó Windows y las primeras entradas de sus colas de
administración en RAM (DW0 de SQ: opcode/CID; CQ entera, 16 B: sin datos de usuario). Restaura Command al final.
Uso (cwd=proxyclient): python usb4_p14_colas.py SALIDA_DIR"""
import json, os, sys
from aura.j773g_readonly import connect
out = sys.argv[1]; os.makedirs(out, exist_ok=True)
p, u = connect(); P0, CFG, BAR = 0x404020000, 0x1c50000000, 0xa00100000
NV = CFG + (3 << 20); r = p.read32; rep = {}
if not r(P0 + 0x208) & 1 or r(NV) != 0x50181987: print("sin enlace o sin NVMe: paro"); sys.exit(2)
cmd0 = r(NV + 4) & 0xffff; rep["cmd_antes"] = hex(cmd0)
pm0 = r(NV + 0xfc); rep["pmcsr_antes"] = hex(pm0)
if (pm0 & 3) and not (pm0 & 8): print("D3 sin No_Soft_Reset: pasar a D0 borraría el estado; paro"); sys.exit(3)
if pm0 & 3:
    p.write32(NV + 0xfc, pm0 & ~3 & 0xffff); import time; time.sleep(0.02); rep["pmcsr_d0"] = hex(r(NV + 0xfc))
p.write32(NV + 4, (cmd0 | 0x2) & ~0x4)  # 32 bits, Status = 0 (W1C intacto)
try:
    nv = {k: r(BAR + o) for k, o in (("cap_lo", 0), ("vs", 8), ("intms", 0xc), ("cc", 0x14), ("csts", 0x1c), ("aqa", 0x24), ("asq_lo", 0x28), ("asq_hi", 0x2c), ("acq_lo", 0x30), ("acq_hi", 0x34))}
    rep["nvme"] = {k: hex(v) for k, v in nv.items()}; print("NVMe", rep["nvme"], flush=True)
    rep["msix"] = [[hex(r(BAR + 0x2000 + 16 * i + k)) for k in (0, 4, 8, 12)] for i in range(12)]
    print("MSI-X", rep["msix"], flush=True)
    rep["doorbells"] = {f"q{q}": [hex(r(BAR + 0x1000 + 8 * q)), hex(r(BAR + 0x1004 + 8 * q))] for q in range(12)}; print("doorbells", rep["doorbells"], flush=True)
    asq = nv["asq_lo"] | nv["asq_hi"] << 32; acq = nv["acq_lo"] | nv["acq_hi"] << 32
    if 0x10000000000 <= asq < 0x10400000000 and 0x10000000000 <= acq < 0x10400000000:
        rep["sq_dw0"] = [hex(r(asq + 64 * i)) for i in range(8)]
        rep["cq"] = [[hex(r(acq + 16 * i + k)) for k in (0, 4, 8, 12)] for i in range(8)]
        print("SQ dw0", rep["sq_dw0"], flush=True); print("CQ", rep["cq"], flush=True)
    else:
        print(f"ASQ {asq:#x} / ACQ {acq:#x} fuera de la DRAM: no leo", flush=True)
finally:
    p.write32(NV + 4, cmd0); p.write32(NV + 0xfc, pm0 & 0xffff); rep["pmcsr_despues"] = hex(r(NV + 0xfc)); rep["cmd_despues"] = hex(r(NV + 4) & 0xffff)
print("Command restaurado", rep["cmd_despues"], flush=True)
json.dump(rep, open(os.path.join(out, "colas.json"), "w"), indent=1)
