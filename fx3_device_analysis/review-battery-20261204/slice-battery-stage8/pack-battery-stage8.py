#!/usr/bin/env python3
"""Pack the BakaSU/KSU kernel with the byte-identical Stage 6 ramdisk."""
import argparse
import gzip
import hashlib
import struct
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
BASE_IMAGE = HERE.parent / "slice-battery-stage6/boot.img"
BASE_SHA = "4ca8cc64082d37b366cacbbcc98291de276d29a27ccd534e29484d1bf0156748"
KERNEL_IMAGE = Path("/home/bruce/kernel_build/fx3_device_analysis/review-ksu-20261204/Image-ksu-nopreinit")
KERNEL_SHA = "a875ad481869c8b6edf8bdcfed5ba7c30d9446f8413621d8892273f01a13dc98"
IMAGE = HERE / "boot.img"
WORK = HERE / "work"
PAGE = 4096
HEADER_SIZE_V2 = 1660
OLD_KERNEL_SHA = "94c4cc162a5891b9a116fdfd3e1af230874e5a6faccf829ff9a9ba0c6143ef53"
DTB_SHA = "8f5378f8da963857d58a7c5ddf65acfb29fcc399015355915b617d354b45dfae"
FOOTER_SHA = "87929f6a915f38953e0bccf23099acbce703c95e6d8981e7c6d7d7d2fa02a22c"
RELEASE = b"5.15.197-o-g5f6c469e916c-dirty"
MODULE_COUNT = 125


def sha(data):
    return hashlib.sha256(data).hexdigest()


def require(condition, message):
    if not condition:
        raise ValueError(message)
    print(f"ok: {message}")


def align4(n):
    return (n + 3) & ~3


def entries(raw):
    """Yield (name, fields, data, raw_record) from a newc CPIO archive."""
    pos = 0
    while True:
        if raw[pos:pos + 6] != b"070701":
            raise ValueError(f"expected newc at {pos}")
        fields = [int(raw[i:i + 8], 16) for i in range(pos + 6, pos + 110, 8)]
        name_stop = pos + 110 + fields[11]
        name = raw[pos + 110:name_stop - 1]
        if raw[name_stop - 1] != 0 or not name:
            raise ValueError("bad name")
        content = align4(name_stop)
        end = align4(content + fields[6])
        if end > len(raw):
            raise ValueError("truncated entry")
        yield name, fields, raw[content:content + fields[6]], raw[pos:end]
        pos = end
        if name == b"TRAILER!!!":
            if any(raw[pos:]):
                raise ValueError("unexpected trailing data")
            return


def record(fields, name, data):
    """Serialize one newc CPIO record; retained from the stage6 edit helpers."""
    fields = fields.copy()
    name += b"\0"
    fields[6], fields[11] = len(data), len(name)
    prefix = b"070701" + b"".join(f"{v:08x}".encode() for v in fields) + name
    prefix += b"\0" * (align4(len(prefix)) - len(prefix))
    return prefix + data + b"\0" * (align4(len(data)) - len(data))


def split_footer(ramdisk):
    """Split the bootconfig footer before gunzip, preserving all bytes."""
    magic = b"#BOOTCONFIG\n"
    if not ramdisk.endswith(magic):
        return ramdisk, b""
    footer = len(ramdisk) - len(magic) - 8
    size, checksum = struct.unpack_from("<II", ramdisk, footer)
    if not 0 < size <= footer:
        raise ValueError("invalid bootconfig extent")
    config = ramdisk[footer - size:footer]
    if sum(config) != checksum:
        raise ValueError("bootconfig checksum mismatch")
    return ramdisk[:footer - size], ramdisk[footer - size:]


def u32(data, offset):
    return struct.unpack_from("<I", data, offset)[0]


def page_aligned(size):
    return (size + PAGE - 1) // PAGE * PAGE


def image_parts(path, expected=None):
    raw = path.read_bytes()
    if expected is not None and sha(raw) != expected:
        raise ValueError(f"{path.name} SHA mismatch: got {sha(raw)}, expected {expected}")
    if len(raw) < PAGE or raw[:8] != b"ANDROID!":
        raise ValueError(f"{path.name} is not an Android boot image")
    if u32(raw, 36) != PAGE:
        raise ValueError(f"unsupported boot page size {u32(raw, 36)}")
    if u32(raw, 40) != 2:
        raise ValueError(f"unsupported boot header version {u32(raw, 40)}")
    if u32(raw, 1644) != HEADER_SIZE_V2:
        raise ValueError(f"unsupported v2 header size {u32(raw, 1644)}")
    sizes = {
        "kernel": u32(raw, 8),
        "ramdisk": u32(raw, 16),
        "second": u32(raw, 24),
        "recovery_dtbo": u32(raw, 1632),
        "dtb": u32(raw, 1648),
    }
    if sizes["second"] or sizes["recovery_dtbo"]:
        raise ValueError("unexpected second or recovery_dtbo section")
    cursor = PAGE
    sections, offsets, padding = {}, {}, {}
    for key in ("kernel", "ramdisk", "second", "recovery_dtbo", "dtb"):
        size = sizes[key]
        end = cursor + size
        aligned_end = cursor + page_aligned(size)
        if aligned_end > len(raw):
            raise ValueError(f"truncated {key} section")
        sections[key] = raw[cursor:end]
        offsets[key] = (cursor, size)
        padding[key] = raw[end:aligned_end]
        cursor = aligned_end
    if cursor != len(raw):
        raise ValueError(f"unexpected trailing image bytes: cursor {cursor}, length {len(raw)}")
    return {"raw": raw, "header": raw[:PAGE], "sizes": sizes,
            "offsets": offsets, "padding": padding, **sections}


def read_kernel():
    data = KERNEL_IMAGE.read_bytes()
    require(sha(data) == KERNEL_SHA,
            f"Image-ksu-nopreinit input pinned ({len(data)} bytes, SHA-256 {KERNEL_SHA})")
    require(RELEASE + b"\0" in data,
            "Image-ksu-nopreinit contains release string 5.15.197-o-g5f6c469e916c-dirty")
    return data


def pad(section):
    return section + bytes(-len(section) % PAGE)


def build():
    base = image_parts(BASE_IMAGE, BASE_SHA)
    require(sha(base["kernel"]) == OLD_KERNEL_SHA,
            f"stage6 kernel input is the pinned control Image ({OLD_KERNEL_SHA})")
    require(sha(base["dtb"]) == DTB_SHA,
            f"stage6 DTB input pinned ({DTB_SHA})")
    archive, footer = split_footer(base["ramdisk"])
    require(sha(footer) == FOOTER_SHA,
            f"stage6 bootconfig/footer valid and pinned ({len(footer)} bytes, SHA-256 {FOOTER_SHA})")
    require(len(archive) + len(footer) == len(base["ramdisk"]),
            "stage6 ramdisk splits exactly into CPIO archive plus bootconfig/footer")
    kernel = read_kernel()

    header = bytearray(base["header"])
    struct.pack_into("<I", header, 8, len(kernel))
    if u32(header, 16) != len(base["ramdisk"]) or u32(header, 1648) != len(base["dtb"]):
        raise ValueError("stage6 header does not describe its ramdisk/DTB sizes")
    packed = bytes(header) + pad(kernel) + pad(base["ramdisk"]) + pad(base["dtb"])
    tmp = IMAGE.with_suffix(".img.tmp")
    tmp.write_bytes(packed)
    readback = image_parts(tmp, sha(packed))
    if readback["kernel"] != kernel or readback["ramdisk"] != base["ramdisk"] or readback["dtb"] != base["dtb"]:
        raise ValueError("fresh image readback mismatch")
    tmp.replace(IMAGE)
    IMAGE.with_suffix(".img.sha256").write_text(f"{sha(packed)}  boot.img\n")
    print(f"base boot.img SHA-256 {BASE_SHA}")
    print(f"packed boot.img {len(packed)} bytes SHA-256 {sha(packed)}")


def module_rows(module_entries):
    rows = ["module_ordinal\tcpio_index\tname\tdata_size\trecord_sha256\tdata_sha256\tvermagic"]
    for ordinal, (cpio_index, name, fields, data, raw) in enumerate(module_entries, 1):
        marker = b"vermagic="
        at = data.find(marker)
        if at < 0:
            vermagic = ""
        else:
            start = at + len(marker)
            stop = data.find(b"\0", start)
            vermagic = data[start:stop].decode(errors="replace")
        rows.append("\t".join((str(ordinal), str(cpio_index), name.decode(), str(len(data)),
                               sha(raw), sha(data), vermagic)))
    return rows


def verify():
    base = image_parts(BASE_IMAGE, BASE_SHA)
    require(sha(base["raw"]) == BASE_SHA,
            f"stage6 base image unchanged ({BASE_SHA})")
    kernel = read_kernel()
    candidate = image_parts(IMAGE)
    image_sha = sha(candidate["raw"])
    sidecar = IMAGE.with_suffix(".img.sha256")
    require(sidecar.is_file() and sidecar.read_text().split()[0] == image_sha,
            f"boot.img sidecar matches image SHA-256 {image_sha}")

    require(candidate["kernel"] == kernel and sha(candidate["kernel"]) == KERNEL_SHA,
            f"kernel section equals Image-ksu byte-for-byte ({len(kernel)} bytes)")
    require(sha(base["kernel"]) == OLD_KERNEL_SHA and base["kernel"] != candidate["kernel"],
            "stage6 control kernel was replaced rather than copied")
    require(candidate["ramdisk"] == base["ramdisk"],
            f"ramdisk section byte-identical to stage6 ({len(base['ramdisk'])} bytes, SHA-256 {sha(base['ramdisk'])})")
    require(candidate["dtb"] == base["dtb"] and sha(candidate["dtb"]) == DTB_SHA,
            f"DTB byte-identical to stage6 and pinned ({len(base['dtb'])} bytes, SHA-256 {DTB_SHA})")

    old_header, new_header = base["header"], candidate["header"]
    diff = [i for i in range(PAGE) if old_header[i] != new_header[i]]
    require(set(diff) <= set(range(8, 12)),
            f"boot header byte differences {diff} are confined to kernel_size bytes 8..11")
    require(u32(new_header, 8) == len(kernel) and u32(old_header, 8) == len(base["kernel"]),
            f"kernel_size header field updated {len(base['kernel'])} -> {len(kernel)}")
    require(u32(new_header, 16) == u32(old_header, 16) == len(base["ramdisk"]),
            f"ramdisk_size header field unchanged at {len(base['ramdisk'])}")
    require(u32(new_header, 1648) == u32(old_header, 1648) == len(base["dtb"]),
            f"dtb_size header field unchanged at {len(base['dtb'])}")
    require(new_header[:8] == old_header[:8] and new_header[12:] == old_header[12:],
            "all boot header bytes outside kernel_size are unchanged")
    expected_length = PAGE + page_aligned(len(kernel)) + page_aligned(len(base["ramdisk"])) + page_aligned(len(base["dtb"]))
    require(len(candidate["raw"]) == expected_length,
            f"image length matches exact v2 section layout ({expected_length} bytes)")
    require(not any(any(candidate["padding"][key]) for key in ("kernel", "ramdisk", "dtb")),
            "kernel/ramdisk/DTB section padding is zero-filled")

    old_archive, old_footer = split_footer(base["ramdisk"])
    new_archive, new_footer = split_footer(candidate["ramdisk"])
    require(new_archive == old_archive,
            f"gzip CPIO archive bytes identical to stage6 ({len(new_archive)} bytes, SHA-256 {sha(new_archive)})")
    require(new_footer == old_footer and sha(new_footer) == FOOTER_SHA,
            f"bootconfig/footer byte-identical to stage6 ({len(new_footer)} bytes, SHA-256 {FOOTER_SHA})")

    old_cpio = gzip.decompress(old_archive)
    new_cpio = gzip.decompress(new_archive)
    require(new_cpio == old_cpio,
            f"decompressed CPIO identical to stage6 ({len(new_cpio)} bytes, SHA-256 {sha(new_cpio)})")
    old_entries = list(entries(old_cpio))
    new_entries = list(entries(new_cpio))
    require(len(new_entries) == len(old_entries) == 152,
            f"CPIO entry count unchanged at {len(new_entries)}")
    require([x[0] for x in new_entries] == [x[0] for x in old_entries],
            "CPIO member names and ordering identical to stage6")

    old_modules = [(i, *entry) for i, entry in enumerate(old_entries) if entry[0].endswith(b".ko")]
    new_modules = [(i, *entry) for i, entry in enumerate(new_entries) if entry[0].endswith(b".ko")]
    require(len(new_modules) == len(old_modules) == MODULE_COUNT,
            f"exactly {MODULE_COUNT} module records present in both ramdisks")
    mismatches = []
    for ordinal, (old, new) in enumerate(zip(old_modules, new_modules), 1):
        if old[1] != new[1] or old[4] != new[4]:
            mismatches.append((ordinal, old[1].decode(), new[1].decode()))
    require(not mismatches,
            f"all {MODULE_COUNT} module CPIO records byte-identical to stage6 in name order")
    rows = module_rows(new_modules)
    require(rows == module_rows(old_modules),
            "per-module hash manifest generated from candidate equals stage6 manifest")
    WORK.mkdir(exist_ok=True)
    manifest = WORK / "module-records.tsv"
    manifest.write_text("\n".join(rows) + "\n")
    record_digest = hashlib.sha256("".join(row.split("\t")[4] + "\n" for row in rows[1:]).encode()).hexdigest()
    print(f"ok: module record manifest {manifest} ({len(rows) - 1} records)")
    print(f"ok: ordered module-record SHA-256 aggregate {record_digest}")

    vermagic_counts = {}
    for row in rows[1:]:
        vermagic = row.rsplit("\t", 1)[1]
        vermagic_counts[vermagic] = vermagic_counts.get(vermagic, 0) + 1
    for vermagic, count in sorted(vermagic_counts.items()):
        print(f"info: module vermagic count {count}: {vermagic}")
    matching_release = sum(count for vermagic, count in vermagic_counts.items()
                           if vermagic.startswith(RELEASE.decode() + " "))
    print(f"info: {matching_release}/{len(rows) - 1} staged modules carry the {RELEASE.decode()} release vermagic")

    print(f"boot.img {len(candidate['raw'])} bytes SHA-256 {image_sha}")
    print("VERIFY PASS")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    action = ap.add_mutually_exclusive_group(required=True)
    action.add_argument("--build", action="store_true")
    action.add_argument("--verify", action="store_true")
    args = ap.parse_args()
    try:
        (build if args.build else verify)()
    except (ValueError, OSError) as error:
        sys.exit(str(error))
