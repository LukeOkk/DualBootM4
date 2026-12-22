#!/usr/bin/env python3
"""Sanea ~/dualbootm4-github antes de un commit: usuario de Windows, huellas de certificado, MAC, correos,
y los identificadores que ya quitaba preparar-github.sh (UUID de discos, IP de la LAN, serie del Mac).
También entra en los .tar.xz / .patch.xz de la etapa 5. Imprime solo recuentos."""
import os, re, subprocess, sys, tarfile, lzma, io, json, glob
R = os.path.expanduser('~/dualbootm4-github')
old = open(os.path.expanduser('~/dualbootm4-tareas/t06/preparar-github.sh')).read()
seds = re.findall(r"-e '(s/[^']*)'", old[old.index('limpiar()'):old.index('# ---- aura')])
def conv(s):
    _, pat, rep, flags = re.split(r'(?<!\\)/', s)
    return re.compile(pat, re.I if 'I' in flags else 0), rep
PRIV = [conv(s) for s in seds]
TEXT = ('.py','.sh','.json','.md','.patch','.diff','.service','.txt','.ps1','.cmd','.c','.cpp','.h','.env','.ejemplo',
        '.inx','.inf','.dsc','.fdf','.dec','.asl','.S','.ld','.rs','.toml','.frag','.vert','.comp','.cfg','.yml','.yaml','.meson','.build')
thumbs = set(); stats = {}
def scan_thumbs(t):
    for l in t.splitlines():
        if 'humbprint' in l or 'sha1 ' in l:
            thumbs.update(re.findall(r'\b[0-9A-Fa-f]{40}\b', l))
def clean(t):
    n = 0
    for rx, rep in PRIV:
        t, k = rx.subn(rep, t); n += k
    for rx, rep in ((re.compile(r'(?i)\bcesar\b'), '<disco>'),   # etiqueta del pendrive = nombre de pila
                    (re.compile(r'(?i)<nombre>|<nombre>'), '<nombre>'),
                    (re.compile(r'\bluke\b'), '<usuario>'),
                    (re.compile(r'\b[0-9A-Fa-f]{2}(?::[0-9A-Fa-f]{2}){5}\b'), '<MAC>'),
                    (re.compile(r'[\w.+-]+@(?:gmail|hotmail|outlook|yahoo|icloud|proton)[\w.-]*', re.I), '<correo>')):
        t, k = rx.subn(rep, t); n += k
    for th in thumbs:
        k = t.count(th) + t.count(th.lower()) + t.count(th.upper())
        t = re.sub(re.escape(th), '<huella-certificado>', t, flags=re.I); n += k
    return t, n
def is_text(name): return name.endswith(TEXT) or os.path.basename(name) in ('Makefile','LEEME','README')
files = [os.path.join(d, f) for d, _, fs in os.walk(R) if '.git' not in d.split(os.sep) for f in fs]
# 1ª pasada: huellas
for p in files:
    try:
        if p.endswith('.tar.xz'):
            with tarfile.open(p) as tf:
                for m in tf:
                    if m.isfile() and m.name.endswith('.ps1'): scan_thumbs(tf.extractfile(m).read().decode('utf-8','replace'))
        elif p.endswith('.patch.xz'): scan_thumbs(lzma.open(p).read().decode('utf-8','replace'))
        elif is_text(p): scan_thumbs(open(p, errors='replace').read())
    except Exception as e: print('aviso', os.path.relpath(p, R), e)
total = 0
NEW_TARS = ('hdmi-stage-fuentes-20261221.tar.xz','AppleAgxWddm-g16r-0.2.2.5.tar.xz')
for p in files:
    rel = os.path.relpath(p, R)
    if p.endswith('.tar.xz') and (os.path.basename(p) in NEW_TARS or 'archivos-nuevos' in p):
        out = io.BytesIO(); n = 0
        with tarfile.open(p) as tf, tarfile.open(fileobj=out, mode='w:xz') as to:
            for m in tf:
                if not m.isfile(): to.addfile(m); continue
                data = tf.extractfile(m).read()
                if is_text(m.name):
                    t, k = clean(data.decode('utf-8', 'surrogateescape')); n += k
                    data = t.encode('utf-8', 'surrogateescape'); m.size = len(data)
                to.addfile(m, io.BytesIO(data))
        if n: open(p, 'wb').write(out.getvalue())
        total += n; stats[rel] = n
    elif p.endswith('.patch.xz'):
        t, n = clean(lzma.open(p).read().decode('utf-8', 'surrogateescape'))
        if n: open(p, 'wb').write(lzma.compress(t.encode('utf-8', 'surrogateescape'), preset=6))
        total += n; stats[rel] = n
    elif is_text(p):
        t, n = clean(open(p, encoding='utf-8', errors='surrogateescape').read())
        if n: open(p, 'w', encoding='utf-8', errors='surrogateescape').write(t)
        total += n
        if n: stats[rel] = n
print('huellas distintas encontradas:', len(thumbs), '| sustituciones:', total, '| archivos tocados:', sum(1 for v in stats.values() if v))
# comprobación del token de la LAN (sin imprimirlo)
toks = set()
for cfg in (os.path.expanduser('~/dualbootm4-runner/config.json'), os.path.expanduser('~/dualbootm4-build/.mac-token')):
    try:
        raw = open(cfg).read().strip()
        try:
            def walk(o):
                if isinstance(o, dict):
                    for k, v in o.items():
                        if isinstance(v, str) and len(v) >= 16 and re.search(r'token|secret|key|clave', k, re.I): toks.add(v)
                        walk(v)
                elif isinstance(o, list):
                    for v in o: walk(v)
            walk(json.loads(raw))
        except Exception:
            if 16 <= len(raw) <= 200: toks.add(raw)
    except Exception: pass
hits = 0
for p in files:
    try:
        if p.endswith('.tar.xz'):
            with tarfile.open(p) as tf: blob = b''.join(tf.extractfile(m).read() for m in tf if m.isfile() and m.size < 3_000_000)
        elif p.endswith('.xz'): blob = lzma.open(p).read()
        else: blob = open(p, 'rb').read()
    except Exception: continue
    for tk in toks:
        if tk.encode() in blob: hits += 1; print('TOKEN EN', os.path.relpath(p, R))
print('tokens comprobados:', len(toks), '| apariciones:', hits)
