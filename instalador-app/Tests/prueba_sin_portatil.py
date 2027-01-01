"""El arranque sin portátil sobre una partición FAT32 de imagen: escribe, relee, repite y vuelve atrás. No toca discos reales."""
import importlib.util
import pathlib
import subprocess
import tempfile
import uuid

RAIZ = pathlib.Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("motor", RAIZ / "motor/motor.py")
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
DENTRO, FUERA, OTRO = (str(uuid.uuid4()) for _ in range(3))


def rechaza(f):
    try:
        f()
    except m.Fallo:
        return
    raise AssertionError("aceptó algo que no debía")


def prueba(punto):
    segunda = punto / m.SEGUNDA
    rechaza(lambda: m.pon_sin_portatil(punto, DENTRO, FUERA))                # no hay cargador
    segunda.parent.mkdir(parents=True)
    segunda.write_bytes(b"cargador del portatil")
    rechaza(lambda: m.quita_sin_portatil(punto))
    rechaza(lambda: m.pon_sin_portatil(punto, DENTRO, DENTRO))
    for n, datos in (("aura-proxy", b""), ("EFI/Aurora/aura.cfg", b"x"), ("aura-try", b"armed\nx\n")):
        (punto / n).parent.mkdir(parents=True, exist_ok=True)
        (punto / n).write_bytes(datos)
        rechaza(lambda: m.pon_sin_portatil(punto, DENTRO, FUERA))
        (punto / n).unlink()
    assert segunda.read_bytes() == b"cargador del portatil"
    (punto / "aura-try").write_bytes(b"spent\nx\n")

    original = m.escribe                                                     # un corte antes de la segunda etapa la deja como estaba

    def corta(ruta, datos):
        if ruta == segunda:
            raise OSError("corte")
        original(ruta, datos)
    m.escribe = corta
    try:
        m.pon_sin_portatil(punto, DENTRO, FUERA)
        raise AssertionError("no se cortó")
    except OSError:
        pass
    m.escribe = original
    assert segunda.read_bytes() == b"cargador del portatil"

    for externa in (FUERA, OTRO.upper()):                                    # instalar en otro disco lo apunta a ese
        m.pon_sin_portatil(punto, DENTRO.upper(), externa)
        datos = segunda.read_bytes()
        largo = int.from_bytes(datos[0x818:0x820], "little")
        assert m.hashlib.sha256(datos[:largo]).hexdigest() == m.SOLO_SUMAS["aura"]
        assert datos[largo:].decode().splitlines() == [
            "display=1920x1080@60", "usb4=rear1", "typec=usb2", "system_off=poweroff", "winmu=%s;%s" % (DENTRO, m.SOLO_MU)]
        assert m.suma(punto / m.SOLO_MU) == m.SOLO_SUMAS["mu"]
        assert (punto / m.SOLO_CFG).read_text().splitlines()[0] == "windows-esp=" + externa.lower()
        assert (punto / m.SOLO_ACTA).stat().st_size == 2 << 20
        assert (punto / m.SEGUNDA_PORTATIL).read_bytes() == b"cargador del portatil"
    m.quita_sin_portatil(punto)
    assert segunda.read_bytes() == b"cargador del portatil"
    assert not list(punto.rglob("*.tmp"))


with tempfile.TemporaryDirectory() as t:
    prueba(pathlib.Path(t) / "carpeta")
    imagen = pathlib.Path(t) / "efi.dmg"
    subprocess.run(["hdiutil", "create", "-quiet", "-size", "400m", "-fs", "MS-DOS FAT32", "-volname", "PRUEBAEFI", "-layout", "NONE", str(imagen)], check=True)
    punto = pathlib.Path(t) / "montada"
    punto.mkdir()
    subprocess.run(["hdiutil", "attach", "-quiet", "-nobrowse", "-mountpoint", str(punto), str(imagen)], check=True)
    try:
        prueba(punto)
    finally:
        subprocess.run(["hdiutil", "detach", "-quiet", "-force", str(punto)], check=True)
print("Arranque sin portátil: escritura, relectura, corte, cambio de disco y vuelta atrás, bien.")
