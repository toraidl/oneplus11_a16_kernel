#!/usr/bin/env python3
"""Offline audit for the S2 iommus package.

Independent of the builder: re-parses the packed initramfs, re-runs the module
import-CRC audit against the pinned Module.symvers pair, re-parses the packed
DTB, reads back the boot image header/payloads, and writes:

  evidence/module-abi-audit.json
  evidence/static-checks.json
  evidence.json
  SHA256SUMS.txt

No device operation, no network, no writes outside the S2 task directory.
"""
from __future__ import annotations

import gzip
import hashlib
import importlib.util
import json
import struct
import sys
from pathlib import Path

TASK = Path(__file__).resolve().parents[1]
ANALYSIS = TASK.parent
OUT = TASK / "s2_iommus"
EV = OUT / "evidence"
D1 = ANALYSIS / "msm-dwc3-consumer-stage-d1-20261129"
STAGE_A_TASK = ANALYSIS / "iommu-cma-provider-stage-a-r1-20261129"
ARM_SMMU = ANALYSIS / "arm_smmu-breadcrumb-20261129/kernel/drivers/iommu/arm/arm-smmu/arm_smmu.ko"

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fdt_probe  # noqa: E402

EXPECTED = {
    "kernel": "5e97d120678e6f38fb65c334d1e3a7866d92d9263ad7c48401ad4b8c763aebf4",
    "dtb": "33e261e6895cb986a9edaceb751f7eb707c3bfde2d73e063bf57a4e547c1132d",
    "s1_dtb": "44056c1710b3bcc8bf905ef60fd63dab35306d080f7e4ea4dd8f47de950ea7ec",
    "arm_smmu": "926183900bf8cb83bd56f807644aa60a27546a7086eda1be4b1735241cf04b86",
    "module_layout": 0x0222DD63,
    "kernel_symvers": "b728e000817dc26692a2a6f2dd69fbd8104a47e83cbbcd764f29a23dd79ea90f",
    "peer_symvers": "925ddca2c4bde9d8c9b1e902e74e3119194cc33036a1dfe2164204394b1512ae",
}


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha_file(path: Path) -> str:
    return sha(path.read_bytes())


def align(value: int, page: int = 4096) -> int:
    return value + (-value % page)


def parse_newc(data: bytes) -> tuple[list[dict], dict[str, bytes]]:
    rows: list[dict] = []
    files: dict[str, bytes] = {}
    off = 0
    while off + 110 <= len(data):
        header = data[off:off + 110]
        if header[:6] != b"070701":
            raise SystemExit(f"bad newc magic at {off}")
        fields = [int(header[6 + i * 8:14 + i * 8], 16) for i in range(13)]
        size, namesize = fields[6], fields[11]
        name_off = off + 110
        name = data[name_off:name_off + namesize - 1].decode()
        if name == "TRAILER!!!":
            rows.append({"name": name, "trailer": True})
            break
        file_off = (name_off + namesize + 3) & ~3
        payload = data[file_off:file_off + size]
        rows.append({"name": name, "trailer": False, "size": size,
                     "mode": fields[1], "sha256": sha(payload)})
        files[name] = payload
        off = (file_off + size + 3) & ~3
    else:
        raise SystemExit("no newc trailer")
    return rows, files


def read_boot(image: Path) -> dict:
    data = image.read_bytes()
    if data[:8] != b"ANDROID!":
        raise SystemExit("boot image magic missing")
    kernel_size, kernel_addr = struct.unpack_from("<II", data, 8)
    ramdisk_size, ramdisk_addr = struct.unpack_from("<II", data, 16)
    page = struct.unpack_from("<I", data, 36)[0]
    header_version = struct.unpack_from("<I", data, 40)[0]
    dtb_size = struct.unpack_from("<I", data, 1648)[0]
    dtb_addr = struct.unpack_from("<Q", data, 1652)[0]
    cmdline = data[64:64 + 512].split(b"\0", 1)[0] + b" " + data[608:608 + 1024].split(b"\0", 1)[0]
    cmdline = cmdline.replace(b" \0", b"").strip()
    off_k = page
    off_r = off_k + align(kernel_size, page)
    off_d = off_r + align(ramdisk_size, page)
    off_end = off_d + align(dtb_size, page)
    payload = {
        "header_version": header_version,
        "page_size": page,
        "kernel_size": kernel_size,
        "kernel_addr": hex(kernel_addr),
        "ramdisk_size": ramdisk_size,
        "ramdisk_addr": hex(ramdisk_addr),
        "dtb_size": dtb_size,
        "dtb_addr": hex(dtb_addr),
        "file_size": len(data),
        "computed_end": off_end,
        "sizes_consistent": off_end == len(data),
        "kernel_sha256": sha(data[off_k:off_k + kernel_size]),
        "ramdisk_sha256": sha(data[off_r:off_r + ramdisk_size]),
        "dtb_sha256": sha(data[off_d:off_d + dtb_size]),
        "cmdline": cmdline.decode("ascii", "replace"),
    }
    return payload


def main() -> int:
    OUT.mkdir(exist_ok=True)
    EV.mkdir(exist_ok=True)
    checks: list[dict] = []

    def check(name: str, ok: bool, detail=None) -> None:
        checks.append({"check": name, "ok": bool(ok), "detail": detail})

    provenance = json.loads((OUT / "build-provenance.json").read_text())

    # ---------- packed initramfs ----------
    cpio_gz = (OUT / "initramfs-kcap.cpio.gz").read_bytes()
    cpio = gzip.decompress(cpio_gz)
    rows, files = parse_newc(cpio)
    modules = {name[len("modules/"):]: payload for name, payload in files.items()
               if name.startswith("modules/") and name.endswith(".ko")}
    check("cpio_gz_matches_provenance", sha(cpio_gz) == provenance["initramfs_cpio_gz_sha256"])
    check("cpio_uncompressed_matches_provenance", sha(cpio) == provenance["initramfs_cpio_sha256"])
    check("module_count_is_39", len(modules) == 39, len(modules))
    check("modules_match_provenance", sorted(modules) == provenance["modules"])

    # ---------- required static module facts ----------
    check("arm_smmu_is_pinned_skip_init_module",
          sha(modules["arm_smmu.ko"]) == EXPECTED["arm_smmu"],
          sha(modules["arm_smmu.ko"]))
    check("arm_smmu_binary_has_qcom_skip_init_option",
          b"qcom,skip-init" in modules["arm_smmu.ko"])
    check("packed_arm_smmu_equals_source_file",
          modules["arm_smmu.ko"] == ARM_SMMU.read_bytes())
    check("dwc3_no_pullup_module_absent", "dwc3-no-pullup.ko" not in modules)
    check("dwc3_no_pullup_kprobe_symbol_absent",
          all(b"dwc3_no_pullup" not in blob for blob in modules.values()))
    check("qcom_scm_overlay_packed",
          sha(modules["qcom-scm.ko"]) == provenance["module_overlays"]["modules/qcom-scm.ko"]["sha256"])
    init = files.get("init")
    check("init_entry_present", init is not None)
    check("init_binary_matches_provenance", init is not None and sha(init) == provenance["init_binary_sha256"])
    check("init_binary_has_early_smmu_marker", init is not None and b"FX3S1: early_arm_smmu before_gcc=1" in init)
    check("init_binary_has_s2_dt_probe",
          init is not None and b"FX3S2: dt_ssusb_" in init
          and b"expect_hex=000000470000000000000000" in init)
    check("init_binary_has_s2_iommus_banner", init is not None and b"dt_ssusb_iommus=present" in init)
    check("init_binary_has_no_no_pullup_reference", init is not None and b"dwc3-no-pullup" not in init)

    # ---------- init source ordering ----------
    source = (OUT / "init_kexecfull.c").read_text()
    early = provenance["early_arm_smmu_block"]
    check("init_source_early_block_unique", source.count(early) == 1)
    check("init_source_early_block_before_gcc",
          source.index(early) < source.index('\tloadrep("/modules/gcc-sm8250.ko");\n'))
    order = [
        'loadrep_params("/modules/qcom-scm.ko"',
        'loadrep("/modules/secure_buffer.ko"',
        'loadrep("/modules/iommu-logger.ko"',
        'loadrep("/modules/qcom_iommu_util.ko"',
        'loadrep_params("/modules/arm_smmu.ko"',
    ]
    positions = [early.index(item) for item in order]
    check("init_source_early_order_secure_buffer_chain", positions == sorted(positions))
    check("init_source_scm_gate_present", "static int scm_runtime_dt_gate(void)" in source)
    check("init_source_stagea_iommu_sequence_present",
          "stagea_iommu_load_sequence();" in source)
    check("init_source_ssphy_load_present",
          'loadrep("/modules/phy-msm-ssusb-qmp.ko");' in source)
    check("init_source_gadget_udc_write_present", 'gadget_write_step("write_UDC"' in source)
    check("init_source_no_no_pullup_module_load",
          'loadrep("/modules/dwc3-no-pullup.ko")' not in source)

    # ---------- DT facts ----------
    dtb_bytes = (OUT / "dtb-v3e.dtb").read_bytes()
    root, dtb_header = fdt_probe.parse_dtb(dtb_bytes)
    ssusb = fdt_probe.ssusb_report(root)
    check("dtb_sha_is_d1e", sha(dtb_bytes) == EXPECTED["dtb"], sha(dtb_bytes))
    check("dtb_ssusb_iommus_present", ssusb["iommus_present"])
    check("dtb_ssusb_iommus_bytes", ssusb["iommus_hex"] == "000000470000000000000000",
          ssusb["iommus_hex"])
    check("dtb_iommus_phandle_targets_apps_smmu",
          ssusb["phandle_target_path"] == "/soc/apps-smmu@15000000")
    check("dtb_apps_smmu_iommu_cells_2", ssusb["target_iommu_cells"] == 2)
    check("dtb_apps_smmu_skip_init_present", ssusb["target_skip_init"])
    check("dtb_ssusb_dr_mode_otg", ssusb["dwc3_dr_mode"] == "otg")
    check("dtb_qcom_scm_node_present", fdt_probe.find(root, "/firmware/qcom_scm") is not None)
    s1_root, _ = fdt_probe.parse_dtb((D1 / "d2/dtb-v3e.dtb").read_bytes())
    a, b = fdt_probe.canonical(s1_root), fdt_probe.canonical(root)
    added = [[p, k] for p in set(b) for k in set(b[p]) - set(a.get(p, {}))]
    removed = [[p, k] for p in set(a) for k in set(a[p]) - set(b.get(p, {}))]
    changed = [[p, k] for p in set(a) & set(b) for k in set(a[p]) & set(b[p]) if a[p][k] != b[p][k]]
    check("dtb_nodes_identical_to_s1", set(a) == set(b), len(a))
    check("dtb_diff_is_only_ssusb_iommus",
          sorted(added) == [["/soc/ssusb@a600000", "iommus"]] and not removed and not changed,
          {"added": added, "removed": removed, "changed": changed})

    # ---------- boot image readback ----------
    image = OUT / "s2-iommus.img"
    boot = read_boot(image)
    check("boot_image_sha_matches_provenance", sha_file(image) == provenance["boot_image_sha256"])
    check("boot_image_sizes_consistent", boot["sizes_consistent"], boot)
    check("boot_image_kernel_is_arm_b", boot["kernel_sha256"] == EXPECTED["kernel"])
    check("boot_image_ramdisk_is_packed_cpio_gz", boot["ramdisk_sha256"] == sha(cpio_gz))
    check("boot_image_dtb_is_s2_dtb", boot["dtb_sha256"] == EXPECTED["dtb"])
    check("boot_image_cmdline_matches",
          boot["cmdline"] == (OUT / "cmdline.txt").read_text().strip())
    check("boot_header_v2", boot["header_version"] == 2)

    # ---------- module ABI ----------
    spec = importlib.util.spec_from_file_location(
        "fx3_abi_audit", D1 / "builder/audit_module_abi.py")
    abi_mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(abi_mod)
    abi = abi_mod.audit_module_versions(
        {f"modules/{name}": blob for name, blob in modules.items()},
        STAGE_A_TASK / "source/kernel/kernel-Module.symvers",
        STAGE_A_TASK / "source/kernel/peer-Module.symvers",
        sha_file(OUT / "kernel.Image"),
    )
    (EV / "module-abi-audit.json").write_text(json.dumps(abi, indent=2, sort_keys=True) + "\n")
    check("abi_all_import_crcs_match", abi["all_import_crcs_match"])
    check("abi_module_count_is_39", abi["module_count"] == 39, abi["module_count"])
    check("abi_module_layout_crc",
          abi["module_layout_crc"] == f"0x{EXPECTED['module_layout']:08x}",
          abi["module_layout_crc"])
    check("abi_module_layout_present_in_all", abi["module_layout_present_in"] == 39)
    check("abi_no_mismatches", not abi["mismatches"], abi["mismatches"])
    check("abi_no_untracked_imports", not abi["untracked_imports"], abi["untracked_imports"])
    check("abi_symvers_hashes_pinned",
          abi["kernel_symvers_sha256"] == EXPECTED["kernel_symvers"]
          and abi["peer_symvers_sha256"] == EXPECTED["peer_symvers"])

    # ---------- write reports ----------
    failed = [row for row in checks if not row["ok"]]
    static = {
        "package": "msm-dwc3-s2-iommus",
        "device_operations_performed": False,
        "boot_authorized": False,
        "checks_total": len(checks),
        "checks_failed": len(failed),
        "all_checks_pass": not failed,
        "checks": checks,
        "boot_image": boot,
        "dtb": {"sha256": sha(dtb_bytes), "header": dtb_header, "ssusb": ssusb},
        "initramfs": {
            "cpio_sha256": sha(cpio),
            "cpio_gz_sha256": sha(cpio_gz),
            "entries": len(rows),
            "modules": len(modules),
        },
    }
    (EV / "static-checks.json").write_text(json.dumps(static, indent=2, sort_keys=True) + "\n")

    evidence = {
        "package": "msm-dwc3-s2-iommus",
        "stage": "S2",
        "objective": "ssusb iommus restored + real UDC pullup, early skip-init arm_smmu",
        "derived_from": "msm-dwc3-consumer-stage-d1-20261129/s1_early (S1)",
        "host_only": True,
        "device_operations_performed": False,
        "boot_authorized": False,
        "artifacts": {
            "boot_image": {"path": str(OUT / "s2-iommus.img"), "sha256": sha_file(image),
                           "size": image.stat().st_size},
            "kernel": {"path": str(OUT / "kernel.Image"),
                       "sha256": sha_file(OUT / "kernel.Image")},
            "dtb": {"path": str(OUT / "dtb-v3e.dtb"), "sha256": sha(dtb_bytes)},
            "initramfs_cpio_gz": {"path": str(OUT / "initramfs-kcap.cpio.gz"),
                                  "sha256": sha(cpio_gz)},
            "initramfs_cpio": {"path": str(OUT / "initramfs-kcap.cpio"),
                               "sha256": sha(cpio)},
            "init_binary": {"path": str(OUT / "init_kexecfull"),
                            "sha256": provenance["init_binary_sha256"]},
            "init_source": {"path": str(OUT / "init_kexecfull.c"),
                            "sha256": provenance["init_source_sha256"]},
        },
        "module_abi": {key: abi[key] for key in (
            "module_count", "total_imports", "kernel_imports_checked",
            "peer_imports_checked", "module_layout_crc", "module_layout_present_in",
            "all_import_crcs_match", "kernel_symvers_sha256", "peer_symvers_sha256",
        )},
        "module_abi_mismatches": abi["mismatches"],
        "module_abi_untracked": abi["untracked_imports"],
        "dtb_facts": {"ssusb": ssusb, "diff_vs_s1": {
            "added": added, "removed": removed, "changed": changed}},
        "module_delta_vs_s1": {
            "removed": ["dwc3-no-pullup.ko"],
            "added": [],
            "count_s1": 40,
            "count_s2": 39,
        },
        "checks": {"total": len(checks), "failed": len(failed),
                   "all_pass": not failed, "failures": failed},
        "evidence_files": {
            "build_provenance": str(OUT / "build-provenance.json"),
            "module_abi_audit": str(EV / "module-abi-audit.json"),
            "static_checks": str(EV / "static-checks.json"),
        },
        "not_proven": [
            "runtime SMMU attach for the ssusb stream when the DT carries iommus",
            "real UDC pullup visibility on the host side",
            "DMA translation correctness under the early skip-init apps-SMMU",
            "any boot or runtime behaviour (no device operation was performed)",
        ],
    }
    (OUT / "evidence.json").write_text(json.dumps(evidence, indent=2, sort_keys=True) + "\n")

    sums = []
    for path in (sorted(list(OUT.rglob("*")) + list((TASK / "builder").glob("*"))
                       + list((TASK / "dtb").rglob("*")))
                 + sorted(TASK.glob("*.md"))):
        if (path.is_file() and path.name != "SHA256SUMS.txt"
                and "logs" not in path.parts and "__pycache__" not in path.parts
                and path.suffix != ".pyc"):
            sums.append(f"{sha_file(path)}  {path.relative_to(TASK)}")
    (OUT / "SHA256SUMS.txt").write_text("\n".join(sums) + "\n")

    print(json.dumps({
        "all_checks_pass": not failed,
        "checks_total": len(checks),
        "checks_failed": len(failed),
        "failures": failed,
        "abi": evidence["module_abi"],
        "boot_image": {"sha256": evidence["artifacts"]["boot_image"]["sha256"],
                       "size": evidence["artifacts"]["boot_image"]["size"]},
    }, indent=2, sort_keys=True))
    return 0 if not failed else 1


if __name__ == "__main__":
    raise SystemExit(main())
