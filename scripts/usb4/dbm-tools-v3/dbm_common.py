# SPDX-License-Identifier: MIT
"""Piezas comunes de las herramientas del runner del Deck (dbm_proxy.py, dbm_launch.py).

Solo stdlib y sin importar el proxyclient: todo lo de aquí se prueba en el host con memorias falsas.
Lo que toca el Mac (leer y escribir por el proxy) lo hacen dbm_proxy.py y dbm_launch.py pasando
funciones read32/read64/readmem/write32 a estas piezas.

Contenido: lectura de la consola de aura (exportaciones de ntoskrnl, líneas de estado, detector de
cuelgue y de bugcheck), recorrido VA->PA de 4 niveles (granulo de 4 KiB, TTBR1 del invitado),
lista de módulos de Windows, símbolos, PNG, parches en RAM declarativos (dualbootm4.ram-patch.v1),
SART del ANS (nvme.sart=), cabecera NTASIRDK del ramdisk y un lector FAT32 de solo lectura.
"""
import json
import re
import struct
import time
import zlib

TOOLS_API = 2      # 2: vigilancia del invitado (spec "vigil"), mandos NTASIKNB, wdt-arm/wdt-off
DRAM_BASE = 0x10000000000
MASK64 = (1 << 64) - 1

# ----------------------------------------------------------------------------- consola de aura

KEXPORTS_RE = re.compile(r"resolved ntoskrnl exports \(base (0x[0-9a-f]+)\): KiBugCheckData=\+(0x[0-9a-f]+)"
                         r"(?: PsLoadedModuleList=\+(0x[0-9a-f]+))?")
UNDEF_RE = re.compile(r"guest undef vector (0xffff[0-9a-f]+) \(\+0x0\) redirected to EL2 at pa (0x[0-9a-f]+)")
STATUS_RE = re.compile(r"HV: g(\d+) (\S+) pc=(0x[0-9a-f]+)(\(same\))?\s+(\S+)\s+(\S+)\s+elr1=(0x[0-9a-f]+)\s+"
                       r"esr1=(0x[0-9a-f]+)")
STAMP_RE = re.compile(r"\[\s*(\d+\.\d+)\]\s*HV: g\d+ ")
COUNTER_RE = re.compile(r"\b([a-z]+)=(\d+)(?:/\d+)?")
BOOTCPU_RE = re.compile(r"boot CPU (\d+)")
IMAGE_RE = re.compile(r"image at (0x[0-9a-f]+): scanned (\d+) words")
MU_ASSERT_RE = re.compile(r"ASSERT \[[^\]]{1,80}\] [^\r\n]{1,300}")
BRK_F000 = 0xf200f000          # ESR de BRK #0xF000: KiBugCheckDebugBreak sin depurador conectado


def kernel_info(text):
    """{kbase, kbc, psl, kpa} de la ÚLTIMA línea de exportaciones de ntoskrnl (o None)."""
    found = list(KEXPORTS_RE.finditer(text))
    if not found:
        return None
    m = found[-1]
    out = {"kbase": int(m.group(1), 16), "kbc": int(m.group(2), 16),
           "psl": int(m.group(3), 16) if m.group(3) else None, "kpa": None}
    undef = UNDEF_RE.search(text, m.start())
    if undef:
        vva, vpa = int(undef.group(1), 16), int(undef.group(2), 16)
        out["kpa"] = vpa - (vva - out["kbase"])
    return out


def parse_status(line):
    """Línea de estado de aura (una por CPU y segundo) -> dict, o None. `counters`: los contadores del
    último segundo tras el primer '|' (ex, wfx, fiq, vi, ...); `t`: segundos de la consola de aura."""
    m = STATUS_RE.search(line)
    if not m:
        return None
    st = {"cpu": int(m.group(1)), "phase": m.group(2), "pc": int(m.group(3), 16), "same": bool(m.group(4)),
          "el": m.group(5), "daif": m.group(6), "elr1": int(m.group(7), 16), "esr1": int(m.group(8), 16),
          "counters": {}, "t": None}
    rest = line[m.end():].split("|")
    if len(rest) > 1:
        st["counters"] = {k: int(v) for k, v in COUNTER_RE.findall(rest[1])}
    stamp = STAMP_RE.search(line)
    if stamp:
        st["t"] = float(stamp.group(1))
    return st


class StuckDetector:
    """Lee líneas de consola de aura y dice si el invitado se ha quedado parado (misma lógica que la copia
    del runner, deck-runner.py; una prueba de host comprueba que coinciden).

    - bugcheck: la CPU de arranque en fase win* con el PC fijo y esr1 = BRK #0xF000 (KeBugCheck2 ->
      KiBugCheckDebugBreak sin depurador: así quedó el intento 11) durante `brk_lines` líneas;
    - stuck: el PC quieto (el mismo, o dentro de NEAR bytes: un bucle de espera de pocas instrucciones como
      KeIpiGenericCall+0x9c, que en el intento 45 alternaba dos PC a 0x18) y la CPU NO ociosa durante
      `lines[fase]` líneas seguidas (aura las imprime cada ~1 s; Mu tiene esperas legítimas: umbral mayor);
    - ocioso no es colgado: en fase win* una línea con `wfx` >= idle_wfx (la CPU de arranque ejecuta WFI, que
      aura atrapa: el bucle ocioso del núcleo, KiIdleLoop/HalProcessorIdle, con el reloj entregando
      interrupciones) no cuenta y reinicia la cuenta. El 12-dic (intento 73) la WinPE sana tuvo el PC fijo 49
      líneas seguidas con wfx 4800-6600 por línea; un Windows instalado en la pantalla de bloqueo hace lo
      mismo. Un giro esperando una IPI o un BRK tienen wfx 0;
    - fase eterna: `phase_max_s[fase]` segundos (reloj de la consola de aura) seguidos en la misma fase
      (win-carrier = el traspaso GIC->AIC no llega; en el 12-dic duró 1 s; mu 900 s = el menú de AuroraBios
      del intento 09).
    """

    DEFAULT_LINES = {"win": 120, "win-carrier": 120, "mu": 360, "wait-aic": 240}
    DEFAULT_PHASE_MAX_S = {"win-carrier": 300, "wait-aic": 300, "mu": 900}
    IDLE_WFX = 20
    NEAR = 0x100

    def __init__(self, brk_lines=4, lines=None, boot_cpu=None, phase_max_s=None, idle_wfx=None):
        self.brk_lines = brk_lines or 4
        self.lines = dict(self.DEFAULT_LINES)
        if lines:
            self.lines.update(lines)
        self.phase_max_s = dict(self.DEFAULT_PHASE_MAX_S)
        if phase_max_s:
            self.phase_max_s.update(phase_max_s)
        self.idle_wfx = self.IDLE_WFX if idle_wfx is None else idle_wfx
        self.boot_cpu = boot_cpu
        self.same = 0          # líneas seguidas con el PC quieto y sin ociosidad
        self.anchor = None
        self.brk = 0
        self.idle_lines = 0
        self.phase = None
        self.phase_since = None
        self.last = None
        self.verdict = None

    def feed(self, line):
        if self.verdict:
            return self.verdict
        if self.boot_cpu is None:
            m = BOOTCPU_RE.search(line)
            if m:
                self.boot_cpu = int(m.group(1))
        st = parse_status(line)
        if not st or st["cpu"] != (6 if self.boot_cpu is None else self.boot_cpu):
            return None
        self.last = st
        if st["phase"] != self.phase:
            self.phase, self.phase_since = st["phase"], st["t"]
            self.same, self.anchor, self.brk = 0, None, 0
        elif self.phase_since is not None and st["t"] is not None:
            cap = self.phase_max_s.get(st["phase"])
            if cap and st["t"] - self.phase_since >= cap:
                self.verdict = ("stuck", dict(st, why="fase %s durante %.0f s" % (st["phase"], st["t"] - self.phase_since)))
                return self.verdict
        win = st["phase"].startswith("win")
        if win and st["esr1"] != BRK_F000 and st["counters"].get("wfx", 0) >= self.idle_wfx:
            self.idle_lines += 1
            self.same, self.anchor, self.brk = 0, None, 0     # bucle ocioso: no es un cuelgue
            return None
        if self.anchor is not None and (st["same"] or abs(st["pc"] - self.anchor) <= self.NEAR):
            self.same += 1
        else:
            self.anchor, self.same, self.brk = st["pc"], 0, 0
            return None
        if win and st["esr1"] == BRK_F000:
            self.brk += 1
            if self.brk >= self.brk_lines:
                self.verdict = ("bugcheck", st)
                return self.verdict
        limit = self.lines.get(st["phase"], self.lines.get("win" if win else "mu"))
        if limit and self.same >= limit:
            self.verdict = ("stuck", dict(st, why="pc quieto %d líneas sin ociosidad" % self.same))
        return self.verdict


def vigil_verdict(events, loss_ts, console_last_ts, period_s, silent_s=None):
    """¿Quién reinició el Mac durante un invitado con la vigilancia armada? Lógica pura (runner y pruebas).

    events: líneas de vigil.jsonl (dbm_launch.py) con "event" y "ts" (time.time()); loss_ts: cuándo
    desapareció el gadget; console_last_ts: última vez que creció console.log antes de eso.
    -> None (no fue el watchdog: el enlace, o no había vigilancia), "hung-wdt-reset" (el HV o el enlace
    callaron y el watchdog sacó al Mac: lo esperado) o "premature" (la consola seguía viva y el Mac se
    reinició justo al vencer el periodo desde el último cebado: la vigilancia no llegó a realimentar)."""
    if loss_ts is None or not period_s:
        return None
    if silent_s is None:
        # Con un HV muerto la consola calla >= period - feed_every antes del reinicio (138 s con 178/40); con la
        # vigilancia fallando, la consola corre hasta el último segundo.
        silent_s = min(30.0, period_s / 3.0)
    oks = [e.get("ts") for e in events or [] if e.get("event") in ("armed", "fed") and isinstance(e.get("ts"), (int, float))
           and e["ts"] <= loss_ts + 1]
    if not oks:
        return None
    delta = loss_ts - max(oks)
    if not period_s - 25 <= delta <= period_s + 45:
        return None
    if console_last_ts is not None and loss_ts - console_last_ts >= silent_s:
        return "hung-wdt-reset"
    return "premature"


# ----------------------------------------------------------------------------- mandos de la HalExt r2 (NTASIKNB)

KNOBS_MAGIC = b"NTASIKNB"
KNOBS_FIELDS = ("GtdtVirtualLine", "IpiTransport", "EffectiveVirtualLine", "VirtualLineSource",
                "GtdtVirtualGsiv", "EffectiveIpiTransport")
KNOBS_SOURCE = {0: "aún sin elegir", 1: "constante", 2: "GTDT", 3: "forzada", 4: "GTDT rechazado"}
KNOBS_TRANSPORT = {0: "aún sin elegir", 1: "MSR", 2: "HVC", 3: "timbre QEMU"}


def parse_knobs(raw):
    """40 bytes de gNtasiRuntimeKnobs (HalExt r2, RVA 0x12018; Glass parches 0002/0003) -> dict, o None si
    no hay cabecera NTASIKNB v1 de 40 bytes (la DLL del 12-dic no la tiene). Entradas +0x10/+0x14,
    salidas +0x18..+0x24 (lo que eligió NtasiRegisterAic en la fase 0)."""
    if not raw or len(raw) < 40 or raw[:8] != KNOBS_MAGIC or struct.unpack_from("<II", raw, 8) != (1, 40):
        return None
    vals = dict(zip(KNOBS_FIELDS, struct.unpack_from("<6I", raw, 0x10)))
    vals["source"] = KNOBS_SOURCE.get(vals["VirtualLineSource"], "?")
    vals["transport"] = KNOBS_TRANSPORT.get(vals["EffectiveIpiTransport"], "?")
    return vals


# ----------------------------------------------------------------------------- memoria del invitado

def walk(read64, ttbr1, va):
    """VA del kernel de Windows -> PA (4 KiB, 4 niveles, bloques de 1 GiB y 2 MiB). None si no está."""
    table = ttbr1 & 0xfffffffff000
    for level, shift in enumerate((39, 30, 21, 12)):
        entry = read64(table + 8 * ((va >> shift) & 0x1ff))
        if not entry & 1:
            return None
        if level < 3 and not entry & 2:
            mask = (1 << shift) - 1
            return (entry & 0xfffffffff000 & ~mask) | (va & mask)
        table = entry & 0xfffffffff000
    return table | (va & 0xfff)


class GuestMemory:
    """Lecturas por VA con caché de traducción por página (el proxy es lento: cada read64 es un viaje)."""

    def __init__(self, read64, readmem, ttbr1):
        self.read64, self.readmem, self.ttbr1 = read64, readmem, ttbr1
        self.pages = {}

    def pa(self, va):
        page = va & ~0xfff
        if page not in self.pages:
            self.pages[page] = walk(self.read64, self.ttbr1, page)
        base = self.pages[page]
        return None if base is None else base | (va & 0xfff)

    def q(self, va):
        if va is None or va & 7:
            return None
        pa = self.pa(va)
        return None if pa is None else self.read64(pa)

    def bytes(self, va, size):
        out = b""
        while size > 0:
            pa = self.pa(va)
            chunk = min(size, 0x1000 - (va & 0xfff))
            out += self.readmem(pa, chunk) if pa is not None else b"\0" * chunk
            va += chunk
            size -= chunk
        return out


def module_list(mem, head, limit=300):
    """PsLoadedModuleList (LDR_DATA_TABLE_ENTRY: DllBase +0x30, SizeOfImage +0x40, BaseDllName +0x58)."""
    out = []
    entry = mem.q(head)
    while entry and entry != head and len(out) < limit:
        base = mem.q(entry + 0x30) or 0
        size = (mem.q(entry + 0x40) or 0) & 0xffffffff
        length = (mem.q(entry + 0x58) or 0) & 0xffff
        buf = mem.q(entry + 0x60)
        name = mem.bytes(buf, min(length, 512)).decode("utf-16le", "replace") if buf and length else "?"
        out.append((base, size, name))
        entry = mem.q(entry)
    return out


def load_symbols(paths):
    """Mapas de símbolos: JSON {"module": "x.dll", "symbols": [["0x1234", "Nombre"], ...]} (uno por archivo
    o una lista de ellos) o texto "módulo!Nombre 0xRVA" por línea. -> {módulo_en_minúsculas: [(rva, nombre)]}"""
    out = {}
    for path in paths or []:
        try:
            with open(path, errors="replace") as stream:
                text = stream.read()
        except OSError:
            continue
        try:
            data = json.loads(text)
            items = data if isinstance(data, list) else [data]
            for item in items:
                mod = str(item.get("module", "")).lower()
                for rva, name in item.get("symbols", []):
                    out.setdefault(mod, []).append((int(str(rva), 0), str(name)))
        except (ValueError, AttributeError, TypeError):
            for line in text.splitlines():
                m = re.match(r"\s*([^!\s]+)!(\S+)\s+(0x[0-9a-fA-F]+|\d+)\s*$", line)
                if m:
                    out.setdefault(m.group(1).lower(), []).append((int(m.group(3), 0), m.group(2)))
    for syms in out.values():
        syms.sort()
    return out


def symbolize(addr, modules, symbols=None):
    for base, size, name in modules:
        if base <= addr < base + size:
            rva = addr - base
            text = "%s+0x%x" % (name, rva)
            best = None
            for srva, sname in (symbols or {}).get(name.lower(), []):
                if srva <= rva:
                    best = (srva, sname)
                else:
                    break
            if best and rva - best[0] < 0x10000:
                text += " (%s+0x%x)" % (best[1], rva - best[0])
            return text
    return None


def is_return_address(read32_va, value):
    """El valor apunta justo detrás de un BL o BLR (dirección de retorno plausible)."""
    word = read32_va(value - 4)
    if word is None:
        return False
    return (word & 0xfc000000) == 0x94000000 or (word & 0xfffffc1f) == 0xd63f0000


# ----------------------------------------------------------------------------- PNG

def png_rgb(width, height, rows):
    """rows: lista de bytes RGB de `width` píxeles. PNG de 8 bits sin dependencias."""
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xffffffff)
    raw = b"".join(b"\0" + bytes(row) for row in rows)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw, 6)) + chunk(b"IEND", b""))


def fb_row_to_rgb(line, width, depth, step=1):
    out = bytearray()
    for x in range(0, width, step):
        px = line[4 * x:4 * x + 4]
        if len(px) < 4:
            break
        if (depth & 0xff) == 30:
            val = int.from_bytes(px, "little")
            out += bytes(((val >> 22) & 0xff, (val >> 12) & 0xff, (val >> 2) & 0xff))
        else:
            out += bytes((px[2], px[1], px[0]))
    return bytes(out)


def framebuffer_png(readmem, base, stride, width, height, depth, max_width=1920):
    if not (base and stride and width and height) or width > 16384 or height > 16384:
        raise ValueError("framebuffer no válido: base %#x %dx%d stride %d" % (base, width, height, stride))
    step = 1
    while width // step > max_width:
        step += 1
    rows = []
    for y in range(0, height, step):
        rows.append(fb_row_to_rgb(readmem(base + y * stride, width * 4), width, depth, step))
    return png_rgb(len(rows[0]) // 3, len(rows), rows), step


# ----------------------------------------------------------------------------- parches en RAM

PATCH_SCHEMA = "dualbootm4.ram-patch.v1"
MAX_PATCH_WRITES = 512
MAX_PATCH_SPAN = 64 << 20           # |base + off| alrededor del hallazgo
MAX_SEARCH = 2 << 30


def _int(value, what, lo=None, hi=None):
    if isinstance(value, bool):
        raise ValueError("%s no es un número" % what)
    if isinstance(value, int):
        num = value
    elif isinstance(value, str) and re.fullmatch(r"-?(0x[0-9a-fA-F]{1,16}|[0-9]{1,20})", value.strip()):
        num = int(value.strip(), 0)
    else:
        raise ValueError("%s no es un número: %r" % (what, value))
    if (lo is not None and num < lo) or (hi is not None and num > hi):
        raise ValueError("%s fuera de rango: %#x" % (what, num))
    return num


def validate_patch_spec(spec):
    """Comprueba un parche declarativo y lo devuelve normalizado (enteros). ValueError si no vale.

    Formato: {"schema": "dualbootm4.ram-patch.v1", "name", "description",
      "trigger": {"console": REGEX, "nth": 1},
      "search": {"pattern": HEX, "start": PA, "end": PA, "step": N, "max_hits": N, "budget_s": S},
      "groups": [{"id", "base": DESPLAZAMIENTO_DESDE_EL_HALLAZGO, "guard": [{"off", "equals"}],
                  "writes": [{"off", "old"?, "new"}]}]}
    Solo palabras de 32 bits, solo DRAM del invitado (>= 0x10000000000) y alrededor del hallazgo."""
    if not isinstance(spec, dict) or spec.get("schema") != PATCH_SCHEMA:
        raise ValueError("no es %s" % PATCH_SCHEMA)
    name = spec.get("name")
    if not isinstance(name, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._+-]{0,63}", name):
        raise ValueError("name no válido: %r" % (name,))
    trig = spec.get("trigger")
    if not isinstance(trig, dict) or not isinstance(trig.get("console"), str) or not 0 < len(trig["console"]) <= 200:
        raise ValueError("%s: trigger.console (regex de la consola de aura) es obligatorio" % name)
    re.compile(trig["console"])
    nth = _int(trig.get("nth", 1), "trigger.nth", 1, 16)
    srch = spec.get("search")
    if not isinstance(srch, dict):
        raise ValueError("%s: falta search" % name)
    pat = srch.get("pattern")
    if not isinstance(pat, str) or not re.fullmatch(r"([0-9a-fA-F]{2}){4,64}", pat):
        raise ValueError("%s: search.pattern debe ser hex de 4 a 64 bytes" % name)
    start = _int(srch.get("start"), "search.start", DRAM_BASE, DRAM_BASE + (1 << 40))
    end = _int(srch.get("end"), "search.end", start + 1, start + MAX_SEARCH)
    step = _int(srch.get("step", 0x100000), "search.step", 0x1000, 0x1000000)
    max_hits = _int(srch.get("max_hits", 1), "search.max_hits", 1, 8)
    budget = srch.get("budget_s", 30)
    if not isinstance(budget, (int, float)) or isinstance(budget, bool) or not 1 <= budget <= 300:
        raise ValueError("%s: search.budget_s 1..300" % name)
    groups = spec.get("groups")
    if not isinstance(groups, list) or not groups:
        raise ValueError("%s: groups vacío" % name)
    out_groups, seen, total = [], set(), 0
    for group in groups:
        if not isinstance(group, dict) or not isinstance(group.get("id"), str) or \
                not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._+-]{0,63}", group["id"]) or group["id"] in seen:
            raise ValueError("%s: grupo sin id válido o repetido: %r" % (name, group))
        seen.add(group["id"])
        base = _int(group.get("base", 0), "base", -MAX_PATCH_SPAN, MAX_PATCH_SPAN)
        guards = []
        for guard in group.get("guard", []) or []:
            if not isinstance(guard, dict):
                raise ValueError("%s/%s: guard no válido" % (name, group["id"]))
            guards.append({"off": _int(guard.get("off"), "guard.off", -MAX_PATCH_SPAN, MAX_PATCH_SPAN),
                           "equals": _int(guard.get("equals"), "guard.equals", 0, 0xffffffff)})
        writes = []
        for wr in group.get("writes", []) or []:
            if not isinstance(wr, dict) or "new" not in wr:
                raise ValueError("%s/%s: write sin new" % (name, group["id"]))
            item = {"off": _int(wr.get("off"), "write.off", -MAX_PATCH_SPAN, MAX_PATCH_SPAN),
                    "new": _int(wr["new"], "write.new", 0, 0xffffffff)}
            if "old" in wr:
                item["old"] = _int(wr["old"], "write.old", 0, 0xffffffff)
            if (base + item["off"]) % 4:
                raise ValueError("%s/%s: escritura no alineada a 4" % (name, group["id"]))
            writes.append(item)
        if not writes:
            raise ValueError("%s/%s: grupo sin escrituras" % (name, group["id"]))
        total += len(writes)
        out_groups.append({"id": group["id"], "base": base, "guard": guards, "writes": writes,
                           "description": str(group.get("description", ""))[:300]})
    if total > MAX_PATCH_WRITES:
        raise ValueError("%s: demasiadas escrituras (%d)" % (name, total))
    return {"schema": PATCH_SCHEMA, "name": name, "description": str(spec.get("description", ""))[:1000],
            "trigger": {"console": trig["console"], "nth": nth},
            "search": {"pattern": bytes.fromhex(pat), "start": start, "end": end, "step": step,
                       "max_hits": max_hits, "budget_s": float(budget)},
            "groups": out_groups}


def find_pattern(readmem, start, end, step, pattern, max_hits=1, budget_s=30.0, clock=time.monotonic):
    """Busca `pattern` en la memoria física [start, end) por bloques de `step` (con solape)."""
    hits, t0, base = [], clock(), start
    overlap = len(pattern) - 1
    while base < end and len(hits) < max_hits:
        if clock() - t0 > budget_s:
            return hits, "budget"
        size = min(step + overlap, end - base)
        block = readmem(base, size)
        at = block.find(pattern)
        while at >= 0 and len(hits) < max_hits:
            if base + at not in hits:
                hits.append(base + at)
            at = block.find(pattern, at + 1)
        base += step
    return hits, "done"


def apply_patch(read32, write32, spec, hit, groups=None, dram=(DRAM_BASE, DRAM_BASE + (1 << 40)), log=None):
    """Aplica los grupos de `spec` (normalizado) alrededor de `hit`. Cada escritura con `old` solo se hace
    si la palabra actual vale `old` (si no: NO COINCIDE y no se toca). Devuelve la lista de resultados."""
    results = []
    want = set(groups) if groups is not None else None
    for group in spec["groups"]:
        if want is not None and group["id"] not in want:
            continue
        base = hit + group["base"]
        guard_ok = True
        for guard in group["guard"]:
            addr = base + guard["off"]
            if not dram[0] <= addr < dram[1]:
                guard_ok = False
                break
            if read32(addr) != guard["equals"]:
                guard_ok = False
                break
        if not guard_ok:
            results.append({"group": group["id"], "status": "guard-mismatch"})
            if log:
                log("%s/%s: guarda no coincide, grupo omitido" % (spec["name"], group["id"]))
            continue
        for wr in group["writes"]:
            addr = base + wr["off"]
            res = {"group": group["id"], "pa": "%#x" % addr, "new": "%#x" % wr["new"]}
            if not dram[0] <= addr < dram[1] or abs(addr - hit) > MAX_PATCH_SPAN:
                res["status"] = "outside-dram"
            else:
                cur = read32(addr)
                res["was"] = "%#x" % cur
                if "old" in wr and cur != wr["old"] and cur != wr["new"]:
                    res["status"] = "mismatch"
                elif cur == wr["new"]:
                    res["status"] = "already"
                else:
                    write32(addr, wr["new"])
                    res["status"] = "ok" if read32(addr) == wr["new"] else "readback-failed"
            results.append(res)
            if log:
                log("%s/%s PA %s %s -> %s %s" % (spec["name"], group["id"], res["pa"], res.get("was"), res["new"],
                                                 res["status"].upper()))
    return results


# ----------------------------------------------------------------------------- SART del ANS (nvme.sart=)

SART_LAYOUT = {3: (0x00, 0x40, 0x80), 4: (0x00, 0x60, 0xc0)}


def sart_entries(read32, base, version, count=16):
    """Lo que hacía sart_var.py (12-dic, intentos 27-73): flags, paddr>>12 y size>>12 por entrada."""
    if version not in SART_LAYOUT:
        raise ValueError("versión de SART desconocida: %r" % (version,))
    lay = SART_LAYOUT[version]
    out = []
    for i in range(count):
        flags = read32(base + lay[0] + 4 * i) & 0xff
        paddr = read32(base + lay[1] + 4 * i) << 12
        size = read32(base + lay[2] + 4 * i) << 12
        if not flags and not size:
            continue
        out.append((i, flags, paddr, size))
    return out


def sart_var(entries):
    """La línea que aura lee en payload.c (nvme_set_sart_var): 48 dígitos hex por entrada."""
    if not entries:
        return ""
    return "nvme.sart=" + "".join("%016x%016x%016x" % (i << 8 | f, pa, sz) for i, f, pa, sz in entries)


# ----------------------------------------------------------------------------- cabecera NTASIRDK

NTASI_MAGIC = b"NTASIRDK"
NTASI_HEADER_SIZE = 4096


def ntasi_header(image_size, image_crc32):
    """Cabecera de 4 KiB que Mu (MemoryInitPeiLib) busca en FdTop delante del ramdisk (formato de
    Glass/tools/prepare-appended-fat-ramdisk.py, versión 2)."""
    prefix = struct.pack("<8sIIQI", NTASI_MAGIC, 2, NTASI_HEADER_SIZE, image_size, image_crc32 & 0xffffffff)
    head = prefix + struct.pack("<I", zlib.crc32(prefix) & 0xffffffff)
    return head + bytes(NTASI_HEADER_SIZE - len(head))


def crc32_file(path, chunk=1 << 22):
    crc = 0
    with open(path, "rb") as stream:
        while True:
            block = stream.read(chunk)
            if not block:
                break
            crc = zlib.crc32(block, crc)
    return crc & 0xffffffff


# ----------------------------------------------------------------------------- FAT32 de solo lectura

class FatReader:
    """Lee archivos de una FAT32 dentro de una partición. read_lba(lba) devuelve un bloque de `lba_size`."""

    def __init__(self, read_lba, part_start_lba, lba_size=4096):
        self.read_lba, self.start, self.lba_size = read_lba, part_start_lba, lba_size
        self.cache = {}
        boot = self.rd(0, 512)
        if boot[510:512] != b"\x55\xaa":
            raise ValueError("la partición no tiene sector de arranque FAT")
        self.bps, self.spc, rsv, nfats = struct.unpack_from("<HBHB", boot, 11)
        fat_size, = struct.unpack_from("<I", boot, 36)
        self.root, = struct.unpack_from("<I", boot, 44)
        if not self.bps or not self.spc or not fat_size:
            raise ValueError("BPB de FAT32 no válido")
        self.label = boot[71:82].decode("latin1", "replace").strip()
        self.fat_off = rsv * self.bps
        self.data_off = (rsv + nfats * fat_size) * self.bps
        self.cluster = self.bps * self.spc

    def block(self, lba):
        if lba not in self.cache:
            if len(self.cache) > 4096:
                self.cache.clear()
            self.cache[lba] = self.read_lba(lba)
        return self.cache[lba]

    def rd(self, off, length):
        out = b""
        while length > 0:
            data = self.block(self.start + off // self.lba_size)
            k = off % self.lba_size
            take = min(length, self.lba_size - k)
            out += data[k:k + take]
            off += take
            length -= take
        return out

    def chain(self, cluster, limit=1 << 20):
        n = 0
        while 2 <= cluster < 0x0ffffff8 and n < limit:
            yield cluster
            n += 1
            cluster = struct.unpack("<I", self.rd(self.fat_off + 4 * cluster, 4))[0] & 0x0fffffff

    def read_chain(self, cluster, size=None, max_bytes=64 << 20):
        out = b""
        for c in self.chain(cluster):
            out += self.rd(self.data_off + (c - 2) * self.cluster, self.cluster)
            if (size is not None and len(out) >= size) or len(out) >= max_bytes:
                break
        return out if size is None else out[:size]

    def listdir(self, cluster):
        data = self.read_chain(cluster, max_bytes=1 << 20)
        lfn, out = "", []
        for i in range(0, len(data), 32):
            e = data[i:i + 32]
            if len(e) < 32 or e[0] == 0:
                break
            if e[0] == 0xe5:
                lfn = ""
                continue
            if e[11] == 0x0f:
                part = (e[1:11] + e[14:26] + e[28:32]).decode("utf-16le", "ignore").split("\0")[0]
                lfn = part + lfn
                continue
            short = e[:8].decode("latin1").strip()
            ext = e[8:11].decode("latin1").strip()
            name = lfn or (short + ("." + ext if ext else ""))
            lfn = ""
            first = struct.unpack_from("<H", e, 20)[0] << 16 | struct.unpack_from("<H", e, 26)[0]
            out.append({"name": name, "dir": bool(e[11] & 0x10), "cluster": first,
                        "size": struct.unpack_from("<I", e, 28)[0]})
        return out

    def find(self, path):
        cluster, entry = self.root, None
        for part in [p for p in re.split(r"[\\/]", path) if p]:
            entry = next((x for x in self.listdir(cluster) if x["name"].lower() == part.lower()), None)
            if entry is None:
                return None
            cluster = entry["cluster"]
        return entry if entry is not None else {"name": "", "dir": True, "cluster": self.root, "size": 0}


def gpt_find_partition(read_lba, guid_bytes_le, lba_size=4096):
    head = read_lba(1)
    if head[:8] != b"EFI PART":
        raise ValueError("no hay GPT en el LBA 1")
    entry_lba, count, esize = struct.unpack_from("<QII", head, 72)
    if not 1 <= count <= 1024 or not 128 <= esize <= 1024:
        raise ValueError("GPT con geometría no válida")
    for i in range(count):
        raw = read_lba(entry_lba + i * esize // lba_size)
        e = raw[(i * esize) % lba_size:][:esize]
        if e[16:32] == guid_bytes_le:
            first, last = struct.unpack_from("<QQ", e, 32)
            return first, last, e[56:128].decode("utf-16le", "replace").strip("\0")
    return None
