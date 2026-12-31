"""Pruebas de estado.py: python3 -I prueba_estado.py [--red]   (--red pregunta por mDNS de verdad, con un nombre de prueba)"""
import http.client, json, os, pathlib, shutil, socket, struct, subprocess, sys, tempfile, threading, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import estado as e
mal = 0


def ve(que, bien):
    global mal
    mal += not bien
    print("%-5s %s" % ("bien" if bien else "MAL", que))


t = pathlib.Path(tempfile.mkdtemp())
try:
    ve("sin carpeta: apagada", e.estado(t / "no-existe") == "apagada -")
    ve("carpeta vacía: apagada", e.estado(t) == "apagada -")
    a, b = t / "20261231T010000Z-usb4-m6", t / "20261231T020000Z-usb4-m6"
    (a / "boot").mkdir(parents=True); (t / "ultimo.txt").write_text("x"); (t / "zzz").mkdir()
    ve("arranque sin encender: apagada", e.estado(t) == "apagada 20261231T010000Z")
    j = a / "boot/gpu-power.json"
    for texto, que in (("", "a medio escribir"), ("{", "roto"), ("[1]", "otra cosa"), ('{"kept_on": false}', "sin corriente"), ('{"kept_on": "true"}', "un texto")):
        j.write_text(texto); ve("informe %s: apagada" % que, e.estado(t) == "apagada 20261231T010000Z")
    j.write_text(json.dumps({"kept_on": True})); os.utime(j, (1000000000, 1000000000))
    ve("encendida, con los segundos", e.estado(t, 1000000437.9) == "encendida %s 20261231T010000Z 437" % time.strftime("%H:%M:%S", time.localtime(1000000000)))
    paso = t / "20261231T010100Z-usb4-m6-p10"; paso.mkdir()
    ve("la carpeta de un paso del túnel, más nueva, no cuenta", e.estado(t).startswith("encendida ") and " 20261231T010000Z " in e.estado(t))
    ve("reloj hacia atrás: 0 segundos", e.estado(t, 999999000).endswith(" 0"))
    (b / "boot").mkdir(parents=True)
    ve("un arranque nuevo manda sobre el viejo", e.estado(t) == "apagada 20261231T020000Z")
    shutil.rmtree(b)
    h = e.servidor(t, 0); p = h.server_address[1]; threading.Thread(target=h.serve_forever, daemon=True).start()

    def pide(m, r):
        c = http.client.HTTPConnection("127.0.0.1", p, timeout=5); c.request(m, r); x = c.getresponse(); return x.status, x.read().decode()
    s, x = pide("GET", "/gpu/encendida.txt")
    ve("por HTTP: %s" % x.strip()[:9], s == 200 and x.split()[0] == "encendida" and len(x.split()) == 4 and x.isascii())
    for m, r, c in (("GET", "/", 404), ("GET", "/gpu/", 404), ("GET", "/../../etc/passwd", 404), ("GET", "/gpu/encendida.txt?x", 404), ("PUT", "/gpu/encendida.txt", 501), ("POST", "/", 501)):
        ve("%s %s: %d" % (m, r, c), pide(m, r)[0] == c)
    h.shutdown()
    ve("solo red local", all(map(e.es_lan, ("192.168.77.9", "10.2.3.4", "172.31.0.1", "127.0.0.1"))) and not any(map(e.es_lan, ("8.8.8.8", "172.32.0.1", "::1", "", "x"))))

    N = "dualbootm4.local"
    q = lambda n, tipo, clase=1, ident=7, marcas=0: struct.pack(">HHHHHH", ident, marcas, 1, 0, 0, 0) + e.escribe_nombre(n) + struct.pack(">HH", tipo, clase)
    r = e.responde(q(N, 1), N, "192.168.77.8", False)
    ve("mDNS: dirección", r and r[0][-4:] == bytes([192, 168, 77, 8]) and r[0][:12] == struct.pack(">HHHHHH", 0, 0x8400, 0, 1, 0, 0) and not r[1])
    ve("mDNS: mayúsculas", e.responde(q("DualBootM4.LOCAL", 1), N, "10.0.0.1", False) is not None)
    ve("mDNS: pide respuesta directa", e.responde(q(N, 1, 0x8001), N, "10.0.0.1", False)[1] is True)
    r = e.responde(q(N, 1), N, "10.0.0.1", True)[0]
    ve("programa que no habla mDNS: mismo número y su pregunta", r[:2] == b"\0\7" and r[4:6] == b"\0\1" and struct.pack(">HHI", 1, 1, 10) in r)
    r = e.responde(q(N, 28), N, "10.0.0.1", False)[0]
    ve("IPv6: contesta que no hay", struct.pack(">H", 47) in r and r.endswith(b"\0\1\x40"))
    ve("otro nombre, otro tipo o una respuesta: calla", all(e.responde(x, N, "10.0.0.1", False) is None for x in (q("otro.local", 1), q(N, 12), q(N, 1, marcas=0x8400), q(N, 1, 3))))
    ve("bucle de punteros: calla", e.responde(struct.pack(">HHHHHH", 0, 0, 1, 0, 0, 0) + b"\xc0\x0c\0\1\0\1", N, "10.0.0.1", False) is None)
    import random
    z = random.Random(41)
    for _ in range(200000):
        base = bytearray(q(N, 1)); [base.__setitem__(z.randrange(len(base)), z.randrange(256)) for _ in range(z.randrange(1, 6))]
        e.responde(bytes(base[:z.randrange(len(base) + 1)]), N, "10.0.0.1", bool(z.randrange(2)))
    ve("200.000 preguntas estropeadas: ninguna lo tumba", True)
    if "--red" in sys.argv:
        k = subprocess.Popen([sys.executable, "-I", os.path.join(os.path.dirname(os.path.abspath(__file__)), "estado.py"), "--sesiones", str(t), "--puerto", "18770", "--nombre", "dualbootm4-prueba.local"])
        try:
            time.sleep(1.5)
            x = subprocess.run(["avahi-resolve", "-4", "-n", "dualbootm4-prueba.local"], capture_output=True, text=True, timeout=15)
            ip = x.stdout.split()[-1] if x.stdout.split() else ""
            ve("mDNS de verdad: el nombre lleva a este equipo", bool(ip) and ip == e.mi_ip(e.GRUPO))
            c = http.client.HTTPConnection(ip or "127.0.0.1", 18770, timeout=5); c.request("GET", "/gpu/encendida.txt")
            ve("y por ese nombre contesta", c.getresponse().read().startswith(b"encendida "))
        finally:
            k.terminate(); k.wait(5)
finally:
    shutil.rmtree(t)
print("FIN: %s" % ("todo bien" if not mal else "%d mal" % mal)); sys.exit(bool(mal))
