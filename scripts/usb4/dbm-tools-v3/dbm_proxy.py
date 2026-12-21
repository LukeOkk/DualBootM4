#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Pasos por el proxy de aura que el runner del Deck ejecuta antes o después del invitado.

Corre con el Python del kit (pyserial, construct) y el proxyclient de la iteración:

    python dbm_proxy.py --pc <proxyclient> --dev <if00> <orden> [opciones]

Órdenes (cada una acaba con una línea `DBM-RESULT {json}` que lee el runner):
  nop            NOP (la vigilancia de 178 s de la Stage 2 se apaga con el primer pedido)
  catch          abrir el puerto en cuanto aparece y mandar NOP con reintentos (atrapar.py, 11-dic)
  nvme-init      p.nvme_init(): ANS encendido y NVMe arrancado, sin E/S (prep_nvme_on.py)
  nvme-shutdown  p.nvme_shutdown()
  sart           lee la SART del ANS (sart_var.py) y escribe nvme.sart= para el aura del chainload
  typec-arm      P_HV_WINDOWS_J773G_TYPEC 1 antes de hv_init (typec=usb2 en una sesión por proxy)
  hold           NOP + P_WDT_DISABLE (el Mac se queda en aura sin reiniciarse)
  wdt-arm        NOP + P_WDT_ARM N (1..178 s): si el Mac se cuelga en el paso siguiente (sonda, experimento,
                 vector del chainload), el watchdog lo reinicia y vuelve al residente
  wdt-off        NOP + P_WDT_DISABLE (deshace wdt-arm cuando el paso acabó y el Mac sigue respondiendo)
  reboot         NOP + P_REBOOT
  recover        ruptura '!' (por si el HV sigue con un invitado sin host), NOP con resincronía y P_REBOOT
  postmortem     tras acabar el invitado, sin TTBR: NTASIKNB, KiBugCheckData por PA y framebuffer
  fbshot         solo la captura del framebuffer (PNG)
  evidence       SOLO LECTURA: copia NTASI/last-deploy.txt y la carpeta de evidencia de WinPE de la ESP
                 del proyecto (por GUID) con nvme_read, como leer_esp.py. Arma el watchdog (P_WDT_ARM 178 s),
                 lo realimenta mientras lee y lo deja armado al salir: si el Mac se cuelga leyendo, o el
                 reinicio posterior del runner no llega, vuelve solo al residente

Nada de esto escribe en discos: nvme_read es solo lectura y el resto son registros del SoC o RAM.
"""
import argparse
import json
import os
import struct
import sys
import time
import uuid

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import dbm_common as C  # noqa: E402

P_HV_WINDOWS_J773G_TYPEC = 0xc8f
READ_WDT_S = 178        # el mismo periodo que la vigilancia de la Stage 2
READ_WDT_FEED_S = 30    # realimentar como mucho cada 30 s mientras se lee


def result(**kw):
    print("DBM-RESULT " + json.dumps(kw, sort_keys=True), flush=True)


def connect(dev, timeout=None):
    from aura.proxy import UartInterface, AuraProxy
    iface = UartInterface(dev)
    try:
        if timeout is not None:
            iface.dev.timeout = timeout
            iface.dev.write_timeout = timeout
        iface.nop()
        return iface, AuraProxy(iface, debug=False)
    except BaseException:
        iface.dev.close()
        raise


def bootargs(iface, p):
    from aura.tgtypes import BootArgs_r1, BootArgs_r2, BootArgs_r3
    address, revision = p.get_bootargs_rev()
    layout = {1: BootArgs_r1, 2: BootArgs_r2, 3: BootArgs_r3}[revision]
    return layout.parse(iface.readmem(address, layout.sizeof()))


def cmd_catch(args):
    """atrapar.py: el gadget aparece y en <1 s hay que mandarle el primer pedido."""
    from aura.proxy import UartInterface
    end = time.monotonic() + args.wait
    err = None
    while time.monotonic() < end:
        while not os.path.exists(args.dev):
            if time.monotonic() >= end:
                result(ok=False, error="el puerto no apareció")
                return 3
            time.sleep(0.02)
        t0 = time.monotonic()
        for _ in range(50):
            try:
                iface = UartInterface(args.dev)
                iface.nop()
                features = int(getattr(iface, "enabled_features", 0))
                iface.dev.close()
                print("NOP-OK features=0x%x" % features, flush=True)
                result(ok=True, seconds=round(time.monotonic() - t0, 3))
                return 0
            except Exception as error:  # noqa: BLE001 - el puerto va y viene en la ventana de la Stage 1
                err = repr(error)
                time.sleep(0.02)
                if not os.path.exists(args.dev):
                    break
        while os.path.exists(args.dev) and time.monotonic() < end:
            time.sleep(0.05)
    result(ok=False, error=err or "plazo agotado")
    return 3


def cmd_simple(args):
    iface, p = connect(args.dev, timeout=5) if args.cmd == "wdt-off" else connect(args.dev)
    try:
        if args.cmd == "nop":
            print("NOP-OK features=0x%x" % int(getattr(iface, "enabled_features", 0)), flush=True)
            result(ok=True)
        elif args.cmd == "nvme-init":
            ret = p.nvme_init()
            print("nvme_init -> %s" % ret, flush=True)
            result(ok=bool(ret), ret=ret)
            return 0 if ret else 3
        elif args.cmd == "nvme-shutdown":
            ret = p.nvme_shutdown()
            print("nvme_shutdown -> %s" % ret, flush=True)
            result(ok=True, ret=ret)
        elif args.cmd == "typec-arm":
            from aura.proxy import ProxyCommandError
            try:
                ret = p.request(P_HV_WINDOWS_J773G_TYPEC, 1, signed=True)
            except ProxyCommandError:
                result(ok=False, armed=False, error="el residente no conoce P_HV_WINDOWS_J773G_TYPEC (Bad Command)")
                return 3
            print("typec-arm -> %d" % ret, flush=True)
            result(ok=ret == 0, armed=ret == 0, ret=ret)
            return 0 if ret == 0 else 3
        elif args.cmd == "hold":
            p.wdt_disable()
            print("HOLD-OK (NOP + P_WDT_DISABLE)", flush=True)
            result(ok=True)
        elif args.cmd == "wdt-arm":
            ret = p.wdt_arm(args.seconds)
            print("wdt-arm %d s -> %s" % (args.seconds, ret), flush=True)
            result(ok=ret == 0, ret=ret, seconds=args.seconds)
            return 0 if ret == 0 else 3
        elif args.cmd == "wdt-off":
            p.wdt_disable()
            print("wdt-off (P_WDT_DISABLE)", flush=True)
            result(ok=True, command="wdt-off")
        elif args.cmd == "reboot":
            p.reboot()
            print("P_REBOOT-SENT", flush=True)
            result(ok=True)
        return 0
    finally:
        try:
            iface.dev.close()
        except Exception:  # noqa: BLE001
            pass


def cmd_recover(args):
    """Un HV que sigue con un invitado sin host (el Deck se reinició a mitad) atiende cualquier byte como
    'user interrupt' y entra en el proxy: ahí se puede pedir P_REBOOT."""
    from aura.proxy import UartInterface, AuraProxy, START
    from aura.hv import HV_EVENT
    iface = UartInterface(args.dev)
    events = []
    iface.set_handler(START.HV, HV_EVENT.USER_INTERRUPT, lambda r, c, i: events.append("user-interrupt"))
    try:
        iface.dev.write(b"!")
        time.sleep(1.0)
        last = None
        for _ in range(5):
            try:
                iface.dev.timeout = 3
                iface.nop()
                break
            except Exception as error:  # noqa: BLE001
                last = repr(error)
                iface.dev.reset_input_buffer()
                time.sleep(0.5)
        else:
            result(ok=False, error="sin NOP tras la ruptura: %s" % last)
            return 3
        AuraProxy(iface, debug=False).reboot()
        print("P_REBOOT-SENT (recover%s)" % (", HV en pausa" if events else ""), flush=True)
        result(ok=True, paused_guest=bool(events))
        return 0
    finally:
        try:
            iface.dev.close()
        except Exception:  # noqa: BLE001
            pass


def cmd_sart(args):
    iface, p = connect(args.dev)
    try:
        base, version = args.base, args.version
        if base is None or version is None:
            from aura.proxyutils import ProxyUtils
            pu = ProxyUtils(p)
            node = pu.adt["/arm-io/sart-ans"]
            base = node.get_reg(0)[0]
            version = int(getattr(node, "sart_version", -1)) if hasattr(node, "sart_version") else None
        entries = C.sart_entries(p.read32, base, version)
        var = C.sart_var(entries)
        rec = {"base": "%#x" % base, "version": version,
               "entries": [{"index": i, "flags": "%#x" % f, "paddr": "%#x" % pa, "size": "%#x" % sz}
                           for i, f, pa, sz in entries], "var_bytes": len(var)}
        with open(args.out, "w") as stream:
            json.dump(rec, stream, indent=2)
        for i, f, pa, sz in entries:
            print(" entrada %d %#x %#x %#x" % (i, f, pa, sz), flush=True)
        if not entries:
            result(ok=False, error="SART vacía (¿ANS apagado? hace falta nvme_init antes)")
            return 3
        with open(args.var, "w") as stream:
            stream.write(var + "\n")
        result(ok=True, entries=len(entries), base=rec["base"], version=version)
        return 0
    finally:
        iface.dev.close()


def _fbshot(iface, p, out_png):
    ba = bootargs(iface, p)
    v = ba.video
    png, step = C.framebuffer_png(iface.readmem, int(v.base), int(v.stride), int(v.width), int(v.height),
                                  int(v.depth))
    with open(out_png, "wb") as stream:
        stream.write(png)
    return {"base": "%#x" % int(v.base), "width": int(v.width), "height": int(v.height), "stride": int(v.stride),
            "depth": int(v.depth) & 0xff, "step": step, "png": os.path.basename(out_png), "bytes": len(png)}


def cmd_fbshot(args):
    iface, p = connect(args.dev)
    try:
        rec = _fbshot(iface, p, args.out)
        result(ok=True, **rec)
        return 0
    finally:
        iface.dev.close()


def read_watchdog(p):
    """Protección de postmortem y evidence. Un residente antiguo puede rechazar P_WDT_ARM."""
    wdt = {"armed": False, "last": 0.0, "feeds": 0}

    def wdt_feed(force=False):
        if wdt["armed"] is None or not hasattr(p, "wdt_arm"):
            return
        now = time.monotonic()
        if not force and wdt["armed"] and now - wdt["last"] < READ_WDT_FEED_S:
            return
        try:
            ret = p.wdt_arm(READ_WDT_S)
        except Exception as error:  # noqa: BLE001 - un residente sin P_WDT_ARM contesta Bad Command
            print("wdt-arm no disponible: %r" % error, flush=True)
            wdt["armed"] = None
            return
        if ret != 0:
            print("wdt-arm rechazado: %s" % ret, flush=True)
            wdt["armed"] = None
            return
        wdt["armed"], wdt["last"] = True, now
        wdt["feeds"] += 1

    return wdt, wdt_feed


def read_knobs(iface, feed):
    """Ventana física y cabecera de halext-r2-knobs-l18-hvc.json, solo lectura."""
    def readmem(addr, size):
        feed()
        return iface.readmem(addr, size)

    pattern = C.KNOBS_MAGIC + struct.pack("<II", 1, 40)
    end = 0x10030000000
    hits, why = C.find_pattern(readmem, 0x1001F000000, end, 0x100000, pattern,
                               max_hits=1, budget_s=40)
    if not hits:
        return {"error": "plazo de búsqueda agotado" if why == "budget" else "sin NTASIKNB v1"}
    addr = hits[0]
    knobs = C.parse_knobs(readmem(addr, 40)) if addr + 40 <= end else None
    return dict(knobs or {"error": "NTASIKNB incompleto o inválido"}, pa=hex(addr))


def cmd_postmortem(args):
    """Tras un invitado que ya salió (o se interrumpió): sin su TTBR, pero el kernel sigue en la RAM."""
    os.makedirs(args.out, exist_ok=True)
    iface, p = connect(args.dev)
    rec = {"ok": True}
    try:
        try:
            text = open(args.console, errors="replace").read() if args.console else ""
        except OSError:
            text = ""
        wdt, feed = read_watchdog(p)
        try:
            rec["knobs"] = read_knobs(iface, feed)
        except Exception as error:  # Un fallo de lectura no debe ocultar un bugcheck.
            rec["knobs"] = {"error": repr(error)[:300]}
        rec.update(wdt=bool(wdt["armed"]), wdt_feeds=wdt["feeds"])
        try:
            info = C.kernel_info(text)
            if args.bugcheck:
                if info and info.get("kpa"):
                    vals = [p.read64(info["kpa"] + info["kbc"] + 8 * i) for i in range(5)]
                    rec["bugcheck"] = {"code": "%#x" % vals[0], "args": ["%#x" % v for v in vals[1:]],
                                       "kbase": "%#x" % info["kbase"], "kpa": "%#x" % info["kpa"],
                                       "mz": "%#x" % (p.read32(info["kpa"]) & 0xffff)}
                else:
                    rec["bugcheck"] = {"error": "la consola no trae la base física de ntoskrnl"}
        except Exception as error:
            rec["bugcheck"] = {"error": repr(error)[:300]}
        if args.fb:
            try:
                rec["framebuffer"] = _fbshot(iface, p, os.path.join(args.out, "screen.png"))
            except Exception as error:  # noqa: BLE001
                rec["framebuffer"] = {"error": repr(error)}
        with open(os.path.join(args.out, "postmortem.json"), "w") as stream:
            json.dump(rec, stream, indent=2)
        result(**rec)
        return 0
    finally:
        iface.dev.close()


def cmd_evidence(args):
    """SOLO LECTURA (nvme_read): la evidencia que WinPE deja en la ESP del proyecto."""
    os.makedirs(args.out, exist_ok=True)
    iface, p = connect(args.dev)
    copied, total = [], 0
    wdt, wdt_feed = read_watchdog(p)
    try:
        wdt_feed(force=True)
        print("watchdog de evidence: %s" % ("armado %d s" % READ_WDT_S if wdt["armed"] else "sin armar"),
              flush=True)
        ret = p.nvme_init()
        print("nvme_init -> %s" % ret, flush=True)
        if not ret:
            result(ok=False, error="nvme_init falló", wdt=bool(wdt["armed"]))
            return 3
        buf = p.memalign(0x4000, 0x1000)
        try:
            def read_lba(lba):
                wdt_feed()
                if not p.nvme_read(1, lba, buf):
                    raise OSError("nvme_read falló en el LBA %d" % lba)
                return iface.readmem(buf, 4096)
            part = C.gpt_find_partition(read_lba, uuid.UUID(args.guid).bytes_le)
            if part is None:
                result(ok=False, error="GUID %s no está en la GPT del disco interno" % args.guid)
                return 3
            fat = C.FatReader(read_lba, part[0])
            budget = args.max_mib << 20
            deploy = fat.find("NTASI/last-deploy.txt")
            run_dir = None
            if deploy and not deploy["dir"]:
                data = fat.read_chain(deploy["cluster"], deploy["size"])
                open(os.path.join(args.out, "last-deploy.txt"), "wb").write(data)
                copied.append("last-deploy.txt")
                total += len(data)
                for line in data.decode("latin1").splitlines():
                    if line.startswith("evidence="):
                        run_dir = line.split("=", 1)[1].strip()
            if args.run:
                run_dir = "NTASI/j773g/evidence/" + args.run
            entry = fat.find(run_dir) if run_dir else None
            if entry and entry["dir"]:
                stack = [(entry["cluster"], "")]
                while stack and len(copied) < args.max_files:
                    cluster, rel = stack.pop()
                    for item in fat.listdir(cluster):
                        if item["name"] in (".", "..") or not item["name"]:
                            continue
                        name = "".join(ch if ch.isalnum() or ch in "._-+" else "_" for ch in item["name"])[:120]
                        relname = os.path.join(rel, name) if rel else name
                        if item["dir"]:
                            os.makedirs(os.path.join(args.out, relname), exist_ok=True)
                            stack.append((item["cluster"], relname))
                            continue
                        if total + item["size"] > budget or len(copied) >= args.max_files:
                            continue
                        data = fat.read_chain(item["cluster"], item["size"]) if item["cluster"] else b""
                        with open(os.path.join(args.out, relname), "wb") as stream:
                            stream.write(data)
                        copied.append(relname)
                        total += len(data)
            rec = {"ok": True, "partition": {"first_lba": part[0], "last_lba": part[1], "name": part[2]},
                   "label": fat.label, "run_dir": run_dir, "files": len(copied), "bytes": total,
                   "wdt": bool(wdt["armed"]), "wdt_feeds": wdt["feeds"]}
            with open(os.path.join(args.out, "evidence.json"), "w") as stream:
                json.dump(dict(rec, copied=copied), stream, indent=2)
            result(**rec)
            return 0
        finally:
            try:
                p.free(buf)
            except Exception:  # noqa: BLE001
                pass
    finally:
        # Se deja armado con el periodo entero: el runner reinicia el Mac acto seguido (o manda hold, que lo
        # apaga con P_WDT_DISABLE); si ese paso no llega, el Mac vuelve solo al residente.
        try:
            wdt_feed(force=True)
        except Exception:  # noqa: BLE001
            pass
        iface.dev.close()


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--pc", required=True, help="proxyclient (directorio con aura/ y tools/)")
    ap.add_argument("--dev", required=True, help="if00 del gadget de aura")
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("nop", "nvme-init", "nvme-shutdown", "typec-arm", "hold", "reboot", "recover", "wdt-off"):
        sub.add_parser(name)
    p = sub.add_parser("wdt-arm")
    p.add_argument("--seconds", type=int, required=True, choices=range(1, 179), metavar="1..178")
    p = sub.add_parser("catch")
    p.add_argument("--wait", type=float, default=600)
    p = sub.add_parser("sart")
    p.add_argument("--out", required=True)
    p.add_argument("--var", required=True)
    p.add_argument("--base", type=lambda s: int(s, 0))
    p.add_argument("--version", type=int)
    p = sub.add_parser("postmortem")
    p.add_argument("--out", required=True)
    p.add_argument("--console")
    p.add_argument("--fb", action="store_true")
    p.add_argument("--bugcheck", action="store_true")
    p = sub.add_parser("fbshot")
    p.add_argument("--out", required=True)
    p = sub.add_parser("evidence")
    p.add_argument("--out", required=True)
    p.add_argument("--guid", default="<UUID-J773GESP>")
    p.add_argument("--run")
    p.add_argument("--max-mib", type=int, default=16)
    p.add_argument("--max-files", type=int, default=300)
    args = ap.parse_args(argv)
    sys.path.insert(0, args.pc)
    try:
        if args.cmd == "catch":
            return cmd_catch(args)
        if args.cmd == "recover":
            return cmd_recover(args)
        if args.cmd == "sart":
            return cmd_sart(args)
        if args.cmd == "postmortem":
            return cmd_postmortem(args)
        if args.cmd == "fbshot":
            return cmd_fbshot(args)
        if args.cmd == "evidence":
            return cmd_evidence(args)
        return cmd_simple(args)
    except KeyboardInterrupt:
        if args.cmd != "wdt-off":
            raise
        result(ok=False, command=args.cmd, error="desarme interrumpido")
        return 130
    except ImportError as error:
        result(ok=False, command=args.cmd, error="proxyclient incompatible: %r" % error, incompatible=True)
        return 97
    except Exception as error:  # noqa: BLE001 - el runner clasifica por la línea DBM-RESULT
        text = repr(error)
        result(ok=False, command=args.cmd, error=text[:500], transport=any(k in text for k in (
            "Uart", "Serial", "Errno 71", "Errno 5", "Errno 19", "Protocol error", "Timeout", "disconnected")))
        return 4


if __name__ == "__main__":
    sys.exit(main())
