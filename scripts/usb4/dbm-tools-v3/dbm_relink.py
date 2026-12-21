# SPDX-License-Identifier: MIT
"""dbm-tools-v3 (18-dic, tarea R0): reenganche del USB recuperable cuando el START del HV se pierde.

Final que esto ataca (5 sesiones, 16-17 dic): rebote del USB con el invitado corriendo, reapertura fuera de
cualquier intercambio, una cola de 10-23 bytes sin sentido y después silencio total hasta que el WDT del Mac
(178 s) lo reinicia. Las cinco colas son el START(HV, USER_INTERRUPT) del portador pasado por la disciplina
N_TTY de Linux en modo cocinado (ISIG vacía la entrada con 0x03, IXON se come 0x11/0x13, VEOF guarda 0x04
como 0x00, VKILL 0x15 borra la línea) y luego puesto en crudo: el host no reconoce la trama, el portador se
queda en uartproxy_run() esperando peticiones (aparcado), descarta los '!' de la vigilancia (no son FF 55 AA)
y nadie ceba el WDT. Detalle y pruebas: encargo/r0-lanzador/INFORME.md.

Dos cambios, ambos sobre la UartInterface del proxyclient (sin copiarlo: subclase creada aquí y asignada a la
instancia con attach(), solo con DBM_RELINK=1 y para la ejecución del invitado):

1. Reapertura en crudo. v2 reabría con Serial(path) de pyserial: os.open() (cdc-acm sube DTR y el portador
   empieza a mandar) y ~200 líneas de Python después tcsetattr() a crudo; lo que llegue en medio lo procesa
   N_TTY con el termios que traiga el tty nuevo. open_raw(): os.open() y en seguida tcsetattr() con atributos
   crudos ya calculados, con SIGALRM/SIGUSR1 bloqueadas entre ambas, comprobación con tcgetattr() y solo
   entonces la Serial del proxyclient (segunda apertura del tty ya crudo; la primera se cierra sin ser el
   último cierre: sin HUPCL ni bajada de DTR). Lo ya recibido no se vacía: va al volcado de (a).
   La ventana del núcleo entre open() y tcsetattr() no se puede cerrar del todo sin root: se acorta a dos
   llamadas seguidas y queda registrada (termios que traía el tty y bytes ya en cola al ponerlo crudo).
   Que la ventana de v2 (decenas de µs) sea lo que dejó cocinado el tty NO está demostrado (las interrupciones de
   usuario llegan 44-560 ms después de reabrir): esto es una mitigación que puede no tener efecto; R0 es la
   defensa. El registro de cada reapertura (modo del tty nuevo, bytes ya en cola) es lo que lo decidirá.
   Si el enlace cae a mitad de la reapertura (termios.error u OSError de un tty colgado, también los que deja
   escapar pyserial 3.5), open_raw lo convierte en SerialException sin dejar descriptores abiertos y _relink
   reintenta hasta RELINK_WAIT_S, como con cualquier otra apertura fallida.

2. R0, tras cada reenganche fuera de intercambio (profundidad 0):
   (a) vuelca en hexadecimal al log lo que llega hasta sincronizar (primera trama válida), con tope;
   (b) si en silence_s no llega ni una línea de consola completa ni una trama válida, manda REQ_NOP (la
       misma petición que UartInterface.nop(), con las features ya activas para no cambiar
       disable_data_csums del portador), hasta `probes` veces, esperando probe_wait_s cada una;
   (c) si contesta el NOP sin START delante, el HV estaba aparcado en el proxy: se entrega a handle_boot()
       un START(HV, USER_INTERRUPT) con info=0 y lo atiende el camino de siempre de las pausas
       (dbm_launch: cebar el WDT y EXIT HANDLED, sin diagnóstico porque no hay ctx); si delante llega un
       START, el HV corría: ese START sigue por el camino normal (se le quita la respuesta al NOP para que
       no la lea el manejador);
   (d) sin respuesta: se deja de sondear y todo sigue como en v2. El WDT no se toca.
"""
import os
import select
import signal
import struct
import sys
import termios
import time

clock = time.monotonic   # las pruebas lo cambian por un reloj virtual

WDT_MAX_S = 178
DEFAULTS = {"silence_s": 5.0, "probes": 3, "probe_wait_s": 2.0, "hex_max": 4096, "watch_s": 120.0,
            "slice_s": 0.25}
ENV = (("silence_s", "DBM_R0_SILENCE_S", 1.0, 60.0, float),
       ("probes", "DBM_R0_PROBES", 1, 10, int),
       ("probe_wait_s", "DBM_R0_PROBE_WAIT_S", 0.5, 10.0, float),
       ("hex_max", "DBM_R0_HEX_MAX", 256, 65536, int))

# Lo que deja una línea en modo cocinado (N_TTY): con cualquiera de estos el flujo del proxy se altera.
COOKED = {"iflag": ("IGNBRK", "BRKINT", "PARMRK", "ISTRIP", "INLCR", "IGNCR", "ICRNL", "IXON", "IXOFF",
                    "IXANY", "IUCLC", "IMAXBEL"),
          "oflag": ("OPOST",),
          "lflag": ("ICANON", "ISIG", "IEXTEN", "ECHO", "ECHOE", "ECHOK", "ECHONL", "ECHOCTL", "ECHOKE",
                    "ECHOPRT", "XCASE")}
_IDX = {"iflag": 0, "oflag": 1, "lflag": 3}
REQUIRED = ("_relink", "_link_lost", "readfull", "_reply_once", "handle_boot", "handle_event", "unkhandler",
            "checksum", "REQ_NOP", "REQ_BOOT", "REQ_EVENT", "ST_OK", "REPLY_LEN", "CMD_LEN", "RELINK_WAIT_S",
            "_usb_product", "enable_relink")


def config(env=None):
    """None con DBM_R0=0 (v3 se comporta como v2); si no, los valores de ENV dentro de sus límites. ValueError
    si alguno no vale: el lanzador lo anota y usa DEFAULTS."""
    env = os.environ if env is None else env
    if env.get("DBM_R0", "1") == "0":
        return None
    cfg = dict(DEFAULTS)
    for key, var, lo, hi, typ in ENV:
        raw = env.get(var)
        if raw is None or raw == "":
            continue
        val = typ(raw)
        if not lo <= val <= hi:
            raise ValueError("%s=%r fuera de %s..%s" % (var, raw, lo, hi))
        cfg[key] = val
    worst = cfg["silence_s"] + cfg["probes"] * cfg["probe_wait_s"]
    if worst > WDT_MAX_S / 2:
        raise ValueError("silencio + sondeos = %.1f s: más de la mitad del WDT (%d s)" % (worst, WDT_MAX_S))
    return cfg


def cooked_flags(attrs):
    """Nombres de los indicadores de modo cocinado que siguen puestos en una lista de tcgetattr()."""
    bad = []
    for field, names in COOKED.items():
        value = attrs[_IDX[field]]
        for name in names:
            bit = getattr(termios, name, 0)
            if bit and value & bit:
                bad.append(name)
    return bad


def describe(attrs):
    """Resumen corto para el log: los indicadores que cambian el flujo y la velocidad."""
    bad = cooked_flags(attrs)
    return "crudo" if not bad else "cocinado (%s)" % ",".join(bad)


def raw_attrs(baudrate):
    """Atributos crudos 8N1 sin control de flujo, como los deja pyserial, con HUPCL como el termios inicial
    de cdc-acm (el cierre se comporta igual que en v2). Todos los caracteres de control a 0 (desactivados)."""
    speed = getattr(termios, "B%d" % int(baudrate))
    cflag = termios.CS8 | termios.CREAD | termios.CLOCAL | termios.HUPCL
    cc = [b"\x00"] * termios.NCCS
    cc[termios.VMIN] = 0
    cc[termios.VTIME] = 0
    return [0, 0, cflag, 0, speed, speed, cc]


def tiocinq(fd):
    try:
        import fcntl
        return struct.unpack("I", fcntl.ioctl(fd, termios.TIOCINQ, b"\0\0\0\0"))[0]
    except OSError:
        return -1


def _close_fd(fd):
    """os.close sin excepciones: en Linux el descriptor queda liberado aunque close() devuelva EIO."""
    if fd is None:
        return
    try:
        os.close(fd)
    except OSError:
        pass


def _close_dev(dev):
    try:
        dev.close()
    except Exception:  # noqa: BLE001 - cerrar lo abierto a medias; el error que cuenta es el de la apertura
        pass


def open_raw(path, baudrate, serial_cls, serial_exc):
    """Abre el tty y lo deja crudo antes de que el proceso lea un solo byte. Devuelve (Serial, info).

    Cualquier fallo sale como serial_exc (lo único que recoge el bucle de _relink, que entonces reintenta) y sin
    descriptores abiertos: también un termios.error u OSError de un tty que se cuelga a mitad de la apertura (en
    Python 3.14 termios.error no hereda de OSError ni de SerialException), incluidos los que pyserial 3.5 deja
    escapar de Serial() (tcsetattr de serialposix.py:517, ioctl de DTR/RTS de :339-342)."""
    attrs = raw_attrs(baudrate)
    blocked = {signal.SIGALRM, signal.SIGUSR1}
    old = signal.pthread_sigmask(signal.SIG_BLOCK, blocked)
    fd = None
    try:
        t0 = time.perf_counter()
        try:
            fd = os.open(path, os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK)
        except OSError as error:
            raise serial_exc(error.errno, "could not open port %s: %s" % (path, error))
        try:
            before = termios.tcgetattr(fd)          # solo para el log: qué termios trae el tty nuevo
            termios.tcsetattr(fd, termios.TCSANOW, attrs)
        except termios.error as error:
            _close_fd(fd)
            fd = None
            raise serial_exc("tcsetattr crudo fallido en %s: %s" % (path, error))
        window_us = (time.perf_counter() - t0) * 1e6
    finally:
        signal.pthread_sigmask(signal.SIG_SETMASK, old)
    dev = None
    try:
        try:
            bad = cooked_flags(termios.tcgetattr(fd))
            if bad:
                raise serial_exc("%s sigue sin modo crudo tras tcsetattr: %s" % (path, ",".join(bad)))
            queued = tiocinq(fd)
            dev = serial_cls(path, baudrate)        # 2.ª apertura del tty ya crudo (el Serial del proxyclient no vacía)
            bad = cooked_flags(termios.tcgetattr(dev.fileno()))
            if bad:
                raise serial_exc("%s sin modo crudo tras abrir pyserial: %s" % (path, ",".join(bad)))
        except serial_exc:
            raise                                   # SerialException hereda de OSError: no se reenvuelve
        except (termios.error, OSError) as error:
            raise serial_exc("el enlace cayó durante la reapertura en crudo de %s: %s %s"
                             % (path, type(error).__name__, error))
    except BaseException:
        if dev is not None:
            _close_dev(dev)
        raise
    finally:
        _close_fd(fd)                               # dev lo sigue teniendo abierto: no es el último cierre
    return dev, {"window_us": round(window_us, 1), "before": describe(before), "queued": queued}


def wait_readable(dev, timeout):
    """True si hay bytes que leer antes de `timeout` s. Los falsos de las pruebas traen r0_wait()."""
    probe = getattr(dev, "r0_wait", None)
    if probe is not None:
        return bool(probe(timeout))
    if in_waiting(dev):
        return True
    try:
        fd = dev.fileno()
    except Exception:  # noqa: BLE001
        time.sleep(timeout)
        return in_waiting(dev) > 0
    ready, _, _ = select.select([fd], [], [], max(0.0, timeout))
    return bool(ready)


def in_waiting(dev):
    try:
        return int(dev.in_waiting)
    except Exception:  # noqa: BLE001 - un puerto caído lo detecta la lectura (SerialException)
        return 0


def frames(iface, buf):
    """Tramas de 36 B con suma válida en buf: [(offset, tipo, estado, datos)] (no mira REQ_EVENT)."""
    out = []
    i = buf.find(b"\xff\x55\xaa")
    n = iface.REPLY_LEN
    while 0 <= i <= len(buf) - n:
        frame = bytes(buf[i:i + n])
        ftype, status, data, csum = struct.unpack("<Ii24sI", frame)
        if ftype != iface.REQ_EVENT and iface.checksum(frame[:-4]) == csum:
            out.append((i, ftype, status, data))
            i = buf.find(b"\xff\x55\xaa", i + n)
        else:
            i = buf.find(b"\xff\x55\xaa", i + 1)
    return out


def compatible(cls):
    """Lo que falta en la UartInterface para enganchar R0 ([] si nada)."""
    return [name for name in REQUIRED if not hasattr(cls, name)]


_SUBCLASSES = {}


def subclass_for(base):
    if base in _SUBCLASSES:
        return _SUBCLASSES[base]
    mod = sys.modules[base.__module__]
    SerialException, UartLinkReset = mod.SerialException, mod.UartLinkReset
    UartTimeout, UartCMDError, Serial = mod.UartTimeout, mod.UartCMDError, mod.Serial

    class R0UartInterface(base):
        R0_V3 = True

        def _r0_init(self, host, cfg):
            self._r0_host = host
            self._r0_cfg = cfg
            self._r0 = None            # vigilancia tras un reenganche fuera de intercambio
            self._r0_pb = bytearray()  # bytes devueltos al flujo: readfull los sirve antes que el puerto
            self._r0_owed = 0          # respuestas a sondeos NOP que aún pueden llegar
            self._r0_tail = b""
            self._r0_opener = None     # pruebas: sustituye a open_raw
            self._r0_last_open = None
            self._r0_stats = {"outside": 0, "probes": 0, "parked": 0, "running": 0, "no_answer": 0,
                              "absorbed": 0, "resyncs": 0, "raw_opens": 0}

        def _r0_log(self, msg):
            host = getattr(self, "_r0_host", None)
            if host is not None:
                host.log("relink R0: " + msg)
            else:
                print("[relink] R0: " + msg, file=sys.stderr, flush=True)

        # -- 1. reapertura en crudo (mismo bucle que UartInterface._relink de proxyclient-m7e; solo cambia la apertura)
        def _relink(self):
            old = self.dev
            timeout = getattr(old, "timeout", None)
            try:
                old.close()
            except Exception:  # noqa: BLE001
                pass
            deadline = time.monotonic() + self.RELINK_WAIT_S
            while time.monotonic() < deadline:
                if not os.path.exists(self.devpath):
                    time.sleep(0.1)
                    continue
                product = self._usb_product(self.devpath)
                if product is None:
                    time.sleep(0.1)
                    continue
                if self.relink_product is not None and product != self.relink_product:
                    print("[relink] the device back on the link is %r, not the carrier (%r): not "
                          "reattaching" % (product, self.relink_product), file=sys.stderr, flush=True)
                    return False
                time.sleep(0.2)  # let udev settle (permissions), as __init__ does
                raw_error = None
                try:
                    dev, info = (self._r0_opener or open_raw)(self.devpath, self.baudrate, Serial,
                                                              SerialException)
                except SerialException as error:
                    # Sin empeorar v2: si la apertura en crudo falla, la de siempre (Serial del proxyclient).
                    raw_error = error
                    try:
                        dev = Serial(self.devpath, self.baudrate)
                    except (SerialException, termios.error, OSError) as error2:
                        # termios.error/OSError: el enlace cayó dentro de Serial() (pyserial 3.5 no los convierte;
                        # en v2 salían del bucle y acababan la sesión): se reintenta como cualquier otro fallo
                        self._r0_log("reapertura fallida (en crudo: %s; como v2: %s %s); otra en 0,3 s"
                                     % (error, type(error2).__name__, error2))
                        time.sleep(0.3)
                        continue
                    info = {"fallback": True}
                try:
                    dev.timeout = timeout   # pyserial: _reconfigure_port() -> tcgetattr (y tcsetattr si cambia algo)
                except (SerialException, termios.error, OSError) as error:
                    # v2 hacía lo mismo fuera de todo try: el enlace que cae aquí acababa la sesión
                    _close_dev(dev)
                    self._r0_log("el enlace cayó al ajustar el puerto reabierto (%s %s); otra en 0,3 s"
                                 % (type(error).__name__, error))
                    time.sleep(0.3)
                    continue
                if raw_error is not None:
                    self._r0_stats["v2_opens"] = self._r0_stats.get("v2_opens", 0) + 1
                    self._r0_log("apertura en crudo fallida (%s): abierto como en v2 (Serial del proxyclient), sin "
                                 "la garantía de modo crudo antes del primer byte" % (raw_error,))
                else:
                    self._r0_stats["raw_opens"] += 1
                    self._r0_log("puerto reabierto y en crudo antes de leer: tty nuevo %s, os.open+tcsetattr "
                                 "%.0f us, %s B ya en cola" % (info.get("before"), info.get("window_us", -1),
                                                                info.get("queued")))
                self._r0_last_open = info
                self.dev = dev
                return True
            return False

        def _link_lost(self, error):
            try:
                base._link_lost(self, error)
            except UartLinkReset:
                if self._exchange_depth == 0:
                    self._r0_arm()
                raise

        # -- 2. R0
        def _r0_arm(self):
            if self._r0 is not None:
                self._r0_end("otro reenganche antes de sincronizar")
            if self._r0_pb:
                self._r0_log("descartados %d B leídos del enlace anterior y no procesados: %s"
                             % (len(self._r0_pb), bytes(self._r0_pb[:256]).hex()))
                self._r0_pb.clear()
            now = clock()
            self._r0 = {"t0": now, "life": now, "cap": bytearray(), "total": 0, "dumped": 0,
                        "trunc": False, "state": "watch"}
            self._r0_tail = b""
            self._r0_stats["outside"] += 1
            cfg = self._r0_cfg
            self._r0_log("reenganche fuera de intercambio: se vuelca lo recibido hasta sincronizar (tope %d B); "
                         "sondeo REQ_NOP tras %.1f s sin consola ni trama (%d x %.1f s)"
                         % (cfg["hex_max"], cfg["silence_s"], cfg["probes"], cfg["probe_wait_s"]))

        def _r0_capture(self, block):
            st = self._r0
            if st is None:
                return
            st["total"] += len(block)
            room = self._r0_cfg["hex_max"] - (st["dumped"] + len(st["cap"]))
            if room > 0:
                st["cap"] += block[:room]
            if len(block) > room:
                st["trunc"] = True

        def _r0_dump(self, why):
            st = self._r0
            if st is None:
                return
            cap = st["cap"]
            self._r0_log("volcado (%s): %d B desde la reapertura, %d en este tramo%s"
                         % (why, st["total"], len(cap), ", tope alcanzado" if st["trunc"] else ""))
            for i in range(0, len(cap), 64):
                self._r0_log("  +%04x %s" % (st["dumped"] + i, bytes(cap[i:i + 64]).hex()))
            st["dumped"] += len(cap)
            cap.clear()

        def _r0_end(self, why):
            if self._r0 is None:
                return
            self._r0_dump(why)
            self._r0 = None
            self._r0_tail = b""

        def _r0_at_boundary(self):
            tail = self._r0_tail
            return not (tail.endswith(b"\xff") or tail.endswith(b"\xff\x55") or tail.endswith(b"\xff\x55\xaa"))

        def _r0_dev_read(self, n):
            if self._r0 is not None:
                avail = in_waiting(self.dev)
                n = min(n, avail) if avail else 1
            try:
                block = self.dev.read(n)
            except SerialException as error:
                self._link_lost(error)
            if block:
                self._r0_capture(block)
            return block

        def readfull(self, size):
            if self._r0 is None and not self._r0_pb:
                return base.readfull(self, size)
            d = b""
            while len(d) < size:
                if not self._r0_pb and self._r0 is not None:
                    self._r0_wait(len(d), size)
                if self._r0_pb:
                    k = size - len(d)
                    d += bytes(self._r0_pb[:k])
                    del self._r0_pb[:k]
                    continue
                block = self._r0_dev_read(size - len(d))
                if not block:
                    raise UartTimeout("Expected %d bytes, got %d bytes" % (size, len(d)))
                d += block
            if self._r0 is not None:
                self._r0_tail = (self._r0_tail + d)[-3:] if size == 1 else b""
            return d

        def _r0_wait(self, have, size):
            """Hasta que haya bytes. Con silence_s de silencio: sondeo (en el borde de una trama) o, con una
            trama a medias, UartLinkReset para que reply() vuelva a sincronizar desde cero (profundidad 0)."""
            cfg = self._r0_cfg
            limit = getattr(self.dev, "timeout", None)       # finito (p. ej. al abortar): como la lectura de v2
            until = None if limit is None else clock() + limit
            while self._r0 is not None and not self._r0_pb:
                if wait_readable(self.dev, cfg["slice_s"] if until is None else
                                 max(0.0, min(cfg["slice_s"], until - clock()))):
                    return
                if until is not None and clock() >= until:
                    raise UartTimeout("Expected %d bytes, got %d bytes" % (size, have))
                st = self._r0
                if st is None:
                    return
                now = clock()
                if now - st["t0"] > cfg["watch_s"]:
                    self._r0_end("sin sincronizar en %.0f s: se deja de vigilar, como v2" % cfg["watch_s"])
                    return
                if st["state"] != "watch" or now - st["life"] < cfg["silence_s"]:
                    continue
                if have or size > 1 or not self._r0_at_boundary():
                    if self._exchange_depth != 0:
                        st["state"] = "inside"      # no debería pasar: R0 acaba con la primera trama válida
                        continue
                    self._r0_stats["resyncs"] += 1
                    self._r0_log("%.1f s de silencio con una trama a medias (%d de %d B pedidos): se descarta "
                                 "y se vuelve a sincronizar" % (now - st["life"], have, size))
                    self._r0_tail = b""
                    raise UartLinkReset("R0: resincronizar tras el silencio")
                self._r0_probe()

        def _r0_send_nop(self):
            payload = struct.pack("<Q", int(self.enabled_features)).ljust(self.CMD_LEN, b"\x00")
            command = struct.pack("<I", self.REQ_NOP) + payload
            command += struct.pack("<I", self.checksum(command))
            err = None
            old = signal.pthread_sigmask(signal.SIG_BLOCK, {signal.SIGALRM, signal.SIGUSR1})
            try:
                try:
                    self.dev.write(command)  # sin '!' de la vigilancia en medio de la petición
                except SerialException as error:
                    err = error
            finally:
                signal.pthread_sigmask(signal.SIG_SETMASK, old)
            if err is not None:
                self._link_lost(err)

        def _r0_probe(self):
            st, cfg, host = self._r0, self._r0_cfg, self._r0_host
            self._r0_dump("%.1f s sin consola ni trama válida tras la reapertura" % (clock() - st["life"]))
            st["state"] = "probing"
            buf = bytearray()
            nop = start = None
            prev_outstanding = host.r0_outstanding() if host is not None else None
            sent = 0
            for attempt in range(1, cfg["probes"] + 1):
                if host is not None and not host.r0_can_probe():
                    self._r0_log("sondeo %d: no se envía (el lanzador aborta el invitado o está en un manejador)"
                                 % attempt)
                    break
                self._r0_send_nop()
                sent += 1
                self._r0_owed += 1
                self._r0_stats["probes"] += 1
                if host is not None:
                    host.r0_probe_sent()
                self._r0_log("sondeo %d/%d: REQ_NOP (features 0x%x); hasta %.1f s de espera"
                             % (attempt, cfg["probes"], int(self.enabled_features), cfg["probe_wait_s"]))
                deadline = clock() + cfg["probe_wait_s"]
                while clock() < deadline:
                    if not wait_readable(self.dev, max(0.0, min(cfg["slice_s"], deadline - clock()))):
                        continue
                    avail = in_waiting(self.dev) or 1
                    try:
                        block = self.dev.read(avail)
                    except SerialException as error:
                        self._link_lost(error)  # lo ya leído está en la captura: lo vuelca _r0_arm
                    if not block:
                        continue
                    self._r0_capture(block)
                    buf += block
                    found = frames(self, buf)
                    nop = next((f for f in found if f[1] == self.REQ_NOP), None)
                    start = next((f for f in found if f[1] == self.REQ_BOOT and f[2] == self.ST_OK
                                  and (nop is None or f[0] < nop[0])), None)
                    if nop is not None:
                        break
                if nop is not None or start is not None:
                    break
            if nop is not None:
                off = nop[0]
                self._r0_owed -= 1
                self._r0_pb += buf[:off] + buf[off + self.REPLY_LEN:]
                ended = next((f for f in frames(self, buf) if f[1] == self.REQ_PROXY and f[0] < off), None)
                if ended is not None and start is None:
                    # una respuesta REQ_PROXY delante (la de hv_start: el invitado terminó en ese momento): quien
                    # contestó al NOP es el proxy principal, no un intercambio aparcado; nada que reanudar
                    self._r0_log("respuesta REQ_PROXY delante de la del NOP: el invitado terminó; no se trata como "
                                 "aparcado")
                    st["state"] = "synced"
                    return
                if nop[2] == self.ST_OK:
                    feats = struct.unpack("<Q", nop[3][:8])[0]
                    if feats != int(self.enabled_features):
                        self._r0_log("el portador devolvió features 0x%x (había 0x%x): se adoptan, como nop()"
                                     % (feats, int(self.enabled_features)))
                        self.enabled_features = type(self.enabled_features)(feats)
                if start is not None:
                    self._r0_stats["running"] += 1
                    self._r0_log("el HV corría: el sondeo abrió un intercambio (START delante de la respuesta al "
                                 "NOP); el START sigue por el camino normal")
                    st["state"] = "synced"
                    return
                self._r0_stats["parked"] += 1
                self._r0_log("respuesta al NOP (estado %d) sin START delante: el HV estaba aparcado en el proxy "
                             "con el START perdido en la reapertura; se atiende como una pausa" % nop[2])
                st["state"] = "parked"
                if host is not None:
                    host.r0_parked(self)
                else:
                    self._r0_end("aparcado, sin lanzador que lo atienda")
                return
            self._r0_pb += buf
            if start is not None:
                self._r0_stats["running"] += 1
                self._r0_log("llegó un START sin la respuesta al NOP (llegará después y se descartará): "
                             "el START sigue por el camino normal")
                st["state"] = "synced"
                return
            if host is not None:
                host.r0_restore_outstanding(prev_outstanding)
            if not sent:
                self._r0_end("no se sondeó: se sigue como v2, el WDT del Mac sigue armado")
                return
            self._r0_stats["no_answer"] += 1
            self._r0_end("sin respuesta a %d sondeo(s) NOP: se sigue como v2, el WDT del Mac sigue armado" % sent)

        # -- sincronización y respuestas tardías a los sondeos
        def _reply_once(self, cmd, drop_stale=False):
            while True:
                try:
                    data = base._reply_once(self, cmd, drop_stale)
                except UartCMDError as error:
                    if (self._r0_owed > 0 and cmd != self.REQ_NOP
                            and str(error).endswith(", got 0x%08x" % self.REQ_NOP)):
                        self._r0_owed -= 1
                        self._r0_stats["absorbed"] += 1
                        self._r0_log("respuesta tardía a un sondeo NOP descartada (se esperaba 0x%08x)" % cmd)
                        continue
                    raise
                if self._r0 is not None:
                    self._r0_end("sincronizado: respuesta 0x%08x" % cmd)
                return data

        def handle_boot(self, data):
            if self._r0 is not None:
                reason, code = struct.unpack("<II", data[:8])
                synthetic = self._r0.get("state") == "parked"
                self._r0_end("sincronizado: START %d/%d%s" % (reason, code, " (sintético, HV aparcado)"
                                                               if synthetic else ""))
            return base.handle_boot(self, data)

        def handle_event(self, event_id, data):
            if self._r0 is not None:
                self._r0_end("sincronizado: evento %s" % (event_id,))
            return base.handle_event(self, event_id, data)

        def unkhandler(self, s):
            if self._r0 is not None and b"\n" in bytes(s):
                self._r0["life"] = clock()   # una línea de consola completa: el HV está vivo
            return base.unkhandler(self, s)

    R0UartInterface.__name__ = "R0" + base.__name__
    R0UartInterface.__qualname__ = R0UartInterface.__name__
    _SUBCLASSES[base] = R0UartInterface
    return R0UartInterface


def attach(iface, host, cfg):
    """Engancha R0 a una UartInterface ya abierta. False (y nada cambia) si le falta algo."""
    base = type(iface)
    if getattr(base, "R0_V3", False):
        iface._r0_host, iface._r0_cfg = host, cfg
        return True
    missing = compatible(base)
    if missing:
        if host is not None:
            host.log("relink R0: la UartInterface no tiene %s: sin R0 (como v2)" % missing)
        return False
    iface.__class__ = subclass_for(base)
    iface._r0_init(host, cfg)
    return True
