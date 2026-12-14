#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""SM8250 Linux 5.15 Unified Boot Ramdisk Cleaner, Packer & 8-Gate Verifier.

Rebuilds OPPO Find X3 (fx3) and OnePlus 8T (kebab) Boot v2 images from a
shared declarative specification (`sm8250_boot_spec.json`):
  1. Preserves each board's verified kernel Image, migrated 5.15 DTB, and
     minimal stock first-stage ramdisk skeleton (pure stock /init, avb, fstab).
  2. Strips all legacy bring-up binaries/scripts/overrides and broken nodes.
  3. Unifies the 4 previously diverged SM8250 early .ko modules, removes dead
     and diagnostic probe modules, and runs `llvm-strip --strip-debug` on
     every ramdisk .ko.
  4. Applies a single unified SM8250 `cmdline` (<512B), `#BOOTCONFIG`, and
     `modules.options` across both boards.
  5. Emits clean `noksu` and `ksulkm` (plus optional extra-cmdline) variants.
  6. Enforces 8 offline verification gates (including full boot+vendor ABI CRC
     closure and 100% byte-identical cross-device shared .ko parity).
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import io
import json
import os
import shutil
import stat
import struct
import subprocess
import sys
import tempfile
import zlib
from pathlib import Path

TRAILER = b"TRAILER!!!"
MOD_PREFIX = "lib/modules/5.15/"


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def align_up(val: int, boundary: int) -> int:
    return (val + boundary - 1) & ~(boundary - 1)


def parse_boot_v2(blob: bytes) -> dict:
    if blob[:8] != b"ANDROID!":
        raise ValueError("Not an Android boot image")
    (
        ksize,
        kaddr,
        rsize,
        raddr,
        ssize,
        saddr,
        tags_addr,
        psize,
        hver,
        osver,
    ) = struct.unpack_from("<10I", blob, 8)
    if hver != 2:
        raise ValueError(f"Expected Boot Header v2, got v{hver}")
    rec_dtbo_size = struct.unpack_from("<I", blob, 1632)[0]
    dtb_size = struct.unpack_from("<I", blob, 1648)[0]

    off = psize
    kernel = blob[off : off + ksize]
    off += align_up(ksize, psize)
    ramdisk = blob[off : off + rsize]
    off += align_up(rsize, psize)
    second = blob[off : off + ssize]
    off += align_up(ssize, psize)
    recovery_dtbo = blob[off : off + rec_dtbo_size]
    off += align_up(rec_dtbo_size, psize)
    dtb = blob[off : off + dtb_size]

    cmd1 = blob[64:576].split(b"\x00", 1)[0].decode("ascii", errors="replace")
    cmd2 = blob[608:1632].split(b"\x00", 1)[0].decode("ascii", errors="replace")
    return {
        "header": bytearray(blob[:psize]),
        "psize": psize,
        "cmdline_primary": cmd1,
        "cmdline_extra": cmd2,
        "kernel": kernel,
        "ramdisk": ramdisk,
        "second": second,
        "recovery_dtbo": recovery_dtbo,
        "dtb": dtb,
    }


def split_ramdisk_and_bootconfig(ramdisk: bytes) -> tuple[bytes, bytes]:
    if ramdisk[:2] != b"\x1f\x8b":
        raise ValueError("Expected gzip ramdisk")
    d = zlib.decompressobj(16 + zlib.MAX_WBITS)
    cpio = d.decompress(ramdisk) + d.flush()
    trailer = d.unused_data
    bc_blob = b""
    if trailer.endswith(b"#BOOTCONFIG\n"):
        bc_size, bc_csum = struct.unpack_from("<II", trailer, len(trailer) - 20)
        bc_total = bc_size + 20
        bc_blob = trailer[-bc_total:]
        if (sum(bc_blob[:bc_size]) & 0xFFFFFFFF) != bc_csum:
            raise ValueError("Existing #BOOTCONFIG checksum mismatch")
    return cpio, bc_blob


def parse_cpio(blob: bytes) -> list[tuple[str, list[int], bytes]]:
    entries: list[tuple[str, list[int], bytes]] = []
    pos = 0
    n = len(blob)
    while pos + 110 <= n:
        magic = blob[pos : pos + 6]
        if magic not in (b"070701", b"070702"):
            raise ValueError(f"Bad CPIO magic {magic!r} at {pos}")
        fields = [int(blob[pos + 6 + i * 8 : pos + 14 + i * 8], 16) for i in range(13)]
        filesize, namesize = fields[6], fields[11]
        name_start = pos + 110
        name = blob[name_start : name_start + namesize - 1].decode("utf-8", errors="surrogateescape")
        data_start = align_up(name_start + namesize, 4)
        data = blob[data_start : data_start + filesize]
        pos = align_up(data_start + filesize, 4)
        if name == "TRAILER!!!":
            break
        entries.append((name, fields, data))
    return entries


def build_cpio(entries: list[tuple[str, list[int], bytes]]) -> bytes:
    out = bytearray()

    def write_rec(name: str, fields: list[int], data: bytes) -> None:
        name_b = name.encode("utf-8", errors="surrogateescape") + b"\x00"
        f = list(fields)
        f[6] = len(data)
        f[11] = len(name_b)
        hdr = "070701" + "".join(f"{v:08X}" for v in f)
        out.extend(hdr.encode("ascii"))
        out.extend(name_b)
        while len(out) % 4:
            out.append(0)
        out.extend(data)
        while len(out) % 4:
            out.append(0)

    for idx, (name, fields, data) in enumerate(entries, start=1):
        f = list(fields)
        f[0] = idx
        f[5] = 0  # deterministic mtime
        write_rec(name, f, data)

    write_rec("TRAILER!!!", [0, 0, 0, 0, 1, 0, 0, 0, 0, 0, 0, 11, 0], b"")
    while len(out) % 512:
        out.append(0)
    return bytes(out)


def make_entry(name: str, mode: int, data: bytes = b"", uid: int = 0, gid: int = 0) -> tuple[str, list[int], bytes]:
    nlink = 2 if stat.S_ISDIR(mode) else 1
    fields = [0, mode, uid, gid, nlink, 0, len(data), 0, 0, 0, 0, len(name.encode("utf-8")) + 1, 0]
    return (name, fields, data)


def build_bootconfig_footer(lines: list[str]) -> bytes:
    raw = ("\n".join(lines) + "\n").encode("ascii")
    pad = 4 - (len(raw) % 4)
    payload = raw + (b"\x00" * pad)
    csum = sum(payload) & 0xFFFFFFFF
    return payload + struct.pack("<II", len(payload), csum) + b"#BOOTCONFIG\n"


def write_cmdline(header: bytearray, cmdline: str) -> None:
    raw = cmdline.encode("ascii")
    if len(raw) > 511:
        raise ValueError(f"Primary cmdline exceeds 511 bytes ({len(raw)} B): {cmdline}")
    header[64:576] = raw + b"\x00" * (512 - len(raw))
    header[608:1632] = b"\x00" * 1024


def build_boot_v2(parsed: dict, cmdline: str, ramdisk_bytes: bytes) -> bytes:
    psize = parsed["psize"]
    hdr = bytearray(parsed["header"])
    kernel = parsed["kernel"]
    second = parsed["second"]
    rec_dtbo = parsed["recovery_dtbo"]
    dtb = parsed["dtb"]

    write_cmdline(hdr, cmdline)
    struct.pack_into("<I", hdr, 8, len(kernel))
    struct.pack_into("<I", hdr, 16, len(ramdisk_bytes))
    struct.pack_into("<I", hdr, 1648, len(dtb))

    h = hashlib.sha1()
    for blob in (kernel, ramdisk_bytes, second, rec_dtbo, dtb):
        h.update(blob)
        h.update(struct.pack("<I", len(blob)))
    hdr[576:608] = h.digest().ljust(32, b"\x00")

    out = bytearray(hdr)
    for blob in (kernel, ramdisk_bytes, second, rec_dtbo, dtb):
        if not blob:
            continue
        out.extend(blob)
        pad = align_up(len(blob), psize) - len(blob)
        if pad:
            out.extend(b"\x00" * pad)
    return bytes(out)


_STRIP_CACHE: dict[str, bytes] = {}


def strip_ko_debug(llvm_strip: Path, ko_bytes: bytes, tmp_dir: Path, name: str) -> bytes:
    key = sha256_bytes(ko_bytes)
    cached = _STRIP_CACHE.get(key)
    if cached is not None:
        return cached
    p = tmp_dir / name
    p.write_bytes(ko_bytes)
    subprocess.run([str(llvm_strip), "--strip-debug", str(p)], check=True)
    stripped = p.read_bytes()
    p.unlink()
    _STRIP_CACHE[key] = stripped
    return stripped


def parse_elf64_ko(blob: bytes) -> dict:
    if len(blob) < 64 or blob[:4] != b"\x7fELF" or blob[4] != 2:
        raise ValueError("Invalid ELF64 module")
    e_shoff = struct.unpack_from("<Q", blob, 40)[0]
    e_shentsize, e_shnum, e_shstrndx = struct.unpack_from("<HHH", blob, 58)
    shdrs = [struct.unpack_from("<IIQQQQIIQQ", blob, e_shoff + i * e_shentsize) for i in range(e_shnum)]
    shstr_off, shstr_sz = shdrs[e_shstrndx][4], shdrs[e_shstrndx][5]
    shstr = blob[shstr_off : shstr_off + shstr_sz]

    def sname(sh_name: int) -> str:
        end = shstr.find(b"\x00", sh_name)
        return shstr[sh_name:end].decode("ascii", errors="replace")

    sections: dict[str, tuple] = {}
    debug_sections: list[str] = []
    for sh in shdrs:
        nm = sname(sh[0])
        sections[nm] = sh
        if nm.startswith(".debug") or nm.startswith(".rela.debug"):
            debug_sections.append(nm)

    # Imported symbol CRCs from __versions
    versions: dict[str, int] = {}
    if "__versions" in sections:
        sh = sections["__versions"]
        vdata = blob[sh[4] : sh[4] + sh[5]]
        for off in range(0, len(vdata) - (len(vdata) % 64), 64):
            crc_u64, raw_nm = struct.unpack_from("<Q56s", vdata, off)
            nm = raw_nm.split(b"\x00", 1)[0].decode("ascii", errors="replace")
            if nm:
                versions[nm] = crc_u64 & 0xFFFFFFFF

    # Exported symbols + CRCs (__kcrctab / __kcrctab_gpl + __ksymtab_strings / symtab __crc_*)
    exports: dict[str, int] = {}
    symsh = next((s for s in shdrs if s[1] == 2), None)
    if symsh is not None:
        strsh = shdrs[symsh[6]]
        strtab = blob[strsh[4] : strsh[4] + strsh[5]]
        entsz = symsh[9] or 24
        for idx in range(1, symsh[5] // entsz):
            st_name, _info, _other, st_shndx, st_val, _sz = struct.unpack_from(
                "<IBBHQQ", blob, symsh[4] + idx * entsz
            )
            if st_name == 0:
                continue
            end = strtab.find(b"\x00", st_name)
            nm = strtab[st_name:end].decode("ascii", errors="replace")
            if nm.startswith("__crc_") and st_shndx == 0xFFF1:  # SHN_ABS
                exports[nm[6:]] = st_val & 0xFFFFFFFF

    return {
        "debug_sections": debug_sections,
        "has_symtab": symsh is not None,
        "versions": versions,
        "exports": exports,
    }


def load_vmlinux_symvers(path: Path) -> dict[str, int]:
    out: dict[str, int] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        parts = line.split("\t")
        if len(parts) >= 2:
            out[parts[1]] = int(parts[0], 16) & 0xFFFFFFFF
    return out


def extract_vendor_515_kos(extract_erofs: Path, vendor_img: Path) -> dict[str, bytes]:
    with tempfile.TemporaryDirectory(prefix="sm8250_vabi_") as td:
        out_dir = Path(td)
        subprocess.run(
            [str(extract_erofs), "-i", str(vendor_img), "-X", "/lib/modules/5.15", "-T8", "-o", str(out_dir)],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        candidates = list(out_dir.rglob("lib/modules/5.15"))
        if not candidates:
            raise RuntimeError(f"lib/modules/5.15 not found in {vendor_img}")
        mod_dir = candidates[0]
        return {p.name: p.read_bytes() for p in sorted(mod_dir.glob("*.ko"))}


def clean_modules_alias(alias_text: str, dropped_kos: set[str]) -> str:
    dropped_modnames = {k[:-3].replace("-", "_") for k in dropped_kos} | {k[:-3] for k in dropped_kos}
    kept = []
    for line in alias_text.splitlines():
        toks = line.split()
        if len(toks) >= 3 and toks[0] == "alias" and toks[-1] in dropped_modnames:
            continue
        kept.append(line)
    return "\n".join(kept) + "\n"


def pack_and_verify_board(
    spec: dict,
    board: str,
    variant: str,
    cmdline_extra: list[str],
    out_path: Path,
    vmlinux_crcs: dict[str, int],
    vendor_kos: dict[str, bytes],
) -> dict:
    bcfg = spec["boards"][board]
    base_boot = Path(bcfg["base_boot"])
    base_sha = sha256_file(base_boot)
    if not base_sha.startswith(bcfg["base_boot_sha256_prefix"]):
        raise RuntimeError(f"Base boot SHA mismatch for {board}: {base_sha}")

    llvm_strip = Path(spec["tools"]["llvm_strip"])
    base_bytes = base_boot.read_bytes()
    parsed = parse_boot_v2(base_bytes)
    orig_cpio, _ = split_ramdisk_and_bootconfig(parsed["ramdisk"])
    orig_entries = {name: (fields, data) for name, fields, data in parse_cpio(orig_cpio)}

    # Verify stock init
    stock_init_name = bcfg["stock_init_entry"]
    if stock_init_name not in orig_entries:
        raise RuntimeError(f"{board}: missing stock init entry {stock_init_name}")
    stock_init_fields, stock_init_data = orig_entries[stock_init_name]
    stock_init_sha = sha256_bytes(stock_init_data)
    if not stock_init_sha.startswith(bcfg["stock_init_sha256_prefix"]):
        raise RuntimeError(f"{board}: stock init SHA mismatch: {stock_init_sha}")

    # Load and verify shared .ko overrides
    overrides: dict[str, bytes] = {}
    for ko_name, ocfg in spec["shared_ko_overrides"].items():
        p = Path(ocfg["path"])
        actual = sha256_file(p)
        if not actual.startswith(ocfg["sha256_prefix"]):
            raise RuntimeError(f"Override SHA mismatch for {ko_name}: {actual}")
        overrides[ko_name] = p.read_bytes()

    dropped_kos = set(spec["drop_ko"])

    # 1. Build clean stock skeleton
    new_entries: list[tuple[str, list[int], bytes]] = []
    for skel_path in bcfg["skeleton_allowlist"]:
        if skel_path not in orig_entries:
            raise RuntimeError(f"{board}: missing skeleton entry {skel_path}")
        fields, data = orig_entries[skel_path]
        new_entries.append((skel_path, list(fields), data))

    # 2. Place /init (and optional KSU LKM overlay)
    if variant == "noksu":
        new_entries.append(("init", list(stock_init_fields), stock_init_data))
    elif variant == "ksulkm":
        ksuinit_path = Path(spec["ksu_lkm"]["ksuinit"])
        ksu_ko_path = Path(spec["ksu_lkm"]["kernelsu_ko"])
        assert sha256_file(ksuinit_path).startswith(spec["ksu_lkm"]["ksuinit_sha256"])
        assert sha256_file(ksu_ko_path).startswith(spec["ksu_lkm"]["kernelsu_ko_sha256"])
        new_entries.append(make_entry("init", 0o100755, ksuinit_path.read_bytes()))
        new_entries.append(("init.real", list(stock_init_fields), stock_init_data))
        new_entries.append(make_entry("kernelsu.ko", 0o100755, ksu_ko_path.read_bytes()))
    else:
        raise ValueError(f"Unsupported variant: {variant}")

    # 3. Build lib/modules/5.15/ directories & metadata
    new_entries.append(make_entry("lib", 0o040755))
    new_entries.append(make_entry("lib/modules", 0o040755))
    new_entries.append(make_entry("lib/modules/5.15", 0o040755))

    orig_load = [
        l.strip()
        for l in orig_entries[f"{MOD_PREFIX}modules.load"][1].decode("utf-8").splitlines()
        if l.strip() and l.strip() not in dropped_kos
    ]
    for first_mod in reversed(spec["load_first"]):
        if first_mod in orig_load:
            orig_load.remove(first_mod)
        orig_load.insert(0, first_mod)

    orig_dep_lines = [
        l.strip()
        for l in orig_entries[f"{MOD_PREFIX}modules.dep"][1].decode("utf-8").splitlines()
        if l.strip()
    ]
    new_dep_lines = []
    for l in orig_dep_lines:
        mod_key, _, deps_str = l.partition(":")
        mod_key = mod_key.strip()
        if mod_key in dropped_kos:
            continue
        deps = [d for d in deps_str.strip().split() if d not in dropped_kos]
        new_dep_lines.append(f"{mod_key}: {' '.join(deps)}" if deps else f"{mod_key}:")

    new_alias_text = clean_modules_alias(
        orig_entries[f"{MOD_PREFIX}modules.alias"][1].decode("utf-8"), dropped_kos
    )
    new_options_text = "\n".join(spec["unified_modules_options"]) + "\n"
    new_softdep_bytes = orig_entries[f"{MOD_PREFIX}modules.softdep"][1]

    new_entries.append(make_entry(f"{MOD_PREFIX}modules.alias", 0o100644, new_alias_text.encode("utf-8")))
    new_entries.append(make_entry(f"{MOD_PREFIX}modules.dep", 0o100644, ("\n".join(new_dep_lines) + "\n").encode("utf-8")))
    new_entries.append(make_entry(f"{MOD_PREFIX}modules.load", 0o100644, ("\n".join(orig_load) + "\n").encode("utf-8")))
    new_entries.append(make_entry(f"{MOD_PREFIX}modules.options", 0o100644, new_options_text.encode("utf-8")))
    new_entries.append(make_entry(f"{MOD_PREFIX}modules.softdep", 0o100644, new_softdep_bytes))

    # 4. Stage and --strip-debug every .ko in modules.load
    staged_kos: dict[str, bytes] = {}
    pre_strip_bytes = 0
    post_strip_bytes = 0
    with tempfile.TemporaryDirectory(prefix="sm8250_strip_") as td:
        td_path = Path(td)
        for ko_name in sorted(set(orig_load)):
            if ko_name in overrides:
                raw_ko = overrides[ko_name]
            else:
                key = f"{MOD_PREFIX}{ko_name}"
                if key not in orig_entries:
                    raise RuntimeError(f"{board}: module {ko_name} in modules.load not found in base boot")
                raw_ko = orig_entries[key][1]
            pre_strip_bytes += len(raw_ko)
            stripped_ko = strip_ko_debug(llvm_strip, raw_ko, td_path, ko_name)
            post_strip_bytes += len(stripped_ko)
            staged_kos[ko_name] = stripped_ko
            new_entries.append(make_entry(f"{MOD_PREFIX}{ko_name}", 0o100644, stripped_ko))

    # Sort entries deterministically by path
    new_entries.sort(key=lambda x: x[0])

    new_cpio = build_cpio(new_entries)
    new_gz = subprocess.run(
        ["gzip", "-9", "-n", "-c"], input=new_cpio, check=True, stdout=subprocess.PIPE
    ).stdout
    gz_pad = b"\x00" * (-len(new_gz) % 4)
    bc_footer = build_bootconfig_footer(spec["unified_bootconfig"])
    new_ramdisk = new_gz + gz_pad + bc_footer

    cmdline_tokens = list(spec["unified_cmdline"]) + list(cmdline_extra)
    cmdline = " ".join(cmdline_tokens)

    packed = build_boot_v2(parsed, cmdline, new_ramdisk)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_bytes(packed)

    # ===== INDEPENDENT READBACK & 8-GATE VERIFICATION =====
    rb_bytes = out_path.read_bytes()
    rb = parse_boot_v2(rb_bytes)
    rb_cpio, rb_bc = split_ramdisk_and_bootconfig(rb["ramdisk"])
    rb_entries_list = parse_cpio(rb_cpio)
    rb_entries = {name: (fields, data) for name, fields, data in rb_entries_list}

    # Gate 1: size under 96 MiB
    g1 = len(rb_bytes) <= spec["boot_cap_bytes"]

    # Gate 2: zero .debug* sections in all .ko (including kernelsu.ko)
    debug_offenders = []
    boot_ko_elfs: dict[str, dict] = {}
    for name, (_f, data) in rb_entries.items():
        if name.endswith(".ko"):
            info = parse_elf64_ko(data)
            if info["debug_sections"] or not info["has_symtab"]:
                debug_offenders.append((name, info["debug_sections"], info["has_symtab"]))
            if name.startswith(MOD_PREFIX):
                boot_ko_elfs[name[len(MOD_PREFIX) :]] = info
    g2 = len(debug_offenders) == 0

    # Gate 3: zero blacklisted files + strict skeleton match
    banned = set(spec["banned_ramdisk_paths"])
    banned_hits = [
        n for n in rb_entries if n in banned or any(n.startswith(b + "/") for b in banned)
    ]
    allowed_non_mod = set(bcfg["skeleton_allowlist"]) | {"init", "lib", "lib/modules", "lib/modules/5.15"}
    if variant == "ksulkm":
        allowed_non_mod |= {"init.real", "kernelsu.ko"}
    unexpected_entries = [
        n for n in rb_entries if not n.startswith(MOD_PREFIX) and n not in allowed_non_mod
    ]
    g3 = (len(banned_hits) == 0) and (len(unexpected_entries) == 0)

    # Gate 4: zero bad CPIO modes
    bad_modes = [
        (n, oct(f[1]))
        for n, f, _ in rb_entries_list
        if f[1] == 0 or not (stat.S_ISREG(f[1]) or stat.S_ISDIR(f[1]) or stat.S_ISLNK(f[1]))
    ]
    g4 = len(bad_modes) == 0

    # Gate 5: exact module closure & oplus_kmsg_wb first
    rb_load = [l.strip() for l in rb_entries[f"{MOD_PREFIX}modules.load"][1].decode().splitlines() if l.strip()]
    rb_dep_map: dict[str, list[str]] = {}
    for l in rb_entries[f"{MOD_PREFIX}modules.dep"][1].decode().splitlines():
        if ":" in l:
            k_m, _, v_m = l.partition(":")
            rb_dep_map[k_m.strip()] = v_m.strip().split()
    closure: set[str] = set()
    stack = list(rb_load)
    while stack:
        m = stack.pop()
        if m in closure:
            continue
        closure.add(m)
        stack.extend(rb_dep_map.get(m, []))
    ko_files_in_dir = set(boot_ko_elfs.keys())
    g5 = (
        ko_files_in_dir == set(rb_load) == closure
        and all(m in rb_dep_map for m in rb_load)
        and rb_load[0] == "oplus_kmsg_wb.ko"
    )

    # Gate 6: cmdline <= 511B, no extra_cmdline, valid #BOOTCONFIG, no fx3sel.hb_ms
    bc_sz, bc_csum = struct.unpack_from("<II", rb_bc, len(rb_bc) - 20)
    bc_text = rb_bc[:bc_sz].rstrip(b"\x00").decode("ascii")
    g6 = (
        len(rb["cmdline_primary"].encode("ascii")) <= 511
        and rb["cmdline_extra"] == ""
        and "bootconfig" in rb["cmdline_primary"].split()
        and len(rb["ramdisk"]) % 4 == 0
        and rb_bc.endswith(b"#BOOTCONFIG\n")
        and (sum(rb_bc[:bc_sz]) & 0xFFFFFFFF) == bc_csum
        and "hb_ms" not in bc_text
        and "hb_ms" not in rb["cmdline_primary"]
    )

    # Gate 7: Full Boot + Vendor ABI CRC closure (zero missing, zero NEW CRC regressions vs base)
    def eval_abi(boot_map: dict[str, dict], vendor_map: dict[str, dict]) -> tuple[list[str], list[str]]:
        provs = dict(vmlinux_crcs)
        for info in list(boot_map.values()) + list(vendor_map.values()):
            provs.update(info["exports"])
        miss = []
        mism = []
        for scope, ko_map in (("boot", boot_map), ("vendor", vendor_map)):
            for mod_name, info in sorted(ko_map.items()):
                for sym, need_crc in sorted(info["versions"].items()):
                    if sym not in provs:
                        miss.append(f"{scope}/{mod_name}:{sym}")
                    elif provs[sym] != need_crc:
                        mism.append(
                            f"{scope}/{mod_name}:{sym}(need={need_crc:#x},got={provs[sym]:#x})"
                        )
        return miss, mism

    vendor_ko_elfs = {k: parse_elf64_ko(v) for k, v in vendor_kos.items()}
    base_boot_ko_elfs = {
        n[len(MOD_PREFIX) :]: parse_elf64_ko(d)
        for n, (_f, d) in orig_entries.items()
        if n.startswith(MOD_PREFIX) and n.endswith(".ko") and "/" not in n[len(MOD_PREFIX) :]
    }
    _base_missing, base_mismatches = eval_abi(base_boot_ko_elfs, vendor_ko_elfs)
    missing_syms, crc_mismatches = eval_abi(boot_ko_elfs, vendor_ko_elfs)

    pinned_mismatches = set(spec.get("known_baseline_crc_mismatches", []))
    new_crc_regressions = sorted(set(crc_mismatches) - (set(base_mismatches) & pinned_mismatches))
    unexpected_crc_mismatches = sorted(set(crc_mismatches) - pinned_mismatches)
    g7 = (
        len(missing_syms) == 0
        and len(new_crc_regressions) == 0
        and len(unexpected_crc_mismatches) == 0
    )

    # Also ensure kernel and DTB byte-identical to base
    kernel_unchanged = rb["kernel"] == parsed["kernel"]
    dtb_unchanged = rb["dtb"] == parsed["dtb"]

    gates = {
        "G1_size_under_96mib": g1,
        "G2_zero_debug_sections": g2,
        "G3_zero_blacklisted_and_clean_skeleton": g3,
        "G4_zero_bad_modes": g4,
        "G5_module_closure_and_kmsg_first": g5,
        "G6_cmdline_and_bootconfig_valid": g6,
        "G7_full_boot_vendor_abi_zero_regression": g7,
        "kernel_and_dtb_unchanged": kernel_unchanged and dtb_unchanged,
    }
    if not all(gates.values()):
        raise RuntimeError(
            f"GATE FAIL on {board}/{variant}: {json.dumps(gates, indent=2)}\n"
            f"  debug_offenders={debug_offenders[:5]}\n"
            f"  banned_hits={banned_hits} unexpected={unexpected_entries}\n"
            f"  bad_modes={bad_modes}\n"
            f"  missing_syms={missing_syms[:10]}\n"
            f"  new_crc_regressions={new_crc_regressions[:10]}\n"
            f"  unexpected_crc_mismatches={unexpected_crc_mismatches[:10]}"
        )

    return {
        "board": board,
        "variant": variant,
        "cmdline_extra": cmdline_extra,
        "out_path": str(out_path),
        "out_sha256": sha256_bytes(rb_bytes),
        "orig_size": len(base_bytes),
        "out_size": len(rb_bytes),
        "saved_bytes": len(base_bytes) - len(rb_bytes),
        "headroom_bytes": spec["boot_cap_bytes"] - len(rb_bytes),
        "orig_ramdisk_size": len(parsed["ramdisk"]),
        "out_ramdisk_size": len(rb["ramdisk"]),
        "pre_strip_ko_bytes": pre_strip_bytes,
        "post_strip_ko_bytes": post_strip_bytes,
        "boot_ko_count": len(boot_ko_elfs),
        "vendor_ko_count": len(vendor_ko_elfs),
        "abi_missing": len(missing_syms),
        "abi_known_baseline_crc_mismatches": len(crc_mismatches),
        "abi_new_crc_regressions": len(new_crc_regressions),
        "total_entries": len(rb_entries),
        "cmdline": rb["cmdline_primary"],
        "cmdline_len": len(rb["cmdline_primary"]),
        "bootconfig_bytes": len(rb_bc),
        "gates": gates,
        "ko_shas": {k: sha256_bytes(v) for k, v in staged_kos.items()},
    }


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument(
        "--spec",
        type=Path,
        default=Path(__file__).with_name("sm8250_boot_spec.json"),
    )
    ap.add_argument(
        "--out-dir",
        type=Path,
        default=Path("/home/bruce/kernel_build/out/sm8250-boot-unified-20261214"),
    )
    ap.add_argument(
        "--variants",
        nargs="+",
        default=["noksu", "ksulkm", "ksulkm-mhir7"],
        choices=["noksu", "ksulkm", "ksulkm-mhir7"],
    )
    ap.add_argument("--boards", nargs="+", default=["fx3", "kebab"])
    args = ap.parse_args()

    spec = json.loads(args.spec.read_text(encoding="utf-8"))
    vmlinux_crcs = load_vmlinux_symvers(Path(spec["tools"]["vmlinux_symvers"]))
    extract_erofs = Path(spec["tools"]["extract_erofs"])

    vendor_cache: dict[str, dict[str, bytes]] = {}
    for b in args.boards:
        vendor_cache[b] = extract_vendor_515_kos(extract_erofs, Path(spec["boards"][b]["paired_vendor"]))

    results: dict[str, dict] = {}
    for b in args.boards:
        for v in args.variants:
            if v == "ksulkm-mhir7":
                base_v = "ksulkm"
                extra = ["module_blacklist=mhi_pci_generic"]
            else:
                base_v = v
                extra = []
            out_img = args.out_dir / f"boot-{b}-5.15-unified-{v}-20261214.img"
            res = pack_and_verify_board(
                spec=spec,
                board=b,
                variant=base_v,
                cmdline_extra=extra,
                out_path=out_img,
                vmlinux_crcs=vmlinux_crcs,
                vendor_kos=vendor_cache[b],
            )
            results[f"{b}:{v}"] = res
            print(
                f"[PASS] {b:5s} {v:12s} | "
                f"{res['orig_size']/1048576:5.2f} -> {res['out_size']/1048576:5.2f} MiB "
                f"(-{res['saved_bytes']/1048576:5.2f} MiB, headroom {res['headroom_bytes']/1048576:5.2f} MiB) | "
                f"boot_ko={res['boot_ko_count']} vendor_ko={res['vendor_ko_count']} | "
                f"sha256={res['out_sha256'][:16]}"
            )

    # Gate 8: Cross-device 100% shared .ko parity
    parity_report = {}
    if "fx3" in args.boards and "kebab" in args.boards:
        v0 = args.variants[0]
        fx3_shas = results[f"fx3:{v0}"]["ko_shas"]
        keb_shas = results[f"kebab:{v0}"]["ko_shas"]
        common = sorted(set(fx3_shas) & set(keb_shas))
        diffs = [k for k in common if fx3_shas[k] != keb_shas[k]]
        only_fx3 = sorted(set(fx3_shas) - set(keb_shas))
        only_keb = sorted(set(keb_shas) - set(fx3_shas))
        parity_report = {
            "G8_cross_device_common_ko_100pct_identical": len(diffs) == 0,
            "common_ko_count": len(common),
            "common_ko_diffs": diffs,
            "only_fx3": only_fx3,
            "only_kebab": only_keb,
        }
        if diffs:
            raise RuntimeError(f"G8 FAIL: common .ko differ between fx3 and kebab: {diffs}")
        print(
            f"[PASS] G8 cross-device parity: {len(common)}/{len(common)} common .ko 100% byte-identical "
            f"(only_fx3={only_fx3}, only_kebab={only_keb})"
        )

    # Write manifest without bulky per-ko hash map duplicated per variant
    summary = {
        "spec": str(args.spec),
        "cross_device_parity": parity_report,
        "images": {
            k: {fk: fv for fk, fv in v.items() if fk != "ko_shas"}
            for k, v in results.items()
        },
        "shared_ko_sha256": results[f"{args.boards[0]}:{args.variants[0]}"]["ko_shas"],
    }
    manifest_path = args.out_dir / "unified-boot-manifest.json"
    manifest_path.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")

    # Write SHA256SUMS
    sha_lines = [
        f"{v['out_sha256']}  {Path(v['out_path']).name}"
        for _, v in sorted(results.items())
    ]
    (args.out_dir / "SHA256SUMS").write_text("\n".join(sha_lines) + "\n", encoding="utf-8")
    print(f"Manifest written: {manifest_path}")


if __name__ == "__main__":
    main()
