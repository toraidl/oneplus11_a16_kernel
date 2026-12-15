#!/usr/bin/env python3
"""Stage 5A + Stage 6 + native fx3_mhi_pci vendor baseline packer (2026-12-15).

Starts from the Stage 1-4 cumulative vendor images and bakes:
 - Stage 5A unified modem bring-up: init.class_main.sh, *-modem-bringup.sh
   (mode 0755, owner 0:2000), rc state-machine triggers + fx3 boot_completed start.
 - Stage 6 shutdown-time cpuidle deep-state gate (exec via vendor_qti_init_shell)
   in both init.sm8250-5.15.rc (kebab) and init.fx3-5.15.rc (fx3).
 - Native vendor fx3_mhi_pci.ko (r7, sha256 4dc37423...) loaded by the modem
   MHI service instead of blacklisted mhi_pci_generic (current boot cmdline keeps
   module_blacklist=mhi_pci_generic; no boot image change).
 - Retains all Stage 1-4 cumulative content and gates (netmgr, r7 mhi_pci_generic,
   fx3_mhi_net, rq_stats, mhi_dev_satellite, post_boot-kona/performance, stage1 rc).

Runs full boot+vendor ABI gate, fsck.erofs, and extract-verify Gate G0 with
explicit allowance for the two bringup script mode updates (0644 -> 0755).
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
from pathlib import Path

ROOT = Path("/home/bruce/kernel_build")
import importlib.util

spec = importlib.util.spec_from_file_location(
    "noksu", ROOT / "sm8250_s2idle_fixes/pack-baseline-20261213/pack_noksu_vendor_20261214.py"
)
noksu = importlib.util.module_from_spec(spec)
spec.loader.exec_module(noksu)

BASE = ROOT / "out/sm8250-515opt-stage1234-20261215"
OUT = ROOT / "out/sm8250-515opt-baseline-20261215"
BOOT_DIR = ROOT / "out/sm8250-515opt-stage4-20261215/boot"
EROFS_BIN = ROOT.parent / "coloros_port/bin/Linux/x86_64"
FSCK_EROFS = ROOT.parent / "coloros_port/otatools/bin/fsck.erofs"
ST5 = ROOT / "sm8250_515_opt/stage5_modem_bringup"
KO_FX3_MHI = ROOT / "sm8250_baseband_s2idle_fix/fx3_mhi_pci.ko"
ST6_RC_DIR = ROOT / "sm8250_515_opt/stage6_vendor_baseline"

BASE_SHA = {
    "kebab": "0cb9dd32ce34b1a805db03415d1c26b7de9ca22b844f88148d32dde3dcfa5dac",
    "fx3": "5a35d1d98d3055f7ad275beca5a9f905d7340999ee22743f1cfcd2b5438c5cf9",
}
BOOT_IMG = {
    "kebab": BOOT_DIR / "boot-kebab-5.15-unified-ksulkm-mhir7-20261214.img",
    "fx3": BOOT_DIR / "boot-fx3-5.15-unified-ksulkm-mhir7-20261214.img",
}
BASE_RC_SHA = {
    "kebab": "b92761b8638be8bbf333f9448d9cb0b53f0fc5440e790cd1120073b2a0c0d9f1",
    "fx3": "5c5dd353467b0c24617ae0a54978d42eacf157ace10a14da0e4abb3acf968d49",
}
FINAL_RC_SHA = {
    "kebab": "5aeae30ed77abbd9b4f05211168aa462af7c8141dcbfb397611a1dc18277b15d",
    "fx3": "c8e35a274e1a9cdebfe4fc75aec6601813a41afea9e6a906bb86a9086dc74cf0",
}
BASE_BRINGUP_SHA = {
    "kebab": ("bin/sm8250-modem-bringup.sh", "2cf6bf9ab312de83f4429432244206cd7b6b12197e8e34d2eb2b898867c67285"),
    "fx3": ("bin/fx3-modem-bringup.sh", "e606c2cb412e8cb620a3dc4fdfef23512575292e025206ef8dd3fa24da10ecef"),
}
BASE_CLASSMAIN_SHA = {
    "kebab": "a08f024f05506cd8793fcd99e43285276adf45ea50537d4116b7c7e613d34209",
    "fx3": "a7a4f4ce05a1dcd8ec2b2a41890a8aa1330059bebd9f9edb86dda860b29becf7",
}
RC_REL = {"kebab": "etc/init/hw/init.sm8250-5.15.rc", "fx3": "etc/init/hw/init.fx3-5.15.rc"}
EXPECTED_CTX = {
    "kebab": {"same_process_hal_file": 302, "vendor_qti_init_shell_exec": 15,
              "vendor_firmware_file": 61, "vendor_modinstall-sh_exec": 1},
    "fx3": {"same_process_hal_file": 147, "vendor_qti_init_shell_exec": 15,
            "vendor_firmware_file": 61},
}
EXPECTED_VENDOR_FILE_CTX = {"kebab": 1991, "fx3": 1957}

STAGE5_SUFFIX = """# Stage 5A unified state-machine triggers (compatible with legacy triggers above)
on property:vendor.radio.sm8250_modem_state=waiting_boot_completed
    stop vendor.qcrild
    stop vendor.qcrild2

on property:vendor.radio.sm8250_modem_state=qcril_starting
    start vendor.qcrild
    start vendor.qcrild2

on property:vendor.radio.sm8250_modem_state=radio_ready
    start vendor.qcrild
    start vendor.qcrild2
    start vendor.ims_rtp_daemon
"""

STAGE6_GATE = '''
# Stage 6: shutdown-time cpuidle deep-state gate (zero standby cost)
# Runs via vendor_qti_init_shell because vendor_init lacks file write on
# sysfs_devices_system_cpu under Enforcing.
on property:sys.shutdown.requested=*
    exec u:r:vendor_qti_init_shell:s0 -- /vendor/bin/sh -c "echo 1 > /sys/devices/system/cpu/cpu0/cpuidle/state1/disable && echo 1 > /sys/devices/system/cpu/cpu1/cpuidle/state1/disable && echo 1 > /sys/devices/system/cpu/cpu2/cpuidle/state1/disable && echo 1 > /sys/devices/system/cpu/cpu3/cpuidle/state1/disable && echo 1 > /sys/devices/system/cpu/cpu4/cpuidle/state1/disable && echo 1 > /sys/devices/system/cpu/cpu5/cpuidle/state1/disable && echo 1 > /sys/devices/system/cpu/cpu6/cpuidle/state1/disable && echo 1 > /sys/devices/system/cpu/cpu7/cpuidle/state1/disable"

on shutdown
    exec u:r:vendor_qti_init_shell:s0 -- /vendor/bin/sh -c "echo 1 > /sys/devices/system/cpu/cpu0/cpuidle/state1/disable && echo 1 > /sys/devices/system/cpu/cpu1/cpuidle/state1/disable && echo 1 > /sys/devices/system/cpu/cpu2/cpuidle/state1/disable && echo 1 > /sys/devices/system/cpu/cpu3/cpuidle/state1/disable && echo 1 > /sys/devices/system/cpu/cpu4/cpuidle/state1/disable && echo 1 > /sys/devices/system/cpu/cpu5/cpuidle/state1/disable && echo 1 > /sys/devices/system/cpu/cpu6/cpuidle/state1/disable && echo 1 > /sys/devices/system/cpu/cpu7/cpuidle/state1/disable"
'''


def sha_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def transform_rc(device: str, base_txt: str) -> str:
    txt = base_txt
    old = "mhi_dev_uci mhi_dev_satellite mhi_pci_generic fx3_rmnet_ctl fx3_mhi_net rmnet"
    new = "mhi_dev_uci mhi_dev_satellite fx3_mhi_pci fx3_rmnet_ctl fx3_mhi_net rmnet"
    assert txt.count(old) == 1, f"{device}: unexpected mhi service line count"
    txt = txt.replace(old, new, 1)
    if device == "fx3":
        anchor = (
            "on property:sys.boot_completed=1\n"
            "    exec_start fx3_camera_modules\n"
            "    setprop ctl.restart vendor.camera-provider-2-4\n"
        )
        assert txt.count(anchor) == 1, "fx3 boot_completed anchor"
        txt = txt.replace(anchor, anchor + "    start vendor.fx3_modem_bringup\n", 1)
    txt = txt.rstrip("\n") + "\n" + STAGE5_SUFFIX + STAGE6_GATE
    return txt


def update_fs_line(fs_path: Path, rel: str, uid: int, gid: int, mode: int) -> None:
    key = f"vendor/{rel}"
    lines = fs_path.read_text().splitlines()
    newline = f"{key} {uid} {gid} {mode:04o}"
    hits = [i for i, l in enumerate(lines) if l.split() and l.split()[0] == key]
    assert len(hits) == 1, f"fs_config entry {key} hits={hits}"
    lines[hits[0]] = newline
    fs_path.write_text("\n".join(lines) + "\n")


def append_fs_line(fs_path: Path, rel: str, uid: int, gid: int, mode: int) -> None:
    key = f"vendor/{rel}"
    lines = fs_path.read_text().splitlines()
    assert not any(l.split() and l.split()[0] == key for l in lines), f"duplicate fs entry {key}"
    fs_path.write_text("\n".join(lines + [f"{key} {uid} {gid} {mode:04o}"]) + "\n")


def append_fc_line(fc_path: Path, rel: str, con: str) -> None:
    esc = re.escape(f"/vendor/{rel}").replace(r"\/", "/")
    lines = fc_path.read_text().splitlines()
    assert not any(l.startswith(esc + " ") for l in lines), f"duplicate fc entry {esc}"
    fc_path.write_text("\n".join(lines + [f"{esc} {con}"]) + "\n")


def pack_device(device: str) -> dict:
    work = Path(f"/tmp/pack-stage6-{device}")
    if work.exists():
        shutil.rmtree(work)
    (work / "ext").mkdir(parents=True)
    (work / "verify").mkdir(parents=True)

    base_vendor = BASE / f"vendor-{device}-5.15-noksu-opt-cumulative-20261215.img"
    assert noksu.sha256_file(base_vendor) == BASE_SHA[device], f"{device}: base sha mismatch"
    out_vendor = OUT / f"vendor-{device}-5.15-noksu-opt-baseline-20261215.img"

    in_copy = work / "vendor.img"
    shutil.copyfile(base_vendor, in_copy)
    subprocess.run([str(EROFS_BIN / "extract.erofs"), "-x", "-i", str(in_copy),
                    "-o", str(work / "ext"), "-T0"], check=True, stdout=subprocess.DEVNULL)
    vroot = work / "ext/vendor"
    fs_cfg = work / "ext/config/vendor_fs_config"
    fc_cfg = work / "ext/config/vendor_file_contexts"
    orig_fs = work / "base_fs_config.orig"
    orig_fc = work / "base_file_contexts.orig"
    shutil.copyfile(fs_cfg, orig_fs)
    shutil.copyfile(fc_cfg, orig_fc)

    # Base sanity: reject unexpected base lineage.
    assert noksu.sha256_file(vroot / RC_REL[device]) == BASE_RC_SHA[device], f"{device}: base rc sha mismatch"
    b_rel, b_sha = BASE_BRINGUP_SHA[device]
    assert noksu.sha256_file(vroot / b_rel) == b_sha, f"{device}: base bringup sha mismatch"
    assert noksu.sha256_file(vroot / "bin/init.class_main.sh") == BASE_CLASSMAIN_SHA[device], \
        f"{device}: base class_main sha mismatch"

    baked = {}

    # Stage 5A: class_main + bringup script (same source for both boards).
    class_main_src = ST5 / "src/init.class_main.sh"
    bringup_src = ST5 / "src/sm8250-modem-bringup.sh"
    assert noksu.sha256_file(class_main_src) == "ce7fa5aeddd2b680cfc495c02314ccb044bddb04f924935afd05b80446323cfb"
    assert noksu.sha256_file(bringup_src) == "19a2b0087350288af6c495f7f3d01d64c8d067edee4e70e1cf08c93d20791605"

    dst = vroot / "bin/init.class_main.sh"
    shutil.copyfile(class_main_src, dst)
    os.chmod(dst, 0o755)
    baked["bin/init.class_main.sh"] = noksu.sha256_file(dst)
    # Existing fs_config already has 0 2000 0755 and fc vendor_qti_init_shell_exec.

    dst = vroot / b_rel
    shutil.copyfile(bringup_src, dst)
    os.chmod(dst, 0o755)
    baked[b_rel] = noksu.sha256_file(dst)
    update_fs_line(fs_cfg, b_rel, 0, 2000, 0o755)
    allowed_fs_change = {f"vendor/{b_rel}": ("0", "2000", "0755")}

    # Stage 6 + stage5a merged rc.
    rc_path = vroot / RC_REL[device]
    final_rc = transform_rc(device, rc_path.read_text(encoding="utf-8"))
    assert sha_bytes(final_rc.encode()) == FINAL_RC_SHA[device], f"{device}: final rc sha mismatch"
    rc_path.write_text(final_rc, encoding="utf-8")
    baked[RC_REL[device]] = noksu.sha256_file(rc_path)
    # Keep host copy in sync (already generated).
    assert (ST6_RC_DIR / Path(RC_REL[device]).name).read_text(encoding="utf-8") == final_rc

    # Native vendor r7 MHI (fx3_mhi_pci name avoids boot cmdline module_blacklist=mhi_pci_generic).
    ko_rel = "lib/modules/5.15/fx3_mhi_pci.ko"
    assert noksu.sha256_file(KO_FX3_MHI) == "4dc37423f94077755bdee2a704aeaeca140b063ccdba5d3dd29cf5c7f09bd272"
    dst = vroot / ko_rel
    assert not dst.exists(), f"{device}: {ko_rel} unexpectedly exists"
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(KO_FX3_MHI, dst)
    os.chmod(dst, 0o644)
    baked[ko_rel] = noksu.sha256_file(dst)
    append_fs_line(fs_cfg, ko_rel, 0, 0, 0o644)
    append_fc_line(fc_cfg, ko_rel, "u:object_r:vendor_file:s0")
    new_fs_entry = {f"vendor/{ko_rel}": ("0", "0", "0644")}
    new_fc_entry = {f"/vendor/{ko_rel}": "u:object_r:vendor_file:s0"}

    # modules.dep + modules.options for fx3_mhi_pci.ko.
    vmod = vroot / "lib/modules/5.15"
    dep_path = vmod / "modules.dep"
    dep_lines = dep_path.read_text().splitlines()
    assert not any(l.startswith("fx3_mhi_pci.ko:") for l in dep_lines)
    deps = "qcom_esoc.ko qpnp_power_on.ko pci_msm_drv.ko"
    dep_path.write_text("\n".join(dep_lines + [f"fx3_mhi_pci.ko: {deps}"]) + "\n")
    baked["lib/modules/5.15/modules.dep"] = noksu.sha256_file(dep_path)

    opt_path = vmod / "modules.options"
    opt_txt = opt_path.read_text()
    assert "fx3_mhi_pci" not in opt_txt
    if opt_txt and not opt_txt.endswith("\n"):
        opt_txt += "\n"
    opt_path.write_text(opt_txt + "options fx3_mhi_pci max_stage=4 defer_ms=200\n")
    baked["lib/modules/5.15/modules.options"] = noksu.sha256_file(opt_path)

    # Gate: existing Stage 1-4 required module / netmgr hashes remain intact.
    required_shas = {
        "etc/data/netmgr_config.xml": "7cfe301cdfb60d7af228f327a2c1b07af622aa0cc1c92331ea9b6215c19b17f1",
        "lib/modules/5.15/mhi_pci_generic.ko": "231ea3161a2d9b5ccb502dcdec75a4f354e14747c36ee357cb27ab6947d86de4",
        "lib/modules/5.15/fx3_mhi_net.ko": "ed0fd46a145065289e8ed74f29529387e2b51d7c22da3e899881db53c463f54d",
        "lib/modules/5.15/rq_stats.ko": "0a3c9d483ad819e12b149397273fb08bfbf370c8d9fc6c5755a57f9c06a3f3cd",
        "lib/modules/5.15/mhi_dev_satellite.ko": "91ba9fcfe185f1b4baed6390e9ac19d9fc0e9ecdeae711f5ad67a6a8919fa062",
        "bin/init.kernel.post_boot-kona.sh": "a7daeb1ac1595fccd0d57f04e9be1552bbbb122ed2c26f871bf84988c9d31e1a",
        "etc/init/hw/init.sm8250-performance.rc": "dc509b952dd104f1f554be9ff0389df1afc9d191cd70773b6f4367cb5b1771aa",
        "etc/init/feature_enabler_client.rc": "4c75202cd5695e4e3bf661aa9194ec8edc4b107d5b485116e7f43110473cc5f7",
    }
    if device == "kebab":
        required_shas["etc/init/hw/init.qcom.rc"] = "d7c5f51c7527032c6d43516ad260eb57ed1538916160734d99455d3ec9e6917b"
    else:
        required_shas["etc/init/hw/init.qcom.rc"] = "2b1ff5ea4bf2f65a1a865926de26f96b9dededd0180ac1cb068c268be949038f"
    for rel, exp in required_shas.items():
        got = noksu.sha256_file(vroot / rel) if (vroot / rel).is_file() else "<missing>"
        assert got == exp, f"{device}: GATE FAIL {rel} sha={got} expected={exp}"

    # ABI gate against stage4 no-blacklist boot ramdisk + all vendor modules.
    abi_res = noksu.run_full_abi_gate(BOOT_IMG[device], vmod)
    print(f"[{device}] ABI GATE PASS: {abi_res}")

    erofs_args = ["-zlz4hc,12", "-C16384"] if device == "kebab" else ["-zlz4hc,1"]
    subprocess.run([
        str(EROFS_BIN / "mkfs.erofs"),
        *erofs_args,
        "-T", "1648635685",
        "--mount-point=/vendor",
        f"--fs-config-file={fs_cfg}",
        f"--file-contexts={fc_cfg}",
        str(out_vendor),
        str(vroot),
    ], check=True, stdout=subprocess.DEVNULL)
    subprocess.run([str(FSCK_EROFS), str(out_vendor)], check=True, stdout=subprocess.DEVNULL)

    verify_in = work / "verify_in.img"
    shutil.copyfile(out_vendor, verify_in)
    subprocess.run([str(EROFS_BIN / "extract.erofs"), "-x", "-i", str(verify_in),
                    "-o", str(work / "verify"), "-T0"], check=True, stdout=subprocess.DEVNULL)
    ver_root = work / "verify/verify_in"
    ver_fs = noksu.parse_fs(work / "verify/config/verify_in_fs_config", "verify_in")
    ver_fc = noksu.parse_fc(work / "verify/config/verify_in_file_contexts", "/verify_in")
    base_fs = noksu.parse_fs(orig_fs, "vendor")
    base_fc = noksu.parse_fc(orig_fc, "/vendor")

    fs_regress = []
    for k, v in base_fs.items():
        if k in allowed_fs_change:
            assert ver_fs.get(k) == allowed_fs_change[k], f"{device}: bringup fs update mismatch {k}: {ver_fs.get(k)}"
        elif ver_fs.get(k) != v:
            fs_regress.append((k, v, ver_fs.get(k)))
    assert not fs_regress, f"{device} FS_CONFIG REGRESSION: {fs_regress[:5]}"
    for k, v in new_fs_entry.items():
        assert ver_fs.get(k) == v, f"{device}: new fs entry mismatch {k}: {ver_fs.get(k)}"

    fc_regress = [(k, v, ver_fc.get(k)) for k, v in base_fc.items() if ver_fc.get(k) != v]
    assert not fc_regress, f"{device} SELINUX REGRESSION: {fc_regress[:5]}"
    for k, v in new_fc_entry.items():
        assert ver_fc.get(k) == v, f"{device}: new fc entry mismatch {k}: {ver_fc.get(k)}"

    ctx_counts = {}
    for ctx_name, exp_cnt in EXPECTED_CTX[device].items():
        full_ctx = f"u:object_r:{ctx_name}:s0"
        actual_cnt = sum(1 for v in ver_fc.values() if v == full_ctx)
        assert actual_cnt == exp_cnt, f"{device} {ctx_name} count mismatch: {actual_cnt} != {exp_cnt}"
        ctx_counts[ctx_name] = actual_cnt
    vf_cnt = sum(1 for v in ver_fc.values() if v == "u:object_r:vendor_file:s0")
    assert vf_cnt == EXPECTED_VENDOR_FILE_CTX[device] + 1, \
        f"{device} vendor_file count mismatch: {vf_cnt} != {EXPECTED_VENDOR_FILE_CTX[device] + 1}"
    ctx_counts["vendor_file"] = vf_cnt

    for rel, exp_sha in baked.items():
        got_sha = noksu.sha256_file(ver_root / rel)
        assert got_sha == exp_sha, f"{device} extracted SHA mismatch for {rel}: {got_sha} != {exp_sha}"

    # Verify rc semantics after readback.
    rc_txt = (ver_root / RC_REL[device]).read_text()
    assert "on property:sys.shutdown.requested=*" in rc_txt
    assert "\non shutdown\n" in rc_txt
    gate_lines = [l for l in rc_txt.splitlines() if l.strip().startswith("exec u:r:vendor_qti_init_shell:s0 -- /vendor/bin/sh -c")]
    assert len(gate_lines) == 2, f"{device}: gate exec lines={len(gate_lines)}"
    for l in gate_lines:
        for i in range(8):
            assert f"/sys/devices/system/cpu/cpu{i}/cpuidle/state1/disable" in l, f"{device}: missing cpu{i} gate"
    assert "write /sys/devices/system/cpu/" not in rc_txt
    mhi_lines = [l for l in rc_txt.splitlines() if "modem_mhi /vendor/bin/vendor_modprobe.sh" in l]
    assert len(mhi_lines) == 1 and " fx3_mhi_pci " in mhi_lines[0] and "mhi_pci_generic" not in mhi_lines[0], \
        f"{device}: mhi service line: {mhi_lines}"
    assert "waiting_boot_completed" in rc_txt and "qcril_starting" in rc_txt and "radio_ready" in rc_txt
    if device == "fx3":
        assert "    start vendor.fx3_modem_bringup\n" in rc_txt

    # Verify bringup script referenced by rc exists/mode/label via configs.
    assert ver_fs[f"vendor/{b_rel}"] == ("0", "2000", "0755")
    assert ver_fc[f"/vendor/{b_rel}"] == "u:object_r:vendor_file:s0"
    assert ver_fc["/vendor/bin/init.class_main.sh"] == "u:object_r:vendor_qti_init_shell_exec:s0"
    assert ver_fs["vendor/lib/modules/5.15/fx3_mhi_pci.ko"] == ("0", "0", "0644")

    v_sha = noksu.sha256_file(out_vendor)
    v_size = out_vendor.stat().st_size
    shutil.rmtree(work)
    print(f"[{device}] GATE G0 PASS: {out_vendor.name} ({v_size} B, sha256={v_sha})")
    return {
        "image": str(out_vendor),
        "size": v_size,
        "sha256": v_sha,
        "base_image": str(base_vendor),
        "base_sha256": BASE_SHA[device],
        "abi_gate": abi_res,
        "selinux_counts": ctx_counts,
        "regressions": 0,
        "baked_files": baked,
        "changes": {
            "bin/init.class_main.sh": {"old": BASE_CLASSMAIN_SHA[device], "new": baked["bin/init.class_main.sh"]},
            b_rel: {"old": b_sha, "new": baked[b_rel], "fs_config": "0 2000 0644 -> 0755"},
            RC_REL[device]: {"old": BASE_RC_SHA[device], "new": baked[RC_REL[device]]},
            ko_rel: {"new": baked[ko_rel], "label": "u:object_r:vendor_file:s0", "fs_config": "0 0 0644"},
            "lib/modules/5.15/modules.dep": {"new": baked["lib/modules/5.15/modules.dep"]},
            "lib/modules/5.15/modules.options": {"new": baked["lib/modules/5.15/modules.options"]},
        },
    }


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    res = {d: pack_device(d) for d in ("kebab", "fx3")}
    out_json = OUT / "pack-vendor-baseline.json"
    out_json.write_text(json.dumps(res, indent=2) + "\n")
    print(json.dumps({k: (v["size"], v["sha256"]) for k, v in res.items()}, indent=1))
    print("WROTE:", out_json)


if __name__ == "__main__":
    main()
