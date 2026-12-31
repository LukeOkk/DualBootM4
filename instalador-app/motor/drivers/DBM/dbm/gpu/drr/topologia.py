"""Que pantallas puede usar Windows ahora, y pedirle que use la de la GPU. Dice el codigo que devuelve Windows en cada paso (0 es bien).
   topologia.py lista                  los caminos posibles con monitor puesto, y el activo
   topologia.py extiende|externa|interna|copia    las topologias de siempre (como DisplaySwitch, pero con codigo de respuesta)
   topologia.py gpu                    solo la salida del adaptador que ahora no tiene escritorio
   topologia.py modo ANCHO ALTO HZ     el modo de la pantalla principal (solo se comprueba y se aplica en esta sesion, no se guarda)
   Con ? detras, solo si el escritorio sigue en la pantalla de reserva. Se pueden encadenar: topologia.py lista gpu externa? lista"""
import ctypes as C
import json
import sys
import time

U = C.c_uint32
u32 = C.WinDLL('user32')


class LUID(C.Structure):
    _fields_ = [('lo', U), ('hi', C.c_int32)]

    def __str__(self):
        return '%08x' % self.lo


class RAT(C.Structure):
    _fields_ = [('n', U), ('d', U)]

    def __str__(self):
        return '%.2f' % (self.n / self.d) if self.d else '-'


class SRC(C.Structure):
    _fields_ = [('luid', LUID), ('id', U), ('mode', U), ('status', U)]


class TGT(C.Structure):
    _fields_ = [('luid', LUID), ('id', U), ('mode', U), ('tech', U), ('rot', U), ('scal', U), ('hz', RAT), ('scan', U), ('avail', U), ('status', U)]


class PATH(C.Structure):
    _fields_ = [('src', SRC), ('tgt', TGT), ('flags', U)]


class MODE(C.Structure):
    _fields_ = [('tipo', U), ('id', U), ('luid', LUID), ('resto', U * 12)]


assert C.sizeof(PATH) == 72 and C.sizeof(MODE) == 64
TODOS, ACTIVOS = 1, 2
APLICA, DADO, CAMBIOS = 0x80, 0x20, 0x400
TOPOLOGIAS = {'interna': 1, 'copia': 2, 'extiende': 4, 'externa': 8}


def caminos(que):
    for _ in range(4):
        np, nm = U(), U()
        r = u32.GetDisplayConfigBufferSizes(que, C.byref(np), C.byref(nm))
        if r:
            return r, [], []
        p, m = (PATH * max(np.value, 1))(), (MODE * max(nm.value, 1))()
        r = u32.QueryDisplayConfig(que, C.byref(np), p, C.byref(nm), m, None)
        if r != 122:
            return r, list(p[:np.value]), list(m[:nm.value])
    return r, [], []


def lista():
    r, act, modos = caminos(ACTIVOS)
    print('activos: codigo %d, %d' % (r, len(act)))
    for p in act:
        tam = next(((m.resto[0], m.resto[1]) for m in modos if m.tipo == 1 and m.luid.lo == p.src.luid.lo and m.id == p.src.id), None)
        print('  adaptador %s fuente %d destino %d conector %d %s a %s Hz, banderas 0x%x' % (p.src.luid, p.src.id, p.tgt.id, C.c_int32(p.tgt.tech).value, tam, p.tgt.hz, p.flags))
    r, todos, _ = caminos(TODOS)
    vistos = set()
    print('posibles: codigo %d, %d caminos' % (r, len(todos)))
    for p in todos:
        clave = (p.tgt.luid.lo, p.tgt.id)
        if p.tgt.avail and clave not in vistos:
            vistos.add(clave)
            print('  con monitor: adaptador %s destino %d conector %d estado 0x%x' % (p.tgt.luid, p.tgt.id, C.c_int32(p.tgt.tech).value, p.tgt.status))
    sin = {(p.tgt.luid.lo, p.tgt.id) for p in todos if not p.tgt.avail}
    print('  sin monitor: %s' % (' '.join('%08x/%d' % x for x in sorted(sin)) or 'ninguno'))


def gpu():
    _, act, _ = caminos(ACTIVOS)
    ocupados = {p.tgt.luid.lo for p in act}
    _, todos, _ = caminos(TODOS)
    otros = [p for p in todos if p.tgt.avail and p.tgt.luid.lo not in ocupados and C.c_int32(p.tgt.tech).value >= 0]
    if not otros:
        print('gpu: ningun otro adaptador ofrece una salida con monitor')
        return
    p = PATH.from_buffer_copy(otros[0])
    p.flags = 1
    p.src.mode = p.tgt.mode = 0xffffffff
    p.src.status = p.tgt.status = 0
    p.tgt.rot, p.tgt.scal, p.tgt.scan = 1, 128, 0
    p.tgt.hz = RAT(0, 0)
    t = time.perf_counter()
    r = u32.SetDisplayConfig(1, C.byref(p), 0, None, APLICA | DADO | CAMBIOS)
    print('gpu: adaptador %s destino %d, codigo %d en %.0f ms' % (p.tgt.luid, p.tgt.id, r, 1000 * (time.perf_counter() - t)))


MODOS = 'C:/ProgramData/DualBootM4/instalar/dbm/gpu/drr/modos-idd.json'


def guarda():
    """Los modos exactos de la pantalla de ahora (con la IDD): resolucion, frecuencia y senal."""
    _, act, modos = caminos(ACTIVOS)
    json.dump([[m.tipo, list(m.resto)] for m in modos if m.luid.lo == act[0].tgt.luid.lo], open(MODOS, 'w'))
    print('guardados %d modos' % len(modos))


def gpu_modos(extra):
    """Como gpu, pero diciendo el modo exacto en vez de dejar que Windows lo busque."""
    _, act, _ = caminos(ACTIVOS)
    _, todos, _ = caminos(TODOS)
    otros = [p for p in todos if p.tgt.avail and p.tgt.luid.lo not in {q.tgt.luid.lo for q in act} and C.c_int32(p.tgt.tech).value >= 0]
    if not otros:
        print('gpu-modos: no hay otra salida con monitor')
        return
    p = PATH.from_buffer_copy(otros[0])
    m = (MODE * 2)()
    for tipo, resto in json.load(open(MODOS)):
        i = 0 if tipo == 1 else 1
        m[i].tipo, m[i].resto = tipo, (U * 12)(*resto)
        m[i].luid = p.src.luid if i == 0 else p.tgt.luid
        m[i].id = p.src.id if i == 0 else p.tgt.id
    p.flags, p.src.mode, p.tgt.mode, p.src.status, p.tgt.status = 1, 0, 1, 0, 0
    p.tgt.rot, p.tgt.scal, p.tgt.scan = 1, 1, 1
    p.tgt.hz = RAT(m[1].resto[4], m[1].resto[5])
    for nombre, b in (('comprobar', 0x40 | DADO), ('comprobar con cambios', 0x40 | DADO | CAMBIOS), ('aplicar', APLICA | DADO | CAMBIOS)):
        print('gpu-modos %s: codigo %d' % (nombre, u32.SetDisplayConfig(1, C.byref(p), 2, m, b | extra)))


class DEVMODE(C.Structure):
    _fields_ = [('nombre', C.c_wchar * 32), ('ver', C.c_ushort), ('dver', C.c_ushort), ('tam', C.c_ushort), ('extra', C.c_ushort), ('campos', U), ('union', C.c_byte * 16),
                ('color', C.c_short), ('duplex', C.c_short), ('yres', C.c_short), ('tt', C.c_short), ('collate', C.c_short), ('forma', C.c_wchar * 32), ('log', C.c_ushort),
                ('bits', U), ('ancho', U), ('alto', U), ('band', U), ('hz', U), ('resto', U * 8)]


def modo(ancho, alto, hz):
    d = DEVMODE()
    d.tam = C.sizeof(DEVMODE)
    d.ancho, d.alto, d.hz, d.campos = ancho, alto, hz, 0x80000 | 0x100000 | 0x400000
    r = u32.ChangeDisplaySettingsExW(None, C.byref(d), None, 2, None)
    print('modo %dx%d a %d: comprobar %d' % (ancho, alto, hz, r))
    if r == 0:
        print('  aplicar %d' % u32.ChangeDisplaySettingsExW(None, C.byref(d), None, 0, None))


a = sys.argv[1:] or ['lista']
while a:
    x = a.pop(0)
    if x.endswith('?'):     # solo si el escritorio sigue en la pantalla de reserva
        x = x[:-1]
        if any(C.c_int32(p.tgt.tech).value >= 0 for p in caminos(ACTIVOS)[1]):
            continue
    if x == 'lista':
        lista()
    elif x == 'gpu':
        gpu()
        time.sleep(2)
    elif x == 'valida':      # preguntar por la configuracion de ahora, sin aplicar nada
        print('valida: codigo %d' % u32.SetDisplayConfig(0, None, 0, None, 0x40 | 0xf))
        time.sleep(1)
    elif x == 'guarda':
        guarda()
    elif x in ('gpu-modos', 'gpu-virtual'):
        gpu_modos(0x8000 if x == 'gpu-virtual' else 0)
        time.sleep(1)
    elif x == 'modo':
        modo(int(a.pop(0)), int(a.pop(0)), int(a.pop(0)))
        time.sleep(2)
    elif x in TOPOLOGIAS:
        t = time.perf_counter()
        r = u32.SetDisplayConfig(0, None, 0, None, APLICA | TOPOLOGIAS[x])
        print('%s: codigo %d en %.0f ms' % (x, r, 1000 * (time.perf_counter() - t)))
        time.sleep(2)
    else:
        sys.exit(__doc__)
    sys.stdout.flush()
