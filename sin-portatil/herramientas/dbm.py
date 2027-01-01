#!/usr/bin/python3
"""DualBootM4 · Aura J773g. No modifica política, particiones ni disco predeterminado."""

import argparse
import contextlib
import hashlib
import json
import lzma
import os
import plistlib
import shutil
import struct
import subprocess
import sys
import tempfile
import uuid
from pathlib import Path
from typing import NamedTuple

BASE = Path(__file__).resolve().parent
DU = "/usr/sbin/diskutil"
ACTIVE = "aurora/j773g/stage2.bin"
TRIAL = "aurora/j773g/dbmtest.bin"
SAVE = "aurora/j773g/dbmorig.bin"
MU = "aurora/j773g/dbmmu.fd"
CFG = "EFI/Aurora/winboot.cfg"
MARK = "aura-try"
# Aura rellena este fichero al acabar la sesión, pero solo si sigue armado: así deja el registro
# completo también cuando Windows arranca bien. Es el del intento 1 porque Mu no lleva la cuenta.
RECORD = "EFI/Aurora/logs/attempt-0001-pre.log"
RECORD_OLD = "EFI/Aurora/logs/attempt-0001-pre.anterior.log"
RECORD_ARMED = b"AURA-END-RECORD armed attempt=0001\n".ljust(2 << 20, b"\n")
ARMED = ("armed\n" + TRIAL + "\n").encode()
SPENT = ARMED.replace(b"armed", b"spent", 1)
ORIGINAL = "9e04948e2cf2e1fad5c9943564a3d00d4e0b9b24c77799cf7c83de6f104ad0d8"
FW = "47388d2de6c8b1d4c5470a3ea3391e3ec1496236fa0e120a0070d23f3f75439e"
AURA = "6b84668a9bdc1406b6b9a5a368af8414b5b6fb78545f48472196bf8774ed2154"
# Pruebas de kits anteriores: solo se aceptan para retirarlas. Las dos primeras no llevan el arreglo de
# PatchGuard; las dos últimas no despiertan los puertos USB-C (fallo «ace3 rc=-12» del 31 de diciembre).
OLD_TRIALS = {
    "1370b1af8004d20c4fec11630929728a1c47d0221696be7e5a8b403b55947b3b",
    "56e21cb9dbff7541e41c48d89a9a4e00ad33522aabc1f405c3fbf94698a5a6fe",
    "e07a1ed4be781b57509ef9e10cb25e64cea1ea363c90f1de4a1c8d5c8c1f7430",
    "ca13b7bec5f3080a7b2625a33a58e56c92eed56332012db52a26a8886029d12b",
}


class Profile(NamedTuple):
    folder: Path
    firmware: str
    mu_sha: str
    aura_sha: str
    video: str
    reference: Path
    audio: bool
    # Lo que encendía y anunciaba el portátil: gráfica, red, radio y el USB 2 del puerto 1.
    full: bool = False

    @property
    def kit(self):
        return self.folder / "Kit"


BASIC = Profile(
    BASE,
    "m7b",
    FW,
    AURA,
    "1920x1080@60",
    BASE.parent / "publicado/scripts/usb4/perfil-m7c.json",
    False,
)
EXTENDED = Profile(
    BASE / "extendido",
    "hdmi-adopt",
    "8626a716848c88461bf4a2532604822a7829432430a679151be5477631a1998f",
    "af89921be6c1041d2bb7e7adfdb1b1940386e40c64e7e40c2316178d02f5ce41",
    "2560x1440@120",
    BASE / "extendido/perfil-adopt.json",
    True,
)
COMPLETE = Profile(
    BASE / "completo",
    EXTENDED.firmware,
    EXTENDED.mu_sha,
    "37edfe3b180d78bbcebf41d62f48a74c498efd30ad28aa52ef919c2b05599dcd",
    EXTENDED.video,
    EXTENDED.reference,
    True,
    True,
)
PROFILES = {"basico": BASIC, "extendido": EXTENDED, "completo": COMPLETE}


class Stop(RuntimeError):
    pass


def check(ok, msg):
    if not ok:
        raise Stop(msg)


def sha(b):
    return hashlib.sha256(b).hexdigest()


def readspec(profile=BASIC):
    return json.loads((profile.kit / "equipo.json").read_text())


def out(*args):
    return subprocess.check_output(args)


def info(x):
    return plistlib.loads(out(DU, "info", "-plist", x))


def guid(s):
    u = uuid.UUID(s)
    check(u.int and str(u) == s.lower(), "GUID inválido")
    return str(u)


def detect(full):
    check(
        out("/usr/sbin/sysctl", "-n", "hw.model").strip() == b"Mac16,10",
        "Solo Mac mini M4 (Mac16,10)",
    )
    disks = plistlib.loads(out(DU, "list", "-plist", "physical"))
    parts = [
        p for disk in disks["AllDisksAndPartitions"] for p in disk.get("Partitions", [])
    ]

    def find(name, kind, internal):
        matches = [
            p for p in parts if p.get("VolumeName") == name and p["Content"] == kind
        ]
        check(len(matches) == 1, "Partición ausente o ambigua: " + name)
        p = matches[0]
        i = info(p["DeviceIdentifier"])
        check(
            i["Internal"] == internal
            and i["DiskUUID"] == p["DiskUUID"]
            and i["VolumeName"] == name
            and i["Content"] == kind,
            "Cambió la identidad de " + name,
        )
        return i

    internal = find("J773GESP", "EFI", True)
    cfg = {"internal": guid(internal["DiskUUID"])}
    devices = {"internal": internal}
    if full:
        check(
            out("/usr/sbin/sysctl", "-n", "hw.memsize").strip() == b"17179869184",
            "Este perfil requiere 16 GiB",
        )
        start = out("/usr/sbin/bless", "--getBoot").decode().strip()
        group = info("/").get("APFSVolumeGroupID")
        check(
            group and info(start).get("APFSVolumeGroupID") == group,
            "Elegí macOS como arranque predeterminado antes de la prueba",
        )
        ext = find("J773GWINESP", "EFI", False)
        win = find("Windows", "Microsoft Basic Data", False)
        check(
            win["ParentWholeDisk"] == ext["ParentWholeDisk"]
            and ext["BusProtocol"] == "PCI-Express"
            and info(ext["ParentWholeDisk"])["MediaName"] == "Corsair MP600 PRO LPX",
            "No se encontró el Corsair por Thunderbolt/USB4",
        )
        cfg.update(windows=guid(ext["DiskUUID"]), ntfs=guid(win["DiskUUID"]))
        devices["windows"] = ext
        stub = Path("/Volumes/AuraJ773G/aura-j773g")
        meta = json.loads((stub / "stage1.json").read_text())
        first = (stub / "stage1-j773g-filled.bin").read_bytes()
        check(
            meta["stage2_path"] == ACTIVE
            and guid(meta["esp_partuuid"]) == cfg["internal"]
            and sha(first) == meta["files"]["stage1-j773g-filled.bin"]["sha256"]
            and b"aura-try: marker spent" in first
            and b"chainload: trial boot" in first
            and cfg["internal"].encode() in first
            and ACTIVE.encode() in first,
            "El Stage 1 no coincide o no admite la prueba de arranque único",
        )
        cfg["stage1"] = sha(first)
    return devices, cfg


def compose(cfg, image, firmware, profile=BASIC):
    check(
        len({guid(cfg[key]) for key in ("internal", "windows", "ntfs")}) == 3,
        "Se confundieron los GUID de las particiones",
    )
    check(
        sha(firmware) == profile.mu_sha and len(firmware) == 30965760,
        f"Mu {profile.firmware} no coincide",
    )
    check(
        sha(image) == profile.aura_sha
        and image[0x808:0x810] == b"AURALOAD"
        and struct.unpack_from("<IIQ", image, 0x810) == (1, 7, len(image)),
        "Aura no coincide con la compilación verificada",
    )
    extra = "audio=j773g-v1\n" if profile.audio else ""
    typec = "usb2"
    if profile.full:
        typec = "usb2:drd0,drd3"
        extra += "cpufreq=fixed\ngpu=j773g-v1\npcie=j773g-v1\nwireless=j773g-v1\n"
    variables = (
        f"display={profile.video}\nusb4=rear1\ntypec={typec}\nsystem_off=restart\n{extra}"
        f"winmu={cfg['internal']};{MU}\n"
    ).encode("ascii")
    boot = (
        f"windows-esp={cfg['windows']}\nwindows-esp-wait-ms=30000\ninternal-ssd=hidden\n"
        "usb-rear=typec\nhub-flash-oe=high\nhub-wait-ms=5000\nusb3-front=report\n"
    ).encode("ascii")
    if profile.audio:
        boot += b"display-device=on\n"
    return {MU: firmware, CFG: boot, TRIAL: image + variables}


def material(cfg, profile=BASIC):
    kit = profile.kit
    trial = (kit / TRIAL).read_bytes()
    check(len(trial) > 0x820, "Stage 2 truncado")
    files = compose(
        cfg,
        trial[: struct.unpack_from("<Q", trial, 0x818)[0]],
        (kit / MU).read_bytes(),
        profile,
    )
    check(
        all((kit / n).read_bytes() == b for n, b in files.items())
        and (kit / MARK).read_bytes() == ARMED,
        "El kit fue alterado",
    )
    return files


def prepare(profile=BASIC):
    _, cfg = detect(True)
    image = (profile.folder / "aura/build/aura.bin").read_bytes()
    mu_file = (
        BASE.parent / f"publicado/binarios/MACMINI2024_EFI-{profile.firmware}.fd.xz"
    )
    mu = lzma.decompress(mu_file.read_bytes())
    files = compose(cfg, image, mu, profile)
    ref = json.loads(profile.reference.read_text())
    check(
        ref["mu"]["sha256"] == profile.mu_sha
        and (not profile.audio or ref.get("audio") == "j773g-v1")
        and (
            not profile.full
            or ref.get("typec") == "usb2:drd0,drd3"
            and all(ref.get(k) == "j773g-v1" for k in ("gpu", "pcie", "wireless"))
        )
        and files[CFG].decode().splitlines()
        == [s.replace("<UUID-ESP-CORSAIR>", cfg["windows"]) for s in ref["winboot"]],
        "El perfil de referencia difiere",
    )
    files[MARK] = ARMED
    files["equipo.json"] = (json.dumps(cfg, indent=2) + "\n").encode()
    files["SHA256SUMS"] = "".join(f"{sha(b)}  {n}\n" for n, b in files.items()).encode()
    for n, b in files.items():
        f = profile.kit / n
        f.parent.mkdir(parents=True, exist_ok=True)
        replace(f, b)
    material(readspec(profile), profile)
    print("Kit local generado y verificado.")


def replace(path, data):
    # Write to a sibling and verify the bytes before a single same-volume rename.
    fd, name = tempfile.mkstemp(prefix="dbmtmp", dir=path.parent)
    tmp = Path(name)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        check(tmp.read_bytes() == data, "No se pudo verificar " + path.name)
        os.replace(tmp, path)
        check(path.read_bytes() == data, "Falló la relectura de " + path.name)
    finally:
        if tmp.exists():
            tmp.unlink()


def check_original(root):
    old = (root / ACTIVE).read_bytes()
    check(
        sha(old) == ORIGINAL,
        "El Stage 2 actual no es el proxy conocido. Se conserva intacto.",
    )
    return old


def preflight(root, files):
    original = check_original(root)
    check(
        (root / CFG).parent.is_dir()
        and not (root / "aura-proxy").exists()
        and not (root / "EFI/Aurora/aura.cfg").exists(),
        "Conflicto de perfil o archivos previos en la EFI",
    )
    check(
        not (root / MARK).exists() or (root / MARK).read_bytes() == SPENT,
        "Hay otra prueba o un marcador pendiente",
    )
    for name, data in {SAVE: original, **files}.items():
        f = root / name
        check(
            not f.exists() or f.read_bytes() == data, "Archivo previo distinto: " + name
        )
    check(
        shutil.disk_usage(root).free > 96 * 1024 * 1024, "Falta espacio libre en la EFI"
    )
    return original


def arm(root, files):
    original = preflight(root, files)
    # A preexisting identical configuration must be preserved on rollback.
    check(
        not (root / CFG).exists() or (root / SAVE).exists(),
        "Ya existe una configuración sin respaldo de esta prueba",
    )
    for n, data in {SAVE: original, **files}.items():
        if not (root / n).exists():
            replace(root / n, data)
    os.sync()
    check_original(root)
    check(
        all((root / n).read_bytes() == b for n, b in {SAVE: original, **files}.items()),
        "Fallo de relectura previa",
    )
    arm_record(root)
    replace(root / MARK, ARMED)
    os.sync()


def arm_record(root):
    record = root / RECORD
    if record.is_file() and record.read_bytes() == RECORD_ARMED:
        return
    record.parent.mkdir(exist_ok=True)
    if record.exists():
        os.replace(record, root / RECORD_OLD)
    replace(record, RECORD_ARMED)


def keep(root, files):
    check_original(root)
    check(
        (root / MARK).is_file() and (root / MARK).read_bytes() == SPENT,
        "Primero completá la prueba de un solo arranque",
    )
    check(
        sha((root / SAVE).read_bytes()) == ORIGINAL,
        "Falta el respaldo verificado del proxy",
    )
    preflight(root, files)
    check(
        all((root / n).read_bytes() == v for n, v in files.items()),
        "El contenido de la prueba cambió",
    )
    replace(root / ACTIVE, files[TRIAL])
    os.sync()


def restore(root, files):
    active = (root / ACTIVE).read_bytes()
    check(
        sha(active) == ORIGINAL or active == files[TRIAL] or sha(active) in OLD_TRIALS,
        "Stage 2 ajeno, se conserva intacto",
    )
    saved = root / SAVE
    marker = root / MARK
    if marker.exists():
        check(
            marker.read_bytes() in (ARMED, SPENT),
            "Marcador de otra prueba, se conserva",
        )
    if not saved.exists():
        check(sha(active) == ORIGINAL and not marker.exists(), "Falta el respaldo")
        return
    original = saved.read_bytes()
    check(sha(original) == ORIGINAL, "Respaldo alterado")
    if active == original and (root / TRIAL).is_file():
        check(
            (root / TRIAL).read_bytes() == files[TRIAL]
            or sha((root / TRIAL).read_bytes()) in OLD_TRIALS,
            "La prueba corresponde a otra imagen. Revisá el perfil antes de restaurar.",
        )
    if marker.exists():
        marker.unlink()
    if active != original:
        replace(root / ACTIVE, original)
    os.sync()
    check_original(root)
    old = root / TRIAL
    if old.is_file() and sha(old.read_bytes()) in OLD_TRIALS:
        old.unlink()
    for n, data in files.items():
        if (root / n).exists() and (root / n).read_bytes() == data:
            (root / n).unlink()
    os.sync()


@contextlib.contextmanager
def mounted(part, readonly):
    name = part["DeviceIdentifier"]

    def same():
        now = info(name)
        check(
            all(
                part[k] == now[k]
                for k in (
                    "DiskUUID",
                    "ParentWholeDisk",
                    "VolumeName",
                    "Content",
                    "Internal",
                )
            ),
            "Identidad de partición distinta al montar",
        )
        return now

    check(
        not same().get("MountPoint"),
        "La EFI ya está montada. Desmontala antes de continuar.",
    )
    check(
        readonly or (part["Internal"] and part["VolumeName"] == "J773GESP"),
        "Destino de escritura incorrecto",
    )
    m = tempfile.mkdtemp(prefix="dbm-efi-", dir="/private/tmp")
    try:
        args = [DU, "mount"]
        if readonly:
            args += ["readOnly"]
        subprocess.run(args + ["nobrowse", "-mountPoint", m, name], check=True)
        try:
            now = same()
            check(
                now.get("MountPoint") == m
                and bool(now.get("WritableVolume")) != readonly,
                "Modo de montaje inesperado",
            )
            yield Path(m)
        finally:
            subprocess.run([DU, "unmount", name], check=True)
    finally:
        # Only remove the empty mount point. Never walk the contents.
        if Path(m).exists() and not os.path.ismount(m):
            Path(m).rmdir()


def loader(path):
    with path.open("rb") as f:
        check(f.read(2) == b"MZ", "El cargador EFI no es un PE válido")
        f.seek(0x3C)
        f.seek(struct.unpack("<I", f.read(4))[0])
        check(
            f.read(6) == b"PE\0\0\x64\xaa",
            "Se esperaba el cargador EFI ARM64 de Windows",
        )


def verify_windows_esp(part):
    current = info(part["DeviceIdentifier"])
    check(
        all(
            part[k] == current[k]
            for k in ("DiskUUID", "ParentWholeDisk", "VolumeName", "Content", "Internal")
        ),
        "Cambió la identidad de la EFI externa",
    )
    mountpoint = current.get("MountPoint")
    if mountpoint:
        check(
            current["Internal"] is False
            and current["VolumeName"] == "J773GWINESP"
            and not current.get("WritableVolume", True),
            "La EFI externa ya está montada con una identidad o permisos inesperados",
        )
        root = Path(mountpoint)
        wd = root / "EFI/Microsoft/Boot"
        loader(wd / "bootmgfw.efi")
        check((wd / "BCD").stat().st_size > 0, "Falta el BCD del SSD externo")
        return
    with mounted(part, True) as root:
        wd = root / "EFI/Microsoft/Boot"
        loader(wd / "bootmgfw.efi")
        check((wd / "BCD").stat().st_size > 0, "Falta el BCD del SSD externo")


def run():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "mode",
        choices=["preparar", "comprobar", "inspeccionar", "probar", "fijar", "volver"],
    )
    parser.add_argument("--perfil", choices=PROFILES, default="basico")
    parser.add_argument("--esp-validado", action="store_true")
    a = parser.parse_args()
    profile = PROFILES[a.perfil]
    if profile is EXTENDED:
        print(
            "Perfil experimental de pantalla y audio interno. Sin aceleración, audio HDMI ni red PCIe."
        )
    if profile.full:
        print("Perfil experimental completo: pantalla, audio, gráfica, red y puerto 1.")
    if a.mode == "preparar":
        prepare(profile)
        return
    cfg = readspec(profile)
    files = material(cfg, profile)
    devices, live = detect(a.mode != "volver")
    check(
        all(cfg.get(k) == v for k, v in live.items()),
        "El kit corresponde a otro equipo o SSD",
    )
    if a.mode == "comprobar":
        print(
            "Modelo, memoria, Stage 1 de Aura, discos, arranque por defecto y kit verificados. EFI sin montar."
        )
        return
    check(
        os.geteuid() == 0, "Se necesita autorización local de macOS para montar la EFI."
    )
    if a.mode != "volver":
        if a.esp_validado:
            check(os.geteuid() == 0, "--esp-validado solo se acepta en el paso autorizado local.")
        else:
            verify_windows_esp(devices["windows"])
    target = devices["internal"]
    with mounted(target, True) as root:
        active = (root / ACTIVE).read_bytes()
        if a.mode == "inspeccionar":
            print(
                "Stage 2:",
                "proxy original"
                if sha(active) == ORIGINAL
                else "autónomo"
                if active == files[TRIAL]
                else "desconocido",
            )
            mark = (root / MARK).read_bytes() if (root / MARK).is_file() else None
            print(
                "Prueba:",
                {None: "ninguna", ARMED: "pendiente", SPENT: "consumida"}.get(
                    mark, "otra"
                ),
            )
            return
        if a.mode != "volver":
            preflight(root, files)
        if a.mode == "fijar":
            check(
                (root / MARK).is_file() and (root / MARK).read_bytes() == SPENT,
                "No hay prueba consumida",
            )
            check(
                input(
                    "Solo si Windows llegó al escritorio SIN el portátil y se apagó bien, escribí FIJAR: "
                )
                == "FIJAR",
                "Cancelado",
            )
    with mounted(target, False) as root:
        {"probar": arm, "volver": restore, "fijar": keep}[a.mode](root, files)
    with mounted(target, True) as root:
        if a.mode == "fijar":
            check(
                (root / ACTIVE).read_bytes() == files[TRIAL],
                "Fallo en la relectura de Stage 2",
            )
        else:
            check_original(root)
        if a.mode == "volver":
            check(not (root / MARK).exists(), "No se pudo retirar el marcador")
            print("Proxy original verificado. El respaldo se conserva.")
        else:
            check(
                sha((root / SAVE).read_bytes()) == ORIGINAL
                and all((root / n).read_bytes() == data for n, data in files.items()),
                "Error de lectura tras el remontaje",
            )
            if a.mode == "probar":
                check((root / MARK).read_bytes() == ARMED, "No se armó la prueba")
                print(
                    "Prueba preparada para una sola selección de AuraJ773G. El proxy sigue en su sitio."
                )
            else:
                print(
                    f"Stage 2 autónomo verificado. Para restaurar el proxy usá dbm.py volver --perfil {a.perfil}."
                )
    print("No se modificó el disco de inicio predeterminado. No se reinició el Mac.")


if __name__ == "__main__":
    try:
        run()
    except (
        Stop,
        OSError,
        ValueError,
        KeyError,
        struct.error,
        subprocess.CalledProcessError,
        EOFError,
    ) as e:
        print("Proceso detenido:", e, file=sys.stderr)
        sys.exit(1)
