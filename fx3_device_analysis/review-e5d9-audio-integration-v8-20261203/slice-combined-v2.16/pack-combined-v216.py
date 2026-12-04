#!/usr/bin/env python3
"""Replace only the PID 1 wrapper and the legacy watchdog's enclosing helper."""
import gzip
import hashlib
import json
import runpy
import struct
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
BASE = HERE.parent / "slice-combined-v2.15"
BASE_SHA = "79f70b495e23d7d99fb9074a2b84ac4a0f897914988ff7bc0553e450d3011b43"
KERNEL_SHA = "94c4cc162a5891b9a116fdfd3e1af230874e5a6faccf829ff9a9ba0c6143ef53"
DTB_SHA = "8f5378f8da963857d58a7c5ddf65acfb29fcc399015355915b617d354b45dfae"
WORK = HERE / "work"
IMAGE = HERE / "boot.img"
FILES = {"init": WORK / "init-v216", "fx3-drm-test": WORK / "fx3-drm-test"}
V5 = runpy.run_path(str(HERE.parent.parent / "review-e5d9-audio-integration-v5-20261203" / "pack.py"))
BUILD, split_footer = V5["BUILD"], V5["split_footer"]
EDITOR = BASE / "tools" / "edit-initramfs-v2.py"
entries = runpy.run_path(str(EDITOR))["entries"]


def digest(data):
    return hashlib.sha256(data).hexdigest()


def pad_section(data):
    return data + bytes(-len(data) % 4096)


def pack_image(header, sections):
    return header + b"".join(pad_section(sections[name]) for name in ("kernel", "ramdisk", "dtb"))


def sections_from_base():
    blob = BUILD["checked"](BASE / "boot.img", BASE_SHA)
    return blob, BUILD["unpack"](blob)


def members(archive):
    return {name: (fields, data, record)
            for name, fields, data, record in entries(gzip.decompress(archive))}


def build():
    base, sections = sections_from_base()
    assert digest(sections["kernel"]) == KERNEL_SHA
    assert digest(sections["dtb"]) == DTB_SHA
    archive, footer = split_footer(sections["ramdisk"])
    src = WORK / "base-v215.cpio.gz"
    dst = WORK / "combined-v216.cpio.gz"
    spec = WORK / "spec-v216.json"
    src.write_bytes(archive)
    spec.write_text(json.dumps({"replace": {n: str(p) for n, p in FILES.items()},
                                "add_template": "init"}, indent=2))
    dst.unlink(missing_ok=True)
    BUILD["run_to_file"]([sys.executable, str(EDITOR), str(src), str(dst), str(spec)],
                         HERE / "logs" / "ramdisk-v216.log")
    archive = dst.read_bytes()
    sections["ramdisk"] = archive + bytes(-len(archive) % 4) + footer
    header = bytearray(base[:4096])
    struct.pack_into("<I", header, 16, len(sections["ramdisk"]))
    image = pack_image(header, sections)
    tmp = IMAGE.with_suffix(".img.tmp")
    tmp.write_bytes(image)
    assert tmp.read_bytes() == image
    tmp.replace(IMAGE)
    (HERE / "boot.img.sha256").write_text(f"{digest(image)}  boot.img\n")
    print(f"packed {len(image)} B sha256 {digest(image)}")


def verify():
    base, old = sections_from_base()
    image = IMAGE.read_bytes()
    new = BUILD["unpack"](image)
    assert old["kernel"] == new["kernel"] and digest(new["kernel"]) == KERNEL_SHA
    assert old["dtb"] == new["dtb"] and digest(new["dtb"]) == DTB_SHA
    assert base[:16] + base[20:4096] == image[:16] + image[20:4096]
    old_arch, old_footer = split_footer(old["ramdisk"])
    new_arch, new_footer = split_footer(new["ramdisk"])
    assert new_footer == old_footer
    before, after = members(old_arch), members(new_arch)
    assert list(before) == list(after)
    changed = {name.decode() for name in before if before[name] != after[name]}
    assert changed == set(FILES), changed
    assert sum(name.endswith(b".ko") for name in after) == 125
    for name, path in FILES.items():
        old_fields, old_data, _ = before[name.encode()]
        new_fields, new_data, _ = after[name.encode()]
        assert old_fields[:6] + old_fields[7:] == new_fields[:6] + new_fields[7:]
        assert new_data == path.read_bytes() and new_data.startswith(b"\x7fELF")
        print(f"delta /{name}: {len(old_data)} {digest(old_data)} -> {len(new_data)} {digest(new_data)}")
    assert digest(before[b"fx3-drm-test"][1]) == digest((WORK / "legacy-helper").read_bytes())
    assert b"watchdog sync_early" in before[b"fx3-drm-test"][1]
    assert b"watchdog sync_early" not in after[b"fx3-drm-test"][1]
    assert b"fx3-e5bq-watchdog.cancel" not in after[b"fx3-drm-test"][1]
    assert image == pack_image(image[:4096], new)
    assert digest(image) == (HERE / "boot.img.sha256").read_text().split()[0]
    assert len(image) <= 96 * 1024**2 - 65536
    (WORK / "readback.cpio.gz").write_bytes(new_arch)
    (WORK / "readback-init").write_bytes(after[b"init"][1])
    print(f"Image sha256 {KERNEL_SHA}")
    print(f"DTB sha256 {DTB_SHA}")
    print(f"bootconfig/footer sha256 {digest(new_footer)}")
    print("all 125 .ko records and all non-helper ramdisk records are byte-identical")
    print(f"boot.img sha256 {digest(image)} bytes {len(image)}")
    print("PACK VERIFY PASS")


if __name__ == "__main__":
    {"--build": build, "--verify": verify}[sys.argv[1]]()
