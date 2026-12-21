#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""boot_windows.py boot con parches en RAM declarativos, diagnóstico con el HV en pausa y vigilancia.

    python dbm_launch.py --pc <proxyclient> --spec <spec.json> -- boot --profile P --device D --out DIR ...
    python dbm_launch.py --pc <proxyclient> --selfcheck

Es la generalización de boot_parche.py (portátil, 11-12 dic): el mismo proceso que lanza el invitado
(y tiene el ttyACM) engancha la consola y las excepciones del HV de aura.hv:

- parches en RAM (dualbootm4.ram-patch.v1): cuando una línea de la consola casa con el disparador
  (p. ej. «ExitBootServices observed»), pausa el HV ('!'), busca el patrón en la memoria física y
  escribe palabras de 32 bits comprobando cada valor viejo; luego reanuda el invitado;
- diagnóstico (SIGUSR1 del runner al detectar un cuelgue o un bugcheck): pausa el HV y guarda en
  <spec.diag.dir>: registros (ExcInfo + sysregs EL12), KiBugCheckData, módulos cargados, pila con
  símbolos (si hay mapa), traza y mandos (NTASIKNB, gNtasiIpiViaHvc) de la HalExt, tablas ACPI
  (opcional) y el framebuffer como PNG; escribe DONE y reanuda (el runner aborta después con SIGINT);
- vigilancia (spec "vigil"): justo antes de hv_start arma el watchdog del Mac (P_WDT_ARM, el mismo
  que usa la vigilancia de 178 s de la Stage 2) y lo realimenta cada feed_every_s con una pausa breve del
  HV (el '!' de siempre: P_WDT_ARM con el invitado parado y reanudar; ~10-50 ms). Si el HV o el enlace
  mueren, nadie realimenta y el Mac se reinicia solo en <= period_s y vuelve al residente. Con el
  lanzador de r2 (HostWatchdog, windows_vigil.py) se arma después de su P_WDT_DISABLE de entrada;
  con el del kit, antes de llamar a HV.start(). Al acabar el invitado lo deja armado 178 s (como
  HostWatchdog.leave()). Bitácora: spec.vigil.log (JSON por línea, con "ts" = time.time()).

Una sola petición de pausa en vuelo (un '!' sin contestar sirve a parches, diagnóstico y vigilancia a
la vez): dos '!' contestados por separado harían que aura abortase al invitado con el segundo.
Sin --spec es boot_windows.py tal cual. Si el proxyclient no tiene lo que esto engancha, sale con 97
antes de abrir ningún puerto (el runner relanza entonces boot_windows.py sin parches).

v3 (18-dic, R0; dbm_relink.py): con DBM_RELINK=1, la reapertura del enlace deja el tty en crudo antes de leer
nada y, tras un reenganche fuera de intercambio, se vuelca en hex lo recibido hasta sincronizar y, si el HV
calla DBM_R0_SILENCE_S (5 s), se le manda REQ_NOP: si contesta sin START (aparcado en el proxy con el START
perdido) se atiende como una pausa (WDT y EXIT HANDLED). DBM_R0=0: como v2. Informe: encargo/r0-lanzador.
"""
import json
import os
import re
import signal
import struct
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import dbm_common as C  # noqa: E402


def safe_print(text):
    """v2: print normal (conserva el orden con el resto de la salida); si interrumpe otro print del hilo
    principal (manejador de señal) el BufferedWriter da RuntimeError antes de tocar nada: fd 1 directo."""
    try:
        print(text, flush=True)
    except RuntimeError:
        raw_out(text + "\n")


def raw_out(text):
    """v2: escritura directa al fd 1, sin el BufferedWriter de sys.stdout (segura en un manejador de señal)."""
    data = text.encode("utf-8", "replace")
    try:
        fd = sys.stdout.fileno()
    except Exception:  # noqa: BLE001
        fd = 1
    try:
        while data:
            n = os.write(fd, data)
            data = data[n:]
    except OSError:
        pass

INCOMPATIBLE = 97
SYSREGS = ("TTBR1_EL12", "TTBR0_EL12", "VBAR_EL12", "ESR_EL12", "FAR_EL12", "ELR_EL12", "SPSR_EL12",
           "SCTLR_EL12", "TCR_EL12")
DEFAULT_HALEXT = {"module": "HalExtAppleInterruptController.dll", "image_regex": r"image at (0x[0-9a-f]+): scanned 14980 words",
                  "index_rva": "0x11030", "trace_rva": "0x11040", "trace_count": 32, "progress_rva": "0x110c0"}
# HalExt r2 (698c3840..., Glass f6414bf1 + 0001-0004), comprobado contra la DLL firmada de r2 y su mapa:
# gNtasiRuntimeKnobs 0x12018 ("NTASIKNB" v1, 40 B), gNtasiGtdtVirtualLine 0x12040, traza 0x12060/0x12070/0x120f0,
# gNtasiIpiViaHvc 0x681a8 (las 9 hvc #0x4d40/41/58 van detrás de un ldrb de ese byte).
R2_HALEXT = {"image_regex": r"image at (0x[0-9a-f]+): scanned 15716 words", "index_rva": "0x12060",
             "trace_rva": "0x12070", "trace_count": 32, "progress_rva": "0x120f0", "knobs_rva": "0x12018",
             "vline_rva": "0x12040", "ipi_via_hvc_rva": "0x681a8"}
WDT_MAX_S = 178
DEFAULT_ACPI_RANGES = [["0x103D0000000", "0x103E08C0000"], ["0x1001FB70000", "0x10060000000"],
                       ["0x10220074000", "0x10400000000"]]


def iso():
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


class Journal:
    def __init__(self, path):
        self.path = path

    def __call__(self, msg, **kw):
        line = dict(t=iso(), msg=msg, **kw)
        safe_print("[DBM] " + msg)   # v2: también se llama desde el manejador de SIGUSR1
        if self.path:
            try:
                with open(self.path, "a") as stream:
                    stream.write(json.dumps(line, ensure_ascii=False) + "\n")
            except OSError:
                pass


def load_modules(pc):
    sys.path.insert(0, pc)
    sys.path.insert(0, os.path.join(pc, "tools"))
    import aura.hv as H
    from aura.proxy import START, EXC_RET, ExcInfo
    from aura.hv import HV_EVENT
    from aura import sysreg
    missing = [n for n in ("_windows_tty_line", "handle_exception", "start", "interrupt") if not hasattr(H.HV, n)]
    if missing:
        raise ImportError("aura.hv.HV no tiene %s" % missing)
    return H, START, EXC_RET, ExcInfo, HV_EVENT, sysreg


def selfcheck(pc):
    try:
        H, START, EXC_RET, ExcInfo, HV_EVENT, sysreg = load_modules(pc)
        import boot_windows  # noqa: F401
        from aura.proxy import AuraProxy
        out = {"ok": hasattr(boot_windows, "main"), "user_interrupt": int(HV_EVENT.USER_INTERRUPT),
               "exc_ret_handled": int(EXC_RET.HANDLED), "excinfo": ExcInfo.sizeof(),
               "sysregs": [n for n in SYSREGS if hasattr(sysreg, n)], "tools_api": C.TOOLS_API,
               # vigilancia: P_WDT_ARM en el proxyclient; con windows_guest_entry (r2) se arma tras su P_WDT_DISABLE
               "vigil": hasattr(AuraProxy, "wdt_arm") and hasattr(signal, "setitimer"),
               "guest_entry_hook": "windows_guest_entry" in getattr(H.HV.__init__, "__code__", type("x", (), {"co_names": ()})).co_names}
        # v3: lo que R0 necesita de la UartInterface (informativo; sin ello el reenganche sigue como en v2)
        import dbm_relink
        from aura.proxy import UartInterface
        out["r0"] = not dbm_relink.compatible(UartInterface)
    except Exception as error:  # noqa: BLE001
        out = {"ok": False, "error": repr(error)}
    print(json.dumps(out), flush=True)
    return 0 if out.get("ok") else INCOMPATIBLE


def _reg(value):
    return int(value.value) if hasattr(value, "value") else int(value)


class Vigil:
    """Watchdog del Mac armado mientras corre el invitado y realimentado por el host.

    No hay forma de mandar P_WDT_ARM con el invitado corriendo (el host espera la respuesta de hv_start y
    aura no atiende peticiones del proxy hasta una pausa): cada feed_every_s se pide una pausa ('!'),
    se manda P_WDT_ARM con el invitado parado y se reanuda. Lo mismo dentro de cualquier pausa larga
    (parches, diagnóstico). Sin respuesta a la pausa en answer_s se anota "unanswered" y se reenvía el
    '!' (como mucho una vez por answer_s: los '!' que llegan antes de que aura reaccione los descarta el
    analizador del proxy, no dan una segunda pausa)."""

    def __init__(self, launch, cfg):
        self.launch = launch
        self.period = int(cfg.get("period_s", WDT_MAX_S))
        if not 1 <= self.period <= WDT_MAX_S:
            raise ValueError("vigil.period_s fuera de 1..%d" % WDT_MAX_S)
        self.every = float(cfg.get("feed_every_s", 40))
        if not 5 <= self.every <= self.period / 2:
            raise ValueError("vigil.feed_every_s debe ser 5..period_s/2")
        self.answer = float(cfg.get("answer_s", 30))
        # v2 (16-dic): reenvío del '!' sin respuesta cada resend_s, sin tope (antes: 3 reenvíos, uno por answer_s)
        self.resend_s = float(cfg.get("resend_s", 2))
        if not 1 <= self.resend_s <= self.answer:
            raise ValueError("vigil.resend_s debe ser 1..answer_s")
        self.last_send = None
        self.unanswered_here = 0
        # v2b (16-dic 07:10Z): '!' justo después de servir un hook, mientras haya pausa pendiente (como mucho
        # cada hook_resend_s). Con el invitado ocioso el tick del HV va a 100 Hz (HV_WINDOWS_IDLE_TICK_RATE) y un
        # '!' puede esperar 10 ms en la FIFO: si antes empieza otro hook, su bucle de proxy se lo come. Los hooks
        # del Wi-Fi llegan en pares (escritura + relectura de 0x80) cada ~25 ms, así que tras un hook suele haber
        # hueco. 06:36-06:52Z (v2a): pausas de hasta 176,1 s con reenvíos cada 2 s a ciegas.
        self.hook_resend_s = float(cfg.get("hook_resend_s", 0.25))
        self.hook_sends = 0
        self.leave_s = int(cfg.get("leave_s", WDT_MAX_S))
        self.path = cfg.get("log")
        self.state = "idle"      # idle -> armed -> halted (aborto) / stopped; refused / failed
        self.pending = False     # cebado pedido, a la espera de la pausa
        self.requested_at = None
        self.resends = 0
        self.unanswered = 0
        self.feeds = 0
        self.last_ok = None
        self.guest_seen = False
        self.host_leaves = False  # el lanzador (HostWatchdog de r2) lo vuelve a armar al acabar

    def event(self, name, **kw):
        line = dict(t=iso(), ts=round(time.time(), 3), event=name, **kw)
        # v2 (16-dic): os.write y no print. event() corre también dentro del manejador de SIGALRM; un print
        # que interrumpe otro print del hilo principal da «RuntimeError: reentrant call inside
        # <_io.BufferedWriter name='<stdout>'>», que sale del manejador y tumba el lanzador (16-dic 05:31Z,
        # 15-dic 17:32Z: sesión de Windows perdida). Con salida redirigida el orden con el resto es aproximado.
        safe_print("[DBM] vigilancia: %s %s" % (name, json.dumps(kw, ensure_ascii=False) if kw else ""))
        if self.path:
            try:
                with open(self.path, "a") as stream:
                    stream.write(json.dumps(line, ensure_ascii=False) + "\n")
            except OSError:
                pass

    def arm(self, hv, why):
        if self.state != "idle":
            return
        try:
            ret = hv.p.wdt_arm(self.period)
        except Exception as error:  # noqa: BLE001 - sin vigilancia, el arranque sigue como antes
            self.state = "failed"
            self.event("error", where="arm", error=repr(error)[:300])
            return
        if ret != 0:
            self.state = "refused"
            self.event("refused", ret=ret, why="el residente no arma P_WDT_ARM (sin /arm-io/wdt usable)")
            return
        self.state = "armed"
        self.last_ok = time.monotonic()
        self.event("armed", period_s=self.period, feed_every_s=self.every, why=why)
        signal.signal(signal.SIGALRM, self.on_timer)
        signal.setitimer(signal.ITIMER_REAL, self.every, self.every)

    def saw_console(self):
        if self.state == "armed" and not self.guest_seen:
            self.guest_seen = True       # hv_start ya va: la consola llega por el gancho del invitado

    RETRY_BUILTIN = True   # v2: el reintento a los 0,5 s de usb4_m6_lanzar.py va aquí dentro

    def _rearm(self, seconds):
        signal.setitimer(signal.ITIMER_REAL, max(0.05, float(seconds)), self.every)

    def on_timer(self, signum=None, frame=None):
        try:
            self._on_timer()
        except Exception as error:  # noqa: BLE001 - una excepción aquí saldría en un punto cualquiera del hilo principal
            raw_out("[DBM] vigilancia: error en el temporizador (ignorado): %r\n" % (error,))
            try:
                self._rearm(self.resend_s)
            except Exception:  # noqa: BLE001
                pass

    def _on_timer(self):
        """v2 (16-dic). Con el Wi-Fi (perfil m7w2) llegan ~80 hooks de stage 2 por segundo (filtro ECAM): un '!'
        que cae dentro de un intercambio de hook lo descarta el analizador del proxy y no hay pausa. Con el tope
        de 3 reenvíos espaciados answer_s, el 16-dic a las 04:09Z pasaron 178 s sin cebar y el Mac se reinició.
        Ahora: mientras el '!' no tenga respuesta se reenvía cada resend_s (sin tope; nunca dentro de un
        manejador, write_break lo comprueba), "unanswered" se anota una vez por answer_s, y si el '!' no pudo
        salir (dentro de un hook) se reintenta a los 0,5 s. Cebar desde el propio hook NO vale (15-dic 23:56Z:
        «Reply command mismatch»), por eso todo pasa por la pausa de siempre."""
        if self.state != "armed" or not self.guest_seen:
            return
        hv = self.launch.hv
        now = time.monotonic()
        if self.pending:
            if self.launch.busy:
                return
            waited = now - self.requested_at
            if waited >= self.answer * (self.unanswered_here + 1):
                self.unanswered += 1
                self.unanswered_here += 1
                self.event("unanswered", waited_s=round(waited, 1), since_ok_s=round(now - self.last_ok, 1),
                           resends=self.resends)
            due = self.resend_s - (now - (self.last_send if self.last_send is not None else self.requested_at))
            if due <= 0:
                if self.launch.write_break(hv):
                    self.resends += 1
                    self.last_send = now
                    due = self.resend_s
                else:
                    due = 0.5
            self._rearm(min(due, self.answer * (self.unanswered_here + 1) - waited + 0.01))
            return
        since = now - self.last_ok
        if since < self.every * 0.9:      # cebado hace poco (fin de una ronda de reenvíos): mantener el ritmo
            self._rearm(self.every - since)
            return
        # Solo hay cebado pendiente si de verdad hay un '!' en vuelo (revisión 13-dic): dentro de una pausa
        # (_in_handler) o con el invitado abortándose no se escribe nada, y marcarlo pendiente daba un falso
        # "unanswered" y un '!' de reenvío que no fija `outstanding` (podía sumarse a otro y abortar al invitado).
        if self.launch.request_pause(hv, "vigil"):
            self.pending, self.requested_at, self.resends = True, now, 0
            self.unanswered_here, self.last_send = 0, now
            self._rearm(self.resend_s)
        elif not self.launch.busy:
            self._rearm(0.5)

    def after_hook(self, hv):
        """v2b: lo llama el lanzador (hilo principal, no un manejador) justo después de que un hook de stage 2 se
        sirvió y se mandó EXIT: el HV vuelve al invitado y un '!' ahora no cae dentro de un intercambio."""
        try:
            if self.state != "armed" or not self.pending or self.launch.busy:
                return
            now = time.monotonic()
            if self.last_send is not None and now - self.last_send < self.hook_resend_s:
                return
            if self.launch.write_break(hv):
                self.resends += 1
                self.hook_sends += 1
                self.last_send = now
        except Exception as error:  # noqa: BLE001 - nunca tumbar el servicio de hooks
            raw_out("[DBM] vigilancia: error tras un hook (ignorado): %r\n" % (error,))

    def feed_in_pause(self, hv, why):
        """Con el invitado parado (dentro de una pausa): P_WDT_ARM otra vez."""
        if self.state != "armed":
            return False
        try:
            ret = hv.p.wdt_arm(self.period)
        except Exception as error:  # noqa: BLE001
            self.state = "failed"
            self.event("error", where=why, error=repr(error)[:300])
            return False
        if ret != 0:
            self.state = "failed"
            self.event("refused", ret=ret, where=why)
            return False
        now = time.monotonic()
        gap, self.last_ok = now - self.last_ok, now
        self.feeds += 1
        self.pending = False
        self.event("fed", n=self.feeds, gap_s=round(gap, 1), why=why)
        return True

    def halt(self, why):
        """El invitado se aborta (o un evento que no es una pausa nuestra): sin más '!' ni peticiones."""
        signal.setitimer(signal.ITIMER_REAL, 0, 0)
        if self.state == "armed":
            self.state = "halted"
            self.event("halted", why=why[:200], feeds=self.feeds)

    def stop(self, hv):
        """hv.start() terminó. Con el lanzador del kit nadie más toca el watchdog: se deja armado leave_s
        (lo que hace HostWatchdog.leave() en r2) para que un Mac sin host se reinicie solo."""
        signal.setitimer(signal.ITIMER_REAL, 0, 0)
        if self.state not in ("armed", "halted"):
            return
        was = self.state
        self.state = "stopped"
        if self.host_leaves:
            self.event("stopped", feeds=self.feeds, was=was, leave="HostWatchdog del lanzador")
            return
        dev = getattr(getattr(hv, "iface", None), "dev", None)
        old = getattr(dev, "timeout", None)
        try:
            if dev is not None:
                dev.timeout = 5
            ret = hv.p.wdt_arm(self.leave_s)
            self.event("left-armed", seconds=self.leave_s, ret=ret, feeds=self.feeds, was=was)
        except Exception as error:  # noqa: BLE001 - el enlace puede haberse ido
            self.event("stopped", feeds=self.feeds, was=was, leave_error=repr(error)[:200])
        finally:
            try:
                if dev is not None:
                    dev.timeout = old
            except Exception:  # noqa: BLE001
                pass


class Launch:
    RELINK_GRACE_S = 20.0     # tras un reenganche del USB, una interrupción de usuario cuenta como pausa nuestra

    def __init__(self, pc, spec, bw_args):
        self.pc, self.spec, self.bw_args = pc, spec, bw_args
        out = None
        for i, arg in enumerate(bw_args):
            if arg == "--out" and i + 1 < len(bw_args):
                out = bw_args[i + 1]
            elif arg.startswith("--out="):
                out = arg.split("=", 1)[1]
        self.out = out
        self.log = Journal(spec.get("log"))
        self.hv = None
        self.patches = []
        for item in spec.get("ram_patches") or []:
            with open(item["file"]) as stream:
                norm = C.validate_patch_spec(json.load(stream))
            self.patches.append({"spec": norm, "groups": item.get("groups"), "rx": re.compile(norm["trigger"]["console"]),
                                 "count": 0, "armed": False, "done": False})
        self.diag = spec.get("diag") or {}
        self.diag_pending = None
        self.diag_count = 0
        self.outstanding = None      # cuándo se mandó el '!' que aún no ha contestado aura
        self.busy = False            # entre un evento que no es nuestro y el aborto: ni un byte más
        self.vigil = Vigil(self, spec["vigil"]) if spec.get("vigil") else None
        self.r0_synthetic = False    # v3: la pausa en curso es la de un HV aparcado tras un reenganche (sin ctx)
        self.r0_iface = None

    # -- ganchos
    def install(self, H, START, EXC_RET, ExcInfo, HV_EVENT, sysreg):
        self.START, self.EXC_RET, self.ExcInfo, self.HV_EVENT, self.sysreg = START, EXC_RET, ExcInfo, HV_EVENT, sysreg
        me = self
        orig_tty, orig_exc, orig_start = H.HV._windows_tty_line, H.HV.handle_exception, H.HV.start

        def start(hv, *a, **kw):
            me.hv = hv
            vig = me.vigil
            if vig is not None:
                if hasattr(hv, "windows_guest_entry"):
                    # aura r2: HV.start() llama a windows_guest_entry como última petición antes de hv_start
                    # (HostWatchdog.guest_entry: P_WDT_DISABLE). Se arma justo después.
                    prev = hv.windows_guest_entry
                    vig.host_leaves = prev is not None

                    def entry():
                        if prev is not None:
                            prev()
                        vig.arm(hv, "entrada del invitado (tras el lanzador)")
                        me.enable_relink(hv)
                    hv.windows_guest_entry = entry
                else:
                    vig.arm(hv, "antes de HV.start() (lanzador sin windows_guest_entry)")
            try:
                return orig_start(hv, *a, **kw)
            finally:
                iface = getattr(hv, "iface", None)
                if iface is not None and getattr(iface, "relink_enabled", False):
                    iface.relink_enabled = False
                    me.log("relink: %d reaperturas del enlace en esta sesión" % getattr(iface, "relinks", 0))
                if iface is not None and getattr(iface, "_r0_stats", None) is not None:
                    me.log("relink R0: resumen %s" % json.dumps(iface._r0_stats, sort_keys=True))
                if vig is not None:
                    vig.stop(hv)

        def tty(hv, line):
            me.hv = hv
            try:
                if me.vigil is not None:
                    me.vigil.saw_console()
                text = line.decode("utf-8", "replace")
                for item in me.patches:
                    if item["armed"] or item["done"] or not item["rx"].search(text):
                        continue
                    item["count"] += 1
                    if item["count"] >= item["spec"]["trigger"]["nth"]:
                        item["armed"] = True
                        me.log("parche %s: disparador visto, pausando el HV" % item["spec"]["name"])
                        me.request_pause(hv, "parche")
            except Exception as error:  # noqa: BLE001 - un gancho no puede tumbar el arranque
                me.log("error en el gancho de consola: %r" % (error,))
            return orig_tty(hv, line)

        def exc(hv, reason, code, info):
            me.hv = hv
            user = int(reason) == int(START.HV) and int(code) == int(HV_EVENT.USER_INTERRUPT)
            # v3 (R0): START(HV, USER_INTERRUPT) que dbm_relink entrega cuando el HV contestó al NOP sin START (estaba
            # aparcado en el proxy); no hay ctx (info=0): la pausa no hace diagnóstico, que espera a la siguiente.
            synthetic = user and getattr(me, "r0_synthetic", False)
            pending = [p for p in me.patches if p["armed"] and not p["done"]]
            # relink (0016), 16-dic 09:03Z: tras reabrir el puerto llegó una interrupción de usuario que nadie
            # pidió (bytes sueltos del reenganche: eco del tty recién abierto o restos del portador) y el
            # invitado se abortó. Una pausa de más es inocua (ceba el WDT y vuelve), así que durante
            # RELINK_GRACE_S tras un reenganche cualquier interrupción de usuario se toma como pausa nuestra.
            times = getattr(getattr(hv, "iface", None), "_relink_times", None) or []
            after_relink = bool(times) and time.monotonic() - times[-1] < me.RELINK_GRACE_S
            if user and after_relink and not (me.outstanding is not None or pending or me.diag_pending or
                                              (me.vigil is not None and me.vigil.pending)):
                me.log("relink: interrupción de usuario %.1f s después del reenganche: se trata como pausa"
                       % (time.monotonic() - times[-1]))
            # 16-dic 16:43Z: otra interrupción de usuario suelta, 10 s después de una pausa normal y 6,5 min
            # después del último reenganche (fuera de la gracia), abortó un Windows sano de 5,5 h. Con el
            # cable que falla puede llegar un byte suelto en cualquier momento. Si no hay ^C/SIGTERM
            # (_sigint_pending) ni una parada del HV sin consumir (windows_pause_reasons/breaks_unseen,
            # que siguen yendo a aura), se trata como una pausa más.
            stray = (user and not getattr(hv, "_sigint_pending", False)
                     and not getattr(hv, "windows_pause_reasons", None)
                     and not getattr(hv, "windows_breaks_unseen", 0)
                     and not (me.outstanding is not None or pending or me.diag_pending or after_relink or
                              (me.vigil is not None and me.vigil.pending)))
            if stray:
                me.stray_user = getattr(me, "stray_user", 0) + 1
                me.log("interrupción de usuario no pedida (#%d): se trata como pausa (byte suelto del enlace)"
                       % me.stray_user)
            if user and (me.outstanding is not None or pending or me.diag_pending or after_relink or stray or
                         (me.vigil is not None and me.vigil.pending)):
                me.outstanding = None
                hv._in_handler = True
                try:
                    t0 = time.monotonic()
                    if me.vigil is not None:
                        me.vigil.feed_in_pause(hv, "aparcado tras relink (R0)" if synthetic else "pausa")
                    me.sample_radio(hv)
                    me.gpu_census_once(hv)
                    for item in pending:
                        me.apply_patch(hv, item)
                    while me.diag_pending and not synthetic:
                        req, me.diag_pending = me.diag_pending, None
                        me.run_diag(hv, info, req)
                    if me.vigil is not None and time.monotonic() - t0 > 5:
                        me.vigil.feed_in_pause(hv, "fin de pausa larga")
                except Exception as error:  # noqa: BLE001
                    me.log("error con el HV en pausa: %r" % (error,))
                except BaseException as error:
                    if type(error).__name__ == "UartLinkReset":
                        # relink (0016): el portador repite el START de esta pausa cuando vuelve el
                        # enlace; que se acepte aunque la vigilancia ya no tenga pausa pendiente.
                        me.outstanding = time.monotonic()
                    raise
                finally:
                    hv._in_handler = False
                if getattr(hv, "_sigint_pending", False):
                    me.log("SIGINT llegó durante la pausa: el invitado se aborta ahora")
                    hv._sigint_pending = False
                    if me.vigil is not None:
                        me.vigil.halt("SIGINT durante la pausa")
                    me.busy = True
                    return orig_exc(hv, reason, code, info)
                hv.p.exit(EXC_RET.HANDLED)
                return None
            # Cualquier otro evento de un invitado Windows lo aborta (aura.hv: _abort_windows_guest).
            if me.vigil is not None:
                me.vigil.halt("evento %s/%s" % (int(reason), int(code)))
            me.busy = True
            return orig_exc(hv, reason, code, info)

        H.HV.start = start
        H.HV._windows_tty_line = tty
        H.HV.handle_exception = exc
        signal.signal(signal.SIGUSR1, self.on_diag_signal)

    def gpu_census_once(self, hv):
        """DBM_GPU_PROBE=1 (16-dic, GPU sesión 0 sin Mac aparte): una vez por arranque, en la pausa del
        3.er cebado (~2 min dentro del invitado), j773g_probe_gpu.probe(text=True) de solo lectura:
        PMGR PS/TVM de GFX, la identidad SGX/ASC solo si el dominio está encendido, y el __TEXT del
        gfx-asc (2 x 0x64000 bytes de DRAM) con su digest normalizado. Nada se escribe. Resultado en
        <out>/gpu-census.json. Windows no usa la GPU (BasicDisplay): el estado es el del traspaso."""
        if os.environ.get("DBM_GPU_PROBE") != "1" or getattr(self, "_gpu_census_done", False):
            return
        if self.vigil is None or self.vigil.feeds < 3:
            return
        self._gpu_census_done = True
        t0 = time.monotonic()
        try:
            from aura import j773g_probe_gpu as G
            res = G.probe(hv.p, hv.u, adt=hv.adt, log=lambda m: self.log("gpu: " + m), text=True,
                          iface=hv.iface)
            res["taken_utc"] = iso()
            res["seconds"] = round(time.monotonic() - t0, 2)
            path = os.path.join(self.out or ".", "gpu-census.json")
            with open(path, "w") as stream:
                json.dump(res, stream, indent=1, sort_keys=True, default=str)
            self.log("gpu: censo en %s (%.1f s): power %s, identidad %s, text %s, bloqueos %d" % (
                path, res["seconds"], res.get("power"), res.get("identity"),
                (res.get("text") or {}).get("is_26b123_b000"), len(res["verdict"]["blockers"])))
        except Exception as error:  # noqa: BLE001 - un censo no puede tumbar la sesión
            self.log("gpu: el censo falló: %r" % (error,))
        self.gpu_epoch_once(hv)
        if self.vigil is not None:
            self.vigil.feed_in_pause(hv, "tras el censo gpu")
        self.gpu_power_once(hv)

    EPOCH_REGIONS = (  # (nombre, propiedad base/size del ADT sgx, bytes a leer)
        ("handoff", "gfx-handoff", 0x4000),
        ("ttbat", "gpu-region", 0x400),
        ("shared_l2", "gfx-shared-l2-region", 0x4000),
        ("tables", "gfx-shared-region", 0x40000),
    )
    PPL_MAGIC = 0x4b1d000000000003

    def gpu_epoch_once(self, hv):
        """DBM_GPU_EPOCH=1 (16-dic, GPU sesión 0c): con el censo, lee (solo lectura de DRAM) las cuatro
        zonas que admit_cold del KMD G16B (core/agxw_g16_boot.c:1607-1636) exige limpias antes de RUN:
        TTBAT (128 palabras), página de traspaso PPL (magia 0 o 0x4b1d000000000003, cerrojos +0x10/+0x11
        a 0, 195 palabras en +0x20 a 0), L2 compartido (2048 palabras a 0) y raíz del firmware (todo 0
        salvo root[2] = L2|3). Bases y tamaños del ADT sgx del mismo arranque. Resultado en
        <out>/gpu-epoch.json: la primera palabra que no cumple de cada zona y el recuento."""
        if os.environ.get("DBM_GPU_EPOCH") != "1" or getattr(self, "_gpu_epoch_done", False):
            return
        self._gpu_epoch_done = True
        res = {"taken_utc": iso(), "regions": {}, "faults": []}
        try:
            import struct as _st
            from aura import j773g_probe_gpu as G
            sgx = hv.adt["/arm-io/sgx"]
            rd = getattr(hv.iface, "readmem", None)

            def u64(name):
                raw = G._raw(sgx, name)
                return _st.unpack("<Q", bytes(raw)[:8])[0] if raw is not None and len(bytes(raw)) >= 8 else None

            data = {}
            for key, prop, want in self.EPOCH_REGIONS:
                base, size = u64(prop + "-base"), u64(prop + "-size")
                info = {"base": hex(base) if base else None, "size": hex(size) if size else None}
                res["regions"][key] = info
                if not base or not size or size < want or rd is None:
                    info["skipped"] = "sin base/size en el ADT o sin readmem"
                    continue
                blob = bytes(rd(base, want))
                data[key] = (base, blob)
                words = _st.unpack("<%dQ" % (len(blob) // 8), blob)
                info["nonzero_words"] = sum(1 for w in words if w)
                info["first_nonzero"] = next(("+0x%x=0x%x" % (i * 8, w) for i, w in enumerate(words) if w), None)
            ok = {}
            if "ttbat" in data:
                w = _st.unpack("<128Q", data["ttbat"][1][:1024])
                ok["ttbat_clean"] = not any(w)
            if "handoff" in data:
                h = data["handoff"][1]
                m0, m8 = _st.unpack("<QQ", h[:16])
                flush = _st.unpack("<195Q", h[0x20:0x20 + 195 * 8])
                ok["handoff_clean"] = (m0 in (0, self.PPL_MAGIC) and m8 in (0, self.PPL_MAGIC)
                                       and h[0x10] == 0 and h[0x11] == 0 and not any(flush))
                res["regions"]["handoff"]["magic"] = [hex(m0), hex(m8)]
            if "shared_l2" in data:
                ok["shared_l2_clean"] = not any(_st.unpack("<2048Q", data["shared_l2"][1]))
            if "tables" in data and "shared_l2" in data:
                l2pa = data["shared_l2"][0]
                w = _st.unpack("<%dQ" % (0x40000 // 8), data["tables"][1])
                bad = [i for i, x in enumerate(w) if x and not (i == 2 and x == (l2pa | 3))]
                ok["tables_clean"] = not bad
                res["regions"]["tables"]["root"] = [hex(x) for x in w[:3]]
            res["admit_cold"] = ok
            res["admit_cold_pass"] = bool(ok) and len(ok) == 4 and all(ok.values())
            self.log("gpu-epoch: admit_cold %s (%s)" % ("LIMPIO" if res["admit_cold_pass"] else "NO", ok))
        except Exception as error:  # noqa: BLE001 - solo lectura, nunca tumba la pausa
            res["faults"].append(repr(error))
            self.log("gpu-epoch: falló: %r" % (error,))
        with open(os.path.join(self.out or ".", "gpu-epoch.json"), "w") as stream:
            json.dump(res, stream, indent=1, sort_keys=True, default=str)

    GPU_POWER_ARM = "/home/deck/dualbootm4-tareas/t06/usb4/gpu-power.armar"
    PS_CLEAR_ON_SET = (1 << 28) | (1 << 12) | (1 << 11) | (1 << 10) | (1 << 9) | (1 << 8)

    def gpu_power_once(self, hv):
        """DBM_GPU_POWER=1 + el fichero gpu-power.armar (16-dic, GPU sesión 0b): enciende el dominio GFX
        desde el proxy, lee la identidad (j773g_probe_gpu.probe, solo lectura) y lo deja como estaba.
        De un solo uso: el fichero de armado se consume (rename) ANTES de la primera escritura, así un
        cuelgue no se repite aunque el vigilante herede el entorno. Escrituras, en este orden y solo
        estas: TVM_GFX |= 1 (esperar bit 0), PS_GFX target 0xF como __apple_pmgr_ps_set (borra
        AUTO_ENABLE, PS_RESET, bits 11:8; RESET 31 intacto; esperar actual 0xF); y al salir, siempre,
        PS target al valor de antes (esperar actual) y TVM al valor de antes. La dirección de PS se
        comprueba con el ADT bruto (pmgr devices: GFX) y TVM con gfx-tvm=1 y el rango de reg del pmgr."""
        if os.environ.get("DBM_GPU_POWER") != "1" or getattr(self, "_gpu_power_done", False):
            return
        self._gpu_power_done = True
        if not os.path.exists(self.GPU_POWER_ARM):
            self.log("gpu-power: sin %s: no se hace nada" % self.GPU_POWER_ARM)
            return
        res = {"taken_utc": iso(), "writes": [], "steps": [], "faults": []}
        path = os.path.join(self.out or ".", "gpu-power.json")

        def save():
            with open(path, "w") as stream:
                json.dump(res, stream, indent=1, sort_keys=True, default=str)

        try:
            from aura import j773g_probe_gpu as G
            p, adt = hv.p, hv.adt
            ps_pa, tvm_pa = G.PMGR_PS_GFX, G.TVM_GFX
            pm = adt["/arm-io/pmgr"]
            gfx = [d for d in pm.devices if d.name == "GFX"]
            adt_ps = adt.pmgr_dev_get_addr(gfx[0]) if len(gfx) == 1 else None
            regs = [pm.get_reg(i) for i in range(len(pm.reg))]
            tvm_in = any(b <= tvm_pa and tvm_pa + 4 <= b + n for b, n in regs)
            gfx_tvm = pm._properties.get("gfx-tvm")
            res["adt"] = {"ps_gfx": hex(adt_ps) if adt_ps is not None else None, "tvm_in_pmgr_reg": tvm_in,
                          "gfx_tvm": gfx_tvm}
            if adt_ps != ps_pa or not tvm_in or gfx_tvm != 1:
                res["skipped"] = "el ADT no confirma las direcciones: nada escrito"
                self.log("gpu-power: " + res["skipped"] + " %r" % (res["adt"],))
                save()
                return
            ps0, tvm0 = p.read32(ps_pa), p.read32(tvm_pa)
            res["before"] = {"ps": hex(ps0), "tvm": hex(tvm0)}
            unexpected = []
            if ps0 & (1 << 31):
                unexpected.append("RESET 31")
            if ps0 & (1 << 10):
                unexpected.append("DEV_DISABLE 10")
            if ps0 & (1 << 11):
                unexpected.append("bit 11 (padre apagado / ocupado)")
            if (ps0 >> 4) & 0xF == 0xF and tvm0 & 1:
                unexpected.append("ya encendido")
            if unexpected:
                res["skipped"] = "estado inesperado: " + ", ".join(unexpected) + ": nada escrito"
                self.log("gpu-power: " + res["skipped"])
                save()
                return
            used = self.GPU_POWER_ARM + ".consumido-" + time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
            os.rename(self.GPU_POWER_ARM, used)
            res["arm_consumed"] = used
            save()

            def wait(addr, ok, limit_s):
                t = time.monotonic()
                n = 0
                while True:
                    v = p.read32(addr)
                    n += 1
                    if ok(v):
                        return v, round(time.monotonic() - t, 4), n, True
                    if time.monotonic() - t > limit_s:
                        return v, round(time.monotonic() - t, 4), n, False

            def write(addr, val, what):
                res["writes"].append({"addr": hex(addr), "value": hex(val), "what": what})
                save()
                p.write32(addr, val)

            try:
                if not tvm0 & 1:
                    write(tvm_pa, tvm0 | 1, "TVM_GFX bit0 on")
                    v, dt, n, ok = wait(tvm_pa, lambda x: x & 1, 0.1)
                    res["steps"].append({"tvm_on": ok, "tvm": hex(v), "s": dt, "reads": n})
                    if not ok:
                        raise RuntimeError("TVM bit 0 no subió en 100 ms")
                write(ps_pa, (ps0 & ~(self.PS_CLEAR_ON_SET | 0xF)) | 0xF, "PS_GFX target 0xF")
                v, dt, n, ok = wait(ps_pa, lambda x: (x >> 4) & 0xF == 0xF, 0.2)
                res["steps"].append({"ps_on": ok, "ps": hex(v), "s": dt, "reads": n})
                if not ok:
                    raise RuntimeError("PS actual no llegó a 0xF en 200 ms")
                res["powered_probe"] = G.probe(p, hv.u, adt=adt, log=lambda m: self.log("gpu-power: " + m),
                                               text=False, iface=hv.iface)
                save()
            except Exception as error:  # noqa: BLE001
                res["faults"].append(repr(error))
            finally:
                ident = (res.get("powered_probe") or {}).get("identity") or {}
                keep = (os.environ.get("DBM_GPU_POWER_KEEP") == "1" and not res["faults"]
                        and ident.get("version") == "0xa021100" and ident.get("counts") == "0x11010a"
                        and ident.get("asc_control") == "0x0" and ident.get("core_mask") == "0x3ff"
                        and ident.get("pstate") == "0x0")
                res["kept_on"] = keep
                try:
                    if keep:  # sesión 1 de la GPU: el KMD (flags 0) espera el dominio ya encendido
                        raise StopIteration
                    cur = p.read32(ps_pa)
                    if (cur & 0xF) != (ps0 & 0xF):
                        write(ps_pa, (cur & ~(self.PS_CLEAR_ON_SET | 0xF)) | (ps0 & 0xF), "PS_GFX target restore")
                        v, dt, n, ok = wait(ps_pa, lambda x: (x >> 4) & 0xF == (ps0 >> 4) & 0xF, 0.2)
                        res["steps"].append({"ps_restored": ok, "ps": hex(v), "s": dt, "reads": n})
                    curt = p.read32(tvm_pa)
                    if curt != tvm0:
                        write(tvm_pa, tvm0, "TVM_GFX restore")
                except StopIteration:
                    self.log("gpu-power: DBM_GPU_POWER_KEEP=1 e identidad G16G B0: GFX se queda encendido")
                except Exception as error:  # noqa: BLE001
                    res["faults"].append("restore: %r" % (error,))
                try:
                    res["after"] = {"ps": hex(p.read32(ps_pa)), "tvm": hex(p.read32(tvm_pa))}
                except Exception as error:  # noqa: BLE001
                    res["faults"].append("after: %r" % (error,))
            ident = (res.get("powered_probe") or {}).get("identity")
            self.log("gpu-power: antes %s, pasos %s, identidad %s, después %s, fallos %s" % (
                res.get("before"), res["steps"], ident, res.get("after"), res["faults"]))
        except Exception as error:  # noqa: BLE001 - nunca tumba la sesión
            res["faults"].append(repr(error))
            self.log("gpu-power: falló: %r" % (error,))
        save()
        if self.vigil is not None:
            self.vigil.feed_in_pause(hv, "tras gpu-power")

    def sample_radio(self, hv):
        """DBM_RADIO_SAMPLE=1 (16-dic): con la config de la radio directa (DBM_RADIO_CFG_DIRECT) el host ya
        no ve los accesos del driver. En cada pausa lee, con la guarda del filtro ECAM, COMMAND/STATUS y
        BAR0_WINDOW de bus:00.0 y COMMAND/STATUS de 00.1: si la ventana cambia, AppleBcmWifi está vivo."""
        if os.environ.get("DBM_RADIO_SAMPLE") != "1":
            return
        page = getattr(hv, "windows_radio_cfg_direct", None)
        flt = getattr(getattr(hv, "_t8132_pcie_session", None), "_filter", None)
        if page is None or flt is None:
            return
        try:
            vals = tuple(flt.b.read(page + off, 32) for off in (0x04, 0x80, 0x1004))
        except Exception as error:  # noqa: BLE001 - una muestra nunca tumba la pausa
            self.log("radio: muestra fallida: %r" % (error,))
            return
        last = getattr(self, "_radio_last", None)
        self._radio_last = vals
        self._radio_n = getattr(self, "_radio_n", 0) + 1
        self._radio_changes = getattr(self, "_radio_changes", 0) + (1 if last and last[1] != vals[1] else 0)
        self.log("radio %d: 00.0 cmd/sts=%08x win=%08x | 00.1 cmd/sts=%08x | ventana cambió %d veces"
                 % ((self._radio_n,) + vals + (self._radio_changes,)))

    def enable_relink(self, hv):
        """relink (0016): con DBM_RELINK=1 y un proxyclient que lo sepa hacer, un corte del USB (el
        cable de pruebas hace falso contacto) reabre el puerto en vez de acabar la sesión. Hace falta
        el portador 0016, que espera al host y repite el START del intercambio cortado."""
        iface = getattr(hv, "iface", None)
        if os.environ.get("DBM_RELINK") != "1" or iface is None or not hasattr(iface, "enable_relink"):
            return False
        try:
            on = bool(iface.enable_relink())
        except Exception as error:  # noqa: BLE001
            self.log("relink: no se pudo activar: %r" % (error,))
            return False
        if on:
            self.attach_r0(iface)
        return on

    # -- v3: R0 (dbm_relink.py)
    def attach_r0(self, iface):
        try:
            import dbm_relink as R
            try:
                cfg = R.config()
            except ValueError as error:
                self.log("relink R0: configuración no válida (%s): valores por defecto" % (error,))
                cfg = dict(R.DEFAULTS)
            if cfg is None:
                self.log("relink R0: desactivado (DBM_R0=0): reenganche como en v2")
                return False
            if R.attach(iface, self, cfg):
                self.r0_iface = iface
                self.log("relink R0: activo (silencio %.1f s, %d sondeos de %.1f s, volcado hasta %d B)"
                         % (cfg["silence_s"], cfg["probes"], cfg["probe_wait_s"], cfg["hex_max"]))
                return True
        except Exception as error:  # noqa: BLE001 - sin R0 el reenganche sigue como en v2
            self.log("relink R0: no se pudo enganchar: %r" % (error,))
        return False

    def r0_can_probe(self):
        hv = self.hv
        return not self.busy and not getattr(hv, "_in_handler", False)

    def r0_outstanding(self):
        return self.outstanding

    def r0_probe_sent(self):
        """Con el HV corriendo, el primer byte del NOP es una interrupción de usuario: es una pausa pedida."""
        if self.outstanding is None:
            self.outstanding = time.monotonic()

    def r0_restore_outstanding(self, value):
        self.outstanding = value

    def r0_parked(self, iface):
        """El HV contestó al NOP sin START: está en uartproxy_run() del START que se perdió en la reapertura (en
        las cinco sesiones, START(HV, USER_INTERRUPT)). Se atiende por el camino de las pausas (exc): WDT y EXIT
        HANDLED. handle_boot() lleva la cuenta de intercambios y recoge un UartLinkReset como con un START real."""
        hv = self.hv
        reason, code = int(self.START.HV), int(self.HV_EVENT.USER_INTERRUPT)
        self.log("relink R0: HV aparcado en el proxy tras el reenganche: se entrega START %d/%d (info=0) al "
                 "camino de las pausas" % (reason, code))
        if self.outstanding is None:
            self.outstanding = time.monotonic()
        self.r0_synthetic = True
        try:
            iface.handle_boot(struct.pack("<IIQ", reason, code, 0).ljust(24, b"\0"))
        finally:
            self.r0_synthetic = False
        if self.vigil is not None:
            self.vigil.event("r0-parked", feeds=self.vigil.feeds, state=self.vigil.state)
        if hv is not None and getattr(hv, "_in_handler", False):
            self.log("relink R0: aviso: el HV sigue marcado dentro de un manejador")

    def write_break(self, hv):
        if hv is None or self.busy or getattr(hv, "_in_handler", False):
            return False
        hv.iface.dev.write(b"!")
        return True

    def request_pause(self, hv, why):
        """Un solo '!' en vuelo. Con SIGALRM/SIGUSR1 bloqueadas mientras se decide: si un temporizador
        llegase entre la comprobación y la escritura saldrían dos '!' y el segundo abortaría al invitado."""
        mask = {signal.SIGALRM, signal.SIGUSR1}
        old = signal.pthread_sigmask(signal.SIG_BLOCK, mask)
        try:
            if hv is None or self.busy or getattr(hv, "_in_handler", False):
                return False            # dentro de una pausa: el manejador mira el trabajo pendiente al acabar
            if self.outstanding is not None:
                return True             # el '!' en vuelo sirve también para esto
            self.outstanding = time.monotonic()
            hv.iface.dev.write(b"!")
            return True
        finally:
            signal.pthread_sigmask(signal.SIG_SETMASK, old)

    def pause(self, hv):                # compatibilidad (pruebas antiguas)
        return self.request_pause(hv, "pausa")

    def on_diag_signal(self, signum, frame):
        try:
            self._on_diag_signal()
        except Exception as error:  # noqa: BLE001 - v2: nada sale de un manejador de señal
            raw_out("[DBM] diagnóstico: error en el manejador de SIGUSR1 (ignorado): %r\n" % (error,))

    def _on_diag_signal(self):
        if self.diag_pending:
            return
        reason = "runner"
        try:
            reason = open(os.path.join(self.diag.get("dir", ""), "REQUEST")).read().strip()[:80] or reason
        except OSError:
            pass
        self.diag_count += 1
        self.diag_pending = {"reason": reason, "n": self.diag_count}
        self.log("diagnóstico pedido (%s): pausando el HV" % reason)
        if self.hv is not None:
            self.request_pause(self.hv, "diagnóstico")
        else:
            self.diag_pending = None
            self.finish_diag({"reason": reason, "error": "el invitado aún no ha arrancado (sin HV)"})

    # -- parches
    def apply_patch(self, hv, item):
        spec = item["spec"]
        item["done"] = True
        srch = spec["search"]
        t0 = time.monotonic()
        hits, why = C.find_pattern(hv.iface.readmem, srch["start"], srch["end"], srch["step"], srch["pattern"],
                                   srch["max_hits"], srch["budget_s"])
        self.log("parche %s: búsqueda %.1f s (%s), %d hallazgo(s) %s" % (
            spec["name"], time.monotonic() - t0, why, len(hits), [hex(h) for h in hits]),
            patch=spec["name"], hits=[hex(h) for h in hits])
        ba = getattr(getattr(hv, "u", None), "ba", None)
        dram = (C.DRAM_BASE, C.DRAM_BASE + (1 << 40))
        if ba is not None:
            dram = (int(ba.phys_base), int(ba.phys_base) + int(ba.mem_size))
        summary = {"patch": spec["name"], "hits": len(hits), "results": []}
        for hit in hits:
            res = C.apply_patch(hv.p.read32, hv.p.write32, spec, hit, item["groups"], dram,
                                log=lambda m: self.log("  " + m))
            summary["results"].extend(res)
        bad = [r for r in summary["results"] if r.get("status") not in ("ok", "already")]
        self.log("parche %s: %d escrituras, %d sin aplicar" % (spec["name"], len(summary["results"]), len(bad)),
                 summary=summary)

    # -- diagnóstico
    def finish_diag(self, rec):
        ddir = self.diag.get("dir")
        if not ddir:
            return
        os.makedirs(ddir, exist_ok=True)
        with open(os.path.join(ddir, "diag.json"), "w") as stream:
            json.dump(rec, stream, indent=2, ensure_ascii=False)
        with open(os.path.join(ddir, "DONE"), "w") as stream:
            stream.write(iso() + "\n")

    def console_text(self, hv):
        try:
            tty_log = getattr(hv.iface, "tty_log", None)
            if tty_log is not None:
                tty_log.flush()
        except Exception:  # noqa: BLE001
            pass
        path = os.path.join(self.out, "console.log") if self.out else None
        try:
            with open(path, errors="replace") as stream:
                return stream.read()
        except (OSError, TypeError):
            return ""

    def run_diag(self, hv, info, req):
        ddir = self.diag.get("dir") or os.path.join(self.out or ".", "..", "diag")
        os.makedirs(ddir, exist_ok=True)
        rec = {"reason": req["reason"], "n": req["n"], "started_utc": iso(), "modules": {}}
        state = {}

        def step(name, fn):
            if self.vigil is not None:
                self.vigil.feed_in_pause(hv, "diagnóstico: " + name)   # las lecturas largas no dejan vencer el watchdog
            t = time.monotonic()
            try:
                rec["modules"][name] = dict({"ok": True}, **(fn() or {}))
            except Exception as error:  # noqa: BLE001 - cada parte por separado
                rec["modules"][name] = {"ok": False, "error": repr(error)[:500]}
            rec["modules"][name]["seconds"] = round(time.monotonic() - t, 2)

        def registers():
            ctx = self.ExcInfo.parse(hv.iface.readmem(info, self.ExcInfo.sizeof()))
            state["ctx"] = ctx
            spsr = _reg(ctx.spsr)
            lines = ["cpu %d mpidr %#x elr %#x (pa %#x) spsr %#x esr %#x far %#x (pa %#x)" % (
                ctx.cpu_id, ctx.mpidr, ctx.elr, ctx.elr_phys, spsr, _reg(ctx.esr), ctx.far, ctx.far_phys),
                "sp_el0 %#x sp_el1 %#x sp_el2 %#x" % tuple(ctx.sp)]
            for i in range(0, 31, 4):
                lines.append("x%-2d.. %s" % (i, " ".join("%016x" % ctx.regs[j] for j in range(i, min(i + 4, 31)))))
            sysregs = {}
            for name in SYSREGS:
                try:
                    sysregs[name] = "%#x" % hv.u.mrs(getattr(self.sysreg, name))
                except Exception as error:  # noqa: BLE001
                    sysregs[name] = "error: %r" % (error,)
            lines += ["%s %s" % kv for kv in sysregs.items()]
            open(os.path.join(ddir, "registers.txt"), "w").write("\n".join(lines) + "\n")
            try:
                state["ttbr1"] = int(sysregs["TTBR1_EL12"], 16)
            except (ValueError, KeyError):
                pass
            return {"cpu": int(ctx.cpu_id), "elr": "%#x" % ctx.elr, "esr": "%#x" % _reg(ctx.esr),
                    "spsr": "%#x" % spsr, "far": "%#x" % ctx.far, "ttbr1": sysregs.get("TTBR1_EL12")}

        text = self.console_text(hv)
        kinfo = C.kernel_info(text)

        def mem():
            if "mem" not in state:
                if "ttbr1" not in state:
                    raise RuntimeError("sin TTBR1_EL12")
                state["mem"] = C.GuestMemory(hv.p.read64, hv.iface.readmem, state["ttbr1"])
            return state["mem"]

        def bugcheck():
            if not kinfo:
                raise RuntimeError("la consola no trae 'resolved ntoskrnl exports'")
            vals = None
            try:
                vals = [mem().q(kinfo["kbase"] + kinfo["kbc"] + 8 * i) for i in range(5)]
            except RuntimeError:
                pass
            if (vals is None or vals[0] is None) and kinfo.get("kpa"):
                vals = [hv.p.read64(kinfo["kpa"] + kinfo["kbc"] + 8 * i) for i in range(5)]
            out = {"kbase": "%#x" % kinfo["kbase"], "code": None if not vals or vals[0] is None else "%#x" % vals[0],
                   "args": ["%#x" % v if v is not None else None for v in (vals or [None] * 5)[1:]]}
            open(os.path.join(ddir, "bugcheck.json"), "w").write(json.dumps(out, indent=2) + "\n")
            return out

        def modules():
            if not kinfo or not kinfo.get("psl"):
                raise RuntimeError("sin PsLoadedModuleList en la consola")
            mods = C.module_list(mem(), kinfo["kbase"] + kinfo["psl"])
            state["modules"] = mods
            open(os.path.join(ddir, "modules.txt"), "w").write(
                "".join("%#x %#x %s\n" % m for m in mods))
            return {"count": len(mods)}

        def stack():
            ctx = state["ctx"]
            spsr = _reg(ctx.spsr)
            sp = ctx.sp[0] if (spsr & 0xf) == 4 else ctx.sp[1]
            syms = C.load_symbols(self.diag.get("symbols"))
            mods = state.get("modules") or []
            m = mem()
            size = int(self.diag.get("stack_kib", 24)) << 10
            raw = m.bytes(sp & ~7, size)

            def read32_va(va):
                pa = m.pa(va)
                return None if pa is None else hv.p.read32(pa)
            lines, frames = ["sp %#x (%s), %d bytes" % (sp, "SP_EL0" if (spsr & 0xf) == 4 else "SP_EL1", size)], []
            for off in range(0, len(raw) - 7, 8):
                val = int.from_bytes(raw[off:off + 8], "little")
                sym = C.symbolize(val, mods, syms)
                if sym:
                    ret = C.is_return_address(read32_va, val)
                    lines.append("[%#x] %016x %s%s" % ((sp & ~7) + off, val, sym, "  <- ret" if ret else ""))
                    if ret:
                        frames.append(sym)
            for label, addr in (("elr", ctx.elr), ("lr", ctx.regs[30])):
                lines.insert(1, "%s %#x %s" % (label, addr, C.symbolize(addr, mods, syms) or ""))
            open(os.path.join(ddir, "stack.txt"), "w").write("\n".join(lines) + "\n")
            return {"frames": frames[:40]}

        def halext():
            cfg = dict(DEFAULT_HALEXT, **(self.diag.get("halext") or {}))
            base = None
            found = re.findall(cfg["image_regex"], text) if cfg.get("image_regex") else []
            if found:
                base = int(found[-1] if isinstance(found[-1], str) else found[-1][0], 16)
            if base is None:
                for mbase, _, name in state.get("modules") or []:
                    if name.lower() == cfg["module"].lower():
                        base = mbase
            if base is None:
                raise RuntimeError("no encuentro la base de %s" % cfg["module"])
            m = mem()
            idx = int.from_bytes(m.bytes(base + int(cfg["index_rva"], 16), 4), "little")
            raw = m.bytes(base + int(cfg["trace_rva"], 16), 4 * int(cfg["trace_count"]))
            trace = [int.from_bytes(raw[i:i + 4], "little") for i in range(0, len(raw), 4)]
            prog_raw = m.bytes(base + int(cfg["progress_rva"], 16), 4)
            out = {"dll_base": "%#x" % base, "trace_index": idx, "trace": trace[:max(1, min(idx or 32, 32))],
                   "progress": "%#x" % int.from_bytes(prog_raw, "little")}
            if cfg.get("knobs_rva"):
                # Bloque de mandos de la DLL r2: lo que eligió NtasiRegisterAic (línea virtual y transporte de IPI).
                raw = m.bytes(base + int(cfg["knobs_rva"], 16), 40)
                knobs = C.parse_knobs(raw)
                out["knobs"] = knobs if knobs is not None else {"error": "sin cabecera NTASIKNB v1 en %s" % cfg["knobs_rva"],
                                                                "raw": raw[:16].hex()}
            if cfg.get("ipi_via_hvc_rva"):
                out["ipi_via_hvc"] = m.bytes(base + int(cfg["ipi_via_hvc_rva"], 16), 1)[0]
            if cfg.get("vline_rva"):
                out["gtdt_virtual_line"] = int.from_bytes(m.bytes(base + int(cfg["vline_rva"], 16), 4), "little")
            open(os.path.join(ddir, "halext-trace.json"), "w").write(json.dumps(out, indent=2) + "\n")
            return out

        def acpi():
            ranges = [(int(a, 16), int(b, 16)) for a, b in (self.diag.get("acpi_ranges") or DEFAULT_ACPI_RANGES)]
            budget = float(self.diag.get("acpi_budget_s", 60))
            t0, rsdp, scanned = time.monotonic(), None, 0
            for lo, hi in ranges:
                for base in range(lo, hi, 0x100000):
                    if time.monotonic() - t0 > budget:
                        break
                    blk = hv.iface.readmem(base, min(0x100000, hi - base))
                    scanned += len(blk)
                    at = blk.find(b"RSD PTR ")
                    while at >= 0:
                        cand = blk[at:at + 36]
                        if at % 16 == 0 and len(cand) == 36 and sum(cand[:20]) & 0xff == 0 and cand[15] >= 2 \
                                and sum(cand) & 0xff == 0:
                            rsdp = base + at
                            break
                        at = blk.find(b"RSD PTR ", at + 1)
                    if rsdp:
                        break
                if rsdp or time.monotonic() - t0 > budget:
                    break
            out = {"rsdp": None if rsdp is None else "%#x" % rsdp, "scanned_mib": round(scanned / 2 ** 20, 1),
                   "tables": []}
            if rsdp is None:
                return out
            import struct
            head = hv.iface.readmem(rsdp, 36)
            xsdt = struct.unpack_from("<Q", head, 24)[0]
            xh = hv.iface.readmem(xsdt, 36)
            xlen = struct.unpack_from("<I", xh, 4)[0]
            if not 36 <= xlen <= 4096:
                raise RuntimeError("XSDT con longitud rara %d" % xlen)
            body = hv.iface.readmem(xsdt, xlen)
            adir = os.path.join(ddir, "acpi")
            os.makedirs(adir, exist_ok=True)
            for k in range(36, xlen, 8):
                addr = struct.unpack_from("<Q", body, k)[0]
                th = hv.iface.readmem(addr, 36)
                tlen = struct.unpack_from("<I", th, 4)[0]
                sig = th[:4].decode("latin1", "replace")
                tbl = hv.iface.readmem(addr, tlen) if 36 <= tlen <= 0x40000 else th
                safe = "".join(ch if ch.isalnum() else "_" for ch in sig)
                open(os.path.join(adir, "%02d-%s.bin" % (k // 8, safe)), "wb").write(tbl)
                out["tables"].append({"sig": sig, "addr": "%#x" % addr, "len": tlen, "checksum_ok": sum(tbl) & 0xff == 0})
            open(os.path.join(ddir, "acpi.json"), "w").write(json.dumps(out, indent=2) + "\n")
            return out

        def framebuffer():
            v = hv.u.ba.video
            png, stepx = C.framebuffer_png(hv.iface.readmem, int(v.base), int(v.stride), int(v.width),
                                           int(v.height), int(v.depth))
            open(os.path.join(ddir, "screen.png"), "wb").write(png)
            return {"width": int(v.width), "height": int(v.height), "step": stepx, "bytes": len(png)}

        step("registers", registers)
        step("bugcheck", bugcheck)
        step("modules", modules)
        step("stack", stack)
        step("halext", halext)
        if self.diag.get("acpi"):
            step("acpi", acpi)
        if self.diag.get("fb", True):
            step("framebuffer", framebuffer)
        rec["ended_utc"] = iso()
        self.log("diagnóstico %d hecho: %s" % (req["n"], {k: v.get("ok") for k, v in rec["modules"].items()}))
        self.finish_diag(rec)


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if "--" in argv:
        cut = argv.index("--")
        own, bw_args = argv[:cut], argv[cut + 1:]
    else:
        own, bw_args = argv, []
    pc = spec_path = None
    check = False
    i = 0
    while i < len(own):
        if own[i] == "--pc":
            pc = own[i + 1]
            i += 2
        elif own[i] == "--spec":
            spec_path = own[i + 1]
            i += 2
        elif own[i] == "--selfcheck":
            check = True
            i += 1
        else:
            print("dbm_launch: argumento desconocido %r" % own[i], file=sys.stderr)
            return 2
    if not pc:
        print("dbm_launch: falta --pc", file=sys.stderr)
        return 2
    if check:
        return selfcheck(pc)
    try:
        mods = load_modules(pc)
        import boot_windows
        if not hasattr(boot_windows, "main"):
            raise ImportError("boot_windows.py sin main()")
        spec = {}
        if spec_path:
            with open(spec_path) as stream:
                spec = json.load(stream)
        launch = Launch(pc, spec, bw_args)
        launch.install(*mods)
    except (ImportError, AttributeError, ValueError, OSError, KeyError) as error:
        print("DBM-INCOMPATIBLE %r" % (error,), flush=True)
        return INCOMPATIBLE
    if spec.get("vigil"):
        # Para el boot_windows.py falso de las pruebas de host (no hay HV de verdad que enganchar); el real lo ignora.
        os.environ["DBM_VIGIL_SPEC"] = json.dumps(spec["vigil"])
    sys.argv = ["boot_windows.py"] + bw_args
    return boot_windows.main()


if __name__ == "__main__":
    sys.exit(main())
