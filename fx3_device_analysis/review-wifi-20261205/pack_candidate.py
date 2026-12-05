#!/usr/bin/env python3
"""Replace only the kernel Image in the pinned touch-neon4 boot image."""
import hashlib
import json
import runpy
import struct
from pathlib import Path

ROOT = Path(__file__).resolve().parent
BASE = ROOT.parent / "review-touch-geni-20261205/touch-neon4/boot-stage13-touch-neon4.img"
BASE_SHA = "775f4250d68dc3707e9a390bf19d4a8a21b001e078e2bcae113217b17bee2209"
KERNEL = ROOT / "build/kernel-src/arch/arm64/boot/Image"
OUT = ROOT / "boot-stage13-wifi-1.img"
EXPECTED = {
    "base_kernel": "c64f82f99ab3632425696ecd05cb28cbe0e8937e87d3fa947ea2cbc982cca5ce",
    "dtb": "3157c2de649fd5fe1124e6203709c13b57244a2445235947d4e8803ca38160d2",
    "ramdisk": "4934fc3d80d72d77a680d983d1b431aefdd54d1720d87b59349a498d6869c1ce",
    "footer": "87929f6a915f38953e0bccf23099acbce703c95e6d8981e7c6d7d7d2fa02a22c",
}
PAGE = 4096

BUILD = runpy.run_path(str(ROOT.parent / "review-e5d0-kgsl-full-20261203/pack.py"))["BUILD"]


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def pad(data: bytes) -> bytes:
    return data + bytes((-len(data)) % PAGE)


def main() -> None:
    base_raw = BASE.read_bytes()
    assert sha(base_raw) == BASE_SHA
    base = BUILD["unpack"](BUILD["checked"](BASE, BASE_SHA))
    assert sha(base["kernel"]) == EXPECTED["base_kernel"]
    assert sha(base["dtb"]) == EXPECTED["dtb"]
    assert sha(base["ramdisk"]) == EXPECTED["ramdisk"]
    assert sha(base["ramdisk"][-140:]) == EXPECTED["footer"]

    kernel = KERNEL.read_bytes()
    assert len(kernel) == len(base["kernel"]), "kernel size changed; re-evaluate boot header layout"
    assert struct.unpack_from("<I", base_raw, 8)[0] == len(base["kernel"])
    assert struct.unpack_from("<I", base_raw, 36)[0] == PAGE
    start = PAGE
    end = start + len(pad(base["kernel"]))
    assert base_raw[start:start + len(base["kernel"])] == base["kernel"]
    candidate = base_raw[:start] + pad(kernel) + base_raw[end:]
    OUT.write_bytes(candidate)

    verify = BUILD["unpack"](BUILD["checked"](OUT, sha(candidate)))
    assert verify["kernel"] == kernel
    assert verify["ramdisk"] == base["ramdisk"]
    assert verify["dtb"] == base["dtb"]
    assert candidate[:start] == base_raw[:start]
    assert candidate[end:] == base_raw[end:]
    report = {
        "candidate": str(OUT),
        "candidate_size": len(candidate),
        "candidate_sha256": sha(candidate),
        "base": str(BASE),
        "base_sha256": BASE_SHA,
        "kernel": {"sha256": sha(kernel), "bytes": len(kernel), "only_replaced_section": True},
        "ramdisk": {"sha256": sha(verify["ramdisk"]), "byte_identical": True},
        "dtb": {"sha256": sha(verify["dtb"]), "byte_identical": True},
        "footer": {"sha256": sha(verify["ramdisk"][-140:]), "byte_identical": True},
        "boot_header_byte_identical": True,
        "device_access": False,
    }
    (ROOT / "validation.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
