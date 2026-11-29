#!/usr/bin/env python3
"""Build the offline GPIO28..31/40..43 reserved-range diagnostic package.

All immutable inputs are read from source/input inside this task directory.
The script performs no device I/O. It edits only the candidate output tree.
"""
from __future__ import annotations

import gzip
import hashlib
import importlib.util
import json
import os
import re
import shutil
import struct
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
INPUT = ROOT / "source/input"
TOOLS = ROOT / "source/tools"
OUT = ROOT / "candidate/arm-a-tlmm-reserved-ranges"
DT_AUDITOR = ROOT / "source/audit_effective_dt.py"
CLANG = Path("/home/bruce/kernel_build/oneplus11_a16/kernel_platform/prebuilts/clang/host/linux-x86/clang-r450784e/bin/clang")
CLANG_SHA256 = "41131b03d674645836c23635a7e2ae478bd869b3b3da98204365c06610ec5438"
TARGET_RANGES = [(28, 4), (40, 4)]
TARGET_OFFSETS = {28, 29, 30, 31, 40, 41, 42, 43}
EXPECTED = {
    "v30h-kernel.Image": "0ff4cfba48ec933b9aa5683a3ccd0240e0f1640ea1cd1c544fc261e29448de0d",
    "v30h-dtb-v3e.dtb": "7a91c9a188d7b48650a00ca44aa5a1b51b41ad0728053a9ccd57de15e391ed55",
    "v30h-cmdline.txt": "91fce6a370f0f8d4cba3a7685c3db05a90fae7554498a9d4e19c3024914b1e27",
    "v30h-A-control.img": "c2694cb5f1eb1fabe7c75f927726866cfe464200f53160b216911ae2f98ff146",
    "stock-dtbo.0": "568bfdda1182c544dff3c6b3d5f1aeed0c75210b4c59b5435527c967792c1cf6",
}


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha_file(path: Path) -> str:
    return sha(path.read_bytes())


def run(cmd: list[str], *, log: Path | None = None, cwd: Path = ROOT) -> str:
    env = os.environ.copy()
    env["LD_LIBRARY_PATH"] = str(TOOLS) + (os.pathsep + env["LD_LIBRARY_PATH"] if env.get("LD_LIBRARY_PATH") else "")
    proc = subprocess.run(cmd, cwd=cwd, env=env, capture_output=True, text=True, check=False)
    if log:
        log.write_text(proc.stdout + proc.stderr)
    if proc.returncode:
        raise RuntimeError(f"command rc={proc.returncode}: {' '.join(cmd)}\n{proc.stderr}")
    return proc.stdout


def p4(data: bytes) -> bytes:
    return data + b"\0" * ((4 - len(data) % 4) % 4)


def parse_newc(data: bytes) -> list[tuple[str, list[int], bytes]]:
    records: list[tuple[str, list[int], bytes]] = []
    off = 0
    while off + 110 <= len(data):
        header = data[off:off + 110]
        if header[:6] != b"070701":
            raise ValueError(f"invalid newc magic at {off}")
        fields = [int(header[6 + i * 8:14 + i * 8], 16) for i in range(13)]
        size, name_size = fields[6], fields[11]
        name_start = off + 110
        name = data[name_start:name_start + name_size - 1].decode()
        payload_start = (name_start + name_size + 3) & ~3
        end = payload_start + size
        if end > len(data):
            raise ValueError(f"truncated CPIO entry {name}")
        payload = data[payload_start:end]
        off = (end + 3) & ~3
        if name == "TRAILER!!!":
            if off != len(data):
                tail = data[off:]
                if any(tail):
                    raise ValueError("nonzero bytes after CPIO trailer")
            return records
        records.append((name, fields, payload))
    raise ValueError("newc archive has no TRAILER!!!")


def build_newc(records: list[tuple[str, list[int], bytes]]) -> bytes:
    out = bytearray()
    for ino, (name, old_fields, payload) in enumerate(records, 1):
        fields = list(old_fields)
        fields[0] = ino
        fields[4] = 1
        fields[5] = 0
        fields[6] = len(payload)
        fields[11] = len(name.encode()) + 1
        fields[12] = 0
        header = ("070701" + "".join(f"{value:08x}" for value in fields)).encode()
        out += p4(header + name.encode() + b"\0")
        out += p4(payload)
    trailer = "TRAILER!!!"
    fields = [0, 0, 0, 0, 1, 0, 0, 0, 0, 0, 0, len(trailer) + 1, 0]
    out += p4(("070701" + "".join(f"{value:08x}" for value in fields)).encode() + trailer.encode() + b"\0")
    return bytes(out)


def props_from_dts(dts: str, node_path: str) -> dict[str, str]:
    lines = dts.splitlines()
    current = []
    props: dict[str, str] = {}
    depth = 0
    found = False
    for line in lines:
        s = line.strip()
        if not found and s == "pinctrl@f000000 {" and "\t\t" in line:
            found = True
            depth = 1
            continue
        if not found:
            continue
        if depth == 1:
            m = re.match(r"\s*([\w,#+?.-]+)\s*=\s*(.*?)\s*;\s*$", line)
            if m:
                props[m.group(1)] = m.group(2)
        if s.endswith("{"):
            depth += 1
        elif s == "};":
            depth -= 1
            if depth == 0:
                return props
    if not found:
        raise ValueError(f"DT node {node_path} not found")
    raise ValueError(f"unterminated node {node_path}")


def dtbo_entry_from_image(data: bytes) -> tuple[dict[str, object], bytes]:
    magic, total, header_size, entry_size, count, entries_offset, page_size, version = struct.unpack_from(">8I", data, 0)
    if magic != 0xD7B7AB1E or count != 1 or entry_size != 32 or entries_offset != header_size:
        raise ValueError("unexpected stock DTBO table header")
    dt_size, dt_offset, entry_id, rev, c0, c1, c2, c3 = struct.unpack_from(">8I", data, entries_offset)
    blob = data[dt_offset:dt_offset + dt_size]
    if len(blob) != dt_size:
        raise ValueError("truncated stock DTBO entry")
    return ({"magic": hex(magic), "total_size": total, "header_size": header_size,
             "entry_size": entry_size, "entry_count": count, "entries_offset": entries_offset,
             "page_size": page_size, "version": version,
             "entry0": {"dt_size": dt_size, "dt_offset": dt_offset, "id": entry_id,
                        "rev": rev, "custom": [c0, c1, c2, c3]}}, blob)


def main() -> None:
    if OUT.exists() and any(OUT.iterdir()):
        raise SystemExit(f"candidate output already exists and is non-empty: {OUT}")
    OUT.mkdir(parents=True, exist_ok=True)
    for name, expected in EXPECTED.items():
        actual = sha_file(INPUT / name)
        if actual != expected:
            raise SystemExit(f"pinned input hash mismatch for {name}: {actual}")

    dtbo_table, dtbo_blob = dtbo_entry_from_image((INPUT / "dtbo.img").read_bytes())
    if dtbo_blob != (INPUT / "stock-dtbo.0").read_bytes():
        raise SystemExit("the extracted stock DTBO differs from dtbo.img entry 0")
    if dtbo_blob != (INPUT / "dtbo.0-recorded").read_bytes():
        raise SystemExit("extracted dtbo.img entry 0 differs from archived dtbo.0")

    if sha_file(CLANG) != CLANG_SHA256:
        raise SystemExit("AArch64 clang executable hash differs from the pinned compiler")

    dtc = str(TOOLS / "dtc")
    ufdt = str(TOOLS / "ufdt_apply_overlay")
    base_dts = OUT / "v30h-base.dts"
    run([dtc, "-I", "dtb", "-O", "dts", "-o", str(base_dts), str(INPUT / "v30h-dtb-v3e.dtb")],
        log=OUT / "dtc-base-decompile.log")
    before = base_dts.read_text()
    anchor = "\t\tpinctrl@f000000 {\n"
    if before.count(anchor) != 1:
        raise ValueError(f"expected unique target TLMM anchor, found {before.count(anchor)}")
    if "gpio-reserved-ranges" in props_from_dts(before, "/soc/pinctrl@f000000"):
        raise ValueError("base DT already has gpio-reserved-ranges; refusing to replace it")
    inserted = anchor + "\t\t\tgpio-reserved-ranges = <28 4>, <40 4>;\n"
    edited = before.replace(anchor, inserted, 1)
    base_dts.write_text(edited)
    (OUT / "v30h-base.dts.patch").write_text(
        "--- v30h-base.dts\n+++ candidate-base.dts\n@@ /soc/pinctrl@f000000 @@\n"
        "+\t\t\tgpio-reserved-ranges = <28 4>, <40 4>;\n"
    )
    candidate_dtb = OUT / "candidate-base.dtb"
    run([dtc, "-I", "dts", "-O", "dtb", "-o", str(candidate_dtb), str(base_dts)],
        log=OUT / "dtc-candidate-compile.log")
    base_roundtrip_dts = OUT / "candidate-base-roundtrip.dts"
    run([dtc, "-I", "dtb", "-O", "dts", "-o", str(base_roundtrip_dts), str(candidate_dtb)],
        log=OUT / "dtc-candidate-decompile.log")
    base_props = props_from_dts(base_roundtrip_dts.read_text(), "/soc/pinctrl@f000000")
    base_vals = [int(x, 0) for x in re.findall(r"0x[0-9a-fA-F]+|\b\d+\b", base_props.get("gpio-reserved-ranges", ""))]
    if base_vals != [28, 4, 40, 4]:
        raise SystemExit(f"candidate base mask readback mismatch: {base_vals}")

    merged = OUT / "candidate-effective-base-plus-stock-dtbo.dtb"
    run([ufdt, str(candidate_dtb), str(INPUT / "stock-dtbo.0"), str(merged)],
        log=OUT / "ufdt-candidate-overlay.log")
    merged_dts = OUT / "candidate-effective-base-plus-stock-dtbo.dts"
    run([dtc, "-I", "dtb", "-O", "dts", "-o", str(merged_dts), str(merged)],
        log=OUT / "dtc-effective-decompile.log")
    merged_props = props_from_dts(merged_dts.read_text(), "/soc/pinctrl@f000000")
    merged_vals = [int(x, 0) for x in re.findall(r"0x[0-9a-fA-F]+|\b\d+\b", merged_props.get("gpio-reserved-ranges", ""))]
    if merged_vals != [28, 4, 40, 4]:
        raise SystemExit(f"stock overlay changed candidate mask: {merged_vals}")

    base_merged = OUT / "v30h-effective-base-plus-stock-dtbo.dtb"
    run([ufdt, str(INPUT / "v30h-dtb-v3e.dtb"), str(INPUT / "stock-dtbo.0"), str(base_merged)],
        log=OUT / "ufdt-base-overlay.log")
    base_merged_dts = OUT / "v30h-effective-base-plus-stock-dtbo.dts"
    run([dtc, "-I", "dtb", "-O", "dts", "-o", str(base_merged_dts), str(base_merged)],
        log=OUT / "dtc-base-effective-decompile.log")
    base_merged_props = props_from_dts(base_merged_dts.read_text(), "/soc/pinctrl@f000000")
    if "gpio-reserved-ranges" in base_merged_props:
        raise SystemExit("v30h base effective tree unexpectedly has gpio-reserved-ranges")

    audits = {}
    for label, dts_path in (("base", base_merged_dts), ("candidate", merged_dts)):
        run([sys.executable, str(DT_AUDITOR), str(dts_path)], log=OUT / f"{label}-dt-audit-run.log")
        report_path = dts_path.with_suffix(".gpio-consumer-audit.json")
        report = json.loads(report_path.read_text())
        target_refs = report["enabled_consumer_references"]
        unresolved = report["unresolved"]
        if target_refs or unresolved:
            raise SystemExit(f"{label} effective DT has enabled target consumers or unresolved target references")
        audits[label] = report
        shutil.copy2(report_path, OUT / f"{label}-gpio-consumer-audit.json")
    for label in ("base", "candidate"):
        a = audits[label]
        if len(a["tlmm_gpio_specifiers"]) == 0 or len(a["tlmm_interrupt_specifiers"]) == 0:
            raise SystemExit(f"{label} effective DT audit did not traverse TLMM GPIO and interrupt consumers")
    target_pin_refs = [x for x in audits["candidate"]["disabled_consumer_references"] if x["property"].startswith("pinctrl-")]
    if len(target_pin_refs) != 60 or any(x["consumer_enabled"] for x in target_pin_refs):
        raise SystemExit(f"unexpected disabled pinctrl reference set: {len(target_pin_refs)}")

    # Parameter string is the only init source edit: all 181 offsets are in the
    # real-read window; the skip and force-input ranges are empty.
    old_params = "fx3_diag_skip_direction=-1 fx3_diag_real_direction_first=0 fx3_diag_real_direction_last=22 fx3_diag_force_input_first=23 fx3_diag_force_input_last=45 fx3_diag_skip_range_first=0 fx3_diag_skip_range_last=-1 fx3_diag_trace_direction=1"
    new_params = "fx3_diag_skip_direction=-1 fx3_diag_real_direction_first=0 fx3_diag_real_direction_last=1000000 fx3_diag_force_input_first=0 fx3_diag_force_input_last=-1 fx3_diag_skip_range_first=0 fx3_diag_skip_range_last=-1 fx3_diag_trace_direction=1"
    init_source = (INPUT / "v30h-A-init_kexecfull.c").read_text()
    if init_source.count(old_params) != 1:
        raise SystemExit("v30h init source parameters differ from expected successful A control")
    init_source = init_source.replace(old_params, new_params, 1)
    (OUT / "init_kexecfull.c").write_text(init_source)
    clang_version = run([str(CLANG), "--version"])
    (OUT / "clang-version.txt").write_text(clang_version)
    init_bin = OUT / "init_kexecfull"
    run([str(CLANG), "--target=aarch64-linux-gnu", "-fuse-ld=lld", "-nostdlib", "-static",
         "-fno-pie", "-Wl,-e,_start", "-Wl,--build-id=none", "-O2", "-o", str(init_bin),
         str(OUT / "init_kexecfull.c")], log=OUT / "init-compile.log")

    baseline_records = parse_newc((INPUT / "v30h-A-initramfs-kcap.cpio").read_bytes())
    if sum(name == "init" for name, _, _ in baseline_records) != 1:
        raise SystemExit("baseline CPIO must contain exactly one init")
    new_records = [(name, fields, init_bin.read_bytes() if name == "init" else payload)
                   for name, fields, payload in baseline_records]
    cpio = build_newc(new_records)
    (OUT / "initramfs-kcap.cpio").write_bytes(cpio)
    cpio_gz = gzip.compress(cpio, compresslevel=9, mtime=0)
    (OUT / "initramfs-kcap.cpio.gz").write_bytes(cpio_gz)

    before_records = {name: (fields, payload) for name, fields, payload in baseline_records}
    after_records = {name: (fields, payload) for name, fields, payload in parse_newc(cpio)}
    if before_records.keys() != after_records.keys():
        raise SystemExit("CPIO member names changed")
    changed = []
    record_details = []
    for name in before_records:
        bf, bp = before_records[name]
        af, ap = after_records[name]
        field_delta = [i for i, (x, y) in enumerate(zip(bf, af)) if x != y]
        payload_changed = bp != ap
        if field_delta or payload_changed:
            changed.append(name)
        if name != "init" and (field_delta or payload_changed):
            raise SystemExit(f"unexpected CPIO change outside init: {name}; fields {field_delta}")
        if name == "init" and field_delta not in ([], [6]):
            raise SystemExit(f"unexpected init metadata changes: {field_delta}")
        record_details.append({"name": name, "baseline_size": len(bp), "candidate_size": len(ap),
                               "baseline_sha256": sha(bp), "candidate_sha256": sha(ap),
                               "payload_changed": payload_changed, "changed_header_fields": field_delta,
                               "mode_before": bf[1], "mode_after": af[1], "uid_before": bf[2], "uid_after": af[2],
                               "gid_before": bf[3], "gid_after": af[3]})
    if changed != ["init"]:
        raise SystemExit(f"actual CPIO changed entries are not exactly init: {changed}")
    (OUT / "cpio-entry-diff.json").write_text(json.dumps({"entry_count": len(new_records),
        "changed_entries": changed, "records": record_details}, indent=2, sort_keys=True) + "\n")
    (OUT / "cpio-entry-diff.txt").write_text("changed entry payload/header record: init only\n"
        "all other record names, metadata fields, and payloads match the v30h A control\n")

    packer = TOOLS / "pack_boot.py"
    candidate_cmdline = INPUT / "v30h-cmdline.txt"
    run([sys.executable, str(packer), str(OUT / "usb-cascade-repair.img"),
         str(INPUT / "v30h-kernel.Image"), str(OUT / "initramfs-kcap.cpio.gz"),
         str(candidate_dtb), candidate_cmdline.read_text()], log=OUT / "pack-boot.log")
    unpack_dir = OUT / "bootv2-readback"
    unpack_dir.mkdir()
    info = run([sys.executable, str(TOOLS / "unpack_bootimg.py"), "--boot_img",
                str(OUT / "usb-cascade-repair.img"), "--out", str(unpack_dir), "--format", "info"],
               log=OUT / "bootv2-unpack-info.txt")
    unpacked = {"kernel": unpack_dir / "kernel", "ramdisk": unpack_dir / "ramdisk", "dtb": unpack_dir / "dtb"}
    expected_parts = {"kernel": INPUT / "v30h-kernel.Image", "ramdisk": OUT / "initramfs-kcap.cpio.gz", "dtb": candidate_dtb}
    for key in unpacked:
        if not unpacked[key].is_file() or unpacked[key].read_bytes() != expected_parts[key].read_bytes():
            raise SystemExit(f"boot-v2 readback component mismatch: {key}")
    image_bytes = (OUT / "usb-cascade-repair.img").read_bytes()
    header_size = 1660
    page_size = 4096
    fields = struct.unpack_from("<10I", image_bytes, 8)
    kernel_size, kernel_addr, ramdisk_size, ramdisk_addr, second_size, second_addr, tags_addr, page, header_version, os_version = fields
    dtb_size = struct.unpack_from("<I", image_bytes, 1648)[0]
    cmdline_bytes = candidate_cmdline.read_bytes()
    if header_version != 2 or page != 4096 or kernel_size != len(expected_parts["kernel"].read_bytes()) or ramdisk_size != len(expected_parts["ramdisk"].read_bytes()) or dtb_size != len(expected_parts["dtb"].read_bytes()):
        raise SystemExit("boot-v2 header readback mismatch")
    if len(cmdline_bytes) > 1535:
        raise SystemExit("candidate cmdline exceeds boot-v2 capacity")
    (OUT / "bootv2-readback.json").write_text(json.dumps({"component_readback":"PASS",
        "header_version":header_version,"page_size":page,"kernel_bytes":kernel_size,
        "ramdisk_bytes":ramdisk_size,"dtb_bytes":dtb_size,"cmdline_bytes":len(cmdline_bytes),
        "kernel_sha256":sha_file(unpacked["kernel"]),"ramdisk_gzip_sha256":sha_file(unpacked["ramdisk"]),
        "dtb_sha256":sha_file(unpacked["dtb"]),"cmdline_sha256":sha(cmdline_bytes),
        "boot_image_sha256":sha_file(OUT / "usb-cascade-repair.img"),
        "header_fields":{"kernel_addr":kernel_addr,"ramdisk_addr":ramdisk_addr,"second_size":second_size,
                         "second_addr":second_addr,"tags_addr":tags_addr,"os_version":os_version}},
        indent=2, sort_keys=True) + "\n")

    abi_script = TOOLS / "audit_module_abi.py"
    abi_report = OUT / "module-abi-audit.json"
    run([sys.executable, str(abi_script), str(OUT / "initramfs-kcap.cpio.gz"),
         "--kernel-image", str(INPUT / "v30h-kernel.Image"),
         "--kernel-symvers", str(INPUT / "kernel-Module.symvers"),
         "--peer-symvers", str(INPUT / "peer-Module.symvers"), "--report", str(abi_report)],
        log=OUT / "module-abi-audit-run.log")
    abi = json.loads(abi_report.read_text())
    if abi["module_count"] != 24 or abi["total_imports"] != 1057 or not abi["all_import_crcs_match"] or abi["mismatches"] or abi["untracked_imports"]:
        raise SystemExit("packed-module CRC audit failed expected 24 module / 1057 import contract")

    packed = {name: payload for name, _, payload in new_records if name.startswith("modules/") and name.endswith(".ko")}
    module_dir = OUT / "packed-module-evidence"
    module_dir.mkdir()
    for name in ("modules/pinctrl-msm.ko", "modules/pinctrl-kona.ko"):
        path = module_dir / Path(name).name
        path.write_bytes(packed[name])
        if sha_file(path) != json.loads((INPUT / "v30h-diagnostic-manifest.json").read_text())["diagnostic_module_hashes"][name]:
            raise SystemExit(f"packed diagnostic module hash mismatch: {name}")
        run(["readelf", "-h", str(path)], log=module_dir / f"{path.name}.elf-header.txt")
    (module_dir / "pinctrl-msm.modinfo.txt").write_text(run(["modinfo", "-F", "parm", str(module_dir / "pinctrl-msm.ko")]))

    baseline_mask_dtb = INPUT / "v30h-dtb-v3e.dtb"
    baseline_effective_hash = sha_file(base_merged)
    candidate_effective_hash = sha_file(merged)
    dtbo_evidence = {"selection":"stock dtbo.img entry 0; androidboot.dtbo_idx=0 in frozen cmdline",
        "dtbo_table":dtbo_table,"dtbo_img_sha256":sha_file(INPUT / "dtbo.img"),
        "dtbo_entry_sha256":sha(dtbo_blob),"dtbo_entry_matches_recorded_dtbo0":True,
        "base_dtb_before_sha256":sha_file(baseline_mask_dtb),
        "base_effective_before_sha256":baseline_effective_hash,
        "base_dtb_candidate_sha256":sha_file(candidate_dtb),
        "effective_candidate_after_stock_overlay_sha256":candidate_effective_hash,
        "tlmm_node":"/soc/pinctrl@f000000","tlmm_phandle":merged_props.get("phandle"),
        "gpio_reserve_cells_before":None,"gpio_reserve_cells_candidate_base":[28,4,40,4],
        "gpio_reserve_cells_candidate_after_overlay":merged_vals,
        "overlay_preserved_candidate_mask":merged_vals == [28,4,40,4]}
    (OUT / "dtbo-merge-evidence.json").write_text(json.dumps(dtbo_evidence,indent=2,sort_keys=True)+"\n")

    manifest = {"classification":"offline static candidate; device readiness blocked pending exact frozen core-source binding and main review",
        "device_operation_performed":False,"changes_vs_v30h_A":{"init":"diagnostic parameters only",
        "base_DTB":"gpio-reserved-ranges = <28 4>, <40 4>","CPIO_changed_entries":changed,
        "kernel_Image":"byte-identical","cmdline":"byte-identical","modules":"all byte-identical"},
        "target_gpio_offsets":sorted(TARGET_OFFSETS),"expected_gpio_lines":181,"expected_invalid_lines":8,
        "expected_valid_get_direction_callbacks":173,"expected_valid_offsets":[x for x in range(181) if x not in TARGET_OFFSETS],
        "module_diagnostic_parameters":{"fx3_diag_skip_direction":-1,"fx3_diag_real_direction_first":0,
        "fx3_diag_real_direction_last":1000000,"fx3_diag_force_input_first":0,"fx3_diag_force_input_last":-1,
        "fx3_diag_skip_range_first":0,"fx3_diag_skip_range_last":-1,"fx3_diag_trace_direction":1},
        "boot_image_sha256":sha_file(OUT / "usb-cascade-repair.img"),
        "candidate_base_dtb_sha256":sha_file(candidate_dtb),"candidate_ramdisk_cpio_sha256":sha(cpio),
        "candidate_ramdisk_gzip_sha256":sha(cpio_gz),"module_count":abi["module_count"],
        "module_import_count":abi["total_imports"],"module_crc_audit":"PASS"}
    (OUT / "candidate-manifest.json").write_text(json.dumps(manifest,indent=2,sort_keys=True)+"\n")
    print(json.dumps({"candidate":str(OUT),"boot_image_sha256":manifest["boot_image_sha256"],
        "dtb_sha256":manifest["candidate_base_dtb_sha256"],"cpio_changed":changed,
        "abi_modules":abi["module_count"],"abi_imports":abi["total_imports"],
        "dtbo_preserved_mask":dtbo_evidence["overlay_preserved_candidate_mask"],
        "enabled_target_consumers":len(audits["candidate"]["enabled_consumer_references"]),
        "disabled_target_consumer_records":len(audits["candidate"]["disabled_consumer_references"])},indent=2))


if __name__ == "__main__":
    main()
