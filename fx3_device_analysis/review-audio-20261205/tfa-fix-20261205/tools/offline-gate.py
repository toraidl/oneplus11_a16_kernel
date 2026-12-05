#!/usr/bin/env python3
"""Offline module/kernel gate for an FX3 boot candidate.

usage: offline-gate.py VMLINUX MODULES_BUILTIN RAMDISK(.cpio.gz | boot.img) [--expect-this-module N]

Checks, for every lib/modules/5.15/*.ko in the ramdisk:
  1. __ksymtab names do not intersect vmlinux __ksymtab (and not each other);
  2. module name is neither in modules.builtin nor a built-in module_param prefix;
  3. .gnu.linkonce.this_module size equals --expect-this-module (default 960)
     and vermagic flags after the first word equal the kernel's;
  4. every __versions CRC matches vmlinux or the exporting initramfs module;
  5. every undefined symbol is exported by vmlinux or by a module in its
     modules.dep closure, and every modules.load entry follows its deps;
  6. every modules.options parameter is a parm of that module.
Exits non-zero if any check fails.
"""
import argparse
import gzip
import mmap
import re
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

LLVM = "/home/bruce/kernel_build/oneplus11_a16/kernel_platform/prebuilts/clang/host/linux-x86/clang-r450784e/bin"
MODDIR = b"lib/modules/5.15/"


def canon(name):
    return name.replace("-", "_")


def nm(path, *flags):
    out = subprocess.run([f"{LLVM}/llvm-nm", *flags, str(path)], capture_output=True, text=True, check=True).stdout
    return [line.split() for line in out.splitlines() if line.strip()]


def symbols(path):
    exports, crcs = set(), {}
    for f in nm(path):
        if len(f) != 3:
            continue
        addr, kind, name = f
        if name.startswith("__ksymtab_") and kind not in "Nn":
            exports.add(name[len("__ksymtab_"):])
        elif name.startswith("__crc_"):
            crcs[name[len("__crc_"):]] = int(addr, 16)
    return exports, crcs


def elf_sections(data):
    shoff, = struct.unpack_from("<Q", data, 0x28)
    shentsize, shnum, shstrndx = struct.unpack_from("<HHH", data, 0x3a)
    hdrs = [struct.unpack_from("<IIQQQQIIQQ", data, shoff + i * shentsize) for i in range(shnum)]
    stro = hdrs[shstrndx][4]
    out = {}
    for h in hdrs:
        end = data.find(b"\0", stro + h[0])
        out[bytes(data[stro + h[0]:end]).decode()] = h
    return out


def modinfo(data):
    sec = elf_sections(data)[".modinfo"]
    info = {}
    for item in bytes(data[sec[4]:sec[4] + sec[5]]).split(b"\0"):
        if b"=" in item:
            k, v = item.decode().split("=", 1)
            info.setdefault(k, []).append(v)
    return info


def versions(data):
    sec = elf_sections(data).get("__versions")
    if not sec:
        return []
    raw = bytes(data[sec[4]:sec[4] + sec[5]])
    return [(raw[i + 8:i + 64].split(b"\0", 1)[0].decode(), struct.unpack_from("<Q", raw, i)[0])
            for i in range(0, len(raw), 64)]


def builtin_param_prefixes(vmlinux):
    with open(vmlinux, "rb") as fh:
        data = mmap.mmap(fh.fileno(), 0, access=mmap.ACCESS_READ)
    phoff, = struct.unpack_from("<Q", data, 0x20)
    phentsize, phnum = struct.unpack_from("<HH", data, 0x36)
    loads = []
    for i in range(phnum):
        p_type, _, p_off, p_vaddr, _, p_filesz = struct.unpack_from("<IIQQQQ", data, phoff + i * phentsize)
        if p_type == 1:
            loads.append((p_vaddr, p_off, p_filesz))

    def cstr(vaddr):
        for va, off, size in loads:
            if va <= vaddr < va + size:
                o = off + vaddr - va
                return bytes(data[o:data.find(b"\0", o)]).decode(errors="replace")
        return None

    sec = elf_sections(data)["__param"]
    names = [cstr(struct.unpack_from("<Q", data, sec[4] + i)[0]) for i in range(0, sec[5], 40)]
    prefixes = {n.split(".", 1)[0] for n in names if n and "." in n}
    magic = re.search(rb"5\.15\.[0-9][!-~]* SMP [ -~]*aarch64", data)
    kernel_vermagic = magic.group(0).decode() if magic else None
    return prefixes, len(names), kernel_vermagic


def newc(raw):
    pos, files = 0, {}
    while True:
        f = [int(raw[i:i + 8], 16) for i in range(pos + 6, pos + 110, 8)]
        name = raw[pos + 110:pos + 110 + f[11] - 1]
        content = (pos + 110 + f[11] + 3) & ~3
        files[name] = raw[content:content + f[6]]
        pos = (content + f[6] + 3) & ~3
        if name == b"TRAILER!!!":
            return files


def ramdisk_bytes(path):
    raw = Path(path).read_bytes()
    if raw[:8] == b"ANDROID!":
        page, = struct.unpack_from("<I", raw, 36)
        ksize, rsize = struct.unpack_from("<I", raw, 8)[0], struct.unpack_from("<I", raw, 16)[0]
        start = page + ((ksize + page - 1) & ~(page - 1))
        raw = raw[start:start + rsize]
    return gzip.decompress(raw)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("vmlinux")
    ap.add_argument("modules_builtin")
    ap.add_argument("ramdisk")
    ap.add_argument("--expect-this-module", type=int, default=960)
    a = ap.parse_args()

    fails = []
    kexports, kcrcs = symbols(a.vmlinux)
    prefixes, nparams, kmagic = builtin_param_prefixes(a.vmlinux)
    builtin = {canon(Path(l).stem) for l in Path(a.modules_builtin).read_text().split()}
    files = newc(ramdisk_bytes(a.ramdisk))
    kos = {n[len(MODDIR):].decode(): d for n, d in files.items() if n.startswith(MODDIR) and n.endswith(b".ko")}
    text = lambda n: files.get(MODDIR + n, b"").decode()
    load = text(b"modules.load").split()
    deps = {}
    for line in text(b"modules.dep").splitlines():
        if ":" in line:
            k, v = line.split(":", 1)
            deps[k.strip()] = v.split()

    print(f"vmlinux: {a.vmlinux}")
    print(f"vmlinux __ksymtab exports: {len(kexports)}; __crc entries: {len(kcrcs)}; __param entries: {nparams}; "
          f"built-in param prefixes: {len(prefixes)}; modules.builtin entries: {len(builtin)}")
    print(f"kernel vermagic: {kmagic}")
    print(f"ramdisk modules: {len(kos)}; modules.load entries: {len(load)}")

    info, mexports, mcrcs, undef = {}, {}, {}, {}
    with tempfile.TemporaryDirectory() as tmp:
        for name, data in sorted(kos.items()):
            p = Path(tmp) / name
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(data)
            info[name] = modinfo(data)
            mexports[name], mcrcs[name] = symbols(p)
            undef[name] = {f[-1] for f in nm(p, "-u")}

    # 1. export collisions
    total = 0
    owners = {}
    for name in sorted(kos):
        hit = sorted(mexports[name] & kexports)
        total += len(hit)
        if hit:
            fails.append(f"{name}: {len(hit)} exports owned by vmlinux")
            print(f"COLLISION {name} ({len(hit)}): {' '.join(hit)}")
        for s in mexports[name]:
            owners.setdefault(s, []).append(name)
    dup = {s: o for s, o in owners.items() if len(o) > 1}
    for s, o in sorted(dup.items()):
        fails.append(f"{s}: exported by {o}")
    print(f"GATE1 export collision vmlinux∩modules = {total}; module∩module = {len(dup)}")

    # 2. module name vs built-in
    clash = []
    for name in sorted(kos):
        mod = canon(info[name].get("name", [Path(name).stem])[0])
        if mod in builtin or mod in prefixes:
            clash.append(mod)
    if clash:
        fails.append(f"module names built in: {clash}")
    print(f"GATE2 module name ∈ modules.builtin ∪ built-in param prefixes = {len(clash)} {clash}")

    # 3. struct module size and vermagic flags
    kflags = kmagic.split(" ", 1)[1] if kmagic else None
    bad = []
    for name, data in sorted(kos.items()):
        size = elf_sections(data)[".gnu.linkonce.this_module"][5]
        vm = info[name].get("vermagic", [""])[0]
        if size != a.expect_this_module or vm.split(" ", 1)[-1] != kflags or not vm.startswith("5.15."):
            bad.append((name, size, vm))
    for b in bad:
        fails.append(f"ABI {b}")
        print(f"ABI-MISMATCH {b}")
    print(f"GATE3 this_module!={a.expect_this_module} or vermagic-flag mismatch = {len(bad)}")

    # 4. CRCs
    provider = {s: o[0] for s, o in owners.items()}
    crc_bad, crc_unres, crc_n = [], [], 0
    for name, data in sorted(kos.items()):
        for sym, crc in versions(data):
            crc_n += 1
            want = kcrcs.get(sym)
            if want is None and sym in provider:
                want = mcrcs[provider[sym]].get(sym)
            if want is None:
                crc_unres.append((name, sym))
            elif want != crc:
                crc_bad.append((name, sym, hex(crc), hex(want)))
    for b in crc_bad + crc_unres:
        fails.append(f"CRC {b}")
        print(f"CRC-PROBLEM {b}")
    print(f"GATE4 __versions entries={crc_n} crc_mismatch={len(crc_bad)} unresolved={len(crc_unres)}")

    # 5. undefined symbols, deps, load order
    def closure(m, seen=None):
        seen = set() if seen is None else seen
        for d in deps.get(m, []):
            if d not in seen:
                seen.add(d)
                closure(d, seen)
        return seen

    unres, deperr, order = [], [], []
    pos = {m: i for i, m in enumerate(load)}
    for name in sorted(kos):
        reach = closure(name)
        for sym in sorted(undef[name]):
            if sym in kexports:
                continue
            if sym not in provider:
                unres.append((name, sym))
            elif provider[sym] not in reach:
                deperr.append((name, sym, provider[sym]))
    for m in load:
        if m not in kos:
            order.append((m, "missing from ramdisk"))
        for d in closure(m):
            if d not in pos or pos[d] > pos[m]:
                order.append((m, d))
    for b in unres + deperr + order:
        fails.append(f"LINK {b}")
        print(f"LINK-PROBLEM {b}")
    print(f"GATE5 unresolved_undefined={len(unres)} provider_not_in_dep_closure={len(deperr)} load_order_errors={len(order)}")

    # 6. options
    opt_bad = []
    by_name = {canon(info[n].get("name", [""])[0]): n for n in kos}
    for line in text(b"modules.options").splitlines():
        f = line.split()
        if len(f) < 2 or f[0] != "options":
            continue
        mod = by_name.get(canon(f[1]))
        if not mod:
            opt_bad.append((f[1], "module absent"))
            continue
        parms = {p.split(":", 1)[0] for p in info[mod].get("parm", [])} | {
            p.split(":", 1)[0] for p in info[mod].get("parmtype", [])}
        for arg in f[2:]:
            if arg.split("=", 1)[0] not in parms:
                opt_bad.append((f[1], arg))
        print(f"options {f[1]}: {' '.join(f[2:])}")
    for b in opt_bad:
        fails.append(f"OPTION {b}")
        print(f"OPTION-PROBLEM {b}")
    print(f"GATE6 unknown module options = {len(opt_bad)}")

    print("RESULT", "PASS" if not fails else f"FAIL ({len(fails)})")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
