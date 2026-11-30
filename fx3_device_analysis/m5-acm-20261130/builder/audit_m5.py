#!/usr/bin/env python3
"""Offline audit for the M5 ACM package.

Independent of the builder: re-parses the packed initramfs, re-runs the
module import-CRC audit against the pinned Module.symvers pair, re-parses
the packed DTB, reads back the boot image, verifies the controlled kernel
config, proves the S2 init delta is minimal, checks the M5 time budget,
re-runs the host probe's pty self-test, and checks the two-build
reproducibility record.

Writes:
  evidence/module-abi-audit.json
  evidence/static-checks.json
  evidence.json
  SHA256SUMS.txt

No device operation, no network, no writes outside the M5 task directory.
"""
from __future__ import annotations

import gzip
import hashlib
import importlib.util
import json
import py_compile
import struct
import subprocess
import sys
from pathlib import Path

TASK = Path(__file__).resolve().parents[1]
ANALYSIS = TASK.parent
OUT = TASK / "m5_acm"
EV = OUT / "evidence"
D1 = ANALYSIS / "msm-dwc3-consumer-stage-d1-20261129"
S2 = ANALYSIS / "s2-iommus-20261130"
STAGE_A_TASK = ANALYSIS / "iommu-cma-provider-stage-a-r1-20261129"
ARM_SMMU = ANALYSIS / "arm_smmu-breadcrumb-20261129/kernel/drivers/iommu/arm/arm-smmu/arm_smmu.ko"

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fdt_probe  # noqa: E402

EXPECTED = {
    "kernel": "5e97d120678e6f38fb65c334d1e3a7866d92d9263ad7c48401ad4b8c763aebf4",
    "dtb": "33e261e6895cb986a9edaceb751f7eb707c3bfde2d73e063bf57a4e547c1132d",
    "s1_dtb": "44056c1710b3bcc8bf905ef60fd63dab35306d080f7e4ea4dd8f47de950ea7ec",
    "arm_smmu": "926183900bf8cb83bd56f807644aa60a27546a7086eda1be4b1735241cf04b86",
    "s2_image": "3aacacb2c6323a596da96300d505ba1e3ad4520a82ed44ca138782eade901a6d",
    "s2_init_source": "493af7fc6c8987cd2784b32f0f0d498946868bc40b2c2bc31e7a8654526c2281",
    "module_layout": 0x0222DD63,
    "kernel_symvers": "b728e000817dc26692a2a6f2dd69fbd8104a47e83cbbcd764f29a23dd79ea90f",
    "peer_symvers": "925ddca2c4bde9d8c9b1e902e74e3119194cc33036a1dfe2164204394b1512ae",
    "acm_probe": "bb6d6f72e9251815c1f56b80978ccf2889f29d1ed6c8a83ad482be17915f9b61",
}

S2_BANNER = (
    '\tklog("FX3ISO: phase=msm-dwc3-s2-iommus; ssphy_load=1 '
    'arm_smmu_load=early-skip-init dwc3_load=1 gdsc_only=0 phy_init=allowed '
    'dt_ssusb_iommus=present iommu_dma=atomic gadget_pullup=real '
    'udc=observed gadget=configfs-acm\\n");'
)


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
    return {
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


def main() -> int:
    OUT.mkdir(exist_ok=True)
    EV.mkdir(exist_ok=True)
    checks: list[dict] = []

    def check(name: str, ok: bool, detail=None) -> None:
        checks.append({"check": name, "ok": bool(ok), "detail": detail})

    provenance = json.loads((OUT / "build-provenance.json").read_text())
    source = (OUT / "init_kexecfull.c").read_text()
    init = (OUT / "init_kexecfull").read_bytes()
    probe = TASK / "acm_probe.py"
    probe_text = probe.read_text()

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
    check("dev_kmsg_entry_present", "dev/kmsg" in files)
    init_entry = files.get("init")
    check("init_entry_present", init_entry is not None)
    check("init_binary_matches_provenance",
          init_entry is not None and sha(init_entry) == provenance["init_binary_sha256"])
    check("init_binary_has_early_smmu_marker",
          b"FX3S1: early_arm_smmu before_gcc=1" in init)
    check("init_binary_has_s2_dt_probe",
          b"FX3S2: dt_ssusb_" in init
          and b"expect_hex=000000470000000000000000" in init)
    check("init_binary_has_s2_iommus_banner",
          b"dt_ssusb_iommus=present" in init)
    check("init_binary_has_m5_banner",
          b"acm_echo=ttygs0" in init)
    check("init_binary_has_no_no_pullup_reference", b"dwc3-no-pullup" not in init)
    check("init_binary_has_acm_child_marker",
          b"FX3DIAG: ACM-ECHO child=start duration_s=30" in init)
    check("init_binary_has_acm_ready_marker",
          b"FX3DIAG: ACM-ECHO ready tty=/dev/ttyGS0 duration_s=" in init)
    check("init_binary_has_acm_timeout_marker",
          b"FX3DIAG: ACM-TTY result=TIMEOUT wait_limit_s=10" in init)
    check("init_binary_has_acm_parent_done",
          b"FX3DIAG: ACM-ECHO parent=done wait_s=30" in init)
    check("init_binary_has_ttygs0_dev_path", b"/dev/ttyGS0" in init)
    check("init_binary_has_iommu_anchors",
          b"Adding to iommu group 0" in init
          and b"dwc3 msm iommu domain not available" in init)
    check("init_binary_has_mount_fallback_marker", b" fallback=mknodat" in init)

    # ---------- init source ordering / M5 design ----------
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
    check("init_source_gadget_verify_present", "gadget_verify_udc()" in source)
    check("init_source_no_no_pullup_module_load",
          'loadrep("/modules/dwc3-no-pullup.ko")' not in source)
    check("init_source_m5_acm_run_single", source.count("m5_acm_run();") == 1)
    check("init_source_acm_bind_guard", "if(bind_ok)m5_acm_run();" in source)
    check("init_source_snapshot_before_open",
          source.index('m5_iommu_snapshot("start",&start);')
          < source.index('sc4(SYS_openat,AT_FDCWD,(long)"/dev/ttyGS0"'))
    check("init_source_snapshot_before_tty_open",
          source.index('m5_iommu_snapshot("start",&start);')
          < source.index('sc4(SYS_openat,AT_FDCWD,(long)"/dev/ttyGS0"'))
    check("init_source_acm_skip_log",
          "ACM-ECHO skipped reason=write_UDC_failed" in source)
    check("init_source_six_second_sleep_absent", "nsleep(6);" not in source)
    check("init_source_dev_early_before_init_alive",
          source.index("m5_dev_early();") < source.index("FX3DIAG: init-alive"))
    check("init_source_devtmpfs_mount_present",
          'sc5(SYS_mount,(long)"devtmpfs"' in source)
    check("init_source_kmsg_safety_net",
          'm5_mknod_chr("/dev/kmsg",1,11' in source
          and 'exists("/dev/kmsg")' in source)
    check("init_source_ttygs_mknod_from_sysfs",
          '"/sys/class/tty/ttyGS0/dev"' in source
          and 'm5_parse_major_minor' in source)
    check("init_source_tty_wait_10s", "#define M5_TTY_WAIT_S 10" in source)
    check("init_source_echo_window_30s", "#define M5_ACM_SECONDS 30" in source)
    check("init_source_child_poll_1s", "M5_SYS_poll" in source and ",1,1000,0" in source)
    check("init_source_child_exit_group", "M5_SYS_exit_group" in source)
    check("init_source_echo_prefix", '"FX3ACM:"' in source)
    check("init_source_syslog_fault_scan",
          "M5_SYSLOG_ACTION_READ_ALL" in source and 'm5_word_ci(line,"fault")' in source)
    check("init_source_fault_word_boundary", 'm5_word_ci(line,"fault")' in source)
    check("init_source_iommu_group0_anchor", "Adding to iommu group 0" in source)
    check("init_source_iommu_dwc3_anchor",
          "dwc3 msm iommu domain not available" in source)
    check("init_source_iommu_group0_sysfs",
          "/sys/kernel/iommu_groups/0/devices" in source)
    check("init_source_debugfs_prepare",
          'sc5(SYS_mount,(long)"debugfs",(long)"/sys/kernel/debug"' in source)
    check("init_source_devices_deferred",
          "/sys/kernel/debug/devices_deferred" in source)
    check("init_source_no_umount", "umount" not in source)
    check("init_source_no_unlink", "SYS_unlink" not in source)

    tty_wait = int(source.split("#define M5_TTY_WAIT_S ", 1)[1].split()[0])
    echo_s = int(source.split("#define M5_ACM_SECONDS ", 1)[1].split()[0])
    check("acm_block_budget_40s_le_45s", tty_wait + echo_s <= 45,
          {"tty_wait_s": tty_wait, "echo_s": echo_s, "total_s": tty_wait + echo_s})

    s2_src = (S2 / "s2_iommus/init_kexecfull.c").read_text()
    check("s2_init_source_hash_pinned", sha(s2_src.encode()) == EXPECTED["s2_init_source"])
    missing = sorted(set(s2_src.splitlines()) - set(source.splitlines()))
    check("s2_source_delta_only_nsleep_and_banner",
          set(missing) == {"\tnsleep(6);", S2_BANNER}, missing)
    check("s2_banner_absent_in_m5", S2_BANNER not in source)
    check("m5_banner_present", "phase=msm-dwc3-m5-acm" in source)

    # ---------- helper derivation / insert derivation ----------
    d3 = (D1 / "builder/d3_gadget_helpers.c").read_text()
    frag = (TASK / "builder/m5_acm_helpers.c").read_text().rstrip() + "\n"
    anchor = "static void configure_acm_gadget(void){"
    expected_helpers = d3.replace(anchor, frag + "\n" + anchor, 1)
    run_snippet = (
        "\tif(bind_ok)m5_acm_run();\n"
        "\telse klog(\"FX3DIAG: ACM-ECHO skipped reason=write_UDC_failed\\n\");\n"
    )
    expected_helpers = expected_helpers.replace("\tnsleep(6);\n", run_snippet, 1)
    check("gadget_helpers_match_derivation",
          (OUT / "m5_gadget_helpers.c").read_text() == expected_helpers)
    s2_insert = (S2 / "builder/s2_insert.c").read_text().splitlines()
    m5_insert = (TASK / "builder/m5_insert.c").read_text().splitlines()
    changed = [(a, b) for a, b in zip(s2_insert, m5_insert) if a != b]
    check("m5_insert_only_banner_changed",
          len(s2_insert) == len(m5_insert) and len(changed) == 1
          and changed[0][0] == S2_BANNER
          and "phase=msm-dwc3-m5-acm" in changed[0][1])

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
    changed_props = [[p, k] for p in set(a) & set(b) for k in set(a[p]) & set(b[p])
                     if a[p][k] != b[p][k]]
    check("dtb_nodes_identical_to_s1", set(a) == set(b))
    check("dtb_diff_is_only_ssusb_iommus",
          sorted(added) == [["/soc/ssusb@a600000", "iommus"]]
          and not removed and not changed_props,
          {"added": added, "removed": removed, "changed": changed_props})

    # ---------- boot image readback ----------
    image = OUT / "m5-acm.img"
    boot = read_boot(image)
    check("boot_image_sha_matches_provenance", sha_file(image) == provenance["boot_image_sha256"])
    check("boot_image_sizes_consistent", boot["sizes_consistent"], boot)
    check("boot_image_kernel_is_arm_b", boot["kernel_sha256"] == EXPECTED["kernel"])
    check("boot_image_ramdisk_is_packed_cpio_gz", boot["ramdisk_sha256"] == sha(cpio_gz))
    check("boot_image_dtb_is_d1e", boot["dtb_sha256"] == EXPECTED["dtb"])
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

    # ---------- controlled kernel config ----------
    ikconfig = (OUT / "logs/kernel-ikconfig.txt").read_text()
    check("config_devtmpfs_disabled", "# CONFIG_DEVTMPFS is not set" in ikconfig)
    check("config_devtmpfs_not_enabled", "CONFIG_DEVTMPFS=y" not in ikconfig)
    check("config_usb_configfs_acm", "CONFIG_USB_CONFIGFS_ACM=y" in ikconfig)
    check("config_usb_f_acm", "CONFIG_USB_F_ACM=y" in ikconfig)
    check("config_usb_u_serial", "CONFIG_USB_U_SERIAL=y" in ikconfig)
    check("config_iommu_debugfs_disabled",
          "# CONFIG_IOMMU_DEBUGFS is not set" in ikconfig)
    check("config_arm_smmu_selftest_off",
          "CONFIG_ARM_SMMU_SELFTEST=y" not in ikconfig)
    check("config_msm_tz_smmu_off", "CONFIG_MSM_TZ_SMMU=y" not in ikconfig)
    check("config_facts_match_provenance",
          provenance["kernel_config_facts"]["devtmpfs_disabled"] is True
          and provenance["kernel_config_facts"]["usb_configfs_acm"] is True)

    # ---------- S2 fallback / host probe ----------
    check("s2_fallback_image_pinned",
          sha_file(S2 / "s2_iommus/s2-iommus.img") == EXPECTED["s2_image"])
    try:
        py_compile.compile(str(probe), doraise=True)
        check("host_probe_compiles", True)
    except py_compile.PyCompileError as exc:
        check("host_probe_compiles", False, str(exc))
    check("host_probe_hash_pinned", sha_file(probe) == EXPECTED["acm_probe"])
    check("host_probe_no_pyserial",
          "import serial" not in probe_text
          and "from serial" not in probe_text
          and "serial.Serial" not in probe_text)
    for token, label in [
        ("lsusb", "lsusb polling"),
        ("1d6b:0104", "default VID:PID"),
        ("FX3-ACM-PING", "ping payload"),
        ("FX3ACM:FX3-ACM-PING", "expected echo"),
        ("O_NOCTTY", "O_NOCTTY"),
        ("termios.tcsetattr", "raw termios"),
        ("select.select", "read timeout"),
        ("json.dumps", "JSON output"),
    ]:
        check(f"host_probe_token_{label}", token in probe_text)
    check("host_probe_defaults_fit_24s_window",
          '--tty-wait", type=float, default=15.0' in probe_text
          and '--read-timeout", type=float, default=5.0' in probe_text
          and "open_deadline = mono() + 2.0" in probe_text
          and 15 + 2 + 5 <= 24,
          {"tty_wait_s": 15, "open_retry_s": 2, "read_timeout_s": 5,
           "sum_s": 22, "typical_s": 20, "window_s": 24})
    self_test = subprocess.run(
        [sys.executable, str(TASK / "builder/test_acm_probe_pty.py")],
        capture_output=True, text=True,
    )
    (OUT / "logs/acm-probe-self-test.log").write_text(self_test.stdout + self_test.stderr)
    pty_report_path = EV / "acm-probe-self-test.json"
    pty_report = json.loads(pty_report_path.read_text()) if pty_report_path.exists() else {}
    check("host_probe_pty_self_test_exit", self_test.returncode == 0)
    check("host_probe_pty_self_test_all_pass", pty_report.get("all_pass") is True)
    check("host_probe_pty_echo_status_pass",
          pty_report.get("pty", {}).get("result", {}).get("status") == "pass")
    check("host_probe_no_device_skip",
          pty_report.get("no_device", {}).get("result", {}).get("status") == "skip"
          and pty_report.get("no_device", {}).get("result", {}).get("reason")
          == "gadget_not_seen")

    # ---------- two-build reproducibility ----------
    repro_path = EV / "repro-build.json"
    repro = json.loads(repro_path.read_text()) if repro_path.exists() else {}
    check("repro_record_present", bool(repro))
    check("repro_two_builds_identical", repro.get("deterministic") is True,
          repro.get("different"))
    check("repro_image_hash_matches_current",
          repro.get("run1", {}).get("m5-acm.img") == sha_file(image)
          and repro.get("run2", {}).get("m5-acm.img") == sha_file(image))
    check("provenance_package_name", provenance.get("package") == "msm-dwc3-m5-acm")
    check("early_block_identical_to_s2",
          json.loads((S2 / "s2_iommus/build-provenance.json").read_text())
          ["early_arm_smmu_block_sha256"] == provenance["early_arm_smmu_block_sha256"])

    # ---------- write reports ----------
    failed = [row for row in checks if not row["ok"]]
    static = {
        "package": "msm-dwc3-m5-acm",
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
            "dev_kmsg_present": "dev/kmsg" in files,
        },
        "acm_budget": {"tty_wait_s": tty_wait, "echo_s": echo_s,
                       "total_s": tty_wait + echo_s, "limit_s": 45},
    }
    (EV / "static-checks.json").write_text(json.dumps(static, indent=2, sort_keys=True) + "\n")

    evidence = {
        "package": "msm-dwc3-m5-acm",
        "stage": "M5",
        "objective": "S2 + device ttyGS0 ACM echo + host ACM probe",
        "derived_from": "s2-iommus-20261130 (S2 image " + EXPECTED["s2_image"] + ")",
        "host_only": True,
        "device_operations_performed": False,
        "boot_authorized": False,
        "artifacts": {
            "boot_image": {"path": str(image), "sha256": sha_file(image),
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
            "host_probe": {"path": str(probe), "sha256": sha_file(probe)},
            "s2_fallback_image": {"path": str(S2 / "s2_iommus/s2-iommus.img"),
                                  "sha256": EXPECTED["s2_image"]},
        },
        "module_abi": {key: abi[key] for key in (
            "module_count", "total_imports", "kernel_imports_checked",
            "peer_imports_checked", "module_layout_crc", "module_layout_present_in",
            "all_import_crcs_match", "kernel_symvers_sha256", "peer_symvers_sha256",
        )},
        "module_abi_mismatches": abi["mismatches"],
        "module_abi_untracked": abi["untracked_imports"],
        "acm": {
            "device_tty": "/dev/ttyGS0",
            "devtmpfs_in_controlled_kernel": False,
            "ttygs0_node": "mknodat from /sys/class/tty/ttyGS0/dev",
            "tty_wait_limit_s": tty_wait,
            "echo_window_s": echo_s,
            "acm_block_max_s": tty_wait + echo_s,
            "echo_format": "FX3ACM:<host bytes>",
            "host_ping": "FX3-ACM-PING\\n",
            "host_expect": "FX3ACM:FX3-ACM-PING",
            "host_probe": str(probe),
            "host_probe_defaults": {"wait_s": 120, "tty_wait_s": 15,
                                    "read_timeout_s": 5},
            "host_probe_self_test": pty_report.get("all_pass"),
        },
        "iommu_observation": {
            "iommu_debugfs_compiled": False,
            "dmesg_snapshot": True,
            "group0_sysfs": "/sys/kernel/iommu_groups/0/devices",
            "anchors": ["Adding to iommu group 0",
                        "dwc3 msm iommu domain not available"],
            "classification": [
                "rx=0, fault_delta=0 -> host/tty layer, not SMMU DMA",
                "rx=0, fault_delta>0 -> SMMU DMA fault during the window",
                "rx>0, tx=0 -> tty output or IN-DMA problem",
                "rx>0, tx>0 -> echo data path seen",
            ],
        },
        "s1_analysis_incorporated": {
            "arm_smmu_probe_after_gcc": True,
            "early_load_only_defers_at_tbu": True,
            "skip_init_leaves_software_smrs_and_context_map_empty": True,
            "smr_mask_test_writes_smr0_valid_zero": True,
            "arm_smmu_selftest_compiled": False,
            "disabling_translation_is_kexec_shutdown": True,
            "dwc3_private_domain_missing_is_not_dma_domain_absence": True,
            "m5_does_not_change_smmu_dt_or_pullup": True,
        },
        "dtb_facts": {"ssusb": ssusb,
                      "diff_vs_s1": {"added": added, "removed": removed,
                                     "changed": changed_props}},
        "checks": {"total": len(checks), "failed": len(failed),
                   "all_pass": not failed, "failures": failed},
        "reproducibility": {"deterministic": repro.get("deterministic"),
                            "artifacts": repro.get("artifacts", [])},
        "evidence_files": {
            "build_provenance": str(OUT / "build-provenance.json"),
            "module_abi_audit": str(EV / "module-abi-audit.json"),
            "static_checks": str(EV / "static-checks.json"),
            "repro_build": str(EV / "repro-build.json"),
            "host_probe_self_test": str(EV / "acm-probe-self-test.json"),
        },
        "not_proven": [
            "runtime ACM data path on the device (no device operation was performed)",
            "ttyGS0 read/write under the skip-init apps-SMMU (SMR0/S2CR may be invalid)",
            "host cdc_acm binding and /dev/ttyACM creation on the test host",
            "that the 30 s window is enough for a slow host / udev",
        ],
    }
    (OUT / "evidence.json").write_text(json.dumps(evidence, indent=2, sort_keys=True) + "\n")

    sums = []
    candidates = sorted(OUT.rglob("*"))
    candidates += sorted((TASK / "builder").glob("*"))
    candidates += sorted((TASK / "dtb").rglob("*"))
    candidates += sorted(TASK.glob("*.md"))
    candidates += [TASK / "acm_probe.py"]
    for path in candidates:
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
        "acm": evidence["acm"],
        "deterministic": repro.get("deterministic"),
    }, indent=2, sort_keys=True))
    return 0 if not failed else 1


if __name__ == "__main__":
    raise SystemExit(main())
