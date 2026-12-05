#!/usr/bin/env python3
"""Pack camera-neon4 offline.

camera-neon4 is the camera-neon3 payload on the same verified KSU+KGSL base,
with one surgical DTB correction: the always-on, unregistered GCC camera AHB
clock is removed from the CPAS clock consumer arrays.  No device access and no
kernel or camera-module rebuild is involved.
"""

import gzip
import json
import shutil
import struct
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
CAM2 = HERE.parent / "impl-neon2"
sys.path.insert(0, str(CAM2))

from camera_neon2_common import (  # noqa: E402
    MAX_IMAGE_BYTES,
    PAGE,
    cpio_entries,
    cpio_record,
    extract_boot_sections,
    gzip_deterministic,
    member_map,
    packed_image,
    require,
    sha256_bytes,
    sha256_file,
    split_bootconfig_footer,
)

A = Path("/home/bruce/kernel_build/fx3_device_analysis")
BASE_IMG = A / "review-launcher-20261205/kgsl-fix/boot-stage13-touch-neon4-ksu-v3.2.2-kgsl-abi-fix.img"
NEON3_IMG = HERE.parent / "impl-neon3/boot-stage13-camera-neon3.img"
OUT_IMG = HERE / "boot-stage13-camera-neon4.img"
WORK = HERE / "work"
MODULE_STAGE_DIR = HERE / "camera-stage1-20261205"
NEON3_MODULE_DIR = HERE.parent / "impl-neon3/camera-stage1-20261205"
CAMCC_SRC = NEON3_MODULE_DIR / "camcc-sm8250.ko"
CAMERA_SRC = NEON3_MODULE_DIR / "camera.ko"
PATCH_SCRIPT = HERE / "patch-cpas-clocks.py"

BASE_SHA = "31bff422c55f3921ff2448d2560fef0159e3ad678aadc776780f53584d0318e2"
NEON3_SHA = "b08af11b37b3613d43ed86b4baedd42b4d120a7617bb412c5e244c2f87bea01b"
KERNEL_SHA = "6f1c834c48037d43175b3632437ddc2bf80ec042d2c0438ba2fa2c5cad2247f5"
BASE_DTB_SHA = "3157c2de649fd5fe1124e6203709c13b57244a2445235947d4e8803ca38160d2"
FOOTER_SHA = "87929f6a915f38953e0bccf23099acbce703c95e6d8981e7c6d7d7d2fa02a22c"
CAMERA_DTB_BEFORE_SHA = "56179574c6f6e4049dcd732fc8894529ef4e76495c3ca5f6a5571826ed6c6a69"
CAMERA_DTB_AFTER_SHA = "3ee7493d51914bbe5583f605e0ba457458da105742ac378ebd4eea49df788782"
PERSIST_SHA = "d1ac4ddcd90e2902cdd51baf73e39e1a94d1b5133d1dbe31ac1646fc986f4037"
BASE_PERSIST_SHA = "7e89ef5f77488cd714c684b754905329d264ed70789ade76425822038cbbff67"
KGSL_SHA = "a688a05500fd431da5f3591917ac2cdc2e6fcbb6166a3d37f716e1afc476bf1b"
CAMCC_SHA = "11151a1849c561a0ed4fa1469b950999e0f617dcb004af4faff1da34d410b93f"
CAMERA_SHA = "c7fe85a0fdaf22d04e6ff7cd69673e1be8ede5355a038ab6ee59ddd869988c25"
CAMCC_SIZE = 509584
CAMERA_SIZE = 46413152
SYMVERS = Path("/home/bruce/kernel_build/.kernel-sources/e5-src/Module.symvers")
SYMVERS_SHA = "b728e000817dc26692a2a6f2dd69fbd8104a47e83cbbcd764f29a23dd79ea90f"
OBJCOPY = "/home/bruce/kernel_build/oneplus11_a16/kernel_platform/prebuilts/clang/host/linux-x86/clang-r450784e/bin/llvm-objcopy"


def module_abi(path: Path) -> dict:
    sym = {}
    for line in SYMVERS.read_text().splitlines():
        parts = line.split("\t")
        if len(parts) >= 2:
            sym[parts[1]] = parts[0]
    tmp = WORK / f"versions-{path.name}.bin"
    subprocess.run([OBJCOPY, "--dump-section", f"__versions={tmp}", str(path)], check=True)
    raw = tmp.read_bytes()
    entries = {}
    for off in range(0, len(raw) - 64 + 1, 64):
        crc = struct.unpack_from("<Q", raw, off)[0]
        name = raw[off + 8:off + 64].split(b"\0")[0].decode("latin1")
        if name:
            entries[name] = crc
    missing = sorted(n for n in entries if n not in sym)
    mismatched = sorted(
        [n, f"{entries[n]:08x}", sym[n]] for n in entries if n in sym and int(sym[n], 16) != entries[n]
    )
    return {
        "file": path.name,
        "size": path.stat().st_size,
        "sha256": sha256_file(path),
        "version_entries": len(entries),
        "crc_mismatches": mismatched,
        "symbols_not_in_kernel_symvers": missing,
        "vermagic": subprocess.run(
            ["modinfo", "-F", "vermagic", str(path)], capture_output=True, text=True
        ).stdout.strip(),
    }


def patch_camera_dtb(camera_dtb_before: bytes) -> tuple[bytes, dict]:
    before = WORK / "camera-dtb-before.dtb"
    after = WORK / "camera-dtb-after.dtb"
    metadata_path = WORK / "dtb-patch-metadata.json"
    before.write_bytes(camera_dtb_before)
    subprocess.run([
        sys.executable,
        str(PATCH_SCRIPT),
        str(before),
        str(after),
        "--metadata", str(metadata_path),
        "--before-dts", str(WORK / "camera-dtb-before.dts"),
        "--after-dts", str(WORK / "camera-dtb-after.dts"),
        "--diff", str(HERE / "dtb-cpas-clock-patch.diff"),
    ], check=True, stdout=subprocess.DEVNULL)
    patched = after.read_bytes()
    metadata = json.loads(metadata_path.read_text())
    require(sha256_bytes(patched) == CAMERA_DTB_AFTER_SHA, "patched camera DTB SHA mismatch")
    require(metadata["output_sha256"] == CAMERA_DTB_AFTER_SHA, "DTB patch metadata output SHA mismatch")
    require(metadata["structure_shrink_bytes"] == 52, "unexpected DTB structure shrink")
    return patched, metadata


def main():
    HERE.mkdir(parents=True, exist_ok=True)
    WORK.mkdir(parents=True, exist_ok=True)
    require(sha256_file(SYMVERS) == SYMVERS_SHA, "KSU Module.symvers SHA mismatch")

    base_bytes = BASE_IMG.read_bytes()
    neon3_bytes = NEON3_IMG.read_bytes()
    require(sha256_bytes(base_bytes) == BASE_SHA, "base image SHA mismatch")
    require(sha256_bytes(neon3_bytes) == NEON3_SHA, "camera-neon3 image SHA mismatch")
    for label, blob in (("base", base_bytes), ("camera-neon3", neon3_bytes)):
        require(struct.unpack_from("<I", blob, 36)[0] == PAGE, f"{label} page size is not 4096")
        require(struct.unpack_from("<I", blob, 40)[0] == 2, f"{label} is not boot image v2")
        require(struct.unpack_from("<I", blob, 1644)[0] == 1660, f"{label} header size is not 1660")

    base = extract_boot_sections(base_bytes)
    neon3 = extract_boot_sections(neon3_bytes)
    require(sha256_bytes(base["kernel"]) == KERNEL_SHA, "base kernel Image is not the KSU Image")
    require(base["kernel"] == neon3["kernel"], "camera-neon3 kernel differs from the KSU base")
    require(sha256_bytes(base["dtb"]) == BASE_DTB_SHA, "base DTB SHA mismatch")
    require(sha256_bytes(neon3["dtb"]) == CAMERA_DTB_BEFORE_SHA, "camera-neon3 DTB SHA mismatch")

    base_archive, base_footer, _ = split_bootconfig_footer(base["ramdisk"])
    neon3_archive, neon3_footer, _ = split_bootconfig_footer(neon3["ramdisk"])
    require(base_footer == neon3_footer, "camera-neon3 footer differs from base")
    require(sha256_bytes(base_footer) == FOOTER_SHA, "base bootconfig/footer SHA mismatch")
    base_entries = cpio_entries(gzip.decompress(base_archive))
    neon3_entries = cpio_entries(gzip.decompress(neon3_archive))
    require(len(base_entries) == len(neon3_entries) == 157, "input CPIO member count mismatch")
    require([x[0] for x in base_entries] == [x[0] for x in neon3_entries], "input CPIO order mismatch")
    base_members = member_map(base_entries)
    neon3_members = member_map(neon3_entries)
    require(sha256_bytes(base_members[b"fx3-persist.sh"][1]) == BASE_PERSIST_SHA, "base fx3-persist.sh SHA mismatch")
    require(sha256_bytes(neon3_members[b"fx3-persist.sh"][1]) == PERSIST_SHA, "camera-neon3 fx3-persist.sh SHA mismatch")
    require(sha256_bytes(base_members[b"lib/modules/5.15/msm_kgsl.ko"][1]) == KGSL_SHA, "base msm_kgsl.ko is not a688a055")
    require(base_members[b"lib/modules/5.15/msm_kgsl.ko"][1] == neon3_members[b"lib/modules/5.15/msm_kgsl.ko"][1], "camera-neon3 KGSL differs from base")

    new_persist = neon3_members[b"fx3-persist.sh"][1]
    require(b"/system/bin/stop vendor.camera-provider-2-4" not in new_persist, "camera provider stop survived")
    camera_dtb_before = neon3["dtb"]
    camera_dtb_after, dtb_metadata = patch_camera_dtb(camera_dtb_before)

    records = []
    for name, fields, data, record in base_entries:
        if name == b"fx3-persist.sh":
            record = cpio_record(fields, name, new_persist)
        records.append(record)
    new_cpio = b"".join(records)
    parsed = cpio_entries(new_cpio)
    require(len(parsed) == len(base_entries), "CPIO member count changed")
    require([x[0] for x in parsed] == [x[0] for x in base_entries], "CPIO member order changed")

    compressed = gzip_deterministic(new_cpio)
    compressed += bytes(-len(compressed) % 4)
    new_ramdisk = compressed + base_footer
    header = bytearray(base_bytes[:PAGE])
    struct.pack_into("<I", header, 16, len(new_ramdisk))
    struct.pack_into("<I", header, 1648, len(camera_dtb_after))
    new_sections = {
        "kernel": base["kernel"],
        "ramdisk": new_ramdisk,
        "second": base["second"],
        "recovery_dtbo": base["recovery_dtbo"],
        "dtb": camera_dtb_after,
    }
    image = packed_image(header, new_sections)
    require(len(image) <= MAX_IMAGE_BYTES, f"image {len(image)} exceeds cap {MAX_IMAGE_BYTES}")
    tmp = OUT_IMG.with_suffix(".img.tmp")
    tmp.write_bytes(image)
    tmp.replace(OUT_IMG)
    out_sha = sha256_bytes(image)
    OUT_IMG.with_suffix(".img.sha256").write_text(f"{out_sha}  {OUT_IMG.name}\n")

    MODULE_STAGE_DIR.mkdir(parents=True, exist_ok=True)
    for src in (CAMCC_SRC, CAMERA_SRC):
        require(src.is_file(), f"missing module input {src}")
        shutil.copyfile(src, MODULE_STAGE_DIR / src.name)
    require((MODULE_STAGE_DIR / "camcc-sm8250.ko").stat().st_size == CAMCC_SIZE, "staged CAMCC size mismatch")
    require((MODULE_STAGE_DIR / "camera.ko").stat().st_size == CAMERA_SIZE, "staged camera size mismatch")
    require(sha256_file(MODULE_STAGE_DIR / "camcc-sm8250.ko") == CAMCC_SHA, "staged CAMCC SHA mismatch")
    require(sha256_file(MODULE_STAGE_DIR / "camera.ko") == CAMERA_SHA, "staged camera SHA mismatch")
    (MODULE_STAGE_DIR / "SHA256SUMS").write_text(
        f"{CAMCC_SHA}  camcc-sm8250.ko\n{CAMERA_SHA}  camera.ko\n"
    )

    abi = [module_abi(MODULE_STAGE_DIR / "camcc-sm8250.ko"), module_abi(MODULE_STAGE_DIR / "camera.ko")]
    for item in abi:
        require(item["crc_mismatches"] == [], f"{item['file']} has CRC mismatches vs the KSU kernel")
        require("5.15.197-o-g5f6c469e916c-dirty" in item["vermagic"], f"{item['file']} vermagic mismatch")

    manifest = {
        "output_image": str(OUT_IMG),
        "output_sha256": out_sha,
        "output_size": len(image),
        "base_image": str(BASE_IMG),
        "base_sha256": BASE_SHA,
        "neon3_image": str(NEON3_IMG),
        "neon3_sha256": NEON3_SHA,
        "kernel_sha256": KERNEL_SHA,
        "dtb_before_sha256": CAMERA_DTB_BEFORE_SHA,
        "dtb_after_sha256": CAMERA_DTB_AFTER_SHA,
        "dtb_before_size": len(camera_dtb_before),
        "dtb_after_size": len(camera_dtb_after),
        "dtb_patch": dtb_metadata,
        "ramdisk_size": len(new_ramdisk),
        "footer_sha256": sha256_bytes(base_footer),
        "persist_sha256": sha256_bytes(new_persist),
        "kgsl_module_sha256": KGSL_SHA,
        "module_stage_dir": str(MODULE_STAGE_DIR),
        "modules": {
            "camcc-sm8250.ko": {"size": CAMCC_SIZE, "sha256": CAMCC_SHA},
            "camera.ko": {"size": CAMERA_SIZE, "sha256": CAMERA_SHA},
        },
        "module_abi": abi,
        "symvers_sha256": SYMVERS_SHA,
        "note": "run validate-camera-neon4.py for independent readback validation",
    }
    (HERE / "pack-manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    print(json.dumps({k: manifest[k] for k in ("output_image", "output_sha256", "output_size", "dtb_after_sha256")}, indent=2))
    print("PACK CAMERA-NEON4 COMPLETE")


if __name__ == "__main__":
    main()
