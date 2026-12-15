#!/usr/bin/env python3
"""Vuelca el ADT completo del Mac (solo lectura) a un fichero. Uso (cwd=proxyclient): volcar_adt.py SALIDA.bin"""
import sys, hashlib
from aura.j773g_readonly import connect
from aura.proxy import AuraProxy
p, u = connect()
ba = u.ba
base = (ba.devtree - ba.virt_base + ba.phys_base) & 0xffffffffffffffff
data = u.iface.readmem(base, ba.devtree_size)
open(sys.argv[1], "wb").write(data)
print(f"ADT {len(data)} bytes de {base:#x} sha256 {hashlib.sha256(data).hexdigest()}")
