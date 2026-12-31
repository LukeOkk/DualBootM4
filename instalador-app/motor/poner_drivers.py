#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Mete los drivers finales en un Windows ya instalado en un disco externo, desde macOS.

QEMU/HVF recibe el disco externo entero y arranca dos veces:
  1. una WinPE desechable copia el paquete a C:\\ProgramData\\DualBootM4\\instalar;
  2. arranca ese Windows: firma los drivers con un certificado propio, los deja en su
     almacén, reinicia una vez y se apaga.
El disco se elige por número de serie, nunca por /dev/diskN. Sin --confirmar es un ensayo:
el disco se abre en solo lectura y todo lo escrito va a un archivo temporal. Con --prueba-imagen
trabaja sobre un archivo de imagen, sin privilegios.
"""
import argparse, os, pathlib, pwd, re, shutil, subprocess, sys, time, uuid

AQUI = pathlib.Path(__file__).resolve().parent
PASOS = ("ethernet", "dart", "wifi", "bluetooth", "audio", "hdmi", "pantalla-idd", "gpu", "sonido-hdmi", "cec", "arranque")


def crlf(origen, destino):
    datos = origen.read_bytes().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")
    destino.write_bytes(datos)
    return destino


def medio(a, out, t, run):
    """FAT con el paquete y los guiones; aquí deja también Windows su resultado."""
    img = out / "paquete.img"
    total = sum(f.stat().st_size for f in a.paquete.rglob("*") if f.is_file())
    mib = max(256, (total >> 20) * 5 // 4 + 128)
    with open(img, "wb") as f:
        f.truncate(mib << 20)
    env = dict(os.environ, MTOOLS_SKIP_CHECK="1")
    run([t["mformat"], "-i", img, "-F", "-v", "DBMPAQUETE", "::"], check=True, env=env)
    (out / "DBM-SERVICIO.TAG").write_text("DualBootM4\r\n")
    sueltos = [out / "DBM-SERVICIO.TAG"] + [crlf(a.win / n, out / n) for n in ("dbm-preparar.cmd", "envoltorio.cmd")]
    run([t["mcopy"], "-i", img] + sueltos + ["::/"], check=True, env=env)
    run([t["mcopy"], "-s", "-Q", "-i", img, a.paquete, "::/DBM"], check=True, env=env)
    return img


def winpe(a, out, t, run, gpt):
    """Disco de arranque: la WinPE de la ISO de Windows con el guion de servicio."""
    arbol = out / "winpe"
    arbol.mkdir()
    for d in ("efi", "boot"):
        subprocess.run(["/bin/cp", "-cR", str(a.iso / d), str(arbol / d)], check=True)
    (arbol / "sources").mkdir()
    subprocess.run(["/bin/cp", "-c", str(a.iso / "sources/boot.wim"), str(arbol / "sources/boot.wim")], check=True)
    subprocess.run(["/bin/chmod", "-R", "u+w", str(arbol)], check=True)
    crlf(a.win / "dbm-servicio.cmd", out / "dbm-servicio.cmd")
    crlf(a.win / "winpeshl.ini", out / "winpeshl.ini")
    ordenes = "add '%s' '\\Windows\\System32\\dbm-servicio.cmd'\nadd '%s' '\\Windows\\System32\\winpeshl.ini'\n" % (
        out / "dbm-servicio.cmd", out / "winpeshl.ini")
    subprocess.run([t["wimlib-imagex"], "update", str(arbol / "sources/boot.wim"), "2", "--check"],
                   input=ordenes.encode(), check=True, stdout=subprocess.DEVNULL)
    fat = out / "winpe.fat"
    with open(fat, "wb") as f:
        f.truncate(1024 << 20)
    env = dict(os.environ, MTOOLS_SKIP_CHECK="1")
    run([t["mformat"], "-i", fat, "-F", "-v", "DBMWINPE", "::"], check=True, env=env)
    run([t["mcopy"], "-s", "-i", fat, arbol / "efi", arbol / "boot", arbol / "sources", "::/"], check=True, env=env)
    img = out / "winpe.img"
    run([sys.executable, "-IB", gpt, "make", img, "--size-mib", "1100", "--disk-guid", str(uuid.uuid4()),
         "--part", "esp:%s:1040:%s" % (uuid.uuid4(), fat)], check=True)
    fat.unlink()
    shutil.rmtree(arbol)
    return img


def mira_windows(hi, ident):
    """Con el disco montado en solo lectura: que sea un Windows de este proyecto y que no esté hibernado."""
    guid = next(x["guid"] for x in ident["diskutil_partitions"] if x["content"] == "Microsoft Basic Data")
    hi.run(["/usr/sbin/diskutil", "mount", "readOnly", guid])
    raiz = pathlib.Path(hi.plist_of(["/usr/sbin/diskutil", "info", "-plist", guid]).get("MountPoint") or "/no-montado")
    try:
        if not (raiz / "Windows").is_dir():
            hi.log("aviso: macOS no pudo leer la partición de Windows; la comprueba la WinPE")
            return
        if not (raiz / "Windows/Setup/Scripts/j773g-boot-evidence.cmd").is_file():
            raise hi.Refusal(51, "el disco no tiene un Windows instalado con el instalador de este proyecto")
        h = raiz / "hiberfil.sys"
        if h.exists():
            with open(h, "rb") as f:
                if f.read(4).lower() in (b"hibr", b"rstr"):
                    raise hi.Refusal(52, "Windows está hibernado: arráncalo, apágalo del todo y repite")
    except OSError as e:
        hi.log("aviso: macOS no pudo leer la partición de Windows (%s); la comprueba la WinPE" % e.strerror)


def main():
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--serie", required=True, help="número de serie del disco externo")
    p.add_argument("--confirmar", metavar="SERIE", help="repite la serie para escribir de verdad")
    p.add_argument("--paquete", type=pathlib.Path, default=AQUI / "drivers/DBM")
    p.add_argument("--iso", type=pathlib.Path, required=True, help="ISO de Windows 11 ARM64 montada (o su contenido)")
    p.add_argument("--glass", type=pathlib.Path, default=AQUI / "windows", help="carpeta con j773g_hostinstall.py y j773g_gpt.py")
    casa = pathlib.Path(pwd.getpwuid(int(os.environ.get("SUDO_UID", os.getuid()))).pw_dir)
    p.add_argument("--salida", type=pathlib.Path, default=casa / "DualBootM4-registros" / time.strftime("%Y%m%d-%H%M%S"))
    p.add_argument("--qemu", default="/opt/homebrew/bin/qemu-system-aarch64")
    p.add_argument("--firmware", default="/opt/homebrew/share/qemu/edk2-aarch64-code.fd")
    p.add_argument("--prueba-imagen", type=pathlib.Path)
    p.add_argument("--prueba-identidad", type=pathlib.Path)
    p.add_argument("--ram", type=int, default=4096)
    p.add_argument("--smp", type=int, default=4)
    a = p.parse_args()
    a.win = AQUI / "drivers/win"
    sys.path.insert(0, str(a.glass.resolve()))
    import j773g_hostinstall as hi
    R, log, run, out = hi.Refusal, hi.log, hi.run, a.salida.resolve()
    real, prueba = a.confirmar is not None, a.prueba_imagen is not None
    fds = []
    try:
        if real and a.confirmar != a.serie:
            raise R(40, "la serie de --confirmar no coincide")
        if out.exists():
            raise R(2, "ya existe %s" % out)
        t = {n: hi.find_tool(n) for n in ("qemu-img", "wimlib-imagex", "mformat", "mcopy")}
        for f in (a.qemu, a.firmware, a.paquete / "instalar-drivers.ps1", a.iso / "sources/boot.wim",
                  a.iso / "efi/boot/bootaa64.efi", a.glass / "j773g_gpt.py"):
            if not pathlib.Path(f).is_file():
                raise R(30, "falta %s" % f)
        if prueba:
            if os.geteuid() == 0:
                raise R(41, "la prueba sobre una imagen no se hace como root")
            ident = hi.test_identity(argparse.Namespace(test_target_image=str(a.prueba_imagen), test_identity=str(a.prueba_identidad)))
            if ident["serial"] != a.serie:
                raise R(40, "la serie de la prueba no coincide")
            fd = fd_ro = os.open(ident["image"], os.O_RDWR if real else os.O_RDONLY)
            fds.append(fd)
        else:
            if os.geteuid() != 0 or os.environ.get("SUDO_UID", "0") == "0":
                raise R(41, "ejecútalo con sudo desde tu usuario")
            uid, gid = int(os.environ["SUDO_UID"]), int(os.environ["SUDO_GID"])
            visto = hi.ioreg_disk(a.serie)
            q = argparse.Namespace(expect_serial=a.serie, expect_model=visto["model"], expect_size=visto["size"])
            ident = hi.real_identity(q)
            hi.check_identity(q, ident)
            mira_windows(hi, ident)
            ident = hi.real_identity(q)
            for parte, donde in ident["mounted"]:
                guid = {x["bsd"]: x["guid"] for x in ident["diskutil_partitions"]}[parte]
                run(["/usr/sbin/diskutil", "unmount", guid])
            ident = hi.real_identity(q)
            hi.check_identity(q, ident)
            if ident["mounted"]:
                raise R(17, "sigue montado: %s" % ident["mounted"])
            dev = "/dev/r" + ident["bsd"]
            fd_ro = hi.open_device(dev, os.O_RDONLY)
            fds.append(fd_ro)
            fd = fd_ro
            if real:
                fd = hi.open_device(dev, os.O_RDWR)
                fds.append(fd)
                hi.fcntl.flock(fd, hi.fcntl.LOCK_EX | hi.fcntl.LOCK_NB)
            for x in fds:
                st = os.fstat(x)
                if not hi.stat.S_ISCHR(st.st_mode) or [os.major(st.st_rdev), os.minor(st.st_rdev)] != [ident["major"], ident["minor"]]:
                    raise R(42, "el disco cambió mientras se abría")
        lee = lambda o, n: os.pread(fd_ro, n, o)
        gpt = hi.read_gpt(lee, ident["size"] // hi.SECTOR)
        partes = hi.whole_disk_layout(gpt["partitions"], 40 << 30)
        if not prueba:
            hi.views_agree(partes, ident)
        etiqueta = hi.fat_boot_sector(lee, partes["esp"]["offset"])
        if etiqueta is None or etiqueta.upper() == "J773GESP":
            raise R(23, "la partición EFI no es la de un Windows instalado por este proyecto")
        if not prueba:
            hi.lend_device(fd, uid)
            os.setgroups([])
            os.setgid(gid)
            os.setuid(uid)
            if os.geteuid() == 0:
                raise R(41, "no se pudieron soltar los privilegios")
        os.environ["HOME"] = str(casa)
        (out / "logs").mkdir(parents=True)
        log.attach(out / "registro.txt")
        log("disco: %s de %d GB, modo %s" % (ident["model"], ident["size"] // 10**9, "REAL" if real else "ENSAYO (solo lectura)"))
        paq = medio(a, out, t, run)
        pe = winpe(a, out, t, run, a.glass / "j773g_gpt.py")
        log("medios preparados")
        if real:
            disco = ["-drive", "if=none,id=cor,format=raw,file.driver=%s,file.filename=/dev/fd/%d,file.locking=off" %
                     ("file" if prueba else "host_device", fd)]
        else:
            capa = out / "ensayo.qcow2"
            run([t["qemu-img"], "create", "-q", "-f", "qcow2", capa, str(ident["size"])], check=True)
            disco = ["-blockdev", "driver=%s,node-name=dev0,filename=/dev/fd/%d,locking=off,read-only=on" % ("file" if prueba else "host_device", fd),
                     "-blockdev", "driver=raw,node-name=base0,file=dev0,read-only=on",
                     "-blockdev", "driver=file,node-name=capa0,filename=%s" % capa,
                     "-blockdev", "driver=qcow2,node-name=cor,file=capa0,backing=base0"]
        stage = ["-drive", "if=none,id=paq,format=raw,file=%s,file.locking=off" % paq,
                 "-device", "usb-storage,drive=paq,removable=on,serial=DBMPAQUETE"]
        r1 = hi.Qemu(a, out, "1-copiar").run(
            ["-drive", "if=none,id=pe,format=raw,file=%s,readonly=on" % pe,
             "-device", "usb-storage,drive=pe,removable=on,bootindex=1"] + stage + disco +
            ["-device", "usb-storage,drive=cor,serial=CORSAIR"], 900, pass_fds=(fd,))
        res = out / "resultado"
        res.mkdir()

        def trae(*nombres):
            for n in nombres:
                run([t["mcopy"], "-s", "-n", "-i", paq, "::/" + n, res], env=dict(os.environ, MTOOLS_SKIP_CHECK="1"))
        trae("resultado.txt", "copia.txt", "diskpart.txt")
        kv = hi.kv_file(res / "resultado.txt")
        log("copia: %s" % kv)
        if kv.get("error") == "sin_windows":
            raise R(51, "el disco no tiene un Windows instalado con el instalador de este proyecto; no se cambió nada")
        if r1["timed_out"] or kv.get("hecho") != "1" or any(kv.get(k, "0") != "0" for k in ("copia", "original", "preparar", "envoltorio")):
            raise R(50, "la copia no terminó bien: %s" % kv)
        r2 = hi.Qemu(a, out, "2-preparar").run(stage + disco + ["-device", "usb-storage,drive=cor,serial=CORSAIR,bootindex=1"],
                                               1800, pass_fds=(fd,), reboot=True)
        trae("resultado")
        rc = hi.kv_file(res / "resultado" / "preparar.rc").get("rc")
        crudo = (res / "resultado" / "instalar.log")
        texto = crudo.read_bytes().decode("utf-8-sig", "replace") if crudo.is_file() else ""
        bien = re.search(r"^bien: (.*)$", texto, re.M)
        hechos = [x.split(" ")[0] for x in bien.group(1).strip().split("; ")] if bien else []
        faltan = [x for x in PASOS if x not in hechos]
        log("Windows: rc=%s; %s" % (rc, bien.group(0).strip() if bien else "sin registro"))
        fin = hi.read_gpt(lee, ident["size"] // hi.SECTOR)
        if (fin["primary_sha256"], fin["backup_sha256"]) != (gpt["primary_sha256"], gpt["backup_sha256"]):
            raise R(54, "la tabla de particiones cambió")
        if rc != "0" or faltan or r2["timed_out"]:
            raise R(60, "no quedó completo: rc=%s, faltan %s, tiempo agotado=%s" % (rc, faltan, r2["timed_out"]))
        log("TODO BIEN" + ("" if real else " (ensayo: el disco no se tocó)"))
        return 0
    except R as e:
        log("PARADO %s: %s" % (e.code, e.reason))
        return e.code
    finally:
        for x in fds:
            os.close(x)
        if (out / "logs").is_dir():
            for n in ("winpe.img", "ensayo.qcow2", "paquete.img"):
                (out / n).unlink(missing_ok=True)


if __name__ == "__main__":
    sys.exit(main())
