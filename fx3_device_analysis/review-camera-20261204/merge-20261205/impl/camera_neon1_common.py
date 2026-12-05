#!/usr/bin/env python3
"""Shared offline packing/validation helpers for the camera-neon1 candidate."""

import gzip
import hashlib
import struct
import sys
from pathlib import Path

ROOT = Path("/home/bruce/kernel_build")
A = ROOT / "fx3_device_analysis"
IMPL = A / "review-camera-20261204/merge-20261205/impl"
WORK = IMPL / "work"
STAGE1 = A / "review-camera-20261204/stage1"
TOUCH = A / "review-touch-geni-20261205/touch-neon4"
BASE_IMG = TOUCH / "boot-stage13-touch-neon4.img"
OUT_IMG = IMPL / "boot-stage13-camera-neon1.img"
CAMDT = STAGE1 / "work/camera-devicetree/kona-pedm00-camera-stage1.dtbo"
STOCK_DTBO = A / "dtbo/dtbo.0"
DTTOOLS = Path("/tmp/e5d9-v8-kernel-out/scripts/dtc")
VMLINUX = ROOT / ".kernel-sources/e5-src/vmlinux"
MODULES_BUILTIN = ROOT / ".kernel-sources/e5-src/modules.builtin"
KERNEL_IMAGE = ROOT / ".kernel-sources/e5-src/arch/arm64/boot/Image"
OFFLINE_GATE = A / "review-r47-qseecom-module-20261201/tools/offline-gate.py"
CAMCC_SRC = STAGE1 / "elf/camcc-sm8250.ko"
CAMERA_SRC = STAGE1 / "elf/camera.ko"
MODULE_STAGE_DIR = IMPL / "camera-stage1-20261205"

BASE_IMG_SHA = "775f4250d68dc3707e9a390bf19d4a8a21b001e078e2bcae113217b17bee2209"
KERNEL_SHA = "c64f82f99ab3632425696ecd05cb28cbe0e8937e87d3fa947ea2cbc982cca5ce"
BASE_DTB_SHA = "3157c2de649fd5fe1124e6203709c13b57244a2445235947d4e8803ca38160d2"
BASE_RAMDISK_SHA = "4934fc3d80d72d77a680d983d1b431aefdd54d1720d87b59349a498d6869c1ce"
FOOTER_SHA = "87929f6a915f38953e0bccf23099acbce703c95e6d8981e7c6d7d7d2fa02a22c"
VMLINUX_SHA = "3be7416fe1766c92040a9735c495182d77c9800b6e617427fe657925f8d33341"
STOCK_DTBO_SHA = "568bfdda1182c544dff3c6b3d5f1aeed0c75210b4c59b5435527c967792c1cf6"
CAMDT_SHA = "c8722abf92f80b68b9a655a8d4506b01cb54153d5ba809fafca3b94a7190a435"
CAMERA_RAW_SHA = "56179574c6f6e4049dcd732fc8894529ef4e76495c3ca5f6a5571826ed6c6a69"
STOCK_EFFECTIVE_SHA = "906216d3b19356b18e8d15589b892ddca8b7550631728cebe37c5252dd885049"
CAMERA_EFFECTIVE_SHA = "e840d743696800ba5866a659a818a1e9862b29c2d8b1cf7adc96a7d1c1189d6d"
CAMCC_SHA = "11151a1849c561a0ed4fa1469b950999e0f617dcb004af4faff1da34d410b93f"
CAMERA_SHA = "c7fe85a0fdaf22d04e6ff7cd69673e1be8ede5355a038ab6ee59ddd869988c25"
CAMCC_SIZE = 509584
CAMERA_SIZE = 46413152
EXPECTED_VERMAGIC = "5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64"
MAX_IMAGE_BYTES = 100663296
PAGE = 4096
MODDIR = b"lib/modules/5.15/"
TRAILER = b"TRAILER!!!"

sys.path.insert(0, str(STAGE1))
import verify as stage1_verify  # noqa: E402


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def pad_page(data: bytes) -> bytes:
    return data + bytes(-len(data) % PAGE)


def align4(n: int) -> int:
    return (n + 3) & ~3


def extract_boot_sections(image: bytes) -> dict:
    if image[:8] != b"ANDROID!":
        raise ValueError("not an Android boot image")
    page = struct.unpack_from("<I", image, 36)[0]
    version = struct.unpack_from("<I", image, 40)[0]
    header_size = struct.unpack_from("<I", image, 1644)[0]
    if page != PAGE or version != 2 or header_size != 1660:
        raise ValueError(f"expected boot v2/page 4096/header 1660, got page={page} version={version} header={header_size}")
    sizes = {
        "kernel": struct.unpack_from("<I", image, 8)[0],
        "ramdisk": struct.unpack_from("<I", image, 16)[0],
        "second": struct.unpack_from("<I", image, 24)[0],
        "recovery_dtbo": struct.unpack_from("<I", image, 1632)[0],
        "dtb": struct.unpack_from("<I", image, 1648)[0],
    }

    def padded(size: int) -> int:
        return (size + page - 1) // page * page

    offset = page
    sections = {}
    for name in ("kernel", "ramdisk", "second", "recovery_dtbo", "dtb"):
        size = sizes[name]
        sections[name] = image[offset:offset + size]
        offset += padded(size)
    sections["_sizes"] = sizes
    sections["_end"] = offset
    return sections


def split_bootconfig_footer(ramdisk: bytes):
    magic = b"#BOOTCONFIG\n"
    if not ramdisk.endswith(magic):
        raise ValueError("ramdisk bootconfig trailer missing")
    footer_pos = len(ramdisk) - len(magic) - 8
    size, checksum = struct.unpack_from("<II", ramdisk, footer_pos)
    if not 0 < size <= footer_pos:
        raise ValueError("invalid bootconfig extent")
    config = ramdisk[footer_pos - size:footer_pos]
    if sum(config) & 0xffffffff != checksum:
        raise ValueError("bootconfig checksum mismatch")
    return ramdisk[:footer_pos - size], ramdisk[footer_pos - size:], config


def cpio_entries(raw: bytes):
    pos = 0
    entries = []
    while True:
        if raw[pos:pos + 6] != b"070701":
            raise ValueError(f"expected newc header at {pos}")
        fields = [int(raw[i:i + 8], 16) for i in range(pos + 6, pos + 110, 8)]
        name_end = pos + 110 + fields[11]
        name = raw[pos + 110:name_end - 1]
        if raw[name_end - 1] != 0 or not name:
            raise ValueError("bad newc member name")
        content = align4(name_end)
        end = align4(content + fields[6])
        if end > len(raw):
            raise ValueError("truncated newc member")
        entries.append((name, fields, raw[content:content + fields[6]], raw[pos:end]))
        pos = end
        if name == TRAILER:
            if any(raw[pos:]):
                raise ValueError("unexpected data after TRAILER!!!")
            return entries


def cpio_record(fields, name: bytes, data: bytes) -> bytes:
    fields = fields.copy()
    wire_name = name + b"\0"
    fields[6] = len(data)
    fields[11] = len(wire_name)
    prefix = b"070701" + b"".join(f"{value:08x}".encode() for value in fields) + wire_name
    prefix += b"\0" * (align4(len(prefix)) - len(prefix))
    return prefix + data + b"\0" * (align4(len(data)) - len(data))


def gzip_deterministic(raw: bytes) -> bytes:
    return gzip.compress(raw, compresslevel=9, mtime=0)


def packed_image(header: bytes, sections: dict) -> bytes:
    return bytes(header) + b"".join(
        pad_page(sections[name]) for name in ("kernel", "ramdisk", "second", "recovery_dtbo", "dtb")
    )


def member_map(entries):
    return {name: (fields, data, record) for name, fields, data, record in entries}


def require(condition, message: str):
    if not condition:
        raise RuntimeError(message)
