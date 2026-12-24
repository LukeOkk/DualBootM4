#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Read-only extraction of per-unit radio calibration from Apple factory data.

WHY THIS EXISTS (measured on J773g, Mac16,10, macOS 27.2.1 26B131)
------------------------------------------------------------------
The BCM4388 on M3/M4 Macs carries no calibration in the ADT: the live
IODeviceTree of J773g has neither ``wifi-calibration-msf`` nor
``bluetooth-taurus-calibration(-bf)``. macOS reads both from the factory data
(``sakhalin-PlatformConfig.plist`` says ``wlan.is.fdr.cal = true``):

  /System/Volumes/Hardware/FactoryData/System/Library/Caches/
      com.apple.factorydata/BWCl-<unit identifiers>

That directory holds exactly one ``BWCl`` record: an IMG4 whose IM4P payload
(type ``BWCl``) is a DER set of fields, each a SEQUENCE of the reversed
four-character field name, a string and an OCTET STRING value. Two fields
matter here:

  BTBF  Bluetooth "taurus" beamforming calibration (15040 B on this unit).
        Linux hci_bcm4377 and Glass AppleBcmBluetooth send it as
        apple/bluetooth-taurus-calibration-bf.bin.
  WCAL  Wi-Fi factory calibration (5888 B on this unit). Byte-identical to
        the IOService property ``wifi-calibration-fdr`` that macOS publishes
        on the wlan nub, and the per-unit counterpart of the generic
        C-4388__s-C2/sakhalin_gen.cal (same container, same 7-segment shape).

Both values are a "BLOB" container (format reverse-engineered from the bytes
of this unit and of the firmware store, see parse_cal_blob()):

  +0   "BLOB"
  +4   u32 header_length = 20 + 20 * count
  +8   u32 header_crc32  = CRC-32/ISO-HDLC over bytes [12, header_length)
  +12  u32 version       = 1
  +16  u32 count
  +20  count x { u32 type, u32 offset, u32 length, u32 crc32, u32 reserved=0 }
       crc32 = CRC-32/ISO-HDLC of bytes [offset, offset + length)
  segments are contiguous from header_length; at most 15 zero pad bytes follow.

The same container wraps sakhalin.txcb, sakhalin.clmb and sakhalin.pcfb. A
segment whose crc32 equals the CRC-32 residue 0x2144DF1C carries its own CRC
as its last four bytes.

PRIVACY. The record's file name contains unit serial numbers and every BLOB
ends with a factory test record that names the module serial (MODSN=). This
tool never prints, logs or writes the record name, and never decodes the
text segments: it only reports field names, sizes, segment geometry and
SHA-256 digests. The extracted files keep neutral names
(bluetooth-taurus-calibration-bf.bin, wifi-calibration-fdr.bin) and must be
staged outside every repository, like the Apple firmware they accompany.

Nothing here writes outside --output: the factory data and IORegistry are
only read.

PROVENANCE. der_element(), der_children() and factory_fields() are adapted
from aurora-installer asahi_firmware/bluetooth_cal.py (SPDX MIT, Copyright (c)
2021 The Asahi Linux contributors; aurora-silicon/aurora-installer commit
7120dd8). The BLOB container description and its checks are original work
from bytes observed on this machine (no upstream code).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import pathlib
import plistlib
import re
import struct
import subprocess
import sys
import zlib
from typing import Optional


FACTORY_DIR = pathlib.Path(
    "/System/Volumes/Hardware/FactoryData/System/Library/Caches/"
    "com.apple.factorydata"
)
RECORD_PREFIX = "BWCl-"
RECORD_TYPE = "BWCl"

# field -> (package role, neutral file name)
FIELDS = {
    "BTBF": ("bluetooth_taurus_bf_calibration",
             "bluetooth-taurus-calibration-bf.bin"),
    "WCAL": ("wifi_calibration_fdr", "wifi-calibration-fdr.bin"),
}
MANIFEST_NAME = "factory-calibration.json"
SCHEMA_VERSION = 1

BLOB_MAGIC = b"BLOB"
BLOB_HEADER_FIXED = 20
BLOB_ENTRY_SIZE = 20
BLOB_MAX_SIZE = 1 << 20
BLOB_MAX_SEGMENTS = 64
BLOB_MAX_PAD = 15
# CRC-32 of any message followed by its own little-endian CRC-32.
CRC32_RESIDUE = 0x2144DF1C

IOREG = "/usr/sbin/ioreg"
IOREG_WIFI_CAL_KEY = "wifi-calibration-fdr"

_SAFE_VERSION = re.compile(r"[0-9A-Za-z._ -]{1,16}\Z")


class FactoryDataError(ValueError):
    pass


def fail(message: str) -> None:
    raise FactoryDataError(message)


# --------------------------------------------------------------------------
# DER walk (adapted from aurora-installer asahi_firmware/bluetooth_cal.py, MIT)
# --------------------------------------------------------------------------

def der_element(data: bytes, at: int, end: int) -> tuple[int, int, int]:
    """(tag, value_start, value_end) of the DER element at data[at:end]."""
    if end - at < 2:
        fail("truncated DER element")
    tag = data[at]
    at += 1
    if tag & 0x1F == 0x1F:
        # High tag number form: base-128 continuation bytes.
        while True:
            if at >= end:
                fail("truncated DER tag")
            byte = data[at]
            at += 1
            if not byte & 0x80:
                break
        tag = 0x1F | (tag & 0xE0)
    if at >= end:
        fail("truncated DER length")
    length = data[at]
    at += 1
    if length & 0x80:
        count = length & 0x7F
        if not 1 <= count <= 4 or at + count > end:
            fail("invalid DER length")
        length = int.from_bytes(data[at:at + count], "big")
        at += count
    if length > end - at:
        fail("DER element escapes its container")
    return tag, at, at + length


def der_children(data: bytes, start: int, end: int) -> list[tuple[int, int, int]]:
    items = []
    while start < end:
        item = der_element(data, start, end)
        items.append(item)
        start = item[2]
    return items


def _im4p(data: bytes, record_type: str) -> tuple[list, bytes]:
    tag, start, end = der_element(data, 0, len(data))
    if tag != 0x30 or end != len(data):
        fail("factory record is not a single DER SEQUENCE")
    outer = der_children(data, start, end)
    if len(outer) < 2 or data[outer[0][1]:outer[0][2]] != b"IMG4":
        fail("factory record is not an IMG4")
    payload = der_children(data, outer[1][1], outer[1][2])
    if (len(payload) < 4 or data[payload[0][1]:payload[0][2]] != b"IM4P"
            or data[payload[1][1]:payload[1][2]] != record_type.encode()
            or payload[3][0] != 0x04):
        fail(f"factory record is not an IM4P {record_type}")
    version = data[payload[2][1]:payload[2][2]]
    return payload, version


def factory_fields(data: bytes, record_type: str) -> dict[str, bytes]:
    """The named fields of a factory IMG4 record of the given IM4P type."""
    payload, _version = _im4p(data, record_type)
    fields: dict[str, bytes] = {}
    pending = [(payload[3][1], payload[3][2], 0)]
    while pending:
        start, end, depth = pending.pop()
        if depth > 32:
            fail("factory record nests too deep")
        for tag, istart, iend in der_children(data, start, end):
            if not tag & 0x20:
                continue
            inner = der_children(data, istart, iend)
            if (tag == 0x30 and len(inner) == 3 and inner[0][0] == 0x02
                    and inner[0][2] - inner[0][1] == 4 and inner[1][0] == 0x16
                    and inner[2][0] == 0x04):
                name = bytes(reversed(data[inner[0][1]:inner[0][2]])).decode(
                    "ascii", "replace")
                if name in fields:
                    fail(f"factory record repeats field {name}")
                fields[name] = data[inner[2][1]:inner[2][2]]
            else:
                pending.append((istart, iend, depth + 1))
    return fields


def record_version(data: bytes, record_type: str) -> Optional[str]:
    """The IM4P version string, only if it is short printable ASCII."""
    _payload, version = _im4p(data, record_type)
    try:
        text = version.decode("ascii")
    except UnicodeDecodeError:
        return None
    return text if _SAFE_VERSION.fullmatch(text) else None


# --------------------------------------------------------------------------
# BLOB container
# --------------------------------------------------------------------------

def parse_cal_blob(blob: bytes) -> dict:
    """Validate one BLOB container and describe it without its contents.

    Every CRC is checked; anything that does not hold is a hard error, so a
    truncated, padded or bit-flipped calibration never reaches a package.
    """
    if not isinstance(blob, (bytes, bytearray)):
        fail("calibration is not bytes")
    size = len(blob)
    if size < BLOB_HEADER_FIXED or size > BLOB_MAX_SIZE:
        fail(f"calibration size {size} is outside [20, {BLOB_MAX_SIZE}]")
    magic, header_length, header_crc, version, count = struct.unpack_from(
        "<4sIIII", blob, 0)
    if magic != BLOB_MAGIC:
        fail("calibration does not start with BLOB")
    if version != 1:
        fail(f"BLOB version {version} is not 1")
    if not 1 <= count <= BLOB_MAX_SEGMENTS:
        fail(f"BLOB segment count {count} is out of range")
    if header_length != BLOB_HEADER_FIXED + BLOB_ENTRY_SIZE * count:
        fail("BLOB header_length disagrees with its segment count")
    if header_length > size:
        fail("BLOB header runs past the end of the data")
    if zlib.crc32(bytes(blob[12:header_length])) & 0xFFFFFFFF != header_crc:
        fail("BLOB header CRC-32 mismatch")
    segments = []
    cursor = header_length
    for index in range(count):
        kind, offset, length, crc, reserved = struct.unpack_from(
            "<IIIII", blob, BLOB_HEADER_FIXED + BLOB_ENTRY_SIZE * index)
        if reserved != 0:
            fail(f"BLOB segment {index} reserved word is not zero")
        if offset != cursor:
            fail(f"BLOB segment {index} is not contiguous")
        if length == 0 or offset + length > size:
            fail(f"BLOB segment {index} runs past the end of the data")
        computed = zlib.crc32(bytes(blob[offset:offset + length])) & 0xFFFFFFFF
        if computed != crc:
            fail(f"BLOB segment {index} CRC-32 mismatch")
        segments.append({
            "type": kind,
            "offset": offset,
            "length": length,
            "self_crc": crc == CRC32_RESIDUE,
        })
        cursor = offset + length
    pad = size - cursor
    if pad > BLOB_MAX_PAD or any(blob[cursor:]):
        fail("BLOB has trailing data after its last segment")
    return {
        "format": "BLOB",
        "version": version,
        "header_length": header_length,
        "segments": segments,
        "padding": pad,
        "size": size,
    }


# --------------------------------------------------------------------------
# Record discovery and extraction
# --------------------------------------------------------------------------

def find_record(factory_dir: pathlib.Path,
                prefix: str = RECORD_PREFIX) -> pathlib.Path:
    """The one record named prefix*; its name is never echoed."""
    try:
        names = sorted(name for name in os.listdir(factory_dir)
                       if name.startswith(prefix))
    except OSError as exc:
        fail(f"cannot list the factory data directory ({exc.strerror})")
    if not names:
        fail(f"no {prefix.rstrip('-')} record in the factory data")
    if len(names) != 1:
        fail(f"{len(names)} {prefix.rstrip('-')} records in the factory "
             "data; refusing to guess which one belongs to this unit")
    path = factory_dir / names[0]
    if not path.is_file():
        fail(f"the {prefix.rstrip('-')} record is not a regular file")
    return path


def read_ioreg_wifi_calibration(plist_bytes: Optional[bytes] = None
                                ) -> Optional[bytes]:
    """macOS's published copy of WCAL (IOService wifi-calibration-fdr).

    plist_bytes is the output of `ioreg -a -l -w0 -r -k wifi-calibration-fdr`;
    when None it is produced here (read-only). None when macOS publishes no
    such property; an error when it publishes more than one.
    """
    if plist_bytes is None:
        try:
            plist_bytes = subprocess.run(
                [IOREG, "-a", "-l", "-w0", "-r", "-k", IOREG_WIFI_CAL_KEY],
                capture_output=True, check=True, timeout=60).stdout
        except (OSError, subprocess.SubprocessError) as exc:
            fail(f"cannot read the IORegistry: {exc}")
    if not plist_bytes.strip():
        return None
    try:
        tree = plistlib.loads(plist_bytes)
    except Exception as exc:  # plistlib raises several unrelated types
        fail(f"cannot parse ioreg output: {exc}")
    found: list[bytes] = []

    def walk(node: object) -> None:
        if isinstance(node, dict):
            value = node.get(IOREG_WIFI_CAL_KEY)
            if isinstance(value, bytes):
                found.append(value)
            for child in node.values():
                walk(child)
        elif isinstance(node, list):
            for child in node:
                walk(child)

    walk(tree)
    unique = {hashlib.sha256(v).hexdigest(): v for v in found}
    if not unique:
        return None
    if len(unique) != 1:
        fail("the IORegistry publishes several different wifi-calibration-fdr")
    return next(iter(unique.values()))


def extract_record(data: bytes, required: tuple[str, ...] = ("BTBF", "WCAL")
                   ) -> dict[str, bytes]:
    fields = factory_fields(data, RECORD_TYPE)
    out: dict[str, bytes] = {}
    for name in FIELDS:
        value = fields.get(name)
        if value is None:
            if name in required:
                fail(f"the {RECORD_TYPE} record has no {name} field")
            continue
        parse_cal_blob(value)
        out[name] = value
    return out


def extract(factory_dir: pathlib.Path, output: pathlib.Path, *,
            required: tuple[str, ...] = ("BTBF", "WCAL"),
            ioreg_plist: Optional[bytes] = None,
            check_ioreg: bool = True) -> dict:
    """Write the calibration files and their manifest into a new directory."""
    if output.exists():
        fail(f"refusing to overwrite an existing output: {output}")
    record = find_record(factory_dir)
    try:
        data = record.read_bytes()
    except OSError as exc:
        fail(f"cannot read the {RECORD_TYPE} record ({exc.strerror})")
    values = extract_record(data, required)

    cross_check = "skipped"
    if check_ioreg and "WCAL" in values:
        published = read_ioreg_wifi_calibration(ioreg_plist)
        if published is None:
            cross_check = "absent"
        elif published == values["WCAL"]:
            cross_check = "match"
        else:
            fail("WCAL differs from the IORegistry wifi-calibration-fdr; "
                 "the factory data does not describe the radio macOS drives")

    output.mkdir(parents=True)
    files = []
    for name, value in values.items():
        role, filename = FIELDS[name]
        target = output / filename
        target.write_bytes(value)
        if hashlib.sha256(target.read_bytes()).digest() != hashlib.sha256(
                value).digest():
            fail(f"write verification failed for {filename}")
        files.append({
            "role": role,
            "field": name,
            "path": filename,
            "size": len(value),
            "sha256": hashlib.sha256(value).hexdigest(),
            "blob": parse_cal_blob(value),
        })
    manifest = {
        "schema_version": SCHEMA_VERSION,
        "generator": "tools/apple_factory_data.py",
        "source": {
            "kind": "apple-factory-data",
            "record_type": RECORD_TYPE,
            "record_version": record_version(data, RECORD_TYPE),
            "record_size": len(data),
            "record_sha256": hashlib.sha256(data).hexdigest(),
        },
        "cross_checks": {"ioreg_wifi_calibration_fdr": cross_check},
        "files": files,
        "privacy": (
            "per-unit calibration; each BLOB ends with the module factory "
            "test record (module serial). Stage outside every repository; "
            "never commit or publish these files."
        ),
    }
    (output / MANIFEST_NAME).write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return manifest


def load_manifest(directory: pathlib.Path) -> dict:
    """Load and re-verify an extract() output directory."""
    try:
        manifest = json.loads((directory / MANIFEST_NAME).read_text("utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        fail(f"cannot read {MANIFEST_NAME}: {exc}")
    if manifest.get("schema_version") != SCHEMA_VERSION:
        fail(f"{MANIFEST_NAME} schema mismatch")
    by_role = {}
    for entry in manifest.get("files", []):
        path = directory / entry["path"]
        if not path.is_file():
            fail(f"factory calibration file missing: {entry['path']}")
        data = path.read_bytes()
        if hashlib.sha256(data).hexdigest() != entry.get("sha256"):
            fail(f"factory calibration drifted since extraction: {entry['path']}")
        parse_cal_blob(data)
        by_role[entry["role"]] = dict(entry, _path=path)
    manifest["_by_role"] = by_role
    return manifest


def inspect(factory_dir: pathlib.Path) -> list[str]:
    record = find_record(factory_dir)
    data = record.read_bytes()
    fields = factory_fields(data, RECORD_TYPE)
    lines = [f"{RECORD_TYPE} record: {len(data)} bytes, version "
             f"{record_version(data, RECORD_TYPE)!r}, fields "
             + ", ".join(sorted(fields))]
    for name in sorted(fields):
        value = fields[name]
        try:
            blob = parse_cal_blob(value)
            shape = ", ".join(f"t{s['type']}:{s['length']}"
                              for s in blob["segments"])
            lines.append(f"  {name}: {len(value)} bytes, BLOB v1, segments "
                         f"[{shape}], sha256 {hashlib.sha256(value).hexdigest()}")
        except FactoryDataError as exc:
            lines.append(f"  {name}: {len(value)} bytes, not a BLOB ({exc})")
    return lines


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    ext = sub.add_parser("extract", help="write the calibration files")
    ext.add_argument("--factory-dir", type=pathlib.Path, default=FACTORY_DIR)
    ext.add_argument("--output", type=pathlib.Path, required=True)
    ext.add_argument("--no-ioreg", action="store_true",
                     help="skip the WCAL == ioreg wifi-calibration-fdr check")
    ext.add_argument("--require", default="BTBF,WCAL",
                     help="comma-separated fields that must exist")
    ins = sub.add_parser("inspect", help="describe the record (no contents)")
    ins.add_argument("--factory-dir", type=pathlib.Path, default=FACTORY_DIR)
    args = parser.parse_args(argv)
    try:
        if args.command == "inspect":
            for line in inspect(args.factory_dir):
                print(line)
            return 0
        required = tuple(f for f in args.require.split(",") if f)
        unknown = sorted(set(required) - set(FIELDS))
        if unknown:
            fail("unknown fields in --require: " + ", ".join(unknown))
        manifest = extract(args.factory_dir, args.output, required=required,
                           check_ioreg=not args.no_ioreg)
    except FactoryDataError as exc:
        print(f"factory calibration extraction failed: {exc}", file=sys.stderr)
        return 2
    for entry in manifest["files"]:
        print(f"wrote {entry['path']} ({entry['size']} bytes, "
              f"{len(entry['blob']['segments'])} segments, sha256 "
              f"{entry['sha256']})")
    print("ioreg cross-check: "
          + manifest["cross_checks"]["ioreg_wifi_calibration_fdr"])
    print("per-unit data: keep this directory outside every repository")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
