"""Prueba de integración con el controlador FAT de macOS en una imagen desechable."""

import dbm as d
import plistlib
import subprocess
import sys
import tempfile
from pathlib import Path

with tempfile.TemporaryDirectory() as folder:
    tmp = Path(folder)
    image = tmp / "prueba.dmg"
    subprocess.run(
        [
            "/usr/bin/hdiutil",
            "create",
            "-size",
            "512m",
            "-fs",
            "MS-DOS FAT32",
            "-layout",
            "GPTSPUD",
            "-volname",
            "DBMTEST",
            str(image),
        ],
        check=True,
    )
    data = plistlib.loads(
        d.out("/usr/bin/hdiutil", "attach", "-nomount", "-plist", str(image))
    )
    disks = [e["dev-entry"] for e in data["system-entities"] if "dev-entry" in e]
    try:
        part = next(
            d.info(n) for n in disks if d.info(n).get("VolumeName") == "DBMTEST"
        )
        assert not part["Internal"] and part["BusProtocol"] == "Disk Image"
        dev = part["DeviceIdentifier"]
        print("Imagen temporal FAT32", dev)
        profile = d.PROFILES[sys.argv[1]] if len(sys.argv) > 1 else d.BASIC
        files = d.material(d.readspec(profile), profile)
        old = (
            d.BASE.parent / "esp/aurora/j773g/aura-j773g-esp-stage2.bin"
        ).read_bytes()

        def operate(fn):
            mp = tmp / "mnt"
            mp.mkdir(exist_ok=True)
            subprocess.run(
                [d.DU, "mount", "nobrowse", "-mountPoint", str(mp), dev], check=True
            )
            try:
                now = d.info(dev)
                assert (
                    now["WritableVolume"]
                    and Path(now["MountPoint"]).samefile(mp)
                    and now["DiskUUID"] == part["DiskUUID"]
                )
                fn(mp)
            finally:
                subprocess.run([d.DU, "unmount", dev], check=True)

        def start(root):
            (root / d.ACTIVE).parent.mkdir(parents=True)
            (root / d.CFG).parent.mkdir(parents=True)
            (root / d.ACTIVE).write_bytes(old)
            d.arm(root, files)

        operate(start)
        with d.mounted(part, True) as root:
            d.check_original(root)
            assert (root / d.MARK).read_bytes() == d.ARMED
            assert all((root / name).read_bytes() == b for name, b in files.items())

        def keep(root):
            (root / d.MARK).write_bytes(d.SPENT)
            d.keep(root, files)

        operate(keep)
        with d.mounted(part, True) as root:
            assert (root / d.ACTIVE).read_bytes() == files[d.TRIAL]
        operate(lambda root: d.restore(root, files))
        with d.mounted(part, True) as root:
            d.check_original(root)
            assert not (root / d.MARK).exists()
        print("macOS FAT32 verificado tras cada desmontaje y remontaje.")
    finally:
        subprocess.run(
            [d.DU, "eject", next(n for n in disks if d.info(n)["WholeDisk"])],
            check=True,
        )
