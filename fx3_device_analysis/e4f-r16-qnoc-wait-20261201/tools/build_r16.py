#!/usr/bin/env python3
"""Replace only init in the R15 newc archive and pack an R16 boot image."""
import gzip
import hashlib
import json
import struct
import sys
from pathlib import Path

HEADER_LEN = 110
TRAILER = "TRAILER!!!"
PAGE = 4096


def align4(n):
    return (n + 3) & ~3


def parse_newc(blob):
    out = []
    off = 0
    while True:
        if off + HEADER_LEN > len(blob):
            raise ValueError(f"truncated newc header at {off}")
        hdr = blob[off:off + HEADER_LEN]
        if hdr[:6] != b"070701":
            raise ValueError(f"unsupported cpio magic at {off}: {hdr[:6]!r}")
        fields = [int(hdr[6 + i * 8:14 + i * 8], 16) for i in range(13)]
        namesize, filesize = fields[11], fields[6]
        name_start = off + HEADER_LEN
        name_end = name_start + namesize
        data_start = align4(name_end)
        data_end = data_start + filesize
        end = align4(data_end)
        if namesize < 1 or data_end > len(blob) or end > len(blob):
            raise ValueError(f"invalid newc record at {off}")
        name_raw = blob[name_start:name_end]
        if name_raw[-1:] != b"\0":
            raise ValueError(f"unterminated filename at {off}")
        name = name_raw[:-1].decode("utf-8", "surrogateescape")
        out.append({"name": name, "fields": fields, "data": blob[data_start:data_end],
                    "start": off, "data_start": data_start, "end": end,
                    "raw": blob[off:end]})
        off = end
        if name == TRAILER:
            if any(blob[off:]):
                raise ValueError("nonzero trailing data after trailer")
            return out, blob[off:]


def replace_init(raw_cpio, wrapper):
    entries, trailer_tail = parse_newc(raw_cpio)
    matches = [e for e in entries if e["name"] == "init"]
    if len(matches) != 1:
        raise ValueError(f"expected exactly one init, found {len(matches)}")
    target = matches[0]
    rec = bytearray(target["raw"])
    # Change only filesize in the original init record header and its payload.
    rec[54:62] = f"{len(wrapper):08x}".encode("ascii")
    data_off = target["data_start"] - target["start"]
    replacement = bytes(rec[:data_off]) + wrapper
    replacement += b"\0" * ((-len(replacement)) & 3)
    output = bytearray()
    before_after = []
    for entry in entries:
        if entry is target:
            output.extend(replacement)
        else:
            output.extend(entry["raw"])
            before_after.append((entry["name"], entry["raw"]))
    output.extend(trailer_tail)
    return bytes(output), before_after


def os_version(a=12, b=0, c=0, y=2026, m=7):
    return (a << 25) | (b << 18) | (c << 11) | ((y - 2000) << 4) | m


def pack_boot(kernel, ramdisk, dtb, cmdline):
    page = PAGE
    osv = os_version()
    hdr = bytearray(1660)
    hdr[0:8] = b"ANDROID!"
    struct.pack_into("<IIII", hdr, 8, len(kernel), 0x8000, len(ramdisk), 0x01000000)
    struct.pack_into("<IIII", hdr, 24, 0, 0, 0x100, page)
    struct.pack_into("<I", hdr, 40, 2)
    struct.pack_into("<I", hdr, 44, osv)
    cb = cmdline.encode("ascii")
    if b"\0" in cb or len(cb) > 1535:
        raise ValueError("cmdline contains NUL or exceeds boot header v2 limit")
    hdr[64:64 + min(512, len(cb))] = cb[:512]
    hdr[608:608 + max(0, len(cb) - 512)] = cb[512:]
    struct.pack_into("<I", hdr, 1632, 0)
    struct.pack_into("<Q", hdr, 1636, 0)
    struct.pack_into("<I", hdr, 1644, 1660)
    struct.pack_into("<I", hdr, 1648, len(dtb))
    struct.pack_into("<Q", hdr, 1652, 0x1f00000)

    def pad(data):
        return data + b"\0" * ((-len(data)) % page)
    return pad(bytes(hdr)) + pad(kernel) + pad(ramdisk) + pad(dtb)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def main():
    if len(sys.argv) != 9:
        raise SystemExit("usage: build_r16.py R15.cpio.gz wrapper kernel dtb cmdline output.cpio output.gz output.img")
    r15_gz, wrapper_p, kernel_p, dtb_p, cmdline_p, cpio_p, gzip_p, image_p = map(Path, sys.argv[1:])
    input_cpio = gzip.decompress(r15_gz.read_bytes())
    wrapper = wrapper_p.read_bytes()
    cpio, old_records = replace_init(input_cpio, wrapper)
    gzip_data = gzip.compress(cpio, compresslevel=9, mtime=0)
    kernel, dtb = kernel_p.read_bytes(), dtb_p.read_bytes()
    cmdline = cmdline_p.read_text().strip()
    image = pack_boot(kernel, gzip_data, dtb, cmdline)
    cpio_p.write_bytes(cpio)
    gzip_p.write_bytes(gzip_data)
    image_p.write_bytes(image)

    entries, _ = parse_newc(cpio)
    by_name = {e["name"]: e for e in entries}
    old_entries, _ = parse_newc(input_cpio)
    old_by_name = {e["name"]: e for e in old_entries}
    unchanged = all(by_name[name]["raw"] == rec for name, rec in old_records)
    manifest = {
        "input_r15_cpio_gz_sha256": sha(r15_gz.read_bytes()),
        "input_r15_cpio_sha256": sha(input_cpio),
        "wrapper_sha256": sha(wrapper),
        "r15_init_sha256": sha(old_by_name["init"]["data"]),
        "init_stock_sha256": sha(by_name["init.stock"]["data"]),
        "output_cpio_sha256": sha(cpio),
        "output_gzip_sha256": sha(gzip_data),
        "output_image_sha256": sha(image),
        "output_image_size": len(image),
        "kernel_sha256": sha(kernel),
        "dtb_sha256": sha(dtb),
        "cmdline_sha256": sha(cmdline.encode("ascii")),
        "entry_count_including_trailer": len(entries),
        "all_non_init_cpio_records_byte_identical": unchanged,
        "only_init_payload_replaced": unchanged and by_name["init"]["data"] == wrapper,
    }
    if not unchanged or not manifest["only_init_payload_replaced"]:
        raise AssertionError("CPIO audit failed: non-init record changed")
    Path(str(image_p) + ".manifest.json").write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n")
    print(json.dumps(manifest, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
