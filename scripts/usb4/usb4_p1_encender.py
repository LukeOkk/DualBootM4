#!/usr/bin/env python3
"""USB4 paso 1 (J773g, trasero 1 = acio0): encender ATC0_CIO, ATC0_CIO_PCIE y ATC0_CIO_USB y LEER.
Únicas escrituras: P_PMGR_POWER_ENABLE(id) de esos 3 dominios (aura enciende los padres).
Después, todo lectura con guarda de excepciones: SRAM del M3 (TEXT/DATA), rc+0x0c/0xa8, MxWrap
cpu+0x28/0x44/0x48, mailbox, petición de reconfig (pmgr_cio+8) y el pin LSTX del AOP.
No hace el reconfig (eso arranca el M3): eso es el paso 2.
Uso (cwd=proxyclient): python usb4_p1_encender.py SALIDA_DIR"""
import hashlib, json, os, struct, sys, time
from aura.j773g_readonly import connect
from aura.proxy import GUARD

out = sys.argv[1]
os.makedirs(out, exist_ok=True)
rep = {"paso": "usb4-p1-encender", "t0": time.time()}
def save():
    with open(os.path.join(out, "usb4-p1.json"), "w") as fh:
        json.dump(rep, fh, indent=1, default=str)

p, u = connect()
dt = u.adt

# --- todo desde el ADT vivo ---
def reg(path, i):
    a, s = dt[path].get_reg(i)
    return a, s
ACIO, CPU, NUB, PMGR, AOPG = "/arm-io/acio0", "/arm-io/acio-cpu0", "/arm-io/acio-cpu0/iop-acio0-nub", "/arm-io/pmgr", "/arm-io/aop-gpio"
rc = reg(ACIO, 2)[0]          # acio0 reg[2] = "rc" (Linux t8132-usb4.dtsi:56-60, 0x401ac0000)
padapt = reg(ACIO, 5)[0]      # acio0 reg[5] = "pcie-adapter" (0x401e44000)
mbox = reg(CPU, 0)[0]         # acio-cpu0 (iop,mxwrap-acio) reg[0] = mailbox v4 (0x401108000)
cpu = reg(CPU, 1)[0]          # reg[1] = MxWrap CPU (0x401100000)
seg = struct.unpack("<8Q", bytes(dt[NUB]._properties["segment-ranges"]))
TEXT, TEXT_SZ = seg[0], seg[2]          # 0x401000000, 0x100000
DATA, DATA_IOVA, DATA_SZ = seg[4], seg[5], seg[7]   # 0x401080000, 0x10000000, 0x20000
pmgr_regs = [dt[PMGR].get_reg(i) for i in range(len(dt[PMGR].reg))]
# pmgr_cio (Linux t8132-usb4.dtsi:25-37: syscon 0x380780000, cio_reset en +0x8); debe existir en el ADT
pmgr_cio = [a for a, s in pmgr_regs if a == 0x380780000]
assert pmgr_cio, "pmgr no tiene la ventana 0x380780000"
pmgr_cio = pmgr_cio[0]
aopg = reg(AOPG, 0)[0]
nub = dt[NUB]
rep["adt"] = {"rc": hex(rc), "pcie_adapter": hex(padapt), "mbox": hex(mbox), "cpu": hex(cpu),
              "text": [hex(TEXT), hex(TEXT_SZ)], "data": [hex(DATA), hex(DATA_IOVA), hex(DATA_SZ)],
              "pmgr_cio": hex(pmgr_cio), "aop_gpio": hex(aopg),
              "nub": {k: (nub._properties[k] if not isinstance(nub._properties[k], (bytes, bytearray)) else nub._properties[k].hex())
                      for k in ("pre-loaded", "running", "reconfig-firmware", "no-firmware-service", "user-power-managed", "dont-power-on")
                      if k in nub._properties}}

pm = dt[PMGR]
byname = {}
for d in pm.devices:
    byname[d.name] = d
def word_addr(name):
    return dt.pmgr_dev_get_addr(byname[name])
NAMES = ("ATC0_COMMON", "ATC0_USB_AON", "ATC0_USB", "ATC0_CIO", "ATC0_CIO_PCIE", "ATC0_CIO_USB", "ATC0_PCIE")
def snap():
    o = {}
    for n in NAMES:
        a = word_addr(n); w = p.read32(a)
        o[n] = {"id": dt.pmgr_dev_get_id(byname[n]), "addr": hex(a), "raw": hex(w), "actual": (w >> 4) & 0xf, "target": w & 0xf}
    return o
rep["antes"] = snap(); save()
print("antes:", {k: v["raw"] for k, v in rep["antes"].items()})

rep["power_enable"] = {}
for n in ("ATC0_CIO", "ATC0_CIO_PCIE", "ATC0_CIO_USB"):
    i = dt.pmgr_dev_get_id(byname[n])
    rv = p.pmgr_power_enable(i)
    rep["power_enable"][n] = rv
    print(f"pmgr_power_enable({i} {n}) -> {rv}")
time.sleep(0.05)
rep["despues"] = snap(); save()
print("después:", {k: v["raw"] for k, v in rep["despues"].items()})
on = all(rep["despues"][n]["actual"] == 0xf for n in ("ATC0_CIO", "ATC0_CIO_PCIE", "ATC0_CIO_USB"))
rep["encendido"] = on
if not on:
    print("NO encendió: no leo nada de ACIO"); save(); sys.exit(2)

def g32(addr):
    p.set_exc_guard(GUARD.SKIP | GUARD.SILENT)
    try:
        before = p.get_exc_count()
        v = p.read32(addr)
        f = p.get_exc_count() != before
    finally:
        p.set_exc_guard(GUARD.OFF)
    return None if f else v
lect = {}
for name, a in (("rc+0x0c M3_CTRL", rc + 0x0c), ("rc+0xa8 M3_STAT", rc + 0xa8),
                ("cpu+0x28 MXWRAP_CPU_CTRL", cpu + 0x28), ("cpu+0x44 MXWRAP_CPU_STATUS", cpu + 0x44),
                ("cpu+0x48", cpu + 0x48),
                ("mbox+0x110 A2I_CTRL", mbox + 0x110), ("mbox+0x114 I2A_CTRL", mbox + 0x114),
                ("pmgr_cio+0x8 CIO_RESET", pmgr_cio + 0x8),
                ("aop_gpio pin17 (LSTX)", aopg + 17 * 4)):
    v = g32(a)
    lect[name] = None if v is None else hex(v)
    print(f"{name:30s} {a:#x} = {lect[name]}")
rep["lecturas"] = lect; save()

def dump(base, size, fname):
    p.set_exc_guard(GUARD.SKIP | GUARD.SILENT)
    blob = bytearray()
    try:
        before = p.get_exc_count()
        for off in range(0, size, 0x4000):
            blob += u.iface.readmem(base + off, 0x4000)
        f = p.get_exc_count() - before
    finally:
        p.set_exc_guard(GUARD.OFF)
    with open(os.path.join(out, fname), "wb") as fh:
        fh.write(blob)
    zeros = blob.count(0); ffs = blob.count(0xff)
    strs = []
    cur = b""
    for b in blob[:0x40000]:
        if 32 <= b < 127:
            cur += bytes([b])
        else:
            if len(cur) >= 12: strs.append(cur.decode())
            cur = b""
        if len(strs) >= 25: break
    return {"bytes": len(blob), "faults": f, "sha256": hashlib.sha256(blob).hexdigest(), "zeros": zeros, "ff": ffs,
            "head": blob[:64].hex(), "cadenas": strs}
rep["sram_text"] = dump(TEXT, TEXT_SZ, "acio0-text.bin"); save()
print("TEXT:", {k: v for k, v in rep["sram_text"].items() if k != "cadenas"}); print("   ", rep["sram_text"]["cadenas"][:12])
rep["sram_data"] = dump(DATA, DATA_SZ, "acio0-data.bin"); save()
print("DATA:", {k: v for k, v in rep["sram_data"].items() if k != "cadenas"}); print("   ", rep["sram_data"]["cadenas"][:12])
rep["t1"] = time.time(); save()
print("fin")
