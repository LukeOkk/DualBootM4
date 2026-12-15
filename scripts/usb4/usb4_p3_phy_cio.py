#!/usr/bin/env python3
"""USB4 paso 3 (J773g, atc-phy0 = trasero 1): PHY ATC0 en modo CIO, y luego (proceso nuevo) el paso 2
(reconfig de ACIO + RTKit + LSTX + firmware listo).
Secuencia portada de Linux drivers/phy/apple/atc.c (GPL-2.0 OR BSD-2-Clause), T8132:
  atcphy_configure_t8132 (4706-4860), atcphy_t8132_cold (4556), atcphy_usb2_power_on (3444),
  atcphy_t8132_cio_config (4670-4698), atcphy_t8132_cio_start (4700-4706); registros 163-317,592-623,4660-4662.
Bancos: Linux t8132-jxxx.dtsi:383-393 (usb2phy, core, axi2af, lioa, fabric, common-config) comprobados contra
los reg del ADT real de atc-phy0. Tunables: atcphy0-cio-tunables.json = t8132-j773g-atcphy-tunables.dtsi
(MIT, «converted from the live J773g ADT»); cada máscara/valor verificado contra el ADT real salvo 3 entradas
(cio-common 0x2240 y 0x2a4c, cio-post 0xa04) que parecen fusiones de dos entradas del ADT (quedan en el JSON).
Exige el PHY en frío (CTRL == CLAMP_EN, STAT == 0, MISC sin bits salvo LANE_SWAP). Un fallo deja el PHY
«fallido» hasta reiniciar el SoC (atc.c:4742): se recupera con un reinicio.
Uso (cwd=proxyclient): python usb4_p3_phy_cio.py SALIDA_DIR [--swap] [--solo-phy]"""
import json, os, sys, time
from aura.j773g_readonly import connect

out = sys.argv[1]; os.makedirs(out, exist_ok=True)
SWAP = "--swap" in sys.argv
HERE = os.path.dirname(os.path.abspath(__file__))
rep = {"paso": "usb4-p3-phy-cio", "t0": time.time(), "swap": SWAP, "eventos": []}
def save():
    json.dump(rep, open(os.path.join(out, "usb4-p3.json"), "w"), indent=1, default=str)
def ev(*a):
    s = " ".join(str(x) for x in a); print(s, flush=True); rep["eventos"].append(s)

p, u = connect(); dt = u.adt
PHY = "/arm-io/atc-phy0"
usb2, _ = dt[PHY].get_reg(0)
core, core_sz = dt[PHY].get_reg(2)
axi_base, axi_sz = dt[PHY].get_reg(3)
assert (usb2, core, axi_base) == (0x402a90000, 0x403000000, 0x400000000), "ventanas del ADT distintas de las de Linux"
assert core_sz >= 0x58000 and axi_sz >= 0x24000
BANK = {"axi2af": axi_base, "lioa": axi_base + 0x20000, "fabric": core + 0x44000,
        "config": core + 0x50000, "core": core}
CTRL, STAT, MISC = core + 0x20000, core + 0x20004, core + 0x20008
SLEEP_SMALL, SLEEP_BIG, CLAMP, APB_RST, PHY_RST = 1, 2, 4, 8, 16
MISC_RESET_N, MISC_SWAP = 1, 4
LANE_MODE, CROSSBAR = core + 0x60, core + 0x64
tun = json.load(open(os.path.join(HERE, "atcphy0-cio-tunables.json")))["tunables"]

byname = {d.name: d for d in dt["/arm-io/pmgr"].devices}
for n in ("ATC0_COMMON", "ATC0_USB_AON", "ATC0_USB"):
    w = p.read32(dt.pmgr_dev_get_addr(byname[n])); ev(f"pmgr {n} {w:#x}")
    if (w >> 4) & 0xf != 0xf:
        ev("dominio del PHY apagado: paro"); save(); sys.exit(2)

def r32(a): return p.read32(a)
def w32(a, v): p.write32(a, v & 0xffffffff)
def set32(a, b): w32(a, r32(a) | b)
def clr32(a, b): w32(a, r32(a) & ~b)
def mask32(a, m, v): w32(a, (r32(a) & ~m) | v)
def apply(name, base):
    n = 0
    for off, m, v in tun[name]:
        mask32(base + off, m, v); n += 1
    return n
def state():
    return {"ctrl": hex(r32(CTRL)), "stat": hex(r32(STAT)), "misc": hex(r32(MISC)),
            "lane_mode": hex(r32(LANE_MODE)), "crossbar": hex(r32(CROSSBAR))}
def poll(a, bit, us):
    t = time.time() + us / 1e6
    while not (r32(a) & bit):
        if time.time() > t: return False
    return True

rep["antes"] = state(); ev("antes", rep["antes"]); save()
if not r32(CTRL) and not r32(STAT) and not (r32(MISC) & ~MISC_SWAP):
    set32(CTRL, CLAMP); ev("PHY en valores de reset: CLAMP_EN")
cold = r32(CTRL) == CLAMP and not r32(STAT) and not (r32(MISC) & ~MISC_SWAP)
if not cold:
    ev("PHY NO en frío: no lo toco"); save(); sys.exit(3)

# atcphy_usb2_power_on (T8132: sin EVT_USB2_CTL, sin banco usb2phy_reg)
set32(usb2 + 0x08, 0xf)          # SIG: VBUSDET/VBUSVLDEXT FORCE_VAL|EN
clr32(usb2 + 0x04, 1 << 3)       # CTL: SIDDQ
clr32(usb2 + 0x04, 1 << 0)       # RESET
clr32(usb2 + 0x04, 1 << 1)       # PORT_RESET
set32(usb2 + 0x04, 1 << 2)       # APB_RESET_N
clr32(usb2 + 0x1c, 1 << 29); clr32(usb2 + 0x1c, 1 << 30)   # MISCTUNE: APBCLK/REFCLK gate off
w32(usb2 + 0x00, 2)              # USBCTL RUN
time.sleep(0.001)
set32(MISC, MISC_RESET_N); time.sleep(0.001)
set32(CTRL, SLEEP_SMALL)
if not poll(STAT, SLEEP_SMALL, 1000): ev("SLEEP_SMALL sin ack", state()); save(); sys.exit(4)
set32(CTRL, SLEEP_BIG)
if not poll(STAT, SLEEP_BIG, 1000): ev("SLEEP_BIG sin ack", state()); save(); sys.exit(4)
clr32(CTRL, CLAMP); set32(CTRL, APB_RST)
st = state(); ev("encendido", st)
if r32(CTRL) != 0xb or (r32(MISC) & ~MISC_SWAP) != MISC_RESET_N:
    ev("estado tras encender inesperado"); save(); sys.exit(5)

# atcphy_t8132_cio_config(keep_swap=false)
cnt = {}
for name, bank in (("cio-axi2af", "axi2af"), ("cio-lioa", "lioa"), ("cio-fabric", "fabric"), ("cio-config", "config")):
    cnt[name] = apply(name, BANK[bank])
cnt["cio-common"] = apply("cio-common", core)
for lane in (0, 1):
    cnt[f"cio-lane{lane}"] = apply(f"cio-lane{lane}", core)
    clr32(core + 0x9000 + 0x7000 * lane + 0x1e0, 1 << 1)     # PMAFSM_RX_CTRL EQ_CDRLOCK_ON_START
    cnt[f"cio-lane{lane}-eq"] = apply(f"cio-lane{lane}-eq", core)
clr32(MISC, MISC_SWAP)
mask32(LANE_MODE, 0xfff, 0)
mask32(CROSSBAR, 0x1f, 1 if SWAP else 0)
cnt["cio-post"] = apply("cio-post", core)
time.sleep(0.0001)
set32(CTRL, PHY_RST); time.sleep(0.001)
rep["tunables_aplicados"] = cnt
rep["despues"] = state(); ev("CIO listo", rep["despues"], cnt); save()
if "--solo-phy" in sys.argv:
    sys.exit(0)
# paso 2 en un proceso nuevo (abre su propia conexión)
os.execv(sys.executable, [sys.executable, os.path.join(HERE, "usb4_p2_arrancar.py"), out])
