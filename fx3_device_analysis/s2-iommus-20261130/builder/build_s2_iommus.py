#!/usr/bin/env python3
"""Build S2: ssusb iommus restored + real UDC pullup, early skip-init arm_smmu.

Derived from build_s1_early.py.  The only intended deltas against S1 are:

  DT     : d2/dtb-v3e.dtb (ssusb iommus removed) -> d1e/dtb-v3e.dtb
           (identical except +/soc/ssusb@a600000/iommus; proven structurally)
  init   : d3np_insert.c (no-pullup variant) -> s2_insert.c (real configfs
           UDC bind, no dwc3-no-pullup load, plus a DT iommus runtime probe)
  modules: drop dwc3-no-pullup.ko (40 -> 39); nothing else changes

Everything already accepted stays pinned: Arm-B kernel Image, SCM-r1
qcom-scm overlay, Stage-A-R1 base initramfs/cmdline, the SCM gate, the Arm-B
SSPHY block, the Stage-A IOMMU CMA provider sequence, D2/D3 GDSC logic, the
early arm_smmu block placed before gcc-sm8250, and the breadcrumb
qcom,skip-init-capable arm_smmu.ko.

Host-only: no adb/fastboot/su, no device access, no boot.
"""
from __future__ import annotations

import gzip
import hashlib
import json
import subprocess
import sys
from pathlib import Path

TASK = Path(__file__).resolve().parents[1]
ANALYSIS = TASK.parent
OUT = TASK / "s2_iommus"
LOG = OUT / "logs"
EV = OUT / "evidence"

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fdt_probe  # noqa: E402

D1 = ANALYSIS / "msm-dwc3-consumer-stage-d1-20261129"
ARM_B = ANALYSIS / "usb-phy-core-controlled-pair-20261129/packages/arm-b-patched"
SCM_R1 = ANALYSIS / "scm-readiness-candidate-r1-20261129/candidate"
STAGE_A = ANALYSIS / "iommu-cma-provider-stage-a-r1-20261129/candidate"
STAGE_A_TASK = ANALYSIS / "iommu-cma-provider-stage-a-r1-20261129"
ARM_SMMU_KO = (
    ANALYSIS / "arm_smmu-breadcrumb-20261129/kernel/drivers/iommu/arm/arm-smmu/arm_smmu.ko"
)

CLANG = (
    "/home/bruce/kernel_build/oneplus11_a16/kernel_platform/prebuilts/clang/"
    "host/linux-x86/clang-r450784e/bin/clang"
)

EXPECTED = {
    "arm_b_kernel": "5e97d120678e6f38fb65c334d1e3a7866d92d9263ad7c48401ad4b8c763aebf4",
    "scm_r1_kernel": "0ff4cfba48ec933b9aa5683a3ccd0240e0f1640ea1cd1c544fc261e29448de0d",
    "stage_a_kernel": "0ff4cfba48ec933b9aa5683a3ccd0240e0f1640ea1cd1c544fc261e29448de0d",
    "stage_a_dtb": "712f5f1e832b36b7c69c485deec35020d06d704e89106230b2f7935ac12420e0",
    "scm_r1_dtb": "2544c3edd70d34b3e461eea624eddddf3cf5fcb37e5055b4d588a10099cc9611",
    "arm_b_dtb": "2800295f7065db99cca0e1f5daa044bdaab60b0fc126105b3987c6040111381f",
    "s1_dtb": "44056c1710b3bcc8bf905ef60fd63dab35306d080f7e4ea4dd8f47de950ea7ec",
    "s2_dtb": "33e261e6895cb986a9edaceb751f7eb707c3bfde2d73e063bf57a4e547c1132d",
    "stage_a_cpio": "23651fa3c0d5d841f3f75593464aad0a1ad20dd6aa42b222b94c5a90f7718ff3",
    "cmdline": "91fce6a370f0f8d4cba3a7685c3db05a90fae7554498a9d4e19c3024914b1e27",
    "kernel_symvers": "b728e000817dc26692a2a6f2dd69fbd8104a47e83cbbcd764f29a23dd79ea90f",
    "peer_symvers": "925ddca2c4bde9d8c9b1e902e74e3119194cc33036a1dfe2164204394b1512ae",
    "d3_insert": "b4284ff76a7b876667cd77b7c3ac54d71cc3ca6b48869c345d6c2e3e0f459173",
    "s2_insert": "3636a1ff32fd542181b1347f5b56eeb517d2db96a26940a456c59adb84fe337f",
    "arm_smmu_ko": "926183900bf8cb83bd56f807644aa60a27546a7086eda1be4b1735241cf04b86",
    "qcom_scm_overlay": "8eefb6e0332de34f04f2bd20c831e03646d9460e9e9bdec137a061675cbae445",
}

# 40 -> 39: dwc3-no-pullup.ko is deliberately absent.
REQUIRED_MODULES = sorted(
    [
        "clk-qcom.ko", "clk-rpmh.ko", "cmd-db.ko", "gcc-sm8250.ko",
        "gdsc-regulator.ko", "iommu-logger.ko", "icc-bcm-voter.ko",
        "icc-debug.ko", "icc-rpmh.ko", "phy-msm-snps-hs.ko",
        "phy-msm-ssusb-qmp.ko", "pinctrl-kona.ko", "pinctrl-msm.ko",
        "pinctrl-spmi-gpio.ko", "qcom_hwspinlock.ko", "qcom_ipc_logging.ko",
        "qcom-pdc.ko", "qcom_rpmh.ko", "qcom-scm.ko", "qcom-spmi-adc5.ko",
        "qcom-spmi-pmic.ko", "qcom-vadc-common.ko", "qcom_iommu_util.ko",
        "qpnp-pdphy.ko", "qpnp-smb5-main.ko", "qti-regmap-debugfs.ko",
        "regmap-spmi.ko", "rpmh-regulator.ko", "rtc-pm8xxx.ko",
        "secure_buffer.ko", "smem.ko", "socinfo.ko", "spmi-pmic-arb.ko",
        "usbpd.ko",
        "phy-generic.ko", "redriver.ko", "eud.ko", "dwc3-msm.ko", "arm_smmu.ko",
    ]
)

MODULE_OVERLAY = {
    "modules/qcom-scm.ko": (
        SCM_R1 / "initramfs-kcap.cpio.gz",
        EXPECTED["qcom_scm_overlay"],
    ),
}

DIST_MODULES = {
    "modules/phy-generic.ko": (
        D1 / "d2/phy-generic.ko",
        "3eea8d1cdf5f8092ad7373c7a38a6dcf722c7ffd7f4759abafed841902f9cda9",
    ),
    "modules/redriver.ko": (
        D1 / "d2/redriver.ko",
        "8ae9cd77b2d20e0278d973ced41ef07df93b2ce3679df935573407abc1ecb3d5",
    ),
    "modules/eud.ko": (
        D1 / "d2/eud.ko",
        "e886fd4469113547b4b55bd7fbe966c3282d6eeefd46a0b9c7bb335d6d65915a",
    ),
    "modules/dwc3-msm.ko": (
        D1 / "d3np/dwc3-msm.ko",
        "1bdbab1528f5939f21ff0c337c3c029fa3b80da3a59f34684a9a2f6c342d4e5e",
    ),
    "modules/arm_smmu.ko": (ARM_SMMU_KO, EXPECTED["arm_smmu_ko"]),
}

SCM_GATE_CALL = '''\tif(!scm_runtime_dt_gate()){
\t\tklog("FX3SCM: SCM-EXPERIMENT result=SKIP_DEPENDENT_CHAIN reason=runtime_dt_gate_failed capture_preserved=1\\n");
\t\tscm_failure_prepare_capture();
\t\tgoto scm_capture_and_handoff;
\t}
\t{
\t\tlong scm_rc=loadrep_scm_once("/modules/qcom-scm.ko","download_mode=0 diag_skip_dload_query=1 diag_skip_kexec_poweroff_actions=1");
\t\tif(scm_rc<0){
\t\t\tklog("FX3SCM: SCM-EXPERIMENT result=SKIP_DEPENDENT_CHAIN reason=module_load_negative capture_preserved=1\\n");
\t\t\tscm_failure_prepare_capture();
\t\t\tgoto scm_capture_and_handoff;
\t\t}
\t\tif(!scm_postload_gate()){
\t\t\tklog("FX3SCM: SCM-EXPERIMENT result=SKIP_DEPENDENT_CHAIN reason=postload_binding_or_params_failed capture_preserved=1\\n");
\t\t\tscm_failure_prepare_capture();
\t\t\tgoto scm_capture_and_handoff;
\t\t}
\t\tdiag_scm_live("postload");
\t}
\tklog("FX3SCM: SCM-EXPERIMENT result=PROVIDER_ONLY_OK combined_package=1 dependent_chain=preserved\\n");
'''

D3_CODE = (TASK / "builder/s2_insert.c").read_text()
D3_CODE_ORIGIN = D1 / "builder/d3_insert.c"
GADGET_HELPERS = (D1 / "builder/d3_gadget_helpers.c").read_text()


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def sha_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def must(condition: bool, message: str) -> None:
    if not condition:
        raise SystemExit("FAIL: " + message)


def replace_once(text: str, old: str, new: str, what: str) -> str:
    count = text.count(old)
    must(count == 1, f"{what}: expected exactly one anchor, found {count}")
    return text.replace(old, new, 1)


def canonical_diff(root_a, root_b) -> dict:
    a = fdt_probe.canonical(root_a)
    b = fdt_probe.canonical(root_b)
    added, removed, changed = [], [], []
    for path in sorted(set(a) | set(b)):
        pa, pb = a.get(path, {}), b.get(path, {})
        for prop in sorted(set(pb) - set(pa)):
            added.append([path, prop])
        for prop in sorted(set(pa) - set(pb)):
            removed.append([path, prop])
        for prop in sorted(set(pa) & set(pb)):
            if pa[prop] != pb[prop]:
                changed.append([path, prop])
    return {
        "paths_equal": set(a) == set(b),
        "path_count": len(a),
        "node_count": len(a),
        "added_properties": added,
        "removed_properties": removed,
        "changed_property_values": changed,
    }


def build_init_source() -> tuple[str, dict[str, int], str]:
    stage_a = (STAGE_A / "init_kexecfull.c").read_text()
    scm = (SCM_R1 / "init_kexecfull.c").read_text()
    arm_b = (ARM_B / "init_kexecfull.c").read_text()

    # 1. SCM r1 provider gate block, verbatim, before the shared helpers.
    scm_start = scm.index("/* SCM readiness S0 runtime gates:")
    scm_end = scm.index("/* Shared by the freestanding init and host fixture harness. */")
    scm_block = scm[scm_start:scm_end]

    anchor = "/* Shared by the freestanding init and host fixture harness. */"
    must(stage_a.count(anchor) == 1, "stage-a shared-helper anchor")
    merged = stage_a.replace(anchor, scm_block + GADGET_HELPERS + anchor, 1)

    # 2. Gated qcom-scm provider sequence replaces the plain load.
    merged = replace_once(
        merged,
        '\tloadrep("/modules/qcom-scm.ko");\n',
        SCM_GATE_CALL,
        "qcom-scm load",
    )

    # 3. Capture/handoff label used by the SCM skip paths.
    merged = replace_once(
        merged,
        "\t/* wait for deferred probe retries + all error output to hit console */\n",
        "scm_capture_and_handoff:\n"
        "\tklog(\"FX3SCM: phase=capture_and_handoff reader_handoff_not_smc_health_proof=1\\n\");\n"
        "\t/* wait for deferred probe retries + all error output to hit console */\n",
        "capture label",
    )

    # 4. Arm B SSPHY block replaces the Stage-A skip block.
    a_start = arm_b.index("\t{\n\t\tchar pdphy_device[192] = \"\", pdphy_driver[512] = \"\";\n"
                          "\t\tchar ssphy_device[192] = \"\", ssphy_driver[512] = \"\";")
    a_end = arm_b.index(
        '\tklog("FX3ISO: phase=ssphy-reg-contract-repaired-after-pdphy-irq-observation;',
        a_start,
    )
    ssphy_block = arm_b[a_start:a_end]

    c_start = merged.index("\t/* Stage A keeps the PDPHY/IIO baseline observations")
    c_end = merged.index(
        '\tklog("FX3ISO: phase=iommu-cma-provider-stage-a;', c_start
    )
    merged = merged[:c_start] + ssphy_block + merged[c_end:]

    # 5. Combined phase: replace the Stage-A phase banner with S2 code.
    c_phase_end = merged.index("\n", merged.index(
        '\tklog("FX3ISO: phase=iommu-cma-provider-stage-a;')) + 1
    c_phase_start = merged.rindex("\n", 0, merged.index(
        '\tklog("FX3ISO: phase=iommu-cma-provider-stage-a;')) + 1
    merged = merged[:c_phase_start] + D3_CODE + merged[c_phase_end:]

    # 6. S1/S2 early arm_smmu block before gcc-sm8250.  The SCM gate must
    #    accept the already-loaded module instead of skipping the chain.
    merged = merged.replace(
        "long scm_rc=loadrep_scm_once",
        'long scm_rc=exists("/sys/module/qcom_scm")?0:loadrep_scm_once', 1)
    old_gcc = "\tloadrep(\"/modules/gcc-sm8250.ko\");\n"
    early = (
        "\tloadrep_params(\"/modules/qcom-scm.ko\",\"download_mode=0 diag_skip_dload_query=1 diag_skip_kexec_poweroff_actions=1\");\n"
        "\tloadrep(\"/modules/secure_buffer.ko\");\n"
        "\tloadrep(\"/modules/iommu-logger.ko\");\n"
        "\tloadrep(\"/modules/qcom_iommu_util.ko\");\n"
        "\tloadrep_params(\"/modules/arm_smmu.ko\",\"disable_bypass=0\");\n"
        "\tklog(\"FX3S1: early_arm_smmu before_gcc=1\");\n"
    )
    must(merged.count(old_gcc) == 1, "gcc-sm8250 anchor")
    merged = merged.replace(old_gcc, early + old_gcc, 1)

    # 7. Assertions on the merged source.
    for needle, label in [
        ("static int scm_runtime_dt_gate(void)", "scm gate"),
        ("static int scm_postload_gate(void)", "scm postload"),
        ("scm_capture_and_handoff:", "capture label"),
        ("static void configure_acm_gadget(void)", "gadget configurator"),
        ("GADGET_ROOT \"/UDC\"", "gadget UDC path"),
        ("nsleep(6);", "gadget enumeration wait"),
        ("stagea_iommu_load_sequence();", "stage-a sequence"),
        ("loadrep_params(\"/modules/arm_smmu.ko\",\"disable_bypass=0\")", "early arm_smmu"),
        ("FX3S2: dt_ssusb_iommus=", "S2 dt probe"),
        ("gadget_pullup=real", "S2 banner pullup"),
        ("dt_ssusb_iommus=present", "S2 banner iommus"),
    ]:
        must(needle in merged, f"merged source missing {label}")
    must(merged.count("static int str_eq(") == 1, "duplicate str_eq")
    must(merged.count("static void loadrep(") == 1, "duplicate loadrep")
    must("dwc3-no-pullup" not in merged, "dwc3-no-pullup reference still present")
    must("SSPHY-LOAD skipped=1 reason=stagea_iommu_cma_scope" not in merged,
         "stage-a SSPHY skip still present")
    must(merged.count(early) == 1, "early block must be unique")
    must(merged.index(early) < merged.index(old_gcc), "early block must precede gcc")
    order = [
        "loadrep_params(\"/modules/qcom-scm.ko\"",
        "loadrep(\"/modules/secure_buffer.ko\"",
        "loadrep(\"/modules/iommu-logger.ko\"",
        "loadrep(\"/modules/qcom_iommu_util.ko\"",
        "loadrep_params(\"/modules/arm_smmu.ko\"",
    ]
    positions = [early.index(item) for item in order]
    must(positions == sorted(positions), "early block internal order")

    stats = {
        "stage_a_lines": stage_a.count("\n"),
        "scm_block_lines": scm_block.count("\n"),
        "ssphy_block_lines": ssphy_block.count("\n"),
        "s2_insert_lines": D3_CODE.count("\n"),
        "merged_lines": merged.count("\n"),
    }
    return merged, stats, early


def compile_init(source: Path, output: Path) -> None:
    cmd = [
        CLANG, "--target=aarch64-linux-gnu", "-fuse-ld=lld", "-nostdlib",
        "-static", "-fno-pie", "-fno-builtin",
        "-Werror=implicit-function-declaration", "-Wl,-e,_start",
        "-Wl,--build-id=none", "-O2", "-o", str(output), str(source),
    ]
    result = subprocess.run(cmd, capture_output=True, text=True)
    (LOG / "init-compile.log").write_text(
        "$ " + " ".join(cmd) + "\n" + result.stdout + result.stderr
    )
    must(result.returncode == 0, "init compile failed; see logs/init-compile.log")


def parse_newc(data: bytes) -> list[dict]:
    rows = []
    off = 0
    while off + 110 <= len(data):
        header = data[off:off + 110]
        must(header[:6] == b"070701", f"bad newc magic at {off}")
        fields = [int(header[6 + i * 8:14 + i * 8], 16) for i in range(13)]
        namesize, size = fields[11], fields[6]
        name_off = off + 110
        name = data[name_off:name_off + namesize - 1].decode()
        if name == "TRAILER!!!":
            rows.append({"name": name, "fields": fields, "data": b"", "trailer": True})
            break
        file_off = (name_off + namesize + 3) & ~3
        end = file_off + size
        must(end <= len(data), f"truncated entry {name}")
        rows.append({
            "name": name,
            "fields": fields,
            "data": data[file_off:end],
            "trailer": False,
        })
        off = (end + 3) & ~3
    else:
        raise SystemExit("FAIL: no newc trailer")
    return rows


def newc_bytes(rows: list[dict]) -> bytes:
    out = bytearray()
    for row in rows:
        fields = list(row["fields"])
        namesize = len(row["name"].encode()) + 1
        size = len(row["data"])
        if row["trailer"]:
            name = b"TRAILER!!!\0"
            fields = [0, 0, 0, 0, 1, 0, 0, 0, 0, 0, 0, len(name), 0]
            payload = b""
        else:
            name = row["name"].encode() + b"\0"
            fields[6] = size
            fields[11] = namesize
            payload = row["data"]
        header = b"070701" + b"".join(f"{value:08x}".encode() for value in fields)
        must(len(name) == fields[11], f"namesize mismatch for {row['name']}")
        out += header
        out += name
        out += b"\0" * ((4 - (110 + len(name)) % 4) % 4)
        out += payload
        out += b"\0" * ((4 - len(payload) % 4) % 4)
    return bytes(out)


def verify_dtb(dtb_path: Path) -> dict:
    root, header = fdt_probe.parse_dtb(dtb_path.read_bytes())
    ssusb = fdt_probe.ssusb_report(root)
    must(ssusb["node_present"], "ssusb node missing")
    must(ssusb["iommus_present"], "ssusb iommus missing")
    must(ssusb["iommus_hex"] == "000000470000000000000000",
         f"ssusb iommus bytes {ssusb['iommus_hex']}")
    must(ssusb["phandle_target_path"] == "/soc/apps-smmu@15000000",
         f"iommus phandle target {ssusb['phandle_target_path']}")
    must(ssusb["target_iommu_cells"] == 2, "apps-smmu #iommu-cells")
    must(ssusb["iommus_args_match_cells"], "iommus arg count")
    must(ssusb["target_skip_init"], "apps-smmu qcom,skip-init missing")
    must(ssusb["target_compatible"] == "qcom,qsmmu-v500", "apps-smmu compatible")
    must(ssusb["dwc3_child_present"], "dwc3 child missing")
    must(ssusb["dwc3_dr_mode"] == "otg", f"dwc3 dr_mode {ssusb['dwc3_dr_mode']}")
    must(fdt_probe.find(root, "/firmware/qcom_scm") is not None,
         "/firmware/qcom_scm node missing (SCM provider needs it)")

    s1_root, _ = fdt_probe.parse_dtb((D1 / "d2/dtb-v3e.dtb").read_bytes())
    diff = canonical_diff(s1_root, root)
    must(diff["paths_equal"] and diff["path_count"] == 3543, "DT node set changed")
    must(diff["added_properties"] == [["/soc/ssusb@a600000", "iommus"]],
         f"unexpected DT additions {diff['added_properties']}")
    must(not diff["removed_properties"], f"unexpected DT removals {diff['removed_properties']}")
    must(not diff["changed_property_values"],
         f"unexpected DT value changes {diff['changed_property_values']}")
    return {
        "header": header,
        "ssusb": ssusb,
        "qcom_scm_node_present": True,
        "node_count": fdt_probe.canonical(root).__len__(),
        "property_count": sum(len(n.props) for n in root.walk()),
        "diff_vs_s1": diff,
        "apps_smmu_skip_init": ssusb["target_skip_init"],
    }


def main() -> int:
    OUT.mkdir(exist_ok=True)
    LOG.mkdir(exist_ok=True)
    EV.mkdir(exist_ok=True)

    # ---- pinned inputs ----
    pinned = [
        ("arm_b_kernel", ARM_B / "kernel.Image"),
        ("scm_r1_kernel", SCM_R1 / "kernel.Image"),
        ("stage_a_kernel", STAGE_A / "kernel.Image"),
        ("stage_a_dtb", STAGE_A / "dtb-v3e.dtb"),
        ("scm_r1_dtb", SCM_R1 / "dtb-v3e.dtb"),
        ("arm_b_dtb", ARM_B / "dtb-v3e.dtb"),
        ("stage_a_cpio", STAGE_A / "initramfs-kcap.cpio.gz"),
        ("cmdline", STAGE_A / "cmdline.txt"),
        ("s1_dtb", D1 / "d2/dtb-v3e.dtb"),
        ("s2_dtb", D1 / "d1e/dtb-v3e.dtb"),
        ("d3_insert", D3_CODE_ORIGIN),
        ("s2_insert", TASK / "builder/s2_insert.c"),
        ("arm_smmu_ko", ARM_SMMU_KO),
    ]
    for key, path in pinned:
        must(path.exists(), f"missing pinned input {path}")
        actual = sha(path)
        must(actual == EXPECTED[key], f"{path} hash {actual} != {EXPECTED[key]}")

    must(EXPECTED["arm_b_kernel"] != EXPECTED["stage_a_kernel"],
         "Arm B kernel must differ from baseline")
    must(
        sha(STAGE_A_TASK / "source/kernel/kernel-Module.symvers")
        == EXPECTED["kernel_symvers"],
        "kernel Module.symvers changed",
    )
    must(
        sha(STAGE_A_TASK / "source/kernel/peer-Module.symvers")
        == EXPECTED["peer_symvers"],
        "peer Module.symvers changed",
    )

    # ---- DTB gate (before the expensive initramfs work) ----
    dtb_source = D1 / "d1e/dtb-v3e.dtb"
    (TASK / "dtb/s2_source.dtb").write_bytes(dtb_source.read_bytes())
    dtb_facts = verify_dtb(dtb_source)

    # ---- init source ----
    source, stats, early_block = build_init_source()
    init_c = OUT / "init_kexecfull.c"
    init_bin = OUT / "init_kexecfull"
    init_c.write_text(source)
    compile_init(init_c, init_bin)

    # ---- initramfs ----
    rows = parse_newc(gzip.decompress((STAGE_A / "initramfs-kcap.cpio.gz").read_bytes()))
    modules = sorted(
        row["name"][len("modules/"):]
        for row in rows
        if row["name"].startswith("modules/") and row["name"].endswith(".ko")
    )

    overlays = {}
    for name, (archive, expected_sha) in MODULE_OVERLAY.items():
        target = [row for row in rows if row["name"] == name]
        must(len(target) == 1, f"overlay target {name} not unique")
        source_rows = parse_newc(gzip.decompress(archive.read_bytes()))
        donors = [row for row in source_rows if row["name"] == name]
        must(len(donors) == 1, f"overlay source {name} not unique")
        must(sha_bytes(donors[0]["data"]) == expected_sha,
             f"overlay hash mismatch for {name}: {sha_bytes(donors[0]['data'])}")
        must(donors[0]["data"] != target[0]["data"], f"overlay is a no-op for {name}")
        target[0]["data"] = donors[0]["data"]
        overlays[name] = {"source": str(archive), "sha256": expected_sha}

    init_row = [row for row in rows if row["name"] == "init"]
    must(len(init_row) == 1, "exactly one init entry")
    init_row[0]["data"] = init_bin.read_bytes()

    template = next(row for row in rows if row["name"] == "modules/qcom-scm.ko")
    trailer_at = next(i for i, row in enumerate(rows) if row["trailer"])
    added = []
    for offset, (name, (path, expected)) in enumerate(DIST_MODULES.items()):
        blob = path.read_bytes()
        must(sha_bytes(blob) == expected, f"dist module hash {name}")
        fields = list(template["fields"])
        fields[0] = fields[0] + offset + 1  # distinct ino
        rows.insert(trailer_at + offset, {
            "name": name, "fields": fields, "data": blob, "trailer": False,
        })
        added.append(name)
    must(len(added) == 5, "dist overlay count")
    modules = sorted(
        row["name"][len("modules/"):]
        for row in rows
        if row["name"].startswith("modules/") and row["name"].endswith(".ko")
    )
    must(modules == REQUIRED_MODULES,
         f"module set mismatch: {sorted(set(modules) ^ set(REQUIRED_MODULES))}")
    must(len(modules) == 39, f"expected 39 modules, got {len(modules)}")
    must("dwc3-no-pullup.ko" not in modules, "dwc3-no-pullup.ko still packed")

    arm_smmu_row = next(row for row in rows if row["name"] == "modules/arm_smmu.ko")
    must(sha_bytes(arm_smmu_row["data"]) == EXPECTED["arm_smmu_ko"],
         "packed arm_smmu.ko is not the pinned skip-init module")
    must(b"qcom,skip-init" in arm_smmu_row["data"],
         "packed arm_smmu.ko lacks the qcom,skip-init option string")

    cpio = newc_bytes(rows)
    cpio_gz = gzip.compress(cpio, compresslevel=9, mtime=0)
    (OUT / "initramfs-kcap.cpio").write_bytes(cpio)
    (OUT / "initramfs-kcap.cpio.gz").write_bytes(cpio_gz)

    # ---- kernel / dtb / cmdline ----
    (OUT / "kernel.Image").write_bytes((ARM_B / "kernel.Image").read_bytes())
    (OUT / "dtb-v3e.dtb").write_bytes(dtb_source.read_bytes())
    dtb_path = OUT / "dtb-v3e.dtb"
    must(sha(dtb_path) == EXPECTED["s2_dtb"], f"S2 dtb hash {sha(dtb_path)}")
    (OUT / "cmdline.txt").write_bytes((STAGE_A / "cmdline.txt").read_bytes())
    (OUT / "modules.dep").write_bytes(
        next(row["data"] for row in rows if row["name"] == "modules/modules.dep")
    )

    # ---- boot image ----
    image = OUT / "s2-iommus.img"
    pack = subprocess.run(
        [
            sys.executable,
            str(STAGE_A / "pack_boot.py"),
            str(image),
            str(OUT / "kernel.Image"),
            str(OUT / "initramfs-kcap.cpio.gz"),
            str(OUT / "dtb-v3e.dtb"),
            (OUT / "cmdline.txt").read_text().strip(),
        ],
        capture_output=True,
        text=True,
    )
    (LOG / "pack_boot.log").write_text(pack.stdout + pack.stderr)
    must(pack.returncode == 0, "boot image pack failed; see logs/pack_boot.log")

    provenance = {
        "package": "msm-dwc3-s2-iommus",
        "derived_from": "build_s1_early.py",
        "device_operations_performed": False,
        "boot_authorized": False,
        "inputs": {
            "arm_b_package": str(ARM_B),
            "scm_r1_package": str(SCM_R1),
            "stage_a_package": str(STAGE_A),
            "dtb_source": str(dtb_source),
            "s2_insert": str(TASK / "builder/s2_insert.c"),
            "d3_insert_origin": str(D3_CODE_ORIGIN),
            "arm_smmu_module": str(ARM_SMMU_KO),
        },
        "kernel_image_sha256": sha(OUT / "kernel.Image"),
        "dtb_sha256": sha(OUT / "dtb-v3e.dtb"),
        "s1_dtb_sha256": EXPECTED["s1_dtb"],
        "init_source_sha256": sha(init_c),
        "init_binary_sha256": sha(init_bin),
        "initramfs_cpio_sha256": sha_bytes(cpio),
        "initramfs_cpio_gz_sha256": sha(OUT / "initramfs-kcap.cpio.gz"),
        "boot_image_sha256": sha(image),
        "boot_image_size": image.stat().st_size,
        "cmdline_sha256": sha(OUT / "cmdline.txt"),
        "module_count": len(modules),
        "modules": modules,
        "module_overlays": overlays,
        "init_source_stats": stats,
        "early_arm_smmu_block_sha256": sha_bytes(early_block.encode()),
        "early_arm_smmu_block": early_block,
        "dtb_facts": dtb_facts,
        "checks": {
            "scm_gate_present": "static int scm_runtime_dt_gate(void)" in source,
            "iommu_stage_present": "stagea_iommu_load_sequence();" in source,
            "ssphy_load_present": 'loadrep("/modules/phy-msm-ssusb-qmp.ko");' in source,
            "gadget_configfs_acm_present": "configure_acm_gadget();" in source,
            "gadget_udc_write_present": 'gadget_write_step("write_UDC"' in source,
            "gadget_enumeration_wait_present": "nsleep(6);" in source,
            "gadget_step_logging_present": "FX3DIAG: GADGET step=" in source,
            "dwc3_no_pullup_absent": "dwc3-no-pullup" not in source,
            "early_arm_smmu_before_gcc": source.index(early_block) < source.index(
                '\tloadrep("/modules/gcc-sm8250.ko");\n'),
            "s2_dt_iommus_probe_present": "FX3S2: dt_ssusb_iommus=" in source,
            "packed_arm_smmu_is_pinned": True,
            "packed_dwc3_no_pullup_absent": True,
        },
    }
    (OUT / "build-provenance.json").write_text(
        json.dumps(provenance, indent=2, sort_keys=True) + "\n"
    )
    print(json.dumps({k: v for k, v in provenance.items()
                      if k not in ("modules", "dtb_facts")}, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
