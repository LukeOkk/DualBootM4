#!/usr/bin/env python3
# DualBootM4: estado de los controladores Type-C (HPM, SN201202x por SPMI) de los puertos traseros, SOLO LECTURA.
# Misma ruta que aura.j773g_probe_usb4: j773g_readonly.connect() + aura.hw.spmi.SPMI + _read_tps6598x_regs.
#   cd proxyclient-m7e && AURADEVICE=... PYTHONPATH=. python ../hpm_estado.py salida.json
import json
import sys
import time

from aura.j773g_readonly import connect
from aura.j773g_probe_usb4 import _read_tps6598x_regs, decode_data_status, decode_status
from aura.hw.spmi import SPMI


def _u32(raw):
    if isinstance(raw, int):
        return raw
    if isinstance(raw, (list, tuple)):
        return int(raw[0])
    return int.from_bytes(bytes(raw)[:4], "little")


def main(out_path):
    p, u = connect()
    u.proxy = p  # aura.hw.spmi.SPMI reads u.proxy and u.iface; connect() gives iface, ba and adt only
    bus = "/arm-io/nub-spmi-a0"
    node = u.adt[bus]
    spmi = SPMI(u, bus)
    report = {"bus": bus, "hpm": {}}
    for child in node:
        if not child.name.startswith("hpm"):
            continue
        try:
            slave = _u32(child.reg)
        except Exception as error:  # noqa: BLE001
            report["hpm"][child.name] = {"error": f"sin reg: {error!r}"}
            continue
        regs = _read_tps6598x_regs(spmi, slave)
        entry = {"usid": hex(slave), "regs": regs}
        for name, decode in (("STATUS", decode_status), ("DATA_STATUS", decode_data_status)):
            r = regs.get(name, {})
            if r.get("read"):
                try:
                    entry[name.lower() + "_decoded"] = decode(r["value"])
                except Exception as error:  # noqa: BLE001
                    entry[name.lower() + "_decoded"] = {"error": repr(error)}
        mode = regs.get("MODE", {})
        if mode.get("read"):
            entry["mode_ascii"] = int(mode["value"]).to_bytes(4, "little").decode("ascii", "replace")
        # muestreo: 20 lecturas de STATUS (0x1a) y POWER_STATE (0x20) cada 50 ms, para ver si un HPM falla
        # o se reinicia (en el arranque de las 21:42Z hpm3 dio UNREADABLE una de cada dos lecturas)
        samples, fails = [], 0
        for _ in range(20):
            try:
                st = spmi.read32(slave, 0x1a)
                pw = spmi.read32(slave, 0x20) & 0xff
                samples.append([hex(st), pw])
            except Exception as error:  # noqa: BLE001
                fails += 1
                samples.append(["ERR", repr(error)[:60]])
            time.sleep(0.05)
        entry["muestreo"] = {"fallos": fails, "lecturas": samples}
        report["hpm"][child.name] = entry
    with open(out_path, "w") as f:
        json.dump(report, f, indent=2, default=str)
    for name, e in sorted(report["hpm"].items()):
        regs = e.get("regs", {})
        print(name, e.get("usid"), e.get("mode_ascii"),
              " ".join(f"{k}={v.get('hex')}" for k, v in regs.items() if v.get("read")),
              "fallos", e.get("muestreo", {}).get("fallos"))


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "hpm-estado.json")
