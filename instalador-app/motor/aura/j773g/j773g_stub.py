#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Prepare the files of the J773g aura stub from the restore image aurora-installer pins for it.

The stub is the small macOS volume group that only holds aura's Stage 1: Apple's boot chain
starts a custom boot object only from a volume group with its own startup policy, and that
group needs Apple's restore bundle and a paired recoveryOS (docs/j773g-install.md). This tool
does, on this Mac and without touching any disk but the output folder, what aurora-installer's
NativeStubFilePlan selects and NativeStubFiles copies:

  fetch   read the pinned restore image on Apple's server by HTTP range (never the whole 25.6 GB),
          check its size and BuildManifest.plist digest against the installer's pin, pick the
          J773g build identity, download only the members the stub keeps (CRC-32 checked),
          decrypt Apple Encrypted Archive members with the installer's own decoder
          (omarchy-restore-image, which asks Apple's key service), and write stub-plan.json
  verify  recheck every prepared file against stub-plan.json (no network)

  python3 -I tools/j773g/j773g_stub.py fetch --out ../builds/stub/26B123-j773g \\
      --decoder ../aurora-installer/macOS/RestoreImage/bin/omarchy-restore-image
  python3 -I tools/j773g/j773g_stub.py verify ../builds/stub/26B123-j773g

stub-plan.json lists every file by volume role (System, Data, Preboot, Recovery), its path on
that volume (Preboot and Recovery paths start with GROUP, the stub's volume group UUID, known
only once the volumes exist) and its SHA-256; tools/j773g/j773g_disk.py copies them in.
"""

import argparse
import concurrent.futures
import hashlib
import http.client
import json
import os
import plistlib
import re
import struct
import subprocess
import sys
import threading
import urllib.error
import urllib.request
import zlib
from pathlib import Path

# aurora-installer macOS/Sources/AuroraAppleInstaller/NativeInspectionPolicySource.swift: the
# firmware entry that lists j773g with a pin (macOS 27.2, minimumBoot mBoot-20457.41.3).
PIN = {
    "version": "27.2",
    "build": "26B123",
    "url": "https://updates.cdn-apple.com/2026FallFCS/c9671975-52db-4fb5-9af2-00217169ba8d/"
           "UniversalMac_27.2_26B123_Restore.ipsw",
    "source_bytes": 25595669503,
    "manifest_sha256": "0fbfae04175cde81ef36d273aa280d39ffe5a54eacba8494b45a59daca462510",
}
# The J773g (Mac16,10) restore identity, from the machine's live ADT (docs/j773g-windows.md).
TARGET = {"board_id": 0x2A, "chip_id": 0x8132, "device_class": "j773gap"}
VARIANT, BEHAVIOR = "macOS Customer", "Erase"
# NativeStubFilePlan.restores(component:): images the stub does not keep.
SKIPPED_COMPONENTS = {"BaseSystem", "OS", "Ap,SystemVolumeCanonicalMetadata", "RestoreRamDisk",
                      "RestoreTrustCache"}
RECOVERY_PATH = "usr/standalone/firmware/arm64eBaseSystem.dmg"
MEMBER_LIMIT = 8 << 30
TOTAL_LIMIT = 16 << 30
UA = "aura-j773g-stub/1"
GROUP = "GROUP"


class StubError(Exception):
    pass


def safe_relative(path):
    """NativeHandoffEvidence.safeRelative: relative, no empty, '.' or '..' component, no NUL."""
    return (bool(path) and not path.startswith("/") and "\0" not in path
            and all(c not in ("", ".", "..") for c in path.split("/")))


# --- the restore image on Apple's server, by range ---------------------------------------------

class Remote:
    def __init__(self, url, timeout=60):
        if not url.startswith("https://updates.cdn-apple.com/"):
            raise StubError(f"{url}: not Apple's update server")
        self.url, self.timeout = url, timeout
        self.lock = threading.Lock()
        self.fetched = 0
        request = urllib.request.Request(url, method="HEAD", headers={"User-Agent": UA})
        with urllib.request.urlopen(request, timeout=timeout) as response:
            self.size = int(response.headers["Content-Length"])
            ranges = (response.headers.get("Accept-Ranges") or "").lower()
        if "bytes" not in ranges:
            raise StubError("the server does not serve byte ranges")

    def stream(self, offset, length, sink, chunk=1 << 20):
        """Call sink(bytes) for [offset, offset+length), resuming a broken transfer."""
        done, attempts = 0, 0
        while done < length:
            lo, hi = offset + done, offset + length - 1
            request = urllib.request.Request(self.url, headers={
                "User-Agent": UA, "Range": f"bytes={lo}-{hi}", "Accept-Encoding": "identity"})
            try:
                with urllib.request.urlopen(request, timeout=self.timeout) as response:
                    if response.status != 206:
                        raise StubError(f"HTTP {response.status} for a range")
                    expect = f"bytes {lo}-{hi}/{self.size}"
                    if (response.headers.get("Content-Range") or "").strip() != expect:
                        raise StubError("the server answered another range")
                    while done < length:
                        data = response.read(min(chunk, length - done))
                        if not data:
                            break
                        sink(data)
                        done += len(data)
                        with self.lock:
                            self.fetched += len(data)
            except (OSError, http.client.HTTPException) as error:
                attempts += 1
                if attempts > 8:
                    raise StubError(f"range transfer failed: {error}") from error
        return done

    def read(self, offset, length):
        parts = []
        self.stream(offset, length, parts.append)
        return b"".join(parts)


class Member:
    def __init__(self, name, method, crc, csize, usize, local, mode):
        self.name, self.method, self.crc = name, method, crc
        self.csize, self.usize, self.local, self.mode = csize, usize, local, mode
        self.data = None

    @property
    def is_dir(self):
        return self.name.endswith("/") or (self.mode & 0o170000) == 0o040000

    @property
    def is_link(self):
        return (self.mode & 0o170000) == 0o120000


class RemoteZip:
    def __init__(self, remote):
        self.remote = remote
        tail_n = min(remote.size, 1 << 16)
        tail = remote.read(remote.size - tail_n, tail_n)
        end = tail.rfind(b"PK\x05\x06")
        if end < 0:
            raise StubError("no end of central directory")
        count, cd_size, cd_off = struct.unpack_from("<HII", tail, end + 10)
        if 0xFFFFFFFF in (cd_size, cd_off) or count == 0xFFFF:
            locator = tail.rfind(b"PK\x06\x07")
            if locator < 0:
                raise StubError("no ZIP64 locator")
            z64 = remote.read(struct.unpack_from("<Q", tail, locator + 8)[0], 56)
            if z64[:4] != b"PK\x06\x06":
                raise StubError("bad ZIP64 end record")
            count, cd_size, cd_off = struct.unpack_from("<QQQ", z64, 32)
        directory = remote.read(cd_off, cd_size)
        self.members, p = {}, 0
        for _ in range(count):
            if directory[p:p + 4] != b"PK\x01\x02":
                raise StubError("bad central directory")
            method, = struct.unpack_from("<H", directory, p + 10)
            crc, csize, usize = struct.unpack_from("<III", directory, p + 16)
            nl, xl, cl = struct.unpack_from("<HHH", directory, p + 28)
            external, local = struct.unpack_from("<II", directory, p + 38)
            name = directory[p + 46:p + 46 + nl].decode("utf-8")
            extra = directory[p + 46 + nl:p + 46 + nl + xl]
            q = 0
            while q + 4 <= len(extra):
                tag, size = struct.unpack_from("<HH", extra, q)
                if tag == 1:
                    values = list(struct.unpack_from(f"<{size // 8}Q", extra, q + 4))
                    if usize == 0xFFFFFFFF:
                        usize = values.pop(0)
                    if csize == 0xFFFFFFFF:
                        csize = values.pop(0)
                    if local == 0xFFFFFFFF:
                        local = values.pop(0)
                q += 4 + size
            if name in self.members:
                raise StubError(f"{name} appears twice in the archive")
            self.members[name] = Member(name, method, crc, csize, usize, local, external >> 16)
            p += 46 + nl + xl + cl

    def data_offset(self, member):
        if member.data is None:
            header = self.remote.read(member.local, 30)
            if header[:4] != b"PK\x03\x04":
                raise StubError(f"{member.name}: no local header")
            nl, xl = struct.unpack_from("<HH", header, 26)
            member.data = member.local + 30 + nl + xl
        return member.data

    def extract(self, member, sink):
        """Stream the member's bytes to sink; check length and CRC-32."""
        if member.method not in (0, 8):
            raise StubError(f"{member.name}: compression method {member.method}")
        inflater = zlib.decompressobj(-15) if member.method == 8 else None
        state = {"crc": 0, "n": 0}

        def take(raw):
            data = inflater.decompress(raw) if inflater else raw
            if data:
                state["crc"] = zlib.crc32(data, state["crc"])
                state["n"] += len(data)
                sink(data)

        self.remote.stream(self.data_offset(member), member.csize, take)
        if inflater:
            rest = inflater.flush()
            if rest:
                state["crc"] = zlib.crc32(rest, state["crc"])
                state["n"] += len(rest)
                sink(rest)
        if state["n"] != member.usize or state["crc"] != member.crc:
            raise StubError(f"{member.name}: size or CRC-32 does not match the archive")

    def read(self, member, limit=32 << 20):
        if member.usize > limit:
            raise StubError(f"{member.name} is larger than {limit} bytes")
        parts = []
        self.extract(member, parts.append)
        return b"".join(parts)


# --- the plan (NativeStubFilePlan) ------------------------------------------------------------

def select_identity(manifest, target=TARGET):
    for identity in manifest.get("BuildIdentities", []):
        info = identity.get("Info", {})
        try:
            board = int(identity.get("ApBoardID", ""), 16)
            chip = int(identity.get("ApChipID", ""), 16)
        except ValueError:
            continue
        if (board, chip) == (target["board_id"], target["chip_id"]) \
                and info.get("DeviceClass") == target["device_class"] \
                and info.get("RestoreBehavior") == BEHAVIOR and info.get("Variant") == VARIANT:
            return identity
    raise StubError("the restore image has no J773g macOS Customer Erase identity")


def make_plan(members, manifest_bytes, bootcaches, version, pin=PIN, target=TARGET):
    """The copies the stub keeps, as NativeStubFilePlan.init does for a restore image."""
    if "AssetData/boot/BuildManifest.plist" in members:
        raise StubError("this is an update archive, not a restore image")
    if hashlib.sha256(manifest_bytes).hexdigest() != pin["manifest_sha256"]:
        raise StubError("BuildManifest.plist is not the one the installer pins")
    manifest = plistlib.loads(manifest_bytes)
    caches = plistlib.loads(bootcaches)
    version_plist = plistlib.loads(version)
    bless = caches.get("bless2")
    if not isinstance(bless, dict):
        raise StubError("bootcaches.plist has no bless2")
    raw_restore = bless.get("RestoreBundlePath", "./Restore")
    restore = raw_restore[2:] if raw_restore.startswith("./") else raw_restore
    if not safe_relative(restore):
        raise StubError(f"unsafe RestoreBundlePath {raw_restore!r}")
    if version_plist.get("ProductVersion") != pin["version"]:
        raise StubError("SystemVersion.plist is not macOS " + pin["version"])
    identity = select_identity(manifest, target)
    info = identity["Info"]
    if info.get("BuildNumber") != pin["build"]:
        raise StubError(f"identity build {info.get('BuildNumber')} is not {pin['build']}")
    components = identity["Manifest"]
    recovery_name = components["BaseSystem"]["Info"]["Path"]
    recovery = members.get(recovery_name)
    if recovery is None or recovery.is_dir or not 0 < recovery.usize <= MEMBER_LIMIT:
        raise StubError(f"no usable Recovery image {recovery_name}")

    copies = []

    def add(name, role, path, data_name=None):
        entry = members.get(name)
        if not (safe_relative(name) and safe_relative(path)) or entry is None or entry.is_dir \
                or not 0 < entry.usize <= MEMBER_LIMIT:
            raise StubError(f"cannot copy {name} to {role}:{path}")
        for existing in copies:
            if existing["role"] == role and existing["path"] == path:
                if existing["member"] != name:
                    raise StubError(f"{role}:{path} names two members")
                return
        copies.append({"member": name, "role": role, "path": path, "installer_data": data_name})

    add("usr/standalone/bootcaches.plist", "System", "usr/standalone/bootcaches.plist")
    add("PlatformSupport.plist", "System", "System/Library/CoreServices/PlatformSupport.plist")
    for name in ("SystemVersion.plist", "RestoreVersion.plist", "usr/standalone/bootcaches.plist"):
        add(name, "Preboot", f"{restore}/{name}",
            data_name=name if name == "RestoreVersion.plist" else None)

    def tree(prefix, destination):
        stored = prefix + "/"
        files = sorted(n for n, m in members.items() if n.startswith(stored) and not m.is_dir)
        if not files:
            raise StubError(f"{prefix} is empty")
        for name in files:
            add(name, "Preboot", f"{destination}/{name[len(stored):]}")

    bootability = "BootabilityBundle/Restore/Bootability"
    tree(bootability, f"{restore}/Bootability")
    add("BootabilityBundle/Restore/Firmware/Bootability.dmg.trustcache", "Preboot",
        f"{restore}/Bootability/Bootability.trustcache")
    tree(f"Firmware/Manifests/restore/{VARIANT}", restore)
    for key in sorted(components):
        if key in SKIPPED_COMPONENTS or key.startswith("Cryptex"):
            continue
        path = components[key]["Info"]["Path"]
        add(path, "Preboot", f"{restore}/{path}",
            data_name=os.path.basename(path) if path.startswith("kernelcache.") else None)
    if len(copies) > 10000:
        raise StubError("too many files")
    total = recovery.usize + sum(members[c["member"]].usize for c in copies)
    if total > TOTAL_LIMIT:
        raise StubError("the stub files exceed 16 GiB")
    # Links stay inside the Bootability tree and resolve to a selected member.
    selected = {c["member"] for c in copies} | {recovery_name}
    for name in sorted(selected):
        if members[name].is_link and not name.startswith(bootability + "/"):
            raise StubError(f"{name} is a link outside the Bootability tree")
    single = dict(manifest)
    single["BuildIdentities"] = [identity]
    stub_version = dict(version_plist)
    stub_version["ProductUserVisibleVersion"] = \
        version_plist["ProductUserVisibleVersion"] + " (stub)"
    return {
        "restore": restore,
        "copies": copies,
        "recovery_member": recovery_name,
        "manifest": plistlib.dumps(single, fmt=plistlib.FMT_XML),
        "system_version": plistlib.dumps(stub_version, fmt=plistlib.FMT_XML),
        "stub_info": {
            "system_version": stub_version,
            "manifest_info": {"build_number": info["BuildNumber"], "variant": VARIANT,
                              "device_class": target["device_class"],
                              "board_id": identity["ApBoardID"], "chip_id": identity["ApChipID"]},
        },
    }


def top_level_restore(copy, restore):
    """NativeStubFilePlan.isTopLevelRestore: decoded first when it is an AEA."""
    return copy["role"] == "Preboot" and copy["path"].startswith(restore + "/") \
        and "/" not in copy["path"][len(restore) + 1:]


def sha256_file(path):
    digest = hashlib.sha256()
    with open(path, "rb") as stream:
        for block in iter(lambda: stream.read(8 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def link_target(archive, member):
    return archive.read(member, limit=4096).decode("utf-8")


def resolve_links(links, selected):
    """Every link must end at a selected member or folder (NativeStubFilePlan)."""
    for name in links:
        target, visited = name, set()
        while True:
            parts = target.split("/")
            for count in range(1, len(parts) + 1):
                prefix = "/".join(parts[:count])
                if prefix in links:
                    if prefix in visited or len(visited) >= 40:
                        raise StubError(f"{name}: link loop")
                    visited.add(prefix)
                    joined = parts[:count - 1] + links[prefix].split("/") + parts[count:]
                    normal = []
                    for piece in joined:
                        if piece == "..":
                            if not normal:
                                raise StubError(f"{name}: link leaves the archive")
                            normal.pop()
                        elif piece not in ("", "."):
                            normal.append(piece)
                    target = "/".join(normal)
                    break
            else:
                break
        if not (target in selected or any(s.startswith(target + "/") for s in selected)):
            raise StubError(f"{name}: link to {target}, which the stub does not keep")


# --- fetch -------------------------------------------------------------------------------------

def fetch(args):
    out = args.out.resolve()
    files = out / "files"
    files.mkdir(parents=True, exist_ok=True)
    remote = Remote(args.url)
    if remote.size != PIN["source_bytes"]:
        raise StubError(f"the server's image is {remote.size} bytes, the pin says "
                        f"{PIN['source_bytes']}")
    archive = RemoteZip(remote)
    members = archive.members
    print(f"archive: {remote.size} bytes, {len(members)} members (pinned size OK)")
    manifest_bytes = archive.read(members["BuildManifest.plist"])
    print(f"BuildManifest.plist sha256 {hashlib.sha256(manifest_bytes).hexdigest()}")
    plan = make_plan(members, manifest_bytes,
                     archive.read(members["usr/standalone/bootcaches.plist"]),
                     archive.read(members["SystemVersion.plist"]))
    print(f"identity: {plan['stub_info']['manifest_info']}; restore bundle {plan['restore']}/")
    selected = sorted({c["member"] for c in plan["copies"]} | {plan["recovery_member"]})
    links = {name: link_target(archive, members[name]) for name in selected
             if members[name].is_link}
    resolve_links(links, set(selected))
    plain = [name for name in selected if name not in links]
    total = sum(members[n].usize for n in plain)
    print(f"{len(plain)} files to fetch, {total / 1e9:.2f} GB; {len(links)} links")
    if args.list_only:
        for name in plain:
            print(f"  {members[name].usize:>12}  {name}")
        return 0

    def get(name):
        member = members[name]
        target = files / name
        done = target.with_name(target.name + ".crc-ok")
        if target.exists() and done.exists() and target.stat().st_size == member.usize:
            return name, "cached"
        target.parent.mkdir(parents=True, exist_ok=True)
        partial = target.with_name(target.name + ".part")
        with open(partial, "wb") as stream:
            archive.extract(member, stream.write)
        os.replace(partial, target)
        done.write_text(f"{member.crc:08x} {member.usize}\n")
        return name, "fetched"

    with concurrent.futures.ThreadPoolExecutor(max_workers=args.jobs) as pool:
        for name, how in pool.map(get, sorted(plain, key=lambda n: -members[n].usize)):
            print(f"  {how:7} {members[name].usize:>12}  {name}", flush=True)

    # Apple Encrypted Archives among the files the stub restores (top-level restore files and
    # the Recovery image) are decoded with the installer's decoder, as NativeStubFiles does.
    decoded = {}
    restored = [c["member"] for c in plan["copies"]
                if c["member"] not in links and top_level_restore(c, plan["restore"])]
    for name in sorted(set(restored + [plan["recovery_member"]])):
        source = files / name
        with open(source, "rb") as stream:
            if stream.read(4) != b"AEA1":
                continue
        output = files / (name + ".decoded")
        if not output.exists():
            if not args.decoder:
                raise StubError(f"{name} is an Apple Encrypted Archive: pass --decoder")
            digest = sha256_file(source)
            print(f"  decode  {name} (sha256 {digest}) with {args.decoder}", flush=True)
            subprocess.run([str(args.decoder), str(source), digest, str(output)], check=True)
        decoded[name] = name + ".decoded"

    entries = []
    for copy in plan["copies"]:
        name = copy["member"]
        entry = {"role": copy["role"], "path": copy["path"], "member": name}
        if copy["role"] in ("Preboot", "Recovery"):
            entry["path"] = f"{GROUP}/{copy['path']}"
        if name in links:
            entry["link"] = links[name]
        else:
            source = decoded.get(name, name) if top_level_restore(copy, plan["restore"]) else name
            entry["file"] = f"files/{source}"
            entry["sha256"] = sha256_file(files / source)
            entry["bytes"] = (files / source).stat().st_size
        if copy["installer_data"]:
            entry["installer_data"] = copy["installer_data"]
        entries.append(entry)
    recovery = decoded.get(plan["recovery_member"], plan["recovery_member"])
    entries.append({"role": "Recovery", "path": f"{GROUP}/{RECOVERY_PATH}",
                    "member": plan["recovery_member"], "file": f"files/{recovery}",
                    "sha256": sha256_file(files / recovery),
                    "bytes": (files / recovery).stat().st_size, "compress": True})
    generated = out / "generated"
    generated.mkdir(exist_ok=True)
    (generated / "BuildManifest.plist").write_bytes(plan["manifest"])
    (generated / "SystemVersion.plist").write_bytes(plan["system_version"])
    for name, role, path in (
            ("BuildManifest.plist", "Preboot", f"{GROUP}/{plan['restore']}/BuildManifest.plist"),
            ("SystemVersion.plist", "System", "System/Library/CoreServices/SystemVersion.plist")):
        entries.append({"role": role, "path": path, "file": f"generated/{name}",
                        "sha256": sha256_file(generated / name),
                        "bytes": (generated / name).stat().st_size, "generated": True})
    record = {
        "schema": "aura.j773g.stub-files.v1",
        "source": {"url": args.url, "bytes": remote.size, "build": PIN["build"],
                   "version": PIN["version"], "manifest_sha256": PIN["manifest_sha256"],
                   "pinned_by": "aurora-installer NativeInspectionPolicySource.swift"},
        "target": {k: (hex(v) if isinstance(v, int) else v) for k, v in TARGET.items()},
        "restore_bundle": plan["restore"],
        "stub_info": plan["stub_info"],
        "group_placeholder": GROUP,
        "files": entries,
        "downloaded_bytes": remote.fetched,
    }
    (out / "stub-plan.json").write_text(json.dumps(record, indent=2, sort_keys=True) + "\n")
    print(f"wrote {out / 'stub-plan.json'}: {len(entries)} entries, "
          f"{remote.fetched / 1e9:.2f} GB downloaded this run")
    return verify_tree(out)


def verify_tree(out):
    record = json.loads((out / "stub-plan.json").read_text())
    if record.get("schema") != "aura.j773g.stub-files.v1":
        raise StubError("not a J773g stub plan")
    bad, size = 0, 0
    for entry in record["files"]:
        if not safe_relative(entry["path"]):
            raise StubError(f"unsafe path {entry['path']}")
        if "link" in entry:
            continue
        path = out / entry["file"]
        if not path.is_file() or path.stat().st_size != entry["bytes"] \
                or sha256_file(path) != entry["sha256"]:
            print(f"BAD {entry['file']}")
            bad += 1
        size += entry["bytes"]
    roles = {}
    for entry in record["files"]:
        roles[entry["role"]] = roles.get(entry["role"], 0) + 1
    print(f"verify: {len(record['files'])} entries {roles}, {size / 1e9:.2f} GB, "
          f"{bad} bad")
    return 1 if bad else 0


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    f = sub.add_parser("fetch")
    f.add_argument("--out", type=Path, required=True)
    f.add_argument("--url", default=PIN["url"])
    f.add_argument("--decoder", type=Path,
                   help="aurora-installer's macOS/RestoreImage/bin/omarchy-restore-image")
    f.add_argument("--jobs", type=int, default=4)
    f.add_argument("--list-only", action="store_true", help="check the pin, list, fetch nothing")
    v = sub.add_parser("verify")
    v.add_argument("out", type=Path)
    args = parser.parse_args()
    try:
        return fetch(args) if args.command == "fetch" else verify_tree(args.out.resolve())
    except (StubError, urllib.error.URLError, subprocess.CalledProcessError) as error:
        print(f"j773g_stub.py: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
