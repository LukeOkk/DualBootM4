#!/usr/bin/env python3
"""HDMI paso 2 (J773g): encender en PMGR la(s) puerta(s) del dptx-phy y releerlas.
Única escritura: P_PMGR_POWER_ENABLE(id) (aura: pmgr_set_mode_recursive, enciende padres). No lee el PHY.
Uso (cwd=proxyclient): python hdmi_paso2_encender.py SALIDA.json"""
import json, struct, sys, time
from aura.j773g_readonly import connect
from aura import j773g_probe_hdmi as H

out = sys.argv[1]
rep = {"paso": "hdmi-encender-phy", "t0": time.time(), "etapas": []}
def save(etapa):
    rep["etapas"].append(etapa)
    with open(out, "w") as fh:
        json.dump(rep, fh, indent=1, default=str)

p, u = connect()
adt = H.LiveAdt(u.adt)
gates = H._phy_gates(adt)
devices = adt.prop(H.PMGR, "devices"); ps = adt.prop(H.PMGR, "ps-regs")
records = [d for d, in struct.iter_unpack("48s", devices)]
u8id = records[0][3] != records[1][3]
def rid(d): return d[3] if u8id else struct.unpack_from("<H", d, 26)[0]
def parents(d): return list(d[4:6]) if u8id else list(struct.unpack_from("<HH", d, 4))
def word_addr(d):
    reg, off, _ = struct.unpack_from("<III", ps, 12 * d[11])
    base, size = adt.reg(H.PMGR, reg)
    return base + off + 8 * d[10]
byid = {rid(d): d for d in records}
def chain(i, depth=0, seen=None):
    seen = seen if seen is not None else {}
    d = byid.get(i)
    if d is None or i in seen or depth > 6: return seen
    seen[i] = {"id": i, "name": d[32:].rstrip(b"\0").decode("ascii", "replace"), "flags": d[0],
               "virtual": bool(d[0] & 0x10), "parents": [x for x in parents(d) if x],
               "addr": None if d[0] & 0x10 else word_addr(d)}
    for x in parents(d):
        if x: chain(x, depth + 1, seen)
    return seen
def snapshot(tree):
    o = {}
    for i, n in tree.items():
        w = None if n["addr"] is None else p.read32(n["addr"])
        o[n["name"]] = {"id": i, "addr": None if n["addr"] is None else hex(n["addr"]),
                        "raw": None if w is None else hex(w), "actual": None if w is None else (w >> 4) & 0xf,
                        "target": None if w is None else w & 0xf, "parents": n["parents"]}
    return o

rep["u8id"] = u8id
rep["gates"] = [{"id": g["id"], "name": g["name"], "addr": hex(g["addr"]), "sources": g["sources"]} for g in gates]
tree = {}
for g in gates: chain(g["id"], 0, tree)
rep["antes"] = snapshot(tree); save("antes")
print("antes:", json.dumps(rep["antes"]))
rep["retval"] = {}
for g in gates:
    rv = p.pmgr_power_enable(g["id"])
    rep["retval"][g["name"]] = rv
    print(f"pmgr_power_enable({g['id']}) -> {rv}")
save("orden")
time.sleep(0.2)
rep["despues"] = snapshot(tree)
rep["encendido"] = all(rep["despues"][g["name"]]["actual"] == 0xf for g in gates)
save("despues")
print("despues:", json.dumps(rep["despues"])); print("encendido:", rep["encendido"])
