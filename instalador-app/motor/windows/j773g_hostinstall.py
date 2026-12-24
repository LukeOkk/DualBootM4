#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Install Windows 11 ARM64 on the whole external disk from macOS (host QEMU/HVF).

The external disk (an NVMe drive on a Thunderbolt/USB4 port, already laid out
as ESP + Microsoft reserved + Microsoft Basic Data by aura's j773g_disk.py
corsair-whole) is handed RAW to QEMU as a USB mass-storage device. QEMU boots
the project WinPE from a disk image that carries the ESP tree and an armed
install.cfg; the install media is a second, read-only virtual disk built
without copying the .swm files (j773g_mediadisk.py). The production
j773g-install.cmd then formats the Windows partition, applies the image,
writes the loader to the external disk's own ESP and leaves its evidence.
Phase 2 (--first-boot) boots the installed Windows in QEMU until
specialize, OOBE and the first logon have run, so the disk reaches the Mac
configured; phase 3 (--verify-boot) boots it once more, as the Mac will, and
reads the evidence its startup task leaves (boot-001).

The disk is chosen ONLY by its NVMe serial number, model and size: never by
a /dev/diskN argument. Without --confirm-serial nothing is written anywhere
(simulation, no root needed). With it (as root, through sudo): the device is
opened once, its identity bound to the IOKit node the serial named (BSD
major/minor), locked against a second run (flock on the character device),
privileges are dropped to the invoking user, and QEMU runs unprivileged with
only the read-write descriptor, which it reopens as /dev/fd/N (QEMU's
-add-fd/fdset cannot take a disk device on macOS: it dups the descriptor and
calls fcntl(F_SETFL), which a disk character device refuses with ENOTTY;
tests/host/qemu-device-fd.py shows both on an attached disk image).

  j773g_hostinstall.py --expect-serial S --expect-model M --expect-size BYTES
                       --esp-tree DIR --media DIR --out DIR
                       --oobe-user NAME --time-zone TZ [--wim-index 3]
                       [--wim-edition Professional] [--aichal force|skip|auto]
                       [--optional-drivers auto|all|none|nic,gpu,audio,wifi,display]
                       [--first-boot|--no-first-boot] [--confirm-serial S]

Test mode (host E2E only): --test-target-image FILE --test-identity JSON stand
in for the device (a regular file, never anything under /dev);
--test-extra-disk usb:FILE (phase 1) / ahci:FILE (both phases) add simulated
disks that must come out unchanged.

Exit codes: 0 ok (simulation passed, or installed and verified);
2 usage; 10-18 identity refused; 20-24 layout refused; 30-33 inputs;
40-43 confirmation, privileges, device changed, device in use by another run;
50-54 phase 1 (51: the installer refused, 52: it failed); 60-62 phase 2
(first boot); 63-64 phase 3 (verification boot: boot-001 evidence); 70
internal error; 71 interrupted by a signal (QEMU stopped before exiting; the
disk is partially written once phase 1 started: lay it out again with
corsair-whole and reinstall).

Ways this could fail, written before the code, and the answer:
  - the serial is absent, appears twice, or the IOKit, system_profiler and
    diskutil views disagree on the disk it names: refused (10-12);
  - the disk is internal, of another model or size, not 512-byte sectors,
    not a whole GPT disk, or holds the running system: refused (13-18);
  - the layout is not exactly ESP + MSR + Basic Data (a disk that still holds
    macOS or data), or the views of it disagree (diskutil, IOKit and, as
    root, the raw GPT with both CRCs): refused (20-22); an ESP that is not
    FAT32 or is labelled J773GESP: refused (23);
  - the device behind /dev/rdiskN changed between the checks and the open:
    the open descriptor's major/minor, size and GPT are compared with what
    was checked (42);
  - a volume of the disk is mounted, so macOS could write it while the guest
    does: unmounted before the open, each partition by its GPT unique GUID
    (never by a disk number that may have moved to another disk); still
    mounted: refused (17);
  - a second run (or a QEMU left behind by a killed one) writes the same disk:
    flock on the read-write descriptor, which QEMU inherits, so the lock
    lives as long as any writer; held elsewhere: refused (43);
  - the run is interrupted (Ctrl-C, SIGTERM, SIGHUP, a closed terminal):
    QEMU is stopped before the tool exits, RESULT says so (71); never a
    QEMU writing the disk with nobody watching;
  - QEMU or the guest hangs: every phase has a deadline, screenshots every
    minute and the serial log show where it stopped; QEMU itself fails to
    start: its exit code and stderr are in the refusal;
  - the installer refuses or fails inside the guest: its own code and
    result.txt are reported (51/52);
  - the guest touched the GPT or the MSR, or no loader reached the external
    disk's ESP: the host re-reads them after the phase (54);
  - the media files are written: the media disk is attached read-only and
    built from files opened only for reading;
  - root-owned leftovers: everything after the open runs as the invoking user;
  - test mode reaches a device: the target image and every extra disk must be
    regular files outside /dev, and test mode refuses to run as root.
"""

import argparse
import errno
import fcntl
import hashlib
import json
import os
import pathlib
import plistlib
import re
import shutil
import signal
import socket
import stat
import struct
import subprocess
import sys
import tempfile
import time
import uuid
import zlib

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(1, str(HERE.parent))
import j773g_gpt  # noqa: E402
import regf  # noqa: E402

SECTOR = 512
TYPE_ESP = "C12A7328-F81F-11D2-BA4B-00A0C93EC93B"
TYPE_MSR = "E3C9E316-0B5C-4DB8-817D-F92DF00215AE"
TYPE_BASIC = "EBD0A0A2-B9E5-4433-87C0-68B6B72699C7"
TYPE_NAMES = {TYPE_ESP: "EFI", TYPE_MSR: "Microsoft Reserved", TYPE_BASIC: "Microsoft Basic Data"}
DKIOCGETBLOCKSIZE = 0x40046418
DKIOCGETBLOCKCOUNT = 0x40086419
BSD_RE = re.compile(r"^disk[0-9]+$")
GUID_RE = re.compile(r"^[0-9A-F]{8}-[0-9A-F]{4}-[0-9A-F]{4}-[0-9A-F]{4}-[0-9A-F]{12}$")
ESP_TREE_SUBSET = ("EFI/BOOT", "EFI/Microsoft", "boot", "sources", "NTASI/J773G-ESP.TAG")
BREW = "/opt/homebrew/bin"


class Refusal(Exception):
    def __init__(self, code, reason):
        super().__init__(reason)
        self.code = code
        self.reason = reason


class Interrupted(Refusal):
    """A signal (Ctrl-C, SIGTERM, SIGHUP) arrived: unwinds to main's handler,
    which records it; Qemu.run stops QEMU on the way out."""
    def __init__(self, signum):
        super().__init__(71, "INTERRUPTED %s" % signal.Signals(signum).name)


STOP_SIGNALS = (signal.SIGINT, signal.SIGTERM, signal.SIGHUP)


def on_stop_signal(signum, _frame):
    raise Interrupted(signum)


def lend_device(fd, uid):
    """Lend the checked device node to the invoking user for the length of this run.

    Measured on the real disk (2026-12-13): macOS re-checks the node's permissions when a
    process opens /dev/fd/N, so QEMU, running as the invoking user, got EACCES reopening a
    descriptor root had opened on root:operator 0640. The owner is changed through the
    descriptor (the node already checked by major/minor, size and GPT, never a path), and a
    root child gives it back as soon as this process ends, however it ends: it waits for
    end-of-file on a pipe whose only writer is this process.
    """
    st = os.fstat(fd)
    r, w = os.pipe()
    pid = os.fork()
    if pid == 0:
        try:
            os.close(w)
            for sig in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
                signal.signal(sig, signal.SIG_IGN)
            while os.read(r, 1):
                pass
        finally:
            try:
                os.fchown(fd, st.st_uid, st.st_gid)
            finally:
                os._exit(0)
    os.close(r)
    os.fchown(fd, uid, -1)
    return w


def open_device(dev, flags, wait=15):
    """open() that waits out EBUSY: macOS re-reads a disk's partition table when a
    writable descriptor of it closes (a run that just ended, the layout tool) and
    the device answers EBUSY meanwhile (measured: tests/host/hostinstall-views.py).
    Whatever opens is still checked against the IOKit node afterwards."""
    deadline = time.time() + wait
    while True:
        try:
            return os.open(dev, flags)
        except OSError as e:
            if e.errno != errno.EBUSY or time.time() > deadline:
                if e.errno == errno.EBUSY:
                    raise Refusal(17, "DEVICE_BUSY %s (something else holds it open)" % dev)
                raise
            time.sleep(0.5)


def regular_file_outside_dev(path, what):
    """A test-mode disk is a regular file, never a device (nor a link to one)."""
    resolved = os.path.realpath(path)
    if resolved.startswith("/dev/") or resolved.startswith("/private/dev/"):
        raise Refusal(2, "%s_IS_A_DEVICE %s" % (what, path))
    try:
        st = os.stat(resolved)
    except OSError as e:
        raise Refusal(2, "%s_MISSING %s (%s)" % (what, path, e.strerror))
    if not stat.S_ISREG(st.st_mode):
        raise Refusal(2, "%s_NOT_A_REGULAR_FILE %s" % (what, path))
    return resolved, st


class Log:
    def __init__(self):
        self.lines = []
        self.path = None

    def __call__(self, message):
        line = "[%s] %s" % (time.strftime("%H:%M:%S"), message)
        print(line, flush=True)
        if self.path:
            with open(self.path, "a") as f:
                f.write(line + "\n")
        else:
            self.lines.append(line)

    def attach(self, path):
        self.path = path
        with open(path, "a") as f:
            f.write("\n".join(self.lines) + ("\n" if self.lines else ""))
        self.lines = []


log = Log()


def run(cmd, **kw):
    kw.setdefault("capture_output", True)
    return subprocess.run([str(c) for c in cmd], **kw)


def find_tool(name, override=None):
    for candidate in (override, os.path.join(BREW, name), shutil.which(name), "/usr/sbin/" + name,
                      "/sbin/" + name, "/usr/bin/" + name):
        if candidate and os.path.isfile(candidate) and os.access(candidate, os.X_OK):
            return candidate
    raise Refusal(30, "TOOL_MISSING %s" % name)


def plist_of(cmd):
    p = run(cmd)
    if p.returncode != 0:
        raise Refusal(12, "COMMAND_FAILED %s: %s" % (" ".join(map(str, cmd)), p.stderr.decode(errors="replace")[:200]))
    return plistlib.loads(p.stdout)


def sha256_bytes(data):
    return hashlib.sha256(data).hexdigest()


# --------------------------------------------------------------- identity

def ioreg_disk(serial):
    """The NVMe controller with this serial, its physical whole-disk IOMedia
    and its partitions, from the IOKit registry."""
    ctrls = plist_of(["/usr/sbin/ioreg", "-r", "-c", "IONVMeController", "-a", "-l"])
    matches = []
    for ctrl in ctrls:
        got = (ctrl.get("Serial Number") or "").strip()
        if got != serial:
            continue
        nodes = []

        def walk(node, depth):
            if node.get("BSD Name"):
                nodes.append((depth, node))
            for child in node.get("IORegistryEntryChildren", []):
                walk(child, depth + 1)
        walk(ctrl, 0)
        wholes = [(d, n) for d, n in nodes if n.get("Whole") is True and n.get("IOObjectClass") == "IOMedia"]
        if not wholes:
            raise Refusal(12, "NO_WHOLE_DISK_UNDER_CONTROLLER")
        depth = min(d for d, _ in wholes)
        top = [n for d, n in wholes if d == depth]
        if len(top) != 1:
            raise Refusal(12, "SEVERAL_WHOLE_DISKS_UNDER_CONTROLLER")
        whole = top[0]
        parts = []
        for _d, n in nodes:
            name = n.get("BSD Name", "")
            if re.fullmatch(re.escape(whole["BSD Name"]) + r"s[0-9]+", name) and n.get("IOObjectClass") == "IOMedia":
                parts.append({"bsd": name, "type": (n.get("Content") or "").upper(), "guid": (n.get("UUID") or "").upper(),
                              "offset": n.get("Base"), "size": n.get("Size"), "open": n.get("Open"),
                              "index": n.get("Partition ID")})
        matches.append({"serial": got, "model": (ctrl.get("Model Number") or "").strip(),
                        "location": ctrl.get("Physical Interconnect Location"),
                        "interconnect": ctrl.get("Physical Interconnect"),
                        "bsd": whole["BSD Name"], "major": whole.get("BSD Major"), "minor": whole.get("BSD Minor"),
                        "size": whole.get("Size"), "block": whole.get("Preferred Block Size"),
                        "open": whole.get("Open"), "partitions": sorted(parts, key=lambda p: p["offset"] or 0)})
    if not matches:
        raise Refusal(10, "SERIAL_NOT_FOUND")
    if len(matches) > 1:
        raise Refusal(11, "SERIAL_AMBIGUOUS")
    return matches[0]


def system_profiler_disk(serial):
    p = run(["/usr/sbin/system_profiler", "SPNVMeDataType", "-json"])
    if p.returncode != 0:
        raise Refusal(12, "SYSTEM_PROFILER_FAILED")
    found = []
    for ctrl in json.loads(p.stdout).get("SPNVMeDataType", []):
        for item in ctrl.get("_items", []):
            if (item.get("device_serial") or "").strip() == serial:
                found.append(item)
    if len(found) != 1:
        raise Refusal(11 if found else 10, "SYSTEM_PROFILER_SERIAL_%s" % ("AMBIGUOUS" if found else "NOT_FOUND"))
    return found[0]


def boot_whole_disks():
    info = plist_of(["/usr/sbin/diskutil", "info", "-plist", "/"])
    disks = set()
    for store in info.get("APFSPhysicalStores", []) or []:
        dev = store.get("APFSPhysicalStore", "")
        disks.add(re.sub(r"s[0-9]+$", "", dev))
    if info.get("ParentWholeDisk"):
        disks.add(info["ParentWholeDisk"])
    return disks


def real_identity(args):
    io = ioreg_disk(args.expect_serial)
    sp = system_profiler_disk(args.expect_serial)
    bsd = io["bsd"]
    if not BSD_RE.match(bsd):
        raise Refusal(12, "BAD_BSD_NAME %r" % bsd)
    if sp.get("bsd_name") != bsd or sp.get("size_in_bytes") != io["size"]:
        raise Refusal(12, "VIEWS_DISAGREE ioreg=%s/%s system_profiler=%s/%s" % (
            bsd, io["size"], sp.get("bsd_name"), sp.get("size_in_bytes")))
    du = plist_of(["/usr/sbin/diskutil", "info", "-plist", "/dev/" + bsd])
    lst = plist_of(["/usr/sbin/diskutil", "list", "-plist", "/dev/" + bsd])
    st = os.stat("/dev/r" + bsd)
    ident = {"mode": "device", "bsd": bsd, "serial": io["serial"], "model": io["model"], "size": io["size"],
             "block": du.get("DeviceBlockSize"), "internal": du.get("Internal"), "whole": du.get("WholeDisk"),
             "media_name": du.get("MediaName"), "bus": du.get("BusProtocol"), "location": io["location"],
             "content": du.get("Content"), "major": io["major"], "minor": io["minor"],
             "rdev": [os.major(st.st_rdev), os.minor(st.st_rdev)], "chr": stat.S_ISCHR(st.st_mode),
             "boot_disks": sorted(boot_whole_disks()), "ioreg_partitions": io["partitions"],
             "diskutil_partitions": [], "mounted": []}
    disks = lst.get("AllDisksAndPartitions", [])
    if len(disks) != 1 or disks[0].get("DeviceIdentifier") != bsd:
        raise Refusal(12, "DISKUTIL_LIST_UNEXPECTED")
    for part in disks[0].get("Partitions", []):
        ident["diskutil_partitions"].append({"bsd": part.get("DeviceIdentifier"), "content": part.get("Content"),
                                             "guid": (part.get("DiskUUID") or "").upper(), "size": part.get("Size")})
        pinfo = plist_of(["/usr/sbin/diskutil", "info", "-plist", part.get("DeviceIdentifier")])
        if pinfo.get("MountPoint"):
            ident["mounted"].append([part.get("DeviceIdentifier"), pinfo.get("MountPoint")])
    return ident


def test_identity(args):
    image = pathlib.Path(args.test_target_image)
    _resolved, st = regular_file_outside_dev(str(image), "TEST_IMAGE")
    fake = json.loads(pathlib.Path(args.test_identity).read_text())
    return {"mode": "test-image", "bsd": "test", "image": os.path.abspath(str(image)), "serial": fake["serial"],
            "model": fake["model"], "size": fake["size"], "block": fake.get("block_size", 512),
            "internal": fake.get("internal", False), "whole": True, "media_name": fake["model"],
            "bus": fake.get("bus", "PCI-Express"), "location": "External" if not fake.get("internal") else "Internal",
            "content": "GUID_partition_scheme", "file_size": st.st_size, "boot_disks": [], "mounted": [],
            "ioreg_partitions": None, "diskutil_partitions": None}


def check_identity(args, ident):
    if ident["serial"] != args.expect_serial:
        raise Refusal(10, "SERIAL_MISMATCH")
    if ident["internal"] or ident["location"] != "External":
        raise Refusal(13, "INTERNAL_DISK")
    if ident["model"] != args.expect_model or ident["media_name"] != args.expect_model:
        raise Refusal(14, "MODEL_MISMATCH %r/%r" % (ident["model"], ident["media_name"]))
    if ident["size"] != args.expect_size:
        raise Refusal(15, "SIZE_MISMATCH %s" % ident["size"])
    if ident.get("file_size") not in (None, args.expect_size):
        raise Refusal(15, "TEST_IMAGE_SIZE_MISMATCH %s" % ident["file_size"])
    if ident["block"] != SECTOR:
        raise Refusal(16, "BLOCK_SIZE_%s" % ident["block"])
    if not ident["whole"] or ident["content"] != "GUID_partition_scheme":
        raise Refusal(18, "NOT_A_WHOLE_GPT_DISK")
    if ident["bsd"] in ident["boot_disks"]:
        raise Refusal(17, "HOLDS_THE_RUNNING_SYSTEM")
    if ident["mode"] == "device":
        if not ident["chr"] or ident["rdev"] != [ident["major"], ident["minor"]]:
            raise Refusal(12, "DEVICE_NODE_DISAGREES %s %s/%s" % (ident["rdev"], ident["major"], ident["minor"]))


# ------------------------------------------------------------------ GPT

def read_gpt(pread, total):
    """Primary and backup GPT, both CRC-checked and consistent."""
    def header_at(lba):
        raw = pread(lba * SECTOR, SECTOR)
        if raw[:8] != b"EFI PART":
            raise Refusal(21, "NO_GPT_HEADER_AT_%d" % lba)
        f = struct.unpack_from("<8sIIIIQQQQ16sQIII", raw)
        check = bytearray(raw[:f[2]])
        check[16:20] = b"\0\0\0\0"
        if zlib.crc32(bytes(check)) & 0xFFFFFFFF != f[3]:
            raise Refusal(21, "GPT_HEADER_CRC_AT_%d" % lba)
        table_bytes = f[11] * f[12]
        table = pread(f[10] * SECTOR, (table_bytes + SECTOR - 1) // SECTOR * SECTOR)[:table_bytes]
        if zlib.crc32(table) & 0xFFFFFFFF != f[13]:
            raise Refusal(21, "GPT_ENTRIES_CRC_AT_%d" % lba)
        return f, table
    primary, table = header_at(1)
    if primary[5] != 1 or primary[6] != total - 1:
        raise Refusal(21, "GPT_HEADER_LOCATIONS %d/%d" % (primary[5], primary[6]))
    backup, backup_table = header_at(total - 1)
    if backup_table != table or backup[9] != primary[9]:
        raise Refusal(21, "GPT_BACKUP_DIFFERS")
    parts = []
    for i in range(primary[11]):
        e = table[i * primary[12]:(i + 1) * primary[12]]
        t = uuid.UUID(bytes_le=e[:16])
        if t.int == 0:
            continue
        first, last, attrs = struct.unpack_from("<QQQ", e, 32)
        parts.append({"index": i + 1, "type": str(t).upper(), "guid": str(uuid.UUID(bytes_le=e[16:32])).upper(),
                      "first_lba": first, "last_lba": last, "offset": first * SECTOR,
                      "size": (last - first + 1) * SECTOR, "attrs": attrs,
                      "name": e[56:128].decode("utf-16-le", "replace").rstrip("\0")})
    parts.sort(key=lambda p: p["first_lba"])
    return {"disk_guid": str(uuid.UUID(bytes_le=primary[9])).upper(), "partitions": parts,
            "first_usable": primary[7], "last_usable": primary[8],
            "primary_sha256": sha256_bytes(pread(0, 34 * SECTOR)),
            "backup_sha256": sha256_bytes(pread((total - 33) * SECTOR, 33 * SECTOR))}


def whole_disk_layout(parts, min_bytes):
    types = [p["type"] for p in parts]
    if types != [TYPE_ESP, TYPE_MSR, TYPE_BASIC]:
        raise Refusal(20, "NOT_WHOLE_DISK [%s]" % ", ".join(TYPE_NAMES.get(t, t) for t in types))
    esp, msr, basic = parts
    for p in parts:
        if not GUID_RE.match(p["guid"]):
            raise Refusal(21, "BAD_PARTITION_GUID %r" % p["guid"])
    if esp["size"] < (100 << 20):
        raise Refusal(23, "BOOT_ESP_TOO_SMALL")
    if basic["size"] < min_bytes:
        raise Refusal(24, "TARGET_TOO_SMALL")
    return {"esp": esp, "msr": msr, "target": basic}


def views_agree(layout, ident):
    """diskutil and IOKit describe the same three partitions as the GPT."""
    want = [(p["guid"], p["size"]) for p in (layout["esp"], layout["msr"], layout["target"])]
    if ident.get("ioreg_partitions") is not None:
        io = [(p["guid"], p["size"]) for p in ident["ioreg_partitions"]]
        io_types = [p["type"] for p in ident["ioreg_partitions"]]
        if io != want or io_types != [TYPE_ESP, TYPE_MSR, TYPE_BASIC]:
            raise Refusal(22, "IOKIT_LAYOUT_DIFFERS %s" % ident["ioreg_partitions"])
    if ident.get("diskutil_partitions") is not None:
        # diskutil names known types ("EFI", "Microsoft Reserved", "Microsoft Basic Data")
        # and prints the type GUID for others: accept either spelling.
        names = {v.upper(): k for k, v in TYPE_NAMES.items()}
        du = [(p["guid"], p["size"]) for p in ident["diskutil_partitions"]]
        contents = [names.get((p["content"] or "").upper(), (p["content"] or "").upper())
                    for p in ident["diskutil_partitions"]]
        if du != want or contents != [TYPE_ESP, TYPE_MSR, TYPE_BASIC]:
            raise Refusal(22, "DISKUTIL_LAYOUT_DIFFERS %s" % ident["diskutil_partitions"])


def layout_from_views(ident):
    """Before root: the layout from IOKit (types, GUIDs, offsets)."""
    parts = []
    for p in ident["ioreg_partitions"]:
        parts.append({"type": p["type"], "guid": p["guid"], "offset": p["offset"], "size": p["size"],
                      "first_lba": (p["offset"] or 0) // SECTOR})
    return parts


def fat_boot_sector(pread, offset):
    raw = pread(offset, SECTOR)
    if raw[510:512] != b"\x55\xaa" or raw[82:87] != b"FAT32":
        return None
    return raw[71:82].decode("ascii", "replace").rstrip()


# ----------------------------------------------------------------- inputs

def check_inputs(args, tools):
    esp = pathlib.Path(args.esp_tree)
    for rel in ESP_TREE_SUBSET + ("MANIFEST.sha256", "MANIFEST.json", "EFI/Microsoft/Boot/BCD", "sources/boot.wim"):
        if not (esp / rel).exists():
            raise Refusal(30, "ESP_TREE_INCOMPLETE %s" % rel)
    p = run([sys.executable, "-IB", HERE / "j773g_esp_manifest.py", "check", esp])
    if p.returncode != 0:
        raise Refusal(31, "ESP_TREE_MANIFEST %s" % p.stdout.decode(errors="replace")[-300:])
    manifest = json.loads((esp / "MANIFEST.json").read_text())
    media = pathlib.Path(args.media)
    swm = sorted((media / "media").glob("install*.swm"))
    if not (media / "J773G-MEDIA.TAG").is_file() or not swm:
        raise Refusal(30, "MEDIA_INCOMPLETE %s" % media)
    info = run([tools["wimlib-imagex"], "info", swm[0], str(args.wim_index)])
    text = info.stdout.decode(errors="replace")
    if info.returncode != 0:
        raise Refusal(32, "MEDIA_INDEX_ABSENT %d" % args.wim_index)
    fields = dict((k.strip(), v.strip()) for k, v in re.findall(r"^([^:\n]+):(.*)$", text, re.MULTILINE))
    if fields.get("Architecture") != "ARM64":
        raise Refusal(32, "MEDIA_NOT_ARM64 %s" % fields.get("Architecture"))
    if args.wim_edition and fields.get("Edition ID") != args.wim_edition:
        raise Refusal(32, "MEDIA_EDITION %s" % fields.get("Edition ID"))
    # The time zone must exist in the image the answer file will name it in.
    with tempfile.TemporaryDirectory(prefix="j773g-tz-") as tmp:
        ex = run([tools["wimlib-imagex"], "extract", swm[0], str(args.wim_index),
                  "/Windows/System32/config/SOFTWARE", "--ref=%s" % (media / "media" / "install*.swm"),
                  "--dest-dir=%s" % tmp, "--no-acls", "--nullglob"])
        hive = pathlib.Path(tmp) / "SOFTWARE"
        if ex.returncode != 0 or not hive.is_file():
            raise Refusal(32, "MEDIA_SOFTWARE_HIVE %s" % ex.stderr.decode(errors="replace")[-200:])
        key = "\\Microsoft\\Windows NT\\CurrentVersion\\Time Zones\\%s" % args.time_zone
        try:
            software = regf.Colmena(hive.read_bytes())
            tz = software.texto(key, "Std")
            edition = software.texto("\\Microsoft\\Windows NT\\CurrentVersion", "EditionID") or ""
        except regf.ErrorRegf as e:
            raise Refusal(32, "MEDIA_SOFTWARE_HIVE %s" % e)
        if not tz:
            raise Refusal(32, "TIME_ZONE_UNKNOWN %s" % args.time_zone)
    return {"esp_build": manifest.get("build"), "esp_manifest_sha256": hashlib.sha256(
                (esp / "MANIFEST.sha256").read_bytes()).hexdigest(),
            "media_parts": [str(p) for p in swm], "wim_name": fields.get("Name"),
            "wim_edition": fields.get("Edition ID"), "wim_build": fields.get("Build"),
            "time_zone_std": tz.strip(), "hive_edition": edition.strip()}


OPTIONAL_DRIVER_NAMES = ("nic", "gpu", "audio", "wifi", "display")


def optional_drivers(value):
    """The same closed list j773g-install.cmd accepts (it refuses anything else
    with BAD_OPTIONAL_DRIVERS before writing): refused here, before QEMU starts."""
    words = value.lower().split(",")
    if value.lower() in ("auto", "all", "none") or (value and all(w in OPTIONAL_DRIVER_NAMES for w in words)):
        return value.lower()
    raise argparse.ArgumentTypeError("auto, all, none or a comma list of %s" % " ".join(OPTIONAL_DRIVER_NAMES))


def install_cfg(args, plan):
    lines = ["# written by j773g_hostinstall.py (host QEMU run)",
             "J773G_INSTALL=1",
             "TARGET_PARTITION_GUID=%s" % plan["target"]["guid"],
             "BOOT_ESP_PARTITION_GUID=%s" % plan["esp"]["guid"],
             "ESP_PARTITION_GUID=%s" % plan["virtual_esp_guid"],
             "MEDIA_PARTITION_GUID=%s" % plan["media_guid"],
             "CONFIRM=INSTALL-%s" % plan["target"]["guid"],
             "TARGET_BUS=usb",
             "WIM_INDEX=%d" % args.wim_index]
    if args.wim_edition:
        lines.append("WIM_EDITION=%s" % args.wim_edition)
    lines += ["FORMAT_TARGET=YES", "MIN_TARGET_GB=%d" % args.min_target_gb, "OOBE=unattended",
              "OOBE_USER=%s" % args.oobe_user, "TIME_ZONE=%s" % args.time_zone,
              "COMPUTER_NAME=%s" % args.computer_name, "AICHAL=%s" % args.aichal,
              "FIRSTLOGON_END=%s" % ("shutdown" if args.first_boot else "none"),
              "OPTIONAL_DRIVERS=%s" % args.optional_drivers]
    return "\r\n".join(lines) + "\r\n"


# --------------------------------------------------------------- images

def build_virtual_esp(args, tools, out, cfg_text, esp_guid):
    """A GPT disk image with one FAT32 ESP labelled J773GESP: the WinPE files
    of the ESP tree, the armed install.cfg and winpe.cfg."""
    img = out / "virtual-esp.img"
    size_mib = 1024
    run([sys.executable, "-IB", HERE / "j773g_gpt.py", "make", img, "--size-mib", str(size_mib + 2),
         "--disk-guid", str(uuid.uuid4()), "--part", "esp:%s:%d" % (esp_guid, size_mib)], check=True)
    at = "%s@@1M" % img
    env = dict(os.environ, MTOOLS_SKIP_CHECK="1")
    run([tools["mformat"], "-i", at, "-T", str(size_mib * 2048), "-F", "-v", "J773GESP", "::"], check=True, env=env)
    tree = pathlib.Path(args.esp_tree)
    run([tools["mmd"], "-i", at, "::/EFI", "::/NTASI", "::/NTASI/j773g"], check=True, env=env)
    for rel in ESP_TREE_SUBSET:
        src = tree / rel
        dest = "::/" + rel.rsplit("/", 1)[0] + "/" if "/" in rel else "::/"
        run([tools["mcopy"], "-s", "-i", at, src, dest], check=True, env=env)
    for name, text in (("install.cfg", cfg_text),
                       ("winpe.cfg", "END_ACTION=shutdown\r\nESP_PARTITION_GUID=%s\r\n" % esp_guid)):
        tmp = out / ("." + name)
        tmp.write_bytes(text.encode("ascii"))
        run([tools["mcopy"], "-i", at, tmp, "::/NTASI/j773g/" + name], check=True, env=env)
        tmp.unlink()
    listing = run([tools["mdir"], "-/", "-b", "-i", at, "::"], env=env).stdout.decode(errors="replace")
    for need in ("NTASI/j773g/install.cfg", "sources/boot.wim", "EFI/BOOT/BOOTAA64.EFI", "EFI/Microsoft/Boot/BCD"):
        if need.lower() not in listing.lower():
            raise Refusal(30, "VIRTUAL_ESP_MISSING %s" % need)
    return img


def esp_get(tools, img, offset, path, dest):
    env = dict(os.environ, MTOOLS_SKIP_CHECK="1")
    return run([tools["mcopy"], "-s", "-n", "-i", "%s@@%d" % (img, offset), "::/" + path, dest], env=env).returncode == 0


def esp_list(tools, img, offset):
    env = dict(os.environ, MTOOLS_SKIP_CHECK="1")
    p = run([tools["mdir"], "-/", "-b", "-a", "-i", "%s@@%d" % (img, offset), "::"], env=env)
    return p.stdout.decode(errors="replace")


# ------------------------------------------------------------------ QEMU

class Qemu:
    def __init__(self, args, out, name):
        self.args, self.out, self.name = args, out, name
        self.mon_dir = tempfile.mkdtemp(prefix="j773g-qmon-", dir="/tmp")
        self.mon = os.path.join(self.mon_dir, "m")

    def hmp(self, command):
        try:
            with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
                s.settimeout(5)
                s.connect(self.mon)
                time.sleep(0.2)
                s.recv(65536)
                s.sendall((command + "\n").encode())
                time.sleep(0.5)
        except OSError:
            pass

    def shot(self, label):
        path = self.out / "logs" / ("%s-shot-%s.png" % (self.name, label))
        self.hmp('screendump "%s" -f png' % path)

    def run(self, extra, timeout, pass_fds=(), reboot=False):
        cmd = [self.args.qemu, "-machine", "virt,gic-version=3,its=off", "-accel", "hvf", "-cpu", "host",
               "-smp", str(self.args.smp), "-m", str(self.args.ram), "-bios", self.args.firmware,
               "-smbios", "type=1,manufacturer=QEMU,product=AuroraJ773gHostInstall",
               "-device", "ramfb", "-device", "qemu-xhci,id=xhci,p2=8,p3=8"] + extra + [
               "-monitor", "unix:%s,server,nowait" % self.mon, "-nic", "none",
               "-serial", "file:%s" % (self.out / "logs" / ("%s-serial.log" % self.name)),
               "-display", "none"]
        if not reboot:
            cmd.append("-no-reboot")
        (self.out / "logs" / ("%s-qemu-command.txt" % self.name)).write_text(
            "\n".join(str(c) for c in cmd) + "\n")
        log("QEMU %s: timeout %ds" % (self.name, timeout))
        start = time.time()
        stderr_path = self.out / "logs" / ("%s-qemu-stderr.log" % self.name)
        stderr = open(stderr_path, "wb")
        proc = subprocess.Popen([str(c) for c in cmd], stdin=subprocess.DEVNULL, stdout=stderr, stderr=stderr,
                                pass_fds=tuple(pass_fds))
        shots, next_shot, timed_out = 0, start + 20, False
        try:
            while proc.poll() is None:
                now = time.time()
                if now - start > timeout:
                    timed_out = True
                    self.shot("timeout")
                    proc.terminate()
                    try:
                        proc.wait(30)
                    except subprocess.TimeoutExpired:
                        proc.kill()
                    break
                if now >= next_shot:
                    shots += 1
                    self.shot("%03d" % shots)
                    next_shot = now + 60
                time.sleep(2)
        finally:
            # Leaving early (a signal, an error): QEMU must not outlive this run and
            # keep writing the disk unwatched. Signals wait until it is stopped.
            old = signal.pthread_sigmask(signal.SIG_BLOCK, STOP_SIGNALS)
            try:
                if proc.poll() is None:
                    log("QEMU %s: stopping it (the run is ending early)" % self.name)
                    proc.terminate()
                    try:
                        proc.wait(30)
                    except subprocess.TimeoutExpired:
                        proc.kill()
                        proc.wait()
                stderr.close()
                shutil.rmtree(self.mon_dir, ignore_errors=True)
            finally:
                signal.pthread_sigmask(signal.SIG_SETMASK, old)
        rc = proc.wait()
        elapsed = int(time.time() - start)
        tail = stderr_path.read_bytes()[-400:].decode(errors="replace").strip().replace("\n", " | ")
        log("QEMU %s: exit %s after %ds, timed_out=%d, screenshots=%d" % (self.name, rc, elapsed, timed_out, shots))
        return {"rc": rc, "elapsed": elapsed, "timed_out": timed_out, "stderr_tail": tail}


def kv_file(path):
    out = {}
    if path and os.path.exists(path):
        for line in pathlib.Path(path).read_text(errors="replace").splitlines():
            if "=" in line:
                k, v = line.split("=", 1)
                out[k.strip()] = v.strip()
    return out


# ------------------------------------------------------------------ main

def parse(argv):
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--expect-serial", required=True)
    p.add_argument("--expect-model", required=True)
    p.add_argument("--expect-size", required=True, type=int)
    p.add_argument("--confirm-serial")
    p.add_argument("--esp-tree", required=True)
    p.add_argument("--media", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--wim-index", type=int, default=3)
    p.add_argument("--wim-edition", default="Professional")
    p.add_argument("--oobe-user", required=True)
    p.add_argument("--time-zone", required=True)
    p.add_argument("--computer-name", default="J773G-WIN")
    p.add_argument("--aichal", choices=("force", "skip", "auto"), default="force")
    p.add_argument("--optional-drivers", type=optional_drivers, default="auto",
                   help="OPTIONAL_DRIVERS for j773g-install.cmd: auto (nic,gpu,wifi,display), all, none "
                        "or a comma list of nic gpu audio wifi display")
    p.add_argument("--min-target-gb", type=int, default=64)
    p.add_argument("--expect-layout-env")
    p.add_argument("--first-boot", dest="first_boot", action="store_true", default=True)
    p.add_argument("--no-first-boot", dest="first_boot", action="store_false")
    p.add_argument("--qemu", default=os.path.join(BREW, "qemu-system-aarch64"))
    p.add_argument("--firmware", default="/opt/homebrew/share/qemu/edk2-aarch64-code.fd")
    p.add_argument("--ram", type=int, default=4096)
    p.add_argument("--smp", type=int, default=4)
    p.add_argument("--install-timeout", type=int, default=4 * 3600)
    p.add_argument("--first-boot-timeout", type=int, default=2 * 3600)
    p.add_argument("--verify-boot", dest="verify_boot", action="store_true", default=True)
    p.add_argument("--no-verify-boot", dest="verify_boot", action="store_false")
    p.add_argument("--verify-boot-timeout", type=int, default=1800)
    p.add_argument("--keep-images", action="store_true")
    p.add_argument("--test-target-image")
    p.add_argument("--test-identity")
    p.add_argument("--test-extra-disk", action="append", default=[])
    args = p.parse_args(argv)
    if bool(args.test_target_image) != bool(args.test_identity):
        p.error("--test-target-image and --test-identity go together")
    for extra in args.test_extra_disk:
        if not args.test_target_image or not re.match(r"^(usb|ahci):.+", extra):
            p.error("--test-extra-disk is test mode only: usb:FILE or ahci:FILE")
    if any(a.startswith("/dev/") for a in argv if not a.startswith("--")):
        p.error("a device path is never an argument: the disk is chosen by its serial number")
    return args


def main(argv):
    args = parse(argv)
    test = bool(args.test_target_image)
    out = pathlib.Path(os.path.abspath(args.out))
    result = {"phase": "checks", "exit": None}
    fds = []
    for sig in STOP_SIGNALS:
        signal.signal(sig, on_stop_signal)
    try:
        if out.exists():
            raise Refusal(2, "OUT_EXISTS %s" % out)
        if test:
            # Test mode stands images in for the device: never as root, never a device.
            if os.geteuid() == 0:
                raise Refusal(2, "TEST_MODE_AS_ROOT")
            for spec in args.test_extra_disk:
                regular_file_outside_dev(spec.split(":", 1)[1], "TEST_EXTRA_DISK")
        tools = {name: find_tool(name) for name in ("qemu-img", "wimlib-imagex", "mformat", "mcopy",
                                                    "mdir", "mmd")}
        for path, what in ((args.qemu, "qemu"), (args.firmware, "firmware")):
            if not os.path.isfile(path):
                raise Refusal(30, "MISSING_%s %s" % (what.upper(), path))
        ident = test_identity(args) if test else real_identity(args)
        log("disk: %s serial=%s model=%r size=%s block=%s bus=%s location=%s" % (
            ident.get("image", "/dev/" + ident["bsd"]), ident["serial"], ident["model"], ident["size"],
            ident["block"], ident["bus"], ident["location"]))
        check_identity(args, ident)
        root = os.geteuid() == 0
        if test:
            pread_fd = os.open(ident["image"], os.O_RDONLY)
            fds.append(pread_fd)
        elif root:
            pread_fd = os.open("/dev/r" + ident["bsd"], os.O_RDONLY)
            fds.append(pread_fd)
        else:
            pread_fd = None

        def pread(offset, length):
            return os.pread(pread_fd, length, offset)
        total = args.expect_size // SECTOR
        if pread_fd is not None:
            gpt = read_gpt(pread, total)
            layout = whole_disk_layout(gpt["partitions"], args.min_target_gb << 30)
            label = fat_boot_sector(pread, layout["esp"]["offset"])
            if label is None:
                raise Refusal(23, "BOOT_ESP_NOT_FAT32")
            if label.upper() == "J773GESP":
                raise Refusal(23, "BOOT_ESP_LABEL_RESERVED")
            if not test:
                views_agree(layout, ident)
        else:
            gpt = None
            layout = whole_disk_layout(layout_from_views(ident), args.min_target_gb << 30)
            views_agree(layout, ident)
            label = None
        if args.expect_layout_env:
            # The PARTUUIDs aura's corsair-whole apply wrote for this disk.
            env = kv_file(args.expect_layout_env)
            want = {"CORSAIR_SERIAL": args.expect_serial, "CORSAIR_ESP_PARTUUID": layout["esp"]["guid"],
                    "CORSAIR_MSR_PARTUUID": layout["msr"]["guid"],
                    "CORSAIR_WINDOWS_PARTUUID": layout["target"]["guid"]}
            if gpt:
                want["CORSAIR_DISK_GUID"] = gpt["disk_guid"]
            bad = {k: [env.get(k), v] for k, v in want.items() if (env.get(k) or "").upper() != v.upper()}
            if bad:
                raise Refusal(22, "NOT_THE_LAYOUT_CORSAIR_WHOLE_WROTE %s" % bad)
            log("layout matches %s" % args.expect_layout_env)
        log("layout: ESP %s (%d MiB, FAT32 label %r), MSR %s (%d MiB), Windows %s (%d GiB)%s" % (
            layout["esp"]["guid"], layout["esp"]["size"] >> 20, label, layout["msr"]["guid"],
            layout["msr"]["size"] >> 20, layout["target"]["guid"], layout["target"]["size"] >> 30,
            "" if gpt else " [IOKit/diskutil view; the raw GPT is read as root]"))
        inputs = check_inputs(args, tools)
        log("inputs: ESP tree %s; media %s %s (%s), time zone %r -> %r" % (
            inputs["esp_build"], inputs["wim_name"], inputs["wim_edition"], inputs["wim_build"], args.time_zone,
            inputs["time_zone_std"]))
        plan = {"esp": layout["esp"], "msr": layout["msr"], "target": layout["target"],
                "virtual_esp_guid": str(uuid.uuid4()).upper(), "media_guid": str(uuid.uuid4()).upper()}
        cfg = install_cfg(args, plan)
        if not args.confirm_serial:
            print("\n== install.cfg the run would hand to the WinPE ==\n" + cfg.replace("\r\n", "\n"))
            print("SIMULATION OK: nothing was written. To install (erases %s's Windows partition and ESP):\n"
                  "  sudo <this script> --confirm-serial %s" % (ident["serial"], ident["serial"]))
            result["exit"] = 0
            return 0
        # ---------------------------------------------------- execution
        if args.confirm_serial != args.expect_serial or args.confirm_serial != ident["serial"]:
            raise Refusal(40, "CONFIRM_SERIAL_MISMATCH")
        uid = gid = None
        if not test:
            if not root:
                raise Refusal(41, "NOT_ROOT (run through sudo)")
            if not os.environ.get("SUDO_UID") or os.environ.get("SUDO_UID") == "0":
                raise Refusal(41, "NO_SUDO_USER (QEMU runs as the invoking user)")
            uid, gid = int(os.environ["SUDO_UID"]), int(os.environ["SUDO_GID"])
            if ident["mounted"]:
                # Each mounted partition by its GPT unique GUID: diskutil resolves it to
                # whatever disk carries that partition now, so a disk number that moved
                # to another disk in the meantime is never unmounted.
                guids = {p["bsd"]: p["guid"] for p in ident["diskutil_partitions"]}
                for part, where in ident["mounted"]:
                    guid = guids.get(part, "")
                    if not GUID_RE.match(guid):
                        raise Refusal(17, "MOUNTED_WITHOUT_PARTITION_GUID %s %s" % (part, where))
                    log("unmounting %s (%s, partition %s)" % (where, part, guid))
                    run(["/usr/sbin/diskutil", "unmount", guid])
                again = real_identity(args)
                if again["mounted"] or again["bsd"] != ident["bsd"]:
                    raise Refusal(17, "STILL_MOUNTED %s" % again["mounted"])
            dev = "/dev/r" + ident["bsd"]
        else:
            dev = ident["image"]
        fd_ro = open_device(dev, os.O_RDONLY)
        fds.append(fd_ro)
        fd_rw = open_device(dev, os.O_RDWR)
        fds.append(fd_rw)
        # One writer at a time: the lock lives on the read-write descriptor, which QEMU
        # inherits, so it holds while any QEMU of this run is alive (even if this tool
        # was killed). Measured: flock on a disk character device excludes a second open.
        try:
            fcntl.flock(fd_rw, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as e:
            if e.errno in (errno.EWOULDBLOCK, errno.EAGAIN):
                raise Refusal(43, "DEVICE_IN_USE (another install, or its QEMU, holds %s)" % dev)
            log("warning: no lock on %s (%s): nothing stops a second run" % (dev, e.strerror))
        for fd in (fd_ro, fd_rw):
            st = os.fstat(fd)
            if not test:
                if not stat.S_ISCHR(st.st_mode) or [os.major(st.st_rdev), os.minor(st.st_rdev)] != [
                        ident["major"], ident["minor"]]:
                    raise Refusal(42, "DEVICE_CHANGED (major/minor)")
                buf = bytearray(8)
                fcntl.ioctl(fd, DKIOCGETBLOCKCOUNT, buf)
                count = struct.unpack("<Q", bytes(buf))[0]
                buf4 = bytearray(4)
                fcntl.ioctl(fd, DKIOCGETBLOCKSIZE, buf4)
                bsize = struct.unpack("<I", bytes(buf4))[0]
                if bsize != SECTOR or count * bsize != args.expect_size:
                    raise Refusal(42, "DEVICE_CHANGED (size %d x %d)" % (count, bsize))
            elif not stat.S_ISREG(st.st_mode) or st.st_size != args.expect_size:
                raise Refusal(42, "TEST_IMAGE_CHANGED")

        def pread_ro(offset, length):
            return os.pread(fd_ro, length, offset)
        gpt_open = read_gpt(pread_ro, total)
        if [(p["guid"], p["type"], p["first_lba"], p["last_lba"]) for p in gpt_open["partitions"]] != [
                (p["guid"], p["type"], p["first_lba"], p["last_lba"]) for p in (gpt or gpt_open)["partitions"]]:
            raise Refusal(42, "DEVICE_CHANGED (GPT)")
        layout = whole_disk_layout(gpt_open["partitions"], args.min_target_gb << 30)
        if (layout["esp"]["guid"], layout["target"]["guid"]) != (plan["esp"]["guid"], plan["target"]["guid"]):
            raise Refusal(42, "DEVICE_CHANGED (GUIDs)")
        if uid is not None:
            lend_device(fd_rw, uid)
            os.setgroups([])
            os.setgid(gid)
            os.setuid(uid)
            if os.geteuid() == 0 or os.getuid() == 0:
                raise Refusal(41, "PRIVILEGE_DROP_FAILED")
        out.mkdir(parents=True)
        (out / "logs").mkdir()
        log.attach(out / "run.log")
        log("privileges: running as uid %d with the disk's descriptors (read-only for the host checks, "
            "read-write for QEMU, locked)" % os.getuid())
        (out / "plan.json").write_text(json.dumps({"identity": ident, "layout": layout, "inputs": inputs,
                                                   "virtual_esp_guid": plan["virtual_esp_guid"],
                                                   "media_guid": plan["media_guid"]}, indent=1, default=str))
        (out / "install.cfg").write_bytes(cfg.encode("ascii"))
        esp_img = build_virtual_esp(args, tools, out, cfg, plan["virtual_esp_guid"])
        media_dir = out / "media-disk"
        run([sys.executable, "-IB", HERE / "j773g_mediadisk.py", "build", args.media, media_dir,
             "--part-guid", plan["media_guid"]], check=True)
        verify = run([sys.executable, "-IB", HERE / "j773g_mediadisk.py", "verify", media_dir])
        (out / "logs" / "media-verify.txt").write_bytes(verify.stdout + verify.stderr)
        if verify.returncode != 0:
            raise Refusal(33, "MEDIA_DISK_VERIFY")
        before = {"primary": gpt_open["primary_sha256"], "backup": gpt_open["backup_sha256"],
                  "msr": sha256_bytes(pread_ro(layout["msr"]["offset"], layout["msr"]["size"]))}
        extras = []
        for i, spec in enumerate(args.test_extra_disk):
            bus, path = spec.split(":", 1)
            extras.append((bus, regular_file_outside_dev(path, "TEST_EXTRA_DISK")[0], "x%d" % i))

        def disk_args(phase):
            a = []
            if phase == 1:
                a += ["-drive", "if=none,id=esp,format=raw,file=%s,file.locking=off" % esp_img,
                      "-device", "usb-storage,drive=esp,serial=J773GESPVIRT,bootindex=1",
                      "-drive", "if=none,id=media,format=vmdk,file=%s,readonly=on" % (media_dir / "media.vmdk"),
                      "-device", "usb-storage,drive=media,serial=J773GMEDIA"]
            # The external disk only as the inherited read-write descriptor, reopened by
            # QEMU as /dev/fd/N (a duplicate: no path, no privilege, the checked node).
            a += ["-drive", "if=none,id=cor,format=raw,file.driver=%s,file.filename=/dev/fd/%d,file.locking=off"
                  % ("file" if test else "host_device", fd_rw),
                  "-device", "usb-storage,drive=cor,serial=CORSAIR%s" % (",bootindex=1" if phase == 2 else "")]
            if any(b == "ahci" for b, _p, _i in extras):
                a += ["-device", "ich9-ahci,id=ahci0"]
            port = 0
            for bus, path, ident_ in extras:
                if bus == "usb" and phase != 1:
                    continue
                a += ["-drive", "if=none,id=%s,format=raw,file=%s,file.locking=off" % (ident_, path)]
                if bus == "ahci":
                    a += ["-device", "ide-hd,drive=%s,bus=ahci0.%d,serial=J773GINT%d" % (ident_, port, port)]
                    port += 1
                else:
                    a += ["-device", "usb-storage,drive=%s,serial=J773GX%s" % (ident_, ident_)]
            return a
        # ---------------------------------------------------- phase 1
        result["phase"] = "install"
        q1 = Qemu(args, out, "install").run(disk_args(1), args.install_timeout, pass_fds=(fd_rw,))
        evid = out / "install-evidence"
        evid.mkdir()
        esp_get(tools, esp_img, 1 << 20, "NTASI/last-deploy.txt", evid / "last-deploy.txt")
        esp_get(tools, esp_img, 1 << 20, "NTASI/j773g/evidence", evid)
        (evid / "esp-listing.txt").write_text(esp_list(tools, esp_img, 1 << 20))
        winpe = kv_file(evid / "last-deploy.txt")
        run_dir = (winpe.get("evidence") or "").replace("\\", "/").rsplit("/", 1)[-1]
        install = kv_file(evid / "evidence" / run_dir / "install" / "result.txt")
        result.update({"qemu_install": q1, "winpe": winpe, "install": install})
        log("WinPE summary: install=%s persisted=%s run=%s" % (winpe.get("install"), winpe.get("persisted"), run_dir))
        if q1["timed_out"]:
            raise Refusal(50, "INSTALL_PHASE_TIMEOUT")
        verdict = winpe.get("install", "")
        rc = re.search(r"rc-(\d+)", verdict)
        rc = int(rc.group(1)) if rc else None
        if install.get("INSTALL_RESULT") != "INSTALLED" or rc != 0:
            if rc is not None and 10 <= rc <= 49:
                raise Refusal(51, "INSTALLER_REFUSED rc=%s %s" % (rc, install.get("INSTALL_RESULT")))
            if rc is not None and 50 <= rc <= 79:
                raise Refusal(52, "INSTALLER_FAILED rc=%s %s" % (rc, install.get("INSTALL_RESULT")))
            raise Refusal(53, "NO_INSTALLER_RESULT %s%s" % (verdict, "" if not q1["rc"] else
                                                            " (QEMU exit %s: %s)" % (q1["rc"], q1["stderr_tail"])))
        # ---------------------------------------------------- host check
        gpt_after = read_gpt(pread_ro, total)
        msr_after = sha256_bytes(pread_ro(layout["msr"]["offset"], layout["msr"]["size"]))
        if (gpt_after["primary_sha256"], gpt_after["backup_sha256"], msr_after) != (
                before["primary"], before["backup"], before["msr"]):
            raise Refusal(54, "GPT_OR_MSR_CHANGED")
        boot = check_boot_esp(tools, out, pread_ro, layout, "after-install")
        result["boot_esp"] = boot
        if not boot["ok"]:
            raise Refusal(54, "NO_LOADER_ON_BOOT_ESP %s" % boot["missing"])
        log("installed: loader on the external disk's ESP %s; GPT and MSR unchanged" % layout["esp"]["guid"])
        # ---------------------------------------------------- phase 2
        if args.first_boot:
            result["phase"] = "first-boot"
            q2 = Qemu(args, out, "first-boot").run(disk_args(2), args.first_boot_timeout,
                                                   pass_fds=(fd_rw,), reboot=True)
            result["qemu_first_boot"] = q2
            boot2 = check_boot_esp(tools, out, pread_ro, layout, "after-first-boot")
            first = kv_file(out / "after-first-boot" / "firstlogon" / "summary.txt")
            result["firstlogon"] = first
            gpt_final = read_gpt(pread_ro, total)
            if (gpt_final["primary_sha256"], gpt_final["backup_sha256"]) != (before["primary"], before["backup"]):
                raise Refusal(62, "GPT_CHANGED_IN_FIRST_BOOT")
            if q2["timed_out"] and not first:
                raise Refusal(60, "FIRST_BOOT_TIMEOUT")
            if not first:
                raise Refusal(61, "NO_FIRSTLOGON_EVIDENCE%s" % ("" if not q2["rc"] else
                                                                " (QEMU exit %s: %s)" % (q2["rc"], q2["stderr_tail"])))
            want = {"windows_reached_desktop": "1", "user": args.oobe_user, "time_zone": args.time_zone,
                    "rtc_utc": "1", "san_policy": "4", "prevent_device_encryption": "1", "hiberboot": "0",
                    "testsigning": "1", "applenvme_loaded": "0", "applenvme_service": "absent",
                    "other_bus_disks_online": "0", "system_manufacturer": "QEMU", "boot_task": "registered"}
            if args.wim_edition:
                want["edition_id"] = args.wim_edition
            bad = {k: first.get(k) for k, v in want.items() if (first.get(k) or "").lower() != v.lower()}
            result["firstlogon_mismatch"] = bad
            if bad:
                raise Refusal(62, "FIRSTLOGON_EVIDENCE %s" % bad)
            result["first_boot_clean_shutdown"] = int(not q2["timed_out"])
            if q2["timed_out"]:
                log("first boot: evidence complete but Windows did not power off in time: QEMU was "
                    "stopped, the NTFS volume was not shut down cleanly (Windows replays its log)")
            log("first boot: specialize, OOBE and first logon done in QEMU (%s, user %s, %s)" % (
                first.get("edition_id"), first.get("user"), first.get("time_zone")))
            # ------------------------------------------------ phase 3
            # An ordinary boot of the configured Windows, as the Mac's will be: the
            # startup task leaves boot-001 on the external ESP and powers off.
            if args.verify_boot:
                result["phase"] = "verify-boot"
                q3 = Qemu(args, out, "verify-boot").run(disk_args(2), args.verify_boot_timeout,
                                                        pass_fds=(fd_rw,), reboot=True)
                result["qemu_verify_boot"] = q3
                result["verify_boot_clean_shutdown"] = int(not q3["timed_out"])
                check_boot_esp(tools, out, pread_ro, layout, "after-verify-boot")
                boot = kv_file(out / "after-verify-boot" / "boot-001" / "summary.txt")
                result["boot"] = boot
                if not boot:
                    raise Refusal(63, "VERIFY_BOOT_NO_EVIDENCE%s" % (
                        " (timeout)" if q3["timed_out"] else "" if not q3["rc"] else
                        " (QEMU exit %s: %s)" % (q3["rc"], q3["stderr_tail"])))
                want = {"AURORA_J773G_BOOT_VERDICT": "1", "boot": "boot-001", "system_manufacturer": "QEMU",
                        "testsigning": "1", "applenvme_service": "absent", "other_bus_disks_online": "0"}
                bad = {k: boot.get(k) for k, v in want.items() if (boot.get(k) or "").lower() != v.lower()}
                result["boot_mismatch"] = bad
                if bad:
                    raise Refusal(64, "VERIFY_BOOT_EVIDENCE %s" % bad)
                log("verification boot: Windows booted again by itself; boot-001 on the external ESP%s" % (
                    "" if q3["timed_out"] is False else " (QEMU stopped at the deadline)"))
        result["exit"] = 0
        result["phase"] = "done"
        return 0
    except Refusal as r:
        result["exit"] = r.code
        result["refusal"] = r.reason
        if isinstance(r, Interrupted):
            result["refusal"] += " during phase %s" % result["phase"]
            if result["phase"] in ("install", "first-boot", "verify-boot"):
                result["disk_state"] = ("PARTIAL: the external disk was being written; lay it out again "
                                        "(corsair-whole) and reinstall")
        log("REFUSED %d %s" % (r.code, result["refusal"]))
        return r.code
    except Exception as e:  # an internal error must still leave a result
        import traceback
        result["exit"] = 70
        result["refusal"] = "INTERNAL_ERROR %s: %s" % (type(e).__name__, e)
        log("INTERNAL ERROR (exit 70): %s" % traceback.format_exc().replace("\n", " | "))
        return 70
    finally:
        # The record is written whatever arrives now (a second Ctrl-C included).
        for sig in STOP_SIGNALS:
            signal.signal(sig, signal.SIG_IGN)
        if out.exists() and result.get("exit") is not None and args.confirm_serial:
            (out / "RESULT.json").write_text(json.dumps(result, indent=1, default=str) + "\n")
            with open(out / "RESULT.txt", "w") as f:
                f.write("J773G_HOSTINSTALL_EXIT=%s\n" % result["exit"])
                f.write("phase=%s\n" % result.get("phase"))
                if result.get("refusal"):
                    f.write("refusal=%s\n" % result["refusal"])
                if result.get("disk_state"):
                    f.write("disk_state=%s\n" % result["disk_state"])
                for k, v in sorted((result.get("install") or {}).items()):
                    f.write("install.%s=%s\n" % (k, v))
                for k, v in sorted((result.get("firstlogon") or {}).items()):
                    f.write("firstlogon.%s=%s\n" % (k, v))
                for k, v in sorted((result.get("boot") or {}).items()):
                    f.write("boot.%s=%s\n" % (k, v))
                for k in ("first_boot_clean_shutdown", "verify_boot_clean_shutdown"):
                    if k in result:
                        f.write("%s=%s\n" % (k, result[k]))
            if not args.keep_images:
                for name in ("virtual-esp.img",):
                    try:
                        (out / name).unlink()
                    except OSError:
                        pass
        for fd in fds:
            try:
                os.close(fd)
            except OSError:
                pass
        log("J773G_HOSTINSTALL_EXIT=%s" % result.get("exit"))


def check_boot_esp(tools, out, pread_ro, layout, label):
    """Copy the external disk's ESP (read-only) into a temporary image and
    look for the loader, the Windows ESP tag and the evidence."""
    where = out / label
    where.mkdir(exist_ok=True)
    img = out / (".%s-esp.img" % label)
    with open(img, "wb") as f:
        # Sparse: the out directory is on the internal SSD and the ESP is mostly
        # free clusters (zeros), so only what holds data takes space.
        left, offset = layout["esp"]["size"], layout["esp"]["offset"]
        while left:
            n = min(left, 8 << 20)
            chunk = pread_ro(offset, n)
            if chunk.count(0) == len(chunk):
                f.seek(n, os.SEEK_CUR)
            else:
                f.write(chunk)
            offset += n
            left -= n
        f.truncate(layout["esp"]["size"])
    listing = esp_list(tools, img, 0)
    (where / "boot-esp-listing.txt").write_text(listing)
    esp_get(tools, img, 0, "NTASI/j773g/evidence/install", where)
    esp_get(tools, img, 0, "NTASI/j773g/evidence/firstlogon", where)
    for n in range(1, 4):
        esp_get(tools, img, 0, "NTASI/j773g/evidence/boot-%03d" % n, where)
    esp_get(tools, img, 0, "NTASI/J773G-WINDOWS-ESP.TAG", where / "J773G-WINDOWS-ESP.TAG")
    esp_get(tools, img, 0, "EFI/Microsoft/Boot/BCD", where / "BCD")
    need = ["EFI/Microsoft/Boot/BCD", "EFI/Microsoft/Boot/bootmgfw.efi", "EFI/BOOT/BOOTAA64.EFI",
            "NTASI/J773G-WINDOWS-ESP.TAG", "NTASI/j773g/evidence/install/result.txt"]
    low = listing.lower()
    missing = [n for n in need if n.lower() not in low]
    bcd = where / "BCD"
    devices = {}
    if bcd.exists():
        data = bcd.read_bytes()
        for key in ("esp", "target"):
            devices[key] = uuid.UUID(layout[key]["guid"]).bytes_le in data
        if not all(devices.values()):
            missing.append("BCD devices %s" % devices)
    img.unlink()
    return {"ok": not missing, "missing": missing, "bcd_devices": devices}


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
