"""Extras del lanzador M6 (usb4_m6_lanzar.py), aprobados por el usuario el 18-dic-2026 05:28Z.

1. Fecha de arranque de un solo uso para Mu (/chosen/aura,boot-epoch, u64 LE; VirtualRealTimeClockLib.c:399-425):
   si existe `fecha-hal.armar` (una línea con segundos Unix), se consume (renombrado a .consumido-<sello>) al empezar
   el lanzador y solo ese arranque lleva la marca. Ensayo de caducidad del certificado de la extensión HAL
   (fecha-hal/LEEME.md).
2. CPU a punto fijo (cpufreq-fijo/LEEME.md): mientras exista `cpufreq-fijo.on`, antes de HV.start() se piden por proxy
   E6 2496 MHz y P12 3624 MHz con dbm_cpufreq.apply_fixed. Borrar el archivo lo deshace en el siguiente arranque.

Nada de esto puede parar la sesión: cualquier error se registra y se sigue sin el extra.
"""
import os
import struct
import sys
import time

AQUI = os.path.dirname(os.path.abspath(__file__))
FECHA_ARMAR = os.path.join(AQUI, "fecha-hal.armar")
CPUFREQ_ON = os.path.join(AQUI, "cpufreq-fijo.on")
EPOCH_MIN, EPOCH_MAX = 1577836800, 253402300799   # límites de Mu (AppleRtcCore.h)
CHOSEN_EPOCH = "aura,boot-epoch"


def consume_date_marker(path=FECHA_ARMAR, log=print, now=None):
    """Devuelve los segundos Unix armados (y consume el archivo) o None. Un archivo inválido también se consume."""
    if not os.path.exists(path):
        return None
    stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime(now if now is not None else time.time()))
    try:
        txt = open(path).read().strip()
    except OSError as e:
        log("fecha-hal: no pude leer %s (%s): sin marca" % (path, e))
        return None
    try:
        os.rename(path, path + ".consumido-" + stamp)
    except OSError as e:
        log("fecha-hal: no pude consumir %s (%s): sin marca, para no repetirla" % (path, e))
        return None
    try:
        epoch = int(txt.split()[0])
    except (ValueError, IndexError):
        log("fecha-hal: contenido inválido %r: sin marca" % txt[:40])
        return None
    if not EPOCH_MIN <= epoch <= EPOCH_MAX:
        log("fecha-hal: %d fuera de los límites de Mu: sin marca" % epoch)
        return None
    log("fecha-hal: armado %d (%s) para ESTE arranque; consumido" %
        (epoch, time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(epoch))))
    return epoch


def epoch_bytes(epoch):
    return struct.pack("<Q", epoch)


def maybe_cpufreq(hv, flag=CPUFREQ_ON, log=print):
    """Si el interruptor existe, lleva los clústeres al punto fijo. Devuelve el resultado o None."""
    if not os.path.exists(flag):
        return None
    try:
        sys.path.insert(0, os.path.join(AQUI, "cpufreq-fijo"))
        import dbm_cpufreq
        u = getattr(hv, "u", None)
        adt = getattr(u, "adt", None) if u is not None else None
        if adt is None:
            adt = getattr(hv, "adt", None)
        if adt is None:
            log("cpufreq-fijo: sin ADT en el objeto HV: no aplicado")
            return None
        return dbm_cpufreq.apply_fixed(hv.p, adt["/arm-io/pmgr"], log=log)
    except Exception as e:   # nunca para la sesión
        log("cpufreq-fijo: no aplicado (%r)" % (e,))
        return None
