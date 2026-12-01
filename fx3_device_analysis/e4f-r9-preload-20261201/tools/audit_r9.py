#!/usr/bin/env python3
"""Static host audit for the E4f-r9 preload candidate. No device access."""
import gzip
import hashlib
import json
import re
import struct
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE / "tools"))
import build_initramfs as cpio  # noqa: E402

BASE = ROOT / "fx3_device_analysis/phase2-ufs-e4f-reserve5-20261130/source/init_e4f.c"
E2C = ROOT / "fx3_device_analysis/phase2-ufs-e2c-20261130/candidate/init_kexecfull.c"
R8 = ROOT / "fx3_device_analysis/e4f-r8-modules-options-20261201/candidate/initramfs-stock-e4f-r8b.cpio.gz"
R8IMG = ROOT / "fx3_device_analysis/e4f-r8-modules-options-20261201/candidate/phase2-ufs-e4f-r8b.img"
SOURCE = HERE / "source/init_r9.c"
WRAPPER = HERE / "candidate/init"
R9CPIO = HERE / "candidate/initramfs-stock-e4f-r9.cpio"
R9GZ = HERE / "candidate/initramfs-stock-e4f-r9.cpio.gz"
R9IMG = HERE / "candidate/phase2-ufs-e4f-r9-preload.img"

EXPECTED = [
    ("qcom_ipc_logging", ""), ("regmap-spmi", ""), ("spmi-pmic-arb", ""),
    ("qti-regmap-debugfs", ""), ("qcom-spmi-pmic", ""), ("rtc-pm8xxx", ""),
    ("qcom-vadc-common", ""), ("qcom-spmi-adc5", ""), ("pinctrl-spmi-gpio", ""),
    ("qcom_hwspinlock", ""), ("smem", ""), ("cmd-db", ""), ("qcom_rpmh", ""),
    ("clk-rpmh", ""), ("gdsc-regulator", ""), ("rpmh-regulator", ""), ("clk-qcom", ""),
    ("qcom-scm", "download_mode=0 diag_skip_dload_query=1 diag_skip_kexec_poweroff_actions=1"),
    ("secure_buffer", ""), ("iommu-logger", ""), ("qcom_iommu_util", ""),
    ("arm_smmu", "disable_bypass=0"), ("gcc-sm8250", ""),
]


def assert_eq(a, b, label):
    if a != b:
        raise AssertionError(f"{label}: expected {b!r}, got {a!r}")


def parse_boot(path):
    blob = Path(path).read_bytes()
    if blob[:8] != b"ANDROID!":
        raise AssertionError(f"bad boot magic: {path}")
    kernel_size = struct.unpack_from("<I", blob, 8)[0]
    ramdisk_size = struct.unpack_from("<I", blob, 16)[0]
    page = struct.unpack_from("<I", blob, 36)[0]
    dtb_size = struct.unpack_from("<I", blob, 1648)[0]
    if page != 4096:
        raise AssertionError(f"unexpected page size {page}")
    align = lambda n: (n + page - 1) // page * page
    ko = page
    ro = ko + align(kernel_size)
    do = ro + align(ramdisk_size)
    cmdline = blob[64:576] + blob[608:1632]
    cmdline = cmdline.split(b"\0", 1)[0]
    return {
        "kernel": blob[ko:ko + kernel_size],
        "ramdisk": blob[ro:ro + ramdisk_size],
        "dtb": blob[do:do + dtb_size],
        "cmdline": cmdline,
        "header": blob[:page],
    }


def main():
    source = SOURCE.read_text()
    baseline = BASE.read_text()
    table_match = re.search(r"static const struct preload_module preload_table\[\] = \{(.*?)\n\};", source, re.S)
    if not table_match:
        raise AssertionError("preload table missing")
    table = [(name, params) for name, params in re.findall(r'\{\s*"([^"\n]+)"\s*,\s*"([^"\n]*)"\s*\}', table_match.group(1))]
    assert_eq(table, EXPECTED, "wrapper preload table")

    e2c_text = E2C.read_text()
    e2c_start = e2c_text.index("/* let boot logs accumulate, then load chain")
    e2c_end = e2c_text.index("if(!scm_runtime_dt_gate())", e2c_start)
    e2c_block = e2c_text[e2c_start:e2c_end]
    e2c_table = [(m.group(1), m.group(2) or "") for m in re.finditer(
        r'loadrep(?:_params)?\("/modules/([^"/]+)\.ko"(?:,"([^"]*)")?\)', e2c_block)]
    assert_eq(e2c_table, EXPECTED, "E2c preload sequence")

    # Adding only this macro, helper/table and call must recover the exact source baseline.
    normalized = source.replace("#define SYS_finit_module 273\n", "", 1)
    helper = source[source.index("struct preload_module {"):source.index("static void parent_emit(")]
    normalized = normalized.replace(helper, "", 1)
    normalized = normalized.replace("\tpreload_modules(wfd);\n", "", 1)
    assert_eq(normalized, baseline, "wrapper source outside preload additions")

    start = source.index("void _start(void)")
    end = source.index(chr(10) + "}" + chr(10), start)
    start_body = source[start:end]
    assert start_body.index("preload_modules(wfd);") < start_body.index("SYS_pipe2")
    assert start_body.index("preload_modules(wfd);") < start_body.index("SYS_clone")
    assert start_body.index("preload_modules(wfd);") < start_body.index("SYS_execve")
    assert "O_RDONLY | O_CLOEXEC | O_NOFOLLOW" in helper
    assert "sc3(SYS_finit_module, fd, (long)m->params, 0)" in helper
    assert "(void)sys_close(fd)" in helper
    assert "r == 0 || r == -EEXIST" in helper
    assert helper.count("PRELOAD_FAIL") == 2 and "PRELOAD_OK" in helper
    assert "fatal_reboot" not in helper
    assert source.count("sc4(SYS_pwrite64,") == baseline.count("sc4(SYS_pwrite64,")
    assert source.count("sc3(SYS_execve,") == baseline.count("sc3(SYS_execve,")

    r8_entries = cpio.read_newc(gzip.decompress(R8.read_bytes()))
    r9_entries = cpio.read_newc(R9CPIO.read_bytes())
    if [e["name"] for e in r8_entries] != [e["name"] for e in r9_entries]:
        raise AssertionError("CPIO entry sequence differs from r8b")
    old = {e["name"]: e for e in r8_entries}
    new = {e["name"]: e for e in r9_entries}
    changed = []
    for name in old:
        if old[name]["data"] != new[name]["data"] or old[name]["fields"] != new[name]["fields"]:
            if name != "init":
                raise AssertionError(f"non-init CPIO entry changed: {name}")
            if [v for i, v in enumerate(old[name]["fields"]) if i != 6] != [v for i, v in enumerate(new[name]["fields"]) if i != 6]:
                raise AssertionError("init metadata changed beyond filesize")
            changed.append(name)
    assert_eq(changed, ["init"], "changed CPIO entries")
    module_names = [name for name, _ in EXPECTED]
    missing = [f"lib/modules/5.15/{name}.ko" for name in module_names if f"lib/modules/5.15/{name}.ko" not in new]
    assert_eq(missing, [], "missing modules")
    options = new["lib/modules/5.15/modules.options"]["data"]
    assert_eq(options, b"options arm_smmu disable_bypass=0\noptions qcom-scm download_mode=0 diag_skip_dload_query=1 diag_skip_kexec_poweroff_actions=1\n", "retained modules.options")
    assert_eq(hashlib.sha256(gzip.decompress(R9GZ.read_bytes())).hexdigest(), hashlib.sha256(R9CPIO.read_bytes()).hexdigest(), "gzip/CPIO payload")

    r8boot, r9boot = parse_boot(R8IMG), parse_boot(R9IMG)
    base = parse_boot(HERE / "inputs/base-e4f.img")
    inp_kernel = (HERE / "inputs/kernel.Image").read_bytes()
    inp_dtb = (HERE / "inputs/dtb-v3e-clockfix.dtb").read_bytes()
    inp_cmd = (HERE / "inputs/cmdline.txt").read_text().strip().encode()
    for label, boot in (("r8b", r8boot), ("r9", r9boot), ("E4f base", base)):
        assert_eq(boot["kernel"], inp_kernel, f"{label} kernel")
        assert_eq(boot["dtb"], inp_dtb, f"{label} DTB")
        assert_eq(boot["cmdline"], inp_cmd, f"{label} cmdline")
    assert_eq(r9boot["ramdisk"], R9GZ.read_bytes(), "R9 boot ramdisk")

    result = {
        "status": "PASS",
        "preload_count": len(EXPECTED),
        "exact_match_e2c_order_and_params": True,
        "preload_before_pipe_clone_exec": True,
        "open_flags_finit_module_close_eexist_logging": True,
        "preload_errors_nonfatal": True,
        "r8b_cpio_only_init_payload_changed": True,
        "modules_options_and_all_modules_present": True,
        "pwrite_exec_logic_unchanged": True,
        "kernel_dtb_cmdline_match_e4f_base": True,
        "new_block_write_path": False,
        "device_accessed": False,
    }
    out = HERE / "evidence/static-audit.json"
    out.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
    print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
