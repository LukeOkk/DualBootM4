import os, sys
from aura.j773g_readonly import connect
p, u = connect(); r, w = p.read32, p.write32
AIC = 0x381000000; CFGR, SWS, SWC, MSET, MCLR, HWST, EVT = AIC+0x10000, AIC+0x14000, AIC+0x14200, AIC+0x14400, AIC+0x14600, AIC+0x14800, AIC+0x40000
g0 = r(AIC+0x14); w(AIC+0x14, g0 | 1)
for line in (1602, 1506):
    wd, bit = line//32, 1 << (line % 32); c0 = r(CFGR+4*line); w(CFGR+4*line, (c0 & ~0xf) | 1)
    w(MCLR+4*wd, bit); w(SWS+4*wd, bit)
    ev = [hex(r(EVT)) for _ in range(4)]
    print(line, "sw_set -> HW_STATE", hex(r(HWST+4*wd) & bit), "EVENT", ev, flush=True)
    w(SWC+4*wd, bit); w(MSET+4*wd, bit); w(CFGR+4*line, c0)
w(AIC+0x14, g0); print("fin", flush=True)
