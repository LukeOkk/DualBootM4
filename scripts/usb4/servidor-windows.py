#!/usr/bin/env python3
"""Carpeta compartida por la red local para el Claude de Windows (Mac mini):
GET  /<archivo>          -> lee de ~/dualbootm4-tareas/windows-compartido (sin listar entrada/)
PUT  /entrada/<nombre>   -> guarda en windows-compartido/entrada/ (máx. 200 MB, nombre saneado, sin sobrescribir)
Solo red local (192.168.0.0/16, 10/8, 172.16/12)."""
import ipaddress, os, re, sys, time
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

BASE = os.path.expanduser("~/dualbootm4-tareas/windows-compartido")
ENTRADA = os.path.join(BASE, "entrada")
MAX = 200 * 1024 * 1024
LAN = [ipaddress.ip_network(n) for n in ("192.168.0.0/16", "10.0.0.0/8", "172.16.0.0/12", "127.0.0.0/8")]


class H(SimpleHTTPRequestHandler):
    def _lan(self):
        ip = ipaddress.ip_address(self.client_address[0])
        if not any(ip in n for n in LAN):
            self.send_error(403)
            return False
        return True

    def do_GET(self):
        if not self._lan():
            return
        if self.path.rstrip("/").startswith("/entrada"):
            self.send_error(403)
            return
        super().do_GET()

    def do_HEAD(self):
        if self._lan():
            super().do_HEAD()

    def do_PUT(self):
        if not self._lan():
            return
        m = re.fullmatch(r"/entrada/([A-Za-z0-9._-]{1,120})", self.path)
        n = int(self.headers.get("Content-Length") or -1)
        if not m or n < 0 or n > MAX:
            self.send_error(400, "PUT /entrada/<nombre> con Content-Length <= 200 MB")
            return
        name = time.strftime("%Y%m%dT%H%M%SZ-", time.gmtime()) + m.group(1)
        path = os.path.join(ENTRADA, name)
        with open(path + ".parcial", "wb") as f:
            left = n
            while left:
                chunk = self.rfile.read(min(left, 1 << 20))
                if not chunk:
                    break
                f.write(chunk)
                left -= len(chunk)
        if left:
            os.unlink(path + ".parcial")
            self.send_error(400, "subida incompleta")
            return
        os.rename(path + ".parcial", path)
        body = ("guardado entrada/%s (%d bytes)\n" % (name, n)).encode()
        self.send_response(201)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)
        sys.stderr.write("PUT %s %d bytes desde %s\n" % (name, n, self.client_address[0]))


if __name__ == "__main__":
    os.makedirs(ENTRADA, exist_ok=True)
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8770
    ThreadingHTTPServer(("0.0.0.0", port), partial(H, directory=BASE)).serve_forever()
