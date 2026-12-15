#!/usr/bin/env python3
"""USB4 paso 5 (SOLO LECTURA): estado del ACE3 del trasero 1 (hpm0, acio-parent = acio0) por SPMI.
HECHOS: ADT /arm-io/nub-spmi-a0 (aapl,spmi, gen 3, reg[0] 0x388908000); hpm0 usbc,sn201202x,spmi, reg = esclavo 0xc,
port-location back-middle, acio-parent 81. Protocolo de lectura del SN201202x (Linux tipd/spmi.c:29-135,889-941):
WAKEUP; seleccionar registro = «register zero write» con el número; esperar a que el registro 0 lea ese número;
el registro 0x1f da el tamaño; los datos se leen con «extended read» desde 0x20 en trozos de 16.
Registros (tipd/core.c:55-69, tps6598x.h:228-261): 0x03 MODE, 0x1a STATUS, 0x20 SYSTEM_POWER_STATE, 0x24 USB4_STATUS,
0x3f POWER_STATUS, 0x5f DATA_STATUS (bit0 conexión, bit1 al revés, bit4 USB2, bit5 USB3, bit16 TBT, bit23 USB4 [CD321X]).
No envía ninguna orden 4CC ni escribe registros del ACE3 (la «zero write» solo selecciona el registro a leer).
Uso (cwd=proxyclient): python usb4_p5_ace.py SALIDA_DIR"""
import json, os, struct, sys, time
from aura.j773g_readonly import connect

out = sys.argv[1]; os.makedirs(out, exist_ok=True)
rep = {"paso": "usb4-p5-ace", "t0": time.time(), "regs": {}}
def save(): json.dump(rep, open(os.path.join(out, "usb4-p5.json"), "w"), indent=1, default=str)
p, u0 = connect(); dt = u0.adt
BUS, HPM = "/arm-io/nub-spmi-a0", "/arm-io/nub-spmi-a0/hpm0"
slave = struct.unpack("<I", bytes(dt[HPM]._properties["reg"])[:4])[0]
print(f"bus {dt[BUS].get_reg(0)[0]:#x} gen {dt[BUS]._properties.get('gen')} esclavo hpm0 {slave:#x}", flush=True)
from aura.proxyutils import ProxyUtils
u = ProxyUtils(p)
from aura.hw.spmi import SPMI
s = SPMI(u, BUS)
rep["slave"] = slave
def sel(reg, tmo=0.1):
    s.write_zero(slave, reg)
    t = time.time() + tmo
    while time.time() < t:
        v = s.read_reg(slave, 0)
        if v == reg: return True, v
    return False, v
def rd(reg, maxlen=0x40):
    ok, v = sel(reg)
    if not ok: return {"error": f"selección sin confirmar (reg0={v:#x})"}
    size = s.read_reg(slave, 0x1f)
    n = min(size, maxlen); data = b""; off = 0x20
    while len(data) < n:
        ln = min(16, n - len(data)); data += s.read_ext(slave, off, ln); off += ln
    return {"size": size, "hex": data.hex()}
try:
    s.wakeup(slave)
except Exception as e:
    print("WAKEUP:", e, flush=True); rep["wakeup_error"] = str(e)
t = time.time() + 0.5
while time.time() < t:
    ok, v = sel(0x03, 0.005)
    if ok and s.read_reg(slave, 0x1f): break
for reg, name in ((0x03, "MODE"), (0x1a, "STATUS"), (0x20, "SYSTEM_POWER_STATE"), (0x3f, "POWER_STATUS"),
                  (0x5f, "DATA_STATUS"), (0x24, "USB4_STATUS")):
    try:
        r = rd(reg)
    except Exception as e:
        r = {"error": str(e)}
    rep["regs"][name] = r; save()
    txt = r.get("hex", "")
    if name == "MODE" and txt: txt += f" ({bytes.fromhex(txt)[:4].decode('ascii', 'replace')!r})"
    print(f"{name} (0x{reg:02x}): {r.get('error') or ('size ' + str(r['size']) + ' ' + txt)}", flush=True)
ds = rep["regs"].get("DATA_STATUS", {}).get("hex")
if ds:
    v = int.from_bytes(bytes.fromhex(ds)[:4], "little")
    bits = {0: "conexión", 1: "al_revés", 2: "cable_activo", 4: "USB2", 5: "USB3", 7: "rol_datos", 8: "DP",
            16: "TBT", 20: "entrenando", 22: "cable_activo_cd321x", 23: "USB4"}
    rep["data_status"] = {"valor": hex(v), "bits": [n for b, n in bits.items() if v >> b & 1]}
    print("DATA_STATUS", rep["data_status"], flush=True)
st = rep["regs"].get("STATUS", {}).get("hex")
if st:
    v = int.from_bytes(bytes.fromhex(st)[:4], "little")
    rep["status"] = {"valor": hex(v), "plug_present": bool(v & 1), "conn_state": (v >> 1) & 7, "plug_upside_down": bool(v >> 4 & 1),
                     "port_role_source": bool(v >> 5 & 1), "data_role_host": bool(v >> 6 & 1)}
    print("STATUS", rep["status"], flush=True)
rep["t1"] = time.time(); save()
