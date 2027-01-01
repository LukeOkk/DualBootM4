"""Fija el hash de la Aura recién compilada en dbm.py, genera el kit y lo prueba sin tocar discos.

Uso: kit.py basico|extendido|completo. No exige macOS como arranque por defecto: eso lo comprueba el armado.
"""
import re
import sys
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import dbm as d

name = sys.argv[1]
known = d.readspec(d.EXTENDED)
if name == "completo":
    image = (d.COMPLETE.folder / "aura/build/aura.bin").read_bytes()
    path = d.BASE / "dbm.py"
    text, n = re.subn(
        r'(COMPLETE = Profile\(.*?EXTENDED\.mu_sha,\n    )"[^\n]*(,\n)',
        lambda m: f'{m[1]}"{d.sha(image)}"{m[2]}', path.read_text(), count=1, flags=re.S)
    assert n == 1
    path.write_text(text)
    d.COMPLETE = d.PROFILES["completo"] = d.COMPLETE._replace(aura_sha=d.sha(image))
with patch.object(d, "detect", lambda full: ({}, known)):
    if name == "completo":
        d.prepare(d.COMPLETE)
    import prueba_efi
    sys.argv = ["prueba_efi.py", name]
    prueba_efi.main()
