#!/usr/bin/env python3
"""USB4 paso 9 = M4 (SOLO LECTURA del disco): NVMe del Corsair detrás del túnel PCIe (requiere el paso 8 en esta sesión).
Órdenes NVMe usadas: Identify (0x06), Create I/O CQ (0x05), Create I/O SQ (0x01), Read (0x02). Ninguna escritura al medio.
HECHOS (Linux aurora pcie-apple.c / apple-dart.c / t8132-usb4.dtsi, resumidos en HALLAZGOS 15-dic 11:54Z; NVMe 1.4 base):
  ECAM apciec0 reg[0] 0x1c50000000; ventana de memoria 32 bits PCI 0x00100000 -> CPU 0xa00100000 (ranges del ADT/DT);
  DART dart-apciec0 reg[0] 0x404000000 (t8110, NO leer PARAMS): tunables 20c/220/224/300/308/310, TCR 0x1000+4*sid,
  TTBR 0x1400+4*sid, ENABLE 0xc00.., ERROR_MASK 0x104, TLB_OP 0x80 (OP bits 10:8 = 1 flush SID, BUSY bit31);
  bypass = TCR 0x6 (BYPASS_DART|BYPASS_DAPF), solo para el SID del NVMe (regla del proyecto). RID2SID: port0+0x828+4*idx
  = BIT31|(sid<<16)|rid. El número de serie del disco NO se registra.
Uso (cwd=proxyclient): python usb4_p9_nvme.py SALIDA_DIR"""
import json, os, struct, sys, time
from aura.j773g_readonly import connect

out = sys.argv[1]; os.makedirs(out, exist_ok=True)
rep = {"paso": "usb4-p9-nvme", "t0": time.time(), "eventos": []}
def save(): json.dump(rep, open(os.path.join(out, "usb4-p9.json"), "w"), indent=1, default=str)
def ev(*a):
    s = " ".join(str(x) for x in a); print(s, flush=True); rep["eventos"].append(s)
p, u0 = connect(); dt = u0.adt
from aura.proxyutils import ProxyUtils
u = ProxyUtils(p); iface = u.iface
AP = dt["/arm-io/apciec0"]
CFG, P0 = AP.get_reg(0)[0], AP.get_reg(2)[0]
DART = dt["/arm-io/dart-apciec0"].get_reg(0)[0]
assert (CFG, P0, DART) == (0x1c50000000, 0x404020000, 0x404000000)
def r(a): return p.read32(a)
def w(a, v): p.write32(a, v & 0xffffffff)
def cfga(b, d, f, reg): return CFG + (b << 20) + (d << 15) + (f << 12) + reg
if not r(P0 + 0x208) & 1: ev("PCIe-C sin enlace (0x208 bit0): hace falta el paso 8"); save(); sys.exit(2)
v = r(cfga(3, 0, 0, 0)); cls = r(cfga(3, 0, 0, 8)) >> 8
ev(f"03:00.0 {v & 0xffff:04x}:{v >> 16:04x} clase {cls:#x}")
if cls != 0x010802: ev("no es NVMe en 03:00.0: paro"); save(); sys.exit(3)
# ---- ventanas de los puentes y BAR0 ----
PCI_MEM, CPU_MEM = 0x00100000, 0xa00100000
for b, d in ((0, 0), (1, 0), (2, 0)):
    w(cfga(b, d, 0, 0x20), ((PCI_MEM + 0xfffff) & 0xfff00000) | (PCI_MEM >> 16))   # base/límite 1 MB
    w(cfga(b, d, 0, 0x04), r(cfga(b, d, 0, 0x04)) | 0x6)                           # MEM + bus master
bar = cfga(3, 0, 0, 0x10)
orig = r(bar); w(bar, 0xffffffff); sz = r(bar); w(bar, orig)
is64 = (orig >> 1) & 3 == 2; size = (~(sz & ~0xf) + 1) & 0xffffffff
w(bar, PCI_MEM)
if is64: w(cfga(3, 0, 0, 0x14), 0)
w(cfga(3, 0, 0, 0x04), r(cfga(3, 0, 0, 0x04)) | 0x6)
rep["bar0"] = {"orig": hex(orig), "size": hex(size), "64bit": is64, "pci": hex(PCI_MEM), "cpu": hex(CPU_MEM)}
ev("BAR0", rep["bar0"]); save()
# ---- DART: init de Linux + bypass solo para el SID del NVMe ----
for off, mask, val in ((0x20c, 0x80000121, 0x80000121), (0x220, 0xf0f0f, 0xf0f0f), (0x224, 0xffffff, 0x80808),
                       (0x300, 0x1f31, 0x1), (0x308, 0x3ffffffc, 0x10000000), (0x310, 0x3ffffffc, 0x3ffffffc)):
    o = r(DART + off); w(DART + off, (o & ~mask) | val)
for sid in range(64):
    w(DART + 0x1000 + 4 * sid, 0); w(DART + 0x1400 + 4 * sid, 0)
w(DART + 0x104, 0)
SID, RID = 1, (3 << 8)
w(P0 + 0x828, (1 << 31) | (SID << 16) | RID)
TRANSLATE = "--bypass" not in sys.argv
IDENT = "--identidad" in sys.argv
ENT = int(sys.argv[sys.argv.index("--entrega") + 1], 0) if "--entrega" in sys.argv else None   # PA de las tablas (reserva del perfil)
if ENT is not None: IDENT, TRANSLATE = True, True
w(DART + 0x1000 + 4 * SID, (0x9 if IDENT else 0x1) if TRANSLATE else 0x6)   # TRANSLATE (+FOUR_LEVELS bit3 si identidad) o bypass
w(DART + 0xc00, r(DART + 0xc00) | (1 << SID))
w(DART + 0x80, (1 << 8) | SID)
t = time.time() + 0.1
while r(DART + 0x80) >> 31 and time.time() < t: pass
rep["dart"] = {"tcr_sid": hex(r(DART + 0x1000 + 4 * SID)), "enable0": hex(r(DART + 0xc00)), "tlb_op": hex(r(DART + 0x80)),
               "rid2sid0": hex(r(P0 + 0x828)), "error": hex(r(DART + 0x100))}
ev("DART", rep["dart"]); save()
# ---- NVMe ----
NB = CPU_MEM
cap = r(NB) | (r(NB + 4) << 32); vs = r(NB + 8)
DSTRD = (cap >> 32) & 0xf; MQES = cap & 0xffff; TO = (cap >> 24) & 0xff
rep["nvme_cap"] = {"cap": hex(cap), "vs": hex(vs), "dstrd": DSTRD, "mqes": MQES, "to_ms": TO * 500}
ev("NVMe", rep["nvme_cap"]); save()
if cap in (0, 0xffffffffffffffff): ev("BAR sin respuesta"); save(); sys.exit(4)
def wait_rdy(want):
    t = time.time() + max(1.0, TO * 0.5)
    while time.time() < t:
        cs = r(NB + 0x1c)
        if cs & 2: return False, hex(cs)       # CFS
        if (cs & 1) == want: return True, hex(cs)
    return False, hex(r(NB + 0x1c))
cc = r(NB + 0x14)
if cc & 1:
    w(NB + 0x14, cc & ~1); ok, cs = wait_rdy(0); ev("CC.EN=0:", ok, cs)
buf = u.memalign(0x4000, 0x20000); iface.writemem(buf, b"\0" * 0x20000); p.dc_cvac(buf, 0x20000)   # ceros a memoria antes de cualquier DMA
IOVA0 = 0x80000000
if IDENT: IOVA0 = buf     # IOVA = PA (0x100_xxxx_xxxx): necesita 4 niveles
if TRANSLATE:
    from aura.hw.dart8110 import DART8110, DART8110Regs
    dregs = DART8110Regs(u, DART); dart = DART8110(iface, dregs, u)
    if ENT is None:
        dart.iomap_at(SID, IOVA0, buf, 0x20000)
    else:
        # Identidad IOVA = PA sobre toda la DRAM (/chosen dram-base/dram-size), 4 niveles, páginas de 16 KB:
        # L0 (bit 36) -> L1 (bit 25) -> L2 hojas. Formato de PTE de aura.hw.dart8110 (OFFSET 37:10, SP_END 51:40).
        import array, zlib
        DB_, DS_ = dt["/chosen"].dram_base, dt["/chosen"].dram_size
        PG = 0x4000; nl2 = DS_ >> 25
        assert DB_ % (1 << 25) == 0 and DS_ % (1 << 25) == 0 and (DB_ >> 36) == ((DB_ + DS_ - 1) >> 36)
        assert ENT % PG == 0 and not (DB_ <= ENT < DB_ + 0x20000000)      # lejos de aura/iBoot (primeros 512 MB)
        L1A, L2A = ENT + PG, ENT + 2 * PG; total = (2 + nl2) * PG
        l0 = bytearray(PG); l1 = bytearray(PG)
        struct.pack_into("<Q", l0, 8 * ((DB_ >> 36) & 0x7ff), ((L1A >> 14) << 10) | 1)
        i1 = (DB_ >> 25) & 0x7ff; assert i1 + nl2 <= 2048
        for k in range(nl2): struct.pack_into("<Q", l1, 8 * (i1 + k), (((L2A + k * PG) >> 14) << 10) | 1)
        p0 = DB_ >> 14
        leaf = array.array("Q", [(0xfff << 40) | ((p0 + i) << 10) | 1 for i in range(DS_ >> 14)])
        t_w = time.time(); iface.writemem(ENT, bytes(l0) + bytes(l1) + leaf.tobytes()); p.dc_cvac(ENT, total)
        t_w = time.time() - t_w
        chk = struct.unpack("<QQ", iface.readmem(L2A + 8 * 12345, 16))
        assert chk == (leaf[12345], leaf[12346]), "tablas: relectura distinta"
        w(DART + 0x1400 + 4 * SID, ((ENT >> 14) << 2) | 1)
        rep["entrega"] = {"tablas_pa": hex(ENT), "bytes": hex(total), "dram": [hex(DB_), hex(DS_)], "escritura_s": round(t_w, 2),
                          "bar_en_arm_io": any(rr.parent_addr <= CPU_MEM < rr.parent_addr + rr.size for rr in dt["/arm-io"].ranges)}
        ev("DART identidad", rep["entrega"])
    w(DART + 0x80, (1 << 8) | SID); t = time.time() + 0.1
    while r(DART + 0x80) >> 31 and time.time() < t: pass
    rep["dart"]["ttbr"] = hex(r(DART + 0x1400 + 4 * SID)); rep["dart"]["tcr_trad"] = hex(r(DART + 0x1000 + 4 * SID))
    ev("DART traducción", rep["dart"])
def dma(a): return (IOVA0 + a - buf) if TRANSLATE else a
ASQ, ACQ, IDB, IOSQ, IOCQ, DATA = buf, buf + 0x1000, buf + 0x2000, buf + 0x3000, buf + 0x4000, buf + 0x8000
QN = 16
w(NB + 0x24, ((QN - 1) << 16) | (QN - 1))
w(NB + 0x28, dma(ASQ)); w(NB + 0x2c, dma(ASQ) >> 32); w(NB + 0x30, dma(ACQ)); w(NB + 0x34, dma(ACQ) >> 32)
w(NB + 0x14, (4 << 20) | (6 << 16) | 1)
ok, cs = wait_rdy(1); ev("CC.EN=1:", ok, cs); rep["csts"] = cs; save()
if not ok: sys.exit(5)
DB = lambda i: NB + 0x1000 + i * (4 << DSTRD)
Q = {0: {"sq": ASQ, "cq": ACQ, "tail": 0, "head": 0, "phase": 1}, 1: {"sq": IOSQ, "cq": IOCQ, "tail": 0, "head": 0, "phase": 1}}
CID = [0]
def cmd(qid, opc, nsid=0, prp1=0, cdw10=0, cdw11=0, cdw12=0, timeout=2.0):
    q = Q[qid]; CID[0] += 1; cid = CID[0] & 0xffff
    sqe = struct.pack("<IIQQQQIIIIII", opc | (cid << 16), nsid, 0, 0, dma(prp1) if prp1 else 0, 0, cdw10, cdw11, cdw12, 0, 0, 0)
    iface.writemem(q["sq"] + 64 * q["tail"], sqe); p.dc_cvac(q["sq"] + 64 * q["tail"], 64)
    q["tail"] = (q["tail"] + 1) % QN; w(DB(2 * qid), q["tail"])
    t = time.time() + timeout
    while time.time() < t:
        a = q["cq"] + 16 * q["head"]; p.dc_ivac(a, 16)
        d0, d1, d2, d3 = struct.unpack("<IIII", iface.readmem(a, 16))
        if (d3 >> 16) & 1 == q["phase"]:
            q["head"] = (q["head"] + 1) % QN
            if q["head"] == 0: q["phase"] ^= 1
            w(DB(2 * qid + 1), q["head"])
            st = (d3 >> 17) & 0x7fff
            ev(f"  CQE q{qid} opc {opc:#x} @ {a:#x}: {d0:#x} {d1:#x} {d2:#x} {d3:#x}")
            return st, d0
    return None, None
def readbuf(a, n):
    p.dc_ivac(a, n); return iface.readmem(a, n)
st, _ = cmd(0, 0x06, 0, IDB, 1)
idc = readbuf(IDB, 4096)
p.dc_civac(buf, 0x20000); allb = iface.readmem(buf, 0x20000)
nz = [hex(buf + i) for i in range(0, 0x20000, 0x100) if any(allb[i:i + 0x100])]
ev(f"buf {buf:#x}: bloques no nulos {len(nz)}")      # sin volcar Identify: contiene el número de serie
rep["identify"] = {"status": st, "vid": hex(struct.unpack("<H", idc[0:2])[0]),
                   "modelo": idc[24:64].decode("ascii", "replace").strip(), "firmware": idc[64:72].decode("ascii", "replace").strip(),
                   "mdts": idc[77], "nn": struct.unpack("<I", idc[516:520])[0]}
ev("Identify controlador", rep["identify"]); save()
if st != 0: sys.exit(6)
iface.writemem(IDB, b"\0" * 4096); p.dc_cvac(IDB, 4096)
st, _ = cmd(0, 0x06, 1, IDB, 0)
idn = readbuf(IDB, 4096)
nsze = struct.unpack("<Q", idn[0:8])[0]; flbas = idn[26] & 0xf
lbads = (struct.unpack("<I", idn[128 + 4 * flbas:132 + 4 * flbas])[0] >> 16) & 0xff
BS = 1 << lbads
rep["namespace"] = {"status": st, "bloques": nsze, "bloque": BS, "bytes": nsze * BS, "GB": round(nsze * BS / 1e9, 1)}
ev("Identify namespace 1", rep["namespace"]); save()
st1, _ = cmd(0, 0x05, 0, IOCQ, ((QN - 1) << 16) | 1, 1)
st2, _ = cmd(0, 0x01, 0, IOSQ, ((QN - 1) << 16) | 1, (1 << 16) | 1)
ev("colas E/S:", st1, st2)
if st1 != 0 or st2 != 0: save(); sys.exit(7)
def read_lba(lba, nbytes):
    nlb = max(1, nbytes // BS)
    assert nlb * BS <= 4096
    iface.writemem(DATA, b"\0" * 4096); p.dc_cvac(DATA, 4096)
    st, _ = cmd(1, 0x02, 1, DATA, lba & 0xffffffff, lba >> 32, nlb - 1)
    return st, readbuf(DATA, nlb * BS)
if nsze == 0 or BS < 512: ev("namespace sin datos: paro"); save(); sys.exit(8)
st, d = read_lba(0, max(BS, 1024) if BS <= 1024 else BS)
lba0 = d[:BS]; lba1 = d[BS:2 * BS] if len(d) >= 2 * BS else None
if lba1 is None:
    st_b, lba1 = read_lba(1, BS)
rep["lba0"] = {"status": st, "firma_55aa": lba0[510:512].hex(), "tipo_part0": hex(lba0[450])}
gpt = {"firma": lba1[0:8].decode("ascii", "replace")} if lba1 else {}
if lba1 and lba1[0:8] == b"EFI PART":
    ent_lba, nent, esz = struct.unpack("<QII", lba1[72:88])
    gpt.update({"entradas_lba": ent_lba, "n": nent, "tam": esz})
    st3, ents = read_lba(ent_lba, 4096 if BS <= 4096 else BS)
    import uuid
    parts = []
    for i in range(min(nent, 4096 // esz)):
        e = ents[i * esz:(i + 1) * esz]
        if e[:16] == b"\0" * 16: continue
        parts.append({"i": i, "tipo": str(uuid.UUID(bytes_le=e[0:16])), "uuid": str(uuid.UUID(bytes_le=e[16:32])),
                      "primero": struct.unpack("<Q", e[32:40])[0], "ultimo": struct.unpack("<Q", e[40:48])[0],
                      "nombre": e[56:128].decode("utf-16-le", "replace").rstrip("\0")})
    gpt["particiones"] = parts
rep["gpt"] = gpt
if "--esp" in sys.argv and gpt.get("particiones"):
    # Solo lectura: FAT32 de la ESP, ruta \EFI\Microsoft\Boot\bootmgfw.efi (nombres cortos/8.3 o LFN)
    esp = gpt["particiones"][0]["primero"]
    def rd(lba, n=1):
        out = b""
        for i in range(n):
            st_, d_ = read_lba(lba + i, BS); out += d_[:BS]
        return out
    bs = rd(esp); bps, spc, rsv, nf = struct.unpack("<HBHB", bs[11:17]); fatsz = struct.unpack("<I", bs[36:40])[0]
    root = struct.unpack("<I", bs[44:48])[0]; data0 = esp + rsv + nf * fatsz
    def clus(c): return data0 + (c - 2) * spc
    def fatnext(c):
        off = c * 4; d_ = rd(esp + rsv + off // bps); return struct.unpack("<I", d_[off % bps:off % bps + 4])[0] & 0x0fffffff
    def listdir(c):
        ents = {}; lfn = []
        while c < 0x0ffffff8:
            d_ = rd(clus(c), spc)
            for i in range(0, len(d_), 32):
                e = d_[i:i + 32]
                if e[0] == 0: return ents
                if e[0] == 0xe5: lfn = []; continue
                if e[11] == 0x0f: lfn.insert(0, e[1:11] + e[14:26] + e[28:32]); continue
                name = b"".join(lfn).decode("utf-16-le", "ignore").split("\0")[0] if lfn else \
                    (e[0:8].decode("ascii", "replace").strip() + ("." + e[8:11].decode("ascii", "replace").strip() if e[8:11].strip() else ""))
                lfn = []
                ents[name.upper()] = (struct.unpack("<H", e[20:22])[0] << 16 | struct.unpack("<H", e[26:28])[0], struct.unpack("<I", e[28:32])[0], e[11])
            c = fatnext(c)
        return ents
    res = {"fat": {"bps": bps, "spc": spc}, "ruta": []}
    c = root
    for part in ("EFI", "MICROSOFT", "BOOT", "BOOTMGFW.EFI"):
        ents = listdir(c)
        if part not in ents: res["falta"] = part; res["hay"] = sorted(ents)[:20]; break
        c, size, attr = ents[part]; res["ruta"].append(part)
        if part == "BOOTMGFW.EFI": res["bootmgfw_bytes"] = size
    rep["esp"] = res; ev("ESP", res)
ev("LBA0", rep["lba0"]); ev("GPT", json.dumps(gpt, ensure_ascii=False)[:1500])
if ENT is not None:
    cc = r(NB + 0x14); w(NB + 0x14, cc & ~1); ok, cs = wait_rdy(0); ev("entrega: CC.EN=0:", ok, cs)
    import zlib
    flags = 1 | 2 | 4 if ok else 0
    rec = bytearray(struct.pack("<IHHQIHHQQII", 0x564E3455, 1, 48, CPU_MEM, size, RID, flags, CFG, DART, SID, 0))
    struct.pack_into("<I", rec, 44, zlib.crc32(bytes(rec)) & 0xffffffff)
    rep["registro"] = {"propiedad": "aura,usb4-nvme-j773g-v1", "hex": rec.hex(), "flags": flags, "gpt_ok": gpt.get("firma") == "EFI PART"}
    json.dump(rep["registro"], open(os.path.join(out, "usb4-nvme-registro.json"), "w"), indent=1)
    ev("registro", rep["registro"])
rep["t1"] = time.time(); save(); ev("fin")
