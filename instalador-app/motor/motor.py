#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Motor de DualBootM4.app: todo lo que hace la aplicación, sin interfaz.

  motor.py estado                  qué Mac es, qué falta y qué discos hay (JSON)
  motor.py iso --archivo ISO       si esa ISO de Windows sirve (JSON)
  motor.py instalar --plan PLAN    instala; lo lanza la aplicación con permiso de administrador
      --ensayo                     prepara y comprueba todo con ese mismo permiso, sin escribir en ningún disco
  motor.py deshacer                quita del disco interno el arranque que añadió «instalar» (con sudo, en Terminal)

«instalar» dirige. Como root solo reparte discos, monta y elige el arranque: la ISO, las descargas, la WinPE y QEMU van con la
cuenta de la persona. El disco externo se nombra por su número de serie, nunca por /dev/diskN. Cada fase hecha se apunta en la
carpeta de trabajo: si algo falla, lanzarlo otra vez con el mismo plan sigue donde se quedó.
"""
import argparse, ctypes, datetime, hashlib, json, lzma, math, os, pathlib, plistlib, pwd, queue, re, shutil, signal, stat, struct
import subprocess, sys, tempfile, threading, time, urllib.request, uuid, zipfile, zlib

AQUI = pathlib.Path(__file__).resolve().parent
sys.dont_write_bytecode = True
sys.path[:0] = [str(AQUI), str(AQUI / "windows")]

VERSION = "0.2.0-beta.5"
MODELO, BUILD = "Mac16,10", "26300.9457"
ETIQUETA, ESP = "AuraJ773G", "J773GESP"
BREW = pathlib.Path("/opt/homebrew/bin")
FORMULAS = {"wimlib-imagex": "wimlib", "qemu-system-aarch64": "qemu", "qemu-img": "qemu", "mformat": "mtools", "mcopy": "mtools"}
FASES = ("preparar", "descargar", "disco", "windows", "drivers", "arranque", "terminar")
ENSAYO = ("preparar", "ensayo")
CADUCA = datetime.datetime(2027, 1, 6, 22, 25, 27, tzinfo=datetime.timezone.utc)  # certificado de la extensión HAL
PY = [sys.executable, "-I", "-B", "-u"]
YO = str(AQUI / "motor.py")
DISCOS, INTERNO = AQUI / "aura/j773g/j773g_disk.py", AQUI / "piezas/aura"
DU = "/usr/sbin/diskutil"
# Lo que se descarga ya hecho: de dónde, su suma, dónde va dentro del paquete, un archivo que dice que está entero y cómo se llama
PIEZAS = (("https://github.com/LukeOkk/DualBootM4/releases/download/v0.2.2.41-gpu/AppleAgxWddm-g16r-0.2.2.41-win-arm64.zip",
           "4cf1c6fdc9c5fa7217e1ecb8c67c2ce94261685e84164e85765b1b5195290494", "drivers/8-gpu", "AppleAgxWddm.sys", "Driver de GPU"),
          ("https://www.python.org/ftp/python/3.13.17/python-3.13.17-embed-arm64.zip",
           "7b58787a047b400edbfcb539aa3cdb4e2ed77bf0f22cae42b7c01cedd7dd6614", "dbm/python", "python.exe", "Python para Windows"))
WDK = ("https://api.nuget.org/v3-flatcontainer/microsoft.windows.wdk.arm64/10.0.26100.6584/"
       "microsoft.windows.wdk.arm64.10.0.26100.6584.nupkg", 45983131, "c/tools/certificates/")
PESADO = ("iso", "windows.iso", "media", "esp", "certs", "tmp-winpe", "tmp-firmware", "paquete", "pieza.zip", "stub", "omarchy-restore-image")
GB = 10 ** 9


class Fallo(Exception):
    """Algo que se le cuenta a la persona: título y detalle."""
    def __init__(self, titulo, detalle="", reintentar=True):
        super().__init__(titulo)
        self.titulo, self.detalle, self.reintentar = titulo, detalle, reintentar


class Cancelado(Exception):
    pass


def salida(*cmd):
    return subprocess.run([str(c) for c in cmd], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL).stdout


def plist(*cmd):
    try:
        return plistlib.loads(salida(*cmd))
    except Exception:
        return {}


def info(que):
    return plist(DU, "info", "-plist", que)


# ---------------------------------------------------------------------------------------------- lo que hay en este Mac

def disco_macos():
    raiz = info("/")
    almacenes = raiz.get("APFSPhysicalStores") or []
    if len(almacenes) != 1 or raiz.get("Internal") is not True:
        return None
    nombre = almacenes[0].get("APFSPhysicalStore") or almacenes[0].get("DeviceIdentifier") or ""
    m = re.fullmatch(r"(disk\d+)s\d+", nombre)
    return m.group(1) if m else None


def arranque_actual():
    """Lo que ya hay en el disco interno: volumen de arranque, partición EFI y si es el arranque predeterminado."""
    # Una imagen de ensayo puede tener las mismas etiquetas que el disco físico.
    propio = disco_macos()
    todo = plist(DU, "list", "-plist").get("AllDisksAndPartitions", [])
    partes = [p for d in todo if d["DeviceIdentifier"] == propio for p in d.get("Partitions", [])]
    ids = {p["DeviceIdentifier"] for p in partes}
    vol = [v["DeviceIdentifier"] for d in todo
           if any(s.get("DeviceIdentifier") in ids for s in d.get("APFSPhysicalStores", []))
           for v in d.get("APFSVolumes", []) if v.get("VolumeName") == ETIQUETA]
    esp = [p["DeviceIdentifier"] for p in partes if p.get("VolumeName") == ESP]
    boot = salida("/usr/sbin/bless", "--getBoot").decode(errors="replace").strip()
    return {"volumen": vol[0] if len(vol) == 1 else None, "esp": esp[0] if len(esp) == 1 else None,
            "predeterminado": len(vol) == 1 and boot == "/dev/" + vol[0],
            "ambiguo": not partes or len(vol) > 1 or len(esp) > 1}


def comprueba_lectura(bsd, que):
    """Sonda de solo lectura antes de permitir cambios en los discos."""
    if not re.fullmatch(r"disk\d+", bsd or ""):
        raise Fallo("No pude identificar %s" % que, "Vuelve a buscar los discos antes de continuar.")
    try:
        fd = os.open("/dev/r" + bsd, os.O_RDONLY)
        try:
            bloque = os.pread(fd, 4096, 0)
        finally:
            os.close(fd)
    except PermissionError as e:
        raise Fallo("macOS no deja leer %s" % que,
                    "Cierra DualBootM4. En Ajustes del Sistema → Privacidad y seguridad → Acceso total al disco, "
                    "activa la copia actual de la app. Si ya estaba activada, desactívala y vuelve a activarla. "
                    "Abre de nuevo la app y pulsa «Probar sin instalar».") from e
    except OSError as e:
        raise Fallo("Falló la lectura de %s" % que,
                    "Error %s del sistema. Comprueba la conexión y vuelve a buscar los discos." % e.errno) from e
    if len(bloque) != 4096:
        raise Fallo("Lectura incompleta de %s" % que, "Comprueba la conexión antes de reintentar.")
    return bloque[512:520] == b"EFI PART"


def contenido(disco, todo):
    partes = [p for d in todo if d["DeviceIdentifier"] == disco for p in d.get("Partitions", [])]
    vols = [v.get("VolumeName") or "" for d in todo for s in d.get("APFSPhysicalStores", [])
            if s.get("DeviceIdentifier", "").startswith(disco + "s") for v in d.get("APFSVolumes", [])]
    nombres = [n for n in [p.get("VolumeName") for p in partes] + vols if n]
    if not partes and not vols:
        return "Vacío", nombres
    if any(p.get("Content") == "Microsoft Reserved" for p in partes):
        return "Windows", nombres
    visibles = [n for n in dict.fromkeys(nombres) if n not in ("EFI", "Preboot", "Recovery", "VM", "Update")]
    return (", ".join(visibles[:3]) + (" y más" if len(visibles) > 3 else "")) or "%d particiones" % len(partes), nombres


def discos():
    """Los discos externos: solo valen los NVMe por Thunderbolt o USB4, que son los que enseñan su número de serie."""
    import j773g_hostinstall as hi
    todo = plist(DU, "list", "-plist").get("AllDisksAndPartitions", [])
    encendido = info("/").get("APFSPhysicalStores") or [{}]
    encendido = re.sub(r"s\d+$", "", str(encendido[0].get("APFSPhysicalStore") or encendido[0].get("DeviceIdentifier") or ""))
    nvme = {}
    try:
        for c in hi.plist_of(["/usr/sbin/ioreg", "-r", "-c", "IONVMeController", "-a", "-l"]):
            serie = (c.get("Serial Number") or "").strip()
            if serie and c.get("Physical Interconnect Location") == "External":
                try:
                    d = hi.ioreg_disk(serie)
                    nvme[d["bsd"]] = (serie, d)
                except hi.Refusal:
                    pass
    except hi.Refusal:
        pass
    r = []
    for bsd in plist(DU, "list", "-plist", "external", "physical").get("WholeDisks", []):
        i = info(bsd)
        que, nombres = contenido(bsd, todo)
        serie, d = nvme.get(bsd, (None, None))
        bus = i.get("BusProtocol") or ""
        motivo = None
        if serie is None:
            motivo = ("Va por USB y así no enseña su número de serie: hace falta una caja Thunderbolt o USB4 con un SSD NVMe."
                      if bus == "USB" else "Solo se admiten SSD NVMe en una caja Thunderbolt o USB4.")
        elif bsd == encendido:
            motivo = "Es el disco desde el que está encendido este Mac."
        elif ESP in nombres or ETIQUETA in nombres:
            motivo = "Contiene el arranque de este proyecto."
        elif d["block"] != 512:
            motivo = "Usa bloques de %d bytes y solo se han probado los de 512." % d["block"]
        elif d["size"] < 120 * GB:
            motivo = "Es pequeño: hacen falta al menos 120 GB."
        r.append({"serie": serie or bsd, "modelo": d["model"] if d else (i.get("MediaName") or "Disco externo").strip(),
                  "bytes": d["size"] if d else i.get("Size", 0), "conexion": "Thunderbolt" if d else bus or "Otra",
                  "apto": motivo is None, "motivo": motivo, "contenido": que})
    return sorted(r, key=lambda x: not x["apto"])


def estado():
    hw = {}
    try:
        hw = json.loads(salida("/usr/sbin/system_profiler", "SPHardwareDataType", "-json"))["SPHardwareDataType"][0]
    except Exception:
        pass
    modelo = salida("/usr/sbin/sysctl", "-n", "hw.model").decode().strip()
    motivo = None if modelo == MODELO else "Solo funciona en el Mac mini con chip M4 (Mac16,10). Este Mac es %s." % (modelo or "otro")
    yo = pwd.getpwuid(os.getuid())
    a = arranque_actual()
    puesto = bool(a["volumen"] and a["esp"])
    return {"version": 1, "mac": {"modelo": modelo, "nombre": hw.get("machine_name") or "Mac", "chip": hw.get("chip_type") or "",
                                  "compatible": motivo is None, "motivo": motivo},
            "macos": salida("/usr/bin/sw_vers", "-productVersion").decode().strip(),
            "herramientas": {"brew": (BREW / "brew").exists(), "faltan": sorted({f for n, f in FORMULAS.items() if not (BREW / n).exists()})},
            "usuario": {"nombre": yo.pw_name, "admin": 80 in os.getgrouplist(yo.pw_name, yo.pw_gid)},
            "espacio": {"libre_gb": shutil.disk_usage(yo.pw_dir).free // GB, "necesario_gb": 20 if puesto else 45},
            "arranque": {"instalado": puesto, "predeterminado": a["predeterminado"]}, "discos": discos(),
            "aviso": None if datetime.datetime.now(datetime.timezone.utc) < CADUCA else
            "Una pieza que Windows necesita para arrancar tiene un certificado de prueba que caducó el 6 de enero de 2027. "
            "La instalación puede fallar."}


# ---------------------------------------------------------------------------------------------- la ISO y las piezas

def mira_iso(punto):
    """Lo que hay en una ISO montada y si vale para esto."""
    import winpe
    no = lambda m, **k: dict({"apta": False, "build": None, "idioma": None, "edicion": None, "motivo": m}, **k)
    if not all((punto / f).is_file() for f in ("sources/boot.wim", "efi/boot/bootaa64.efi", "efi/microsoft/boot/bcd", "boot/boot.sdi")):
        return no("No es una ISO de instalación de Windows 11 para ARM64.")
    if not (punto / "sources/install.wim").is_file():
        return no("Esta ISO trae install.esd y hace falta una con install.wim.")
    try:
        arm = [x for x in winpe.imagenes(BREW / "wimlib-imagex", punto / "sources/install.wim") if x["arm64"]]
    except (winpe.ErrorWinpe, OSError, ValueError) as e:
        return no("No pude leer el Windows de esta ISO: %s" % e)
    if not arm:
        return no("Es de Windows para Intel o AMD; hace falta la de ARM64.")
    e = next((x for x in arm if x["edicion"] == "Professional"), arm[0])
    datos = {"build": e["build"], "idioma": e["idioma"], "edicion": e["nombre"]}
    if e["build"] != BUILD:
        return no("Es la compilación %s. Hace falta la %s: el arranque de este Mac solo se ha probado con ella." % (e["build"], BUILD), **datos)
    return dict(datos, apta=True, motivo=None, indice=e["indice"], edicion_id=e["edicion"])


def monta(archivo, punto):
    punto.mkdir(parents=True, exist_ok=True)
    r = subprocess.run(["/usr/bin/hdiutil", "attach", "-readonly", "-nobrowse", "-noautoopen", "-noverify", "-mountpoint", str(punto), str(archivo)],
                       capture_output=True)
    if r.returncode:
        raise Fallo("No pude abrir la ISO", r.stderr.decode(errors="replace").strip().splitlines()[-1] if r.stderr.strip() else "")


def desmonta(punto):
    for extra in ([], ["-force"]):
        if not os.path.ismount(punto) or not subprocess.run(["/usr/bin/hdiutil", "detach", str(punto)] + extra, capture_output=True).returncode:
            break
        time.sleep(1)


def iso(archivo):
    punto = pathlib.Path(salida("/usr/bin/mktemp", "-d", "-t", "dualbootm4").decode().strip())
    try:
        monta(archivo, punto)
        r = mira_iso(punto)
        return {k: r[k] for k in ("apta", "build", "idioma", "edicion", "motivo")}
    except Fallo as e:
        return {"apta": False, "build": None, "idioma": None, "edicion": None, "motivo": "%s. %s" % (e.titulo, e.detalle)}
    finally:
        desmonta(punto)
        shutil.rmtree(punto, ignore_errors=True)


def pide(url, a=None, b=None):
    cab = {"User-Agent": "DualBootM4/" + VERSION}
    if a is not None:
        cab["Range"] = "bytes=%d-%d" % (a, b)
    return urllib.request.urlopen(urllib.request.Request(url, headers=cab), timeout=60)


def baja_certificados(destino):
    """Los tres certificados públicos de prueba del WDK, leídos por rangos: 0,1 MB en vez de 46."""
    import winpe
    url, total, carpeta = WDK

    def rango(a, b):
        with pide(url, a, b) as x:
            if x.status != 206:
                raise Fallo("No pude descargar los certificados de prueba", "El servidor de Microsoft no respondió como se esperaba.")
            return x.read()
    cola = rango(total - 65558, total - 1)
    tam, pos = struct.unpack_from("<II", cola, cola.rfind(b"PK\5\6") + 12)
    d, p, hay = rango(pos, pos + tam - 1), 0, {}
    while p < len(d) and d[p:p + 4] == b"PK\1\2":
        f = struct.unpack_from("<IHHHHHHIIIHHHHHII", d, p)
        hay[d[p + 46:p + 46 + f[10]].decode(errors="replace")] = f
        p += 46 + f[10] + f[11] + f[12]
    destino.mkdir(parents=True, exist_ok=True)
    for _, nombre, sha in winpe.CERTS:
        f = hay[carpeta + nombre]
        x = rango(f[16], f[16] + 30 + 1024 + f[8])
        ini = 30 + sum(struct.unpack_from("<HH", x, 26))
        datos = x[ini:ini + f[8]]
        datos = zlib.decompress(datos, -15) if f[4] == 8 else datos
        if hashlib.sha256(datos).hexdigest() != sha:
            raise Fallo("Los certificados de prueba no son los esperados", nombre)
        (destino / nombre).write_bytes(datos)


def zona():
    """La zona horaria de este Mac con el nombre que le da Windows."""
    iana = os.path.realpath("/etc/localtime").split("/zoneinfo/")[-1]
    try:
        f = ctypes.CDLL("/usr/lib/libicucore.dylib").ucal_getWindowsTimeZoneID
        f.argtypes, f.restype = [ctypes.c_char_p, ctypes.c_int32, ctypes.c_char_p, ctypes.c_int32, ctypes.POINTER(ctypes.c_int)], ctypes.c_int32
        u, r, e = iana.encode("utf-16-le"), ctypes.create_string_buffer(256), ctypes.c_int(0)
        n = f(u, len(iana), r, 128, ctypes.byref(e))
        if e.value <= 0 and n > 0:
            return r.raw[:2 * n].decode("utf-16-le")
    except (OSError, AttributeError):
        pass
    return "UTC"


def peso(d):
    return sum(f.stat().st_size for f in pathlib.Path(d).rglob("*") if f.is_file() and not f.is_symlink())


def evento(t, **k):
    print(json.dumps(dict(k, t=t), ensure_ascii=False), flush=True)


def vigila(cmd, cada, **kw):
    """Corre una orden contando mientras tanto; devuelve su salida o lanza Fallo con la última línea."""
    p = subprocess.Popen([str(c) for c in cmd], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, **kw)
    lineas = []
    lector = threading.Thread(target=lambda: lineas.extend(p.stdout), daemon=True)
    lector.start()
    while p.poll() is None:
        time.sleep(0.5)
        cada()
    lector.join()
    texto = b"".join(lineas).decode(errors="replace")
    for x in texto.splitlines():
        if not re.search(r"\d+%\)", x):
            print(x[:400], flush=True)
    if p.returncode:
        raise Fallo("Falló " + pathlib.Path(str(cmd[0])).name, (texto.strip().splitlines() or [""])[-1][:300])
    return texto


# ---------------------------------------------------------------------------------------------- lo que hace la cuenta de la persona

def paso_preparar(plan):
    """ISO, medio de instalación, firmware de este Mac y WinPE."""
    import winpe
    t, w = pathlib.Path(plan["trabajo"]), BREW / "wimlib-imagex"
    avisa = lambda f, x: evento("progreso", id="preparar", fraccion=round(f, 3), texto=x)
    for d in ("media", "esp", "tmp-winpe", "tmp-firmware", "certs"):
        shutil.rmtree(t / d, ignore_errors=True)
    avisa(0, "Abriendo la ISO")
    if not os.path.ismount(t / "iso"):
        monta(plan["iso"], t / "iso")
    d = mira_iso(t / "iso")
    if not d["apta"]:
        raise Fallo("Esta ISO no sirve", d["motivo"], reintentar=False)
    evento("dato", indice=d["indice"], edicion=d["edicion_id"], idioma=d["idioma"])
    baja_certificados(t / "certs")

    avisa(.03, "Partiendo la imagen de Windows")
    origen, medio = t / "iso/sources/install.wim", t / "media/NTASI/media"
    medio.mkdir(parents=True)
    total = origen.stat().st_size
    vigila([w, "split", origen, medio / "install.swm", "3800", "--check"],
           lambda: avisa(.03 + .57 * min(1, peso(medio) / total), "Partiendo la imagen de Windows"))
    (t / "media/NTASI/J773G-MEDIA.TAG").write_bytes(b"Aurora J773g install media v1\r\nsource=install.wim\r\n")
    partes = sorted(medio.glob("install*.swm"))
    if any(p.stat().st_size >= 1 << 32 for p in partes):
        raise Fallo("La imagen de Windows no se pudo partir", "Una de las partes pasa de 4 GB.")
    avisa(.62, "Comprobando la imagen de Windows")
    sumas = vigila(["/usr/bin/shasum", "-a", "256"] + [p.name for p in partes], lambda: None, cwd=str(medio))
    (medio / "MEDIA.sha256").write_text(sumas)
    (medio / "MEDIA.info.txt").write_bytes(salida(w, "info", medio / "install.swm"))
    subprocess.run(["/usr/bin/xattr", "-cr", str(t / "media")])

    avisa(.78, "Preparando el Wi-Fi y el Bluetooth de este Mac")
    shutil.copytree(AQUI / "drivers/DBM", t / "paquete/DBM", dirs_exist_ok=True)
    try:
        firmware(t / "tmp-firmware", t / "paquete/DBM/firmware")
    except Fallo as e:
        print("AVISO: Wi-Fi y Bluetooth no funcionarán: %s. %s" % (e.titulo, e.detalle), flush=True)
    shutil.rmtree(t / "tmp-firmware", ignore_errors=True)

    avisa(.86, "Montando el instalador de Windows")
    winpe.construir(w, t / "iso", d["indice"], d["idioma"], t / "certs", t / "tmp-winpe", t / "esp", VERSION, lambda x: print(x, flush=True))
    avisa(1, "Listo")


def firmware(tmp, destino):
    """Firmware y calibración de Wi-Fi y Bluetooth, sacados de este Mac. No salen de él."""
    if (destino / "bluetooth/SHA256SUMS").is_file():
        return
    shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir()
    h = AQUI / "drivers/tools"
    s, m = PY + [h / "stage-apple-bcm-wireless-firmware.py"], PY + [h / "make-apple-bcm-wireless-device-manifest.py"]
    fabrica = "/System/Volumes/Hardware/FactoryData/System/Library/Caches/com.apple.factorydata"
    for cmd in (s + ["stage", "--board", "J773g", "--output", tmp / "superset"],
                s + ["capture-macos", "--board", "J773g", "--output", tmp / "otp.json"],
                PY + [h / "apple_factory_data.py", "extract", "--factory-dir", fabrica, "--output", tmp / "cal"],
                s + ["resolve", "--board", "J773g", "--superset", tmp / "superset", "--otp", tmp / "otp.json", "--factory-cal", tmp / "cal",
                     "--wifi-cal", "fdr", "--output", tmp / "package"],
                s + ["validate", tmp / "package/manifest.json"],
                m + ["--package", tmp / "package", "--output", tmp / "wifi"],
                m + ["--package", tmp / "package", "--output", tmp / "bluetooth", "--device-root", "\\??\\C:\\NTASI\\wireless-bt"]):
        r = subprocess.run([str(c) for c in cmd], capture_output=True)
        if r.returncode:
            raise Fallo("no pude preparar su firmware", (r.stderr or r.stdout).decode(errors="replace").strip()[-200:])
    shutil.rmtree(destino, ignore_errors=True)
    destino.mkdir(parents=True)
    for n in ("wifi", "bluetooth"):
        (tmp / n).rename(destino / n)


def paso_descargar(plan):
    """El driver de GPU y Python para Windows, ya publicados aparte, y el arranque de Apple para el volumen nuevo."""
    t = pathlib.Path(plan["trabajo"])
    avisa = lambda f, x: evento("progreso", id="descargar", fraccion=round(min(f, 1), 3), texto=x)
    zip_, sin_stub = t / "pieza.zip", plan.get("sin_arranque")
    parte = (1 if sin_stub else .04) / len(PIEZAS)
    for n, (url, sha, sitio, marca, nombre) in enumerate(PIEZAS):
        destino = t / "paquete/DBM" / sitio
        suma, hecho = hashlib.sha256(), 0
        # Una compilación local puede incluir el zip antes de que esté disponible en GitHub.
        # Se aplica la misma comprobación de SHA-256 que a la descarga.
        local = AQUI / "descargas" / url.rsplit("/", 1)[1]
        origen = local.as_uri() if local.is_file() else url
        with pide(origen) as x, open(zip_, "wb") as f:
            total = int(x.headers.get("Content-Length") or 40e6) or 1
            while True:
                b = x.read(1 << 20)
                if not b:
                    break
                f.write(b)
                suma.update(b)
                hecho += len(b)
                avisa(parte * (n + hecho / total), "%s, %d de %d MB" % (nombre, hecho // 10 ** 6, total // 10 ** 6))
        if suma.hexdigest() != sha:
            raise Fallo("Una descarga llegó dañada", "%s: su suma no coincide con la publicada. Reintenta la descarga." % nombre)
        nueva = t / "paquete/pieza"
        shutil.rmtree(nueva, ignore_errors=True)
        with zipfile.ZipFile(zip_) as z:
            z.extractall(nueva)
        if not (nueva / marca).is_file():
            raise Fallo("El paquete está incompleto", nombre)
        destino.parent.mkdir(parents=True, exist_ok=True)
        shutil.rmtree(destino, ignore_errors=True)
        nueva.rename(destino)
        zip_.unlink()
    if not sin_stub:
        stub, total = t / "stub", 3.02e9
        cuenta = lambda: avisa(.04 + .94 * min(1, peso(stub) / total), "Arranque de Apple, %.1f de 3 GB" % min(3, peso(stub) / 1e9))
        stub.mkdir(exist_ok=True)
        h, extractor = AQUI / "aura/j773g", t / "omarchy-restore-image"
        shutil.copyfile(h / extractor.name, extractor)      # la copia no lleva la cuarentena de una app descargada
        extractor.chmod(0o755)
        vigila(PY + [h / "j773g_stub.py", "fetch", "--out", stub, "--decoder", extractor, "--jobs", "8"], cuenta)
    avisa(1, "Listo")


# ---------------------------------------------------------------------------------------------- el director

# ---- arranque sin portátil
# Aura arranca Windows sola desde la partición EFI interna. Solo vale con 16 GB: es la memoria para la que están puestas las
# direcciones. Con otra memoria, el Mac espera al portátil como hasta la beta 4.
SOLO = AQUI / "piezas/sin-portatil"
SOLO_SUMAS = {"aura": "a1bffc2fb9bf602064d6757aa721c7dae6f310544f78adb74f92dfb7c3d60c2c", "mu": "47388d2de6c8b1d4c5470a3ea3391e3ec1496236fa0e120a0070d23f3f75439e"}
SEGUNDA, SEGUNDA_PORTATIL = "aurora/j773g/stage2.bin", "aurora/j773g/stage2-portatil.bin"
SOLO_MU, SOLO_CFG, SOLO_ACTA = "aurora/j773g/dbmmu.fd", "EFI/Aurora/winboot.cfg", "EFI/Aurora/logs/attempt-0001-pre.log"


def vale_sin_portatil():
    return salida("/usr/sbin/sysctl", "-n", "hw.memsize").strip() == b"17179869184"


def archivos_sin_portatil(interna, externa):
    """Lo que va en J773GESP: Aura con sus opciones, el UEFI y el disco de Windows. La clave es la ruta."""
    interna, externa = (str(uuid.UUID(x)) for x in (interna, externa))
    if interna == externa:
        raise Fallo("Se confundieron las particiones EFI")
    aura, mu = (lzma.decompress((SOLO / n).read_bytes()) for n in ("aura.bin.xz", "mu.fd.xz"))
    if [hashlib.sha256(x).hexdigest() for x in (aura, mu)] != [SOLO_SUMAS["aura"], SOLO_SUMAS["mu"]] \
            or aura[0x808:0x810] != b"AURALOAD" or int.from_bytes(aura[0x818:0x820], "little") != len(aura):
        raise Fallo("El cargador que trae la app está dañado", "Vuelve a descargar la app.", False)
    opciones = ("display=1920x1080@60\nusb4=rear1\ntypec=usb2\nsystem_off=poweroff\nwinmu=%s;%s\n" % (interna, SOLO_MU)).encode()
    cfg = ("windows-esp=%s\nwindows-esp-wait-ms=30000\ninternal-ssd=hidden\nusb-rear=typec\nhub-flash-oe=high\n"
           "hub-wait-ms=5000\nusb3-front=report\n" % externa).encode()
    # Aura rellena el acta al acabar la sesión, si sigue armada: es lo que queda para entender un fallo.
    acta = b"AURA-END-RECORD armed attempt=0001\n".ljust(2 << 20, b"\n")
    return {SOLO_MU: mu, SOLO_CFG: cfg, SOLO_ACTA: acta, SEGUNDA: aura + opciones}


def escribe(ruta, datos):
    """Copia al lado, comprueba y cambia de nombre: un corte deja el archivo de antes."""
    ruta.parent.mkdir(parents=True, exist_ok=True)
    nuevo = ruta.with_name("dbm-nuevo.tmp")
    try:
        with open(nuevo, "wb") as f:
            f.write(datos)
            f.flush()
            os.fsync(f.fileno())
        if nuevo.read_bytes() != datos:
            raise Fallo("La copia del cargador no se relee bien", ruta.name)
        os.replace(nuevo, ruta)
    finally:
        if nuevo.exists():
            nuevo.unlink()


def pon_sin_portatil(punto, interna, externa):
    punto = pathlib.Path(punto)
    segunda, marca = punto / SEGUNDA, punto / "aura-try"
    if not segunda.is_file():
        raise Fallo("No encuentro el cargador en la partición EFI", SEGUNDA)
    if any((punto / n).exists() for n in ("aura-proxy", "EFI/Aurora/aura.cfg")) or (marca.exists() and not marca.read_bytes().startswith(b"spent\n")):
        raise Fallo("La partición EFI tiene una configuración anterior de Aura", "No la cambio.", False)
    archivos = archivos_sin_portatil(interna, externa)
    antes = segunda.read_bytes()
    if b"\nwinmu=" not in antes[-4096:] and not (punto / SEGUNDA_PORTATIL).exists():
        escribe(punto / SEGUNDA_PORTATIL, antes)
    for n, datos in archivos.items():                                        # la segunda etapa va la última
        escribe(punto / n, datos)
    os.sync()


def quita_sin_portatil(punto):
    punto = pathlib.Path(punto)
    if not (punto / SEGUNDA_PORTATIL).is_file():
        raise Fallo("No hay un cargador anterior que devolver")
    escribe(punto / SEGUNDA, (punto / SEGUNDA_PORTATIL).read_bytes())
    os.sync()


def cambia_portatil(con):
    """Órdenes «sin-portatil» y «con-portatil», para un Windows de este proyecto que ya está instalado."""
    if os.geteuid() != 0:
        raise SystemExit("Ejecútalo con sudo.")
    try:
        a = arranque_actual()
        if a["ambiguo"] or not a["volumen"] or not a["esp"]:
            raise Fallo("No encuentro el arranque en el disco interno")
        interna = info(a["esp"])
        if interna.get("VolumeName") != ESP or interna.get("Content") != "EFI" or not interna.get("Internal"):
            raise Fallo("La partición EFI no es la esperada")
        externa = None
        if not con:
            if salida("/usr/sbin/sysctl", "-n", "hw.model").decode().strip() != MODELO or not vale_sin_portatil():
                raise Fallo("El arranque sin portátil solo vale en un Mac mini M4 con 16 GB de memoria")
            todas = [info(p["DeviceIdentifier"]) for d in plist(DU, "list", "-plist", "external", "physical").get("AllDisksAndPartitions", [])
                     for p in d.get("Partitions", []) if p.get("Content") == "EFI" and p.get("VolumeName") == "J773GWINESP"]
            if len(todas) != 1 or todas[0].get("BusProtocol") != "PCI-Express":
                raise Fallo("Conecta por Thunderbolt o USB4 el disco con Windows, y solo ese")
            externa = todas[0]["DiskUUID"]
        montada = interna.get("MountPoint")
        punto = montada or tempfile.mkdtemp(prefix="dualbootm4-efi-")
        if not montada and subprocess.run([DU, "mount", "nobrowse", "-mountPoint", punto, interna["DeviceIdentifier"]], capture_output=True).returncode:
            os.rmdir(punto)
            raise Fallo("No pude montar la partición EFI")
        try:
            quita_sin_portatil(punto) if con else pon_sin_portatil(punto, interna["DiskUUID"], externa)
        finally:
            if not montada:
                subprocess.run([DU, "unmount", interna["DeviceIdentifier"]], capture_output=True)
                if os.path.isdir(punto) and not os.path.ismount(punto):
                    os.rmdir(punto)
    except Fallo as f:
        raise SystemExit("%s. %s" % (f.titulo, f.detalle))
    print("Hecho. En el próximo arranque de AuraJ773G el Mac %s." % ("espera al portátil" if con else "inicia Windows solo"))


class Paralela(threading.Thread):
    """Una orden que corre mientras el director hace otra cosa; guarda su último progreso y su fallo."""
    def __init__(self, director, cmd):
        super().__init__(daemon=True)
        self.d, self.cmd, self.ultimo, self.fallo = director, cmd, None, None
        self.start()

    def run(self):
        try:
            rc, u = self.d.hijo(self.cmd, evento=lambda e: setattr(self, "ultimo", e))
            if rc:
                raise Fallo("Falló la descarga", motivo(u))
        except Exception as e:
            self.fallo = e


class Director:
    ETAPAS_WINDOWS = (("", 0, .06, 25, "Preparando la máquina virtual"), ("QEMU install:", .06, .50, 185, "Copiando Windows al disco"),
                      ("QEMU first-boot:", .56, .32, 145, "Primer arranque de Windows"),
                      ("QEMU verify-boot:", .88, .12, 50, "Comprobando que Windows arranca solo"))
    ETAPAS_DRIVERS = (("", 0, .15, 12, "Preparando los drivers"), ("QEMU 1-copiar:", .15, .25, 30, "Copiando los drivers"),
                      ("QEMU 2-preparar:", .40, .60, 90, "Windows instala los drivers"))

    def __init__(self, ruta, ensayo=False):
        self.ruta, self.solo_ensayo = pathlib.Path(ruta), ensayo
        self.plan = json.loads(self.ruta.read_text())
        p, self.t = self.plan, pathlib.Path(self.plan["trabajo"])
        self.uid, self.gid, self.raiz = int(p["uid"]), int(p["gid"]), os.geteuid() == 0
        yo = pwd.getpwuid(self.uid)
        self.casa, self.nombre = yo.pw_dir, yo.pw_name
        s = os.lstat(self.t)
        if self.uid == 0 or p["usuario_mac"] != yo.pw_name or self.ruta.parent != self.t or not stat.S_ISDIR(s.st_mode) \
                or s.st_uid != self.uid or s.st_mode & 0o022 or not re.fullmatch(r"trabajo-\d{8}-\d{6}(-[0-9a-f]{8})?", self.t.name):
            raise SystemExit("plan no válido")
        if not re.fullmatch(r"[A-Za-z0-9-]{1,20}", p["usuario_windows"]) or not isinstance(p["serie"], str) or not p["serie"]:
            raise SystemExit("plan no válido")
        self.prueba = json.loads(os.environ["DBM_PRUEBA"]) if os.environ.get("DBM_PRUEBA") else None
        if self.raiz == bool(self.prueba):
            raise SystemExit("hace falta permiso de administrador" if not self.raiz else "la prueba no se hace como root")
        self.cerrojo, self.alto, self.cancelable, self.paralela = threading.Lock(), threading.Event(), True, None
        self.ev, self.reg = self.abre("eventos.jsonl"), self.abre("registro.txt")
        (self.t / "estado").mkdir(exist_ok=True)
        if self.raiz:
            os.lchown(self.t / "estado", self.uid, self.gid)
        self.e = {"hechas": [], "externo": False, "interno": False, "datos": {}}
        if (self.t / "estado/motor.json").is_file():
            self.e = json.loads((self.t / "estado/motor.json").read_text())
        self.datos = self.e["datos"]
        grupos = [g for g in os.getgrouplist(self.nombre, self.gid) if g >= 0][:16]
        self.persona = {"user": self.uid, "group": self.gid, "extra_groups": grupos} if self.raiz else {}
        self.entorno = {"PATH": "%s:/usr/bin:/bin:/usr/sbin:/sbin" % BREW, "HOME": self.casa, "USER": self.nombre, "LOGNAME": self.nombre,
                        "LANG": "es_ES.UTF-8", "TMPDIR": "/tmp"}

    # ---- eventos, registro y estado
    def abre(self, nombre):
        fd = os.open(self.t / nombre, os.O_WRONLY | os.O_CREAT | os.O_APPEND | os.O_NOFOLLOW, 0o600)
        if self.raiz:
            os.fchown(fd, self.uid, self.gid)
        return os.fdopen(fd, "a", encoding="utf-8")

    def emite(self, t, **k):
        with self.cerrojo:
            self.ev.write(json.dumps(dict({"t": t}, **k), ensure_ascii=False) + "\n")
            self.ev.flush()

    def registro(self, linea):
        linea = linea.rstrip()
        if linea:
            with self.cerrojo:
                self.reg.write("%s  %s\n" % (time.strftime("%H:%M:%S"), linea))
                self.reg.flush()
            self.emite("registro", linea=linea[:500])

    def guarda(self):
        tmp = self.t / "estado/motor.json.nuevo"
        tmp.write_text(json.dumps(self.e, ensure_ascii=False, indent=1))
        os.replace(tmp, self.t / "estado/motor.json")

    def nueva(self, nombre):
        """Una carpeta de registro que todavía no existe, para cada intento."""
        n = 1
        while (self.t / "estado" / ("%s-%d" % (nombre, n))).exists():
            n += 1
        return self.t / "estado" / ("%s-%d" % (nombre, n))

    def progreso(self, fase, fraccion, texto):
        self.emite("progreso", id=fase, fraccion=None if fraccion is None else round(fraccion, 3), texto=texto)

    # ---- órdenes
    def mira_cancelar(self):
        if self.alto.is_set() or (self.cancelable and (self.t / "cancelar").exists()):
            raise Cancelado()

    def hijo(self, cmd, raiz=False, linea=None, evento=None, latido=None):
        """Lanza una orden, pasa su salida al registro y devuelve (código, últimas líneas). Cancelar la detiene."""
        kw = dict(self.persona) if not raiz else {}
        env = dict(self.entorno)
        if raiz and self.raiz:
            env.update(SUDO_UID=str(self.uid), SUDO_GID=str(self.gid), SUDO_USER=self.nombre)
        p = subprocess.Popen([str(c) for c in cmd], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=env,
                             cwd="/", start_new_session=True, **kw)
        cola, ultimas, fallo = queue.Queue(), [], None

        def lee():
            for x in p.stdout:
                cola.put(x.decode(errors="replace").rstrip("\r\n").split("\r")[-1])
            cola.put(None)
        threading.Thread(target=lee, daemon=True).start()
        while True:
            try:
                x = cola.get(timeout=0.3)
                if x is None:
                    break
                if x.startswith('{"') and '"t": "' in x:
                    e = json.loads(x)
                    if e["t"] == "fallo":
                        fallo = Fallo(e["titulo"], e["detalle"], e["reintentar"])
                    elif e["t"] == "dato":
                        self.datos.update({k: v for k, v in e.items() if k != "t"})
                    elif evento:
                        evento(e)
                    continue
                self.registro(x)
                ultimas = (ultimas + [x])[-40:]
                if linea:
                    linea(x)
            except queue.Empty:
                pass
            try:
                self.mira_cancelar()
            except Cancelado:
                for s in (signal.SIGTERM, signal.SIGKILL):
                    try:
                        os.killpg(p.pid, s)
                        p.wait(40)
                        break
                    except (ProcessLookupError, subprocess.TimeoutExpired):
                        pass
                raise
            if latido:
                latido()
        rc = p.wait()
        if fallo:
            raise fallo
        return rc, ultimas

    def por_etapas(self, fase, etapas, cmd):
        """Corre una orden larga; el progreso sale de la etapa que anuncia su registro y de lo que suele tardar."""
        s = {"i": 0, "t": time.time(), "u": 0}

        def linea(x):
            for i, e in enumerate(etapas):
                if i > s["i"] and e[0] in x:
                    s.update(i=i, t=time.time())

        def latido():
            if time.time() - s["u"] >= 1:
                s["u"] = time.time()
                _, base, ancho, dura, texto = etapas[s["i"]]
                x = (time.time() - s["t"]) / dura
                self.progreso(fase, base + ancho * (.9 * x if x < 1 else .9 + .09 * (1 - math.exp(1 - x))), texto)
        return self.hijo(cmd, raiz=True, linea=linea, latido=latido)

    # ---- fases
    def preparar(self):
        self.disco_elegido()                                                 # antes de nada, que el disco siga ahí y sirva
        libre, hace = shutil.disk_usage(self.t).free // GB, 17 if self.sin_arranque() else 42
        if libre < hace and not self.prueba:
            raise Fallo("Falta espacio en este Mac", "Hay %d GB libres y hacen falta %d." % (libre, hace))
        self.acceso()
        if not self.solo_ensayo:
            self.lanza_descarga()
        rc, u = self.hijo(PY + [YO, "_preparar", "--plan", self.ruta], evento=lambda e: self.emite(**e))
        if rc:
            raise Fallo("No pude preparar Windows", motivo(u))

    def acceso(self):
        """Antes de cambiar nada: que macOS deje leer los dos discos en crudo y que la máquina virtual arranque."""
        if not self.prueba:
            import j773g_hostinstall as hi
            propio = disco_macos()
            actual = arranque_actual()
            if actual["ambiguo"] or bool(actual["volumen"]) != bool(actual["esp"]):
                raise Fallo("No pude verificar el arranque interno",
                            "Revisa el disco de macOS y las particiones AuraJ773G y J773GESP antes de instalar.")
            for bsd, que in ((hi.ioreg_disk(self.plan["serie"])["bsd"], "el disco externo"), (propio, "el disco interno")):
                try:
                    gpt = comprueba_lectura(bsd, que)
                except Fallo as e:
                    self.registro("%s. %s" % (e.titulo, e.detalle))
                    raise
                self.registro("  ok  se puede leer %s%s" % (que, "" if gpt else " (sin tabla GPT)"))
        try:
            q = subprocess.run([str(BREW / "qemu-system-aarch64"), "-machine", "virt", "-accel", "hvf", "-cpu", "host", "-m", "256", "-display", "none",
                                "-serial", "none", "-monitor", "stdio", "-S"], input=b"quit\n", stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                               env=self.entorno, cwd="/", timeout=30, **self.persona)
            error = q.stdout.decode(errors="replace").strip()[-300:] if q.returncode else None
        except (OSError, subprocess.TimeoutExpired) as e:
            error = str(e)
        if error:
            self.registro("qemu: " + error)
            raise Fallo("La máquina virtual no arranca", "QEMU no pudo usar la virtualización de este Mac. No se cambió nada.")
        self.registro("  ok  la máquina virtual arranca")

    def ensayo(self):
        """Los planes de disco de verdad, con permiso de administrador y sin escribir: solo leen y dicen qué harían."""
        if self.prueba:
            return
        import j773g_hostinstall as hi
        d, s = self.disco_elegido(), self.plan["serie"]
        self.progreso("ensayo", .2, "Repasando el disco externo")
        if info(hi.ioreg_disk(s)["bsd"]).get("Content") != "GUID_partition_scheme":
            self.registro("  ok  el disco externo es nuevo o no tiene tabla GPT: se crea al instalar")
        else:
            rc, u = self.hijo(PY + [DISCOS, "corsair-whole", "plan", "--expect-serial", s, "--expect-model", d["modelo"], "--expect-size", d["bytes"],
                                    "--reinitialize", "--deep-checks"], raiz=True)
            if rc:
                raise Fallo("Ese disco no pasa las comprobaciones", motivo(u))
        self.progreso("ensayo", .6, "Repasando el disco interno")
        if not self.sin_arranque():
            rc, u = self.hijo(PY + [DISCOS, "internal", "plan", "--deep-checks"], raiz=True)
            if rc:
                raise Fallo("El disco interno no pasa las comprobaciones", motivo(u))
        self.progreso("ensayo", 1, "Listo")

    def lanza_descarga(self):
        plan = dict(self.plan, sin_arranque=self.sin_arranque())
        ruta = self.t / "estado/plan-descarga.json"
        ruta.write_text(json.dumps(plan))
        os.chmod(ruta, 0o644)
        self.paralela = Paralela(self, PY + [YO, "_descargar", "--plan", ruta])

    def descargar(self):
        if self.paralela is None:
            self.lanza_descarga()
        ultimo = None
        while self.paralela.is_alive():
            self.mira_cancelar()
            e = self.paralela.ultimo
            if e and e != ultimo:
                ultimo = e
                self.emite(**e)
            time.sleep(0.3)
        if self.paralela.fallo:
            f, self.paralela = self.paralela.fallo, None
            raise f

    def sin_arranque(self):
        a = arranque_actual()
        return not self.prueba and not self.datos.get("interno") and bool(a["volumen"] and a["esp"])

    def disco_elegido(self):
        if self.prueba:
            i = json.loads(pathlib.Path(self.prueba["identidad"]).read_text())
            return {"modelo": i["model"], "bytes": i["size"]}
        d = next((x for x in discos() if x["serie"] == self.plan["serie"]), None)
        if d is None:
            raise Fallo("No encuentro el disco externo", "Conéctalo directamente al Mac por Thunderbolt y reintenta.")
        if not d["apto"]:
            raise Fallo("Ese disco no sirve", d["motivo"])
        return d

    def disco(self):
        d, carpeta, s = self.disco_elegido(), self.nueva("disco"), self.plan["serie"]
        self.progreso("disco", None, "Borrando y repartiendo %s" % d["modelo"])
        self.mira_cancelar()
        self.punto_sin_retorno()
        self.e["externo"] = True
        self.datos.update(modelo=d["modelo"], bytes=d["bytes"], reparto=str(carpeta / "corsair-whole.env"))
        self.guarda()
        extra = []
        if self.prueba:
            r = subprocess.run(["/usr/bin/hdiutil", "attach", "-nomount", "-imagekey", "diskimage-class=CRawDiskImage", self.prueba["externo"]],
                               capture_output=True, text=True)
            extra = ["--test-image", self.prueba["externo"], "--test-identity", self.prueba["identidad"]]
            dev = r.stdout.split()[0]
        else:
            import j773g_hostinstall as hi
            dev = hi.ioreg_disk(s)["bsd"]                                    # por su serie, y justo antes de usarlo
        try:
            if info(dev).get("Content") != "GUID_partition_scheme":          # un SSD nuevo no trae tabla de particiones
                self.hijo([DU, "eraseDisk", "free", "VACIO", "GPT", dev], raiz=True)
            rc, u = self.hijo(PY + [DISCOS, "corsair-whole", "apply", "--expect-serial", s, "--expect-model", d["modelo"], "--expect-size", d["bytes"],
                                    "--reinitialize", "--confirm-serial", s, "--yes", "--state-dir", carpeta] + extra, raiz=True)
        finally:
            if self.prueba:
                subprocess.run([DU, "unmountDisk", dev], capture_output=True)
                subprocess.run(["/usr/bin/hdiutil", "detach", dev], capture_output=True)
        if rc:
            raise Fallo("No pude preparar el disco externo", motivo(u))

    def punto_sin_retorno(self):
        self.cancelable = False
        self.emite("punto_sin_retorno")

    def windows(self):
        d, carpeta, s = self.datos, self.nueva("windows"), self.plan["serie"]
        cmd = PY + [AQUI / "windows/j773g_hostinstall.py", "--expect-serial", s, "--expect-model", d["modelo"], "--expect-size", d["bytes"],
                    "--esp-tree", self.t / "esp", "--media", self.t / "media/NTASI", "--out", carpeta, "--oobe-user", self.plan["usuario_windows"],
                    "--time-zone", zona(), "--wim-index", d["indice"], "--wim-edition", d["edicion"], "--expect-layout-env", d["reparto"],
                    "--optional-drivers", "none", "--confirm-serial", s]
        if self.prueba:
            cmd += ["--test-target-image", self.prueba["externo"], "--test-identity", self.prueba["identidad"]]
        rc, u = self.por_etapas("windows", self.ETAPAS_WINDOWS, cmd)
        if rc:
            self.e["hechas"].remove("disco")                                 # a medias: se vuelve a repartir y se instala de cero
            raise Fallo("Windows no se instaló", motivo(u))
        self.borra("media", "certs")

    def drivers(self):
        s = self.plan["serie"]
        if not os.path.ismount(self.t / "iso"):
            self.hijo(PY + [YO, "_montar", "--plan", self.ruta])
        cmd = PY + [AQUI / "poner_drivers.py", "--serie", s, "--confirmar", s, "--paquete", self.t / "paquete/DBM", "--iso", self.t / "iso",
                    "--salida", self.nueva("drivers")]
        if self.prueba:
            cmd += ["--prueba-imagen", self.prueba["externo"], "--prueba-identidad", self.prueba["identidad"]]
        rc, u = self.por_etapas("drivers", self.ETAPAS_DRIVERS, cmd)
        if rc:
            raise Fallo("Windows quedó instalado, pero sin todos los drivers", motivo(u))
        self.suelta_iso()
        self.borra("windows.iso", "paquete")

    def arranque(self):
        interno = pathlib.Path(self.datos["interno"]) if self.datos.get("interno") else None
        hecho = json.loads((interno / "state.json").read_text()) if interno and (interno / "state.json").is_file() else None
        if hecho is None and not self.prueba:
            a = arranque_actual()
            if a["ambiguo"]:
                raise Fallo("No pude identificar el arranque del disco interno")
            if a["volumen"] and a["esp"]:
                if not vale_sin_portatil():
                    return "omitida"
                self.progreso("arranque", None, "Apuntando el arranque a este disco")
                esp = info(a["esp"])
                pon_sin_portatil(self.monta_volumen(esp["DiskUUID"]), esp["DiskUUID"], self.esp_externa())
                subprocess.run([DU, "unmount", esp["DeviceIdentifier"]], capture_output=True)
                return None
            if a["volumen"] or a["esp"]:
                raise Fallo("Hay un arranque a medias en el disco interno", "Quítalo con «motor.py deshacer», como explica la guía, y reintenta.")
        prueba = ["--test-image", self.prueba["interno"], "--admin-list", self.prueba["duenos"], "--stub-label", self.prueba["etiqueta"]] \
            if self.prueba else []
        if hecho and not hecho.get("finished"):
            self.progreso("arranque", None, "Deshaciendo un intento anterior")
            rc, u = self.hijo(PY + [DISCOS, "internal", "revert", "--state", interno / "state.json", "--confirm-container", hecho["container_uuid"],
                                    "--yes", "--state-dir", self.nueva("deshecho")] + prueba[:2], raiz=True)
            if rc:
                raise Fallo("No pude deshacer un intento anterior", motivo(u))
            hecho = None
        if not hecho:
            interno = self.nueva("interno")
            caja = self.prueba["contenedor"] if self.prueba else self.contenedor()
            self.progreso("arranque", None, "Haciendo sitio en el disco interno")
            self.datos["interno"], self.e["interno"] = str(interno), True
            self.guarda()

            def linea(x):
                for clave, texto in (("addPartition", "Creando el volumen de arranque"), ("copying", "Copiando el arranque de Apple"),
                                     ("done:", "Comprobando el arranque")):
                    if clave in x:
                        self.progreso("arranque", None, texto)
            rc, u = self.hijo(PY + [DISCOS, "internal", "apply", "--confirm-container", caja, "--yes", "--stub-dir", self.t / "stub",
                                    "--stage1", INTERNO / "stage1-aura.bin", "--state-dir", interno] + prueba, raiz=True, linea=linea)
            if rc:
                raise Fallo("No pude añadir el arranque a este Mac", motivo(u))
            hecho = json.loads((interno / "state.json").read_text())
            if not self.prueba:                                              # para «deshacer», aunque se borre la carpeta de trabajo
                shutil.copyfile(interno / "state.json", self.t.parent / "arranque.json")
        self.progreso("arranque", None, "Copiando el cargador a la partición EFI")
        self.llena_esp(hecho["esp_partuuid"])
        kit = pathlib.Path(self.monta_volumen(hecho["added"][0]["volumes"]["System"])) / "aura-j773g/j773g-1tr.sh"
        # Su registro va a una carpeta propia y no a /tmp. Fuera de Recuperación se para al llegar a esa comprobación.
        apunte = self.nueva("kit")
        apunte.mkdir()
        _, u = self.hijo(["/usr/bin/env", "TMPDIR=%s" % apunte, "/bin/bash", kit, "--check"], raiz=True)
        if not all(any(b in x for x in u) for b in ("  ok  stub", ", MD5 ", "  ok  ESP J773GESP")):
            raise Fallo("El arranque no quedó completo", motivo(u))
        self.borra("stub", "esp")

    def contenedor(self):
        ref = info("/").get("APFSContainerReference")
        for c in plist(DU, "apfs", "list", "-plist", ref).get("Containers", []):
            return c["APFSContainerUUID"]
        raise Fallo("No encuentro la partición de macOS")

    def monta_volumen(self, uuid):
        i = info(uuid)
        if not i.get("MountPoint"):
            subprocess.run([DU, "mount", i.get("DeviceIdentifier", uuid)], capture_output=True)
            i = info(uuid)
        if not i.get("MountPoint"):
            raise Fallo("No pude montar el volumen de arranque")
        return i["MountPoint"]

    def llena_esp(self, uuid):
        """El árbol de la partición EFI, más la segunda etapa con el nombre que busca la primera; se relee entero."""
        arbol = self.t / "esp"
        punto = pathlib.Path(self.monta_volumen(uuid.upper()))
        i = info(uuid.upper())
        if i.get("VolumeName") != ESP or i.get("Content") != "EFI":
            raise Fallo("La partición EFI no es la esperada", "%s, %s" % (i.get("VolumeName"), i.get("Content")))
        env = dict(self.entorno, COPYFILE_DISABLE="1")
        for n in sorted(os.listdir(arbol)):
            if subprocess.run(["/bin/cp", "-RX", str(arbol / n), str(punto)], env=env).returncode:
                raise Fallo("No pude copiar el cargador", n)
        segunda = punto / "aurora/j773g/stage2.bin"
        shutil.copyfile(arbol / "aurora/j773g/aura-j773g-esp-stage2.bin", segunda)
        subprocess.run(["/usr/sbin/dot_clean", "-m", str(punto)], capture_output=True)
        os.sync()
        lineas = [x.split(None, 1) for x in (arbol / "MANIFEST.sha256").read_text().splitlines() if x.strip()]
        lineas.append((suma(arbol / "aurora/j773g/aura-j773g-esp-stage2.bin"), "aurora/j773g/stage2.bin"))
        for s, n in lineas:
            if suma(punto / n.lstrip("*").strip()) != s:
                raise Fallo("La copia del cargador no se relee bien", n)
        if vale_sin_portatil():
            pon_sin_portatil(punto, uuid, self.esp_externa())
        subprocess.run([DU, "unmount", i["DeviceIdentifier"]], capture_output=True)

    def terminar(self):
        perfil = self.perfil()
        uuid = self.volumen_arranque()
        if not self.prueba and arranque_actual()["predeterminado"]:
            return "omitida"
        error = None
        for _ in range(5):
            clave = self.pide_clave(error)
            if not clave:
                raise Fallo("Falta elegir el disco de arranque", "Todo lo demás está hecho. Reintenta y escribe la contraseña de tu Mac.")
            error = self.elige_arranque(uuid, clave)
            if error is None:
                self.registro("perfil para el portátil: %s" % perfil.name)
                return None
            self.registro(error)
        raise Fallo("macOS no aceptó el disco de arranque", error)

    def volumen_arranque(self):
        if self.prueba:
            return json.loads((pathlib.Path(self.datos["interno"]) / "state.json").read_text())["added"][0]["volumes"]["System"]
        v = arranque_actual()["volumen"]
        for d in plist(DU, "apfs", "list", "-plist").get("Containers", []):
            for x in d.get("Volumes", []):
                if v and x.get("DeviceIdentifier") == v and x.get("Name") == ETIQUETA and x.get("Roles") == ["System"]:
                    return x["APFSVolumeUUID"]
        raise Fallo("No encuentro el volumen %s en el disco interno" % ETIQUETA)

    def pide_clave(self, error=None):
        """La contraseña llega por un FIFO: no toca el disco, ni el registro, ni los argumentos."""
        fifo = self.t / "clave.fifo"
        fin = time.time() + 15
        while not fifo.exists() and time.time() < fin:
            time.sleep(.2)
        try:
            fd = os.open(fifo, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW)
        except OSError:
            raise Fallo("No pude pedir la contraseña")
        try:
            s = os.fstat(fd)
            if not stat.S_ISFIFO(s.st_mode) or s.st_uid != self.uid:
                raise Fallo("No pude pedir la contraseña")
            self.emite("pide", que="clave", **({"error": error} if error else {}))
            datos = b""
            while b"\n" not in datos:
                try:
                    x = os.read(fd, 1024)
                except BlockingIOError:
                    x = b""
                datos += x
                if self.alto.is_set():
                    raise Cancelado()
                if not self.sigue_la_app():                                  # si se cerró de golpe, nadie va a contestar
                    raise Fallo("Falta elegir el disco de arranque", "La aplicación se cerró antes de escribir la contraseña.")
                if not x:
                    time.sleep(.2)
            return datos.split(b"\n")[0]
        finally:
            os.close(fd)

    def sigue_la_app(self):
        try:
            os.kill(int(self.plan.get("app") or os.getpid()), 0)
        except ProcessLookupError:
            return False
        except PermissionError:
            pass
        return True

    def elige_arranque(self, uuid, clave):
        """Deja AuraJ773G como arranque, como el instalador oficial: enseña SystemVersion, bless, y lo vuelve a esconder.
        Devuelve None o el motivo por el que macOS no quiso."""
        punto = pathlib.Path(self.monta_volumen(uuid))
        nucleo = punto / "System/Library/CoreServices"
        ver, oculto = nucleo / "SystemVersion.plist", nucleo / "SystemVersion-disabled.plist"
        i = info(uuid)
        if not (punto / ".IAPhysicalMedia").exists() or not (ver.exists() or oculto.exists()):
            raise Fallo("El volumen de arranque está incompleto", str(punto))
        subprocess.run(["/sbin/mount", "-u", "-w", str(punto)], capture_output=True)
        try:
            if oculto.exists() and not ver.exists():
                oculto.rename(ver)
            os.sync()
            if self.prueba:
                r = subprocess.CompletedProcess([], 0 if clave == b"prueba" else 1, b"", b"contrasena de prueba incorrecta")
            else:
                r = subprocess.run(["/usr/sbin/bless", "--setBoot", "--device", "/dev/" + i["DeviceIdentifier"], "--user", self.nombre,
                                    "--stdinpass"], input=clave + b"\n", capture_output=True)
        finally:
            if ver.exists() and not oculto.exists():
                ver.rename(oculto)
            os.sync()
        if r.returncode:
            self.registro("bless: " + (r.stderr or r.stdout).decode(errors="replace").strip()[-300:])
            return "macOS no aceptó esa contraseña."
        if not self.prueba:
            time.sleep(1)
            boot = info(salida("/usr/sbin/bless", "--getBoot").decode().strip())
            grupo = (i.get("APFSVolumeGroupID") or "-").upper()
            if (boot.get("APFSVolumeGroupID") or "").upper() != grupo or grupo not in salida("/usr/sbin/nvram", "-p").decode(errors="replace").upper():
                return "macOS aceptó la contraseña, pero el arranque no cambió."
        return None

    def esp_externa(self):
        reparto = dict(x.split("=", 1) for x in pathlib.Path(self.datos["reparto"]).read_text().split() if "=" in x)
        return reparto["CORSAIR_ESP_PARTUUID"]

    def perfil(self):
        """El perfil para el portátil Linux, con los identificadores de este disco y de este Mac."""
        p = json.loads((AQUI / "piezas/perfil-portatil.json").read_text())
        if self.datos.get("interno"):
            esp = json.loads((pathlib.Path(self.datos["interno"]) / "state.json").read_text())["esp_partuuid"]
        else:
            esp = info(arranque_actual()["esp"])["DiskUUID"]
        texto = json.dumps(p, indent=1).replace("<UUID-J773GESP>", esp.lower()).replace("<UUID-ESP-CORSAIR>", self.esp_externa().lower())
        ruta = self.t / "DualBootM4-perfil-portatil.json"
        ruta.write_text(texto + "\n")
        return ruta

    # ---- limpieza
    def suelta_iso(self):
        desmonta(self.t / "iso")

    def borra(self, *nombres):
        for n in nombres:
            p = self.t / n
            if p.is_dir() and not p.is_symlink():
                shutil.rmtree(p, ignore_errors=True)
            elif p.exists() or p.is_symlink():
                p.unlink()

    def limpia_viejos(self):
        """De instalaciones anteriores solo se guarda el registro; lo que ya se bajó de Apple lo aprovecha la siguiente."""
        for v in sorted(self.t.parent.glob("trabajo-*")):
            if v == self.t or v.is_symlink() or not re.fullmatch(r"trabajo-\d{8}-\d{6}(-[0-9a-f]{8})?", v.name) or v.stat().st_uid != self.uid:
                continue
            desmonta(v / "iso")
            if not self.solo_ensayo and (v / "stub").is_dir() and not (self.t / "stub").exists():
                (v / "stub").rename(self.t / "stub")
            for n in PESADO:
                if n == "stub" and self.solo_ensayo:
                    continue
                p = v / n
                if p.is_dir() and not p.is_symlink():
                    shutil.rmtree(p, ignore_errors=True)
                elif p.exists():
                    p.unlink()

    def devuelve(self):
        """Todo lo de la carpeta de trabajo queda a nombre de la persona."""
        if self.raiz:
            for r, ds, fs in os.walk(self.t):
                if os.path.ismount(r):
                    ds[:] = []
                    continue
                for n in ds + fs:
                    if not os.path.ismount(os.path.join(r, n)):
                        os.lchown(os.path.join(r, n), self.uid, self.gid)

    # ---- todo seguido
    def instalar(self):
        for s in (signal.SIGTERM, signal.SIGHUP, signal.SIGINT):
            signal.signal(s, lambda *_: self.alto.set())
        despierto = subprocess.Popen(["/usr/bin/caffeinate", "-ims", "-w", str(os.getpid())])
        self.registro("DualBootM4 %s, macOS %s" % (VERSION, salida("/usr/bin/sw_vers", "-productVersion").decode().strip()))
        fase, fin = None, None
        try:
            if self.e["externo"]:
                self.punto_sin_retorno()
            self.mira_cancelar()                                             # se pudo cancelar antes de que esto arrancara
            self.limpia_viejos()
            for fase in ENSAYO if self.solo_ensayo else FASES:
                if fase in self.e["hechas"]:
                    self.emite("fase", id=fase, estado="hecha")
                    continue
                self.mira_cancelar()
                self.emite("fase", id=fase, estado="activa")
                r = getattr(self, fase)()
                self.e["hechas"].append(fase)
                self.guarda()
                self.emite("fase", id=fase, estado=r or "hecha")
            fin = dict(ok=True, ensayo=True) if self.solo_ensayo else dict(ok=True, perfil=str(self.t / "DualBootM4-perfil-portatil.json"))
        except Cancelado:
            fin = dict(ok=False, titulo="Prueba cancelada" if self.solo_ensayo else "Instalación cancelada", detalle="", reintentar=False)
        except Fallo as f:
            fin = dict(ok=False, titulo=f.titulo, detalle=f.detalle, reintentar=f.reintentar)
        except OSError as e:
            fin = dict(ok=False, titulo="Algo falló en este paso", detalle=str(e), reintentar=True)
            self.registro(repr(e))
        except Exception as e:
            import traceback
            self.registro(traceback.format_exc().replace("\n", " | "))
            fin = dict(ok=False, titulo="Algo falló en este paso", detalle="%s: %s" % (type(e).__name__, e), reintentar=True)
        finally:
            self.alto.set()
            if self.paralela:
                self.paralela.join(60)
            self.guarda()
            self.suelta_iso()
            if fin and fin["ok"]:
                self.borra(*PESADO)
            self.devuelve()
            despierto.terminate()
        if not fin["ok"]:
            if fase:
                self.emite("fase", id=fase, estado="error")
            fin["cambios"] = "interno" if self.e["interno"] else "externo" if self.e["externo"] else "ninguno"
        self.emite("fin", registro=str(self.t), **fin)
        return 0 if fin["ok"] else 1


def suma(ruta):
    h = hashlib.sha256()
    with open(ruta, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def motivo(lineas):
    """La línea del registro que explica un fallo."""
    for marca in ("REFUSED", "STOPPED", "PARADO", "FALL", "error", "Error"):
        for x in reversed(lineas):
            if marca in x:
                return re.sub(r"^\[[0-9:]+\] ", "", x).strip()[:300]
    return (lineas or [""])[-1][:300]


# ---------------------------------------------------------------------------------------------- simulación y deshacer

def simular(ruta, ensayo=False):
    """Los mismos eventos que una instalación, sin tocar nada. DBM_SIMULAR_FALLO=fase la hace fallar ahí una vez."""
    plan = json.loads(pathlib.Path(ruta).read_text())
    t, dura = pathlib.Path(plan["trabajo"]), float(os.environ.get("DBM_SIMULAR_SEGUNDOS", "4"))
    f = open(t / "eventos.jsonl", "a", encoding="utf-8")

    def emite(tipo, **k):
        f.write(json.dumps(dict({"t": tipo}, **k), ensure_ascii=False) + "\n")
        f.flush()
    textos = dict(preparar="Partiendo la imagen de Windows", descargar="Arranque de Apple, 1.4 de 3 GB", disco="Borrando y repartiendo el disco",
                  windows="Copiando Windows al disco", drivers="Windows instala los drivers", arranque="Copiando el arranque de Apple", terminar="",
                  ensayo="Repasando los discos")
    fallar = os.environ.get("DBM_SIMULAR_FALLO") if not (t / "ya-fallo").exists() else None
    for fase in ENSAYO if ensayo else FASES:
        if fase == "disco":
            emite("punto_sin_retorno")
        emite("fase", id=fase, estado="activa")
        emite("registro", linea="simulación: " + (textos[fase] or fase))
        for i in range(20 if fase != "terminar" else 0):
            if (t / "cancelar").exists() and fase in ("preparar", "descargar", "ensayo"):
                emite("fase", id=fase, estado="error")
                return emite("fin", ok=False, titulo="Prueba cancelada" if ensayo else "Instalación cancelada", detalle="", cambios="ninguno",
                             reintentar=False, registro=str(t))
            emite("progreso", id=fase, fraccion=None if fase in ("disco", "arranque") else i / 20, texto=textos[fase])
            time.sleep(dura / 20)
        if fase == fallar:
            (t / "ya-fallo").touch()
            emite("fase", id=fase, estado="error")
            return emite("fin", ok=False, titulo="Windows quedó instalado, pero sin todos los drivers", detalle="Fallo simulado.",
                         cambios="externo" if fase in FASES[2:] else "ninguno", reintentar=True, registro=str(t))
        if fase == "terminar":
            emite("pide", que="clave")
            with open(t / "clave.fifo", "rb") as x:
                if not x.readline().strip():
                    emite("fase", id=fase, estado="error")
                    return emite("fin", ok=False, titulo="Falta elegir el disco de arranque", detalle="Todo lo demás está hecho.",
                                 cambios="interno", reintentar=True, registro=str(t))
        emite("fase", id=fase, estado="hecha")
    if ensayo:
        return emite("fin", ok=True, ensayo=True, registro=str(t))
    (t / "perfil-simulado.json").write_text("{}\n")
    emite("fin", ok=True, perfil=str(t / "perfil-simulado.json"), registro=str(t))


SIMULADO = {
    "version": 1, "mac": {"modelo": MODELO, "nombre": "Mac mini", "chip": "Apple M4", "compatible": True, "motivo": None}, "macos": "27.2",
    "herramientas": {"brew": True, "faltan": []}, "usuario": {"nombre": "ana", "admin": True}, "espacio": {"libre_gb": 120, "necesario_gb": 45},
    "arranque": {"instalado": False, "predeterminado": False},
    "discos": [{"serie": "SIMULADO1", "modelo": "SSD NVMe de 2 TB", "bytes": 2000398934016, "conexion": "Thunderbolt", "apto": True, "motivo": None,
                "contenido": "Vacío"},
               {"serie": "disk9", "modelo": "Pendrive", "bytes": 64000000000, "conexion": "USB", "apto": False, "contenido": "FOTOS",
                "motivo": "Va por USB y así no enseña su número de serie: hace falta una caja Thunderbolt o USB4 con un SSD NVMe."}]}


def deshacer():
    """Quita AuraJ773G y J773GESP del disco interno y le devuelve su sitio a macOS. Pregunta antes."""
    if os.geteuid() != 0 or not os.environ.get("SUDO_USER"):
        raise SystemExit("Ejecútalo con sudo desde tu usuario.")
    yo = pwd.getpwnam(os.environ["SUDO_USER"])
    base = pathlib.Path(yo.pw_dir) / "Library/Application Support/DualBootM4"
    ruta = base / "arranque.json"
    if not ruta.is_file():
        raise SystemExit("No encuentro el registro de la instalación (%s). No se cambió nada." % ruta)
    e = json.loads(ruta.read_text())
    if subprocess.run(PY + [str(DISCOS), "internal", "revert-plan", "--state", str(ruta)]).returncode:
        raise SystemExit("No se cambió nada.")
    print("\nSe borrarán del disco interno los volúmenes de arranque %s y %s. macOS y tus archivos no se tocan.\n"
          "El Windows del disco externo no se borra, pero dejará de poder arrancar en este Mac." % (ETIQUETA, ESP))
    if input("Escribe QUITAR para seguir: ").strip() != "QUITAR":
        raise SystemExit("No se cambió nada.")
    if arranque_actual()["predeterminado"]:
        print("Antes, macOS vuelve a ser el disco de arranque; te pedirá tu contraseña.")
        if subprocess.run(["/usr/sbin/bless", "--mount", "/", "--setBoot", "--user", yo.pw_name]).returncode or arranque_actual()["predeterminado"]:
            raise SystemExit("macOS no volvió a ser el disco de arranque. No se quitó nada.")
    donde = base / time.strftime("deshecho-%Y%m%d-%H%M%S")
    if subprocess.run(PY + [str(DISCOS), "internal", "revert", "--state", str(ruta), "--confirm-container", e["container_uuid"], "--yes",
                            "--state-dir", str(donde)]).returncode:
        raise SystemExit("No terminó. El registro está en %s" % donde)
    ruta.rename(donde / "arranque.json")
    print("Hecho: el espacio vuelve a ser de macOS.")


def main():
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("orden", choices=("estado", "iso", "instalar", "deshacer", "sin-portatil", "con-portatil", "_preparar", "_descargar", "_montar"))
    p.add_argument("--archivo", type=pathlib.Path)
    p.add_argument("--plan", type=pathlib.Path)
    p.add_argument("--simular", action="store_true")
    p.add_argument("--ensayo", action="store_true")
    a = p.parse_args()
    if a.orden == "estado":
        print(json.dumps(SIMULADO if a.simular else estado(), ensure_ascii=False))
    elif a.orden == "iso":
        print(json.dumps({"apta": True, "build": BUILD, "idioma": "es-MX", "edicion": "Windows 11 Pro", "motivo": None}
                         if a.simular else iso(a.archivo), ensure_ascii=False))
    elif a.orden == "deshacer":
        deshacer()
    elif a.orden in ("sin-portatil", "con-portatil"):
        cambia_portatil(a.orden == "con-portatil")
    elif a.orden == "instalar":
        if a.simular:
            simular(a.plan, a.ensayo)
            return 0
        return Director(a.plan, a.ensayo).instalar()
    else:
        plan = json.loads(a.plan.read_text())
        try:
            if a.orden == "_montar":
                monta(plan["iso"], pathlib.Path(plan["trabajo"]) / "iso")
            else:
                (paso_preparar if a.orden == "_preparar" else paso_descargar)(plan)
        except Fallo as f:
            evento("fallo", titulo=f.titulo, detalle=f.detalle, reintentar=f.reintentar)
            return 1
        except OSError as e:
            red = isinstance(e, (urllib.request.URLError, TimeoutError, ConnectionError))
            evento("fallo", titulo="Falló la descarga" if red else "Algo falló en este paso",
                   detalle="Revisa la conexión a internet y reintenta. (%s)" % e if red else str(e), reintentar=True)
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
