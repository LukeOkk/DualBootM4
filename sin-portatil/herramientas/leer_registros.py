"""Copia los registros de J773GESP montándola en solo lectura. Uso (root): leer_registros.py DESTINO"""
import os, pathlib, plistlib, shutil, subprocess, sys, tempfile, time
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import dbm as d
out = pathlib.Path(sys.argv[1])
i = plistlib.loads(subprocess.check_output(["/usr/sbin/diskutil", "info", "-plist", "J773GESP"]))
assert i["VolumeName"] == "J773GESP" and i["Internal"], "no es J773GESP"
mp = tempfile.mkdtemp(prefix="dbm-lee-")
subprocess.check_call(["/usr/sbin/diskutil", "mount", "readOnly", "nobrowse", "-mountPoint", mp, i["DeviceIdentifier"]], stdout=subprocess.DEVNULL)
try:
    root = pathlib.Path(mp)
    m = (root / d.MARK).read_bytes() if (root / d.MARK).is_file() else None
    print("marcador:", {d.ARMED: "pendiente", d.SPENT: "consumido", None: "ninguno"}.get(m, "ajeno"))
    print("stage2 original:", d.sha((root / d.ACTIVE).read_bytes()) == d.ORIGINAL)
    print("prueba = kit:", (root / d.TRIAL).is_file() and (root / d.TRIAL).read_bytes() == (d.BASIC.kit / d.TRIAL).read_bytes())
    for p in sorted(root.rglob("*")):
        r = str(p.relative_to(root))
        if p.is_file() and p.stat().st_size < 8 << 20 and ("log" in r.lower() or p.suffix in (".cfg", ".txt")):
            t = out / r.replace("/", "__"); shutil.copyfile(p, t); os.chown(t, 501, 20)
            if "1tr-logs" not in r: print(time.strftime("%d/%m %H:%M:%S", time.localtime(p.stat().st_mtime)), p.stat().st_size, r)
finally:
    subprocess.call(["/usr/sbin/diskutil", "unmount", i["DeviceIdentifier"]], stdout=subprocess.DEVNULL); os.rmdir(mp)
