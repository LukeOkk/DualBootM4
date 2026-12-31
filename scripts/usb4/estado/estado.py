#!/usr/bin/env python3
"""Dice por la red local si la gráfica del Mac tiene corriente en este arranque.

Windows necesita saberlo antes de encender el driver de GPU, y solo lo sabe el portátil que arranca el Mac.
Solo lee, y solo contesta a equipos de la red local:

    GET /gpu/encendida.txt   ->   encendida HH:MM:SS SESIÓN SEGUNDOS      o      apagada SESIÓN

SEGUNDOS es cuánto lleva encendida, contado aquí: así da igual qué hora o qué zona horaria tenga Windows.
También contesta por mDNS al nombre dualbootm4.local, para no escribir ninguna dirección en Windows.

    estado.py [--sesiones CARPETA] [--puerto 8770] [--nombre dualbootm4.local]
"""
import argparse, ipaddress, json, os, pathlib, re, socket, struct, sys, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

LAN = [ipaddress.ip_network(n) for n in ("192.168.0.0/16", "10.0.0.0/8", "172.16.0.0/12", "169.254.0.0/16", "127.0.0.0/8")]
GRUPO, PUERTO_MDNS, A, NSEC, AAAA, TODO = "224.0.0.251", 5353, 1, 47, 28, 255


def es_lan(ip):
    try:
        return any(ipaddress.ip_address(ip) in n for n in LAN)
    except ValueError:
        return False


def ultima_sesion(carpeta):
    """La carpeta del arranque más reciente. Se llaman por su hora en UTC, así que el nombre las ordena.
    Cada arranque deja además carpetas más nuevas, una por paso del túnel (…-usb4-m6-p8): solo la suya lleva boot/."""
    try:
        s = sorted(p.name for p in pathlib.Path(carpeta).iterdir() if re.match(r"\d{8}T\d{6}Z(-|$)", p.name) and (p / "boot").is_dir())
    except OSError:
        return None
    return pathlib.Path(carpeta) / s[-1] if s else None


def estado(carpeta, ahora=None):
    s = ultima_sesion(carpeta)
    if s is None:
        return "apagada -"
    nombre, j = s.name.split("-")[0], s / "boot/gpu-power.json"
    try:
        desde = j.stat().st_mtime
        if json.loads(j.read_text()).get("kept_on") is not True:
            return "apagada " + nombre
    except (OSError, ValueError, AttributeError):   # aún no se encendió, o se está escribiendo
        return "apagada " + nombre
    lleva = max(0, int((time.time() if ahora is None else ahora) - desde))
    return "encendida %s %s %d" % (time.strftime("%H:%M:%S", time.localtime(desde)), nombre, lleva)


def servidor(carpeta, puerto):
    class H(BaseHTTPRequestHandler):
        timeout, server_version, sys_version = 10, "DualBootM4", ""

        def do_GET(self):
            if not es_lan(self.client_address[0]):
                return self.send_error(403)
            if self.path != "/gpu/encendida.txt":
                return self.send_error(404)
            b = (estado(carpeta) + "\n").encode("ascii")
            self.send_response(200)
            self.send_header("Content-Type", "text/plain; charset=us-ascii")
            self.send_header("Content-Length", str(len(b)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(b)

        def log_message(self, *a):      # sin direcciones de nadie en el registro
            pass

    ThreadingHTTPServer.daemon_threads = True
    return ThreadingHTTPServer(("0.0.0.0", puerto), H)


# ---------------------------------------------------------------- mDNS (RFC 6762), solo para un nombre

def lee_nombre(d, i):
    partes, saltos, fin = [], 0, None
    while True:
        n = d[i]
        if n & 0xc0 == 0xc0:
            fin, i, saltos = i + 2 if fin is None else fin, (n & 0x3f) << 8 | d[i + 1], saltos + 1
            if saltos > 8:
                raise ValueError("nombre en bucle")
        elif n & 0xc0:
            raise ValueError("etiqueta rara")
        elif n == 0:
            return ".".join(partes).lower(), i + 1 if fin is None else fin
        else:
            partes.append(d[i + 1:i + 1 + n].decode("utf-8", "replace"))
            i += 1 + n


def escribe_nombre(n):
    return b"".join(bytes([len(p)]) + p for p in (x.encode("ascii") for x in n.split("."))) + b"\0"


def responde(d, nombre, ip, suelto):
    """La respuesta a la pregunta `d`, o None si no es para nosotros. `suelto`: preguntó un programa que no habla mDNS."""
    try:
        ident, marcas, preguntas = struct.unpack(">HHH", d[:6])
        if marcas & 0x8000 or not 0 < preguntas <= 32:
            return None
        i, piden, directo = 12, set(), False
        for _ in range(preguntas):
            n, i = lee_nombre(d, i)
            tipo, clase = struct.unpack(">HH", d[i:i + 4])
            i += 4
            if n == nombre and clase & 0x7fff in (1, 255) and tipo in (A, AAAA, TODO):
                piden.add(tipo)
                directo = directo or bool(clase & 0x8000)
    except (struct.error, IndexError, ValueError):
        return None
    if not piden:
        return None
    n, clase, dura = escribe_nombre(nombre), 1 if suelto else 0x8001, 10 if suelto else 120
    rr = lambda tipo, dato: n + struct.pack(">HHIH", tipo, clase, dura, len(dato)) + dato
    # Solo hay dirección IPv4. El NSEC lo dice, para que Windows no se quede esperando la IPv6.
    respuestas = ([rr(A, socket.inet_aton(ip))] if piden & {A, TODO} else []) + ([rr(NSEC, n + b"\0\1\x40")] if AAAA in piden else [])
    pregunta = n + struct.pack(">HH", min(piden), 1) if suelto else b""
    return struct.pack(">HHHHHH", ident if suelto else 0, 0x8400, 1 if suelto else 0, len(respuestas), 0, 0) + pregunta + b"".join(respuestas), directo


def mi_ip(otro):
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as u:     # no envía nada: solo pregunta por la ruta
        u.connect((otro, 9))
        return u.getsockname()[0]


def mdns(nombre):
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)         # convive con avahi y systemd-resolved
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEPORT, 1)
    s.bind(("", PUERTO_MDNS))
    s.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, 255)
    s.settimeout(30)
    visto = 0.0
    while True:
        if time.monotonic() - visto > 30:                          # el Wi-Fi pudo volver con otra interfaz
            visto = time.monotonic()
            for k, _ in socket.if_nameindex():
                try:
                    s.setsockopt(socket.IPPROTO_IP, socket.IP_ADD_MEMBERSHIP, struct.pack("4s4si", socket.inet_aton(GRUPO), b"\0" * 4, k))
                except OSError:
                    pass
        try:
            d, (quien, puerto) = s.recvfrom(9000)
            if not es_lan(quien):
                continue
            ip = mi_ip(quien)
            r = responde(d, nombre, ip, puerto != PUERTO_MDNS)
            if r is None:
                continue
            if puerto != PUERTO_MDNS or r[1]:
                s.sendto(r[0], (quien, puerto))
            else:
                s.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_IF, socket.inet_aton(ip))
                s.sendto(r[0], (GRUPO, PUERTO_MDNS))
        except socket.timeout:
            pass
        except OSError:
            time.sleep(1)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--sesiones", default=os.environ.get("DBM_SESIONES", os.path.expanduser("~/dualbootm4-logs/directo")))
    p.add_argument("--puerto", type=int, default=8770)
    p.add_argument("--nombre", default="dualbootm4.local")
    a = p.parse_args()
    h = servidor(a.sesiones, a.puerto)

    def nombres():
        try:
            mdns(a.nombre.lower())
        except OSError as e:
            print("AVISO: sin nombre %s (%s). En Windows, escribe la dirección de este portátil en "
                  "C:\\ProgramData\\DualBootM4\\portatil.txt" % (a.nombre, e.strerror), file=sys.stderr, flush=True)

    threading.Thread(target=nombres, daemon=True).start()
    print("escucho en el puerto %d; sesiones en %s" % (a.puerto, a.sesiones), flush=True)
    h.serve_forever()


if __name__ == "__main__":
    main()
