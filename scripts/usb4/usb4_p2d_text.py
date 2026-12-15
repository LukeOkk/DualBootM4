#!/usr/bin/env python3
"""USB4 paso 2d: dominios + reconfig (como el paso 2) y copia de la SRAM TEXT y DATA del M3 por memcpy32 a DRAM.
Sin RTKit ni LSTX. La imagen es firmware de Apple: se queda en el portátil.
Uso (cwd=proxyclient): python usb4_p2d_text.py SALIDA_DIR"""
import hashlib, json, os, struct, sys, time
from aura.j773g_readonly import connect
out = sys.argv[1]; os.makedirs(out, exist_ok=True)
p, u = connect(); dt = u.adt
byname = {d.name: d for d in dt["/arm-io/pmgr"].devices}
FRESH = p.read32(dt.pmgr_dev_get_addr(byname["ATC0_CIO"])) & 0xf0 == 0  # dominio apagado = arranque limpio
print("arranque limpio:", FRESH)
for n in ("ATC0_CIO", "ATC0_CIO_PCIE", "ATC0_CIO_USB"):
    p.pmgr_power_enable(dt.pmgr_dev_get_id(byname[n]))
    w = p.read32(dt.pmgr_dev_get_addr(byname[n])); print(n, hex(w))
    assert (w >> 4) & 0xf == 0xf
cpu = dt["/arm-io/acio-cpu0"].get_reg(1)[0]
seg = struct.unpack("<8Q", bytes(dt["/arm-io/acio-cpu0/iop-acio0-nub"]._properties["segment-ranges"]))
R = 0x380780008
SKIP = (not FRESH) and (p.read32(cpu + 0x28) & 0x10 != 0)  # MxWrap sin reloj antes del reconfig: no leer en limpio
print("cio_reset", hex(p.read32(R)), "RUN ya activo:", SKIP)
t = time.time()
if not SKIP: p.write32(R, 1)
while not SKIP and p.read32(R) & (1 << 16):
    assert time.time() - t < 0.1
print("reconfig ok", hex(p.read32(R)))
time.sleep(0.5)
rep = {"cpu": [{hex(o): hex(p.read32(cpu + o)) for o in range(0x0, 0x100, 4)} for _ in range(3)]}
# segment-ranges: (phys, iova, iova, flags<<32|tamaño): TEXT 0x401000000 +0x2c000 (FAR 0x401040000 = fuera)
for name, base, size in (("text", seg[0], seg[3] & 0xffffffff), ("data", seg[4], seg[7] & 0xffffffff)):
    buf = p.malloc(size); p.memcpy32(buf, base, size); blob = u.iface.readmem(buf, size); p.free(buf)
    open(os.path.join(out, f"acio0-{name}.bin"), "wb").write(blob)
    rep[name] = {"sha256": hashlib.sha256(blob).hexdigest(), "zeros": blob.count(0)}
    print(name, rep[name])
rep["cpu_after"] = {hex(o): hex(p.read32(cpu + o)) for o in range(0x0, 0x100, 4)}
json.dump(rep, open(os.path.join(out, "usb4-p2d.json"), "w"), indent=1)
print("cpu+0x64:", [m["0x64"] for m in rep["cpu"]], rep["cpu_after"]["0x64"])
