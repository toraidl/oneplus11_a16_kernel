#!/usr/bin/env python3
"""Repack an Android Boot Image v2 with a no-KSU kernel + optional KernelSU LKM,
strictly preserving the original #BOOTCONFIG trailer and DTB.
"""
import argparse
import gzip
import hashlib
import io
import os
import struct
import subprocess
import tempfile
import zlib
from pathlib import Path


def sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def align_up(n: int, page: int) -> int:
    return ((n + page - 1) // page) * page


def parse_boot_v2(data: bytes):
    assert data[:8] == b"ANDROID!", "Not an Android boot image"
    (
        kernel_size,
        kernel_addr,
        ramdisk_size,
        ramdisk_addr,
        second_size,
        second_addr,
        tags_addr,
        page_size,
        header_version,
        os_version,
    ) = struct.unpack_from("<10I", data, 8)
    assert header_version == 2, f"Expected boot header v2, got v{header_version}"
    recovery_dtbo_size, recovery_dtbo_offset = struct.unpack_from("<IQ", data, 1632)
    header_size = struct.unpack_from("<I", data, 1644)[0]
    dtb_size, dtb_addr = struct.unpack_from("<IQ", data, 1648)

    off = page_size
    kernel = data[off : off + kernel_size]
    off += align_up(kernel_size, page_size)
    ramdisk = data[off : off + ramdisk_size]
    off += align_up(ramdisk_size, page_size)
    second = data[off : off + second_size]
    off += align_up(second_size, page_size)
    recovery_dtbo = data[off : off + recovery_dtbo_size]
    off += align_up(recovery_dtbo_size, page_size)
    dtb = data[off : off + dtb_size]

    return {
        "header": bytearray(data[:page_size]),
        "page_size": page_size,
        "kernel": kernel,
        "ramdisk": ramdisk,
        "second": second,
        "recovery_dtbo": recovery_dtbo,
        "dtb": dtb,
        "header_size": header_size,
    }


def split_ramdisk_and_bootconfig(ramdisk: bytes):
    """Decompress the leading gzip stream and return (cpio_bytes, bootconfig_trailer)."""
    assert ramdisk[:2] == b"\x1f\x8b", "Ramdisk does not start with gzip magic"
    d = zlib.decompressobj(16 + zlib.MAX_WBITS)
    cpio_bytes = d.decompress(ramdisk) + d.flush()
    trailer = d.unused_data
    # Strip leading 0-padding between gzip end and bootconfig text if any,
    # keeping exact bootconfig payload + 12-byte magic trailer.
    assert trailer.endswith(b"#BOOTCONFIG\n"), (
        f"Expected #BOOTCONFIG trailer, got {trailer[-32:]!r}"
    )
    # Bootconfig starts after any 4-byte alignment NULs following gzip stream.
    # Actually, let's parse the exact bootconfig size from the last 12 bytes:
    # <u32 size><u32 checksum><12B "#BOOTCONFIG\n"> -> last 20 bytes!
    bc_size, bc_csum = struct.unpack_from("<II", trailer, len(trailer) - 20)
    bc_total = bc_size + 20
    bc_blob = trailer[-bc_total:]
    assert len(bc_blob) == bc_total
    assert (sum(bc_blob[:bc_size]) & 0xFFFFFFFF) == bc_csum, "BOOTCONFIG checksum mismatch"
    return cpio_bytes, bc_blob


def inject_lkm_into_cpio(cpio_bytes: bytes, ksuinit: bytes, ko_bytes: bytes) -> bytes:
    """Use cpio (newc) in a temp dir or pure-Python newc rewrite to move init->init.real
    and add init=ksuinit + kernelsu.ko=ko_bytes without needing root for device nodes.
    """
    # Pure-Python SVR4 newc cpio parser/serializer preserves all modes, uids, symlinks,
    # and device nodes verbatim without needing root!
    entries = []
    pos = 0
    n = len(cpio_bytes)
    while pos < n:
        if cpio_bytes[pos : pos + 6] != b"070701":
            raise ValueError(f"Bad cpio magic at {pos}: {cpio_bytes[pos:pos+6]!r}")
        hdr = cpio_bytes[pos : pos + 110].decode("ascii")
        fields = [int(hdr[6 + i * 8 : 14 + i * 8], 16) for i in range(13)]
        (
            ino,
            mode,
            uid,
            gid,
            nlink,
            mtime,
            filesize,
            devmajor,
            devminor,
            rdevmajor,
            rdevminor,
            namesize,
            check,
        ) = fields
        name_start = pos + 110
        name_raw = cpio_bytes[name_start : name_start + namesize]
        name = name_raw.rstrip(b"\x00").decode("utf-8", errors="surrogateescape")
        data_start = align_up(name_start + namesize, 4)
        data = cpio_bytes[data_start : data_start + filesize]
        pos = align_up(data_start + filesize, 4)
        if name == "TRAILER!!!":
            break
        entries.append((fields, name, data))

    existing_names = {name for _, name, _ in entries}
    assert "init" in existing_names, "init not found in ramdisk cpio"
    assert "kernelsu.ko" not in existing_names, "ramdisk already contains kernelsu.ko"
    assert "init.real" not in existing_names, "ramdisk already contains init.real"

    max_ino = max(f[0] for f, _, _ in entries)
    new_entries = []
    for fields, name, data in entries:
        if name == "init":
            new_entries.append((fields, "init.real", data))
        else:
            new_entries.append((fields, name, data))

    def make_reg_entry(ino_val: int, name: str, payload: bytes):
        fields = [
            ino_val,
            0o100755,  # regular file 0755
            0,
            0,
            1,
            0,
            len(payload),
            0,
            0,
            0,
            0,
            len(name.encode("utf-8")) + 1,
            0,
        ]
        return (fields, name, payload)

    new_entries.append(make_reg_entry(max_ino + 1, "init", ksuinit))
    new_entries.append(make_reg_entry(max_ino + 2, "kernelsu.ko", ko_bytes))

    out = bytearray()

    def write_entry(fields, name: str, payload: bytes):
        name_b = name.encode("utf-8", errors="surrogateescape") + b"\x00"
        f = list(fields)
        f[6] = len(payload)
        f[11] = len(name_b)
        hdr_s = "070701" + "".join(f"{v:08X}" for v in f)
        out.extend(hdr_s.encode("ascii"))
        out.extend(name_b)
        while len(out) % 4:
            out.append(0)
        out.extend(payload)
        while len(out) % 4:
            out.append(0)

    for fields, name, data in new_entries:
        write_entry(fields, name, data)

    write_entry([0, 0, 0, 0, 1, 0, 0, 0, 0, 0, 0, 11, 0], "TRAILER!!!", b"")
    while len(out) % 512:
        out.append(0)
    return bytes(out)


def build_boot_v2(parsed, kernel_bytes: bytes, ramdisk_bytes: bytes) -> bytes:
    page = parsed["page_size"]
    hdr = bytearray(parsed["header"])
    struct.pack_into("<I", hdr, 8, len(kernel_bytes))
    struct.pack_into("<I", hdr, 16, len(ramdisk_bytes))
    # Update id (SHA-1) at offset 576 (32 bytes, zero-padded) per mkbootimg
    h = hashlib.sha1()
    for blob in (
        kernel_bytes,
        ramdisk_bytes,
        parsed["second"],
        parsed["recovery_dtbo"],
        parsed["dtb"],
    ):
        h.update(blob)
        h.update(struct.pack("<I", len(blob)))
    digest = h.digest().ljust(32, b"\x00")
    hdr[576:608] = digest

    out = bytearray()
    out.extend(hdr)
    for blob in (
        kernel_bytes,
        ramdisk_bytes,
        parsed["second"],
        parsed["recovery_dtbo"],
        parsed["dtb"],
    ):
        if len(blob) == 0:
            continue
        out.extend(blob)
        pad = align_up(len(blob), page) - len(blob)
        if pad:
            out.extend(b"\x00" * pad)
    return bytes(out)


def gzip_bytes(data: bytes) -> bytes:
    buf = io.BytesIO()
    with gzip.GzipFile(filename="", mode="wb", fileobj=buf, compresslevel=6, mtime=0) as gz:
        gz.write(data)
    return buf.getvalue()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base-boot", required=True)
    ap.add_argument("--kernel", required=True)
    ap.add_argument("--out-noksu", required=True)
    ap.add_argument("--out-lkm", required=True)
    ap.add_argument("--ksuinit", required=True)
    ap.add_argument("--ko", required=True)
    args = ap.parse_args()

    base_data = Path(args.base_boot).read_bytes()
    kernel_data = Path(args.kernel).read_bytes()
    ksuinit_data = Path(args.ksuinit).read_bytes()
    ko_data = Path(args.ko).read_bytes()

    parsed = parse_boot_v2(base_data)
    cpio_orig, bc_blob = split_ramdisk_and_bootconfig(parsed["ramdisk"])
    print(f"Base boot: {args.base_boot} ({len(base_data)} B)")
    print(f"  orig kernel={len(parsed['kernel'])} B, new kernel={len(kernel_data)} B (sha256={sha256_bytes(kernel_data)[:16]}...)")
    print(f"  orig ramdisk={len(parsed['ramdisk'])} B, cpio={len(cpio_orig)} B, #BOOTCONFIG={len(bc_blob)} B, dtb={len(parsed['dtb'])} B")

    # 1. Pure no-KSU boot image (exact original ramdisk + #BOOTCONFIG, new kernel)
    noksu_img = build_boot_v2(parsed, kernel_data, parsed["ramdisk"])
    Path(args.out_noksu).write_bytes(noksu_img)

    # 2. LKM KSU boot image
    cpio_lkm = inject_lkm_into_cpio(cpio_orig, ksuinit_data, ko_data)
    gz_lkm = gzip_bytes(cpio_lkm)
    pad4 = (4 - (len(gz_lkm) % 4)) % 4
    ramdisk_lkm = gz_lkm + (b"\x00" * pad4) + bc_blob
    lkm_img = build_boot_v2(parsed, kernel_data, ramdisk_lkm)
    Path(args.out_lkm).write_bytes(lkm_img)

    # Readback verify BOTH images
    for label, path, expect_lkm in (
        ("noksu", args.out_noksu, False),
        ("lkm", args.out_lkm, True),
    ):
        rb = Path(path).read_bytes()
        p = parse_boot_v2(rb)
        assert p["kernel"] == kernel_data, f"{label}: kernel mismatch"
        assert p["dtb"] == parsed["dtb"], f"{label}: dtb mismatch"
        cp, bc = split_ramdisk_and_bootconfig(p["ramdisk"])
        assert bc == bc_blob, f"{label}: #BOOTCONFIG mismatch"
        has_ko = b"kernelsu.ko\x00" in cp
        has_real = b"init.real\x00" in cp
        assert has_ko == expect_lkm and has_real == expect_lkm, (
            f"{label}: cpio check failed (has_ko={has_ko}, has_real={has_real})"
        )
        print(
            f"[VERIFIED {label}] {path} ({len(rb)} B) sha256={sha256_bytes(rb)} "
            f"ramdisk={len(p['ramdisk'])} B #BOOTCONFIG={len(bc)} B"
        )


if __name__ == "__main__":
    main()
