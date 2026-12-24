#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Partition plans for aura on the J773g (Mac mini M4), simulated unless confirmed.

Separate modes; the internal ones refuse the Corsair, the corsair ones refuse the internal SSD:

  internal   the Apple SSD (disk0 today): shrink the macOS container on it and add, in that
             space only, the aura stub (an APFS container with System, Data, Preboot and Recovery
             volumes, as aurora-installer makes it) and the FAT32 ESP labelled J773GESP. Test
             phase only: no Windows partition here.
  internal-windows
             optional, only after `internal apply`, instead of the Corsair: shrink the macOS
             container on the Apple SSD again and add, in that space only (between the container
             and the stub), an unformatted Microsoft Basic Data partition for Windows (110 GB by
             default). The stub, the ESP, ISC and Recovery are not touched.
  corsair    the external Corsair MP600 PRO LPX (disk4 today, with the macOS in use): shrink the
             booted macOS container live and add, after it, an unformatted Microsoft Basic Data
             partition for Windows. A later, separate step.
  corsair-whole
             the whole Corsair for Windows, with its own boot loader: erase everything on it
             (today an EFI partition and the APFS container of the old macOS) and write a new GPT
             with a FAT32 ESP of 1 GiB labelled J773GWINESP, a 16 MiB MSR and an unformatted
             Microsoft Basic Data partition with the rest, all aligned to 1 MiB. The disk is the
             one NVMe disk whose serial is --expect-serial (ioreg and system_profiler), named
             Corsair MP600 PRO LPX, 2,000,398,934,016 bytes, 512-byte blocks, Device Location
             External, on PCI-Express (Thunderbolt), not the running macOS's disk; any mismatch
             is refused, and no diskN identifier is ever taken from the command line.

Actions, per mode:

  plan          print the exact commands for the live disks (default; changes nothing)
  apply         run them; needs --confirm-container <UUID of the container to shrink>, --yes,
                root, and for corsair --resize-booted-macos; corsair-whole needs
                --confirm-serial <full NVMe serial>, --yes and root instead
  verify        corsair-whole only: check the layout apply leaves and print its PARTUUIDs
  revert-plan   print the commands that remove what apply added and give the space back
  revert        run them; needs --confirm-container and --yes (corsair-whole has no way back)

  python3 -I tools/j773g/j773g_disk.py internal plan
  sudo python3 -I tools/j773g/j773g_disk.py internal apply --confirm-container <UUID> --yes
  python3 -I tools/j773g/j773g_disk.py internal-windows plan --windows-size 110GB
  python3 -I tools/j773g/j773g_disk.py corsair plan --windows-size 300GB
  python3 -I tools/j773g/j773g_disk.py corsair-whole plan
  sudo python3 -I tools/j773g/j773g_disk.py corsair-whole apply --confirm-serial <serial> --yes

Disks, partitions, containers and volumes are found and re-found by UUID before every step
(never by diskN numbers, which change), every step's result is compared with the expected
layout before the next one, and a disk that is not the mode's own is refused. --test-image PATH
admits only the disk image attached from PATH (hdiutil) instead of a physical disk, for tests.
--from-snapshot DIR plans from plists saved by the snapshot action (no disk access at all).
internal-windows plan --assume-internal-applied plans on the layout `internal apply` would leave
(the stub and ESP with placeholder names), for a disk where it has not run yet; apply refuses it.
corsair-whole --test-image PATH also needs --test-identity JSON: the NVMe facts (model, serial,
location, interconnect, block) the image stands in for; it never applies to a physical disk.
"""

import argparse
import copy
import ctypes
import datetime
import hashlib
import json
import os
import plistlib
import re
import shutil
import stat
import struct
import subprocess
import sys
import time
import uuid
import zlib
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
EFI_TYPE = "C12A7328-F81F-11D2-BA4B-00A0C93EC93B"
BASIC_DATA_TYPE = "EBD0A0A2-B9E5-4433-87C0-68B6B72699C7"
MSR_TYPE = "E3C9E316-0B5C-4DB8-817D-F92DF00215AE"
STUB_BYTES = 5_999_951_872          # NativeInspectionPolicy.stubBytes: a macOS 26+ stub
ESP_LABEL = "J773GESP"
CORSAIR_MODEL = ""
BASIC_DATA_NAMES = ("Microsoft Basic Data", BASIC_DATA_TYPE)
DEFAULT_WINDOWS_SIZE = {"corsair": "300GB", "internal-windows": "110GB"}
GIB = 1 << 30
MIB = 1 << 20
DISKUTIL = "/usr/sbin/diskutil"
IOREG = "/usr/sbin/ioreg"
SYSTEM_PROFILER = "/usr/sbin/system_profiler"
NEWFS_MSDOS = "/sbin/newfs_msdos"
# corsair-whole: the external NVMe disk as ioreg (IONVMeController), system_profiler SPNVMeDataType
# and diskutil read it over Thunderbolt, and the layout it gets. The mode and the names keep the
# model it was written for; any NVMe disk over Thunderbolt can be named.
# The disk is named by --expect-serial, --expect-model and --expect-size (run_corsair_whole).
CORSAIR_SERIAL = ""
CORSAIR_BYTES = 0
CORSAIR_BLOCK = 512
WHOLE_ESP_LABEL = "J773GWINESP"     # the Corsair's own ESP; J773GESP stays the internal one
WHOLE_ESP_BYTES = 1 << 30
WHOLE_MSR_BYTES = 16 << 20
WHOLE_HEAD_ZERO = 16 << 20          # zeroed at the start of the Windows partition (RAW for Glass)
WHOLE_TAIL_ZERO = 1 << 20           # and at its end (no stale backup boot sector)
WHOLE_NAMES = {"esp": "EFI system partition", "msr": "Microsoft reserved partition",
               "windows": "Basic data partition"}      # the names Windows Setup gives them
PROJECT_ESP_PARTUUID = "<UUID-J773GESP>"   # J773GESP, internal SSD
GPT_ENTRIES = 128
GPT_ENTRY_SIZE = 128
FAT32_CLUSTER_SECTORS = 8           # newfs_msdos -c 8: 4 KiB clusters, ~262,000 on 1 GiB


class Refusal(Exception):
    """A rule did not hold. Nothing after the check runs."""


def parse_size(text):
    """'10GiB', '300GB', '300G' (decimal), '1048576', '512MiB' -> bytes, rounded down to 1 MiB."""
    match = re.fullmatch(r"\s*([0-9]+(?:\.[0-9]+)?)\s*([KMGT]i?B?|B)?\s*", text, re.IGNORECASE)
    if not match:
        raise argparse.ArgumentTypeError(f"bad size {text!r}")
    number, unit = float(match.group(1)), (match.group(2) or "B").upper()
    scale = {"B": 1}
    for i, prefix in enumerate("KMGT", 1):
        scale[prefix] = scale[prefix + "B"] = 1000 ** i
        scale[prefix + "I"] = scale[prefix + "IB"] = 1024 ** i
    value = int(number * scale[unit])
    return value - value % MIB


def human(n):
    return f"{n:,} B ({n / 1e9:.2f} GB, {n / GIB:.2f} GiB)"


# --- reading the disks -------------------------------------------------------------------------

class Live:
    """Read-only diskutil queries. Only list, info and apfs list/listVolumeGroups by default."""

    def __init__(self, deep=False):
        self.deep = deep

    def _plist(self, argv):
        out = subprocess.run(argv, capture_output=True, check=False)
        if out.returncode:
            raise Refusal(f"{' '.join(argv)} failed: {out.stderr.decode(errors='replace').strip()}")
        return plistlib.loads(out.stdout)

    def list(self):
        return self._plist([DISKUTIL, "list", "-plist"])

    def info(self, ident):
        return self._plist([DISKUTIL, "info", "-plist", ident])

    def apfs(self):
        return self._plist([DISKUTIL, "apfs", "list", "-plist"])

    def groups(self):
        return self._plist([DISKUTIL, "apfs", "listVolumeGroups", "-plist"])

    def limits(self, store):
        if not self.deep:
            return None
        return self._plist([DISKUTIL, "apfs", "resizeContainer", store, "limits", "-plist"])

    def local_snapshots(self):
        if not self.deep:
            return None
        out = subprocess.run(["/usr/bin/tmutil", "listlocalsnapshots", "/"], capture_output=True,
                             text=True, check=False)
        return [ln.strip() for ln in out.stdout.splitlines() if "com.apple" in ln]

    def images(self):
        out = subprocess.run(["/usr/bin/hdiutil", "info", "-plist"], capture_output=True,
                             check=False)
        if out.returncode:
            return {}
        result = {}
        for image in plistlib.loads(out.stdout).get("images", []):
            for entity in image.get("system-entities", []):
                dev = entity.get("dev-entry", "")
                if re.fullmatch(r"/dev/disk[0-9]+", dev):
                    result[dev[5:]] = image.get("image-path", "")
        return result

    def nvme_ioreg(self):
        """Every NVMe controller with its namespaces and whole-disk IOMedia (read-only)."""
        return self._plist([IOREG, "-r", "-c", "IONVMeController", "-a", "-l", "-w0"])

    def nvme_profiler(self):
        return self._plist([SYSTEM_PROFILER, "-xml", "SPNVMeDataType"])


class Saved(Live):
    """The same queries answered from a folder written by the snapshot action."""

    def __init__(self, folder):
        super().__init__(deep=False)
        self.folder = Path(folder)

    def _load(self, name):
        path = self.folder / name
        if not path.exists():
            raise Refusal(f"{path} is not in the snapshot")
        return plistlib.loads(path.read_bytes())

    def list(self):
        return self._load("list.plist")

    def info(self, ident):
        return self._load("info-root.plist" if ident == "/" else f"info-{ident}.plist")

    def apfs(self):
        return self._load("apfs-list.plist")

    def groups(self):
        return self._load("apfs-groups.plist")

    def limits(self, store):
        path = self.folder / f"limits-{store}.plist"
        return plistlib.loads(path.read_bytes()) if path.exists() else None

    def local_snapshots(self):
        return None

    def images(self):
        path = self.folder / "images.json"
        return json.loads(path.read_text()) if path.exists() else {}

    def nvme_ioreg(self):
        return self._load("nvme-ioreg.plist")

    def nvme_profiler(self):
        return self._load("nvme-profiler.plist")


def take_snapshot(reader, out):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    listing = reader.list()
    (out / "list.plist").write_bytes(plistlib.dumps(listing))
    (out / "apfs-list.plist").write_bytes(plistlib.dumps(reader.apfs()))
    (out / "apfs-groups.plist").write_bytes(plistlib.dumps(reader.groups()))
    (out / "info-root.plist").write_bytes(plistlib.dumps(reader.info("/")))
    for disk in listing.get("AllDisksAndPartitions", []):
        for ident in [disk["DeviceIdentifier"]] + [p["DeviceIdentifier"]
                                                   for p in disk.get("Partitions", [])] + \
                [v["DeviceIdentifier"] for v in disk.get("APFSVolumes", [])]:
            try:
                (out / f"info-{ident}.plist").write_bytes(plistlib.dumps(reader.info(ident)))
            except Refusal as gone:     # an unrelated disk (image, stick) went away meanwhile
                (out / f"info-{ident}.missing").write_text(f"{gone}\n")
    (out / "images.json").write_text(json.dumps(reader.images()))
    for name, query in (("nvme-ioreg", reader.nvme_ioreg), ("nvme-profiler", reader.nvme_profiler)):
        try:                            # the NVMe identities corsair-whole checks (serials)
            (out / f"{name}.plist").write_bytes(plistlib.dumps(query()))
        except Refusal as missing:
            (out / f"{name}.missing").write_text(f"{missing}\n")
    return out


class Layout:
    """One coherent read of every disk this tool looks at."""

    def __init__(self, reader):
        self.reader = reader
        listing = reader.list()
        self.whole = {d["DeviceIdentifier"]: d for d in listing.get("AllDisksAndPartitions", [])}
        self.info = {}
        self.disks = {}
        self.skipped = []
        for ident, disk in self.whole.items():
            try:
                info = self._info(ident)
                if not info.get("WholeDisk") or info.get("Content") != "GUID_partition_scheme":
                    continue
                parts = []
                for p in disk.get("Partitions", []):
                    pi = self._info(p["DeviceIdentifier"])
                    parts.append({"id": p["DeviceIdentifier"], "uuid": pi.get("DiskUUID", ""),
                                  "type": pi.get("Content", ""),
                                  "offset": pi["PartitionMapPartitionOffset"],
                                  "size": pi["Size"], "name": pi.get("VolumeName", ""),
                                  "fs": pi.get("FilesystemType", "")})
                size = info["Size"]
            except (Refusal, KeyError):
                # A disk that vanished between `diskutil list` and `info` (a detached image, a
                # stick pulled out) or was caught half made (another run's image while diskutil
                # adds a partition: no offset or size yet) cannot be the target: it is skipped,
                # and the target, found afterwards, must be among the disks read whole.
                self.skipped.append(ident)
                continue
            parts.sort(key=lambda p: p["offset"])
            self.disks[ident] = {"id": ident, "size": size,
                                 "block": info.get("DeviceBlockSize", 512), "info": info,
                                 "parts": parts}
        apfs = reader.apfs()
        groups = reader.groups()
        group_of = {}
        for c in groups.get("Containers", []):
            for g in c.get("VolumeGroups", []):
                for v in g.get("Volumes", []):
                    group_of[v["DiskUUID"]] = g["APFSVolumeGroupUUID"]
        self.containers = []
        for c in apfs.get("Containers", []):
            stores = [{"id": s["DeviceIdentifier"], "uuid": s.get("DiskUUID", ""),
                       "size": s.get("Size", 0)} for s in c.get("PhysicalStores", [])]
            volumes = [{"id": v["DeviceIdentifier"], "uuid": v["APFSVolumeUUID"],
                        "name": v.get("Name", ""), "roles": list(v.get("Roles", [])),
                        "used": v.get("CapacityInUse", 0),
                        "group": group_of.get(v["APFSVolumeUUID"]),
                        "migrating": bool(v.get("CryptoMigrationOn"))}
                       for v in c.get("Volumes", [])]
            self.containers.append({"ref": c["ContainerReference"], "uuid": c["APFSContainerUUID"],
                                    "ceiling": c.get("CapacityCeiling", 0),
                                    "free": c.get("CapacityFree", 0),
                                    "stores": stores, "volumes": volumes})
        root = self._info("/")
        self.booted_container = root.get("APFSContainerReference")
        self.booted_group = root.get("APFSVolumeGroupID")
        self.images = reader.images()

    def _info(self, ident):
        if ident not in self.info:
            self.info[ident] = self.reader.info(ident)
        return self.info[ident]

    def container_on(self, part_uuid):
        found = [c for c in self.containers
                 if len(c["stores"]) == 1 and c["stores"][0]["uuid"] == part_uuid]
        return found[0] if found else None

    def disk_of_part(self, part_uuid):
        for disk in self.disks.values():
            for p in disk["parts"]:
                if p["uuid"] == part_uuid:
                    return disk, p
        return None, None

    def booted_disk(self):
        for c in self.containers:
            if c["ref"] == self.booted_container and len(c["stores"]) == 1:
                disk, _ = self.disk_of_part(c["stores"][0]["uuid"])
                return disk["id"] if disk else None
        return None

    def signature(self, disk_id):
        """What must not change on a disk: every partition and container, by UUID."""
        disk = self.disks[disk_id]
        parts = [(p["uuid"], p["type"], p["offset"], p["size"]) for p in disk["parts"]]
        conts = sorted((c["uuid"], c["stores"][0]["uuid"],
                        tuple(sorted((v["uuid"], tuple(v["roles"])) for v in c["volumes"])))
                       for c in self.containers if len(c["stores"]) == 1
                       and any(p["uuid"] == c["stores"][0]["uuid"] for p in disk["parts"]))
        return {"parts": parts, "containers": conts}


# --- which disk ---------------------------------------------------------------------------------

def gpt_reserve(disk):
    """Bytes the backup GPT keeps at the end: 128 entries of 128 bytes plus the header."""
    block = disk["block"]
    return 16384 + block


def free_after(disk, part):
    """Unallocated bytes between `part` and the next partition (or the backup GPT)."""
    later = [p["offset"] for p in disk["parts"] if p["offset"] > part["offset"]]
    limit = min(later) if later else disk["size"] - gpt_reserve(disk)
    return max(0, limit - (part["offset"] + part["size"]))


def is_image(layout, disk, image_path):
    path = layout.images.get(disk["id"])
    return bool(image_path) and path is not None and \
        os.path.realpath(path) == os.path.realpath(image_path) and \
        disk["info"].get("BusProtocol") == "Disk Image" and \
        disk["info"].get("VirtualOrPhysical") == "Virtual"


def internal_disk(layout, image=None):
    """The Apple SSD: internal, Apple Fabric, ANS, fixed, solid state, GPT."""
    found = []
    for disk in layout.disks.values():
        info = disk["info"]
        if image:
            if is_image(layout, disk, image):
                found.append(disk)
            continue
        if info.get("Internal") is True and info.get("BusProtocol") == "Apple Fabric" \
                and "/ans" in info.get("DeviceTreePath", "") and info.get("SolidState") \
                and not info.get("RemovableMedia") and not info.get("Ejectable") \
                and str(info.get("MediaName", "")).startswith("APPLE SSD"):
            found.append(disk)
    if len(found) != 1:
        raise Refusal(f"expected exactly one internal Apple SSD{' image' if image else ''}, "
                      f"found {[d['id'] for d in found]}")
    disk = found[0]
    parts = disk["parts"]
    if not parts or parts[0]["type"] != "Apple_APFS_ISC" or parts[-1]["type"] != "Apple_APFS_Recovery":
        raise Refusal(f"{disk['id']} does not start with Apple_APFS_ISC and end with "
                      "Apple_APFS_Recovery: not the Mac's internal layout")
    return disk


def corsair_disk(layout, model=CORSAIR_MODEL, image=None):
    found = []
    for disk in layout.disks.values():
        info = disk["info"]
        if image:
            if is_image(layout, disk, image):
                found.append(disk)
            continue
        if info.get("Internal") is False and info.get("BusProtocol") != "Apple Fabric" \
                and info.get("MediaName") == model:
            found.append(disk)
    if len(found) != 1:
        raise Refusal(f"expected exactly one external disk named {model!r}"
                      f"{' (image)' if image else ''}, found {[d['id'] for d in found]}")
    disk = found[0]
    if disk["info"].get("Internal") is not False and not image:
        raise Refusal(f"{disk['id']} is internal")
    return disk


def macos_container(layout, disk, stub_label=None):
    """The one APFS container on `disk` that holds a macOS: a System and a Data volume in one
    volume group, plus Preboot and Recovery. An aura or Asahi-style stub (a container of the
    stub's size, or whose System volume carries the stub label) is not a macOS."""
    found = []
    for part in disk["parts"]:
        if part["type"] != "Apple_APFS" or part["size"] == STUB_BYTES:
            continue
        c = layout.container_on(part["uuid"])
        if c is None:
            continue
        systems = [v for v in c["volumes"] if "System" in v["roles"]]
        datas = [v for v in c["volumes"] if "Data" in v["roles"]]
        roles = {r for v in c["volumes"] for r in v["roles"]}
        if len(systems) == 1 and len(datas) == 1 and systems[0]["group"] \
                and systems[0]["group"] == datas[0]["group"] and {"Preboot", "Recovery"} <= roles \
                and systems[0]["name"] != stub_label:
            found.append((part, c))
    if len(found) != 1:
        raise Refusal(f"expected one macOS container on {disk['id']}, found {len(found)}")
    return found[0]


# --- plans --------------------------------------------------------------------------------------

class Plan:
    def __init__(self, mode, action):
        self.mode, self.action = mode, action
        self.facts, self.steps, self.notes, self.checks = [], [], [], []
        self.resolve = "each identifier is re-resolved by UUID first"

    def step(self, argv, why, expect=None):
        self.steps.append({"argv": argv, "why": why, "expect": expect or {}})

    def text(self):
        lines = [f"== j773g_disk.py {self.mode} {self.action}"]
        lines += [f"   {f}" for f in self.facts]
        if self.checks:
            lines.append("== checks before any change")
            lines += [f"   ok  {c}" for c in self.checks]
        lines.append(f"== commands, in order ({self.resolve})")
        for i, s in enumerate(self.steps, 1):
            lines.append(f"{i:2}. {' '.join(quote(a) for a in s['argv'])}")
            lines.append(f"      # {s['why']}")
        if self.notes:
            lines.append("== notes")
            lines += [f"   - {n}" for n in self.notes]
        return "\n".join(lines)


def quote(arg):
    return arg if re.fullmatch(r"[A-Za-z0-9_./%:<>=+-]+", arg) else "'" + arg.replace("'", "'\\''") + "'"


def check_margin(plan, container, new_size, margin, limits):
    used = container["ceiling"] - container["free"]
    if new_size < used + margin:
        raise Refusal(f"the container would be {human(new_size)}, under its used {human(used)} "
                      f"plus the margin {human(margin)}")
    plan.checks.append(f"after the shrink the container keeps {human(new_size - used)} free "
                       f"(used {human(used)}, margin {human(margin)})")
    if limits:
        floor = limits.get("MinimumSizeNoGuard", 0)
        if new_size < floor:
            raise Refusal(f"diskutil's minimum for this container (files and snapshots) is "
                          f"{human(floor)}, above the target {human(new_size)}")
        plan.checks.append(f"diskutil resize limits: minimum (files/snapshots) {human(floor)}, "
                           f"recommended {human(limits.get('MinimumSizePreferred', 0))}")
    else:
        plan.notes.append("resize limits not queried (read-only queries limited to diskutil "
                          "list/info/apfs list); apply queries `diskutil apfs resizeContainer "
                          "<store> limits -plist` and refuses a target under its minimum")
    if any(v["migrating"] for v in container["volumes"]):
        raise Refusal("a FileVault conversion is in progress on this container")
    plan.checks.append("no FileVault conversion in progress (CryptoMigrationOn false)")


def plan_internal(layout, esp_bytes, label, margin, image=None):
    plan = Plan("internal", "plan")
    disk = internal_disk(layout, image)
    if layout.booted_disk() != disk["id"]:
        plan.checks.append(f"{disk['id']} does not hold the running macOS "
                           f"(booted from {layout.booted_disk()})")
    store, container = macos_container(layout, disk, label)
    efi = [p for p in disk["parts"] if p["type"] in ("EFI", EFI_TYPE)]
    if efi:
        raise Refusal(f"{disk['id']} already has an EFI partition ({efi[0]['id']} "
                      f"{efi[0]['uuid']}): J773g wants only J773GESP there; nothing planned")
    names = {v["name"] for c in layout.containers for v in c["volumes"]}
    if label in names or f"{label} - Data" in names:
        raise Refusal(f"a volume named {label!r} exists already (an earlier stub?)")
    need = STUB_BYTES + esp_bytes
    gap = free_after(disk, store)
    shrink = max(0, need - gap)
    shrink += (-shrink) % 4096
    new_size = store["size"] - shrink
    plan.facts += [
        f"disk {disk['id']}: {disk['info'].get('MediaName')} ({disk['info'].get('BusProtocol')}, "
        f"{'image ' + str(image) if image else 'internal'}), {human(disk['size'])}, "
        f"block {disk['block']}",
        f"macOS container {container['ref']} UUID {container['uuid']} on {store['id']} "
        f"(partition UUID {store['uuid']}), {human(store['size'])}, "
        f"used {human(container['ceiling'] - container['free'])}, free {human(container['free'])}",
        f"partitions now: " + ", ".join(f"{p['id']} {p['type']} @{p['offset']} {p['size']}"
                                        for p in disk["parts"]),
        f"to add: aura stub {human(STUB_BYTES)} (APFS, label {label}) + ESP {human(esp_bytes)} "
        f"(FAT32 {ESP_LABEL}) = {human(need)}; unallocated after the container now "
        f"{human(gap)}",
    ]
    if shrink:
        check_margin(plan, container, new_size, margin, layout.reader.limits(store["id"]))
        plan.step([DISKUTIL, "apfs", "resizeContainer", store["id"], str(new_size)],
                  f"shrink macOS container {container['uuid']} from {store['size']} to "
                  f"{new_size} bytes (-{human(shrink)}); its data stays",
                  {"store": store["uuid"], "size": new_size})
    plan.step([DISKUTIL, "addPartition", store["id"], "apfs", label, str(STUB_BYTES)],
              "new APFS container for the stub right after the macOS container; diskutil makes "
              "one volume named after the label", {"after": store["uuid"], "size": STUB_BYTES})
    plan.step([DISKUTIL, "apfs", "changeVolumeRole", "<stub-volume>", "D"],
              "that volume becomes the stub's Data volume (aurora-installer NativeStubVolumes)")
    plan.step([DISKUTIL, "rename", "<stub-volume>", f"{label} - Data"], "")
    plan.step([DISKUTIL, "apfs", "addVolume", "<stub-container>", "apfs", label, "-role", "S",
               "-groupWith", "<stub-volume>"], "the System volume, grouped with Data")
    plan.step([DISKUTIL, "apfs", "addVolume", "<stub-container>", "apfs", "Preboot", "-role",
               "B"], "Preboot (only if the container has none)")
    plan.step([DISKUTIL, "apfs", "addVolume", "<stub-container>", "apfs", "Recovery", "-role",
               "R"], "Recovery (only if the container has none)")
    plan.step([DISKUTIL, "addPartition", "<stub-partition>", f"%{EFI_TYPE}%", "%noformat%",
               str(esp_bytes)], "the ESP, GPT type EFI, right after the stub",
              {"size": esp_bytes})
    plan.step(["/sbin/newfs_msdos", "-F", "32", "-v", ESP_LABEL, "/dev/r<esp-partition>"],
              "FAT32 labelled J773GESP (Glass INSTALL.md section 2)")
    plan.step(["<copy>", "stub-plan.json files", "-> stub System/Data/Preboot/Recovery"],
              "the stub's restore bundle, Recovery image and markers (j773g_stub.py), the "
              "owner list from the source macOS Preboot, the 1TR kit and the filled, padded "
              "Stage 1 (j773g_stage1.py, with the new ESP's PARTUUID)")
    plan.notes += [
        "nothing selects a startup disk: macOS stays the default; the stub is chosen once in "
        "Startup Options (docs/j773g-install.md)",
        "apply saves diskutil plists of every disk and, as root, the raw GPT of the target "
        "disk before and after, in the state folder; revert-plan reads that state",
    ]
    return plan, {"disk": disk, "store": store, "container": container, "new_size": new_size,
                  "shrink": shrink, "esp_bytes": esp_bytes, "label": label}


def plan_corsair(layout, windows_bytes, margin, model=CORSAIR_MODEL, image=None):
    plan = Plan("corsair", "plan")
    disk = corsair_disk(layout, model, image)
    store, container = macos_container(layout, disk)
    booted = layout.booted_container == container["ref"]
    efi = [p for p in disk["parts"] if p["type"] == "EFI"]
    if store["id"] in [p["id"] for p in efi]:
        raise Refusal("the container store is the EFI partition?")
    later = [p for p in disk["parts"] if p["offset"] > store["offset"]]
    if later:
        raise Refusal(f"partitions after the macOS container on {disk['id']}: "
                      f"{[p['id'] for p in later]}; a Windows partition exists already?")
    gap = free_after(disk, store)
    shrink = max(0, windows_bytes - gap)
    shrink += (-shrink) % 4096
    new_size = store["size"] - shrink
    plan.facts += [
        f"disk {disk['id']}: {disk['info'].get('MediaName')} ({disk['info'].get('BusProtocol')}, "
        f"{'image ' + str(image) if image else 'external'}), {human(disk['size'])}, "
        f"block {disk['block']}",
        "partitions now: " + ", ".join(f"{p['id']} {p['type']} {p['uuid']} @{p['offset']} "
                                       f"{p['size']}" for p in disk["parts"]),
        f"macOS container {container['ref']} UUID {container['uuid']} on {store['id']} "
        f"(partition UUID {store['uuid']}), {human(store['size'])}, used "
        f"{human(container['ceiling'] - container['free'])}, free {human(container['free'])}"
        f"{', BOOTED (the running macOS)' if booted else ''}",
        f"to add: Windows {human(windows_bytes)}, Microsoft Basic Data, unformatted; "
        f"unallocated after the container now {human(gap)}",
    ]
    for p in efi:
        plan.checks.append(f"{p['id']} (EFI {p['uuid']}) is not touched: only {store['id']} "
                           "shrinks and the new partition goes after it")
    snaps = layout.reader.local_snapshots()
    if snaps is not None:
        plan.checks.append(f"Time Machine local snapshots on /: {len(snaps)}")
        if snaps:
            plan.notes.append("local snapshots pin blocks: if diskutil's minimum is above the "
                              "target, thin them first: tmutil thinlocalsnapshots / "
                              "999999999999 4 (or tmutil deletelocalsnapshots <date>)")
    if shrink:
        check_margin(plan, container, new_size, margin, layout.reader.limits(store["id"]))
        plan.step([DISKUTIL, "apfs", "resizeContainer", store["id"], str(new_size)],
                  f"LIVE shrink of the {'booted ' if booted else ''}macOS container "
                  f"{container['uuid']} by {human(shrink)}: diskutil checks its minimum, runs "
                  "fsck_apfs -n -x on the live container, moves allocations above the new end, "
                  "shrinks APFS, then the partition and both GPT copies",
                  {"store": store["uuid"], "size": new_size})
    plan.step([DISKUTIL, "addPartition", store["id"], f"%{BASIC_DATA_TYPE}%", "%noformat%",
               str(windows_bytes)],
              "Windows partition right after the container; Glass formats it NTFS "
              "(j773g-install.cmd, FORMAT_TARGET=YES)", {"size": windows_bytes})
    plan.notes += [
        "macOS keeps running during the shrink; close apps that write a lot, keep the Mac on "
        "power and the enclosure on its port; an interrupted shrink needs Disk Utility First "
        "Aid from Recovery",
        "Windows on this disk needs the enclosure on a front USB-C port: Windows sees no rear "
        "Thunderbolt port today, and the front port runs at USB 2 only (480 Mbit/s, BOT) until "
        "Mu switches it to USB 3, so this disk as the system disk is slow; Glass's install "
        "covers the port, not this tool (internal-windows is the alternative)",
    ]
    return plan, {"disk": disk, "store": store, "container": container, "new_size": new_size,
                  "shrink": shrink, "windows_bytes": windows_bytes, "booted": booted}


def stub_and_esp(layout, disk, label):
    """What `internal apply` left on the Apple SSD: one stub container (STUB_BYTES, its System
    volume named after the label and grouped with '<label> - Data') and, right after it, the one
    EFI partition, FAT (msdos) and labelled J773GESP. diskutil reports no label for a FAT volume
    newfs_msdos made and nothing mounted (measured on the disk0 image): an empty name passes here,
    and apply reads the label from the boot sector before it changes anything. Anything else is
    refused: internal-windows comes after `internal apply`."""
    efi = [p for p in disk["parts"] if p["type"] in ("EFI", EFI_TYPE)]
    stubs = []
    for p in disk["parts"]:
        if p["type"] != "Apple_APFS" or p["size"] != STUB_BYTES:
            continue
        c = layout.container_on(p["uuid"])
        if c is None:
            continue
        systems = [v for v in c["volumes"] if "System" in v["roles"]]
        datas = [v for v in c["volumes"] if "Data" in v["roles"]]
        if len(systems) == 1 and len(datas) == 1 and systems[0]["name"] == label \
                and datas[0]["name"] == f"{label} - Data" and systems[0]["group"] \
                and systems[0]["group"] == datas[0]["group"]:
            stubs.append((p, c))
    if len(stubs) != 1 or len(efi) != 1:
        raise Refusal(f"{disk['id']} does not hold what `internal apply` leaves (one {label} stub "
                      f"container, one EFI partition {ESP_LABEL}): {len(stubs)} stub(s), "
                      f"{len(efi)} EFI partition(s); run `internal apply` first")
    stub, stub_container = stubs[0]
    esp = efi[0]
    if esp["name"] not in (ESP_LABEL, ""):
        raise Refusal(f"the EFI partition {esp['id']} is labelled {esp['name']!r}, not {ESP_LABEL}")
    if esp.get("fs", "msdos") not in ("msdos", ""):
        raise Refusal(f"the EFI partition {esp['id']} holds {esp['fs']!r}, not the FAT32 {ESP_LABEL}")
    if not follows(esp, stub):
        raise Refusal(f"the ESP {esp['id']} does not follow the stub {stub['id']}")
    return stub, stub_container, esp


def project_internal_apply(layout, esp_bytes, label, margin, image=None):
    """The Apple SSD as `internal apply` would leave it (for plans only): the macOS container
    shrunk as `internal plan` says, then the stub and the ESP, under placeholder names."""
    disk = internal_disk(layout, image)
    try:
        stub_and_esp(layout, disk, label)
    except Refusal:
        pass
    else:
        raise Refusal("`internal apply` has run on this disk already: plan without "
                      "--assume-internal-applied")
    _, ictx = plan_internal(layout, esp_bytes, label, margin, image)
    proj = copy.deepcopy(layout)
    pdisk = proj.disks[ictx["disk"]["id"]]
    store = [p for p in pdisk["parts"] if p["uuid"] == ictx["store"]["uuid"]][0]
    store["size"] = ictx["new_size"]
    stub_at = store["offset"] + store["size"]
    pdisk["parts"] += [
        {"id": "<stub-partition>", "uuid": "<stub-partition-uuid>", "type": "Apple_APFS",
         "offset": stub_at, "size": STUB_BYTES, "name": label},
        {"id": "<esp-partition>", "uuid": "<esp-partuuid>", "type": "EFI",
         "offset": stub_at + STUB_BYTES, "size": ictx["esp_bytes"], "name": ESP_LABEL}]
    pdisk["parts"].sort(key=lambda p: p["offset"])
    container = [c for c in proj.containers if c["uuid"] == ictx["container"]["uuid"]][0]
    used = container["ceiling"] - container["free"]
    container["ceiling"] = container["stores"][0]["size"] = ictx["new_size"]
    container["free"] = ictx["new_size"] - used

    def vol(role, name):
        return {"id": f"<stub-{role.lower()}>", "uuid": f"<stub-{role.lower()}-uuid>", "name": name,
                "roles": [role], "used": 0, "migrating": False,
                "group": "<stub-volume-group>" if role in ("System", "Data") else None}

    proj.containers.append({
        "ref": "<stub-container>", "uuid": "<stub-container-uuid>", "ceiling": STUB_BYTES,
        "free": STUB_BYTES, "stores": [{"id": "<stub-partition>", "uuid": "<stub-partition-uuid>",
                                        "size": STUB_BYTES}],
        "volumes": [vol("System", label), vol("Data", f"{label} - Data"),
                    vol("Preboot", "Preboot"), vol("Recovery", "Recovery")]})
    return proj


def plan_internal_windows(layout, windows_bytes, label, margin, image=None):
    plan = Plan("internal-windows", "plan")
    disk = internal_disk(layout, image)
    store, container = macos_container(layout, disk, label)
    booted = layout.booted_container == container["ref"]
    if layout.booted_disk() != disk["id"]:
        plan.checks.append(f"{disk['id']} does not hold the running macOS "
                           f"(booted from {layout.booted_disk()})")
    stub, stub_container, esp = stub_and_esp(layout, disk, label)
    data = [p for p in disk["parts"] if p["type"] in BASIC_DATA_NAMES]
    if data:
        raise Refusal(f"{disk['id']} has a Microsoft Basic Data partition already ({data[0]['id']} "
                      f"{data[0]['uuid']}): a Windows partition exists?")
    if not store["offset"] < stub["offset"] < esp["offset"]:
        raise Refusal(f"the stub and the ESP are not after the macOS container on {disk['id']}")
    between = [p for p in disk["parts"] if store["offset"] < p["offset"] < stub["offset"]]
    if between:
        raise Refusal(f"partitions between the macOS container and the stub: "
                      f"{[p['id'] for p in between]}")
    gap = free_after(disk, store)
    shrink = max(0, windows_bytes - gap)
    shrink += (-shrink) % 4096
    new_size = store["size"] - shrink
    plan.facts += [
        f"disk {disk['id']}: {disk['info'].get('MediaName')} ({disk['info'].get('BusProtocol')}, "
        f"{'image ' + str(image) if image else 'internal'}), {human(disk['size'])}, "
        f"block {disk['block']}",
        f"macOS container {container['ref']} UUID {container['uuid']} on {store['id']} "
        f"(partition UUID {store['uuid']}), {human(store['size'])}, "
        f"used {human(container['ceiling'] - container['free'])}, free {human(container['free'])}"
        f"{', BOOTED (the running macOS)' if booted else ''}",
        "partitions now: " + ", ".join(f"{p['id']} {p['type']} @{p['offset']} {p['size']}"
                                       for p in disk["parts"]),
        f"from internal apply: stub {stub['id']} (partition {stub['uuid']}, container "
        f"{stub_container['uuid']}), ESP {esp['id']} {ESP_LABEL} (PARTUUID {esp['uuid']})",
        f"to add: Windows {human(windows_bytes)}, Microsoft Basic Data, unformatted, between the "
        f"macOS container and the stub; unallocated there now {human(gap)}",
    ]
    plan.checks += [
        f"stub {stub['id']} and ESP {esp['id']} ({ESP_LABEL}) from internal apply stay where they "
        f"are; {ESP_LABEL} stays the only EFI partition",
        f"no Microsoft Basic Data partition on {disk['id']} yet",
    ]
    if esp["name"] != ESP_LABEL:
        plan.notes.append(f"diskutil reports no label for the ESP (an unmounted newfs_msdos volume "
                          f"does that); apply reads its FAT32 boot sector first, read-only, and "
                          f"refuses unless it says {ESP_LABEL}")
    if shrink:
        check_margin(plan, container, new_size, margin, layout.reader.limits(store["id"]))
        plan.step([DISKUTIL, "apfs", "resizeContainer", store["id"], str(new_size)],
                  f"shrink macOS container {container['uuid']} from {store['size']} to "
                  f"{new_size} bytes (-{human(shrink)}); its data stays",
                  {"store": store["uuid"], "size": new_size})
    plan.step([DISKUTIL, "addPartition", store["id"], f"%{BASIC_DATA_TYPE}%", "%noformat%",
               str(windows_bytes)],
              "Windows partition right after the macOS container, before the stub; Glass "
              "formats it NTFS (j773g-install.cmd, FORMAT_TARGET=YES, TARGET_BUS=nvme)",
              {"size": windows_bytes, "before": stub["uuid"]})
    plan.notes += [
        "only the macOS container shrinks; ISC, the stub, the ESP and Recovery keep their place "
        "and size, and the startup disk is not changed",
        "undo with internal-windows revert (it erases the Windows partition and grows the "
        "container back); `internal revert` refuses while the Windows partition is there",
        "Windows here boots from ANS (AppleNvme internal-boot package): no front USB disk, "
        "which today runs at USB 2 only",
    ]
    return plan, {"disk": disk, "store": store, "container": container, "new_size": new_size,
                  "shrink": shrink, "windows_bytes": windows_bytes, "booted": booted,
                  "stub": stub, "esp": esp, "label": label}


def plan_revert(layout, state, image=None):
    """What apply added, from its state file, checked against the live disk."""
    mode = state["mode"]
    plan = Plan(mode, "revert-plan")
    disk = internal_disk(layout, image) if mode in ("internal", "internal-windows") else \
        corsair_disk(layout, state.get("model", CORSAIR_MODEL), image)
    store_uuid = state["store_uuid"]
    _, store = layout.disk_of_part(store_uuid)
    if store is None or store not in disk["parts"]:
        raise Refusal(f"the macOS container's partition {store_uuid} is not on {disk['id']}")
    container = layout.container_on(store_uuid)
    if container is None or container["uuid"] != state["container_uuid"]:
        raise Refusal("the macOS container changed since apply")
    added = state["added"]
    parts = {p["uuid"]: p for p in disk["parts"]}
    after = [p for p in disk["parts"] if p["offset"] > store["offset"]]
    expected = [a["uuid"] for a in added]
    # internal-windows leaves the stub, the ESP and Recovery after its partition: they must be
    # exactly where apply found them.
    kept = {k["uuid"]: k for k in state.get("kept", [])} if mode == "internal-windows" else {}
    for uuid, k in kept.items():
        p = parts.get(uuid)
        if p is None or (p["type"], p["offset"], p["size"]) != (k["type"], k["offset"], k["size"]):
            raise Refusal(f"partition {uuid} ({k['type']}) is not where internal-windows apply left it")
    present = [p["uuid"] for p in after if p["uuid"] in expected]
    others = [p for p in after if p["uuid"] not in expected and p["uuid"] not in kept
              and p["type"] != "Apple_APFS_Recovery"]
    if others:
        raise Refusal(f"other partitions after the container: {[p['id'] for p in others]}")
    order = [p["uuid"] for p in after if p["uuid"] in expected]
    if order != [u for u in expected if u in parts]:
        raise Refusal("the added partitions are not in the order apply made them")
    if kept and present and after[0]["uuid"] != present[0]:
        raise Refusal("the Windows partition is not the first after the macOS container")
    plan.facts.append(f"state {state['path']}")
    for a in reversed(added):
        p = parts.get(a["uuid"])
        if p is None:
            plan.notes.append(f"{a['kind']} {a['uuid']} is gone already")
            continue
        if p["size"] != a["size"]:
            raise Refusal(f"{a['kind']} {p['id']} is {p['size']} bytes, apply made {a['size']}")
        if a["kind"] == "stub":
            c = layout.container_on(p["uuid"])
            if c is None or c["uuid"] != a.get("container_uuid"):
                raise Refusal("the stub container is not the one apply made")
            plan.step([DISKUTIL, "apfs", "deleteContainer", c["ref"]],
                      f"delete the aura stub container {c['uuid']} (its partition {p['uuid']} "
                      "becomes free space); its startup policy stays orphaned in the iSC, unused",
                      {"uuid": p["uuid"]})
        else:
            plan.step([DISKUTIL, "eraseVolume", "free", "free", p["id"]],
                      f"remove the {a['kind']} partition {p['uuid']} (it becomes free space)",
                      {"uuid": p["uuid"]})
    plan.step([DISKUTIL, "apfs", "resizeContainer", store["id"], "0"],
              f"grow macOS container {container['uuid']} over all the free space after it",
              {"store": store_uuid})
    plan.notes.append(f"nothing else on {disk['id']} changes; expected final size of "
                      f"{store['id']}: {state['store_size_before']} bytes (or more)")
    if kept:
        plan.notes.append("the free space ends at the stub: the stub, the ESP and Recovery do "
                          "not move, and `internal revert` can follow")
    return plan, {"disk": disk, "store": store, "container": container, "present": present}


# --- corsair-whole: which disk ------------------------------------------------------------------

def _text(value):
    return value.strip() if isinstance(value, str) else value


def nvme_devices(ioreg, profiler):
    """One record per whole NVMe disk: the controller's and the namespace's facts from ioreg
    (IONVMeController and its subclasses, such as the internal ANS controller), and the
    system_profiler SPNVMeDataType entry with the same BSD name (None when it has none)."""
    found = []

    def walk(node, ctrl, ns):
        if not isinstance(node, dict):
            return
        if "Serial Number" in node and "Model Number" in node:
            ctrl = node
        if "Device Characteristics" in node:
            ns = node
        if node.get("IOObjectClass") == "IOMedia" and node.get("Whole") is True \
                and node.get("BSD Name"):
            chars = (ns or {}).get("Device Characteristics") or {}
            proto = (ns or {}).get("Protocol Characteristics") or {}
            ctrl = ctrl or {}
            found.append({
                "bsd": node["BSD Name"],
                "serial": _text(ctrl.get("Serial Number")),
                "model": _text(ctrl.get("Model Number")),
                "location": _text(ctrl.get("Physical Interconnect Location")
                                  or proto.get("Physical Interconnect Location")),
                "interconnect": _text(ctrl.get("Physical Interconnect")
                                      or proto.get("Physical Interconnect")),
                "ns_serial": _text(chars.get("Serial Number")),
                "ns_model": _text(chars.get("Product Name")),
                "block": (ns or {}).get("Logical Block Size"),
                "size": node.get("Size")})
            return                      # its partitions are not disks
        for child in node.get("IORegistryEntryChildren") or []:
            walk(child, ctrl, ns)

    for root in ioreg if isinstance(ioreg, list) else [ioreg]:
        walk(root, None, None)
    entries = {}

    def walk_profiler(node):
        if isinstance(node, dict):
            # (system_profiler's _properties table also has keys named bsd_name: dicts)
            if isinstance(node.get("bsd_name"), str) and isinstance(node.get("device_serial"), str):
                entries[node["bsd_name"]] = {"serial": _text(node.get("device_serial")),
                                             "model": _text(node.get("device_model")),
                                             "size": node.get("size_in_bytes")}
            for value in node.values():
                walk_profiler(value)
        elif isinstance(node, list):
            for value in node:
                walk_profiler(value)

    walk_profiler(profiler)
    for device in found:
        device["profiler"] = entries.get(device["bsd"])
    return found


def containers_on(layout, disk):
    ids = {p["uuid"] for p in disk["parts"]}
    return [c for c in layout.containers if len(c["stores"]) == 1 and c["stores"][0]["uuid"] in ids]


def mounts_on(layout, disk):
    """(identifier, mount point) of every mounted partition of `disk` and APFS volume on it."""
    found = []
    idents = [p["id"] for p in disk["parts"]] + \
        [v["id"] for c in containers_on(layout, disk) for v in c["volumes"]]
    for ident in idents:
        try:
            point = layout.reader.info(ident).get("MountPoint")
        except Refusal:
            continue
        if point:
            found.append((ident, point))
    return found


def corsair_whole_disk(layout, devices, label, image=None, identity=None):
    """The Corsair for corsair-whole, or Refusal. Every source must agree: the NVMe serial
    (ioreg controller, ioreg namespace, system_profiler), the model (the same three and
    diskutil), the size (ioreg, system_profiler, diskutil), the 512-byte logical block (ioreg,
    diskutil), Device Location External (ioreg, diskutil) and PCI-Express. It must not hold the
    running macOS, the project's J773GESP or the AuraJ773G stub. With an image, `identity`
    (the JSON given with --test-identity) stands in for ioreg and system_profiler, and only the
    image attached from that path can be the disk."""
    checks = []
    if image:
        disks = [d for d in layout.disks.values() if is_image(layout, d, image)]
        if len(disks) != 1:
            raise Refusal(f"expected exactly one GPT disk image attached from {image}, found "
                          f"{[d['id'] for d in disks]}")
        disk = disks[0]
        if not isinstance(identity, dict):
            raise Refusal("--test-image needs --test-identity: the NVMe facts (model, serial, "
                          "location, interconnect, block) an image cannot carry")
        size = identity.get("size", disk["size"])
        facts = {"bsd": disk["id"], "serial": _text(identity.get("serial")),
                 "model": _text(identity.get("model")), "location": _text(identity.get("location")),
                 "interconnect": _text(identity.get("interconnect")),
                 "ns_serial": _text(identity.get("serial")), "ns_model": _text(identity.get("model")),
                 "block": identity.get("block"), "size": size,
                 "profiler": {"serial": _text(identity.get("serial")),
                              "model": _text(identity.get("model")), "size": size}}
        checks.append(f"{disk['id']} is the disk image {image} (--test-identity stands in for "
                      "ioreg and system_profiler)")
    else:
        matches = [d for d in devices or [] if CORSAIR_SERIAL in
                   (d.get("serial"), d.get("ns_serial"), (d.get("profiler") or {}).get("serial"))]
        if not matches:
            raise Refusal(f"no NVMe disk with serial {CORSAIR_SERIAL} (ioreg IONVMeController, "
                          "system_profiler SPNVMeDataType): the enclosure must be on a rear "
                          "Thunderbolt port; over USB the bridge hides the NVMe serial and this "
                          "mode refuses")
        if len(matches) > 1:
            raise Refusal(f"{len(matches)} disks claim serial {CORSAIR_SERIAL}: "
                          f"{[d['bsd'] for d in matches]}")
        facts = matches[0]
        disk = layout.disks.get(facts["bsd"])
        if disk is None:
            raise Refusal(f"{facts['bsd']} (serial {CORSAIR_SERIAL}) is not a GPT disk that "
                          "diskutil reads")
    info = disk["info"]
    profiler = facts.get("profiler")
    if profiler is None:
        raise Refusal(f"system_profiler SPNVMeDataType has no entry for {disk['id']}")

    def same(what, values, expected):
        wrong = {k: v for k, v in values.items() if v != expected}
        if wrong:
            raise Refusal(f"{what} of {disk['id']} is not {expected!r}: {wrong}")
        checks.append(f"{what} {expected!r} ({', '.join(values)})")

    same("NVMe serial", {"ioreg controller": facts.get("serial"),
                         "ioreg namespace": facts.get("ns_serial"),
                         "system_profiler": profiler.get("serial")}, CORSAIR_SERIAL)
    models = {"ioreg controller": facts.get("model"), "ioreg namespace": facts.get("ns_model"),
              "system_profiler": profiler.get("model")}
    if not image:
        models["diskutil MediaName"] = _text(info.get("MediaName"))
    same("model", models, CORSAIR_MODEL)
    same("size", {"ioreg IOMedia": facts.get("size"), "system_profiler": profiler.get("size"),
                  "diskutil": disk["size"]}, CORSAIR_BYTES)
    # diskutil's own DeviceBlockSize, not Layout's block (which falls back to 512 when diskutil
    # says nothing): a silent source is a mismatch here, never a pass.
    same("logical block size", {"ioreg": facts.get("block"),
                                "diskutil": info.get("DeviceBlockSize")}, CORSAIR_BLOCK)
    external = info.get("Internal") is False and info.get("OSInternalMedia") is not True
    same("Device Location", {"ioreg": facts.get("location"),
                             "diskutil": "External" if external else "Internal"}, "External")
    if image:
        same("interconnect", {"--test-identity": facts.get("interconnect")}, "PCI-Express")
    else:
        same("interconnect", {"ioreg": facts.get("interconnect"),
                              "diskutil BusProtocol": info.get("BusProtocol")}, "PCI-Express")
        if info.get("VirtualOrPhysical") != "Physical" or info.get("WholeDisk") is not True:
            raise Refusal(f"{disk['id']} is not a physical whole disk")
    booted = layout.booted_disk()
    if booted == disk["id"] or any(c["ref"] == layout.booted_container
                                   for c in containers_on(layout, disk)):
        raise Refusal(f"{disk['id']} holds the running macOS: corsair-whole never erases the "
                      "disk macOS started from")
    checks.append(f"{disk['id']} is not the running macOS's disk (booted from {booted})")
    for p in disk["parts"]:
        if p["uuid"].upper() == PROJECT_ESP_PARTUUID or p["name"] == ESP_LABEL:
            raise Refusal(f"{disk['id']} holds the project ESP {ESP_LABEL} ({p['id']})")
    for c in containers_on(layout, disk):
        if any(v["name"] in (label, f"{label} - Data") for v in c["volumes"]):
            raise Refusal(f"{disk['id']} holds the {label} stub (container {c['uuid']})")
    checks.append(f"{disk['id']} holds neither {ESP_LABEL} nor the {label} stub")
    return disk, facts, checks


# --- corsair-whole: the new table ---------------------------------------------------------------

def whole_partitions(size, block):
    """First and last usable LBA of a 128-entry GPT on `size` bytes, and the three partitions:
    ESP 1 GiB at 1 MiB, MSR 16 MiB after it, Windows from there to the last 1 MiB boundary
    before the backup table."""
    span = -(-GPT_ENTRIES * GPT_ENTRY_SIZE // block)
    first, last = 2 + span, size // block - 2 - span
    esp = -(-first * block // MIB) * MIB
    msr = esp + WHOLE_ESP_BYTES
    win = msr + WHOLE_MSR_BYTES
    end = (last + 1) * block // MIB * MIB
    return first, last, [
        {"kind": "esp", "type": EFI_TYPE, "offset": esp, "size": WHOLE_ESP_BYTES,
         "name": WHOLE_NAMES["esp"]},
        {"kind": "msr", "type": MSR_TYPE, "offset": msr, "size": WHOLE_MSR_BYTES,
         "name": WHOLE_NAMES["msr"]},
        {"kind": "windows", "type": BASIC_DATA_TYPE, "offset": win, "size": end - win,
         "name": WHOLE_NAMES["windows"]}]


def guid_text(raw):
    return str(uuid.UUID(bytes_le=bytes(raw))).upper()


def gpt_tables(size, block, disk_guid, parts):
    """The protective MBR and primary GPT (LBA 0 to first usable - 1) and the backup table and
    header (the last span + 1 LBAs) for `parts` (type, uuid, offset, size, name in bytes).
    Returns (head, tail, byte offset of tail, first usable LBA, last usable LBA)."""
    total = size // block
    span = -(-GPT_ENTRIES * GPT_ENTRY_SIZE // block)
    first, last = 2 + span, total - 2 - span
    table = bytearray(span * block)
    if len(parts) > GPT_ENTRIES:
        raise Refusal("too many partitions")
    for i, p in enumerate(parts):
        start, count = p["offset"] // block, p["size"] // block
        name = p["name"].encode("utf-16-le")
        if p["offset"] % block or p["size"] % block or count < 1 or start < first \
                or start + count - 1 > last or len(name) > 72:
            raise Refusal(f"partition {p} does not fit the GPT of {size} bytes")
        struct.pack_into("<16s16sQQQ72s", table, i * GPT_ENTRY_SIZE,
                         uuid.UUID(p["type"]).bytes_le, uuid.UUID(p["uuid"]).bytes_le,
                         start, start + count - 1, p.get("attributes", 0), name)
    crc = zlib.crc32(bytes(table[:GPT_ENTRIES * GPT_ENTRY_SIZE]))

    def header(my, alternate, entries):
        h = bytearray(92)
        struct.pack_into("<8sIII", h, 0, b"EFI PART", 0x00010000, 92, 0)
        struct.pack_into("<QQQQ", h, 24, my, alternate, first, last)
        h[56:72] = uuid.UUID(disk_guid).bytes_le
        struct.pack_into("<QIII", h, 72, entries, GPT_ENTRIES, GPT_ENTRY_SIZE, crc)
        struct.pack_into("<I", h, 16, zlib.crc32(bytes(h)))
        return bytes(h) + bytes(block - 92)

    mbr = bytearray(block)
    mbr[446:462] = struct.pack("<B3sB3sII", 0, b"\x00\x02\x00", 0xEE, b"\xff\xff\xff", 1,
                               min(total - 1, 0xFFFFFFFF))
    mbr[510:512] = b"\x55\xaa"
    head = bytes(mbr) + header(1, total - 1, 2) + bytes(table)
    tail = bytes(table) + header(total - 1, 1, total - 1 - span)
    return head, tail, (total - 1 - span) * block, first, last


def read_gpt(dev, block):
    """Both GPT copies of a raw device, parsed and CRC-checked (read-only)."""
    fd = os.open(dev, os.O_RDONLY)
    try:
        size = device_size(fd)

        def header_at(lba):
            h = os.pread(fd, block, lba * block)
            if h[:8] != b"EFI PART":
                return None
            hsize, crc = struct.unpack_from("<II", h, 12)
            check = bytearray(h[:hsize])
            check[16:20] = bytes(4)
            my, alternate, first, last = struct.unpack_from("<QQQQ", h, 24)
            entries_lba, count, esize, ecrc = struct.unpack_from("<QIII", h, 72)
            raw = os.pread(fd, count * esize, entries_lba * block) if count * esize <= 1 << 20 \
                else b""
            return {"ok": zlib.crc32(bytes(check)) == crc and zlib.crc32(raw) == ecrc,
                    "my": my, "alternate": alternate, "first": first, "last": last,
                    "disk_guid": guid_text(h[56:72]), "entries_lba": entries_lba,
                    "count": count, "esize": esize, "raw": raw}

        mbr = os.pread(fd, block, 0)
        primary, backup = header_at(1), header_at(size // block - 1)
    finally:
        os.close(fd)
    entries = []
    if primary:
        raw = primary["raw"]
        for i in range(primary["count"]):
            e = raw[i * primary["esize"]:(i + 1) * primary["esize"]]
            if len(e) < 128 or e[:16] == bytes(16):
                continue
            start, end, attributes = struct.unpack_from("<QQQ", e, 32)
            entries.append({"index": i + 1, "type": guid_text(e[:16]), "uuid": guid_text(e[16:32]),
                            "first": start, "last": end, "attributes": attributes,
                            "name": e[56:128].decode("utf-16-le", "replace").rstrip("\0")})
    same = bool(primary and backup and primary["raw"] == backup["raw"])
    for h in (primary, backup):
        if h:
            h["entries_sha256"] = hashlib.sha256(h.pop("raw")).hexdigest()
    return {"bytes": size, "block": block, "pmbr": mbr[450] == 0xEE and mbr[510:512] == b"\x55\xaa",
            "primary": primary, "backup": backup, "tables_match": same, "entries": entries}


def fat32_boot(part_id, block):
    """Label and geometry of a FAT32 boot sector read raw from the partition (no mount)."""
    fd = os.open(f"/dev/r{part_id}", os.O_RDONLY)
    try:
        s = os.pread(fd, max(block, 512), 0)
    finally:
        os.close(fd)
    if s[510:512] != b"\x55\xaa" or s[0x52:0x5a] != b"FAT32   ":
        return None
    bps, spc, reserved, fats = struct.unpack_from("<HBHB", s, 11)
    total, = struct.unpack_from("<I", s, 32)
    fat_size, = struct.unpack_from("<I", s, 36)
    clusters = (total - reserved - fats * fat_size) // spc if spc else 0
    return {"label": s[0x47:0x52].decode("ascii", "replace").rstrip(), "bytes_per_sector": bps,
            "sectors_per_cluster": spc, "total_sectors": total, "clusters": clusters}


def raw_is_zero(dev, offset, length):
    fd = os.open(dev, os.O_RDONLY)
    try:
        return os.pread(fd, length, offset) == bytes(length)
    finally:
        os.close(fd)


def is_whole_layout(disk):
    parts = disk["parts"]
    return len(parts) == 3 and parts[0]["type"] in ("EFI", EFI_TYPE) \
        and parts[1]["type"] in ("Microsoft Reserved", MSR_TYPE) \
        and parts[2]["type"] in BASIC_DATA_NAMES and parts[0]["offset"] == MIB \
        and parts[0]["size"] == WHOLE_ESP_BYTES and parts[1]["size"] == WHOLE_MSR_BYTES


def describe_destroyed(layout, disk):
    """What erasing `disk` loses, partition by partition, APFS containers with their volumes."""
    mounted = dict(mounts_on(layout, disk))
    lines, records = [], []
    for p in disk["parts"]:
        line = (f"  {p['id']} {p['type']} PARTUUID {p['uuid']} @{p['offset']} {human(p['size'])}"
                f"{' name ' + repr(p['name']) if p['name'] else ''}"
                f"{' fs ' + p['fs'] if p.get('fs') else ''}"
                f"{' MOUNTED at ' + mounted[p['id']] if p['id'] in mounted else ''}")
        record = {"id": p["id"], "type": p["type"], "uuid": p["uuid"], "offset": p["offset"],
                  "size": p["size"], "name": p["name"]}
        c = layout.container_on(p["uuid"])
        if c is not None:
            used = c["ceiling"] - c["free"]
            line += f" -> APFS container {c['ref']} {c['uuid']}, used {human(used)}:"
            vols = []
            for v in c["volumes"]:
                where = mounted.get(v["id"])
                vols.append(f"{v['name']!r} ({'/'.join(v['roles']) or 'no role'}, "
                            f"{human(v['used'])}{', MOUNTED at ' + where if where else ''})")
            line += " " + "; ".join(vols)
            record["container"] = {"uuid": c["uuid"], "ref": c["ref"], "used": used,
                                   "volumes": [{"uuid": v["uuid"], "name": v["name"],
                                                "roles": v["roles"], "used": v["used"]}
                                               for v in c["volumes"]]}
        lines.append(line)
        records.append(record)
    return lines, records


def plan_corsair_whole(layout, devices, label, reinitialize=False, image=None, identity=None):
    plan = Plan("corsair-whole", "plan")
    plan.resolve = ("before each step the disk is identified again by NVMe serial, model, size, "
                    "block size and location")
    disk, facts, checks = corsair_whole_disk(layout, devices, label, image, identity)
    plan.checks += checks
    block, size, ident = disk["block"], disk["size"], disk["id"]
    windows_now = [p for p in disk["parts"] if p["type"] in BASIC_DATA_NAMES or p.get("fs") == "ntfs"]
    if not reinitialize:
        if is_whole_layout(disk):
            raise Refusal(f"{ident} already holds the corsair-whole layout (ESP "
                          f"{disk['parts'][0]['uuid']}, MSR, Windows {disk['parts'][2]['uuid']}): "
                          "nothing to do; `verify` prints its PARTUUIDs, --reinitialize erases "
                          "it again, Windows included")
        if windows_now:
            raise Refusal(f"{ident} holds a Microsoft Basic Data or NTFS partition "
                          f"({windows_now[0]['id']} {windows_now[0]['uuid']}): a Windows may be on "
                          "it; --reinitialize to erase it anyway")
    first, last, parts = whole_partitions(size, block)
    for p in parts:
        p["uuid"] = str(uuid.uuid4()).upper()
    disk_guid = str(uuid.uuid4()).upper()
    windows = parts[2]
    zero = [(first * block, windows["offset"] + WHOLE_HEAD_ZERO),
            (windows["offset"] + windows["size"] - WHOLE_TAIL_ZERO, (last + 1) * block)]
    lines, destroyed = describe_destroyed(layout, disk)
    mounted = mounts_on(layout, disk)
    plan.facts += [
        f"disk {ident}: {CORSAIR_MODEL}, NVMe serial {CORSAIR_SERIAL}, {human(size)}, block "
        f"{block}, Device Location External, PCI-Express"
        f"{' (IMAGE ' + str(image) + ')' if image else ' (Thunderbolt)'}",
        f"TO DESTROY: everything on {ident} ({len(disk['parts'])} partition(s)):"] + \
        (lines or ["  (no partitions)"]) + [
        "mounted now (apply unmounts them first): " +
        (", ".join(f"{i} at {m}" for i, m in mounted) if mounted else "nothing"),
        f"TO CREATE: GPT with {GPT_ENTRIES} entries, disk GUID {disk_guid} (new, random), "
        f"usable LBA {first}-{last}:"]
    for i, p in enumerate(parts, 1):
        plan.facts.append(
            f"  {i} {p['kind']:<8} type {p['type']} PARTUUID {p['uuid']} bytes {p['offset']}-"
            f"{p['offset'] + p['size'] - 1} ({human(p['size'])}), LBA {p['offset'] // block}-"
            f"{(p['offset'] + p['size']) // block - 1}, name {p['name']!r}"
            + (f", FAT32 {WHOLE_ESP_LABEL}" if p["kind"] == "esp" else ", unformatted"))
    plan.step([DISKUTIL, "unmountDisk", ident],
              f"unmount every volume of {ident} and of the APFS containers on it; a busy volume "
              "stops apply here (--force-unmount uses `unmountDisk force`)")
    plan.step([DISKUTIL, "eraseDisk", "free", "EMPTY", "GPT", ident],
              "diskutil deletes the APFS container(s) and writes a new GPT; it always adds its "
              "own 200 MiB EFI partition at LBA 40 (measured on a 2 TB image), which step 4 "
              "drops: `partitionDisk` cannot make this layout (it adds that EFI before the "
              "requested ESP and does not align the ESP and MSR to 1 MiB), and /usr/sbin/gpt "
              "refuses to write without root, so it could not be tested on an image")
    plan.step(["<zero>", f"/dev/r{ident}"] + [f"{a}-{b - 1}" for a, b in zero],
              "zero the gap before the ESP, the ESP, the MSR and the first 16 MiB of Windows, "
              "and its last 1 MiB up to the backup table: no stale file system signature is left")
    plan.step(["<write-gpt>", f"/dev/r{ident}", "PMBR", f"primary=LBA1-{first - 1}",
               f"backup=LBA{last + 1}-{size // block - 1}"],
              "protective MBR and both GPT copies with exactly the three entries above, "
              "written raw in the same open as step 3; on close macOS reads the new table")
    plan.step([NEWFS_MSDOS, "-F", "32", "-c", str(FAT32_CLUSTER_SECTORS), "-v", WHOLE_ESP_LABEL,
               "/dev/r<esp>"], "FAT32 on the ESP (found by its PARTUUID)")
    plan.step(["<verify>", ident],
              "read both GPT copies back (CRCs, entries, disk GUID), the three partitions in "
              "diskutil by PARTUUID, the FAT32 boot sector label, zeroes at the start of the MSR "
              "and Windows; then print the PARTUUIDs and save them in corsair-whole.json/.env")
    plan.notes += [
        "NO WAY BACK: the old macOS, its data and the EFI partition are erased; apply keeps the "
        "old GPT (gpt-before.bin), the first and last MiB of the disk, and every diskutil plist "
        "in its state folder, but no data",
        "the ESP and Windows PARTUUIDs are new and random: apply prints them at the end and "
        "writes corsair-whole.json and corsair-whole.env (Mu and Glass's installer use them); "
        "`corsair-whole verify` prints them again later",
        "Windows stays unformatted (RAW): Glass formats it NTFS (FORMAT_TARGET=YES); the ESP is "
        f"empty, FAT32, labelled {WHOLE_ESP_LABEL}, never J773GESP",
        f"block size: this table is for {block}-byte blocks, what the disk reports over "
        "Thunderbolt. Over USB the ASM2464PD bridge reports its own block size: if it says 4096 "
        "the table and the FAT32 ESP are unreadable there. Check it before installing, with the "
        "enclosure on a front USB-C port: `diskutil info <disk> | grep 'Device Block Size'` must "
        "say 512 Bytes and `diskutil list` must show the three partitions "
        "(docs/j773g-install.md, 'Corsair entero')",
    ]
    if mounted:
        plan.notes.append("whatever lives on those volumes goes too, for example the "
                          "DualBootM4/scratch folder when it points to this disk")
    return plan, {"disk": disk, "facts": facts, "parts": parts, "disk_guid": disk_guid,
                  "first": first, "last": last, "zero": zero, "destroyed": destroyed,
                  "containers": [c["uuid"] for c in containers_on(layout, disk)]}


def whole_status(layout, disk, raw, planned=None, fresh=False):
    """Check that `disk` holds the corsair-whole layout (and, with `planned`, the exact
    PARTUUIDs and disk GUID apply chose). With `raw` (root, or an image), also both GPT copies,
    the FAT32 boot sector and, when `fresh`, the zeroes at the start of MSR and Windows."""
    block, size = disk["block"], disk["size"]
    first, last, expect = whole_partitions(size, block)
    parts = disk["parts"]
    names = [("EFI", EFI_TYPE), ("Microsoft Reserved", MSR_TYPE), BASIC_DATA_NAMES]
    if len(parts) != 3 or any(p["type"] not in n for p, n in zip(parts, names)) \
            or any((p["offset"], p["size"]) != (e["offset"], e["size"]) for p, e in zip(parts, expect)):
        raise Refusal(f"{disk['id']} does not hold the corsair-whole layout: "
                      f"{[(p['id'], p['type'], p['offset'], p['size']) for p in parts]}")
    status = {"disk": disk["id"], "bytes": size, "block": block}
    for p, e in zip(parts, expect):
        status[e["kind"]] = {"partuuid": p["uuid"].upper(), "id": p["id"], "offset": p["offset"],
                             "size": p["size"], "lba_first": p["offset"] // block,
                             "lba_last": (p["offset"] + p["size"]) // block - 1}
    if planned:
        for e, p in zip(planned["parts"], parts):
            if p["uuid"].upper() != e["uuid"]:
                raise Refusal(f"{p['id']} has PARTUUID {p['uuid']}, apply wrote {e['uuid']}")
    if not raw:
        status["raw"] = "not read (needs root): GPT copies and the ESP label unchecked"
        return status
    gpt = read_gpt(f"/dev/r{disk['id']}", block)
    pri, bak = gpt["primary"], gpt["backup"]
    total = size // block
    span = -(-GPT_ENTRIES * GPT_ENTRY_SIZE // block)
    if not (gpt["pmbr"] and pri and bak and pri["ok"] and bak["ok"] and gpt["tables_match"]
            and pri["my"] == 1 and pri["alternate"] == total - 1 and bak["my"] == total - 1
            and bak["alternate"] == 1 and (pri["first"], pri["last"]) == (first, last)
            and (bak["first"], bak["last"]) == (first, last) and pri["entries_lba"] == 2
            and bak["entries_lba"] == total - 1 - span
            and pri["disk_guid"] == bak["disk_guid"]):
        raise Refusal(f"the GPT of {disk['id']} does not read back intact: "
                      f"{ {k: v for k, v in gpt.items() if k != 'entries'} }")
    want = [{"index": i, "type": e["type"], "uuid": p["uuid"].upper(),
             "first": e["offset"] // block, "last": (e["offset"] + e["size"]) // block - 1,
             "attributes": 0, "name": e["name"]}
            for i, (e, p) in enumerate(zip(expect, parts), 1)]
    if gpt["entries"] != want:
        raise Refusal(f"GPT entries {gpt['entries']} are not {want}")
    if planned and pri["disk_guid"] != planned["disk_guid"]:
        raise Refusal(f"disk GUID {pri['disk_guid']}, apply wrote {planned['disk_guid']}")
    status["disk_guid"] = pri["disk_guid"]
    boot = fat32_boot(parts[0]["id"], block)
    if not boot or boot["label"] != WHOLE_ESP_LABEL or boot["bytes_per_sector"] != block \
            or boot["total_sectors"] != WHOLE_ESP_BYTES // block or boot["clusters"] < 65525:
        raise Refusal(f"the ESP {parts[0]['id']} is not the FAT32 {WHOLE_ESP_LABEL} apply makes: "
                      f"{boot}")
    status["esp"]["fat32"] = boot
    dev = f"/dev/r{disk['id']}"
    status["msr"]["zero_start"] = raw_is_zero(dev, parts[1]["offset"], 64 * 1024)
    status["windows"]["raw_start"] = raw_is_zero(dev, parts[2]["offset"], 64 * 1024)
    if fresh and not (status["msr"]["zero_start"] and status["windows"]["raw_start"]):
        raise Refusal("the MSR or the Windows partition does not start with zeroes")
    return status


# --- doing it -----------------------------------------------------------------------------------

class Runner:
    def __init__(self, reader, state_dir, image=None, log=print):
        self.reader, self.state_dir, self.image, self.log = reader, Path(state_dir), image, log
        self.state_dir.mkdir(parents=True, exist_ok=True)

    def journal(self, name, data):
        path = self.state_dir / name
        tmp = path.with_suffix(path.suffix + ".tmp")
        tmp.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n")
        os.replace(tmp, path)

    def run(self, argv, inp=None):
        self.log("+ " + " ".join(quote(a) for a in argv))
        started = time.time()
        out = subprocess.run(argv, input=inp, capture_output=True, text=True, check=False)
        with open(self.state_dir / "commands.log", "a") as stream:
            stream.write(f"$ {' '.join(argv)}\n{out.stdout}{out.stderr}exit {out.returncode} "
                         f"({time.time() - started:.1f}s)\n")
        if out.returncode:
            said = (out.stderr.strip() or out.stdout.strip())[-400:]
            raise Refusal(f"{' '.join(argv[:2])} failed ({out.returncode}): {said}")
        return out.stdout

    def layout(self):
        return Layout(self.reader)


DKIOCGETBLOCKSIZE = 0x40046418      # _IOR('d', 24, uint32_t), <sys/disk.h>
DKIOCGETBLOCKCOUNT = 0x40086419     # _IOR('d', 25, uint64_t)


def device_size(fd):
    """Bytes of an open disk device, from its own block size and count (lseek(SEEK_END) gives 0
    for /dev/rdiskN on macOS), or of a regular file."""
    import fcntl
    try:
        block, = struct.unpack("<I", fcntl.ioctl(fd, DKIOCGETBLOCKSIZE, bytes(4)))
        count, = struct.unpack("<Q", fcntl.ioctl(fd, DKIOCGETBLOCKCOUNT, bytes(8)))
        return block * count
    except OSError:
        return os.lseek(fd, 0, os.SEEK_END)


def save_gpt(disk_id, block, out):
    """Copy the primary and backup GPT (header + entries) of /dev/rdiskN, with CRC checks."""
    dev = f"/dev/r{disk_id}"
    fd = os.open(dev, os.O_RDONLY)
    try:
        size = device_size(fd)
        head = os.pread(fd, 2 * block, 0)
        header = head[block:2 * block]
        if header[:8] != b"EFI PART":
            raise Refusal(f"{dev}: no GPT header at LBA 1")
        hsize, = struct.unpack_from("<I", header, 12)
        crc = struct.unpack_from("<I", header, 16)[0]
        check = bytearray(header[:hsize])
        check[16:20] = b"\0\0\0\0"
        if zlib.crc32(bytes(check)) != crc:
            raise Refusal(f"{dev}: primary GPT header CRC mismatch")
        backup_lba, = struct.unpack_from("<Q", header, 32)
        entries_lba, count, esize, ecrc = struct.unpack_from("<QIII", header, 72)
        disk_guid = header[56:72]
        span = (count * esize + block - 1) // block
        primary = os.pread(fd, (entries_lba + span) * block, 0)
        entries = primary[entries_lba * block:entries_lba * block + count * esize]
        if zlib.crc32(entries) != ecrc:
            raise Refusal(f"{dev}: primary GPT entries CRC mismatch")
        bheader = os.pread(fd, block, backup_lba * block)
        b_entries_lba, = struct.unpack_from("<Q", bheader, 72)
        backup = os.pread(fd, (backup_lba + 1 - b_entries_lba) * block, b_entries_lba * block)
    finally:
        os.close(fd)
    out = Path(out)
    out.write_bytes(primary)
    out.with_name(out.name + ".backup").write_bytes(backup)
    guid = disk_guid
    text = "%08X-%04X-%04X-%s-%s" % (struct.unpack_from("<I", guid, 0)[0],
                                     struct.unpack_from("<H", guid, 4)[0],
                                     struct.unpack_from("<H", guid, 6)[0],
                                     guid[8:10].hex().upper(), guid[10:16].hex().upper())
    return {"device": dev, "bytes": size, "block": block, "disk_guid": text,
            "primary": out.name, "primary_sha256": hashlib.sha256(primary).hexdigest(),
            "backup": out.name + ".backup", "backup_lba": backup_lba,
            "backup_sha256": hashlib.sha256(backup).hexdigest()}


def fat32_label(part_id, block):
    """The volume label in a FAT32 boot sector, read from the raw partition (no mount)."""
    fd = os.open(f"/dev/r{part_id}", os.O_RDONLY)
    try:
        sector = os.pread(fd, max(block, 512), 0)
    finally:
        os.close(fd)
    if sector[510:512] != b"\x55\xaa" or sector[0x52:0x5a] != b"FAT32   ":
        return None
    return sector[0x47:0x52].decode("ascii", "replace").rstrip()


def size_ok(made, requested):
    """diskutil may round a partition that does not fill its free extent down by up to 1 MiB
    (seen on a 2 TB image); never up, never by more."""
    return requested - 2 * MIB <= made <= requested


def follows(new, previous):
    """`new` starts right after `previous`, or at the next 1 MiB boundary (diskutil aligns a
    %noformat% partition that does not fill its free extent)."""
    end = previous["offset"] + previous["size"]
    return 0 <= new["offset"] - end < MIB


def resolve(runner, part_uuid):
    layout = runner.layout()
    disk, part = layout.disk_of_part(part_uuid)
    if part is None:
        raise Refusal(f"partition {part_uuid} vanished")
    return layout, disk, part


def apply_internal(args, runner, plan, ctx):
    layout0 = runner.layout()
    disk_id, store_uuid = ctx["disk"]["id"], ctx["store"]["uuid"]
    before = layout0.signature(disk_id)
    macos_data = [v for v in ctx["container"]["volumes"] if "Data" in v["roles"]][0]
    macos_preboot = [v for v in ctx["container"]["volumes"] if "Preboot" in v["roles"]][0]
    state = {"mode": "internal", "store_uuid": store_uuid, "container_uuid": ctx["container"]["uuid"],
             "internal_group": macos_data["group"], "internal_preboot": macos_preboot["uuid"],
             "store_size_before": ctx["store"]["size"], "added": [], "label": ctx["label"],
             "started": datetime.datetime.now().isoformat(timespec="seconds"),
             "image": str(args.test_image) if args.test_image else None}
    if os.geteuid() == 0 or args.test_image:
        state["gpt_before"] = save_gpt(disk_id, ctx["disk"]["block"], runner.state_dir / "gpt-before.bin")
    runner.journal("state.json", state)
    limits = Live(deep=True).limits(ctx["store"]["id"])
    if limits:
        state["limits"] = limits
        if ctx["new_size"] < limits.get("MinimumSizeNoGuard", 0):
            raise Refusal("the target is under diskutil's minimum for the container")
    if ctx["shrink"]:
        _, _, store = resolve(runner, store_uuid)
        runner.run([DISKUTIL, "apfs", "resizeContainer", store["id"], str(ctx["new_size"])])
        layout, disk, store = resolve(runner, store_uuid)
        if store["size"] != ctx["new_size"]:
            raise Refusal(f"the container store is {store['size']} bytes, not {ctx['new_size']}")
        sig = layout.signature(disk_id)
        expect = [(u, t, o, ctx["new_size"] if u == store_uuid else s) for u, t, o, s in before["parts"]]
        if sig["parts"] != expect:
            raise Refusal("the resize changed more than the container's size")
    # stub container
    layout, disk, store = resolve(runner, store_uuid)
    known = {p["uuid"] for p in disk["parts"]}
    runner.run([DISKUTIL, "addPartition", store["id"], "apfs", ctx["label"], str(STUB_BYTES)])
    layout, disk, store = resolve(runner, store_uuid)
    new = [p for p in disk["parts"] if p["uuid"] not in known]
    if len(new) != 1 or new[0]["type"] != "Apple_APFS" or new[0]["size"] != STUB_BYTES \
            or new[0]["offset"] != store["offset"] + store["size"]:
        raise Refusal(f"addPartition made {new}, not one {STUB_BYTES}-byte APFS store after "
                      "the macOS container")
    stub_part = new[0]
    stub = layout.container_on(stub_part["uuid"])
    state["added"].append({"kind": "stub", "uuid": stub_part["uuid"], "size": STUB_BYTES,
                           "container_uuid": stub["uuid"]})
    runner.journal("state.json", state)
    vols = [v for v in stub["volumes"] if not v["roles"] and v["name"] == ctx["label"]]
    if len(vols) != 1:
        raise Refusal(f"the stub container's volumes are {stub['volumes']}")
    data_uuid = vols[0]["uuid"]

    def volume(uuid):
        lay = runner.layout()
        c = lay.container_on(stub_part["uuid"])
        found = [v for v in c["volumes"] if v["uuid"] == uuid]
        if len(found) != 1:
            raise Refusal(f"volume {uuid} vanished")
        return lay, c, found[0]

    _, _, v = volume(data_uuid)
    runner.run([DISKUTIL, "apfs", "changeVolumeRole", v["id"], "D"])
    _, _, v = volume(data_uuid)
    runner.run([DISKUTIL, "rename", v["id"], f"{ctx['label']} - Data"])
    _, c, v = volume(data_uuid)
    runner.run([DISKUTIL, "apfs", "addVolume", c["ref"], "apfs", ctx["label"], "-role", "S",
                "-groupWith", v["id"]])
    for role, short in (("Preboot", "B"), ("Recovery", "R")):
        _, c, _ = volume(data_uuid)
        if any(x["roles"] == [role] for x in c["volumes"]):
            continue
        runner.run([DISKUTIL, "apfs", "addVolume", c["ref"], "apfs", role, "-role", short])
    lay, c, data = volume(data_uuid)
    by_role = {}
    for x in c["volumes"]:
        for r in x["roles"]:
            by_role.setdefault(r, []).append(x)
    system = by_role.get("System", [])
    if any(len(by_role.get(r, [])) != 1 for r in ("System", "Data", "Preboot", "Recovery")) \
            or system[0]["name"] != ctx["label"] or data["name"] != f"{ctx['label']} - Data" \
            or not system[0]["group"] or system[0]["group"] != data["group"]:
        raise Refusal(f"the stub volume group is incomplete: {c['volumes']}")
    state["added"][0]["group_uuid"] = data["group"]
    state["added"][0]["volumes"] = {r: by_role[r][0]["uuid"] for r in
                                    ("System", "Data", "Preboot", "Recovery")}
    runner.journal("state.json", state)
    # ESP
    layout, disk, stub_p = resolve(runner, stub_part["uuid"])
    known = {p["uuid"] for p in disk["parts"]}
    runner.run([DISKUTIL, "addPartition", stub_p["id"], f"%{EFI_TYPE}%", "%noformat%",
                str(ctx["esp_bytes"])])
    layout, disk, stub_p = resolve(runner, stub_part["uuid"])
    new = [p for p in disk["parts"] if p["uuid"] not in known]
    if len(new) != 1 or new[0]["type"] != "EFI" or not size_ok(new[0]["size"], ctx["esp_bytes"]) \
            or not follows(new[0], stub_p):
        raise Refusal(f"addPartition made {new}, not the ESP after the stub")
    esp = new[0]
    state["added"].append({"kind": "esp", "uuid": esp["uuid"], "size": esp["size"],
                           "requested": ctx["esp_bytes"]})
    runner.journal("state.json", state)
    runner.run(["/sbin/newfs_msdos", "-F", "32", "-v", ESP_LABEL, f"/dev/r{esp['id']}"])
    layout, disk, esp_now = resolve(runner, esp["uuid"])
    info = layout.reader.info(esp_now["id"])
    if info.get("MountPoint"):
        runner.run([DISKUTIL, "unmount", esp_now["id"]])
    fat = fat32_label(esp_now["id"], ctx["disk"]["block"])
    if esp_now["offset"] != esp["offset"] or esp_now["size"] != esp["size"] or fat != ESP_LABEL:
        raise Refusal(f"the ESP did not come out FAT32 {ESP_LABEL} (boot sector label {fat!r})")
    state["esp_boot_sector_label"] = fat
    # nothing else changed on the disk
    after = layout.signature(disk_id)
    old = {u: (t, o, s) for u, t, o, s in before["parts"]}
    for u, t, o, s in after["parts"]:
        if u in old and (t, o) != old[u][:2]:
            raise Refusal(f"partition {u} moved")
        if u in old and u != store_uuid and s != old[u][2]:
            raise Refusal(f"partition {u} changed size")
    if set(old) - {u for u, *_ in after["parts"]}:
        raise Refusal("a partition disappeared")
    state["esp_partuuid"] = esp["uuid"].lower()
    runner.journal("state.json", state)
    # stub files, 1TR kit, Stage 1
    if args.stub_dir:
        import j773g_stub_install  # noqa: E402  (same folder)
        j773g_stub_install.populate(runner, state, args)
    else:
        runner.log("note: no --stub-dir: the stub volumes are empty; run "
                   "j773g_stub_install.py later (docs/j773g-install.md)")
    if os.geteuid() == 0 or args.test_image:
        state["gpt_after"] = save_gpt(disk_id, ctx["disk"]["block"], runner.state_dir / "gpt-after.bin")
    state["finished"] = datetime.datetime.now().isoformat(timespec="seconds")
    runner.journal("state.json", state)
    snap = take_snapshot(Live(), runner.state_dir / "after") if not args.from_snapshot else None
    runner.log(f"done: stub {stub_part['uuid']} (group {state['added'][0]['group_uuid']}), "
               f"ESP PARTUUID {state['esp_partuuid']}; state {runner.state_dir}"
               + (f", after-snapshot {snap}" if snap else ""))
    return state


def apply_corsair(args, runner, plan, ctx):
    disk_id, store_uuid = ctx["disk"]["id"], ctx["store"]["uuid"]
    layout0 = runner.layout()
    before = layout0.signature(disk_id)
    state = {"mode": "corsair", "model": args.model, "store_uuid": store_uuid,
             "container_uuid": ctx["container"]["uuid"], "store_size_before": ctx["store"]["size"],
             "added": [], "started": datetime.datetime.now().isoformat(timespec="seconds"),
             "image": str(args.test_image) if args.test_image else None}
    if os.geteuid() == 0 or args.test_image:
        state["gpt_before"] = save_gpt(disk_id, ctx["disk"]["block"], runner.state_dir / "gpt-before.bin")
    runner.journal("state.json", state)
    if not args.test_image:
        limits = Live(deep=True).limits(ctx["store"]["id"])
        state["limits"] = limits
        snaps = Live(deep=True).local_snapshots()
        state["local_snapshots"] = snaps
        runner.journal("state.json", state)
        if ctx["new_size"] < limits.get("MinimumSizeNoGuard", 0):
            raise Refusal(f"diskutil's minimum for the booted container is "
                          f"{limits.get('MinimumSizeNoGuard')} bytes (files and snapshots), above "
                          f"{ctx['new_size']}; thin local snapshots (tmutil) and plan again")
    if ctx["shrink"]:
        _, _, store = resolve(runner, store_uuid)
        runner.run([DISKUTIL, "apfs", "resizeContainer", store["id"], str(ctx["new_size"])])
        layout, disk, store = resolve(runner, store_uuid)
        if store["size"] != ctx["new_size"]:
            raise Refusal(f"the container store is {store['size']} bytes, not {ctx['new_size']}")
        expect = [(u, t, o, ctx["new_size"] if u == store_uuid else s) for u, t, o, s in before["parts"]]
        if layout.signature(disk_id)["parts"] != expect:
            raise Refusal("the resize changed more than the container's size")
    layout, disk, store = resolve(runner, store_uuid)
    known = {p["uuid"] for p in disk["parts"]}
    runner.run([DISKUTIL, "addPartition", store["id"], f"%{BASIC_DATA_TYPE}%", "%noformat%",
                str(ctx["windows_bytes"])])
    layout, disk, store = resolve(runner, store_uuid)
    new = [p for p in disk["parts"] if p["uuid"] not in known]
    if len(new) != 1 or not size_ok(new[0]["size"], ctx["windows_bytes"]) \
            or not follows(new[0], store) \
            or new[0]["type"] not in ("Microsoft Basic Data", BASIC_DATA_TYPE):
        raise Refusal(f"addPartition made {new}, not the Windows partition after the container")
    state["added"].append({"kind": "windows", "uuid": new[0]["uuid"], "size": new[0]["size"],
                           "requested": ctx["windows_bytes"]})
    old = {u: (t, o, s) for u, t, o, s in before["parts"]}
    for u, t, o, s in layout.signature(disk_id)["parts"]:
        if u in old and (u != store_uuid and (t, o, s) != old[u] or (t, o) != old[u][:2]):
            raise Refusal(f"partition {u} changed")
    if os.geteuid() == 0 or args.test_image:
        state["gpt_after"] = save_gpt(disk_id, ctx["disk"]["block"], runner.state_dir / "gpt-after.bin")
    state["windows_partuuid"] = new[0]["uuid"]
    state["finished"] = datetime.datetime.now().isoformat(timespec="seconds")
    runner.journal("state.json", state)
    runner.log(f"done: Windows partition {new[0]['uuid']} ({new[0]['size']} bytes) after "
               f"container {ctx['container']['uuid']}; state {runner.state_dir}")
    return state


def apply_internal_windows(args, runner, plan, ctx):
    disk_id, store_uuid = ctx["disk"]["id"], ctx["store"]["uuid"]
    layout0 = runner.layout()
    before = layout0.signature(disk_id)
    kept = [{"uuid": u, "type": t, "offset": o, "size": s}
            for u, t, o, s in before["parts"] if u != store_uuid]
    state = {"mode": "internal-windows", "store_uuid": store_uuid,
             "container_uuid": ctx["container"]["uuid"], "store_size_before": ctx["store"]["size"],
             "stub_uuid": ctx["stub"]["uuid"], "esp_uuid": ctx["esp"]["uuid"], "kept": kept,
             "added": [], "label": ctx["label"],
             "started": datetime.datetime.now().isoformat(timespec="seconds"),
             "image": str(args.test_image) if args.test_image else None}
    if os.geteuid() == 0 or args.test_image:
        state["gpt_before"] = save_gpt(disk_id, ctx["disk"]["block"], runner.state_dir / "gpt-before.bin")
    runner.journal("state.json", state)
    # The ESP internal apply made, by its boot sector (read-only, no mount): apply runs as root or
    # on a test image, so it can always read it.
    _, _, esp_now = resolve(runner, ctx["esp"]["uuid"])
    fat = fat32_label(esp_now["id"], ctx["disk"]["block"])
    state["esp_boot_sector_label"] = fat
    runner.journal("state.json", state)
    if fat != ESP_LABEL:
        raise Refusal(f"the EFI partition {esp_now['id']} is not FAT32 {ESP_LABEL} (boot sector "
                      f"label {fat!r}); nothing was changed")
    limits = Live(deep=True).limits(ctx["store"]["id"])
    if limits:
        state["limits"] = limits
        runner.journal("state.json", state)
        if ctx["new_size"] < limits.get("MinimumSizeNoGuard", 0):
            raise Refusal(f"diskutil's minimum for the container is {limits.get('MinimumSizeNoGuard')} "
                          f"bytes (files and snapshots), above {ctx['new_size']}")
    if ctx["shrink"]:
        _, _, store = resolve(runner, store_uuid)
        runner.run([DISKUTIL, "apfs", "resizeContainer", store["id"], str(ctx["new_size"])])
        layout, disk, store = resolve(runner, store_uuid)
        if store["size"] != ctx["new_size"]:
            raise Refusal(f"the container store is {store['size']} bytes, not {ctx['new_size']}")
        expect = [(u, t, o, ctx["new_size"] if u == store_uuid else s) for u, t, o, s in before["parts"]]
        if layout.signature(disk_id)["parts"] != expect:
            raise Refusal("the resize changed more than the container's size")
    layout, disk, store = resolve(runner, store_uuid)
    known = {p["uuid"] for p in disk["parts"]}
    runner.run([DISKUTIL, "addPartition", store["id"], f"%{BASIC_DATA_TYPE}%", "%noformat%",
                str(ctx["windows_bytes"])])
    layout, disk, store = resolve(runner, store_uuid)
    new = [p for p in disk["parts"] if p["uuid"] not in known]
    _, stub = layout.disk_of_part(ctx["stub"]["uuid"])
    if len(new) != 1 or not size_ok(new[0]["size"], ctx["windows_bytes"]) \
            or not follows(new[0], store) or new[0]["type"] not in BASIC_DATA_NAMES \
            or stub is None or new[0]["offset"] + new[0]["size"] > stub["offset"]:
        raise Refusal(f"addPartition made {new}, not the Windows partition between the container "
                      "and the stub")
    state["added"].append({"kind": "windows", "uuid": new[0]["uuid"], "size": new[0]["size"],
                           "requested": ctx["windows_bytes"]})
    runner.journal("state.json", state)
    now = {u: (t, o, s) for u, t, o, s in layout.signature(disk_id)["parts"]}
    for k in kept:
        if now.get(k["uuid"]) != (k["type"], k["offset"], k["size"]):
            raise Refusal(f"partition {k['uuid']} ({k['type']}) changed")
    if set(now) != {k["uuid"] for k in kept} | {store_uuid, new[0]["uuid"]}:
        raise Refusal(f"unexpected partitions on {disk_id}: {sorted(now)}")
    if os.geteuid() == 0 or args.test_image:
        state["gpt_after"] = save_gpt(disk_id, ctx["disk"]["block"], runner.state_dir / "gpt-after.bin")
    state["windows_partuuid"] = new[0]["uuid"]
    state["finished"] = datetime.datetime.now().isoformat(timespec="seconds")
    runner.journal("state.json", state)
    runner.log(f"done: Windows partition {new[0]['uuid']} ({new[0]['size']} bytes) between "
               f"container {ctx['container']['uuid']} and the stub; state {runner.state_dir}")
    return state


def apply_revert(args, runner, plan, ctx, state):
    store_uuid = state["store_uuid"]
    for step in plan.steps:
        argv = list(step["argv"])
        uuid = step["expect"].get("uuid")
        if uuid:
            layout, disk, part = resolve(runner, uuid)
            if argv[1] == "apfs" and argv[2] == "deleteContainer":
                c = layout.container_on(uuid)
                argv[3] = c["ref"]
            else:
                argv[-1] = part["id"]
            runner.run(argv)
            layout = runner.layout()
            if layout.disk_of_part(uuid)[1] is not None:
                raise Refusal(f"{uuid} is still there after {argv[1:3]}")
        else:
            _, _, store = resolve(runner, store_uuid)
            argv[3] = store["id"]
            runner.run(argv)
    layout, disk, store = resolve(runner, store_uuid)
    if store["size"] < state["store_size_before"]:
        raise Refusal(f"the container is {store['size']} bytes, under {state['store_size_before']}")
    now = {p["uuid"]: (p["type"], p["offset"], p["size"]) for p in disk["parts"]}
    for k in state.get("kept", []) if state["mode"] == "internal-windows" else []:
        if now.get(k["uuid"]) != (k["type"], k["offset"], k["size"]):
            raise Refusal(f"partition {k['uuid']} ({k['type']}) changed during the revert")
    runner.log(f"reverted: container {state['container_uuid']} is {store['size']} bytes again")
    state["reverted"] = datetime.datetime.now().isoformat(timespec="seconds")
    runner.journal("state-reverted.json", state)


def save_raw_ends(disk_id, block, folder, span=MIB):
    """The first and last MiB of the raw disk (PMBR, both GPT copies and what is around them),
    kept whatever their state, before anything is written."""
    fd = os.open(f"/dev/r{disk_id}", os.O_RDONLY)
    try:
        size = device_size(fd)
        span = min(span, size // 2) // block * block
        head, tail = os.pread(fd, span, 0), os.pread(fd, span, size - span)
    finally:
        os.close(fd)
    (Path(folder) / "raw-first-1MiB.bin").write_bytes(head)
    (Path(folder) / "raw-last-1MiB.bin").write_bytes(tail)
    return {"bytes": size, "span": span, "first_sha256": hashlib.sha256(head).hexdigest(),
            "last_sha256": hashlib.sha256(tail).hexdigest()}


def raw_device(disk_id):
    """The raw node of the whole disk the last identification named."""
    return f"/dev/r{disk_id}"


def gpt_guids(fd, block):
    """The unique GUIDs of the partitions in the primary GPT read through `fd` (sorted), or None
    when there is no intact primary GPT (read-only)."""
    h = os.pread(fd, block, block)
    if len(h) < 92 or h[:8] != b"EFI PART":
        return None
    entries_lba, count, esize, ecrc = struct.unpack_from("<QIII", h, 72)
    if esize < 128 or not 0 < count * esize <= 1 << 20:
        return None
    raw = os.pread(fd, count * esize, entries_lba * block)
    if zlib.crc32(raw) != ecrc:
        return None
    return sorted(guid_text(raw[i * esize + 16:i * esize + 32]) for i in range(count)
                  if raw[i * esize:i * esize + 16] != bytes(16))


def check_bound(fd, dev, disk):
    """`fd`, the raw disk opened for writing, is `disk`, as the identification made right before
    the open found it: `dev` still names that very node (same file system, inode and device
    number: a disk that went away and another one under its diskN differ), and the GPT read
    through `fd` lists exactly the partitions diskutil showed on `disk` (after eraseDisk, its
    fresh EFI: a random GUID no other disk has). Refusal otherwise, before any write.
    diskutil cannot be asked again while the whole disk is open for writing: macOS takes its
    partitions away until the close (Content "", no partitions; measured on an image)."""
    st, now = os.fstat(fd), os.stat(dev)
    if (st.st_dev, st.st_ino, st.st_rdev, stat.S_IFMT(st.st_mode)) != \
            (now.st_dev, now.st_ino, now.st_rdev, stat.S_IFMT(now.st_mode)):
        raise Refusal(f"{dev} is another device than the one opened (the disk numbers changed): "
                      "nothing was written; plan again")
    seen = gpt_guids(fd, disk["block"])
    want = sorted(p["uuid"].upper() for p in disk["parts"])
    if seen is None or seen != want:
        raise Refusal(f"the GPT read through the open {dev} lists {seen}, diskutil shows {want} on "
                      f"{disk['id']}: not the disk identified; nothing was written")
    return {"device": dev, "rdev": [os.major(st.st_rdev), os.minor(st.st_rdev)],
            "gpt_guids": seen}


def write_whole(dev, size, zero, head, tail, tail_at, bind, log=print):
    """One open of the raw whole disk: check its size, then `bind(fd)` (it raises unless the open
    device is the identified disk), then zero the ranges, write the backup GPT, then the PMBR and
    the primary GPT, flush, close (macOS reads the new table when the writer closes). Nothing is
    written before both checks pass. Returns what `bind` returned."""
    fd = os.open(dev, os.O_RDWR)
    try:
        if device_size(fd) != size:
            raise Refusal(f"{dev} is not {size} bytes (DKIOCGETBLOCKCOUNT x DKIOCGETBLOCKSIZE)")
        bound = bind(fd)
        chunk = bytes(4 * MIB)
        for start, end in zero:
            log(f"+ <zero> {dev} bytes {start}-{end - 1}")
            at = start
            while at < end:
                n = min(len(chunk), end - at)
                if os.pwrite(fd, chunk[:n], at) != n:
                    raise Refusal(f"short write at {at} on {dev}")
                at += n
        log(f"+ <write-gpt> {dev} backup at byte {tail_at}, PMBR + primary at 0")
        if os.pwrite(fd, tail, tail_at) != len(tail) or os.pwrite(fd, head, 0) != len(head):
            raise Refusal(f"short GPT write on {dev}")
        try:
            os.fsync(fd)
        except OSError as error:        # a raw device may not take fsync; close still flushes
            log(f"  note: fsync {dev}: {error}")
    finally:
        os.close(fd)
    return bound


def wait_for_table(runner, disk_id, uuids, timeout=60.0):
    """Poll diskutil until `disk_id` shows exactly the partitions `uuids`, in order."""
    deadline = time.time() + timeout
    seen = None
    while True:
        layout = runner.layout()
        disk = layout.disks.get(disk_id)
        seen = [p["uuid"].upper() for p in disk["parts"]] if disk else None
        if seen == uuids:
            return layout, disk
        if time.time() > deadline:
            raise Refusal(f"macOS did not read the new table of {disk_id} within {timeout:.0f} s "
                          f"(partitions now {seen}); the ESP is not formatted yet: unplug and "
                          "replug the enclosure, then run `sudo ... corsair-whole apply "
                          "--reinitialize --confirm-serial <serial> --yes` (nothing is installed "
                          "on it yet; `verify` alone would refuse the unformatted ESP)")
        time.sleep(0.5)


def apply_corsair_whole(args, runner, plan, ctx, image=None, identity=None):
    disk_id, block, size = ctx["disk"]["id"], ctx["disk"]["block"], ctx["disk"]["size"]
    raw = os.geteuid() == 0 or bool(image)
    state = {"mode": "corsair-whole", "serial": CORSAIR_SERIAL, "model": CORSAIR_MODEL,
             "bytes": size, "block": block, "disk_at_start": disk_id,
             "disk_guid": ctx["disk_guid"], "planned": ctx["parts"], "destroyed": ctx["destroyed"],
             "identity": {k: v for k, v in ctx["facts"].items()}, "steps": [],
             "started": datetime.datetime.now().isoformat(timespec="seconds"),
             "image": str(image) if image else None}

    def step(name, **extra):
        state["steps"].append(dict(extra, step=name,
                                   at=datetime.datetime.now().isoformat(timespec="seconds")))
        runner.journal("state.json", state)

    def target():
        layout = runner.layout()
        devices = None if image else nvme_devices(runner.reader.nvme_ioreg(),
                                                  runner.reader.nvme_profiler())
        disk, _, _ = corsair_whole_disk(layout, devices, args.stub_label, image, identity)
        if disk["id"] != disk_id:
            raise Refusal(f"the Corsair is {disk['id']} now, not {disk_id}: plan again")
        return layout, disk

    runner.journal("state.json", state)
    target()                            # the evidence below is read from the Corsair itself
    if raw:
        state["raw_before"] = save_raw_ends(disk_id, block, runner.state_dir)
        runner.journal("state.json", state)
        state["gpt_before"] = save_gpt(disk_id, block, runner.state_dir / "gpt-before.bin")
    step("evidence saved")
    # 1. unmount everything on the disk
    target()
    runner.run([DISKUTIL, "unmountDisk"] + (["force"] if args.force_unmount else []) + [disk_id])
    layout, disk = target()
    still = mounts_on(layout, disk)
    if still:
        raise Refusal(f"still mounted after unmountDisk: {still}")
    step("unmounted")
    # 2. diskutil removes the container(s) and writes a fresh GPT (with its own EFI); identified
    # again right before, so the gap to a renumbering is the time diskutil takes to start
    target()
    runner.run([DISKUTIL, "eraseDisk", "free", "EMPTY", "GPT", disk_id])
    layout, disk = target()
    left = [{"type": p["type"], "uuid": p["uuid"], "offset": p["offset"], "size": p["size"]}
            for p in disk["parts"]]
    if any(c["uuid"] in ctx["containers"] for c in layout.containers):
        raise Refusal("an APFS container of the old layout is still there after eraseDisk")
    if len(left) > 1 or any(p["type"] not in ("EFI", EFI_TYPE) or p["size"] > 256 * MIB
                            for p in left):
        raise Refusal(f"eraseDisk left {left}, not at most one small EFI partition")
    step("erased", diskutil_left=left)
    # 3 + 4. zeroes and the new table, in one open of the raw disk, bound before the first
    # byte to the identification made right before the open: the node must still be the one
    # opened and the GPT read through it must list what diskutil showed on the Corsair
    # (eraseDisk's fresh EFI); else nothing is written (check_bound)
    layout, disk = target()
    head, tail, tail_at, first, last = gpt_tables(size, block, ctx["disk_guid"], ctx["parts"])
    if (first, last) != (ctx["first"], ctx["last"]):
        raise Refusal("the GPT geometry changed since the plan")
    dev = raw_device(disk_id)
    bound = write_whole(dev, size, ctx["zero"], head, tail, tail_at,
                        lambda fd: check_bound(fd, dev, disk), runner.log)
    with open(runner.state_dir / "commands.log", "a") as stream:
        stream.write(f"$ <zero> {ctx['zero']} + <write-gpt> {dev} disk GUID "
                     f"{ctx['disk_guid']} {[(p['kind'], p['uuid']) for p in ctx['parts']]} "
                     f"(bound: {bound})\n")
    step("table written", bound=bound)
    layout, disk = wait_for_table(runner, disk_id, [p["uuid"] for p in ctx["parts"]])
    target()
    step("table read by macOS")
    # 5. FAT32 on the ESP, found by its PARTUUID on this disk, identified right before newfs
    esp_uuid = ctx["parts"][0]["uuid"]

    def esp_now():
        layout, disk = target()
        found = [p for p in disk["parts"] if p["uuid"].upper() == esp_uuid]
        if len(found) != 1:
            raise Refusal(f"the ESP {esp_uuid} is not on {disk_id}")
        return layout, found[0]

    layout, esp = esp_now()
    if layout.reader.info(esp["id"]).get("MountPoint"):
        runner.run([DISKUTIL, "unmount", esp["id"]])
        layout, esp = esp_now()
    runner.run([NEWFS_MSDOS, "-F", "32", "-c", str(FAT32_CLUSTER_SECTORS), "-v", WHOLE_ESP_LABEL,
                f"/dev/r{esp['id']}"])
    layout, esp = esp_now()
    if layout.reader.info(esp["id"]).get("MountPoint"):
        runner.run([DISKUTIL, "unmount", esp["id"]])
    layout, disk = target()
    step("esp formatted")
    # 6. read everything back
    status = whole_status(layout, disk, raw, planned=ctx, fresh=True)
    state["result"] = status
    if raw:
        state["gpt_after"] = save_gpt(disk_id, block, runner.state_dir / "gpt-after.bin")
    state["finished"] = datetime.datetime.now().isoformat(timespec="seconds")
    runner.journal("state.json", state)
    result = {"serial": CORSAIR_SERIAL, "model": CORSAIR_MODEL, "bytes": size, "block": block,
              "disk_guid": status.get("disk_guid", ctx["disk_guid"]), "esp_label": WHOLE_ESP_LABEL,
              "esp": status["esp"], "msr": status["msr"], "windows": status["windows"],
              "finished": state["finished"], "image": state["image"]}
    runner.journal("corsair-whole.json", result)
    (runner.state_dir / "corsair-whole.env").write_text(
        f"CORSAIR_SERIAL={CORSAIR_SERIAL}\nCORSAIR_DISK_GUID={result['disk_guid']}\n"
        f"CORSAIR_ESP_PARTUUID={status['esp']['partuuid']}\n"
        f"CORSAIR_MSR_PARTUUID={status['msr']['partuuid']}\n"
        f"CORSAIR_WINDOWS_PARTUUID={status['windows']['partuuid']}\n")
    if not image:
        take_snapshot(Live(), runner.state_dir / "after")
    runner.log(f"done: {disk_id} is the Corsair for Windows\n"
               f"  ESP PARTUUID      {status['esp']['partuuid']} (FAT32 {WHOLE_ESP_LABEL}, 1 GiB)\n"
               f"  Windows PARTUUID  {status['windows']['partuuid']} "
               f"({human(status['windows']['size'])}, unformatted)\n"
               f"  MSR PARTUUID      {status['msr']['partuuid']}\n"
               f"  disk GUID         {result['disk_guid']}\n"
               f"  state {runner.state_dir} (corsair-whole.json, corsair-whole.env)")
    return state


def path_on(path, mounts):
    """The mount point among `mounts` that holds `path` (after symlinks), or None."""
    real = os.path.realpath(path)
    for _, point in mounts:
        if point != "/" and (real == point or real.startswith(point.rstrip("/") + "/")):
            return point
    return None


def run_corsair_whole(args, reader):
    if args.action in ("revert-plan", "revert"):
        raise Refusal("corsair-whole has no way back: the old macOS and its data are erased; "
                      "apply keeps the old GPT and the first and last MiB in its state folder")
    global CORSAIR_MODEL, CORSAIR_SERIAL, CORSAIR_BYTES
    if args.model:
        raise Refusal("--model is for the corsair mode")
    if not (args.expect_serial and args.expect_model and args.expect_size):
        raise Refusal("corsair-whole needs --expect-serial, --expect-model and --expect-size")
    CORSAIR_SERIAL, CORSAIR_MODEL, CORSAIR_BYTES = \
        args.expect_serial, args.expect_model, args.expect_size
    if args.confirm_container:
        raise Refusal("corsair-whole confirms with --confirm-serial, not --confirm-container")
    image = args.test_image.resolve() if args.test_image else None
    if args.test_identity and not image:
        raise Refusal("--test-identity only goes with --test-image")
    identity = json.loads(args.test_identity.read_text()) if args.test_identity else None
    layout = Layout(reader)
    devices = None if image else nvme_devices(reader.nvme_ioreg(), reader.nvme_profiler())
    if args.action == "verify":
        disk, _, checks = corsair_whole_disk(layout, devices, args.stub_label, image, identity)
        # from a snapshot the diskN may name another disk today: no raw reads then
        raw = (os.geteuid() == 0 or bool(image)) and not args.from_snapshot
        status = whole_status(layout, disk, raw)
        if args.json:
            print(json.dumps(status, indent=2))
        else:
            print("== j773g_disk.py corsair-whole verify")
            print("\n".join(f"   ok  {c}" for c in checks))
            print(f"   ok  {disk['id']} holds the corsair-whole layout")
            for kind in ("esp", "msr", "windows"):
                s = status[kind]
                print(f"   {kind:<8} PARTUUID {s['partuuid']} {s['id']} LBA {s['lba_first']}-"
                      f"{s['lba_last']} ({human(s['size'])})")
            print(f"   disk GUID {status.get('disk_guid', '(needs root)')}"
                  + ("" if "raw" not in status else f"\n   note: {status['raw']}"))
        return 0
    plan, ctx = plan_corsair_whole(layout, devices, args.stub_label, args.reinitialize, image,
                                   identity)
    plan.action = args.action
    print(json.dumps({"facts": plan.facts, "checks": plan.checks, "steps": plan.steps,
                      "notes": plan.notes}, indent=2) if args.json else plan.text())
    if args.action == "plan":
        print("\nSIMULATION: nothing was changed." if not args.json else "", end="\n")
        return 0
    if args.from_snapshot:
        raise Refusal("a snapshot cannot be changed: drop --from-snapshot")
    if not args.yes:
        raise Refusal("add --yes to run these commands")
    if (args.confirm_serial or "").strip() != CORSAIR_SERIAL:
        raise Refusal("--confirm-serial must repeat the full NVMe serial of the disk to erase "
                      "(the one the plan prints)")
    if not image and os.geteuid() != 0:
        raise Refusal("run as root (sudo) for a physical disk")
    stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    state_dir = args.state_dir or default_state_root() / f"{stamp}-corsair-whole-apply"
    mounts = mounts_on(layout, ctx["disk"])
    for what, path in (("--state-dir", state_dir), ("this tool", HERE)):
        point = path_on(path, mounts)
        if point:
            raise Refusal(f"{what} ({path}) is on {ctx['disk']['id']} ({point}): it would be "
                          "erased; use a folder on the internal SSD")
    runner = Runner(reader, state_dir, image)
    take_snapshot(Live(), state_dir / "before")
    (state_dir / "plan.txt").write_text(plan.text() + "\n")
    try:
        apply_corsair_whole(args, runner, plan, ctx, image, identity)
    except Refusal as refusal:
        print(f"\nREFUSED: {refusal}\nNothing more was changed; what was done is recorded in "
              f"{state_dir} (state.json, commands.log).", file=sys.stderr)
        return 2
    except Exception as error:  # noqa: BLE001 - after a change, say where its record is
        print(f"\nSTOPPED: {type(error).__name__}: {error}\nNothing more was changed; what was "
              f"done is recorded in {state_dir} (state.json, commands.log).", file=sys.stderr)
        return 3
    return 0


# --- command line -------------------------------------------------------------------------------

def default_state_root():
    return HERE.parents[2] / "builds" / "j773g-disk"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0],
                                     formatter_class=argparse.RawDescriptionHelpFormatter,
                                     epilog=__doc__.split("\n", 2)[2])
    parser.add_argument("mode", choices=("internal", "internal-windows", "corsair", "corsair-whole",
                                         "snapshot"))
    parser.add_argument("action", nargs="?", default="plan",
                        choices=("plan", "apply", "verify", "revert-plan", "revert"))
    parser.add_argument("--esp-size", type=parse_size, default=parse_size("10GiB"))
    parser.add_argument("--stub-label", default="AuraJ773G")
    parser.add_argument("--windows-size", type=parse_size, default=None,
                        help="the Windows partition (internal-windows 110GB, corsair 300GB)")
    parser.add_argument("--margin", type=parse_size, default=None,
                        help="free space the shrunk macOS container must keep "
                             "(internal and internal-windows 20GiB, corsair 100GB)")
    parser.add_argument("--model", default=CORSAIR_MODEL)
    parser.add_argument("--expect-serial", help="corsair-whole: NVMe serial of the disk")
    parser.add_argument("--expect-model", help="corsair-whole: its NVMe model")
    parser.add_argument("--expect-size", type=int, help="corsair-whole: its size in bytes")
    parser.add_argument("--confirm-container", help="UUID of the APFS container to shrink/grow")
    parser.add_argument("--yes", action="store_true")
    parser.add_argument("--resize-booted-macos", action="store_true",
                        help="corsair or internal-windows apply: required when the container is "
                             "the running macOS")
    parser.add_argument("--assume-internal-applied", action="store_true",
                        help="internal-windows plan only: plan on the layout `internal apply` "
                             "would leave, on a disk where it has not run yet")
    parser.add_argument("--state", type=Path, help="revert: the state.json apply wrote")
    parser.add_argument("--state-dir", type=Path)
    parser.add_argument("--stub-dir", type=Path, help="internal apply: j773g_stub.py output")
    parser.add_argument("--stage1", type=Path, help="internal apply: the unfilled stage1-aura.bin")
    parser.add_argument("--owner-source", choices=("booted", "internal"), default="booted")
    parser.add_argument("--admin-list", type=Path, help="tests: a stand-in owner list")
    parser.add_argument("--test-image", type=Path)
    parser.add_argument("--from-snapshot", type=Path)
    parser.add_argument("--deep-checks", action="store_true",
                        help="plan also queries resize limits and Time Machine local snapshots")
    parser.add_argument("--out", type=Path, help="snapshot: folder to write")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--confirm-serial",
                        help="corsair-whole apply: the full NVMe serial of the disk to erase")
    parser.add_argument("--test-identity", type=Path,
                        help="corsair-whole with --test-image: JSON with the NVMe facts (model, "
                             "serial, location, interconnect, block) the image stands in for")
    parser.add_argument("--reinitialize", action="store_true",
                        help="corsair-whole: erase even a disk that already holds the "
                             "corsair-whole layout or a Windows (Basic Data/NTFS) partition")
    parser.add_argument("--force-unmount", action="store_true",
                        help="corsair-whole apply: `diskutil unmountDisk force`")
    args = parser.parse_args(argv)
    try:
        if args.mode == "snapshot":
            print(take_snapshot(Live(), args.out or Path("j773g-disk-snapshot")))
            return 0
        reader = Saved(args.from_snapshot) if args.from_snapshot else Live(deep=args.deep_checks)
        if args.mode == "corsair-whole":
            return run_corsair_whole(args, reader)
        if args.action == "verify":
            raise Refusal("verify is a corsair-whole action")
        if args.confirm_serial or args.test_identity or args.reinitialize or args.force_unmount:
            raise Refusal("--confirm-serial, --test-identity, --reinitialize and --force-unmount "
                          "are corsair-whole options")
        margin = args.margin if args.margin is not None else \
            (parse_size("100GB") if args.mode == "corsair" else parse_size("20GiB"))
        windows_size = args.windows_size if args.windows_size is not None else \
            parse_size(DEFAULT_WINDOWS_SIZE.get(args.mode, "300GB"))
        if args.assume_internal_applied and (args.mode, args.action) != ("internal-windows", "plan"):
            raise Refusal("--assume-internal-applied only plans internal-windows: apply needs the "
                          "disk as `internal apply` really left it")
        layout = Layout(reader)
        image = args.test_image.resolve() if args.test_image else None
        state = None
        if args.action in ("plan", "apply"):
            if args.mode == "internal":
                plan, ctx = plan_internal(layout, args.esp_size, args.stub_label, margin, image)
            elif args.mode == "internal-windows":
                if args.assume_internal_applied:
                    layout = project_internal_apply(layout, args.esp_size, args.stub_label, margin,
                                                    image)
                plan, ctx = plan_internal_windows(layout, windows_size, args.stub_label, margin,
                                                  image)
                if args.assume_internal_applied:
                    plan.facts.insert(0, "PROJECTED: the disk as `internal apply` would leave it "
                                         "(it has not run; <...> names stand for what it creates)")
            else:
                plan, ctx = plan_corsair(layout, windows_size, margin, args.model, image)
        else:
            if not args.state:
                raise Refusal("revert needs --state <state.json from apply>")
            state = json.loads(args.state.read_text())
            state["path"] = str(args.state)
            if state.get("mode") != args.mode:
                raise Refusal(f"{args.state} is a {state.get('mode')} state, not {args.mode}")
            plan, ctx = plan_revert(layout, state, image)
        plan.action = args.action
        print(json.dumps({"facts": plan.facts, "checks": plan.checks, "steps": plan.steps,
                          "notes": plan.notes}, indent=2) if args.json else plan.text())
        if args.action in ("plan", "revert-plan"):
            print("\nSIMULATION: nothing was changed." if not args.json else "", end="\n")
            return 0
        # apply / revert
        if args.from_snapshot:
            raise Refusal("a snapshot cannot be changed: drop --from-snapshot")
        if not args.yes:
            raise Refusal("add --yes to run these commands")
        if (args.confirm_container or "").upper() != ctx["container"]["uuid"].upper():
            raise Refusal(f"--confirm-container must repeat {ctx['container']['uuid']}")
        if args.mode in ("corsair", "internal-windows") and args.action == "apply" \
                and ctx.get("booted") and not args.resize_booted_macos:
            raise Refusal("the container is the running macOS: add --resize-booted-macos")
        if not image and os.geteuid() != 0:
            raise Refusal("run as root (sudo) for a physical disk")
        stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
        state_dir = args.state_dir or default_state_root() / f"{stamp}-{args.mode}-{args.action}"
        runner = Runner(reader, state_dir, image)
        take_snapshot(Live(), state_dir / "before")
        (state_dir / "plan.txt").write_text(plan.text() + "\n")
        if args.action == "apply":
            {"internal": apply_internal, "internal-windows": apply_internal_windows,
             "corsair": apply_corsair}[args.mode](args, runner, plan, ctx)
        else:
            apply_revert(args, runner, plan, ctx, state)
            take_snapshot(Live(), state_dir / "after")
        return 0
    except Refusal as refusal:
        print(f"\nREFUSED: {refusal}\nNothing more was changed.", file=sys.stderr)
        return 2
    except Exception as error:  # noqa: BLE001 - after a change, say where its record is
        where = locals().get("state_dir")
        print(f"\nSTOPPED: {type(error).__name__}: {error}\nNothing more was changed"
              + (f"; what was done is recorded in {where} (state.json, commands.log)."
                 if where else "."), file=sys.stderr)
        return 3


if __name__ == "__main__":
    sys.exit(main())
