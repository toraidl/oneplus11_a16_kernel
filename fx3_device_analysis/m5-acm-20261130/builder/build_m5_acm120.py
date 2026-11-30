#!/usr/bin/env python3
"""Build M5: S2 (iommus + real pullup) plus a device-side ACM ttyGS0 echo.

Derived from s2-iommus-20261130/builder/build_s2_iommus.py.  Intended
deltas against S2 are limited to:

  init source : s2_insert.c -> m5_insert.c (one banner line)
  helpers     : d3_gadget_helpers.c -> d3 + m5_acm_helpers.c fragment,
                with the fixed 6 s enumeration sleep replaced by the
                bounded 10 s tty wait + 30 s echo/observation window
  early _start: one m5_dev_early() call right after the sysfs mount
  image       : s2-iommus.img -> m5-acm.img
  package     : msm-dwc3-s2-iommus -> msm-dwc3-m5-acm

Untouched and re-asserted: Arm-B kernel, d1e DTB (ssusb iommus),
SCM-r1 gate, Stage-A IOMMU CMA sequence, Arm-B SSPHY block, early
arm_smmu block before gcc-sm8250, real pullup, 39-module set.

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
OUT = TASK / "m5_acm120"
LOG = OUT / "logs"
EV = OUT / "evidence"

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fdt_probe  # noqa: E402

D1 = ANALYSIS / "msm-dwc3-consumer-stage-d1-20261129"
S2 = ANALYSIS / "s2-iommus-20261130"
ARM_B = ANALYSIS / "usb-phy-core-controlled-pair-20261129/packages/arm-b-patched"
SCM_R1 = ANALYSIS / "scm-readiness-candidate-r1-20261129/candidate"
STAGE_A = ANALYSIS / "iommu-cma-provider-stage-a-r1-20261129/candidate"
STAGE_A_TASK = ANALYSIS / "iommu-cma-provider-stage-a-r1-20261129"
ARM_SMMU_KO = (
    ANALYSIS / "arm_smmu-breadcrumb-20261129/kernel/drivers/iommu/arm/arm-smmu/arm_smmu.ko"
)
IKCONFIG = Path(
    "/home/bruce/kernel_build/oneplus11_a16/kernel_platform/common/scripts/extract-ikconfig"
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
    "m5_dtb": "33e261e6895cb986a9edaceb751f7eb707c3bfde2d73e063bf57a4e547c1132d",
    "stage_a_cpio": "23651fa3c0d5d841f3f75593464aad0a1ad20dd6aa42b222b94c5a90f7718ff3",
    "cmdline": "91fce6a370f0f8d4cba3a7685c3db05a90fae7554498a9d4e19c3024914b1e27",
    "kernel_symvers": "b728e000817dc26692a2a6f2dd69fbd8104a47e83cbbcd764f29a23dd79ea90f",
    "peer_symvers": "925ddca2c4bde9d8c9b1e902e74e3119194cc33036a1dfe2164204394b1512ae",
    "d3_insert": "b4284ff76a7b876667cd77b7c3ac54d71cc3ca6b48869c345d6c2e3e0f459173",
    "s2_insert": "3636a1ff32fd542181b1347f5b56eeb517d2db96a26940a456c59adb84fe337f",
    "m5_insert": "56ab76f241a66c8a36e2a25011f883a401edd9dad10c6bc8ead602b68c46c2fb",
    "d3_gadget_helpers": "c77a4b1ab0e5053b085ce076931a12bfc0a16236a32046c88889d417070f55a3",
    "m5_acm_helpers": "5db5eee7e337ff524daddf89c25869c3e4cf6fd367fae06884a5561d4fa7169c",
    "fdt_probe": "ffda522b7555cb0943307f525c96fccce84f5d1927ea9c51d18b34d7a267655b",
    "s2_init_source": "493af7fc6c8987cd2784b32f0f0d498946868bc40b2c2bc31e7a8654526c2281",
    "s2_image": "3aacacb2c6323a596da96300d505ba1e3ad4520a82ed44ca138782eade901a6d",
    "arm_smmu_ko": "926183900bf8cb83bd56f807644aa60a27546a7086eda1be4b1735241cf04b86",
    "qcom_scm_overlay": "8eefb6e0332de34f04f2bd20c831e03646d9460e9e9bdec137a061675cbae445",
    "acm_probe": "bb6d6f72e9251815c1f56b80978ccf2889f29d1ed6c8a83ad482be17915f9b61",
}

S2_BANNER = (
    '\tklog("FX3ISO: phase=msm-dwc3-s2-iommus; ssphy_load=1 '
    'arm_smmu_load=early-skip-init dwc3_load=1 gdsc_only=0 phy_init=allowed '
    'dt_ssusb_iommus=present iommu_dma=atomic gadget_pullup=real '
    'udc=observed gadget=configfs-acm\\n");'
)

# 40 -> 39: dwc3-no-pullup.ko is deliberately absent (same set as S2).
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

M5_CODE = (TASK / "builder/m5_insert.c").read_text()
M5_CODE_ORIGIN = S2 / "builder/s2_insert.c"
M5_HELPER_FRAGMENT = (TASK / "builder/m5_acm_helpers.c").read_text()
D3_HELPERS_PATH = D1 / "builder/d3_gadget_helpers.c"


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


def derive_gadget_helpers() -> tuple[str, dict]:
    d3 = D3_HELPERS_PATH.read_text()
    frag = M5_HELPER_FRAGMENT
    anchor = "static void configure_acm_gadget(void){"
    must(d3.count(anchor) == 1, "d3 configure anchor")
    must(d3.count("\tnsleep(6);\n") == 1, "d3 enumeration sleep")
    run_snippet = (
        "\tif(bind_ok)m5_acm_run();\n"
        "\telse klog(\"FX3DIAG: ACM-ECHO skipped reason=write_UDC_failed\\n\");\n"
    )
    base = d3.replace("\tnsleep(6);\n", run_snippet, 1)
    merged = d3.replace(anchor, frag.rstrip() + "\n\n" + anchor, 1)
    merged = replace_once(merged, "\tnsleep(6);\n", run_snippet,
                          "M5 replaces six-second enumeration sleep")
    reconstructed = merged.replace(frag.rstrip() + "\n\n", "", 1)
    must(reconstructed == base,
         "derived helper differs from d3 outside the M5 fragment/sleep line")
    for fn in (
        "gadget_cstr_len", "gadget_log_step", "gadget_write_raw",
        "gadget_write_step", "gadget_mkdir_step", "gadget_symlink_step",
        "gadget_mount_configfs", "gadget_verify_udc", "diag_sdam_rw",
        "configure_acm_gadget", "m5_dev_early", "m5_ttygs_node",
        "m5_acm_child", "m5_acm_run", "m5_iommu_snapshot",
    ):
        must(fn + "(" in merged, f"derived helper missing {fn}")
    must(merged.count("static inline long sc6(") == 1, "sc6 definition")
    must(merged.count("static void configure_acm_gadget(void){") == 1,
         "configure_acm_gadget duplicate")
    must(merged.index("static void m5_acm_run(void)") <
         merged.index("static void configure_acm_gadget(void)"),
         "m5_acm_run must precede configure_acm_gadget")
    stats = {
        "d3_lines": d3.count("\n"),
        "fragment_lines": frag.count("\n"),
        "merged_lines": merged.count("\n"),
        "replaced_line": "nsleep(6) -> if(bind_ok)m5_acm_run()/skip log",
    }
    return merged, stats


def build_init_source() -> tuple[str, dict, str, str, dict]:
    stage_a = (STAGE_A / "init_kexecfull.c").read_text()
    scm = (SCM_R1 / "init_kexecfull.c").read_text()
    arm_b = (ARM_B / "init_kexecfull.c").read_text()

    # 1. SCM r1 provider gate block, verbatim, before the shared helpers.
    scm_start = scm.index("/* SCM readiness S0 runtime gates:")
    scm_end = scm.index("/* Shared by the freestanding init and host fixture harness. */")
    scm_block = scm[scm_start:scm_end]

    helpers, helper_stats = derive_gadget_helpers()

    anchor = "/* Shared by the freestanding init and host fixture harness. */"
    must(stage_a.count(anchor) == 1, "stage-a shared-helper anchor")
    merged = stage_a.replace(anchor, scm_block + helpers + anchor, 1)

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

    # 5. Combined phase: replace the Stage-A phase banner with M5 code.
    c_phase_end = merged.index("\n", merged.index(
        '\tklog("FX3ISO: phase=iommu-cma-provider-stage-a;')) + 1
    c_phase_start = merged.rindex("\n", 0, merged.index(
        '\tklog("FX3ISO: phase=iommu-cma-provider-stage-a;')) + 1
    merged = merged[:c_phase_start] + M5_CODE + merged[c_phase_end:]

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

    # 7. M5 early /dev preparation, immediately after the sysfs mount.
    merged = replace_once(
        merged,
        '\tsc5(SYS_mount,(long)"sysfs",(long)"/sys",(long)"sysfs",0,0);\n',
        '\tsc5(SYS_mount,(long)"sysfs",(long)"/sys",(long)"sysfs",0,0);\n'
        '\tm5_dev_early();\n',
        "M5 early devtmpfs call",
    )

    # 8. Assertions on the merged source (S2 invariants first).
    for needle, label in [
        ("static int scm_runtime_dt_gate(void)", "scm gate"),
        ("static int scm_postload_gate(void)", "scm postload"),
        ("scm_capture_and_handoff:", "capture label"),
        ("static void configure_acm_gadget(void)", "gadget configurator"),
        ("GADGET_ROOT \"/UDC\"", "gadget UDC path"),
        ("m5_acm_run();", "M5 echo window"),
        ("if(bind_ok)m5_acm_run();", "conditional ACM start after write_UDC"),
        ("ACM-ECHO skipped reason=write_UDC_failed", "ACM skip log"),
        ("stagea_iommu_load_sequence();", "stage-a sequence"),
        ("loadrep_params(\"/modules/arm_smmu.ko\",\"disable_bypass=0\")", "early arm_smmu"),
        ("FX3S2: dt_ssusb_iommus=", "S2 dt probe"),
        ("gadget_pullup=real", "S2 banner pullup"),
        ("dt_ssusb_iommus=present", "S2 banner iommus"),
        ("acm_echo=ttygs0", "M5 banner echo"),
        ("m5_dev_early();", "M5 early dev call"),
        ("static void m5_dev_early(void)", "M5 dev helper"),
        ("/sys/class/tty/ttyGS0/dev", "M5 ttyGS sysfs dev"),
        ("M5_TTY_WAIT_S 10", "M5 tty wait limit"),
        ("M5_ACM_SECONDS 120", "M5 echo window"),
        ("/dev/ttyGS0", "M5 tty node"),
        ("mknodat", "M5 mknod syscall"),
        ("ACM-ECHO ready", "M5 ready log"),
        ("ACM-ECHO bytes=", "M5 bytes log"),
        ("ACM-ECHO verdict=", "M5 verdict log"),
        ("Adding to iommu group 0", "S2 anchor group0"),
        ("dwc3 msm iommu domain not available", "S2 anchor dwc3 domain"),
        ("/sys/kernel/debug/devices_deferred", "debugfs deferred"),
        ("/sys/kernel/iommu_groups/0/devices", "iommu group0 sysfs"),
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
    must(merged.count("nsleep(6);") == 0, "old six-second sleep still present")
    must(merged.count("m5_acm_run();") == 1, "m5_acm_run call count")
    must(merged.index("m5_dev_early();") < merged.index('klog("FX3DIAG: init-alive\\n");'),
         "m5_dev_early must precede init-alive")
    must(merged.index("m5_dev_early();") > merged.index(
        'sc5(SYS_mount,(long)"sysfs"'), "m5_dev_early after sysfs")

    # 9. Prove almost every S2 init line is retained verbatim: the only
    #    removed S2 lines must be the old 6 s sleep and the old banner.
    s2_src = (S2 / "s2_iommus/init_kexecfull.c").read_text()
    missing = sorted(set(s2_src.splitlines()) - set(merged.splitlines()))
    allowed = sorted({"\tnsleep(6);", S2_BANNER})
    must(missing == allowed,
         f"unexpected S2 line deletions: {sorted(set(missing) - set(allowed))}")
    must(S2_BANNER in s2_src, "S2 banner anchor not found in S2 init source")

    stats = {
        "stage_a_lines": stage_a.count("\n"),
        "scm_block_lines": scm_block.count("\n"),
        "ssphy_block_lines": ssphy_block.count("\n"),
        "m5_insert_lines": M5_CODE.count("\n"),
        "m5_fragment_lines": M5_HELPER_FRAGMENT.count("\n"),
        "merged_lines": merged.count("\n"),
        "s2_missing_lines": missing,
        **helper_stats,
    }
    return merged, stats, early, helpers, helper_stats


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


def kernel_config_facts() -> dict:
    result = subprocess.run(
        [str(IKCONFIG), str(ARM_B / "kernel.Image")],
        capture_output=True, text=True,
    )
    text = result.stdout
    (LOG / "kernel-ikconfig.txt").write_text(text)
    must(result.returncode == 0 and "CONFIG_USB_CONFIGFS_ACM" in text,
         "extract-ikconfig failed on the Arm-B kernel")
    facts = {
        "source": str(ARM_B / "kernel.Image"),
        "ikconfig_tool": str(IKCONFIG),
        "devtmpfs_enabled": "CONFIG_DEVTMPFS=y" in text,
        "devtmpfs_disabled": "# CONFIG_DEVTMPFS is not set" in text,
        "usb_configfs_acm": "CONFIG_USB_CONFIGFS_ACM=y" in text,
        "usb_f_acm": "CONFIG_USB_F_ACM=y" in text,
        "usb_u_serial": "CONFIG_USB_U_SERIAL=y" in text,
        "iommu_debugfs": "CONFIG_IOMMU_DEBUGFS=y" in text,
        "arm_smmu_selftest": "CONFIG_ARM_SMMU_SELFTEST=y" in text,
        "msm_tz_smmu": "CONFIG_MSM_TZ_SMMU=y" in text,
        "log_buf_shift_17": "CONFIG_LOG_BUF_SHIFT=17" in text,
        "debug_fs": "CONFIG_DEBUG_FS=y" in text,
    }
    must(facts["devtmpfs_disabled"],
         "controlled kernel unexpectedly enables DEVTMPFS; mknod fallback test would be moot")
    must(facts["usb_configfs_acm"] and facts["usb_f_acm"] and facts["usb_u_serial"],
         "configfs ACM / u_serial missing from the controlled kernel")
    must(not facts["iommu_debugfs"],
         "IOMMU debugfs is enabled; the dmesg fallback design assumes it is not")
    return facts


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
        ("m5_dtb", D1 / "d1e/dtb-v3e.dtb"),
        ("d3_insert", D1 / "builder/d3_insert.c"),
        ("s2_insert", M5_CODE_ORIGIN),
        ("m5_insert", TASK / "builder/m5_insert.c"),
        ("d3_gadget_helpers", D3_HELPERS_PATH),
        ("m5_acm_helpers", TASK / "builder/m5_acm_helpers.c"),
        ("fdt_probe", TASK / "builder/fdt_probe.py"),
        ("acm_probe", TASK / "acm_probe.py"),
        ("s2_init_source", S2 / "s2_iommus/init_kexecfull.c"),
        ("s2_image", S2 / "s2_iommus/s2-iommus.img"),
        ("arm_smmu_ko", ARM_SMMU_KO),
    ]
    for key, path in pinned:
        must(path.exists(), f"missing pinned input {path}")
        actual = sha(path)
        must(actual == EXPECTED[key], f"{path} hash {actual} != {EXPECTED[key]}")
    probe = TASK / "acm_probe.py"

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

    # ---- M5 insert must differ from S2 only in the final banner ----
    s2_insert_lines = M5_CODE_ORIGIN.read_text().splitlines()
    m5_insert_lines = M5_CODE.splitlines()
    must(len(s2_insert_lines) == len(m5_insert_lines), "m5_insert line count changed")
    changed = [(a, b) for a, b in zip(s2_insert_lines, m5_insert_lines) if a != b]
    must(len(changed) == 1, f"m5_insert has {len(changed)} changed lines, expected 1")
    must(changed[0][0] == S2_BANNER, "m5_insert change is not the S2 banner")
    must("phase=msm-dwc3-m5-acm" in changed[0][1], "m5 banner missing phase name")

    # ---- kernel config facts (DEVTMPFS / ACM / IOMMU debugfs) ----
    cfg = kernel_config_facts()

    # ---- DTB gate (before the expensive initramfs work) ----
    dtb_source = D1 / "d1e/dtb-v3e.dtb"
    (TASK / "dtb/m5_source.dtb").write_bytes(dtb_source.read_bytes())
    dtb_facts = verify_dtb(dtb_source)

    # ---- init source ----
    source, stats, early_block, helpers, helper_stats = build_init_source()
    init_c = OUT / "init_kexecfull.c"
    init_bin = OUT / "init_kexecfull"
    (OUT / "m5_gadget_helpers.c").write_text(helpers)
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

    dev_kmsg = [row for row in rows if row["name"] == "dev/kmsg"]
    must(len(dev_kmsg) == 1, "initramfs dev/kmsg missing")

    cpio = newc_bytes(rows)
    cpio_gz = gzip.compress(cpio, compresslevel=9, mtime=0)
    (OUT / "initramfs-kcap.cpio").write_bytes(cpio)
    (OUT / "initramfs-kcap.cpio.gz").write_bytes(cpio_gz)

    # ---- kernel / dtb / cmdline ----
    (OUT / "kernel.Image").write_bytes((ARM_B / "kernel.Image").read_bytes())
    (OUT / "dtb-v3e.dtb").write_bytes(dtb_source.read_bytes())
    dtb_path = OUT / "dtb-v3e.dtb"
    must(sha(dtb_path) == EXPECTED["m5_dtb"], f"M5 dtb hash {sha(dtb_path)}")
    (OUT / "cmdline.txt").write_bytes((STAGE_A / "cmdline.txt").read_bytes())
    (OUT / "modules.dep").write_bytes(
        next(row["data"] for row in rows if row["name"] == "modules/modules.dep")
    )

    # ---- boot image ----
    image = OUT / "m5-acm120.img"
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
        "package": "msm-dwc3-m5-acm",
        "stage": "M5",
        "derived_from": str(S2 / "builder/build_s2_iommus.py"),
        "device_operations_performed": False,
        "boot_authorized": False,
        "inputs": {
            "arm_b_package": str(ARM_B),
            "scm_r1_package": str(SCM_R1),
            "stage_a_package": str(STAGE_A),
            "dtb_source": str(dtb_source),
            "m5_insert": str(TASK / "builder/m5_insert.c"),
            "m5_insert_origin": str(M5_CODE_ORIGIN),
            "d3_gadget_helpers": str(D3_HELPERS_PATH),
            "m5_acm_helpers": str(TASK / "builder/m5_acm_helpers.c"),
            "arm_smmu_module": str(ARM_SMMU_KO),
            "s2_image": str(S2 / "s2_iommus/s2-iommus.img"),
            "host_probe": str(TASK / "acm_probe.py"),
        },
        "kernel_image_sha256": sha(OUT / "kernel.Image"),
        "host_probe_sha256": sha(probe),
        "dtb_sha256": sha(OUT / "dtb-v3e.dtb"),
        "s1_dtb_sha256": EXPECTED["s1_dtb"],
        "init_source_sha256": sha(init_c),
        "init_binary_sha256": sha(init_bin),
        "initramfs_cpio_sha256": sha_bytes(cpio),
        "initramfs_cpio_gz_sha256": sha(OUT / "initramfs-kcap.cpio.gz"),
        "boot_image_sha256": sha(image),
        "boot_image_size": image.stat().st_size,
        "cmdline_sha256": sha(OUT / "cmdline.txt"),
        "host_probe_sha256": sha(TASK / "acm_probe.py"),
        "module_count": len(modules),
        "modules": modules,
        "module_overlays": overlays,
        "kernel_config_facts": cfg,
        "acm_design": {
            "devtmpfs_enabled_in_kernel": cfg["devtmpfs_enabled"],
            "devtmpfs_mount_attempted": True,
            "ttygs0_node_fallback": "mknodat(/dev/ttyGS0, c, major:minor from /sys/class/tty/ttyGS0/dev)",
            "tty_wait_limit_s": 10,
            "echo_window_s": 30,
            "acm_block_max_s": 10 + 30,
            "echo_prefix": "FX3ACM:",
            "host_ping": "FX3-ACM-PING\\n",
            "expected_host_match": "FX3ACM:FX3-ACM-PING",
            "dmesg_fault_scan": True,
            "iommu_debugfs_expected": cfg["iommu_debugfs"],
            "group0_sysfs_probe": "/sys/kernel/iommu_groups/0/devices",
            "anchors_retained": [
                "Adding to iommu group 0",
                "dwc3 msm iommu domain not available",
            ],
        },
        "init_source_stats": stats,
        "m5_helper_stats": helper_stats,
        "s2_missing_lines": stats["s2_missing_lines"],
        "early_arm_smmu_block_sha256": sha_bytes(early_block.encode()),
        "early_arm_smmu_block": early_block,
        "dtb_facts": dtb_facts,
        "checks": {
            "scm_gate_present": "static int scm_runtime_dt_gate(void)" in source,
            "iommu_stage_present": "stagea_iommu_load_sequence();" in source,
            "ssphy_load_present": 'loadrep("/modules/phy-msm-ssusb-qmp.ko");' in source,
            "gadget_configfs_acm_present": "configure_acm_gadget();" in source,
            "gadget_udc_write_present": 'gadget_write_step("write_UDC"' in source,
            "gadget_verify_udc_present": "gadget_verify_udc()" in source,
            "gadget_step_logging_present": "FX3DIAG: GADGET step=" in source,
            "dwc3_no_pullup_absent": "dwc3-no-pullup" not in source,
            "early_arm_smmu_before_gcc": source.index(early_block) < source.index(
                '\tloadrep("/modules/gcc-sm8250.ko");\n'),
            "s2_dt_iommus_probe_present": "FX3S2: dt_ssusb_iommus=" in source,
            "dev_early_before_init_alive": source.index("m5_dev_early();") < source.index(
                'klog("FX3DIAG: init-alive\\n");'),
            "devtmpfs_mount_present": 'sc5(SYS_mount,(long)"devtmpfs"' in source,
            "kmsg_safety_net_present": 'm5_mknod_chr("/dev/kmsg",1,11' in source,
            "ttygs_mknod_present": '"/sys/class/tty/ttyGS0/dev"' in source,
            "acm_echo_present": "FX3DIAG: ACM-ECHO ready" in source,
            "acm_verdict_present": "FX3DIAG: ACM-ECHO verdict=" in source,
            "smmu_fault_scan_present": 'm5_word_ci(line,"fault")' in source,
            "group0_probe_present": "/sys/kernel/iommu_groups/0/devices" in source,
            "packed_arm_smmu_is_pinned": True,
            "packed_dwc3_no_pullup_absent": True,
            "packed_dev_kmsg_present": len(dev_kmsg) == 1,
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
