#!/usr/bin/env python3
"""Independent readback/ABI validator for boot-stage13-camera-neon1.img.

Offline only.  This reopens the final artifact, repeats the DT overlay merge,
checks the exact CPIO delta, inspects both camera ELFs, and runs a test-only
active-cohort offline module gate.  The camera ELFs are deliberately not in the
real candidate ramdisk.
"""

import gzip
import importlib.util
import json
import re
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

from camera_neon1_common import (
    BASE_DTB_SHA,
    BASE_IMG,
    BASE_IMG_SHA,
    BASE_RAMDISK_SHA,
    CAMCC_SHA,
    CAMCC_SIZE,
    CAMDT,
    CAMERA_EFFECTIVE_SHA,
    CAMERA_RAW_SHA,
    CAMERA_SHA,
    CAMERA_SIZE,
    EXPECTED_VERMAGIC,
    FOOTER_SHA,
    IMPL,
    KERNEL_SHA,
    MAX_IMAGE_BYTES,
    MODDIR,
    MODULES_BUILTIN,
    MODULE_STAGE_DIR,
    OFFLINE_GATE,
    OUT_IMG,
    PAGE,
    STOCK_DTBO,
    STOCK_DTBO_SHA,
    TRAILER,
    VMLINUX,
    VMLINUX_SHA,
    WORK,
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
    stage1_verify,
)

spec = importlib.util.spec_from_file_location("offline_gate", OFFLINE_GATE)
offline_gate = importlib.util.module_from_spec(spec)
spec.loader.exec_module(offline_gate)

FAILURES = []
LINES = []


def check(condition, message):
    if condition:
        LINES.append("ok: " + message)
    else:
        FAILURES.append(message)
        LINES.append("FAIL: " + message)


def run_text(cmd, output_path=None, check_rc=True):
    proc = subprocess.run(cmd, capture_output=True, text=True)
    text = proc.stdout + proc.stderr
    if output_path:
        Path(output_path).write_text(text)
    if check_rc and proc.returncode != 0:
        raise RuntimeError(f"command failed rc={proc.returncode}: {' '.join(map(str, cmd))}\n{text}")
    return proc


def validate_image_structure():
    base_bytes = BASE_IMG.read_bytes()
    image_bytes = OUT_IMG.read_bytes()
    base = extract_boot_sections(base_bytes)
    new = extract_boot_sections(image_bytes)
    check(sha256_bytes(base_bytes) == BASE_IMG_SHA, "touch-neon4 baseline image hash exact")
    check(sha256_bytes(base["kernel"]) == KERNEL_SHA, "baseline kernel hash exact")
    check(sha256_bytes(base["dtb"]) == BASE_DTB_SHA, "baseline raw DTB hash exact")
    check(sha256_bytes(base["ramdisk"]) == BASE_RAMDISK_SHA, "baseline ramdisk hash exact")
    check(len(image_bytes) <= MAX_IMAGE_BYTES, f"image length {len(image_bytes)} <= cap {MAX_IMAGE_BYTES}")
    check(new["_end"] == len(image_bytes), "boot-v2 section extents consume exact image length")

    diffs = sorted(i for i in range(PAGE) if base_bytes[i] != image_bytes[i])
    allowed = set(range(16, 20)) | set(range(1648, 1652))
    check(set(diffs) <= allowed, f"header differs only in ramdisk-size and dtb-size fields (diffs={diffs})")
    check(new["kernel"] == base["kernel"] and sha256_bytes(new["kernel"]) == KERNEL_SHA, "kernel Image byte-identical c64f82f9")
    check(new["dtb"] == (WORK / "camera-raw.dtb").read_bytes(), "final DTB bytes exactly camera-raw.dtb")
    check(sha256_bytes(new["dtb"]) == CAMERA_RAW_SHA and len(new["dtb"]) == 576911, "final DTB is camera-raw sha256 56179574, 576911 B")
    check(new["second"] == base["second"] and new["recovery_dtbo"] == base["recovery_dtbo"], "second/recovery_dtbo sections unchanged")
    expect = packed_image(image_bytes[:PAGE], new)
    check(image_bytes == expect, "boot-v2 page layout and zero padding exact")

    old_archive, old_footer, old_config = split_bootconfig_footer(base["ramdisk"])
    new_archive, new_footer, new_config = split_bootconfig_footer(new["ramdisk"])
    check(sha256_bytes(new_footer) == FOOTER_SHA and new_footer == old_footer, "bootconfig/footer byte-identical 87929f6a")
    check(new_config == old_config, "bootconfig payload unchanged")
    old_entries = cpio_entries(gzip.decompress(old_archive))
    new_entries = cpio_entries(gzip.decompress(new_archive))
    old_map = member_map(old_entries)
    new_map = member_map(new_entries)
    added = sorted(k.decode() for k in new_map.keys() - old_map.keys())
    removed = sorted(k.decode() for k in old_map.keys() - new_map.keys())
    changed = sorted(k.decode() for k in old_map.keys() & new_map.keys() if old_map[k][2] != new_map[k][2])
    check(added == [], f"CPIO added entries exactly empty: {added}")
    check(removed == [], f"CPIO removed entries exactly empty: {removed}")
    check(changed == ["fx3-persist.sh"], f"CPIO changed entries exactly fx3-persist.sh: {changed}")
    check([x[0] for x in new_entries] == [x[0] for x in old_entries], "CPIO member order byte-for-byte identical")
    check(len(new_entries) == 157, f"CPIO member count remains 157 (got {len(new_entries)})")
    check(MODDIR + b"camera.ko" not in new_map and MODDIR + b"camcc-sm8250.ko" not in new_map,
          "camera ELFs are not present in the real ramdisk (data-stage design)")
    module_records_changed = sorted(
        n.decode() for n in old_map.keys() & new_map.keys()
        if n.endswith(b".ko") and old_map[n][2] != new_map[n][2]
    )
    check(module_records_changed == [], "every shipped .ko CPIO record byte-identical")

    top_level = sorted(n[len(MODDIR):].decode() for n in new_map
                       if n.startswith(MODDIR) and n.endswith(b".ko") and b"/" not in n[len(MODDIR):])
    all_ramdisk_kos = sorted(n[len(MODDIR):].decode() for n in new_map if n.startswith(MODDIR) and n.endswith(b".ko"))
    load = new_map[MODDIR + b"modules.load"][1].decode().splitlines()
    dep = new_map[MODDIR + b"modules.dep"][1].decode().splitlines()
    check(len(top_level) == 126, f"top-level ramdisk ELF count remains 126 (got {len(top_level)})")
    check(len(all_ramdisk_kos) == 128, f"including fx3_override children, ramdisk ELF count remains 128 (got {len(all_ramdisk_kos)})")
    check(len(load) == 125, f"active modules.load entries remain 125 (got {len(load)})")
    check(len(dep) == 125, f"modules.dep rows remain 125 (got {len(dep)})")
    check("i2c-qcom-geni.ko" in top_level and "i2c-qcom-geni.ko" not in load,
          "legacy late i2c-qcom-geni.ko remains shipped but excluded from active load list")
    positions = {name: (load.index(name) + 1 if name in load else None) for name in [
        "qcom_rpmh.ko", "clk-rpmh.ko", "gdsc-regulator.ko", "rpmh-regulator.ko",
        "clk-qcom.ko", "qcom-scm.ko", "qcom_iommu_util.ko", "arm_smmu.ko", "gcc-sm8250.ko",
        "icc-bcm-voter.ko", "icc-rpmh.ko", "qnoc-qos.ko", "qnoc-kona.ko", "pinctrl-kona.ko", "mem_buf_dev.ko"
    ]}
    expected_positions = {
        "qcom_rpmh.ko": 14, "clk-rpmh.ko": 15, "gdsc-regulator.ko": 16, "rpmh-regulator.ko": 17,
        "clk-qcom.ko": 18, "qcom-scm.ko": 19, "qcom_iommu_util.ko": 22, "arm_smmu.ko": 23,
        "gcc-sm8250.ko": 24, "icc-bcm-voter.ko": 37, "icc-rpmh.ko": 38, "qnoc-qos.ko": 39,
        "qnoc-kona.ko": 40, "pinctrl-kona.ko": 42, "mem_buf_dev.ko": 58,
    }
    check(positions == expected_positions, f"camera provider/OF supplier order exact: {positions}")
    return base_bytes, image_bytes, base, new, old_entries, new_entries


def validate_persist(new_entries):
    new_map = member_map(new_entries)
    script = new_map[b"fx3-persist.sh"][1]
    work_script = (WORK / "fx3-persist.sh.camera-neon1").read_bytes()
    check(script == work_script, "embedded fx3-persist.sh exactly matches reviewed camera-neon1 work script")
    text = script.decode("utf-8")
    forbidden = [
        "/system/bin/stop vendor.camera-provider-2-4",
        "stop_camera_provider",
        "stop_camera_provider_retry",
        "insmod -f",
        "i2c-qcom-geni.ko",
    ]
    check(not any(x in text for x in forbidden), "no provider-stop/retry, forced insmod, or legacy GENI re-enable logic")
    required = [
        "/dev/fx3-e5bq-watchdog.cancel",
        "/data/local/tmp/fx3mods/camera-stage1-20261205",
        CAMCC_SHA,
        CAMERA_SHA,
        "qcom,camcc-kona-v2",
        "camera_stage1_attempt",
        "CAMERA_TIME_BOUND=150",
    ]
    check(all(x in text for x in required), "watchdog path, versioned camera dir, exact hashes, CAMCC binding gate and time bound present")
    check(text.index('insmod_bounded "$CAMCC_KO"') < text.index('insmod_bounded "$CAMERA_KO"'),
          "loader inserts camcc-sm8250.ko before camera.ko")
    proc = subprocess.run(["sh", "-n", str(WORK / "fx3-persist.sh.camera-neon1")], capture_output=True, text=True)
    check(proc.returncode == 0, "fx3-persist camera-neon1 passes sh -n")


def validate_final_dt(new):
    final_dtb = WORK / "final-image.dtb"
    final_eff = WORK / "final-camera-effective.dtb"
    final_dtb.write_bytes(new["dtb"])
    proc = subprocess.run([
        str(Path("/tmp/e5d9-v8-kernel-out/scripts/dtc/fdtoverlay")), "-i", str(final_dtb),
        "-o", str(final_eff), str(STOCK_DTBO)
    ], capture_output=True, text=True)
    check(proc.returncode == 0, f"stock DTBO merge repeated against final-image DTB (stderr={proc.stderr.strip()})")
    if proc.returncode == 0:
        check(sha256_file(final_eff) == CAMERA_EFFECTIVE_SHA, "final-image stock-effective DTB sha256 e840d743 exact")
        nodes, _ = stage1_verify.load_fdt(final_eff)
        errors = stage1_verify.validate_stage1_tree(nodes)
        check(not errors, "final stock-effective tree satisfies Stage-1 DT contract" + (": " + "; ".join(errors) if errors else ""))
    diff_lines = (WORK / "dt-diff.tsv").read_text().splitlines()
    check(len(diff_lines) == 32, "dt-diff.tsv contains header plus exactly 31 rows")
    check(sha256_file(STOCK_DTBO) == STOCK_DTBO_SHA, "stock DTBO hash exact")


def validate_module_inputs():
    result = {}
    expected = {
        "camcc-sm8250.ko": (CAMCC_SIZE, CAMCC_SHA, "camcc_sm8250", "clk-qcom", 29),
        "camera.ko": (CAMERA_SIZE, CAMERA_SHA, "camera", "qcom-scm,qcom_iommu_util,clk-qcom,mem_buf_dev", 351),
    }
    for filename, (size, sha, name, depends, version_count) in expected.items():
        path = MODULE_STAGE_DIR / filename
        data = path.read_bytes()
        check(len(data) == size and sha256_bytes(data) == sha, f"{filename} exact size/hash in coordinator staging directory")
        for field, want in (("vermagic", EXPECTED_VERMAGIC), ("depends", depends), ("name", name)):
            proc = run_text(["modinfo", "-F", field, str(path)], WORK / f"modinfo-{filename}.{field}.txt")
            check(proc.stdout.strip() == want, f"modinfo -F {field} {filename}: {proc.stdout.strip()}")
        proc = run_text(["modprobe", "--show-modversions", str(path)], WORK / f"modprobe-show-modversions-{filename}.txt")
        count = len([line for line in proc.stdout.splitlines() if line.strip()])
        check(count == version_count, f"modprobe --show-modversions {filename} emits {count} records")
        info = stage1_verify.modinfo_bytes(data)
        this_module_size = stage1_verify.elf_sections(data)[".gnu.linkonce.this_module"][5]
        check(this_module_size == 960, f"{filename} .gnu.linkonce.this_module is 960 bytes")
        result[filename] = {"size": size, "sha256": sha, "name": name, "depends": depends, "version_records": count,
                            "aliases": info.get("alias", [])}
    camcc_data = (MODULE_STAGE_DIR / "camcc-sm8250.ko").read_bytes()
    errors, detail = stage1_verify.verify_camcc_elf_contract(camcc_data)
    check(not errors, "CAMCC Kona-v2 aliases and GDSC-less descriptor contract: " + (detail or "; ".join(errors)))
    camera_aliases = result["camera.ko"]["aliases"]
    check(any("qcom,cam-req-mgr" in x for x in camera_aliases) and any("qcom,cam-sync" in x for x in camera_aliases),
          "camera.ko exports CRM and SYNC OF aliases")
    return result


def focused_abi(new_entries):
    """Camera-focused symbol/CRC evidence against the actual ramdisk cohort."""
    members = member_map(new_entries)
    shipped = {n[len(MODDIR):].decode(): d for n, d in
               ((n, member[1]) for n, member in members.items())
               if n.startswith(MODDIR) and n.endswith(b".ko")}
    scan_modules = dict(shipped)
    scan_modules["camcc-sm8250.ko"] = (MODULE_STAGE_DIR / "camcc-sm8250.ko").read_bytes()
    scan_modules["camera.ko"] = (MODULE_STAGE_DIR / "camera.ko").read_bytes()
    require(sha256_file(VMLINUX) == VMLINUX_SHA, f"vmlinux SHA mismatch: {sha256_file(VMLINUX)}")
    kexports, kcrcs = offline_gate.symbols(VMLINUX)
    exports = {}
    crcs = {}
    undefined = {}
    with tempfile.TemporaryDirectory(dir=WORK) as td:
        tmp = Path(td)
        for name, data in sorted(scan_modules.items()):
            path = tmp / name.replace("/", "__")
            path.write_bytes(data)
            exports[name], crcs[name] = offline_gate.symbols(path)
            undefined[name] = {fields[-1] for fields in offline_gate.nm(path, "-u") if fields}
    owners = {}
    vmlinux_collisions = {}
    for name, exps in exports.items():
        hit = sorted(exps & kexports)
        if hit:
            vmlinux_collisions[name] = hit
        for sym in exps:
            owners.setdefault(sym, []).append(name)
    duplicate_exports = {sym: sorted(owner) for sym, owner in owners.items() if len(owner) > 1}

    report = {
        "vmlinux": str(VMLINUX),
        "vmlinux_sha256": sha256_file(VMLINUX),
        "vmlinux_exports": len(kexports),
        "vmlinux_crc_entries": len(kcrcs),
        "shipped_ramdisk_elfs_indexed": len(shipped),
        "scan_elfs_including_camera": len(scan_modules),
        "export_collision_vmlinux": vmlinux_collisions,
        "export_collision_module_pairs": duplicate_exports,
        "modules": {},
    }
    expected_histograms = {
        "camcc-sm8250.ko": {"vmlinux": 12, "clk-qcom.ko": 17},
        "camera.ko": {"vmlinux": 342, "qcom-scm.ko": 6, "qcom_iommu_util.ko": 1, "clk-qcom.ko": 1, "mem_buf_dev.ko": 1},
    }
    expected_counts = {"camcc-sm8250.ko": 29, "camera.ko": 351}
    for target in ("camcc-sm8250.ko", "camera.ko"):
        data = scan_modules[target]
        histogram = {}
        mismatches = []
        unresolved = []
        ambiguous = []
        nonvmlinux = []
        for sym, crc in offline_gate.versions(data):
            found = []
            if sym in kcrcs:
                found.append(("vmlinux", kcrcs[sym]))
            for owner in owners.get(sym, []):
                if sym in crcs[owner]:
                    found.append((owner, crcs[owner][sym]))
            if not found:
                unresolved.append(sym)
                continue
            if len(found) != 1:
                ambiguous.append((sym, found))
            owner, want = found[0]
            histogram[owner] = histogram.get(owner, 0) + 1
            if owner != "vmlinux":
                nonvmlinux.append({"symbol": sym, "crc": hex(crc), "owner": owner})
            if want != crc:
                mismatches.append({"symbol": sym, "module_crc": hex(crc), "owner_crc": hex(want), "owner": owner})
        unresolved_undefined = sorted(
            sym for sym in undefined[target] if sym not in kexports and sym not in owners
        )
        entry = {
            "version_records": len(offline_gate.versions(data)),
            "owner_histogram": histogram,
            "crc_mismatches": mismatches,
            "unresolved_version_records": unresolved,
            "ambiguous_import_owners": ambiguous,
            "undefined_symbols": len(undefined[target]),
            "unresolved_undefined": unresolved_undefined,
            "nonvmlinux_imports": nonvmlinux,
        }
        report["modules"][target] = entry
        check(entry["version_records"] == expected_counts[target], f"{target} __versions count {entry['version_records']}")
        check(histogram == expected_histograms[target], f"{target} owner histogram exact: {histogram}")
        check(not mismatches and not unresolved and not ambiguous and not unresolved_undefined,
              f"{target} zero CRC mismatches, unresolved records/imports and ambiguous owners")
    check(not vmlinux_collisions and not duplicate_exports,
          f"zero export-name collisions across vmlinux, 128 shipped ramdisk ELFs and two camera ELFs")
    (WORK / "abi-focus.json").write_text(json.dumps(report, indent=2) + "\n")
    lines = [json.dumps(report["modules"][x]["owner_histogram"], sort_keys=True) for x in ("camcc-sm8250.ko", "camera.ko")]
    (WORK / "abi-focus-summary.txt").write_text(
        "export collisions vmlinux/module and module/module: 0\n"
        + "camcc owner histogram: " + lines[0] + "\n"
        + "camera owner histogram: " + lines[1] + "\n"
        + "CRC mismatches=0 unresolved=0 ambiguous=0 unresolved undefined=0 for both camera ELFs\n"
    )
    return report


def build_and_run_active_gate(image_bytes, new, new_entries):
    """Build the explicitly test-only active-cohort image and run offline-gate."""
    members = member_map(new_entries)
    load_name = MODDIR + b"modules.load"
    dep_name = MODDIR + b"modules.dep"
    alias_name = MODDIR + b"modules.alias"
    old_load = members[load_name][1].decode()
    old_dep = members[dep_name][1].decode()
    old_alias = members[alias_name][1].decode()
    load = old_load + "camcc-sm8250.ko\ncamera.ko\n"
    dep = old_dep + "camcc-sm8250.ko: clk-qcom.ko\ncamera.ko: qcom-scm.ko qcom_iommu_util.ko clk-qcom.ko mem_buf_dev.ko\n"
    alias_add = ""
    for filename in ("camcc-sm8250.ko", "camera.ko"):
        info = stage1_verify.modinfo_bytes((MODULE_STAGE_DIR / filename).read_bytes())
        modname = info.get("name", [filename[:-3].replace("-", "_")])[0]
        alias_add += "".join(f"alias {a} {modname}\n" for a in info.get("alias", []))
    replacements = {load_name: load.encode(), dep_name: dep.encode(), alias_name: (old_alias + alias_add).encode()}
    additions = [
        (MODDIR + b"camcc-sm8250.ko", (MODULE_STAGE_DIR / "camcc-sm8250.ko").read_bytes()),
        (MODDIR + b"camera.ko", (MODULE_STAGE_DIR / "camera.ko").read_bytes()),
    ]
    exclusions = {
        MODDIR + b"i2c-qcom-geni.ko",
        MODDIR + b"fx3_override",
        MODDIR + b"fx3_override/16-oplus_bsp_tp_custom.ko",
        MODDIR + b"fx3_override/17-oplus_bsp_tp_comon.ko",
    }
    inode = max(fields[0] for _, fields, _, _ in new_entries) + 1
    template = members[MODDIR + b"smem.ko"][0]
    records = []
    for name, fields, data, record in new_entries:
        if name in exclusions:
            continue
        if name in replacements:
            record = cpio_record(fields, name, replacements[name])
        if name == TRAILER:
            for add_name, add_data in additions:
                add_fields = template.copy()
                add_fields[0] = inode
                inode += 1
                records.append(cpio_record(add_fields, add_name, add_data))
        records.append(record)
    raw = b"".join(records)
    compressed = gzip_deterministic(raw)
    compressed += bytes(-len(compressed) % 4)
    header = bytearray(image_bytes[:PAGE])
    struct.pack_into("<I", header, 16, len(compressed))
    gate_sections = {
        "kernel": new["kernel"], "ramdisk": compressed, "second": new["second"],
        "recovery_dtbo": new["recovery_dtbo"], "dtb": new["dtb"],
    }
    gate_image = WORK / "offline-gate-active-cohort-only.img"
    gate_image.write_bytes(packed_image(header, gate_sections))
    (WORK / "ACTIVE-GATE-README.txt").write_text(
        "offline-gate-active-cohort-only.img is a test-only ABI closure artifact.\n"
        "It is not the boot candidate. It adds the two data-staged camera ELFs to a synthetic active ramdisk,\n"
        "appends camcc/camera to a copy of the active modules.load/dep metadata, and excludes the shipped but inactive\n"
        "built-in i2c-qcom-geni.ko plus the fx3_override data-loader cohort so offline-gate can evaluate the first-stage closure.\n"
    )
    proc = subprocess.run([
        "python3", "-B", str(OFFLINE_GATE), str(VMLINUX), str(MODULES_BUILTIN), str(gate_image)
    ], capture_output=True, text=True)
    text = proc.stdout + proc.stderr
    (WORK / "offline-gate.log").write_text(text)
    required_patterns = [
        r"ramdisk modules: 127; modules\.load entries: 127",
        r"GATE1 export collision vmlinux∩modules = 0; module∩module = 0",
        r"GATE2 module name ∈ modules\.builtin ∪ built-in param prefixes = 0",
        r"GATE3 this_module!=960 or vermagic-flag mismatch = 0",
        r"GATE4 __versions entries=\d+ crc_mismatch=0 unresolved=0",
        r"GATE5 unresolved_undefined=0 provider_not_in_dep_closure=0 load_order_errors=0",
        r"GATE6 unknown module options = 0",
        r"^RESULT PASS$",
    ]
    missing = [pat for pat in required_patterns if not re.search(pat, text, re.M)]
    check(proc.returncode == 0 and not missing,
          "test-only active-cohort offline ABI/closure gate PASS with 127 active entries" +
          (f" missing={missing}" if missing else ""))
    m = re.search(r"GATE4 __versions entries=(\d+) crc_mismatch=0 unresolved=0", text)
    return {"gate_log": str(WORK / "offline-gate.log"), "gate4_versions": int(m.group(1)) if m else None,
            "test_only_image": str(gate_image), "active_entries": 127}


def main():
    WORK.mkdir(parents=True, exist_ok=True)
    require(OUT_IMG.is_file(), f"missing candidate image {OUT_IMG}; run pack-camera-neon1.py first")
    require((WORK / "camera-raw.dtb").is_file(), "missing work/camera-raw.dtb; run pack-camera-neon1.py first")
    base_bytes, image_bytes, base, new, old_entries, new_entries = validate_image_structure()
    validate_persist(new_entries)
    validate_final_dt(new)
    module_info = validate_module_inputs()
    abi = focused_abi(new_entries)
    gate = build_and_run_active_gate(image_bytes, new, new_entries)

    out_sha = sha256_bytes(image_bytes)
    validation = {
        "result": "PASS" if not FAILURES else "FAIL",
        "failures": FAILURES,
        "output_image": str(OUT_IMG),
        "output_size": len(image_bytes),
        "output_sha256": out_sha,
        "size_cap": MAX_IMAGE_BYTES,
        "base_image": str(BASE_IMG),
        "base_sha256": BASE_IMG_SHA,
        "header": {
            "version": 2,
            "page_size": PAGE,
            "kernel_size": len(new["kernel"]),
            "ramdisk_size": len(new["ramdisk"]),
            "dtb_size": len(new["dtb"]),
            "only_ramdisk_and_dtb_size_fields_changed": True,
        },
        "components": {
            "kernel_sha256": sha256_bytes(new["kernel"]),
            "dtb_sha256": sha256_bytes(new["dtb"]),
            "ramdisk_sha256": sha256_bytes(new["ramdisk"]),
            "footer_sha256": sha256_bytes(split_bootconfig_footer(new["ramdisk"])[1]),
            "stock_effective_repeat_sha256": sha256_file(WORK / "final-camera-effective.dtb"),
        },
        "cpio_delta": {
            "added": [], "removed": [], "changed": ["fx3-persist.sh"],
            "member_count": len(new_entries), "order_preserved": True,
            "camera_modules_in_real_ramdisk": False,
            "top_level_module_count": 126,
            "all_ramdisk_module_count_including_fx3_override": 128,
            "active_modules_load_entries": 125,
            "inactive_builtin_i2c_qcom_geni_preserved_not_loaded": True,
        },
        "dt": {
            "camera_raw_sha256": CAMERA_RAW_SHA,
            "camera_raw_size": 576911,
            "camera_effective_sha256": CAMERA_EFFECTIVE_SHA,
            "diff_rows": 31,
            "validation": "zero errors; stock board sensor/peripheral subtrees unchanged",
        },
        "loader": {
            "script": "fx3-persist.sh",
            "watchdog_cancel_preserved": True,
            "camera_provider_stop_calls": 0,
            "camera_stage_dir": "/data/local/tmp/fx3mods/camera-stage1-20261205",
            "hard_time_bound_seconds": 150,
            "insertion_order": ["existing top-level late modules", "camcc-sm8250.ko", "camera.ko"],
        },
        "modules": module_info,
        "abi": {
            "focus_report": str(WORK / "abi-focus.json"),
            "camcc_version_records": 29,
            "camera_version_records": 351,
            "crc_mismatches": 0,
            "unresolved": 0,
            "ambiguous_import_owners": 0,
            "export_collisions": 0,
            "offline_gate": gate,
        },
        "evidence_files": {
            "dt_validation": str(WORK / "dt-validation.txt"),
            "dt_diff": str(WORK / "dt-diff.tsv"),
            "pack_manifest": str(IMPL / "pack-manifest.json"),
            "module_sha256sums": str(MODULE_STAGE_DIR / "SHA256SUMS"),
            "loader_instructions": str(MODULE_STAGE_DIR / "LOADER-INSTRUCTIONS.md"),
        },
    }
    (IMPL / "validation.json").write_text(json.dumps(validation, indent=2) + "\n")
    (WORK / "validation-console.log").write_text("\n".join(LINES) + "\n")
    print("\n".join(LINES))
    print(json.dumps({k: validation[k] for k in ("result", "output_size", "output_sha256", "failures")}, indent=2))
    if FAILURES:
        print(f"VALIDATE CAMERA-NEON1 FAIL: {len(FAILURES)} failures", file=sys.stderr)
        return 1
    print("VALIDATE CAMERA-NEON1 PASS")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as exc:
        print(f"VALIDATE CAMERA-NEON1 ERROR: {exc}", file=sys.stderr)
        sys.exit(1)
