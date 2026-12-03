#!/usr/bin/env python3
"""Verify the E5BW image, firmware bootconfig and inherited 71-module ABI."""

import os
import runpy
import struct
import subprocess
import tempfile
from pathlib import Path

D = Path(__file__).resolve().parent
R = D.parent
WORK = D / "work"
E5BU_DIR = R / "review-e5bu-gpu-fw-20261203"
E5BU_CHECK = runpy.run_path(str(E5BU_DIR / "verify.py"))
E5BT_CHECK = E5BU_CHECK["BT_CHECK"]
BUILD = E5BU_CHECK["BUILD"]
BASE = E5BU_DIR / "E5BU-kona-gpu-fw.img"
BASE_SHA = "6e60464271b9f5db01e47e4ecda5fa7058ebde33aaec27e1151044185fae440c"
E5BT_IMAGE_SHA = "828bd2d8011e3cb97cdb1ed148ff8683c29e5833a3a95a7489485c67e2affb0d"
IMAGE = D / "E5BW-kona-kgsl-stop3.img"
CONFIG = D / "gpu-firmware.bootconfig"
MOD = E5BT_CHECK["MOD"]
KGSL = E5BT_CHECK["KGSL"]
SEC = E5BT_CHECK["SEC"]
TOOLS = E5BT_CHECK["TOOLS"]
KERNEL = E5BT_CHECK["KERNEL"]
PAGE = E5BU_CHECK["PAGE"]
require = E5BU_CHECK["require"]


def packed_image(header, payload):
    def pad(data):
        return data + bytes(-len(data) % PAGE)

    return bytes(header) + b"".join(
        pad(payload[name]) for name in ("kernel", "ramdisk", "dtb")
    )


def read_archive(ramdisk, original):
    magic = b"#BOOTCONFIG\n"
    require(ramdisk.endswith(magic), "missing bootconfig footer")
    footer = len(ramdisk) - len(magic) - 8
    size, checksum = struct.unpack_from("<II", ramdisk, footer)
    require(0 < size <= footer, "invalid bootconfig extent")
    config = ramdisk[footer - size:footer]
    require(sum(config) == checksum, "bootconfig checksum mismatch")
    require(
        config.rstrip(b"\0") == b'kernel.firmware_class.path = "/vendor/firmware"\n',
        "E5BU firmware bootconfig changed",
    )
    archive = ramdisk[:footer - size]
    if original is not None:
        require(archive == original, "E5BU base CPIO differs from E5BT")
    return archive, size, checksum


def verify(image):
    base = BUILD["checked"](BASE, BASE_SHA)
    candidate = image.read_bytes()
    before, after = map(BUILD["unpack"], (base, candidate))
    require(len(candidate) < 96 * 1024**2, "boot image exceeds 96 MiB")
    require(
        base[:16] == candidate[:16]
        and base[20:64] == candidate[20:64]
        and base[576:608] == candidate[576:608]
        and base[1632:PAGE] == candidate[1632:PAGE],
        "unexpected boot header change",
    )
    require(
        BUILD["cmdline_fields"](base) == BUILD["cmdline_fields"](candidate),
        "E5BU boot command line changed",
    )

    bh = R / "review-e5bh-display-diag-dbv-20261203/E5BH-display-diag-dbv.img"
    bj = R / "review-e5bj-display-gpu-20261203/E5BJ-display-gpu.img"
    require(
        after["kernel"] == before["kernel"] == BUILD["unpack"](bh.read_bytes())["kernel"],
        "E5BH Image changed",
    )
    require(
        after["dtb"] == before["dtb"] == BUILD["unpack"](bj.read_bytes())["dtb"],
        "E5BJ DTB changed",
    )

    e5bt_image = BUILD["checked"](E5BT_CHECK["IMAGE"], E5BT_IMAGE_SHA)
    original_cpio = BUILD["unpack"](e5bt_image)["ramdisk"]
    old_archive, old_size, old_sum = read_archive(before["ramdisk"], original_cpio)
    new_archive, new_size, new_sum = read_archive(after["ramdisk"], None)
    require((old_size, old_sum) == (new_size, new_sum), "bootconfig footer changed")

    old_records = E5BT_CHECK["records"](old_archive)
    new_records = E5BT_CHECK["records"](new_archive)
    require(
        [record[0] for record in old_records] == [record[0] for record in new_records],
        "CPIO entry order changed",
    )
    changed = set()
    for (old_name, old_fields, old_data, old_record), (
        new_name, new_fields, new_data, new_record
    ) in zip(old_records, new_records):
        require(old_name == new_name, "CPIO entry name changed")
        require(
            old_fields[:6] == new_fields[:6] and old_fields[7:] == new_fields[7:],
            f"CPIO metadata changed for {old_name!r}",
        )
        if old_record != new_record:
            require(
                old_name == KGSL and old_data != new_data,
                f"unexpected CPIO content change for {old_name!r}",
            )
            changed.add(old_name)
    require(changed == {KGSL}, f"expected only msm_kgsl.ko to change, found {changed!r}")

    members = {name: data for name, _, data, _ in new_records}
    old_members = {name: data for name, _, data, _ in old_records}
    modules = {
        name for name in members
        if name.startswith(MOD) and name.endswith(b".ko")
    }
    load = members[MOD + b"modules.load"].split()
    require(
        len(modules) == len(load) == 71
        and modules == {MOD + name for name in load},
        "expected the same 71 modules in modules.load",
    )
    require(
        all(members[name] == old_members[name] for name in modules if name != KGSL),
        "a module other than msm_kgsl.ko changed",
    )
    require(
        members[MOD + b"modules.dep"] == old_members[MOD + b"modules.dep"]
        and members[MOD + b"modules.options"] == old_members[MOD + b"modules.options"]
        and members[b"fx3-drm-test"] == old_members[b"fx3-drm-test"],
        "module metadata or helper changed",
    )
    require(
        b"msm_kgsl" not in members[MOD + b"modules.options"],
        "KGSL module options override exists",
    )
    require(
        b"kgsl_override_removed" in members[b"fx3-drm-test"]
        and b"data/local/tmp/fx3_kgsl_stage" not in members[b"fx3-drm-test"]
        and b"data/local/tmp/fx3_kgsl_wdt_sec" not in members[b"fx3-drm-test"],
        "KGSL /data overrides were restored",
    )
    defaults = E5BT_CHECK["DEFAULTS"](
        members[KGSL], ("fx3_kgsl_stop_stage", "fx3_kgsl_wdt_sec")
    )
    require(
        defaults["fx3_kgsl_stop_stage"]["value"] == 3
        and defaults["fx3_kgsl_wdt_sec"]["value"] == 0,
        "wrong compiled KGSL parameters",
    )
    require(
        b"compiled default 3" in members[KGSL]
        and b"FX3_KGSL: preemption_init ret=%d\n" in members[KGSL],
        "KGSL stop-stage description or preemption marker is missing",
    )
    require(
        members[SEC] == old_members[SEC]
        and members[MOD + b"msm_drm.ko"] == old_members[MOD + b"msm_drm.ko"],
        "E5BU secure-buffer or display module changed",
    )

    with tempfile.TemporaryDirectory(dir=WORK) as tmp:
        temp = Path(tmp)
        initrd = temp / "e5bw-initrd.gz"
        initrd.write_bytes(after["ramdisk"])
        bootconfig = subprocess.check_output(
            [WORK / "bootconfig", "-l", initrd], text=True
        ).strip()
        require(
            bootconfig == 'kernel.firmware_class.path = "/vendor/firmware"',
            f"wrong kernel firmware path {bootconfig!r}",
        )

        gate_image = temp / "e5bw-gate.img"
        header = bytearray(candidate[:PAGE])
        struct.pack_into("<I", header, 16, len(new_archive))
        gate_image.write_bytes(
            packed_image(header, {**after, "ramdisk": new_archive})
        )
        gate = subprocess.check_output(
            [
                "python3", "-B", TOOLS / "offline-gate.py",
                KERNEL / "vmlinux", KERNEL / "modules.builtin", gate_image,
            ],
            env={**os.environ, "TMPDIR": tmp},
            text=True,
        )
        require(
            "ramdisk modules: 71; modules.load entries: 71" in gate
            and "RESULT PASS" in gate,
            gate,
        )

    digest = BUILD["digest"]
    lines = [
        f"image {digest(candidate)} {len(candidate)} bytes",
        f"E5BU base {BASE_SHA}",
        f"kernel Image {digest(after['kernel'])} {len(after['kernel'])} bytes",
        f"DTB {digest(after['dtb'])} {len(after['dtb'])} bytes",
        f"ramdisk {digest(after['ramdisk'])} {len(after['ramdisk'])} bytes",
        f"gzip CPIO {digest(new_archive)} {len(new_archive)} bytes",
        f"{KGSL.decode()} {digest(members[KGSL])} {len(members[KGSL])} bytes",
        f"{SEC.decode()} {digest(members[SEC])} {len(members[SEC])} bytes",
        f"{(MOD + b'msm_drm.ko').decode()} "
        f"{digest(members[MOD + b'msm_drm.ko'])} "
        f"{len(members[MOD + b'msm_drm.ko'])} bytes",
        f"compiled fx3_kgsl_stop_stage={defaults['fx3_kgsl_stop_stage']['value']}",
        f"compiled fx3_kgsl_wdt_sec={defaults['fx3_kgsl_wdt_sec']['value']}",
        f"bootconfig {new_size} data bytes checksum 0x{new_sum:08x}: {bootconfig}",
        "PASS only lib/modules/5.15/msm_kgsl.ko changed from E5BU",
        "PASS E5BH Image, E5BJ DTB, E5BU bootconfig, CPIO metadata and helper preserved",
        "PASS 71 modules, unchanged module set, modules.load, modules.dep and modules.options",
        "PASS compiled stop_stage=3 and wdt_sec=0 read back from KGSL ELF",
        "PASS secure-buffer, msm_drm and /data override removal match E5BU",
        "PASS full vmlinux/module CRC, export, dependency and load-order gate",
    ]
    normalized_gate = (
        "Input: packed E5BW readback with bootconfig footer removed and ramdisk size normalized.\n"
        + gate
    )
    return "\n".join(lines) + "\n", normalized_gate


if __name__ == "__main__":
    proof, gate = verify(IMAGE)
    require((D / "payload-readback.txt").read_text() == proof, "payload readback differs")
    require((D / "offline-gate.txt").read_text() == gate, "offline gate differs")
    image_line = f"{BUILD['digest'](IMAGE.read_bytes())}  {IMAGE.name}"
    require(image_line in (D / "ALLOW_RUN").read_text().splitlines(),
            "ALLOW_RUN image hash differs")
    subprocess.run(["sha256sum", "-c", "SHA256SUMS"], cwd=D, check=True)
    print(proof, end="")
