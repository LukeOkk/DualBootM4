"""Deja lista una prueba de un solo arranque. Uso (sin sudo): armar.py basico|extendido|completo

Valida el Corsair como usuario, porque macOS no deja leer su EFI a root desde aquí, y pide la
contraseña en el diálogo de macOS solo para escribir en J773GESP. No reinicia ni cambia el disco
de arranque.
"""
import plistlib
import shlex
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import dbm as d

name = sys.argv[1]
profile = d.PROFILES[name]
cfg = d.readspec(profile)
devices, live = d.detect(True)
d.check(live == cfg, "El kit corresponde a otro equipo o SSD")
d.material(cfg, profile)
esp = devices["windows"]["DeviceIdentifier"]
mounted = bool(d.info(esp).get("MountPoint"))
if not mounted:
    subprocess.run([d.DU, "mount", "readOnly", esp], check=True)
try:
    d.verify_windows_esp(devices["windows"])
finally:
    if not mounted:
        subprocess.run([d.DU, "unmount", esp], check=True)

tool = "/usr/bin/python3 -I " + shlex.quote(str(d.BASE / "dbm.py"))
# Retira la prueba anterior con el perfil que la puso; cada uno se niega a tocar la de otro.
back = " || ".join(f"{tool} volver --perfil {n} 2>&1" for n in d.PROFILES)
command = f"( {back} ) && {tool} probar --perfil {name} --esp-validado 2>&1"
script = (
    "do shell script "
    + '"' + command.replace("\\", "\\\\").replace('"', '\\"') + '"'
    + ' with prompt "DualBootM4 prepara un arranque de prueba." with administrator privileges'
)
subprocess.run(["/usr/bin/osascript", "-e", script], check=True)
