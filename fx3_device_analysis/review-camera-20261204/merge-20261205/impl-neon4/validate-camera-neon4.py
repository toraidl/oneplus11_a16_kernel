#!/usr/bin/env python3
"""Independent readback validation of camera-neon4.

The validator rereads the base, camera-neon3 and final images from disk.  It
checks the boot/CPIO contract, the byte-preserving FDT surgery, the exact
camera payload hashes, and both module ABI files without relying on the
packer's in-memory state.
"""

import difflib
import gzip
import importlib.util
import json
import re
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
    extract_boot_sections,
    sha256_bytes,
    sha256_file,
    split_bootconfig_footer,
)

_spec = importlib.util.spec_from_file_location("patch_cpas_clocks", HERE / "patch-cpas-clocks.py")
patch_cpas = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(patch_cpas)

A = Path("/home/bruce/kernel_build/fx3_device_analysis")
BASE_IMG = A / "review-launcher-20261205/kgsl-fix/boot-stage13-touch-neon4-ksu-v3.2.2-kgsl-abi-fix.img"
NEON3_IMG = HERE.parent / "impl-neon3/boot-stage13-camera-neon3.img"
IMG = HERE / "boot-stage13-camera-neon4.img"
DTC = Path("/tmp/e5d9-v8-kernel-out/scripts/dtc/dtc")
WORK = HERE / "work"

BASE_SHA = "31bff422c55f3921ff2448d2560fef0159e3ad678aadc776780f53584d0318e2"
NEON3_SHA = "b08af11b37b3613d43ed86b4baedd42b4d120a7617bb412c5e244c2f87bea01b"
EXPECTED_IMAGE_SHA = "c9a9bc65de11d57ba6c210a65f77b07ebc3a300da5a4c40e7eb398eecbfd500a"
KERNEL_SHA = "6f1c834c48037d43175b3632437ddc2bf80ec042d2c0438ba2fa2c5cad2247f5"
BASE_DTB_SHA = "3157c2de649fd5fe1124e6203709c13b57244a2445235947d4e8803ca38160d2"
CAMERA_DTB_BEFORE_SHA = "56179574c6f6e4049dcd732fc8894529ef4e76495c3ca5f6a5571826ed6c6a69"
CAMERA_DTB_AFTER_SHA = "3ee7493d51914bbe5583f605e0ba457458da105742ac378ebd4eea49df788782"
FOOTER_SHA = "87929f6a915f38953e0bccf23099acbce703c95e6d8981e7c6d7d7d2fa02a22c"
PERSIST_SHA = "d1ac4ddcd90e2902cdd51baf73e39e1a94d1b5133d1dbe31ac1646fc986f4037"
KGSL_SHA = "a688a05500fd431da5f3591917ac2cdc2e6fcbb6166a3d37f716e1afc476bf1b"
CAMCC_SHA = "11151a1849c561a0ed4fa1469b950999e0f617dcb004af4faff1da34d410b93f"
CAMERA_SHA = "c7fe85a0fdaf22d04e6ff7cd69673e1be8ede5355a038ab6ee59ddd869988c25"
SYMVERS = Path("/home/bruce/kernel_build/.kernel-sources/e5-src/Module.symvers")
SYMVERS_SHA = "b728e000817dc26692a2a6f2dd69fbd8104a47e83cbbcd764f29a23dd79ea90f"
OBJCOPY = "/home/bruce/kernel_build/oneplus11_a16/kernel_platform/prebuilts/clang/host/linux-x86/clang-r450784e/bin/llvm-objcopy"
TARGET = patch_cpas.TARGET_NODE
CLOCK_PROPS = ("clock-names", "clocks", "clock-rates")


def module_abi(path: Path) -> dict:
    sym = {}
    for line in SYMVERS.read_text().splitlines():
        parts = line.split("\t")
        if len(parts) >= 2:
            sym[parts[1]] = parts[0]
    tmp = WORK / f"validate-versions-{path.name}.bin"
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
        "crc_mismatch_count": len(mismatched),
        "crc_mismatches": mismatched,
        "symbols_not_in_kernel_symvers": missing,
        "vermagic": subprocess.run(
            ["modinfo", "-F", "vermagic", str(path)], capture_output=True, text=True
        ).stdout.strip(),
    }


def compare_fdt_semantics(before: bytes, after: bytes):
    bi = patch_cpas.parse_fdt(before)
    ai = patch_cpas.parse_fdt(after)
    assert len(bi.props) == len(ai.props), "FDT property count changed"
    changed = []
    for index, (bp, ap) in enumerate(zip(bi.props, ai.props)):
        assert bp.path == ap.path, f"FDT node path changed at property {index}"
        assert bp.name == ap.name, f"FDT property order/name changed at {bp.path}"
        assert bp.nameoff == ap.nameoff, f"string-table reference changed for {bp.path}/{bp.name}"
        if bp.path == TARGET and bp.name in CLOCK_PROPS:
            changed.append(bp.name)
        else:
            assert bp.data == ap.data, f"unintended property data change at {bp.path}/{bp.name}"
            assert bp.padding == ap.padding, f"padding changed at {bp.path}/{bp.name}"
    assert changed == list(CLOCK_PROPS), f"unexpected changed clock property set/order: {changed}"

    bdirect = bi.direct_props(TARGET)
    adirect = ai.direct_props(TARGET)
    old_names = patch_cpas.split_nul_strings(bdirect["clock-names"][0].data)
    new_names = patch_cpas.split_nul_strings(adirect["clock-names"][0].data)
    assert old_names == patch_cpas.EXPECTED_CLOCK_NAMES, "input clock-names differ from reviewed camera-neon3"
    assert new_names == old_names[1:], "clock-names does not remove exactly the first entry"
    assert new_names == patch_cpas.EXPECTED_CLOCK_NAMES[1:], "patched clock-names mismatch"

    old_clock_cells = patch_cpas.u32_cells(bdirect["clocks"][0].data)
    new_clock_cells = patch_cpas.u32_cells(adirect["clocks"][0].data)
    assert old_clock_cells == patch_cpas.EXPECTED_CLOCK_CELLS, "input clocks differ from reviewed camera-neon3"
    assert new_clock_cells == old_clock_cells[2:], "clocks does not remove exactly the first specifier"
    assert old_clock_cells[:2] == [0x16, 0x0A], "removed specifier is not GCC CAMERA_AHB_CLK"

    old_rates = patch_cpas.u32_cells(bdirect["clock-rates"][0].data)
    new_rates = patch_cpas.u32_cells(adirect["clock-rates"][0].data)
    width = len(old_names)
    assert len(old_rates) % width == 0, "old clock-rates geometry invalid"
    levels = len(old_rates) // width
    old_rows = [old_rates[i * width:(i + 1) * width] for i in range(levels)]
    assert all(row[0] == 0 for row in old_rows), "removed rate column is nonzero"
    expected_new_rates = [cell for row in old_rows for cell in row[1:]]
    assert new_rates == expected_new_rates, "clock-rates does not remove exactly the first column"
    assert len(new_rates) % len(new_names) == 0, "new clock-rates geometry invalid"
    assert len(new_rates) // len(new_names) == levels, "new clock level count changed"

    return {
        "property_count": len(bi.props),
        "changed_properties": changed,
        "old_clock_count": len(old_names),
        "new_clock_count": len(new_names),
        "clock_levels": levels,
        "removed_clock": old_names[0],
        "removed_clock_specifier": {"phandle": old_clock_cells[0], "clock_id": old_clock_cells[1]},
        "removed_clock_rate_column": [row[0] for row in old_rows],
        "clock_rates_cells_before": len(old_rates),
        "clock_rates_cells_after": len(new_rates),
    }


def compare_fdt_bytes(before: bytes, after: bytes):
    bi = patch_cpas.parse_fdt(before)
    ai = patch_cpas.parse_fdt(after)
    bh = bi.header
    ah = ai.header
    for key in ("magic", "off_dt_struct", "off_mem_rsvmap", "version", "last_comp_version", "boot_cpuid_phys", "size_dt_strings"):
        assert bh[key] == ah[key], f"unexpected FDT header change in {key}"
    shrink = bh["totalsize"] - ah["totalsize"]
    assert shrink == 52, "FDT totalsize did not shrink by exactly 52 bytes"
    assert bh["off_dt_strings"] - ah["off_dt_strings"] == shrink, "FDT strings offset adjustment mismatch"
    assert bh["size_dt_struct"] - ah["size_dt_struct"] == shrink, "FDT structure size adjustment mismatch"
    assert before[bh["off_mem_rsvmap"]:bh["off_dt_struct"]] == after[ah["off_mem_rsvmap"]:ah["off_dt_struct"]], "memory reserve/header-adjacent bytes changed"

    bdirect = bi.direct_props(TARGET)
    adirect = ai.direct_props(TARGET)
    ordered = sorted(CLOCK_PROPS, key=lambda name: bdirect[name][0].token_off)
    bstruct_end = bh["off_dt_struct"] + bh["size_dt_struct"]
    astruct_end = ah["off_dt_struct"] + ah["size_dt_struct"]
    bcur = bh["off_dt_struct"]
    acur = ah["off_dt_struct"]
    untouched_segments = 0
    for name in ordered:
        bp = bdirect[name][0]
        ap = adirect[name][0]
        assert before[bcur:bp.token_off] == after[acur:ap.token_off], f"structure bytes before {name} changed"
        untouched_segments += 1
        assert bp.nameoff == ap.nameoff, f"{name} property-name string offset changed"
        assert bp.padding == ap.padding, f"{name} padding changed"
        assert bp.data_len - ap.data_len in (8, 12, 32), f"unexpected {name} shrink"
        bcur = bp.record_end
        acur = ap.record_end
    assert before[bcur:bstruct_end] == after[acur:astruct_end], "structure tail after edited properties changed"
    untouched_segments += 1
    assert before[bstruct_end:bh["off_dt_strings"]] == after[astruct_end:ah["off_dt_strings"]], "FDT post-structure gap changed"
    assert before[bh["off_dt_strings"]:] == after[ah["off_dt_strings"]:], "FDT strings block/trailing bytes changed"
    return {
        "totalsize_before": bh["totalsize"],
        "totalsize_after": ah["totalsize"],
        "structure_size_before": bh["size_dt_struct"],
        "structure_size_after": ah["size_dt_struct"],
        "shrink_bytes": shrink,
        "strings_block_byte_identical": True,
        "memory_reserve_map_byte_identical": True,
        "untouched_structure_segments_byte_identical": untouched_segments,
    }


def decompile_pair_and_check_diff(before: bytes, after: bytes):
    before_dtb = WORK / "validate-dtb-before.dtb"
    after_dtb = WORK / "validate-dtb-after.dtb"
    before_dts = WORK / "validate-dtb-before.dts"
    after_dts = WORK / "validate-dtb-after.dts"
    before_dtb.write_bytes(before)
    after_dtb.write_bytes(after)
    for dtb, dts in ((before_dtb, before_dts), (after_dtb, after_dts)):
        subprocess.run([str(DTC), "-I", "dtb", "-O", "dts", "-o", str(dts), str(dtb)], check=True, capture_output=True)
    diff = "".join(difflib.unified_diff(
        before_dts.read_text().splitlines(keepends=True),
        after_dts.read_text().splitlines(keepends=True),
        fromfile="camera-dtb-before.dts",
        tofile="camera-dtb-after.dts",
    ))
    delivered = (HERE / "dtb-cpas-clock-patch.diff").read_text()
    assert diff == delivered, "delivered decompiled DTB diff does not match readback diff"
    minus = [line for line in diff.splitlines() if line.startswith("-") and not line.startswith("---")]
    plus = [line for line in diff.splitlines() if line.startswith("+") and not line.startswith("+++")]
    assert len(minus) == 3 and len(plus) == 3, "decompiled diff does not contain exactly three property replacements"
    changed = sorted(line[1:].strip().split(" = ", 1)[0] for line in minus)
    assert changed == sorted(CLOCK_PROPS), f"decompiled diff changes wrong properties: {changed}"
    assert any("gcc_ahb_clk" in line for line in minus), "removed gcc_ahb_clk not visible in diff"
    assert not any("gcc_ahb_clk" in line for line in plus), "gcc_ahb_clk survived in patched clock-names"
    assert any("<0x16 0x0a" in line for line in minus), "removed GCC clock specifier not visible in diff"
    assert not any("<0x16 0x0a" in line for line in plus), "GCC CAMERA_AHB specifier survived in clocks"
    return {
        "diff_file": str(HERE / "dtb-cpas-clock-patch.diff"),
        "diff_sha256": sha256_bytes(diff.encode()),
        "diff_hunk_count": diff.count("@@ -"),
        "diff_replaced_property_count": len(minus),
    }


def gcc_source_evidence():
    src = Path("/home/bruce/kernel_build/.kernel-sources/e5-src/drivers/clk/qcom/gcc-sm8250.c").read_text()
    bindings = Path("/home/bruce/kernel_build/.kernel-sources/e5-src/include/dt-bindings/clock/qcom,gcc-sm8250.h").read_text()
    always_on = "regmap_update_bits(regmap, 0x0b008, BIT(0), BIT(0));" in src
    registered = re.search(r"\[GCC_CAMERA_AHB_CLK\]\s*=", src) is not None
    match = re.search(r"#define\s+GCC_CAMERA_AHB_CLK\s+(\d+)", bindings)
    clock_id = int(match.group(1)) if match else None
    assert always_on, "gcc-sm8250 camera AHB always-on write not found"
    assert not registered, "gcc-sm8250 unexpectedly registers GCC_CAMERA_AHB_CLK"
    assert clock_id == 10, "GCC_CAMERA_AHB_CLK binding ID is not 10"
    return {
        "always_on_register": "0x0b008 BIT(0)",
        "gcc_camera_ahb_clk_registered": registered,
        "gcc_camera_ahb_clk_binding_id": clock_id,
    }


def main():
    WORK.mkdir(parents=True, exist_ok=True)
    result = {"result": "FAIL", "checks": {}}
    image = IMG.read_bytes()
    base = BASE_IMG.read_bytes()
    neon3 = NEON3_IMG.read_bytes()
    result["checks"]["image_sha256"] = sha256_bytes(image)
    result["checks"]["image_size"] = len(image)
    assert sha256_bytes(image) == EXPECTED_IMAGE_SHA, "final image SHA mismatch"
    assert len(image) <= MAX_IMAGE_BYTES, "image over cap"
    assert sha256_bytes(base) == BASE_SHA, "base SHA"
    assert sha256_bytes(neon3) == NEON3_SHA, "camera-neon3 SHA"
    assert struct.unpack_from("<I", image, 36)[0] == PAGE, "page"
    assert struct.unpack_from("<I", image, 40)[0] == 2, "boot v2"
    assert struct.unpack_from("<I", image, 1644)[0] == 1660, "header size"

    out = extract_boot_sections(image)
    ref = extract_boot_sections(base)
    old = extract_boot_sections(neon3)
    assert sha256_bytes(out["kernel"]) == KERNEL_SHA, "kernel Image is not the KSU Image"
    assert out["kernel"] == ref["kernel"] == old["kernel"], "kernel bytes differ from base/camera-neon3"
    assert sha256_bytes(ref["dtb"]) == BASE_DTB_SHA, "base DTB changed"
    assert sha256_bytes(old["dtb"]) == CAMERA_DTB_BEFORE_SHA, "camera-neon3 DTB changed"
    assert sha256_bytes(out["dtb"]) == CAMERA_DTB_AFTER_SHA, "patched camera DTB not in boot DTB slot"
    assert len(out["dtb"]) == len(old["dtb"]) - 52, "patched DTB size mismatch"
    assert out["second"] == ref["second"] and out["recovery_dtbo"] == ref["recovery_dtbo"], "second/recovery_dtbo changed"
    assert struct.unpack_from("<I", image, 16)[0] == len(out["ramdisk"]), "header ramdisk size mismatch"
    assert struct.unpack_from("<I", image, 1648)[0] == len(out["dtb"]), "header dtb size mismatch"

    out_arch, out_footer, _ = split_bootconfig_footer(out["ramdisk"])
    ref_arch, ref_footer, _ = split_bootconfig_footer(ref["ramdisk"])
    assert sha256_bytes(out_footer) == FOOTER_SHA, "footer changed"
    assert out_footer == ref_footer, "footer bytes differ from base"

    out_entries = cpio_entries(gzip.decompress(out_arch))
    ref_entries = cpio_entries(gzip.decompress(ref_arch))
    assert len(out_entries) == len(ref_entries) == 157, "member count"
    assert [e[0] for e in out_entries] == [e[0] for e in ref_entries], "member order"
    changed = []
    unchanged_record_mismatches = []
    for (oname, ofields, odata, orecord), (rname, rfields, rdata, rrecord) in zip(out_entries, ref_entries):
        assert oname == rname, "member name/order mismatch"
        if odata != rdata:
            changed.append(oname.decode())
        elif orecord != rrecord:
            unchanged_record_mismatches.append(oname.decode())
    assert changed == ["fx3-persist.sh"], f"unexpected member data deltas: {changed}"
    assert unchanged_record_mismatches == [], f"unchanged member raw record deltas: {unchanged_record_mismatches}"
    out_map = {n: d for n, f, d, r in out_entries}
    ref_map = {n: d for n, f, d, r in ref_entries}
    loader = out_map[b"fx3-persist.sh"]
    assert sha256_bytes(loader) == PERSIST_SHA, "camera loader persist SHA"
    assert sha256_bytes(out_map[b"lib/modules/5.15/msm_kgsl.ko"]) == KGSL_SHA, "KGSL module"
    assert out_map[b"lib/modules/5.15/msm_kgsl.ko"] == ref_map[b"lib/modules/5.15/msm_kgsl.ko"], "KGSL bytes"
    assert b"KernelSU" in out["kernel"] and b"kernelsu" in out["kernel"], "KSU markers missing from kernel Image"
    assert b"/system/bin/stop vendor.camera-provider-2-4" not in loader, "camera provider stop survived"
    assert b"camera-provider" not in loader, "camera provider service reference survived"
    assert b"ctl.stop" not in loader, "init ctl.stop camera service path survived"
    assert re.search(rb"(?:^|[;&|]\s*)stop\s+vendor\.camera", loader) is None, "camera vendor stop command survived"
    assert b"camera_stage1_launch" in loader, "camera launcher missing"
    assert b"/data/local/tmp/fx3mods/camera-stage1-20261205" in loader, "camera module dir missing"
    assert b"fx3-e5bq-watchdog.cancel" in loader, "watchdog cancel missing"

    dtb_semantics = compare_fdt_semantics(old["dtb"], out["dtb"])
    dtb_bytes = compare_fdt_bytes(old["dtb"], out["dtb"])
    dtb_diff = decompile_pair_and_check_diff(old["dtb"], out["dtb"])

    staging = HERE / "camera-stage1-20261205"
    camcc = staging / "camcc-sm8250.ko"
    camera = staging / "camera.ko"
    assert sha256_file(camcc) == CAMCC_SHA, "staged CAMCC"
    assert sha256_file(camera) == CAMERA_SHA, "staged camera"
    assert camcc.stat().st_size == 509584, "CAMCC size"
    assert camera.stat().st_size == 46413152, "camera.ko size"
    assert sha256_file(SYMVERS) == SYMVERS_SHA, "Module.symvers SHA"
    abi = [module_abi(camcc), module_abi(camera)]
    for item in abi:
        assert item["crc_mismatches"] == [], f"{item['file']} has CRC mismatches"
        assert "5.15.197-o-g5f6c469e916c-dirty" in item["vermagic"], f"{item['file']} vermagic"

    result["checks"].update({
        "boot_header": {"version": 2, "page_size": PAGE, "header_size": 1660},
        "base_image": str(BASE_IMG),
        "base_sha256": BASE_SHA,
        "neon3_image": str(NEON3_IMG),
        "neon3_sha256": NEON3_SHA,
        "kernel_sha256": sha256_bytes(out["kernel"]),
        "kernel_byte_identical_to_base": True,
        "dtb_before_sha256": sha256_bytes(old["dtb"]),
        "dtb_after_sha256": sha256_bytes(out["dtb"]),
        "dtb_before_size": len(old["dtb"]),
        "dtb_after_size": len(out["dtb"]),
        "dtb_semantics": dtb_semantics,
        "dtb_byte_preservation": dtb_bytes,
        "dtb_decompiled_diff": dtb_diff,
        "persist_sha256": sha256_bytes(loader),
        "kgsl_module_sha256": sha256_bytes(out_map[b"lib/modules/5.15/msm_kgsl.ko"]),
        "kgsl_byte_identical_to_base": True,
        "cpio_members": len(out_entries),
        "cpio_order_preserved": True,
        "changed_members": changed,
        "unchanged_member_raw_records_identical": True,
        "footer_sha256": sha256_bytes(out_footer),
        "ksu_markers_in_kernel": True,
        "camera_provider_stop_calls": 0,
        "camera_provider_service_references_in_loader": 0,
        "init_ctl_stop_references_in_loader": 0,
        "gcc_source_evidence": gcc_source_evidence(),
        "symvers_sha256": SYMVERS_SHA,
        "module_abi": abi,
        "modules": {
            "camcc-sm8250.ko": {"size": camcc.stat().st_size, "sha256": CAMCC_SHA},
            "camera.ko": {"size": camera.stat().st_size, "sha256": CAMERA_SHA},
        },
        "image_cap_bytes": MAX_IMAGE_BYTES,
    })
    result["result"] = "PASS"
    (HERE / "validation.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps({
        "result": "PASS",
        "image_sha256": result["checks"]["image_sha256"],
        "image_size": result["checks"]["image_size"],
        "dtb_after_sha256": result["checks"]["dtb_after_sha256"],
        "cpio_members": 157,
        "changed_members": changed,
        "crc_mismatches": {item["file"]: item["crc_mismatch_count"] for item in abi},
    }, indent=2))
    print("VALIDATE CAMERA-NEON4 PASS")


if __name__ == "__main__":
    main()
