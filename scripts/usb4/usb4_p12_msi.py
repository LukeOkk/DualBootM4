#!/usr/bin/env python3
"""USB4 paso 12 (M7): MSI del PCIe-C para Windows. Con t8132-pciec (msimap_by_vector) el dato d de una MSI va a
MSIMAP[d] y la línea AIC es 1506 + destino. El servicio C deja MSIMAP[0x60..0x7f] = EN|i; aquí se añade la
identidad 0..0x5f para que las MSI de PCI1 caigan en el banco que AicHal (Glass) ya registra: AIC [1506, 1602),
doorbell 0xfffff000, data base 0. Uso (cwd=proxyclient): python usb4_p12_msi.py SALIDA_DIR"""
import json, os, sys
from aura.j773g_readonly import connect
out = sys.argv[1]; os.makedirs(out, exist_ok=True)
p, u = connect(); P0 = 0x404020000
if not p.read32(P0 + 0x208) & 1: print("sin enlace PCIe-C: no toco nada"); sys.exit(2)
rep = {"msiaddr": hex(p.read32(P0 + 0x168)), "msiaddr_hi": hex(p.read32(P0 + 0x16c))}
if rep["msiaddr"] != "0xfffff000" or rep["msiaddr_hi"] != "0x0": print("MSIADDR inesperado", rep); sys.exit(3)
DESPL = int(os.environ.get("MSI_DESPL", "0"), 0)        # 0x60: dato d -> destino 0x60 + d (AIC 1602 + d; shim del HV)
want = {i: (1 << 31) | ((i + DESPL) if i < 0x20 or not DESPL else i) for i in range(0x80)}
if DESPL: want.update({i: (1 << 31) | i for i in range(0x60, 0x80)})
for i in range(0x60): p.write32(P0 + 0x3800 + 4 * i, want[i])
bad = [i for i in range(0x80) if p.read32(P0 + 0x3800 + 4 * i) != want[i]]
rep["despl"] = hex(DESPL)
rep["msicfg"] = hex(p.read32(P0 + 0x124))
if os.environ.get("DART_MSI", "1") == "1":     # streams 253/255 del DART en bypass: las MSI del puerto hacia el AIC
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); from dart_msi_bypass import dart_msi_bypass
    rep["dart_msi"] = dart_msi_bypass(p)
    if not rep["dart_msi"]["ok"]: bad = bad + ["dart_msi"]
if os.environ.get("INTR2AXI", "1") == "1":     # como Linux al final del set-up: ENABLE (no se puede releer; +0x84 completa)
    p.write32(0x404028000 + 0x80, 1); rep["intr2axi_84"] = hex(p.read32(0x404028000 + 0x84))
rep["msimap_ok"] = not bad; rep["msimap_mal"] = bad[:8]
print("MSIMAP", ("identidad 0..0x7f OK" if not DESPL else f"desplazado {DESPL:#x} 0..0x1f OK") if not bad else f"MAL en {bad[:8]}", rep, flush=True)
json.dump(rep, open(os.path.join(out, "msi.json"), "w"), indent=1)
sys.exit(0 if not bad else 4)
