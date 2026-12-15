#!/usr/bin/env python3
"""Solo lectura: ¿sigue vivo el túnel? PCIe-C port0+0x208 (bit0 enlace), ECAM 03:00.0, rc+0xa8 del ACIO."""
import sys, time
from aura.j773g_readonly import connect
p, u = connect(); dt = u.adt
ATC0_PCIE = 0x3807003a0
print("ATC0_PCIE", hex(p.read32(ATC0_PCIE)), "ATC0_CIO", hex(p.read32(0x3807003a8)))
if (p.read32(0x3807003a8) >> 4) & 0xf != 0xf: print("ACIO apagado"); sys.exit(0)
print("rc+0xa8", hex(p.read32(dt["/arm-io/acio0"].get_reg(2)[0] + 0xa8)))
P0, CFG = 0x404020000, 0x1c50000000
s = p.read32(P0 + 0x208); print("port0+0x208", hex(s))
if s & 1:
    for b in (0, 1, 2, 3):
        v = p.read32(CFG + (b << 20)); print(f"{b:02x}:00.0", f"{v & 0xffff:04x}:{v >> 16:04x}")
