#!/usr/bin/env python3
"""HDMI paso 5 (J773g, aura parcheada con la ruta dcpext0): pedir a aura display_configure(MODO) y pintar barras.
Uso (cwd=proxyclient, AURATIMEOUT=120): hdmi_paso5_configurar.py SALIDA.json [MODO|auto] [--sin-barras]
Escribe todo lo que escribe display_configure() de aura (PMGR, DART, buzón, PHY, SMC si hace falta). Acabar con reinicio."""
import json, sys, time
from aura.j773g_readonly import connect

out = sys.argv[1]
mode = sys.argv[2] if len(sys.argv) > 2 and not sys.argv[2].startswith("--") else "1920x1080@60"
barras = "--sin-barras" not in sys.argv
rep = {"paso": "hdmi-configurar", "modo_pedido": mode, "etapas": []}
def save(etapa):
    rep["etapas"].append(etapa)
    with open(out, "w") as fh:
        json.dump(rep, fh, indent=1, default=str)
def s64(v): return v - (1 << 64) if v >> 63 else v

p, u0 = connect()
def video():
    from aura.tgtypes import BootArgs_r1, BootArgs_r2, BootArgs_r3
    addr, rev = p.get_bootargs_rev()
    ba = p.iface.readstruct(addr, {0: BootArgs_r1, 1: BootArgs_r1, 2: BootArgs_r2, 3: BootArgs_r3}[rev])
    v = ba.video
    return {"base": hex(v.base), "width": v.width, "height": v.height, "stride": v.stride, "depth": hex(v.depth)}
rep["video_antes"] = video(); save("antes")
print("video antes:", rep["video_antes"], flush=True)

from aura.proxyutils import ProxyUtils
u = ProxyUtils(p)
save("proxyutils")
t = time.time()
arg = 0 if mode == "auto" else mode
ret = s64(p.display_configure(arg))
rep["display_configure"] = ret; rep["segundos"] = round(time.time() - t, 2)
print(f"display_configure({mode!r}) -> {ret} en {rep['segundos']} s", flush=True)
save("configure")
rep["video_despues"] = video(); save("despues")
print("video después:", rep["video_despues"], flush=True)
if ret == 0 and barras:
    v = rep["video_despues"]
    rep["fb_init"] = s64(p.fb_init()); save("fb_init")
    w, h = v["width"], v["height"]
    cols = [0xffffff, 0xffff00, 0x00ffff, 0x00ff00, 0xff00ff, 0xff0000, 0x0000ff, 0x202020]
    for i, c in enumerate(cols):
        p.fb_fill(i * w // 8, 0, w // 8, h * 3 // 4, c)
    p.fb_fill(0, h * 3 // 4, w, h // 4, 0x808080)
    rep["barras"] = True; save("barras")
    print("barras pintadas", flush=True)
