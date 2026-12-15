"""DART dart-apciec0 (0x404000000, v2.2): los streams reservados 253 y 255 llevan las escrituras propias del puerto
PCIe-C (las MSI convertidas en escrituras al AIC). Linux (apple-dart.c, apple,bypass-sids = <253 255> en
t8132-usb4.dtsi) les pone TCR = BYPASS_DAPF | BYPASS_DART y los habilita; el 254 es del firmware y no se toca."""
D = 0x404000000
def dart_msi_bypass(p, D=D):
    r, w = p.read32, p.write32
    rep = {"antes": {s: [hex(r(D + 0x1000 + 4 * s)), hex(r(D + 0x1400 + 4 * s))] for s in (253, 255)},
           "exc7_antes": hex(r(D + 0x4000 + 4 * 7)), "en7_antes": hex(r(D + 0xc00 + 4 * 7))}
    for s in (253, 255):
        w(D + 0x1000 + 4 * s, 0x6)
        w(D + 0xc00 + 4 * (s // 32), 1 << (s % 32))
    for s in (253, 255):
        w(D + 0x80, 0x100 | s)
        for _ in range(1000):
            if not r(D + 0x80) & (1 << 31): break
    exc = r(D + 0x4000 + 4 * 7)
    for s in (253, 255):
        if exc & (1 << (s % 32)):
            st = r(D + 0x8000 + 0x40 * s); w(D + 0x8000 + 0x40 * s, st)
    if exc: w(D + 0x4000 + 4 * 7, exc)
    rep["despues"] = {s: hex(r(D + 0x1000 + 4 * s)) for s in (253, 255)}
    rep["en7"] = hex(r(D + 0xc00 + 4 * 7)); rep["exc7"] = hex(r(D + 0x4000 + 4 * 7))
    rep["ok"] = all(r(D + 0x1000 + 4 * s) & 0x2 for s in (253, 255))
    return rep
