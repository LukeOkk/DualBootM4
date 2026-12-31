"""drr.py [mira|pon|quita|mejor] [HZ]: el refresco dinamico de Windows en la pantalla activa, lo mismo que la opcion «Dinamica» de Configuracion > Pantalla > Pantalla avanzada.
   pon HZ     HZ (60) es lo que ve el escritorio en reposo; la pantalla sigue a su refresco de ahora. No se guarda: dura hasta el siguiente cambio de pantalla.
   mejor      pone el modo que toca y el refresco dinamico: 4K a 120 Hz, o, con el monitor en su modo de 1080p, 240 Hz, que es lo mas alto que varia (288 solo va fijo)"""
import ctypes as C
import os
import subprocess
import sys
import time

U = C.c_uint32
u32 = C.WinDLL('user32')


class LUID(C.Structure):
    _fields_ = [('lo', U), ('hi', C.c_int32)]


class RAT(C.Structure):
    _fields_ = [('n', U), ('d', U)]


class SRC(C.Structure):
    _fields_ = [('luid', LUID), ('id', U), ('mode', U), ('status', U)]


class TGT(C.Structure):
    _fields_ = [('luid', LUID), ('id', U), ('mode', U), ('tech', U), ('rot', U), ('scal', U), ('hz', RAT), ('scan', U), ('avail', U), ('status', U)]


class PATH(C.Structure):
    _fields_ = [('src', SRC), ('tgt', TGT), ('flags', U)]


class MODE(C.Structure):
    _fields_ = [('tipo', U), ('id', U), ('luid', LUID), ('resto', U * 12)]


assert C.sizeof(PATH) == 72 and C.sizeof(MODE) == 64
QUE = 0x2 | 0x10 | 0x40                          # activos, con modos virtuales y con refresco virtual
DADO, MIRA, APLICA, CAMBIOS, VIRTUAL, REFRESCO = 0x20, 0x40, 0x80, 0x400, 0x8000, 0x20000
DINAMICO = 0x10


def pide():
    np, nm = U(), U()
    u32.GetDisplayConfigBufferSizes(QUE, C.byref(np), C.byref(nm))
    p, m = (PATH * max(np.value, 1))(), (MODE * max(nm.value, 1))()
    r = u32.QueryDisplayConfig(QUE, C.byref(np), p, C.byref(nm), m, None)
    return r, p, np.value, m, nm.value


def di():
    r, p, n, m, k = pide()
    for a in p[:n]:
        s = [x for x in m[:k] if x.tipo == 2]
        senal = ', senal %.2f' % (s[0].resto[4] / s[0].resto[5]) if s and s[0].resto[5] else ''
        print('camino 0x%x: refresco dinamico %s, escritorio a %.2f Hz%s' % (a.flags, 'PUESTO' if a.flags & DINAMICO else 'no', a.tgt.hz.n / max(a.tgt.hz.d, 1), senal))


AQUI = os.path.dirname(os.path.abspath(__file__))


def hay_imagen():
    for _ in range(4):
        r = subprocess.run([os.path.join(AQUI, '..', '..', 'hdmi', 'dispext_ctl.exe'), 'signal', '1'], capture_output=True, text=True, errors='replace')
        if 'lanes yes' in r.stdout:
            return True
    return False


def modos():
    r, i = set(), 0
    while True:
        b = C.create_string_buffer(220)
        C.c_uint16.from_buffer(b, 68).value = 220
        if not u32.EnumDisplaySettingsExW(None, i, b, 0):
            return r
        r.add(tuple(U.from_buffer(b, x).value for x in (172, 176, 184)))
        i += 1


def pone(que, hz):
    for nombre, cambia, modos in (('camino a %d Hz' % hz, True, True), ('solo la casilla', False, True), ('camino a %d Hz, modos a elegir' % hz, True, False)):
        r, p, n, m, k = pide()
        for a in p[:n]:
            a.flags = a.flags | DINAMICO if que == 'pon' else a.flags & ~DINAMICO
            if cambia and que == 'pon':
                a.tgt.hz = RAT(hz, 1)
            if not modos:
                a.src.mode = a.tgt.mode = 0xffffffff
        b = DADO | CAMBIOS | VIRTUAL | REFRESCO
        q = (n, p, k if modos else 0, m if modos else None)
        r = u32.SetDisplayConfig(*q, MIRA | b)
        print('%s (%s): comprobar %d' % (que, nombre, r))
        if r == 0:
            print('   aplicar %d' % u32.SetDisplayConfig(*q, APLICA | b))
            di()
            _, p, n, _, _ = pide()
            if n and bool(p[0].flags & DINAMICO) == (que == 'pon'):
                return True
    return False


que = sys.argv[1] if len(sys.argv) > 1 else 'mira'
if que == 'sesenta':      # 1080p a 60 Hz, que este monitor muestra en sus dos modos; no se guarda
    b = C.create_string_buffer(220); C.c_uint16.from_buffer(b, 68).value = 220; u32.EnumDisplaySettingsExW(None, C.c_uint32(0xffffffff), b, 0)
    for x, v in ((172, 1920), (176, 1080), (184, 60), (72, 0x580000)): C.c_uint32.from_buffer(b, x).value = v
    print('1920x1080 a 60 Hz:', u32.ChangeDisplaySettingsExW(None, b, None, 0, None)); sys.exit(0)
if que in ('guarda', 'fijo'):      # el refresco fijo de la pantalla normal, por resolucion: guardarlo antes de poner el DRR, y volver a el
    HZ = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'hz.txt')
    b = C.create_string_buffer(220); C.c_uint16.from_buffer(b, 68).value = 220
    if not u32.EnumDisplaySettingsExW(None, C.c_uint32(-1 & 0xffffffff), b, 0): sys.exit('no hay pantalla que leer')
    an, al, hz = (C.c_uint32.from_buffer(b, x).value for x in (172, 176, 184)); r = '%dx%d' % (an, al)
    sab = dict(l.split('=') for l in open(HZ).read().split()) if os.path.exists(HZ) else {}
    if que == 'guarda':
        if hz >= 100: sab[r] = str(hz); open(HZ, 'w').write('\n'.join('%s=%s' % x for x in sorted(sab.items())) + '\n')
        print('pantalla normal: %s a %d Hz' % (r, hz)); sys.exit(0)
    hay = sorted(z for (x, y, z) in modos() if (x, y) == (an, al)); tope = int(sab.get(r, 120 if an >= 3840 else 240)); q = max([z for z in hay if z <= tope] or [hz])
    if q != hz: C.c_uint32.from_buffer(b, 184).value = q; C.c_uint32.from_buffer(b, 72).value = 0x580000; print('cambio:', u32.ChangeDisplaySettingsExW(None, b, None, 1, None), end=' ')
    print('pantalla normal: %s a %d Hz' % (r, q)); sys.exit(0)
if que == 'mejor':                                # sale con 0: imagen y refresco dinamico; 2: imagen sin el; 1: sin imagen
    m = modos()
    g = max(m, key=lambda x: x[0] * x[1])[:2]
    hay = {x[2] for x in m if x[:2] == g}
    prueba = [h for h in dict.fromkeys((120, 60) if g == (3840, 2160) else (240, max(hay), 120, 60)) if h in hay]
    print('el monitor ofrece hasta %dx%d a %d Hz; pruebo %s' % (*g, max(hay), prueba), flush=True)
    for hz in prueba:
        subprocess.run([sys.executable, '-X', 'utf8', os.path.join(AQUI, 'topologia.py'), 'modo', str(g[0]), str(g[1]), str(hz)])
        time.sleep(2)
        if hay_imagen():
            print('hay imagen a %d Hz' % hz, flush=True)
            sys.exit(0 if any(pone('pon', x) for x in (60, 120, hz // 2)) else 2)
        print('sin imagen a %d Hz' % hz, flush=True)
    sys.exit(1)
di()
if que in ('pon', 'quita'):
    pone(que, int(sys.argv[2]) if len(sys.argv) > 2 else 60)
