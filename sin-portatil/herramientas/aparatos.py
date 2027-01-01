"""Lista los aparatos de un SYSTEM de Windows con la fecha de su última llegada. Uso: aparatos.py SYSTEM [desde ISO-UTC]"""
import datetime as D, struct, sys
b = open(sys.argv[1], "rb").read(); H = 4096
def cell(o): return b[H+o+4:H+o+abs(struct.unpack_from("<i", b, H+o)[0])]
def nk(o):
    c = cell(o); assert c[:2] == b"nk"
    f = struct.unpack_from("<H", c, 2)[0]; n = struct.unpack_from("<H", c, 0x48)[0]; r = c[0x4c:0x4c+n]
    return dict(c=c, name=r.decode("latin1") if f & 0x20 else r.decode("utf-16le"), ts=struct.unpack_from("<Q", c, 4)[0])
def lst(o):
    c = cell(o); s = c[:2]; n = struct.unpack_from("<H", c, 2)[0]
    if s in (b"lf", b"lh"): return [struct.unpack_from("<I", c, 4+8*i)[0] for i in range(n)]
    if s == b"li": return [struct.unpack_from("<I", c, 4+4*i)[0] for i in range(n)]
    return [x for i in range(n) for x in lst(struct.unpack_from("<I", c, 4+4*i)[0])]
def subs(k):
    n, o = struct.unpack_from("<I", k["c"], 0x14)[0], struct.unpack_from("<I", k["c"], 0x1c)[0]
    return [nk(x) for x in lst(o)] if n else []
def vals(k):
    n, o = struct.unpack_from("<I", k["c"], 0x24)[0], struct.unpack_from("<I", k["c"], 0x28)[0]; r = {}
    if not n or o == 0xffffffff: return r
    for i in range(n):
        v = cell(struct.unpack_from("<I", cell(o), 4*i)[0]); l, sz, d, t, f = struct.unpack_from("<HIIIH", v, 2)
        nm = v[0x14:0x14+l].decode("latin1") if f & 1 else v[0x14:0x14+l].decode("utf-16le")
        r[nm.lower()] = struct.pack("<I", d)[:sz & 0xff] if sz & 0x80000000 else cell(d)[:sz]
    return r
def get(k, *p):
    for n in p:
        k = next((s for s in subs(k) if s["name"].lower() == n.lower()), None)
        if k is None: return None
    return k
def txt(v): return v.decode("utf-16le", "replace").split("\0")[0] if v else ""
def prop(d, n):
    k = get(d, "Properties", "{83da6326-97a6-4088-9453-a1923f573b29}", n)
    if not k: return None
    v = vals(k).get("")
    return struct.unpack("<Q", v[:8])[0] if v and len(v) >= 8 else None
def ft(x): return D.datetime(1601, 1, 1) + D.timedelta(microseconds=x//10) if x else None
root = nk(struct.unpack_from("<I", b, 0x24)[0])
cs = "ControlSet%03d" % struct.unpack("<I", vals(get(root, "Select"))["current"])[0]
S = D.datetime.fromisoformat(sys.argv[2]) if len(sys.argv) > 2 else None
rows = []
for bus in subs(get(root, cs, "Enum")):
    for hw in subs(bus):
        for i in subs(hw):
            v = vals(i); a, r = ft(prop(i, "0066")), ft(prop(i, "0067"))
            st = struct.unpack("<I", v["configflags"][:4])[0] if v.get("configflags") else 0
            d = txt(v.get("friendlyname")) or txt(v.get("devicedesc"))
            rows.append((a, r, bus["name"] + "\\" + hw["name"] + "\\" + i["name"], d.split(";")[-1], txt(v.get("service")), st))
rows.sort(key=lambda x: (x[0] or D.datetime.min, x[2]))
for a, r, h, d, s, st in rows:
    now = S and a and a >= S
    if S and not now and not (a and a >= S - D.timedelta(days=2)): continue
    if h.split("\\")[0] in ("SWD", "ROOT", "HTREE", "STORAGE", "DISPLAY", "HID") and not now: continue
    print("AHORA " if now else "antes ", a and a.strftime("%d/%m %H:%M"), h[:58].ljust(58), (s or "SIN DRIVER").ljust(18), hex(st), d[:60])
