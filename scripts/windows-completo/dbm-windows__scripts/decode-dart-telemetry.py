"""Decodifica AppleDartStartTelemetryV1 (REG_BINARY) con AppleDartTelemetry.layout.json de Glass.
Uso: python -I decode-dart-telemetry.py <layout.json> <telemetria.bin>"""
import json
import struct
import sys

SIZES = {"uint8": "B", "uint16": "H", "uint32": "I", "uint64": "Q", "int32": "i", "int64": "q",
         "uint8_t": "B", "uint16_t": "H", "uint32_t": "I", "uint64_t": "Q", "int32_t": "i", "int64_t": "q",
         "NTSTATUS": "i", "LONG": "i", "ULONG": "I", "ULONG64": "Q"}

layout = json.load(open(sys.argv[1], encoding="utf-8"))
blob = open(sys.argv[2], "rb").read()
print(f"record={layout['record']} size_layout={layout['size']} size_blob={len(blob)}")
for f in layout["fields"]:
    name, off, typ = f["name"], f["offset"], f["type"]
    code = SIZES.get(typ)
    if code is None or off + struct.calcsize(code) > len(blob):
        print(f"{off:4d} {name} ({typ}): ?")
        continue
    (v,) = struct.unpack_from("<" + code, blob, off)
    extra = ""
    if code in "IiQq" and v:
        extra = f" (0x{v & ((1 << (8 * struct.calcsize(code))) - 1):x})"
        if code in "Ii":
            raw = struct.pack("<I", v & 0xFFFFFFFF)
            if all(32 <= b < 127 for b in raw):
                extra += f" '{raw.decode()}'"
    print(f"{off:4d} {name} = {v}{extra}")
