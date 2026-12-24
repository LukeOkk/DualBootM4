# SPDX-License-Identifier: MIT
"""Editor mínimo de colmenas del registro de Windows (formato regf), solo con la biblioteca estándar.

Lo justo para preparar la WinPE de la ISO: leer un valor, cambiarlo y crear una clave con valores. Las celdas nuevas van en un
bloque hbin añadido al final; no se mueve ni se borra nada de lo que ya había. Solo colmenas limpias (las dos secuencias de la
cabecera iguales). Al guardar se vuelve a leer todo y se comprueba.
"""
import struct

SZ, BINARY, DWORD = 1, 3, 4
NADA = 0xFFFFFFFF


class ErrorRegf(Exception):
    pass


class Colmena:
    def __init__(self, datos):
        self.d = bytearray(datos)
        if self.d[:4] != b"regf" or len(self.d) < 0x2000:
            raise ErrorRegf("no es una colmena del registro")
        if self._u32(4) != self._u32(8):
            raise ErrorRegf("la colmena tiene cambios a medias")
        if self._suma() != self._u32(0x1FC):
            raise ErrorRegf("la suma de la cabecera no cuadra")
        self.raiz, self.fin = self._u32(0x24), 0x1000 + self._u32(0x28)
        if self.fin > len(self.d) or self.d[0x1000:0x1004] != b"hbin":
            raise ErrorRegf("el tamaño de la colmena no cuadra")
        self.libre = self.tope = None                       # celdas nuevas (posición en el archivo)

    def _u16(self, p): return struct.unpack_from("<H", self.d, p)[0]
    def _u32(self, p): return struct.unpack_from("<I", self.d, p)[0]
    def _p32(self, p, v): struct.pack_into("<I", self.d, p, v)

    def _suma(self):
        x = 0
        for (v,) in struct.iter_unpack("<I", bytes(self.d[:0x1FC])):
            x ^= v
        return {0: 1, NADA: NADA - 1}.get(x, x)

    def celda(self, off, firma=None):
        """Posición de los datos y tamaño útil de una celda en uso."""
        p = 0x1000 + off
        if off == NADA or off % 8 or p + 4 > len(self.d):
            raise ErrorRegf("referencia fuera de la colmena")
        n = -struct.unpack_from("<i", self.d, p)[0]
        if n < 8 or p + n > len(self.d):
            raise ErrorRegf("celda libre o rota")
        if firma and self.d[p + 4:p + 6] != firma:
            raise ErrorRegf("esperaba una celda %s" % firma.decode())
        return p + 4, n - 4

    def nueva(self, contenido):
        n = (len(contenido) + 4 + 7) & ~7
        if self.libre is None or self.libre + n > self.tope:
            if self.libre is not None and self.tope - self.libre >= 8:
                struct.pack_into("<i", self.d, self.libre, self.tope - self.libre)
            bloque = max(0x1000, (n + 0x20 + 0xFFF) & ~0xFFF)
            del self.d[self.fin:]
            self.d += b"hbin" + struct.pack("<II", self.fin - 0x1000, bloque) + bytes(bloque - 12)
            self.libre, self.tope = self.fin + 0x20, self.fin + bloque
            self.fin += bloque
        p, self.libre = self.libre, self.libre + n
        struct.pack_into("<i", self.d, p, -n)
        self.d[p + 4:p + 4 + len(contenido)] = contenido
        if self.tope - self.libre >= 8:                     # el resto del bloque queda como celda libre
            struct.pack_into("<i", self.d, self.libre, self.tope - self.libre)
        return p - 0x1000

    # --- claves
    def nombre(self, nk):
        p, _ = self.celda(nk, b"nk")
        n = bytes(self.d[p + 0x4C:p + 0x4C + self._u16(p + 0x48)])
        return n.decode("latin-1") if self._u16(p + 2) & 0x20 else n.decode("utf-16-le")

    def _hijas_de(self, lista):
        p, _ = self.celda(lista)
        firma, n = bytes(self.d[p:p + 2]), self._u16(p + 2)
        if firma in (b"lf", b"lh"):
            return [self._u32(p + 4 + 8 * i) for i in range(n)]
        if firma == b"li":
            return [self._u32(p + 4 + 4 * i) for i in range(n)]
        if firma == b"ri":
            return [h for i in range(n) for h in self._hijas_de(self._u32(p + 4 + 4 * i))]
        raise ErrorRegf("lista de claves desconocida")

    def hijas(self, nk):
        p, _ = self.celda(nk, b"nk")
        r = self._hijas_de(self._u32(p + 0x1C)) if self._u32(p + 0x14) else []
        if len(r) != self._u32(p + 0x14):
            raise ErrorRegf("la lista de claves no cuadra")
        return r

    def buscar(self, ruta):
        nk = self.raiz
        for parte in filter(None, ruta.split("\\")):
            nk = next((h for h in self.hijas(nk) if self.nombre(h).upper() == parte.upper()), None)
            if nk is None:
                return None
        return nk

    def abrir(self, ruta):
        nk = self.buscar(ruta)
        if nk is None:
            raise ErrorRegf("no existe la clave " + ruta)
        return nk

    def crear(self, ruta):
        """Crea la última clave de la ruta (la madre tiene que existir y la clave, no)."""
        madre, _, nombre = ruta.strip("\\").rpartition("\\")
        m = self.abrir(madre)
        if self.buscar(ruta) is not None:
            raise ErrorRegf("ya existe la clave " + ruta)
        hijas, nb = self.hijas(m), nombre.encode("latin-1")
        p, _ = self.celda(m, b"nk")
        sk = self._u32(p + 0x2C)                            # hereda la seguridad de la madre
        s, _ = self.celda(sk, b"sk")
        self._p32(s + 0x0C, self._u32(s + 0x0C) + 1)
        nk = bytearray(0x4C) + nb
        struct.pack_into("<2sHQII", nk, 0, b"nk", 0x20, struct.unpack_from("<Q", self.d, p + 4)[0], 0, m)
        struct.pack_into("<IIII", nk, 0x14, 0, 0, NADA, NADA)
        struct.pack_into("<IIII", nk, 0x24, 0, NADA, sk, NADA)
        struct.pack_into("<H", nk, 0x48, len(nb))
        nueva = self.nueva(bytes(nk))
        orden = sorted(hijas + [nueva], key=lambda h: self.nombre(h).upper())
        lista = b"lh" + struct.pack("<H", len(orden))
        for h in orden:
            x = 0
            for c in self.nombre(h).upper():
                x = (x * 37 + ord(c)) & NADA
            lista += struct.pack("<II", h, x)
        off = self.nueva(lista)
        p, _ = self.celda(m, b"nk")
        self._p32(p + 0x14, len(orden))
        self._p32(p + 0x1C, off)
        self._p32(p + 0x34, max(self._u32(p + 0x34), 2 * len(nombre)))
        return nueva

    # --- valores
    def _valores(self, nk):
        p, _ = self.celda(nk, b"nk")
        n = self._u32(p + 0x24)
        if not n:
            return []
        l, _ = self.celda(self._u32(p + 0x28))
        return [self._u32(l + 4 * i) for i in range(n)]

    def _nombre_valor(self, vk):
        p, _ = self.celda(vk, b"vk")
        n = bytes(self.d[p + 0x14:p + 0x14 + self._u16(p + 2)])
        return n.decode("latin-1") if self._u16(p + 0x10) & 1 else n.decode("utf-16-le")

    def leer(self, ruta, valor):
        """(tipo, bytes) de un valor, o None si no está."""
        nk = self.buscar(ruta)
        for vk in self._valores(nk) if nk is not None else []:
            if self._nombre_valor(vk).upper() == valor.upper():
                p, _ = self.celda(vk, b"vk")
                n, tipo = self._u32(p + 4), self._u32(p + 0x0C)
                if n & 0x80000000:
                    return tipo, bytes(self.d[p + 8:p + 8 + (n & 0x7FFFFFFF)])
                if n > 16344:
                    raise ErrorRegf("valor demasiado grande")
                q, util = self.celda(self._u32(p + 8))
                if n > util:
                    raise ErrorRegf("los datos del valor no cuadran")
                return tipo, bytes(self.d[q:q + n])
        return None

    def poner(self, ruta, valor, tipo, datos):
        if len(datos) > 16344:
            raise ErrorRegf("valor demasiado grande")
        nk = self.abrir(ruta)
        if len(datos) <= 4:
            n, donde = len(datos) | 0x80000000, struct.unpack("<I", datos.ljust(4, b"\0"))[0]
        else:
            n, donde = len(datos), self.nueva(datos)
        for vk in self._valores(nk):
            if self._nombre_valor(vk).upper() == valor.upper():
                p, _ = self.celda(vk, b"vk")
                struct.pack_into("<III", self.d, p + 4, n, donde, tipo)
                break
        else:
            nb = valor.encode("latin-1")
            vk = self.nueva(struct.pack("<2sHIIIHH", b"vk", len(nb), n, donde, tipo, 1 if nb else 0, 0) + nb)
            todos = self._valores(nk) + [vk]
            lista = self.nueva(struct.pack("<%dI" % len(todos), *todos))
            p, _ = self.celda(nk, b"nk")
            self._p32(p + 0x24, len(todos))
            self._p32(p + 0x28, lista)
            self._p32(p + 0x3C, max(self._u32(p + 0x3C), 2 * len(valor)))
        p, _ = self.celda(nk, b"nk")
        self._p32(p + 0x40, max(self._u32(p + 0x40), len(datos)))
        if self.leer(ruta, valor) != (tipo, bytes(datos)):
            raise ErrorRegf("no se relee %s\\%s" % (ruta, valor))

    def texto(self, ruta, valor):
        v = self.leer(ruta, valor)
        return None if v is None else v[1].decode("utf-16-le").rstrip("\0")

    def numero(self, ruta, valor):
        v = self.leer(ruta, valor)
        return None if v is None or v[0] != DWORD else struct.unpack("<I", v[1])[0]

    def recorrer(self, nk=None, ruta=""):
        """{(ruta, valor): (tipo, bytes)} de toda la colmena, para comparar."""
        nk = self.raiz if nk is None else nk
        r = {(ruta, None): None}
        for vk in self._valores(nk):
            n = self._nombre_valor(vk)
            try:
                r[(ruta, n)] = self.leer(ruta, n)
            except ErrorRegf:
                r[(ruta, n)] = "grande"
        for h in self.hijas(nk):
            r.update(self.recorrer(h, ruta + "\\" + self.nombre(h)))
        return r

    def bytes(self):
        self._p32(0x28, self.fin - 0x1000)
        self._p32(0x1FC, self._suma())
        Colmena(self.d)
        return bytes(self.d)


def sz(texto):
    return texto.encode("utf-16-le") + b"\0\0"


def dword(n):
    return struct.pack("<I", n)
