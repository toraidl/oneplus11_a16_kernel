#!/usr/bin/env python3
"""Offline replica of the 5.15 f_fs ep0 parser (msm-kernel f_fs.c).

Mirrors __ffs_data_got_descs (2496-2626), ffs_do_descs (2211-2248),
ffs_do_single_desc (2070-2209), __ffs_data_do_entity (2250-2298) and
__ffs_data_got_strings (2628-2753) closely enough to show which check
returns -EINVAL for the Phase2 ADB R1 blob and that the fixed blob passes.
No device access.
"""
import re
import struct
import sys
from pathlib import Path

EINVAL = -22
ROOT = Path("/home/bruce/kernel_build/fx3_device_analysis")
GLUE = ROOT / "phase2-adb-20261130/builder/adb_ffs.c"
BLOBS_419 = ROOT / "exp-boot1/ffs_blobs.h"


def u32(b, o):
    return struct.unpack_from("<I", b, o)[0]


def c_array(src, name):
    m = re.search(r"\b%s\[\]\s*=\s*\{(.*?)\};" % name, src, re.S)
    body = re.sub(r"/\*.*?\*/", "", m.group(1), flags=re.S)
    out = []
    for tok in [t.strip() for t in body.split(",") if t.strip()]:
        if tok.startswith("'"):
            out.append(ord(tok[1]))
        else:
            out.append(int(tok, 0))
    return bytes(out)


class Ffs:
    def __init__(self):
        self.eps_count = 0
        self.interfaces_count = 0
        self.strings_count = 0
        self.eps_addrmap = [0] * 32


def do_single_desc(data, off, ln, ffs, helper, log):
    if ln < 2:
        log.append(f"off={off} len<2 -> f_fs.c:2081-2083")
        return EINVAL
    length, dtype = data[off], data[off + 1]
    if ln < length:
        log.append(f"off={off} bLength={length} > remaining {ln} -> f_fs.c:2088-2090")
        return EINVAL
    if dtype in (1, 2, 3, 6):
        log.append(f"off={off} reserved type {dtype} -> f_fs.c:2112-2119")
        return EINVAL
    if dtype == 4:
        if length != 9:
            log.append(f"off={off} iface bLength={length} -> inv_length f_fs.c:2124-2125/2196-2199")
            return EINVAL
        num, iif = data[off + 2], data[off + 8]
        if num >= helper["ifc"]:
            helper["ifc"] = num + 1
        if iif and iif > ffs.strings_count:
            ffs.strings_count = iif
        log.append(f"off={off} INTERFACE num={num} alt={data[off+3]} neps={data[off+4]} "
                   f"class={data[off+5]:02x}/{data[off+6]:02x}/{data[off+7]:02x} iInterface={iif}")
        return length
    if dtype == 5:
        if length not in (7, 9):
            log.append(f"off={off} ep bLength={length} -> inv_length f_fs.c:2137-2139")
            return EINVAL
        addr = data[off + 2]
        if not (addr & 0x0f):
            log.append(f"off={off} ep addr 0x{addr:02x} number 0 -> f_fs.c:2098-2101")
            return EINVAL
        helper["eps"] += 1
        if helper["eps"] >= 15:
            return EINVAL
        if not ffs.eps_count and not ffs.interfaces_count:
            ffs.eps_addrmap[helper["eps"]] = addr
        elif ffs.eps_addrmap[helper["eps"]] != addr:
            log.append(f"off={off} ep order mismatch -> f_fs.c:2291-2293")
            return EINVAL
        mps = struct.unpack_from("<H", data, off + 4)[0]
        log.append(f"off={off} ENDPOINT addr=0x{addr:02x} attr={data[off+3]} "
                   f"wMaxPacketSize={mps} bInterval={data[off+6]}")
        return length
    log.append(f"off={off} bLength={length} bDescriptorType=0x{dtype:02x} "
               f"-> default 'unknown descriptor' f_fs.c:2191-2194")
    return EINVAL


def do_descs(count, data, off, ln, ffs, helper, log):
    start_len = ln
    num = 0
    while True:
        if num == count:
            return start_len - ln
        r = do_single_desc(data, off, ln, ffs, helper, log)
        if r < 0:
            return r
        off += r
        ln -= r
        num += 1


def got_descs(data):
    log = []
    ffs = Ffs()
    ln = len(data)
    if u32(data, 4) != ln:
        return EINVAL, ["length mismatch -> f_fs.c:2506-2507"], ffs
    magic = u32(data, 0)
    if magic != 3:
        return EINVAL, [f"magic {magic} not V2"], ffs
    flags = u32(data, 8)
    off, ln = 12, ln - 12
    counts = []
    for i in range(3):
        if not flags & (1 << i):
            counts.append(0)
        else:
            counts.append(u32(data, off))
            off += 4
            ln -= 4
    log.append(f"header magic=3 length={len(data)} flags=0x{flags:x} "
               f"fs_count={counts[0]} hs_count={counts[1]} ss_count={counts[2]} raw_descs@{off}")
    raw = off
    for i, name in enumerate(("FS", "HS", "SS")):
        if not counts[i]:
            continue
        helper = {"ifc": 0, "eps": 0}
        log.append(f"-- {name} set ({counts[i]} descriptors) @ off={off}")
        r = do_descs(counts[i], data, off, ln, ffs, helper, log)
        if r < 0:
            log.append(f"ffs_do_descs -> {r} (f_fs.c:2239-2241) -> __ffs_data_got_descs "
                       f"goto error (f_fs.c:2581-2582) -> ffs_ep0_write ret (f_fs.c:368-370)")
            return r, log, ffs
        if not ffs.eps_count and not ffs.interfaces_count:
            ffs.eps_count, ffs.interfaces_count = helper["eps"], helper["ifc"]
        elif (ffs.eps_count, ffs.interfaces_count) != (helper["eps"], helper["ifc"]):
            log.append("eps/interfaces mismatch across speeds -> f_fs.c:2587-2594")
            return EINVAL, log, ffs
        off += r
        ln -= r
    if raw == off or ln:
        log.append(f"trailing {ln} bytes -> f_fs.c:2608-2610")
        return EINVAL, log, ffs
    log.append(f"OK eps_count={ffs.eps_count} interfaces_count={ffs.interfaces_count} "
               f"strings_count={ffs.strings_count} raw_descs_length={off-raw}")
    return 0, log, ffs


def got_strings(data, ffs):
    ln = len(data)
    if ln < 16 or u32(data, 0) != 2 or u32(data, 4) != ln:
        return EINVAL, "header"
    sc, lc = u32(data, 8), u32(data, 12)
    if (not sc) != (not lc) or sc < ffs.strings_count:
        return EINVAL, "counts"
    off, ln = 16, ln - 16
    out = []
    for _ in range(lc):
        if ln < 3:
            return EINVAL, "lang short"
        lang = struct.unpack_from("<H", data, off)[0]
        off += 2
        ln -= 2
        for _ in range(sc):
            end = data.find(b"\0", off, off + ln)
            if end < 0:
                return EINVAL, "no NUL"
            out.append((hex(lang), data[off:end].decode()))
            ln -= end - off + 1
            off = end + 1
    if ln:
        return EINVAL, "garbage"
    return 0, out


def fixed_descs():
    fs = bytes([9, 4, 0, 0, 2, 0xff, 0x42, 0x01, 1,
                7, 5, 0x81, 2, 64, 0, 0,
                7, 5, 0x02, 2, 64, 0, 0])
    hs = bytes([9, 4, 0, 0, 2, 0xff, 0x42, 0x01, 1,
                7, 5, 0x81, 2, 0, 2, 0,
                7, 5, 0x02, 2, 0, 2, 0])
    body = fs + hs
    hdr = struct.pack("<5I", 3, 20 + len(body), 3, 3, 3)
    return hdr + body


def hexs(b):
    return " ".join(f"{x:02x}" for x in b)


def main():
    src = GLUE.read_text()
    r1 = c_array(src, "adb_descs")
    strs = c_array(src, "adb_strs")
    blobs = BLOBS_419.read_text()
    d419 = c_array(blobs, "descs")
    fixed = fixed_descs()
    rc = 0
    for name, blob in (("R1 (device-run, failed)", r1), ("FIXED", fixed)):
        print(f"=== {name}: {len(blob)} B")
        print(hexs(blob))
        ret, log, ffs = got_descs(blob)
        for line in log:
            print("  " + line)
        print(f"  __ffs_data_got_descs -> {ret}")
        if ret == 0:
            sret, sout = got_strings(strs, ffs)
            print(f"  strings {len(strs)} B: {hexs(strs)}")
            print(f"  __ffs_data_got_strings -> {sret} {sout}")
        if name == "FIXED" and ret != 0:
            rc = 1
        if name.startswith("R1") and ret != EINVAL:
            rc = 1
    print(f"FIXED == exp-boot1/ffs_blobs.h descs (4.19 field-proven): {fixed == d419}")
    print(f"R1 differs from 4.19 blob at byte offsets: "
          f"{[i for i in range(66) if r1[i] != d419[i]][:8]}...")
    return rc


if __name__ == "__main__":
    sys.exit(main())
