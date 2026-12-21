#!/usr/bin/env python3
"""M6: dbm_launch.py (vigilancia de aura) + /chosen/aura,usb4-nvme-j773g-v1 para Mu.
    python usb4_m6_lanzar.py REGISTRO.json DBM_TOOLS_DIR --pc PC --spec SPEC -- boot --profile ...
REGISTRO.json lo deja usb4_p9_nvme.py --entrega (túnel arriba, DART de apciec0 en identidad, NVMe apagado).
Se añade al ADT del invitado justo después de HV.setup_adt(), como el resto de marcas /chosen del lanzador."""
import json, os, sys, time
rec_path, tools = sys.argv[1], sys.argv[2]
argv = sys.argv[3:]
rec = json.load(open(rec_path))
NAME, VALUE = rec["propiedad"], bytes.fromhex(rec["hex"])
assert NAME == "aura,usb4-nvme-j773g-v1" and len(VALUE) == 48 and rec["flags"] == 7 and rec["gpt_ok"]
pc = argv[argv.index("--pc") + 1]
sys.path.insert(0, tools); sys.path.insert(0, pc); sys.path.insert(0, os.path.join(pc, "tools"))
import dbm_launch            # noqa: E402
import aura.hv as H          # noqa: E402
from construct import Bytes  # noqa: E402
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import lanzar_extras as X    # noqa: E402  (18-dic: fecha de un solo uso para Mu y CPU a punto fijo)
_EPOCH = X.consume_date_marker(log=lambda m: print(m, flush=True))
_orig = H.HV.setup_adt
def setup_adt(hv, *a, **kw):
    res = _orig(hv, *a, **kw)
    ch = hv.adt["/chosen"]
    ch._properties[NAME] = VALUE
    ch._types[NAME] = (Bytes(len(VALUE)), False)
    print(f"USB4 NVMe: /chosen/{NAME} = {VALUE.hex()}", flush=True)
    if _EPOCH is not None:
        ch._properties[X.CHOSEN_EPOCH] = X.epoch_bytes(_EPOCH)
        ch._types[X.CHOSEN_EPOCH] = (Bytes(8), False)
        print(f"fecha-hal: /chosen/{X.CHOSEN_EPOCH} = {_EPOCH}", flush=True)
    return res
H.HV.setup_adt = setup_adt
_orig_hv_start = H.HV.start
def hv_start(hv, *a, **kw):
    X.maybe_cpufreq(hv, log=lambda m: print(m, flush=True))
    return _orig_hv_start(hv, *a, **kw)
H.HV.start = hv_start

# Ganchos de stage 2 con Windows en marcha (filtro ECAM del PCIe interno, perfil pcie j773g-v1):
# dbm_launch trata todo evento que no sea su pausa como un aborto (deja de cebar el watchdog del Mac
# y se marca ocupado); un HOOK_VM que aura atiende (HV._windows_vm_hook, proxyclient-m7e) no lo es.
# Si aura no lo atiende, sigue el camino de dbm_launch (alto de la vigilancia y aborto) como antes.
_orig_install = dbm_launch.Launch.install
def install(self, H_, START, EXC_RET, ExcInfo, HV_EVENT, sysreg):
    _orig_install(self, H_, START, EXC_RET, ExcInfo, HV_EVENT, sysreg)
    dbm_exc = H_.HV.handle_exception
    def exc(hv, reason, code, info):
        if (int(reason) == int(START.HV) and int(code) == int(HV_EVENT.HOOK_VM)
                and getattr(hv, "windows", False) and hasattr(hv, "_windows_vm_hook")
                and not self.busy):
            if hv._windows_vm_hook(reason, code, info):
                vig = getattr(self, "vigil", None)
                if vig is not None and hasattr(vig, "after_hook"):   # dbm-tools-v2b
                    vig.after_hook(hv)
                return None
        return dbm_exc(hv, reason, code, info)
    H_.HV.handle_exception = exc
dbm_launch.Launch.install = install

# Vigilancia con el Wi-Fi (m7w2): los ganchos VM son tan seguidos que el temporizador (cada 40 s) cae dentro
# de uno (_in_handler), request_pause() no escribe el '!' y se esperaba al siguiente periodo: 22:15-22:18Z
# del 15-dic, 178 s sin cebar y reinicio por el watchdog del Mac. Cebar desde el propio gancho NO vale
# (23:56:37Z: los otros núcleos siguen mandando eventos y el P_WDT_ARM recibió uno: «Reply command
# mismatch», sesión caída). Aquí: si el '!' no salió, reintentar a los 0,5 s en vez de a los 40 s.
# dbm-tools-v2 (16-dic, TOOLS_OVERRIDE) ya lo hace dentro de Vigil.on_timer, con reenvíos cada 2 s sin tope.
import signal                # noqa: E402
if not getattr(dbm_launch.Vigil, "RETRY_BUILTIN", False):
    _orig_timer = dbm_launch.Vigil.on_timer
    def on_timer(self, signum=None, frame=None):
        _orig_timer(self, signum, frame)
        if self.state == "armed" and self.guest_seen and not self.pending:
            signal.setitimer(signal.ITIMER_REAL, 0.5, self.every)
    dbm_launch.Vigil.on_timer = on_timer
sys.exit(dbm_launch.main(argv))
