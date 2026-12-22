#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Decode the J773g / T8132 AOP audio status block (NTASI_AOP_T8132_STATUS_REPORT).

The block is what AppleAopAudio persists as the REG_BINARY value `T8132Status` under the
devnode's `Device Parameters` key and returns from IOCTL_NTASI_AOP_GET_T8132_STATUS (0x810).

Input, from a file argument or stdin:
  - `reg query "HKLM\\SYSTEM\\CurrentControlSet\\Enum\\ACPI\\NTAS0081\\0\\Device Parameters"
    /v T8132Status` output (the hex after REG_BINARY),
  - a hex string (spaces, commas and 0x prefixes allowed),
  - PowerShell's `(Get-ItemProperty ...).T8132Status` (one decimal byte per line),
  - the raw block (IOCTL output written to a file).

The layout is parsed from drivers/AppleAopAudio/AppleAopT8132Core.h (struct, enums, defines),
so the decoder follows the header instead of carrying a copy of it.

  python3 tools/decode-t8132-status.py status.txt
  python3 tools/decode-t8132-status.py --selftest [--c-layout "SIZE OFF_RUN_STEP OFF_RESERVED2"]
"""
import argparse
import re
import struct
import sys
from pathlib import Path

HEADER = Path(__file__).resolve().parent.parent / "drivers" / "AppleAopAudio" / "AppleAopT8132Core.h"
TYPES = {"uint8_t": ("B", 1), "uint16_t": ("H", 2), "uint32_t": ("I", 4), "int32_t": ("i", 4),
         "uint64_t": ("Q", 8), "int64_t": ("q", 8)}
FOURCC_FIELDS = {"aop_state", "cin_state", "dev_state"}
DEV_NAMES = ("spkr", "cout", "cin", "lpbk")
NTSTATUS = {0x00000000: "STATUS_SUCCESS", 0x80000011: "STATUS_DEVICE_BUSY",
            0xC0000001: "STATUS_UNSUCCESSFUL", 0xC0000022: "STATUS_ACCESS_DENIED",
            0xC000009A: "STATUS_INSUFFICIENT_RESOURCES", 0xC00000A3: "STATUS_DEVICE_NOT_READY",
            0xC00000B5: "STATUS_IO_TIMEOUT", 0xC00000BB: "STATUS_NOT_SUPPORTED",
            0xC00000E5: "STATUS_INTERNAL_ERROR", 0xC0000182: "STATUS_DEVICE_CONFIGURATION_ERROR",
            0xC0000184: "STATUS_INVALID_DEVICE_STATE", 0xC0000186: "STATUS_DEVICE_PROTOCOL_ERROR",
            0xC0000483: "STATUS_DEVICE_HARDWARE_ERROR", 0xC000000D: "STATUS_INVALID_PARAMETER"}
PMGR_WAKE = {0: "not reached", 1: "already on", 2: "written (AUTO_ENABLE cleared), actual 0xF",
             3: "refused (unexpected word, nothing written)", 4: "written, timeout waiting for 0xF",
             5: "disabled by T8132PmgrWake=0 (wait only)"}


def strip_comments(text):
    return re.sub(r"//[^\n]*", "", re.sub(r"/\*.*?\*/", "", text, flags=re.S))


def header_defines(text):
    out = {}
    for m in re.finditer(r"^#define\s+(\w+)\s+\(?\s*(0x[0-9a-fA-F]+|\d+)u?\s*\)?", text, re.M):
        out[m.group(1)] = int(m.group(2), 0)
    return out


def header_enum(text, prefix):
    return {int(m.group(2), 0): m.group(1)
            for m in re.finditer(r"\b" + prefix + r"(\w+)\s*=\s*(0x[0-9a-fA-F]+|\d+)", text)}


def parse_layout(text):
    """[(name, fmt, size, count, offset)], total size, with C natural alignment."""
    m = re.search(r"struct\s+ntasi_aop_t8132_status_report\s*\{(.*?)\n\};", text, re.S)
    if not m:
        raise SystemExit(f"{HEADER}: struct ntasi_aop_t8132_status_report not found")
    defines = header_defines(text)
    fields, off, align = [], 0, 1
    for decl in strip_comments(m.group(1)).split(";"):
        decl = " ".join(decl.split())
        if not decl:
            continue
        mm = re.fullmatch(r"(\w+) (\w+)(?: ?\[ ?(\w+) ?\])?", decl)
        if not mm or mm.group(1) not in TYPES:
            raise SystemExit(f"cannot parse status field: {decl!r}")
        fmt, size = TYPES[mm.group(1)]
        count = 1
        if mm.group(3):
            count = defines[mm.group(3)] if mm.group(3) in defines else int(mm.group(3).rstrip("uU"), 0)
        off = (off + size - 1) // size * size
        fields.append((mm.group(2), fmt, size, count, off))
        off += size * count
        align = max(align, size)
    return fields, (off + align - 1) // align * align


def read_blob(data):
    """Text (reg query, hex, decimal list; UTF-8 or UTF-16 with BOM) or the raw block."""
    if data[:2] in (b"\xff\xfe", b"\xfe\xff"):
        text = data.decode("utf-16")
    else:
        try:
            text = data.decode("utf-8-sig")
        except UnicodeDecodeError:
            return data
        if any(ord(c) < 32 and c not in "\r\n\t" for c in text):
            return data
    m = re.search(r"REG_BINARY\s+([0-9A-Fa-f\s]+)", text)
    if m:
        return bytes.fromhex("".join(m.group(1).split()))
    tokens = [t for t in re.split(r"[\s,]+", text.strip()) if t]
    if len(tokens) > 16 and all(re.fullmatch(r"\d{1,3}", t) and int(t) < 256 for t in tokens):
        return bytes(int(t) for t in tokens)
    hexstr = "".join(t[2:] if t.lower().startswith("0x") else t for t in tokens)
    if hexstr and len(hexstr) % 2 == 0 and re.fullmatch(r"[0-9A-Fa-f]+", hexstr):
        return bytes.fromhex(hexstr)
    raise SystemExit("input is text but neither reg query output, hex nor a decimal byte list")


def run_state_text(val, text):
    """status.run_state (version 3): enum ntasi_t8132_run_state in 7:0, NTASI_T8132_RG_* above."""
    states = header_enum(text, "NTASI_T8132_RS_")
    flags = [n[len("NTASI_T8132_RG_"):] for n, b in sorted(header_defines(text).items(), key=lambda kv: kv[1])
             if n.startswith("NTASI_T8132_RG_") and val & b]
    return states.get(val & 0xFF, "?") + (" + " + ", ".join(flags) if flags else "")


def fourcc(v):
    s = bytes([(v >> 24) & 0xFF, (v >> 16) & 0xFF, (v >> 8) & 0xFF, v & 0xFF])
    return "'" + s.decode("latin-1") + "'" if all(32 <= b < 127 for b in s) else "-"


def decode(blob, text):
    fields, total = parse_layout(text)
    defines = header_defines(text)
    if len(blob) < total:
        raise SystemExit(f"block is {len(blob)} bytes, the header's struct is {total}")
    values = {}
    for name, fmt, size, count, off in fields:
        vals = list(struct.unpack_from("<" + fmt * count, blob, off))
        values[name] = vals if count > 1 else vals[0]
    return fields, total, defines, values


def report(blob, text, out=sys.stdout):
    fields, total, defines, v = decode(blob, text)
    stages = header_enum(text, "NTASI_T8132_STAGE_")
    steps = header_enum(text, "NTASI_T8132_RUN_")
    want_sig = defines.get("NTASI_AOP_T8132_STATUS_SIGNATURE")
    w = out.write
    if v["signature"] != want_sig:
        w(f"warning: signature 0x{v['signature']:08x}, expected 0x{want_sig:08x}\n")
    if v["size"] != total:
        w(f"warning: size field {v['size']}, the header's struct is {total} (other driver build?)\n")
    for name, fmt, size, count, off in fields:
        val = v[name]
        if name.startswith("reserved"):
            continue
        if count > 1:
            if name == "dev_state":
                shown = ", ".join(f"{DEV_NAMES[i] if i < 4 else i}={fourcc(x)}" for i, x in enumerate(val))
            else:
                shown = " ".join(f"0x{x:x}" for x in val)
            w(f"{off:#06x} {name:22s} {shown}\n")
            continue
        extra = ""
        if name == "stage":
            extra = stages.get(val, "?")
        elif name == "run_step":
            extra = steps.get(val, "?")
        elif name in ("last_error", "epic_last_retcode"):
            extra = NTSTATUS.get(val & 0xFFFFFFFF, "")
        elif name == "pmgr_wake":
            extra = PMGR_WAKE.get(val, "?")
        elif name == "run_state":
            extra = run_state_text(val, text)
        elif name in FOURCC_FIELDS:
            extra = fourcc(val)
        elif name == "stream_fail_step" and val:
            jack = header_enum(text, "NTASI_T8132_STEP_")
            extra = f"{ {1: 'cout', 2: 'cin'}.get(val >> 8, val >> 8)} at {jack.get(val & 0xFF, val & 0xFF)}"
        shown = f"0x{val & 0xFFFFFFFFFFFFFFFF:08x}" if fmt in "iIqQ" else str(val)
        w(f"{off:#06x} {name:22s} {shown:>18s} {val if fmt in 'IQ' and val < 1 << 20 else '':>8} {extra}\n")
    words = defines.get("NTASI_T8132_LPBK_WORDS", 24000)
    w("\nverdict\n")
    w(f"  stage {v['stage']} {stages.get(v['stage'], '?')}, run_step {v['run_step']} "
      f"{steps.get(v['run_step'], '?')}, last_error 0x{v['last_error'] & 0xFFFFFFFF:08x} "
      f"{NTSTATUS.get(v['last_error'] & 0xFFFFFFFF, '')}\n")
    if "run_state" in v and v["version"] >= 3:
        w(f"  one-use RUN: {run_state_text(v['run_state'], text)} (boot_policy read {v['boot_policy']})\n")
    if v["run_step"] >= steps_value(steps, "LPBK_ATTACH"):
        ok = v["lpbk_match_words"] == words
        w(f"  lpbk: {'PASS' if ok else 'FAIL'} ({v['lpbk_match_words']}/{words} words at "
          f"{v['lpbk_offset_words']}, tx {v['lpbk_tx_reports']} rx {v['lpbk_rx_reports']} reports, "
          f"ring errors {v['ring_errors']})\n")
    w(f"  AUDIO_BASE_NS_A: {PMGR_WAKE.get(v['pmgr_wake'], '?')}, word 0x{v['ps_audio_after']:08x}, "
      f"{v['pmgr_wake_us']} us\n")
    w(f"  AOP: crash msgs {v['crash_msgs']}, syslog {v['syslog_lines']}, EPIC calls {v['epic_calls']} "
      f"(timeouts {v['epic_timeouts']}), probe_ok {v['probe_ok']}, elapsed {v['elapsed_ms']} ms\n")
    w(f"  codec DEVID 0x{v['codec_devid']:05x}, cout reports {v['cout_reports']}, "
      f"cin reports {v['cin_reports']}\n")
    if "stream_starts" in v:
        w(f"  streams: {v['stream_starts']} started, frames out {v['frames_rendered']} "
          f"(underruns {v['underruns']}), frames in {v['frames_captured']}, last failed start "
          f"0x{v['stream_fail_step']:x}\n")
    return v


def steps_value(steps, name):
    for k, n in steps.items():
        if n == name:
            return k
    return 1 << 30


def selftest(text, c_layout):
    fields, total = parse_layout(text)
    defines = header_defines(text)
    offs = {f[0]: f[4] for f in fields}
    if c_layout:
        size, run_step, reserved2 = (int(x, 0) for x in c_layout.split())
        if (size, run_step, reserved2) != (total, offs["run_step"], offs["reserved2"]):
            raise SystemExit(f"layout mismatch: C says {size}/{run_step:#x}/{reserved2:#x}, "
                             f"parser {total}/{offs['run_step']:#x}/{offs['reserved2']:#x}")
    blob = bytearray(total)
    expect = {}
    for i, (name, fmt, size, count, off) in enumerate(fields):
        for j in range(count):
            val = (0x01000193 * (i + 1) + j) & ((1 << (8 * size)) - 1)
            if fmt in "iq":
                val -= (1 << (8 * size)) if val >> (8 * size - 1) else 0
            struct.pack_into("<" + fmt, blob, off + j * size, val)
            expect[(name, j)] = val
    struct.pack_into("<I", blob, offs["signature"], defines["NTASI_AOP_T8132_STATUS_SIGNATURE"])
    struct.pack_into("<I", blob, offs["size"], total)
    expect[("signature", 0)] = defines["NTASI_AOP_T8132_STATUS_SIGNATURE"]
    expect[("size", 0)] = total
    forms = {
        "reg": ("    T8132Status    REG_BINARY    " + blob.hex().upper() + "\r\n").encode(),
        "hex": " ".join(f"0x{b:02x}" for b in blob).encode(),
        "ps": "\r\n".join(str(b) for b in blob).encode("utf-16"),
        "raw": bytes(blob),
    }
    for form, data in forms.items():
        _, _, _, v = decode(read_blob(data), text)
        for (name, j), val in expect.items():
            got = v[name][j] if isinstance(v[name], list) else v[name]
            if got != val:
                raise SystemExit(f"selftest {form}: {name}[{j}] = {got}, expected {val}")
    print(f"decode-t8132-status: selftest ok ({len(fields)} fields, {total} bytes, 4 input forms)")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("input", nargs="?", help="file (default: stdin)")
    ap.add_argument("--header", default=str(HEADER), help="AppleAopT8132Core.h to take the layout from")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--c-layout", default="", help="'SIZE OFF_RUN_STEP OFF_RESERVED2' from the C compiler")
    args = ap.parse_args()
    text = Path(args.header).read_text()
    if args.selftest:
        selftest(text, args.c_layout)
        return
    data = Path(args.input).read_bytes() if args.input else sys.stdin.buffer.read()
    report(read_blob(data), text)


if __name__ == "__main__":
    main()
