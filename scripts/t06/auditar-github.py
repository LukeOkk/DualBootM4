#!/usr/bin/env python3
"""Auditoría de privacidad de TODO el historial de ~/dualbootm4-github (cada blob único, entrando en tar/xz/gz y
sacando cadenas de los binarios). Imprime solo recuentos por detector y ruta; nunca el texto encontrado."""
import os, re, subprocess, sys, tarfile, lzma, gzip, io, json, collections
R = os.path.expanduser('~/dualbootm4-github')
old = open(os.path.expanduser('~/dualbootm4-tareas/t06/preparar-github.sh')).read()
seds = re.findall(r"-e '(s/[^']*)'", old[old.index('limpiar()'):old.index('# ---- aura')])
def conv(s):
    _, pat, rep, flags = re.split(r'(?<!\\)/', s)
    return re.compile(pat.encode(), re.I if 'I' in flags else 0)
DET = collections.OrderedDict()
for i, s in enumerate(seds): DET['ident-%d(uuid/ip/serie)' % i] = conv(s)
DET['nombre-personal'] = re.compile(rb'(?i)\bcesar\b|<nombre>|<nombre>')
DET['correo-personal'] = re.compile(rb'[\w.+-]+@(?:gmail|hotmail|outlook|yahoo|icloud|proton)[\w.-]*', re.I)
DET['usuario-windows'] = re.compile(rb'\bluke\b|Users[\\/]+<usuario>', re.I)
DET['mac'] = re.compile(rb'\b[0-9A-Fa-f]{2}(?::[0-9A-Fa-f]{2}){5}\b')
DET['ip-lan'] = re.compile(rb'\b192\.168\.\d{1,3}\.\d{1,3}\b|\b10\.\d{1,3}\.\d{1,3}\.\d{1,3}\b')
DET['huella-cert'] = re.compile(rb'(?i)(?:thumbprint|sha1 )[^\n]{0,80}\b[0-9A-Fa-f]{40}\b')
DET['clave-privada'] = re.compile(rb'PRIVATE KEY-----|ghp_[A-Za-z0-9]{30}|github_pat_|sk-ant-|AKIA[0-9A-Z]{16}|xox[bap]-')
DET['wifi-clave'] = re.compile(rb'(?i)\b(?:psk|passphrase|wifi_?pass\w*|password)\s*[=:]\s*["\']?[^\s"\'<$%{(]{6,}')
DET['firmware-apple'] = re.compile(rb'IM4P|IMG4|iBoot-\d|AppleARM|com\.apple\.kernel')
toks = set()
for cfg in ('~/dualbootm4-runner/config.json', '~/dualbootm4-build/.mac-token'):
    try:
        raw = open(os.path.expanduser(cfg)).read().strip()
        try:
            def walk(o):
                if isinstance(o, dict):
                    for k, v in o.items():
                        if isinstance(v, str) and len(v) >= 16 and re.search(r'token|secret|key|clave', k, re.I): toks.add(v.encode())
                        walk(v)
                elif isinstance(o, list):
                    for v in o: walk(v)
            walk(json.loads(raw))
        except Exception:
            if 16 <= len(raw) <= 200: toks.add(raw.encode())
    except Exception: pass
hits = collections.defaultdict(collections.Counter); blobs = 0; members = 0
def scan(path, data):
    for name, rx in DET.items():
        n = len(rx.findall(data))
        if n: hits[name][path] += n
    for tk in toks:
        if tk in data: hits['TOKEN-LAN'][path] += 1
def enter(path, data, depth=0):
    global members
    members += 1
    low = path.lower()
    try:
        if depth < 3 and (low.endswith(('.tar.gz', '.tgz', '.tar.xz', '.tar'))):
            with tarfile.open(fileobj=io.BytesIO(data)) as tf:
                for m in tf:
                    if m.isfile(): enter(path + '!' + m.name, tf.extractfile(m).read(), depth + 1)
            return
        if depth < 3 and low.endswith('.xz'): return enter(path[:-3], lzma.decompress(data), depth + 1)
        if depth < 3 and low.endswith('.gz'): return enter(path[:-3], gzip.decompress(data), depth + 1)
    except Exception as e:
        hits['no-se-pudo-abrir'][path] += 1
    scan(path, data)
seen = set()
objs = subprocess.run(['git', '-C', R, 'rev-list', '--all', '--objects'], capture_output=True, text=True).stdout.splitlines()
for line in objs:
    parts = line.split(' ', 1)
    if len(parts) < 2 or parts[0] in seen: continue
    sha, path = parts
    if subprocess.run(['git', '-C', R, 'cat-file', '-t', sha], capture_output=True, text=True).stdout.strip() != 'blob': continue
    seen.add(sha); blobs += 1
    enter(path, subprocess.run(['git', '-C', R, 'cat-file', 'blob', sha], capture_output=True).stdout)
# mensajes de commit y etiquetas
msgs = subprocess.run(['git', '-C', R, 'log', '--all', '--format=%B%n%an%n%ae'], capture_output=True).stdout
scan('(mensajes de commit)', msgs)
print('blobs únicos:', blobs, '| elementos examinados (con el interior de los tar):', members, '| tokens LAN comprobados:', len(toks))
if not hits: print('SIN HALLAZGOS')
for name, c in hits.items():
    print('== %s: %d apariciones en %d rutas' % (name, sum(c.values()), len(c)))
    for p, n in c.most_common(int(sys.argv[1]) if len(sys.argv) > 1 else 8): print('   %5d  %s' % (n, p[:150]))
