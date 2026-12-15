#!/usr/bin/env python3
"""Pinta barras de color en el framebuffer actual de aura (fb ya iniciado). Uso: hdmi_barras.py"""
from aura.j773g_readonly import connect
from aura.tgtypes import BootArgs_r1, BootArgs_r2, BootArgs_r3
p, u = connect()
addr, rev = p.get_bootargs_rev()
v = p.iface.readstruct(addr, {0: BootArgs_r1, 1: BootArgs_r1, 2: BootArgs_r2, 3: BootArgs_r3}[rev]).video
w, h = v.width, v.height
print("video:", w, h, hex(v.base), hex(v.depth))
cols = [0xffffff, 0xffff00, 0x00ffff, 0x00ff00, 0xff00ff, 0xff0000, 0x0000ff, 0x000000]
for i, c in enumerate(cols):
    p.fb_fill(i * w // 8, 0, w // 8, h * 2 // 3, c)
p.fb_fill(0, h * 2 // 3, w, h // 3, 0x404040)
p.fb_fill(w // 2 - 200, h * 2 // 3 + 60, 400, 120, 0xff8000)
print("barras pintadas")
