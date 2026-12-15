#!/usr/bin/env python3
"""USB4 paso 2b: SOLO LECTURA tras el reconfig del paso 2 (misma sesión de aura, dominios ya encendidos).
SRAM TEXT/DATA del M3 (hash, ceros, cadenas), registros MxWrap cpu+0x0..0xfc, mailbox +0x100..0x13c,
y al final rc+0xa8 (rc es lo que colgó en el paso 1, por eso va último).
Uso (cwd=proxyclient): python usb4_p2b_leer.py SALIDA_DIR"""
import hashlib, json, os, struct, sys, time
from aura.j773g_readonly import connect

out = sys.argv[1]; os.makedirs(out, exist_ok=True)
rep = {"paso": "usb4-p2b-leer", "t0": time.time()}
def save():
    with open(os.path.join(out, "usb4-p2b.json"), "w") as fh:
        json.dump(rep, fh, indent=1, default=str)
p, u = connect(); dt = u.adt
byname = {d.name: d for d in dt["/arm-io/pmgr"].devices}
pm = {n: hex(p.read32(dt.pmgr_dev_get_addr(byname[n]))) for n in ("ATC0_CIO", "ATC0_CIO_PCIE", "ATC0_CIO_USB")}
rep["pmgr"] = pm; print("pmgr", pm); save()
if any(int(v, 16) & 0xf0 != 0xf0 for v in pm.values()):
    print("dominios apagados: no leo"); save(); sys.exit(2)
cpu = dt["/arm-io/acio-cpu0"].get_reg(1)[0]; mbox = dt["/arm-io/acio-cpu0"].get_reg(0)[0]
rc = dt["/arm-io/acio0"].get_reg(2)[0]
seg = struct.unpack("<8Q", bytes(dt["/arm-io/acio-cpu0/iop-acio0-nub"]._properties["segment-ranges"]))
print("cio_reset", hex(p.read32(0x380780008)))
rep["cpu"] = {hex(o): hex(p.read32(cpu + o)) for o in range(0, 0x100, 4)}; save()
print("cpu:", " ".join(f"{k}={v}" for k, v in rep["cpu"].items() if v != "0x0"))
rep["mbox"] = {hex(o): hex(p.read32(mbox + o)) for o in range(0x100, 0x140, 4)}; save()
print("mbox:", " ".join(f"{k}={v}" for k, v in rep["mbox"].items() if v != "0x0"))
def first(base):
    return [hex(p.read32(base + 4 * i)) for i in range(8)]
rep["text_head"] = first(seg[0]); print("TEXT head", rep["text_head"]); save()
rep["data_head"] = first(seg[4]); print("DATA head", rep["data_head"]); save()
def dump(base, size, fname):
    blob = bytearray()
    for off in range(0, size, 0x4000):
        blob += u.iface.readmem(base + off, 0x4000)
    open(os.path.join(out, fname), "wb").write(blob)
    strs, cur = [], b""
    for b in blob:
        if 32 <= b < 127: cur += bytes([b])
        else:
            if len(cur) >= 10: strs.append(cur.decode())
            cur = b""
    return {"bytes": len(blob), "sha256": hashlib.sha256(blob).hexdigest(), "zeros": blob.count(0),
            "ff": blob.count(0xff), "ncadenas": len(strs), "cadenas": strs[:40]}
rep["text"] = dump(seg[0], seg[2], "acio0-text.bin"); save()
print("TEXT", {k: v for k, v in rep["text"].items() if k != "cadenas"}); print("  ", rep["text"]["cadenas"][:15])
rep["data"] = dump(seg[4], seg[7], "acio0-data.bin"); save()
print("DATA", {k: v for k, v in rep["data"].items() if k != "cadenas"}); print("  ", rep["data"]["cadenas"][:15])
print("I2A_CTRL", hex(p.read32(mbox + 0x114)))
v = p.read32(rc + 0xa8); rep["rc_a8"] = hex(v); print("rc+0xa8", hex(v)); save()
rep["t1"] = time.time(); save(); print("fin")
