#!/usr/bin/env python3
"""M6: dbm_launch.py (vigilancia de aura) + /chosen/aura,usb4-nvme-j773g-v1 para Mu.
    python usb4_m6_lanzar.py REGISTRO.json DBM_TOOLS_DIR --pc PC --spec SPEC -- boot --profile ...
REGISTRO.json lo deja usb4_p9_nvme.py --entrega (túnel arriba, DART de apciec0 en identidad, NVMe apagado).
Se añade al ADT del invitado justo después de HV.setup_adt(), como el resto de marcas /chosen del lanzador."""
import json, os, sys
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
_orig = H.HV.setup_adt
def setup_adt(hv, *a, **kw):
    res = _orig(hv, *a, **kw)
    ch = hv.adt["/chosen"]
    ch._properties[NAME] = VALUE
    ch._types[NAME] = (Bytes(len(VALUE)), False)
    print(f"USB4 NVMe: /chosen/{NAME} = {VALUE.hex()}", flush=True)
    return res
H.HV.setup_adt = setup_adt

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
                return None
        return dbm_exc(hv, reason, code, info)
    H_.HV.handle_exception = exc
dbm_launch.Launch.install = install
sys.exit(dbm_launch.main(argv))
