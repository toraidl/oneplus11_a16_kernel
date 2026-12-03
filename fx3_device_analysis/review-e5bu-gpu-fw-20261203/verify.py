#!/usr/bin/env python3
"""Read back the complete E5BU boot image and gate its inherited module cohort."""

import gzip
import os
import runpy
import struct
import subprocess
import tempfile
from pathlib import Path

D = Path(__file__).resolve().parent
R = D.parent
WORK = D / "work"
BT = R / "review-e5bt-kgsl-securefix-20261203"
BASE = BT / "E5BT-kona-kgsl-securefix.img"
BASE_SHA = "828bd2d8011e3cb97cdb1ed148ff8683c29e5833a3a95a7489485c67e2affb0d"
IMAGE = D / "E5BU-kona-gpu-fw.img"
CONFIG = D / "gpu-firmware.bootconfig"
OLD_FW_TOKEN = b"firmware_class.path=/vendor/firmware,/vendor/firmware_mnt/image"
MAGIC = b"#BOOTCONFIG\n"
PAGE = 4096
BT_CHECK = runpy.run_path(str(BT / "scripts/verify-e5bt.py"))
BUILD = BT_CHECK["BUILD"]
MOD = BT_CHECK["MOD"]
TOOLS = BT_CHECK["TOOLS"]
KERNEL = BT_CHECK["KERNEL"]
require = BT_CHECK["require"]


def packed_image(header, payload):
    def pad(blob):
        return blob + bytes(-len(blob) % PAGE)

    return bytes(header) + b"".join(pad(payload[key]) for key in ("kernel", "ramdisk", "dtb"))


def checked_ramdisk(ramdisk, original):
    require(ramdisk.endswith(MAGIC), "missing bootconfig magic at packed ramdisk end")
    footer = len(ramdisk) - len(MAGIC) - 8
    size, checksum = struct.unpack_from("<II", ramdisk, footer)
    require(0 < size <= footer, "invalid bootconfig extent")
    config = ramdisk[footer - size:footer]
    require(sum(config) == checksum, "bootconfig checksum mismatch")
    expected = b'kernel.firmware_class.path = "/vendor/firmware"\n'
    require(config.rstrip(b"\0") == expected, "unexpected bootconfig data")
    archive = ramdisk[:footer - size]
    require(archive == original, "compressed CPIO differs from E5BT")
    return archive, size, checksum


def verify(image):
    base = BUILD["checked"](BASE, BASE_SHA)
    candidate = image.read_bytes()
    before, after = map(BUILD["unpack"], (base, candidate))
    require(len(candidate) < 96 * 1024**2, "boot image exceeds 96 MiB")
    require(base[:16] == candidate[:16] and base[20:64] == candidate[20:64]
            and base[576:608] == candidate[576:608]
            and base[1632:PAGE] == candidate[1632:PAGE],
            "unexpected Android boot header delta")
    old_primary, old_extra = BUILD["cmdline_fields"](base)
    primary, extra = BUILD["cmdline_fields"](candidate)
    require(primary.split() == old_primary.split() + [b"bootconfig"],
            "primary cmdline changed beyond bootconfig flag")
    require(old_extra.split()[0] == OLD_FW_TOKEN
            and extra.split() == old_extra.split()[1:]
            and extra[len(OLD_FW_TOKEN):] == old_extra[len(OLD_FW_TOKEN):],
            "extra cmdline changed beyond the old firmware path")

    bh = R / "review-e5bh-display-diag-dbv-20261203/E5BH-display-diag-dbv.img"
    bj = R / "review-e5bj-display-gpu-20261203/E5BJ-display-gpu.img"
    require(after["kernel"] == before["kernel"] == BUILD["unpack"](bh.read_bytes())["kernel"],
            "display Image mismatch")
    require(after["dtb"] == before["dtb"] == BUILD["unpack"](bj.read_bytes())["dtb"],
            "GPU DTB mismatch")
    kernel = after["kernel"]
    config_start = kernel.index(b"IKCFG_ST") + len(b"IKCFG_ST")
    config_end = kernel.index(b"IKCFG_ED", config_start)
    kernel_config = set(gzip.decompress(kernel[config_start:config_end]).splitlines())
    require({b"CONFIG_BLK_DEV_INITRD=y", b"CONFIG_BOOT_CONFIG=y", b"CONFIG_FW_LOADER=y",
             b"CONFIG_EXTRA_FIRMWARE=\"\"", b"# CONFIG_FW_LOADER_USER_HELPER_FALLBACK is not set"}
            <= kernel_config, "unexpected firmware loader or bootconfig configuration")
    archive, size, checksum = checked_ramdisk(after["ramdisk"], before["ramdisk"])

    members = {n: data for n, _, data, _ in BT_CHECK["records"](archive)}
    modules = {n[len(MOD):] for n in members if n.startswith(MOD) and n.endswith(b".ko")}
    load = members[MOD + b"modules.load"].split()
    require(len(modules) == len(load) == 71 and modules == set(load),
            "expected the same 71 modules exactly once")
    require(b"msm_kgsl" not in members[MOD + b"modules.options"], "KGSL module option override")
    helper = members[b"fx3-drm-test"]
    require(b"kgsl_override_removed" in helper and b"data/local/tmp/fx3_kgsl_stage" not in helper
            and b"data/local/tmp/fx3_kgsl_wdt_sec" not in helper, "KGSL /data override present")
    kgsl = members[BT_CHECK["KGSL"]]
    defaults = BT_CHECK["DEFAULTS"](kgsl, ("fx3_kgsl_stop_stage", "fx3_kgsl_wdt_sec"))
    require(defaults["fx3_kgsl_stop_stage"]["value"] == 2
            and defaults["fx3_kgsl_wdt_sec"]["value"] == 0, "wrong packed KGSL defaults")
    require(b"FX3_KGSL: preemption_init ret=%d\n" in kgsl
            and b"FX3_SECURE_BUFFER: Kona DMA device ready" in members[BT_CHECK["SEC"]],
            "E5BT secure allocation diagnostics missing")

    with tempfile.TemporaryDirectory(dir=WORK) as tmp:
        path = Path(tmp)
        initrd = path / "readback-initrd"
        initrd.write_bytes(after["ramdisk"])
        xbc = subprocess.check_output([WORK / "bootconfig", "-l", initrd], text=True).strip()
        require(xbc == 'kernel.firmware_class.path = "/vendor/firmware"',
                f"kernel bootconfig parser returned {xbc!r}")

        # The existing ABI gate expects gzip through EOF. Give it the packed
        # payload with the bootconfig footer removed, as the kernel does.
        gate_input = path / "e5bu-cpio-view.img"
        header = bytearray(candidate[:PAGE])
        struct.pack_into("<I", header, 16, len(archive))
        gate_input.write_bytes(packed_image(header, {**after, "ramdisk": archive}))
        require(gate_input.read_bytes()[PAGE:] == base[PAGE:], "ABI gate payload differs from E5BT")
        gate = subprocess.check_output(
            ["python3", "-B", TOOLS / "offline-gate.py", KERNEL / "vmlinux",
             KERNEL / "modules.builtin", gate_input],
            env={**os.environ, "TMPDIR": tmp}, text=True,
        )
        require("RESULT PASS" in gate and "ramdisk modules: 71; modules.load entries: 71" in gate,
                gate)

    digest = BUILD["digest"]
    lines = [f"image {digest(candidate)} {len(candidate)} bytes", f"E5BT base {BASE_SHA}"]
    lines += [f"{name} {digest(after[name])} {len(after[name])} bytes"
              for name in ("kernel", "dtb", "ramdisk")]
    lines.append(f"original gzip/CPIO {digest(archive)} {len(archive)} bytes")
    for name in (BT_CHECK["KGSL"], BT_CHECK["SEC"], MOD + b"msm_drm.ko", b"fx3-drm-test"):
        lines.append(f"{name.decode()} {digest(members[name])} {len(members[name])} bytes")
    lines += [
        f"primary[512] {primary.decode().rstrip()}",
        f"extra[1024] {extra.decode().strip()} (existing offsets preserved)",
        f"bootconfig {size} data bytes, checksum 0x{checksum:08x}: {xbc}",
        "PASS primary bootconfig flag and exactly one kernel firmware search path",
        "PASS packed Image enables initrd, bootconfig and built-in firmware loader",
        "PASS E5BH Image, E5BJ DTB and E5BT compressed CPIO byte-identical",
        "PASS all 71 E5BT modules and all CPIO file data and metadata byte-identical",
        "PASS stop_stage=2, wdt_sec=0, /data override removal and secure allocation diagnostics",
        "PASS full kernel/module CRC, export, dependency and load-order gate",
    ]
    gate = "Input: packed E5BU readback with bootconfig footer removed and ramdisk size normalized.\n" + gate
    return "\n".join(lines) + "\n", gate


if __name__ == "__main__":
    proof, gate = verify(IMAGE)
    require((D / "payload-readback.txt").read_text() == proof, "stored readback differs")
    require((D / "offline-gate.txt").read_text() == gate, "stored ABI gate differs")
    image_line = f"{BUILD['digest'](IMAGE.read_bytes())}  {IMAGE.name}"
    require(image_line in (D / "ALLOW_RUN").read_text().splitlines(), "ALLOW_RUN hash mismatch")
    subprocess.run(["sha256sum", "-c", "SHA256SUMS"], cwd=D, check=True)
    print(proof, end="")
