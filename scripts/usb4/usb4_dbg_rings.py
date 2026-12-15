#!/usr/bin/env python3
"""Solo lectura: estado de los anillos 0 del NHI (acio0) y de sus descriptores en DRAM. Uso: usb4_dbg_rings.py SALIDA MEM_HEX"""
import struct, sys
from aura.j773g_readonly import connect
p, u0 = connect()
nhi = u0.adt["/arm-io/acio0"].get_reg(0)[0]; mem = int(sys.argv[2], 16)
TXR, RXR = nhi + 0x10000, nhi + 0x80000
for n, b in (("TX", TXR), ("RX", RXR)):
    print(n, " ".join(f"+{o:#x}={p.read32(b + o):#x}" for o in (0, 4, 8, 0xc, 0x10, 0x14)))
print("irq status", hex(p.read32(nhi + 0xd0000)), "dart error", hex(p.read32(0x401a80000 + 0x100)), hex(p.read32(0x401a80000 + 0x170)), hex(p.read32(0x401a80000 + 0x174)))
for n, off in (("TXD", 0), ("RXD", 0x400)):
    for i in range(8):
        a, w2, t = struct.unpack("<QII", p.iface.readmem(mem + off + 16 * i, 16))
        print(f"{n}[{i}] addr {a:#x} len {w2 & 0xfff} eof {(w2 >> 12) & 0xf} sof {(w2 >> 16) & 0xf} flags {w2 >> 20:#x} time {t:#x}")
