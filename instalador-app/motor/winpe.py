# SPDX-License-Identifier: MIT
"""La WinPE que instala Windows, hecha con la ISO de la persona: aquí no viaja ningún archivo de Microsoft.

construir() saca la WinPE de la ISO, le añade la extensión HAL del M4, los guiones de instalación y tres certificados públicos de
prueba, y deja el árbol de la partición EFI de arranque. Es la misma receta de Glass (targets/j773g/windows/tools/build-winpe.sh),
sin los drivers de diagnóstico y para cualquier idioma de la ISO.
"""
import hashlib, pathlib, re, shutil, subprocess, sys
import xml.etree.ElementTree as ET

import regf

AQUI = pathlib.Path(__file__).resolve().parent
PIEZAS = AQUI / "piezas"
CARGADOR = "\\Objects\\{7619dcc9-fafe-11d9-b411-000476eba25f}\\Elements"
CERTS = (("ROOT", "OEM_Root_CA_2017.cer", "a194f4ce19e836b0d9ba45d633c17ef63842d648dee003fd89a7ad6cfdf97a0a"),
         ("CA", "OEM_Intermediate_Cert_2017.cer", "f05d96b763527c4d76c0066d390bc3c8bb56dd3fc1133858e67f1c27f3100896"),
         ("TrustedPublisher", "OEM_HAL_Extension_Test_Cert_2017.cer",
          "aa15cddcdd7604b4e230c1eba265f724ba87d8ecb31f4128bc69e8cf5024ecd1"))
USB = {"usbxhci.sys", "ucx01000.sys", "usbhub3.sys", "uaspstor.sys", "usbstor.sys", "usbccgp.sys"}


class ErrorWinpe(Exception):
    pass


def correr(*cmd, **kw):
    r = subprocess.run([str(c) for c in cmd], capture_output=True, **kw)
    if r.returncode:
        raise ErrorWinpe("%s: %s" % (pathlib.Path(str(cmd[0])).name, (r.stderr or r.stdout).decode(errors="replace")[-300:].strip()))
    return r.stdout


def imagenes(wimlib, wim):
    """Las imágenes de un WIM: índice, nombre, edición, arquitectura, compilación e idioma."""
    r = []
    for i in ET.fromstring(correr(wimlib, "info", wim, "--xml").decode("utf-16")).findall("IMAGE"):
        w = i.find("WINDOWS")
        if w is None:
            continue
        t = lambda ruta: (w.findtext(ruta) or "").strip()
        r.append({"indice": int(i.get("INDEX")), "nombre": (i.findtext("DISPLAYNAME") or i.findtext("NAME") or "").strip(),
                  "edicion": t("EDITIONID"), "arm64": t("ARCH") == "12", "idioma": t("LANGUAGES/DEFAULT") or t("LANGUAGES/LANGUAGE"),
                  "build": "%s.%s" % (t("VERSION/BUILD"), t("VERSION/SPBUILD"))})
    return r


def lista(wimlib, wim, indice, ruta):
    return correr(wimlib, "dir", wim, indice, "--path=" + ruta).decode(errors="replace").splitlines()


def crlf(datos):
    return datos.replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")


def construir(wimlib, iso, indice, idioma, certs, tmp, salida, version, log=print):
    iso, certs, tmp, salida = (pathlib.Path(x) for x in (iso, certs, tmp, salida))
    if not re.fullmatch(r"[a-z]{2,3}(-[A-Za-z]{4})?-[A-Z]{2}", idioma):
        raise ErrorWinpe("idioma desconocido: " + idioma)
    for d in (tmp, salida):
        if d.exists():
            raise ErrorWinpe("ya existe %s" % d)
        d.mkdir(parents=True)
    P, install = PIEZAS / "winpe", iso / "sources/install.wim"

    # 1. La WinPE de la ISO, sola
    wim = tmp / "boot.wim"
    log("saco la WinPE de la ISO")
    correr(wimlib, "export", iso / "sources/boot.wim", 2, wim, "--boot")
    if [x["arm64"] for x in imagenes(wimlib, wim)] != [True]:
        raise ErrorWinpe("la WinPE de la ISO no es ARM64")
    hay = {x.rsplit("/", 1)[-1].lower() for x in lista(wimlib, wim, 1, "/Windows/System32/drivers")}
    if USB - hay:
        raise ErrorWinpe("a la WinPE le faltan controladores USB: %s" % ", ".join(sorted(USB - hay)))

    # 2. Su registro: discos en reposo hasta que el guion los pida, y la extensión HAL del controlador de interrupciones
    correr(wimlib, "extract", wim, 1, "/Windows/System32/config/SYSTEM", "--dest-dir=%s" % tmp, "--no-acls")
    reg = regf.Colmena((tmp / "SYSTEM").read_bytes())
    actual = "ControlSet%03d" % (reg.numero("Select", "Current") or 0)
    discos = actual + "\\Services\\partmgr\\Parameters"
    if reg.numero(discos, "SanPolicy") is None:
        raise ErrorWinpe("el registro de la WinPE no tiene la forma esperada")
    reg.poner(discos, "SanPolicy", regf.DWORD, regf.dword(3))
    hal = actual + "\\Control\\OSExtensionDatabase\\VEN_APPL&DEV_0008"
    reg.crear(hal)
    reg.poner(hal, "HALExtension", regf.SZ, regf.sz("HalExtAppleInterruptController.dll"))
    (tmp / "SYSTEM").write_bytes(reg.bytes())

    # 3. Tres herramientas que la WinPE no trae y el Windows de la misma ISO, sí
    s32 = lista(wimlib, install, indice, "/Windows/System32")
    extra = [x for x in s32 if x.lower() in ("/windows/system32/certutil.exe", "/windows/system32/findstr.exe")
             or re.fullmatch(r"/windows/system32/[a-z-]+/findstr\.exe\.mui", x.lower())]
    if len(extra) < 3:
        raise ErrorWinpe("la ISO no trae certutil o findstr")
    correr(wimlib, "extract", install, indice, *extra, "--dest-dir=%s" % (tmp / "extra"), "--preserve-dir-structure", "--no-acls")

    # 4. Los guiones, la extensión HAL y los certificados
    nt = tmp / "carga/NTASI/j773g"
    for d in ("unattend", "steps", "certs", "drivers"):
        (nt / d).mkdir(parents=True)
    cambios = {b"@IDIOMA@": idioma.encode(), b"@TECLADO@": b"080a:0000080a" if idioma == "es-MX" else idioma.encode()}

    def texto(origen, destino):
        datos = origen.read_bytes()
        for k, v in cambios.items():
            datos = datos.replace(k, v)
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_bytes(crlf(datos))
    for f in P.glob("*.cmd"):
        texto(f, nt / f.name)
    for f in (P / "steps").glob("*.cmd"):
        texto(f, nt / "steps" / f.name)
    texto(P / "unattend-oobe.xml", nt / "unattend/unattend-oobe.xml")
    texto(P / "winpeshl.ini", tmp / "winpeshl.ini")
    shutil.copyfile(P / "aurora-j773g-disks.exe", nt / "aurora-j773g-disks.exe")
    shutil.copytree(P / "aic-hal", nt / "drivers/aic-hal", copy_function=shutil.copyfile)
    huellas = ""
    for almacen, nombre, sha in CERTS:
        datos = (certs / nombre).read_bytes()
        if hashlib.sha256(datos).hexdigest() != sha:
            raise ErrorWinpe("el certificado %s no es el esperado" % nombre)
        (nt / "certs" / nombre).write_bytes(datos)
        huellas += "%s %s %s\n" % (almacen, hashlib.sha1(datos).hexdigest().upper(), nombre)
    (nt / "certs/THUMBPRINTS.txt").write_text(huellas)
    suma = hashlib.sha256()
    for f in sorted(x for x in nt.rglob("*") if x.is_file()):
        suma.update(f.relative_to(nt).as_posix().encode() + hashlib.sha256(f.read_bytes()).digest())
    build = "dualbootm4-%s-%s" % (version, suma.hexdigest()[:8])
    (nt / "BUILD.txt").write_bytes(crlf(("build=%s\nwindows=%s\n" % (build, idioma)).encode()))

    # 5. Todo dentro del WIM, y se vuelve a leer
    log("añado los guiones y la extensión HAL")
    pares = [(P / "aic-hal/HalExtAppleInterruptController.dll", "/Windows/System32/HalExtAppleInterruptController.dll"),
             (tmp / "SYSTEM", "/Windows/System32/config/SYSTEM"), (tmp / "winpeshl.ini", "/Windows/System32/winpeshl.ini")]
    pares += [(tmp / "extra" / x.lstrip("/"), x) for x in extra]
    pares += [(f, "/" + f.relative_to(tmp / "carga").as_posix()) for f in sorted((tmp / "carga").rglob("*")) if f.is_file()]
    ordenes = "".join("add '%s' '%s'\n" % (a, b) for a, b in pares[:3 + len(extra)]) + "add '%s' '/NTASI'\n" % (tmp / "carga/NTASI")
    correr(wimlib, "update", wim, 1, input=ordenes.encode())
    correr(wimlib, "optimize", wim, "--check")
    correr(wimlib, "verify", wim)
    correr(wimlib, "extract", wim, 1, "/NTASI", *[b for _, b in pares[:3 + len(extra)]], "--dest-dir=%s" % (tmp / "leido"),
           "--preserve-dir-structure", "--no-acls")
    for a, b in pares:
        if (tmp / "leido" / b.lstrip("/")).read_bytes() != a.read_bytes():
            raise ErrorWinpe("no se relee bien %s" % b)

    # 6. El menú de arranque de la WinPE, con firma de prueba
    bcd = regf.Colmena((iso / "efi/microsoft/boot/bcd").read_bytes())
    if "windows" not in (bcd.texto(CARGADOR + "\\22000002", "Element") or "").lower():
        raise ErrorWinpe("la ISO no tiene el arranque de la WinPE esperado")
    bcd.crear(CARGADOR + "\\16000049")
    bcd.poner(CARGADOR + "\\16000049", "Element", regf.BINARY, b"\1")
    bcd.poner(CARGADOR + "\\12000004", "Element", regf.SZ, regf.sz("Aurora J773g WinPE"))
    bcd.crear(CARGADOR + "\\12000030")
    bcd.poner(CARGADOR + "\\12000030", "Element", regf.SZ, regf.sz("J773GSTEPS=AUTO".ljust(128)))

    # 7. El árbol de la partición EFI
    ms = salida / "EFI/Microsoft/Boot"
    for d in (salida / "EFI/BOOT", ms, salida / "boot", salida / "sources", salida / "aurora/j773g"):
        d.mkdir(parents=True)
    for destino in (salida / "EFI/BOOT/BOOTAA64.EFI", ms / "bootmgfw.efi"):
        shutil.copyfile(iso / "efi/boot/bootaa64.efi", destino)
    for n in ("boot.stl", "winsipolicy.p7b", "cipolicies", "fonts", "resources"):
        o = iso / "efi/microsoft/boot" / n
        if o.is_dir():
            shutil.copytree(o, ms / n, copy_function=shutil.copyfile)
        elif o.is_file():
            shutil.copyfile(o, ms / n)
    (ms / "BCD").write_bytes(bcd.bytes())
    shutil.copyfile(iso / "boot/boot.sdi", salida / "boot/boot.sdi")
    wim.rename(salida / "sources/boot.wim")
    aura = PIEZAS / "aura"
    shutil.copyfile(aura / "aura-j773g-esp-stage2.bin", salida / "aurora/j773g/aura-j773g-esp-stage2.bin")
    for n in ("J773G-ESP.TAG", "j773g/winpe.cfg", "j773g/install.cfg.example"):
        texto(P / "esp/NTASI" / n, salida / "NTASI" / n)
    for r, _, fs in __import__("os").walk(salida):             # los permisos de la ISO son de solo lectura
        pathlib.Path(r).chmod(0o755)
        for f in fs:
            (pathlib.Path(r) / f).chmod(0o644)
    correr("/usr/bin/xattr", "-cr", salida)
    man = [sys.executable, "-IB", AQUI / "windows/j773g_esp_manifest.py"]
    correr(*man, "prepare-aura", salida, aura / "aura.cfg.example")
    correr(*man, "write", salida, build, "none", hashlib.sha256((aura / "aura-j773g-esp-stage2.bin").read_bytes()).hexdigest())
    correr(*man, "check", salida)
    shutil.rmtree(tmp)
    log("WinPE lista: " + build)
    return build
