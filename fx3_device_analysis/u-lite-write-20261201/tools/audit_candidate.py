#!/usr/bin/env python3
"""Static/package audit for the offline U-lite candidate; never accesses devices."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import re
import struct
import sys

TASK = Path(__file__).resolve().parents[1]
ROOT = TASK.parents[1]
BASE = ROOT / "fx3_device_analysis/phase2-ufs-e2c-20261130/candidate"
OUT = TASK / "candidate"
PAGE_OFF = 0x03FFF000
PAGE_SIZE = 4096
IMAGE_SIZE = 67_108_864


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def require(checks: dict[str, bool], key: str, condition: bool) -> None:
    checks[key] = bool(condition)
    if not condition:
        raise SystemExit(f"audit failed: {key}")


def parse_boot(blob: bytes) -> dict:
    if blob[:8] != b"ANDROID!":
        raise ValueError("bad Android boot magic")
    kernel_size, kernel_addr, ramdisk_size, ramdisk_addr = struct.unpack_from("<IIII", blob, 8)
    page = struct.unpack_from("<I", blob, 36)[0]
    header_version = struct.unpack_from("<I", blob, 40)[0]
    dtb_size = struct.unpack_from("<I", blob, 1648)[0]
    pad = lambda n: (n + page - 1) // page * page
    ko = page
    ro = ko + pad(kernel_size)
    do = ro + pad(ramdisk_size)
    return {
        "kernel": blob[ko:ko + kernel_size],
        "ramdisk": blob[ro:ro + ramdisk_size],
        "dtb": blob[do:do + dtb_size],
        "cmdline": blob[64:576].split(b"\0", 1)[0],
        "page": page, "header_version": header_version,
    }


def parse_newc(data: bytes) -> list[dict]:
    rows = []
    off = 0
    while off + 110 <= len(data):
        h = data[off:off + 110]
        if h[:6] != b"070701":
            raise ValueError(f"bad newc magic at {off}")
        fields = [int(h[6 + i * 8:14 + i * 8], 16) for i in range(13)]
        namesz, size = fields[11], fields[6]
        no = off + 110
        name = data[no:no + namesz - 1].decode("utf-8")
        fo = (no + namesz + 3) & ~3
        end = fo + size
        rows.append({"name": name, "fields": fields, "data": data[fo:end]})
        if name == "TRAILER!!!":
            return rows
        off = (end + 3) & ~3
    raise ValueError("newc trailer missing")


def main() -> int:
    checks: dict[str, bool] = {}
    image = (OUT / "phase2-ufs-u-lite.img").read_bytes()
    base_image = (BASE / "phase2-ufs-e2c.img").read_bytes()
    source = (OUT / "init_kexecfull.c").read_text(encoding="ascii")
    base_source = (TASK / "build/init_kexecfull.e2c-base.c").read_text(encoding="ascii")
    helper = source.split("/* U-lite one-page probe.", 1)[1].split(
        "static int adb_dev_exec", 1)[0]

    require(checks, "base_image_sha256_pinned",
            sha(base_image) == "48ea0ccb5564e572c5438b8dbcd11c3ef3d248a416c5e0a3c2e5f3c1d5be156f")
    provenance = json.loads((TASK / "build/provenance.json").read_text())
    require(checks, "firststage_clockfix_inputs_pinned",
            provenance.get("pinned_firststage_clockfix_inputs") == {
                "firststage_image": "b05aa1fd15c1e8040c946533dae900a10b178aecfde8ee346ac644d54ab89859",
                "firststage_cpio": "a284878885f08ebb25ec2997c021adfa84f0011c5a7fb17baff526eb60f8a7b7",
                "firststage_init_source": "e0665c5607a7617e3df50ecc77adc4c7dbc29a1b583437ef6ac2ddc161ff07f6",
                "clockfix_image": "c501ac046fc191f35dcc15865d1530641ce478cf20bbbf62e3c14e34a9c9cd25",
                "clockfix_dtb": "76686b73d53d0820764db9fabea657c5cf82be22fa9be2ab33d65176d200a07b",
            })
    require(checks, "e2c_reference_docs_copied_and_pinned",
            all((TASK / "build/e2c-reference" / name).is_file() and
                sha((TASK / "build/e2c-reference" / name).read_bytes()) == digest
                for name, digest in {
                    "REBUILD.md": "e97adc4b52695386932ae81610818a53ad78f42ef178da8522621ff4cb139a44",
                    "tools/build.py": "712cfdd3e35225a3f457b9a280e3ec0937a357bc0025b2b505c1c390d9f78ff9",
                    "tools/audit.py": "0d55f6cf16fd63f5f360a45a48f7803740a9736b9ec0ed50c6545233be26b6ab",
                }.items()))
    preimage = (TASK / "build/preimage-582c8d11.img").read_bytes()
    require(checks, "preimage_exact_64mib_and_hash_pinned",
            len(preimage) == IMAGE_SIZE and
            sha(preimage) == "582c8d1121fb83de0c632619e6c13527214b579d7c20437ad66ea2a1151c66f8")
    old_page = (OUT / "old_page.bin").read_bytes()
    new_page = (OUT / "new_page.bin").read_bytes()
    require(checks, "page_files_are_4096_bytes",
            len(old_page) == PAGE_SIZE and len(new_page) == PAGE_SIZE)
    require(checks, "old_page_matches_preimage_slice",
            old_page == preimage[PAGE_OFF:PAGE_OFF + PAGE_SIZE])
    require(checks, "old_and_new_page_arrays_embedded",
            "static const unsigned char uprobe_old_page[UPROBE_PAGE_SIZE]" in helper and
            "static const unsigned char uprobe_new_page[UPROBE_PAGE_SIZE]" in helper)

    def embedded_array(name: str) -> bytes:
        match = re.search(
            rf"static const unsigned char {name}\[UPROBE_PAGE_SIZE\] = \{{(.*?)\}};",
            helper, re.S)
        if not match:
            return b""
        return bytes(int(x, 16) for x in re.findall(r"0x([0-9a-fA-F]{2})", match.group(1)))

    require(checks, "embedded_arrays_match_page_artifacts",
            embedded_array("uprobe_old_page") == old_page and
            embedded_array("uprobe_new_page") == new_page)

    # Exactly one added syscall site can write a block page, with fixed range.
    pwrite_sites = re.findall(r"sc4\(UPROBE_SYS_pwrite64\s*,[^;]+;", helper)
    require(checks, "exactly_one_pwrite_site", len(pwrite_sites) == 1)
    require(checks, "exactly_one_pwrite_site_in_complete_init",
            len(re.findall(r"sc4\(UPROBE_SYS_pwrite64\s*,", source)) == 1 and
            "pwrite64" not in base_source)
    require(checks, "pwrite_fixed_4096_at_03fff000",
            "UPROBE_PAGE_SIZE, UPROBE_OFFSET" in pwrite_sites[0] and
            "#define UPROBE_PAGE_SIZE 4096" in helper and
            "#define UPROBE_OFFSET 0x03fff000" in helper)
    require(checks, "fixed_write_inside_64mib_tail",
            PAGE_OFF + PAGE_SIZE == IMAGE_SIZE)
    require(checks, "added_helper_has_no_mount_format_or_other_write_syscall",
            not any(token in helper for token in (
                "SYS_mount", "SYS_finit_module", "SYS_write", "mkfs",
                "format(", "mount(")))
    require(checks, "target_open_flags_and_path_pinned",
            helper.count("UPROBE_NODE") >= 3 and
            "2 | UPROBE_O_NOFOLLOW | UPROBE_O_CLOEXEC" in helper and
            "O_RDONLY | UPROBE_O_NOFOLLOW | UPROBE_O_CLOEXEC" in helper)
    require(checks, "temporary_node_from_dynamic_dev",
            all(token in helper for token in (
                "SYS_mknodat", "SYS_unlinkat", "UPROBE_S_IFBLK",
                "uprobe_prepare_node(expected_rdev)", "uprobe_remove_node")))
    require(checks, "identity_geometry_and_sysfs_gate_present",
            all(token in helper for token in (
                '"DEVTYPE"', '"PARTN"', '"PARTNAME"', 'uprobe_text_dev_is',
                '"/sdf/sdf17"', '"8:80"', '"586248"', '"131072"', '"4096"',
                '"opporeserve5"', '"oplusreserve5"')))
    write_call = helper.index("sc4(UPROBE_SYS_pwrite64")
    require(checks, "fstat_and_blkgetsize64_before_page_write",
            helper.index("uprobe_stat_target(fd, expected_rdev)") < write_call and
            helper.index("sc3(UPROBE_SYS_ioctl") < write_call)
    require(checks, "old_page_compare_precedes_write",
            helper.index('"UPROBE_FAIL reason=UPROBE_STALE"') < write_call)
    require(checks, "fsync_close_readonly_reopen_and_exact_readback",
            all(token in helper for token in (
                "UPROBE_SYS_fsync", "SYS_close, fd", "O_RDONLY | UPROBE_O_NOFOLLOW",
                "UPROBE_SYS_pread64", "verify_page[i] != uprobe_new_page[i]")))
    require(checks, "failure_results_schedule_direct_reboot",
            "phase2_reboot_pending = 1" in helper and
            "phase2_direct_reboot();" in source)
    adb_run = source.split("static void adb_run(", 1)[1].split(
        "static void adb_interactive_input", 1)[0]
    require(checks, "adb_result_sent_before_direct_reboot",
            adb_run.index("adb_send(c, ADB_WRTE") < adb_run.index("phase2_direct_reboot();"))
    require(checks, "phase2_reboot_builtin_direct_path",
            'adb_tok_is(cmd, clen, "phase2-reboot")' in source and
            'adb_tok_is(cmd, clen, "uprobe")' in source)

    base_src_writes = base_source.count("SYS_pwrite64")
    require(checks, "no_prior_pwrite_path_in_base", base_src_writes == 0)
    require(checks, "no_added_direct_write_syscall_outside_probe",
            source.count("SYS_write") == base_source.count("SYS_write") and
            source.count("SYS_mount") == base_source.count("SYS_mount"))
    base = parse_boot(base_image)
    built = parse_boot(image)
    require(checks, "boot_image_v2_page4096",
            built["page"] == 4096 and built["header_version"] == 2)
    require(checks, "kernel_and_dtb_unchanged_from_e2c",
            built["kernel"] == base["kernel"] and built["dtb"] == base["dtb"] and
            built["cmdline"] == base["cmdline"])
    base_rows = parse_newc((TASK / "build/initramfs-kcap.e2c-base.cpio").read_bytes())
    out_rows = parse_newc((OUT / "initramfs-kcap.cpio").read_bytes())
    require(checks, "cpio_entry_order_preserved",
            [r["name"] for r in base_rows] == [r["name"] for r in out_rows])
    base_map = {r["name"]: r for r in base_rows}
    out_map = {r["name"]: r for r in out_rows}
    changed = [name for name in base_map if base_map[name]["data"] != out_map[name]["data"]]
    require(checks, "only_init_payload_changed", changed == ["init"])
    init_payload = out_map["init"]["data"]
    require(checks, "init_is_static_aarch64_elf",
            init_payload[:4] == b"\x7fELF" and init_payload[18:20] == b"\xb7\x00" and
            init_payload == (OUT / "init_kexecfull").read_bytes())
    metadata_bad = []
    for name in base_map:
        a, b = list(base_map[name]["fields"]), list(out_map[name]["fields"])
        if name == "init":
            a[6] = b[6] = 0
        if a != b:
            metadata_bad.append(name)
    require(checks, "cpio_metadata_preserved_except_init_size", not metadata_bad)
    require(checks, "image_sha256_recorded",
            provenance["candidate_sha256"] == sha(image))

    report = {
        "status": "PASS_STATIC_AND_HOST_ARTIFACT_AUDIT",
        "scope": "offline static/package only; no device access or boot",
        "checks": checks,
        "candidate_sha256": sha(image),
        "candidate_size_bytes": len(image),
        "preimage_sha256": sha(preimage),
        "old_page_sha256": sha(old_page),
        "new_page_sha256": sha(new_page),
        "write_interval": {"start": hex(PAGE_OFF), "end_exclusive": hex(IMAGE_SIZE),
                           "length": PAGE_SIZE},
        "not_proven": ["full 64 MiB preimage hash on target runtime",
                        "GPT sector parsing or CRC verification",
                        "device identity/runtime behavior", "write persistence or boot behavior"],
    }
    target = TASK / "results/static-audit.json"
    target.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
