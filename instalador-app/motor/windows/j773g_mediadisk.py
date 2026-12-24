#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Zero-copy install-media disk for host QEMU runs (files only, never a real disk).

build MEDIA_NTASI OUT_DIR [--disk-guid G] [--part-guid G]
    MEDIA_NTASI is make-install-media.sh's NTASI tree (J773G-MEDIA.TAG and
    media/install*.swm, MEDIA.sha256, MEDIA.info.txt). Writes into OUT_DIR
    (which must not exist):
      media.vmdk      a VMDK descriptor (monolithicFlat) whose FLAT extents
                      stitch the pieces below and the big media files
                      themselves together: those are referenced, never copied;
      media-head.img  protective MBR, primary GPT, the FAT32 reserved area,
                      both FATs, the directories and the small files;
      media-tail.img  backup GPT;
      media-zero.img  sparse zeros (padding to cluster ends, free clusters);
      media.json      the layout: GUIDs, every file's first cluster, sector,
                      size and mtime, the extents.
    The disk holds one GPT Microsoft Basic Data partition with a FAT32 file
    system labelled J773GMEDIA: \\NTASI\\J773G-MEDIA.TAG and \\NTASI\\media\\*,
    each file contiguous. The installer finds it by MEDIA_PARTITION_GUID.
    QEMU must open it read-only (readonly=on), so the media files are never
    written; the extents only ever name files opened for reading.
verify OUT_DIR
    qemu-img info (virtual size), fsck_msdos -n and mdir on a sparse copy of
    the file-system metadata (the big files' clusters left as holes), and
    qemu-img dd reads of the first and last sectors of every file at its
    mapped offset, compared with the file itself; sizes and mtimes must still
    be the ones recorded at build time.

Ways this could fail, written before the code, and the answer:
  - an install.swm part of 4 GiB or more (FAT32 limit): refused;
  - a name that is not 8.3: long-name entries plus a unique short name; a
    name with characters outside a safe set: refused;
  - QEMU's VMDK parser reads only "RW" extent lines and pads a FLAT extent
    past its file's end with zeros: the descriptor declares every extent RW
    (read-only comes from the drive), each file's last cluster is padded by
    that zero fill, and verify reads every file's last sector through QEMU;
  - a path QEMU cannot quote (a double quote or newline): refused;
  - the media changes after the build: verify compares size and mtime;
  - fewer than 65525 clusters (not FAT32 for Windows): refused;
  - an output directory that exists, or a path under /dev: refused.
"""

import argparse
import json
import os
import pathlib
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import uuid

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import j773g_gpt  # noqa: E402

SECTOR = 512
SPC = 64                      # sectors per cluster: 32 KiB clusters
CLUSTER = SPC * SECTOR
PART_LBA = 2048
LABEL = "J773GMEDIA"
BIG = 1 << 20                 # files from this size on are referenced, not copied
FAT32_MIN_CLUSTERS = 65525
FAT32_MAX_FILE = (1 << 32) - 1
STAMP = (2026, 12, 13, 12, 0, 0)
SAFE_NAME = re.compile(r"^[A-Za-z0-9._-]+$")
SHORT_OK = set("ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-")


def refuse_device(path):
    resolved = str(pathlib.Path(path).resolve())
    if resolved.startswith("/dev/") or resolved.startswith("/private/dev/"):
        raise SystemExit("refusing a device path: %s" % path)


def fat_date(y, mo, d):
    return ((y - 1980) << 9) | (mo << 5) | d


def fat_time(h, mi, s):
    return (h << 11) | (mi << 5) | (s // 2)


def split_name(name):
    if name in (".", ".."):
        return name, ""
    if "." in name[1:]:
        base, ext = name.rsplit(".", 1)
    else:
        base, ext = name, ""
    return base, ext


def short_form(name, taken):
    """(11-byte short name, NT case flags, needs_lfn)."""
    base, ext = split_name(name)
    plain = (1 <= len(base) <= 8 and len(ext) <= 3 and name.count(".") <= 1 and
             all(c.upper() in SHORT_OK for c in base + ext))
    if plain:
        flags = 0
        ok = True
        for part, bit in ((base, 0x08), (ext, 0x10)):
            letters = [c for c in part if c.isalpha()]
            if letters and all(c.islower() for c in letters):
                flags |= bit
            elif letters and not all(c.isupper() for c in letters):
                ok = False
        short = (base.upper().ljust(8) + ext.upper().ljust(3)).encode("ascii")
        if ok and short not in taken:
            return short, flags, False
    clean = "".join(c for c in base.upper() if c in SHORT_OK) or "FILE"
    cext = "".join(c for c in ext.upper() if c in SHORT_OK)[:3]
    for n in range(1, 100):
        tail = "~%d" % n
        short = ((clean[:8 - len(tail)] + tail).ljust(8) + cext.ljust(3)).encode("ascii")
        if short not in taken:
            return short, 0, True
    raise SystemExit("no free short name for %s" % name)


def lfn_checksum(short):
    s = 0
    for c in short:
        s = (((s & 1) << 7) + (s >> 1) + c) & 0xFF
    return s


def lfn_entries(name, short):
    units = list(name.encode("utf-16-le"))
    chars = [units[i] | (units[i + 1] << 8) for i in range(0, len(units), 2)]
    chars.append(0)
    while len(chars) % 13:
        chars.append(0xFFFF)
    chunks = [chars[i:i + 13] for i in range(0, len(chars), 13)]
    check = lfn_checksum(short)
    out = []
    for seq, chunk in enumerate(chunks, 1):
        e = bytearray(32)
        e[0] = seq | (0x40 if seq == len(chunks) else 0)
        for i, c in enumerate(chunk[:5]):
            struct.pack_into("<H", e, 1 + 2 * i, c)
        e[11] = 0x0F
        e[13] = check
        for i, c in enumerate(chunk[5:11]):
            struct.pack_into("<H", e, 14 + 2 * i, c)
        for i, c in enumerate(chunk[11:13]):
            struct.pack_into("<H", e, 28 + 2 * i, c)
        out.append(bytes(e))
    return list(reversed(out))


def dir_entry(short, attr, flags, cluster, size):
    e = bytearray(32)
    e[0:11] = short
    e[11] = attr
    e[12] = flags
    date = fat_date(*STAMP[:3])
    time = fat_time(*STAMP[3:])
    struct.pack_into("<HHH", e, 14, time, date, date)
    struct.pack_into("<H", e, 20, cluster >> 16)
    struct.pack_into("<HH", e, 22, time, date)
    struct.pack_into("<H", e, 26, cluster & 0xFFFF)
    struct.pack_into("<I", e, 28, size)
    return bytes(e)


class Node:
    def __init__(self, name, source=None, size=0, is_dir=False):
        self.name, self.source, self.size, self.is_dir = name, source, size, is_dir
        self.children = []
        self.cluster = 0
        self.clusters = 0


def collect(media):
    media = pathlib.Path(media)
    tag = media / "J773G-MEDIA.TAG"
    parts = sorted((media / "media").glob("install*.swm"))
    if not tag.is_file() or not parts:
        raise SystemExit("not an install-media NTASI tree (J773G-MEDIA.TAG, media/install*.swm): %s" % media)
    root = Node("", is_dir=True)
    ntasi = Node("NTASI", is_dir=True)
    sub = Node("media", is_dir=True)
    root.children.append(ntasi)
    ntasi.children.append(Node(tag.name, tag, tag.stat().st_size))
    ntasi.children.append(sub)
    for path in sorted((media / "media").iterdir()):
        if path.name.startswith(".") or not path.is_file():
            continue
        if not SAFE_NAME.match(path.name):
            raise SystemExit("unsafe file name in the media: %r" % path.name)
        size = path.stat().st_size
        if size > FAT32_MAX_FILE:
            raise SystemExit("%s is %d bytes, past the FAT32 file limit" % (path, size))
        if '"' in str(path) or "\n" in str(path):
            raise SystemExit("a path QEMU cannot quote: %r" % str(path))
        sub.children.append(Node(path.name, path, size))
    return root


def walk(node):
    yield node
    for child in node.children:
        yield from walk(child)


def build(args):
    # Absolute paths without resolving symlinks: QEMU reads extent paths
    # relative to the descriptor, and a resolved path may gain spaces.
    out = pathlib.Path(os.path.abspath(args.out))
    refuse_device(out)
    if out.exists():
        raise SystemExit("refusing to overwrite %s" % out)
    if '"' in str(out) or "\n" in str(out):
        raise SystemExit("a path QEMU cannot quote: %r" % str(out))
    root = collect(os.path.abspath(args.media))
    nodes = list(walk(root))
    dirs = [n for n in nodes if n.is_dir]
    files = [n for n in nodes if not n.is_dir]
    small = [f for f in files if f.size < BIG]
    big = [f for f in files if f.size >= BIG]
    cluster = 2
    for d in dirs:                      # one cluster each: 1024 entries
        d.cluster, d.clusters = cluster, 1
        cluster += 1
    for f in small + big:               # every file contiguous, small ones first
        f.clusters = (f.size + CLUSTER - 1) // CLUSTER
        f.cluster = cluster if f.clusters else 0
        cluster += f.clusters
    used = cluster - 2
    total_clusters = used + 32          # a little free space
    if total_clusters < FAT32_MIN_CLUSTERS:
        raise SystemExit("only %d clusters: not FAT32 for Windows" % total_clusters)
    fat_sectors = ((total_clusters + 2) * 4 + SECTOR - 1) // SECTOR
    reserved = 32
    data_abs = PART_LBA + reserved + 2 * fat_sectors
    reserved += (-data_abs) % 2048      # clusters on a 1 MiB grid
    data_rel = reserved + 2 * fat_sectors
    part_sectors = data_rel + total_clusters * SPC
    total = PART_LBA + part_sectors + 33
    total += (-total) % 2048
    last_usable = total - 1 - 1 - j773g_gpt.ENTRY_SECTORS
    if PART_LBA + part_sectors - 1 > last_usable:
        total += 2048
        last_usable = total - 1 - 1 - j773g_gpt.ENTRY_SECTORS

    def lba_of(c):
        return PART_LBA + data_rel + (c - 2) * SPC

    head_end = lba_of(big[0].cluster) if big else lba_of(cluster)
    head = bytearray(head_end * SECTOR)
    disk_guid = str(uuid.UUID(args.disk_guid)) if args.disk_guid else str(uuid.uuid4())
    part_guid = str(uuid.UUID(args.part_guid)) if args.part_guid else str(uuid.uuid4())
    # GPT: one Basic Data partition.
    table = bytearray(j773g_gpt.ENTRIES * j773g_gpt.ENTRY_SIZE)
    struct.pack_into("<16s16sQQQ72s", table, 0, uuid.UUID(j773g_gpt.TYPES["basic"]).bytes_le,
                     uuid.UUID(part_guid).bytes_le, PART_LBA, PART_LBA + part_sectors - 1, 0,
                     "J773G install media".encode("utf-16-le"))
    crc = j773g_gpt.zlib.crc32(bytes(table)) & 0xFFFFFFFF
    mbr = bytearray(SECTOR)
    struct.pack_into("<B3sB3sII", mbr, 446, 0, b"\x00\x02\x00", 0xEE, b"\xff\xff\xff", 1,
                     min(total - 1, 0xFFFFFFFF))
    mbr[510:512] = b"\x55\xaa"
    head[0:SECTOR] = mbr
    head[SECTOR:2 * SECTOR] = j773g_gpt.header(disk_guid, 1, total - 1, PART_LBA, last_usable, 2, crc)
    head[2 * SECTOR:2 * SECTOR + len(table)] = table
    # FAT32 boot sector, FSInfo, backups.
    p0 = PART_LBA * SECTOR
    bs = bytearray(SECTOR)
    bs[0:3] = b"\xEB\x58\x90"
    bs[3:11] = b"MSWIN4.1"
    struct.pack_into("<HBHBHHBHHHII", bs, 11, SECTOR, SPC, reserved, 2, 0, 0, 0xF8, 0, 63, 255,
                     PART_LBA, part_sectors)
    struct.pack_into("<IHHIHH", bs, 36, fat_sectors, 0, 0, 2, 1, 6)
    volume_id = int(uuid.UUID(part_guid).hex[:8], 16)
    struct.pack_into("<BBBI", bs, 64, 0x80, 0, 0x29, volume_id)
    bs[71:82] = LABEL.ljust(11).encode("ascii")
    bs[82:90] = b"FAT32   "
    bs[510:512] = b"\x55\xaa"
    fsinfo = bytearray(SECTOR)
    struct.pack_into("<I", fsinfo, 0, 0x41615252)
    struct.pack_into("<III", fsinfo, 484, 0x61417272, total_clusters - used, cluster)
    struct.pack_into("<I", fsinfo, 508, 0xAA550000)
    for at, blob in ((0, bs), (1, fsinfo), (6, bs), (7, fsinfo)):
        head[p0 + at * SECTOR:p0 + (at + 1) * SECTOR] = blob
    # FATs.
    fat = bytearray(fat_sectors * SECTOR)
    struct.pack_into("<II", fat, 0, 0x0FFFFFF8, 0x0FFFFFFF)
    for n in dirs + files:
        for i in range(n.clusters):
            nxt = n.cluster + i + 1 if i + 1 < n.clusters else 0x0FFFFFFF
            struct.pack_into("<I", fat, (n.cluster + i) * 4, nxt)
    for k in range(2):
        at = p0 + (reserved + k * fat_sectors) * SECTOR
        head[at:at + len(fat)] = fat
    # Directories.
    layout_files = []
    for d in dirs:
        entries = []
        taken = set()
        if d is root:
            entries.append(dir_entry(LABEL.ljust(11).encode("ascii"), 0x08, 0, 0, 0))
        else:
            parent = next(p for p in dirs if d in p.children)
            entries.append(dir_entry(b".          ", 0x10, 0, d.cluster, 0))
            entries.append(dir_entry(b"..         ", 0x10, 0, 0 if parent is root else parent.cluster, 0))
        for child in d.children:
            short, flags, lfn = short_form(child.name, taken)
            taken.add(short)
            if lfn:
                entries.extend(lfn_entries(child.name, short))
            entries.append(dir_entry(short, 0x10 if child.is_dir else 0x20, flags, child.cluster,
                                     0 if child.is_dir else child.size))
        blob = b"".join(entries)
        if len(blob) > CLUSTER:
            raise SystemExit("directory too large")
        at = lba_of(d.cluster) * SECTOR
        head[at:at + len(blob)] = blob
    for f in small:
        if f.clusters:
            at = lba_of(f.cluster) * SECTOR
            head[at:at + f.size] = f.source.read_bytes()
    out.mkdir(parents=True)
    (out / "media-head.img").write_bytes(bytes(head))
    tail = bytes(table) + j773g_gpt.header(disk_guid, total - 1, 1, PART_LBA, last_usable,
                                           total - 1 - j773g_gpt.ENTRY_SECTORS, crc)
    (out / "media-tail.img").write_bytes(tail)
    extents = [(head_end, out / "media-head.img")]
    cursor = head_end
    max_zero = 0
    for f in big:
        first = lba_of(f.cluster)
        if first != cursor:
            raise SystemExit("internal layout error at %s" % f.name)
        extents.append((f.clusters * SPC, pathlib.Path(f.source)))
        cursor += f.clusters * SPC
    zero_run = total - 33 - cursor
    if zero_run < 0:
        raise SystemExit("internal layout error: data past the backup GPT")
    if zero_run:
        extents.append((zero_run, out / "media-zero.img"))
        max_zero = zero_run
    extents.append((33, out / "media-tail.img"))
    with open(out / "media-zero.img", "wb") as z:
        z.truncate(max(max_zero, 1) * SECTOR)
    cylinders = min(total // (16 * 63), 16383)
    lines = ["# Disk DescriptorFile", "version=1", "CID=fffffffe", "parentCID=ffffffff",
             'createType="monolithicFlat"', "", "# Extent description"]
    for sectors, path in extents:
        lines.append('RW %d FLAT "%s" 0' % (sectors, path))
    lines += ["", "# The Disk Data Base", "#DDB", 'ddb.virtualHWVersion = "4"',
              'ddb.geometry.cylinders = "%d"' % cylinders, 'ddb.geometry.heads = "16"',
              'ddb.geometry.sectors = "63"', 'ddb.adapterType = "ide"', ""]
    (out / "media.vmdk").write_text("\n".join(lines))
    for n in files:
        layout_files.append({"path": "/".join(p.name for p in path_to(root, n)[1:]),
                             "source": str(n.source), "size": n.size,
                             "mtime_ns": pathlib.Path(n.source).stat().st_mtime_ns,
                             "cluster": n.cluster, "first_lba": lba_of(n.cluster) if n.clusters else None,
                             "referenced": n in big})
    record = {"schema": "j773g.mediadisk.v1", "disk_guid": disk_guid.upper(), "partition_guid": part_guid.upper(),
              "label": LABEL, "total_sectors": total, "partition_first_lba": PART_LBA,
              "partition_sectors": part_sectors, "reserved_sectors": reserved, "fat_sectors": fat_sectors,
              "sectors_per_cluster": SPC, "clusters": total_clusters, "used_clusters": used,
              "files": layout_files, "extents": [[s, str(p)] for s, p in extents]}
    (out / "media.json").write_text(json.dumps(record, indent=1) + "\n")
    print(json.dumps({"vmdk": str(out / "media.vmdk"), "disk_guid": record["disk_guid"],
                      "partition_guid": record["partition_guid"], "bytes": total * SECTOR}))
    return 0


def path_to(root, target):
    if root is target:
        return [root]
    for child in root.children:
        sub = path_to(child, target)
        if sub:
            return [root] + sub
    return []


def tool(name, env_name):
    found = os.environ.get(env_name) or shutil.which(name) or "/opt/homebrew/bin/" + name
    if not os.path.exists(found):
        raise SystemExit("missing %s" % name)
    return found


def verify(args):
    out = pathlib.Path(args.out)
    record = json.loads((out / "media.json").read_text())
    qemu_img = tool("qemu-img", "QEMU_IMG")
    problems = []
    info = json.loads(subprocess.run([qemu_img, "info", "--output=json", "-f", "vmdk", str(out / "media.vmdk")],
                                     check=True, capture_output=True, text=True).stdout)
    if info.get("virtual-size") != record["total_sectors"] * SECTOR:
        problems.append("virtual size %s != %d" % (info.get("virtual-size"), record["total_sectors"] * SECTOR))
    for f in record["files"]:
        st = os.stat(f["source"])
        if st.st_size != f["size"] or st.st_mtime_ns != f["mtime_ns"]:
            problems.append("%s changed since the build" % f["source"])
    # Metadata: the partition from the head image, the big files' clusters as holes.
    head = (out / "media-head.img").read_bytes()
    with tempfile.TemporaryDirectory(prefix="j773g-mediadisk-") as tmp:
        fs = pathlib.Path(tmp) / "fs.img"
        with open(fs, "wb") as w:
            w.truncate(record["partition_sectors"] * SECTOR)
            w.write(head[record["partition_first_lba"] * SECTOR:])
        fsck = subprocess.run(["/sbin/fsck_msdos", "-n", str(fs)], capture_output=True, text=True)
        text = fsck.stdout + fsck.stderr
        if fsck.returncode != 0 or re.search(r"(?i)\b(fix|correct|invalid|error|lost|cross)", text):
            problems.append("fsck_msdos: rc=%d %s" % (fsck.returncode, text.strip().replace("\n", " | ")))
        listing = subprocess.run([tool("mdir", "MDIR"), "-/", "-b", "-a", "-i", str(fs), "::"],
                                 capture_output=True, text=True, env=dict(os.environ, MTOOLS_SKIP_CHECK="1"))
        listed = {line.strip().lstrip(":").lstrip("/") for line in listing.stdout.splitlines()}
        for f in record["files"]:
            if f["path"] not in listed:
                problems.append("mdir does not list %s (%s)" % (f["path"], sorted(listed)))
        # Every file's first and last sector through QEMU's VMDK driver.
        for f in record["files"]:
            if not f["size"]:
                continue
            last = (f["size"] - 1) // SECTOR
            for index in sorted({0, last}):
                part = pathlib.Path(tmp) / "sector.bin"
                if part.exists():
                    part.unlink()
                # qemu-img dd counts "count" from the start of the input,
                # skipped blocks included.
                at = f["first_lba"] + index
                subprocess.run([qemu_img, "dd", "-f", "vmdk", "-O", "raw", "bs=512",
                                "skip=%d" % at, "count=%d" % (at + 1),
                                "if=%s" % (out / "media.vmdk"), "of=%s" % part],
                               check=True, capture_output=True)
                got = part.read_bytes()[:SECTOR]
                with open(f["source"], "rb") as src:
                    src.seek(index * SECTOR)
                    want = src.read(SECTOR)
                want += b"\0" * (SECTOR - len(want))
                if got != want:
                    problems.append("%s sector %d differs through the VMDK" % (f["path"], index))
    for p in problems:
        print("FAIL " + p)
    print("MEDIADISK_VERIFY=%s files=%d" % ("OK" if not problems else "FAILED", len(record["files"])))
    return 1 if problems else 0


def main(argv):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)
    b = sub.add_parser("build")
    b.add_argument("media")
    b.add_argument("out")
    b.add_argument("--disk-guid")
    b.add_argument("--part-guid")
    v = sub.add_parser("verify")
    v.add_argument("out")
    args = parser.parse_args(argv)
    return build(args) if args.command == "build" else verify(args)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
