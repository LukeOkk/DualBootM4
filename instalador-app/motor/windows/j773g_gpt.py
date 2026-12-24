#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""GPT disk images for host QEMU runs of the J773g WinPE (never a real disk).

make OUT (--size-mib N | --size-bytes N) --disk-guid GUID --part KIND:GUID:SIZE_MIB[:SOURCE[:NAME]] ...
    KIND is esp, basic, apfs, isc, recovery, msr or a raw type GUID. SIZE_MIB "rest"
    runs the partition to the last 1 MiB boundary before the backup table (the
    corsair-whole layout of aura's j773g_disk.py). SOURCE is a file whose
    bytes fill the start of the partition (a FAT image made with mtools), or
    pattern:SEED for deterministic pseudo-random bytes over the whole
    partition (a decoy whose every byte is checked afterwards), or empty for
    zeros. Partitions start on 1 MiB boundaries in the order given. The image
    is sparse.
hash IMAGE [--skip GUID ...]
    Parse the primary GPT and print one JSON line per partition with its
    unique GUID, type, LBA range and SHA-256, plus the SHA-256 of the GPT
    areas (LBA 0..33 and the backup), so a test can prove which bytes changed.
    A skipped partition (one the test lets change, too large to hash, such as
    the Windows partition of a 2 TB image) prints "sha256": "skipped".

Ways this could fail, checked: an output that already exists (refused), an
image path under /dev (refused), partitions that overlap or exceed the disk,
a SOURCE larger than its partition, duplicate unique GUIDs inside one disk
(the ambiguity test puts the same GUID on two different disks, never on one),
and a header/entry CRC this module cannot re-verify on read.
"""

import argparse
import hashlib
import json
import os
import pathlib
import random
import struct
import sys
import uuid
import zlib

SECTOR = 512
ENTRIES = 128
ENTRY_SIZE = 128
ENTRY_SECTORS = ENTRIES * ENTRY_SIZE // SECTOR
TYPES = {
    "esp": "C12A7328-F81F-11D2-BA4B-00A0C93EC93B",
    "basic": "EBD0A0A2-B9E5-4433-87C0-68B6B72699C7",
    "apfs": "7C3457EF-0000-11AA-AA11-00306543ECAC",
    "isc": "69646961-6700-11AA-AA11-00306543ECAC",
    "recovery": "52637672-7900-11AA-AA11-00306543ECAC",
    "msr": "E3C9E316-0B5C-4DB8-817D-F92DF00215AE",
}


def refuse_device(path):
    resolved = str(pathlib.Path(path).resolve())
    if resolved.startswith("/dev/") or resolved.startswith("/private/dev/"):
        raise SystemExit("refusing a device path: %s" % path)


def header(disk_guid, current, backup, first, last, entries_lba, entries_crc):
    fields = struct.pack(
        "<8sIIIIQQQQ16sQIII", b"EFI PART", 0x00010000, 92, 0, 0, current, backup, first,
        last, uuid.UUID(disk_guid).bytes_le, entries_lba, ENTRIES, ENTRY_SIZE, entries_crc)
    crc = zlib.crc32(fields) & 0xFFFFFFFF
    fields = fields[:16] + struct.pack("<I", crc) + fields[20:]
    return fields + b"\0" * (SECTOR - len(fields))


def make(args):
    refuse_device(args.out)
    if os.path.exists(args.out):
        raise SystemExit("refusing to overwrite %s" % args.out)
    if (args.size_mib is None) == (args.size_bytes is None):
        raise SystemExit("give exactly one of --size-mib and --size-bytes")
    size = args.size_bytes if args.size_bytes is not None else args.size_mib * 1024 * 1024
    if size % SECTOR:
        raise SystemExit("the disk size must be a whole number of 512-byte sectors")
    total = size // SECTOR
    first = 2048
    last_usable = total - 1 - 1 - ENTRY_SECTORS
    parts, cursor, seen = [], first, set()
    for spec in args.part:
        fields = spec.split(":")
        if len(fields) < 3:
            raise SystemExit("bad --part %s" % spec)
        kind, guid = fields[0], fields[1]
        size = None if fields[2] == "rest" else int(fields[2])
        rest = fields[3:]
        if rest and rest[0] == "pattern":
            if len(rest) < 2 or not rest[1]:
                raise SystemExit("pattern needs a seed: %s" % spec)
            rest = ["pattern:" + rest[1]] + rest[2:]
        source = rest[0] if rest else ""
        name = rest[1] if len(rest) > 1 else kind
        type_guid = TYPES.get(kind, kind)
        uuid.UUID(type_guid)
        unique = str(uuid.UUID(guid)).upper()
        if unique in seen:
            raise SystemExit("duplicate partition GUID %s inside one disk" % unique)
        seen.add(unique)
        if size is None:
            end_mib = (last_usable + 1) * SECTOR // (1 << 20) * (1 << 20) // SECTOR
            sectors = end_mib - cursor
        else:
            sectors = size * 1024 * 1024 // SECTOR
        start, end = cursor, cursor + sectors - 1
        if end > last_usable:
            raise SystemExit("partition %s does not fit the disk" % unique)
        parts.append((type_guid, unique, start, end, source, name))
        cursor = end + 1
        cursor = (cursor + 2047) // 2048 * 2048
    table = bytearray(ENTRIES * ENTRY_SIZE)
    for i, (type_guid, unique, start, end, _source, name) in enumerate(parts):
        label = name.encode("utf-16-le")[:72]
        struct.pack_into("<16s16sQQQ72s", table, i * ENTRY_SIZE, uuid.UUID(type_guid).bytes_le,
                         uuid.UUID(unique).bytes_le, start, end, 0, label)
    entries_crc = zlib.crc32(bytes(table)) & 0xFFFFFFFF
    with open(args.out, "wb") as disk:
        disk.truncate(total * SECTOR)
        mbr = bytearray(SECTOR)
        struct.pack_into("<B3sB3sII", mbr, 446, 0, b"\x00\x02\x00", 0xEE, b"\xff\xff\xff", 1,
                         min(total - 1, 0xFFFFFFFF))
        mbr[510:512] = b"\x55\xaa"
        disk.seek(0)
        disk.write(bytes(mbr))
        disk.write(header(args.disk_guid, 1, total - 1, first, last_usable, 2, entries_crc))
        disk.write(bytes(table))
        disk.seek((total - 1 - ENTRY_SECTORS) * SECTOR)
        disk.write(bytes(table))
        disk.write(header(args.disk_guid, total - 1, 1, first, last_usable,
                          total - 1 - ENTRY_SECTORS, entries_crc))
        for type_guid, unique, start, end, source, _name in parts:
            length = (end - start + 1) * SECTOR
            disk.seek(start * SECTOR)
            if source.startswith("pattern:"):
                rng = random.Random(source)
                left = length
                while left:
                    chunk = min(left, 1 << 20)
                    disk.write(rng.getrandbits(chunk * 8).to_bytes(chunk, "little"))
                    left -= chunk
            elif source:
                size = os.path.getsize(source)
                if size > length:
                    raise SystemExit("%s (%d bytes) exceeds its partition (%d)" % (source, size, length))
                with open(source, "rb") as data:
                    while True:
                        chunk = data.read(1 << 22)
                        if not chunk:
                            break
                        if chunk.count(0) == len(chunk):
                            disk.seek(len(chunk), os.SEEK_CUR)
                        else:
                            disk.write(chunk)
    print(json.dumps({"image": args.out, "disk_guid": str(uuid.UUID(args.disk_guid)).upper(),
                      "partitions": [{"type": t, "guid": g, "first_lba": s, "last_lba": e,
                                      "source": src.split(":")[0] if src else ""}
                                     for t, g, s, e, src, _n in parts]}))


def read_gpt(path):
    with open(path, "rb") as disk:
        disk.seek(SECTOR)
        raw = disk.read(SECTOR)
        if raw[:8] != b"EFI PART":
            raise SystemExit("%s: no GPT header" % path)
        fields = struct.unpack_from("<8sIIIIQQQQ16sQIII", raw)
        size = fields[2]
        check = bytearray(raw[:size])
        check[16:20] = b"\0\0\0\0"
        if zlib.crc32(bytes(check)) & 0xFFFFFFFF != fields[3]:
            raise SystemExit("%s: GPT header CRC mismatch" % path)
        disk.seek(fields[10] * SECTOR)
        table = disk.read(fields[11] * fields[12])
        if zlib.crc32(table) & 0xFFFFFFFF != fields[13]:
            raise SystemExit("%s: GPT entry CRC mismatch" % path)
        entries = []
        for i in range(fields[11]):
            entry = table[i * fields[12]:(i + 1) * fields[12]]
            type_guid = uuid.UUID(bytes_le=entry[:16])
            if type_guid.int == 0:
                continue
            start, end = struct.unpack_from("<QQ", entry, 32)
            entries.append((str(type_guid).upper(), str(uuid.UUID(bytes_le=entry[16:32])).upper(),
                            start, end))
        return fields, entries


def digest(path, offset, length):
    sha = hashlib.sha256()
    with open(path, "rb") as disk:
        disk.seek(offset)
        left = length
        while left:
            chunk = disk.read(min(left, 1 << 22))
            if not chunk:
                break
            sha.update(chunk)
            left -= len(chunk)
    return sha.hexdigest()


def hash_image(args):
    fields, entries = read_gpt(args.image)
    total = os.path.getsize(args.image) // SECTOR
    print(json.dumps({"area": "primary-gpt", "sha256": digest(args.image, 0, 34 * SECTOR)}))
    print(json.dumps({"area": "backup-gpt", "sha256": digest(args.image, (total - 33) * SECTOR, 33 * SECTOR)}))
    skip = {str(uuid.UUID(g)).upper() for g in args.skip}
    for type_guid, unique, start, end in entries:
        print(json.dumps({"guid": unique, "type": type_guid, "first_lba": start, "last_lba": end,
                          "sha256": "skipped" if unique in skip else
                          digest(args.image, start * SECTOR, (end - start + 1) * SECTOR)}))


def main(argv):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)
    m = sub.add_parser("make")
    m.add_argument("out")
    m.add_argument("--size-mib", type=int)
    m.add_argument("--size-bytes", type=int)
    m.add_argument("--disk-guid", required=True)
    m.add_argument("--part", action="append", default=[])
    h = sub.add_parser("hash")
    h.add_argument("image")
    h.add_argument("--skip", action="append", default=[])
    args = parser.parse_args(argv)
    if args.command == "make":
        make(args)
    else:
        hash_image(args)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
