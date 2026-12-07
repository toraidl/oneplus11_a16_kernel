#!/usr/bin/env python3
"""Offline EROFS verification for vendor-modem.img (re-extract, content hashes, uid:gid, mode, SELinux xattr, vermagic, depmod)."""
import hashlib
import re
import subprocess
import tempfile
from pathlib import Path

PACK = Path("/home/bruce/kernel_build/fx3_device_analysis/bringup-20261207/vendor-modem-pack")
IMG = PACK / "vendor-modem.img"
ORIG_IMG = Path("/home/bruce/coloros_port/build/portrom/images/vendor.img")
ORIG_SHA = "b0fd5a8b5e0655ea6f489295e73bf2ca9913ca9fa594ff1fdcc80f6080f71792"
WANT_VERMAGIC = "5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64"

EXTRACT_EROFS = "/home/bruce/coloros_port/bin/Linux/x86_64/extract.erofs"
FSCK_EROFS = "/home/bruce/coloros_port/otatools/bin/fsck.erofs"

EXPECTED_KO_HASHES = {
    "lib/modules/5.15/qcom_esoc.ko": "82a5bc1ef8f9b0fb86c7631be9484116f4fb4a7fa434f591f460b1809f1bd018",
    "lib/modules/5.15/fx3_esoc_subsys_shim.ko": "c7be789f1c0919686eb42f97205b88b93b8531df10568484f438ef46a7a3cc83",
    "lib/modules/5.15/mhi_dev_uci.ko": "acd5863c886eacb09b84f6e685ea61ebaaded09aa459b49221004f8016021aed",
    "lib/modules/5.15/mhi_pci_generic.ko": "06ef2cf1b5b87cdd86fbc09707bfec604f34f3dc4b7b502ed1ef3a2eb590f82f",
    "lib/modules/5.15/fx3_rmnet_ctl.ko": "b2c355914c1c34973ec46afbc384e75a5f47836598b6c038f81a581a8c6fd669",
    "lib/modules/5.15/fx3_mhi_net.ko": "34b9be98ac04793c3813c5972b697f58c49baf00afd5a6ff6d505d60105353d6",
}

EXPECTED_META = {
    "lib/modules/5.15/qcom_esoc.ko": ("0", "0", "0644", "u:object_r:vendor_file:s0"),
    "lib/modules/5.15/fx3_esoc_subsys_shim.ko": ("0", "0", "0644", "u:object_r:vendor_file:s0"),
    "lib/modules/5.15/mhi_dev_uci.ko": ("0", "0", "0644", "u:object_r:vendor_file:s0"),
    "lib/modules/5.15/mhi_pci_generic.ko": ("0", "0", "0644", "u:object_r:vendor_file:s0"),
    "lib/modules/5.15/fx3_rmnet_ctl.ko": ("0", "0", "0644", "u:object_r:vendor_file:s0"),
    "lib/modules/5.15/fx3_mhi_net.ko": ("0", "0", "0644", "u:object_r:vendor_file:s0"),
    "lib/modules/5.15/modules.dep": ("0", "0", "0644", "u:object_r:vendor_file:s0"),
    "lib/modules/5.15/modules.alias": ("0", "0", "0644", "u:object_r:vendor_file:s0"),
    "lib/modules/5.15/modules.softdep": ("0", "0", "0644", "u:object_r:vendor_file:s0"),
    "lib/modules/5.15/modules.options": ("0", "0", "0644", "u:object_r:vendor_file:s0"),
    "etc/modprobe.d": ("0", "0", "0755", "u:object_r:vendor_configs_file:s0"),
    "etc/modprobe.d/fx3-modem.conf": ("0", "0", "0644", "u:object_r:vendor_configs_file:s0"),
    "etc/init/hw/init.fx3-5.15.rc": ("0", "0", "0644", "u:object_r:vendor_configs_file:s0"),
    "bin/fx3-modem-bringup.sh": ("0", "2000", "0644", "u:object_r:vendor_file:s0"),
    "bin/init.class_main.sh": ("0", "2000", "0755", "u:object_r:vendor_qti_init_shell_exec:s0"),
}


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main():
    assert IMG.exists(), f"Missing {IMG}"

    # 1. Confirm original vendor.img untouched
    orig_got = sha256(ORIG_IMG)
    assert orig_got == ORIG_SHA, f"Original vendor.img changed! {orig_got}"
    print(f"[PASS] original vendor.img untouched ({orig_got[:16]}...)")

    # 2. fsck.erofs integrity check
    subprocess.check_call([FSCK_EROFS, str(IMG)], stdout=subprocess.DEVNULL)
    print("[PASS] fsck.erofs structural integrity check")

    # 3. Re-extract EROFS image (including on-disk fs_config & SELinux xattrs)
    with tempfile.TemporaryDirectory(prefix="verify_vendor_modem_") as td:
        td_p = Path(td)
        subprocess.check_call(
            [EXTRACT_EROFS, "-i", str(IMG), "-o", str(td_p), "-x"],
            stdout=subprocess.DEVNULL,
        )
        ext = td_p / "vendor-modem"
        fs_cfg_file = td_p / "config" / "vendor-modem_fs_config"
        fc_file = td_p / "config" / "vendor-modem_file_contexts"
        assert ext.is_dir() and fs_cfg_file.exists() and fc_file.exists(), (
            f"Unexpected extract layout: {list(td_p.iterdir())}"
        )

        # Parse extracted fs_config & file_contexts
        fs_map = {}
        for line in fs_cfg_file.read_text().splitlines():
            parts = line.split()
            if len(parts) >= 4:
                key = parts[0]
                if key.startswith("vendor-modem/"):
                    key = key[len("vendor-modem/"):]
                fs_map[key] = (parts[1], parts[2], parts[3].zfill(4))

        fc_map = {}
        for line in fc_file.read_text().splitlines():
            parts = line.split()
            if len(parts) >= 2:
                key = parts[0].replace("\\.", ".")
                if key.startswith("/vendor-modem/"):
                    key = key[len("/vendor-modem/"):]
                fc_map[key] = parts[1]

        for rel, (w_uid, w_gid, w_mode, w_sel) in EXPECTED_META.items():
            assert rel in fs_map, f"Missing in extracted fs_config: {rel}"
            assert rel in fc_map, f"Missing in extracted file_contexts: {rel}"
            got_meta = (*fs_map[rel], fc_map[rel])
            want_meta = (w_uid, w_gid, w_mode, w_sel)
            assert got_meta == want_meta, f"META MISMATCH /{rel}: got {got_meta}, want {want_meta}"
            print(f"[PASS] /{rel}: {w_uid}:{w_gid} {w_mode} {w_sel}")

        for rel, want_hash in EXPECTED_KO_HASHES.items():
            p = ext / rel
            got = sha256(p)
            assert got == want_hash, f"HASH MISMATCH {rel}: {got} != {want_hash}"
            vm = subprocess.check_output(["modinfo", "-F", "vermagic", str(p)], text=True).strip()
            assert vm == WANT_VERMAGIC, f"VERMAGIC MISMATCH {rel}: {vm}"
            print(f"[PASS] extracted /{rel}: sha256={got[:16]}... vermagic=OK")

        dep = (ext / "lib/modules/5.15/modules.dep").read_text()
        assert "qcom_esoc.ko: qpnp_power_on.ko" in dep, "modules.dep missing qcom_esoc dep"
        for ko in ["fx3_esoc_subsys_shim.ko:", "mhi_dev_uci.ko:", "mhi_pci_generic.ko:", "fx3_rmnet_ctl.ko:", "fx3_mhi_net.ko:"]:
            assert ko in dep, f"modules.dep missing {ko}"
        print("[PASS] extracted modules.dep has all 6 modem modules + qpnp_power_on dep")

        opt = (ext / "lib/modules/5.15/modules.options").read_text()
        conf = (ext / "etc/modprobe.d/fx3-modem.conf").read_text()
        assert "options mhi_pci_generic max_stage=4 defer_ms=200" in opt
        assert "options mhi_pci_generic max_stage=4 defer_ms=200" in conf
        print("[PASS] extracted modules.options & etc/modprobe.d/fx3-modem.conf verified")

        rc = (ext / "etc/init/hw/init.fx3-5.15.rc").read_text()
        for tok in ["fx3_modem_esoc", "fx3_modem_mhi", "vendor.fx3_modem_bringup", "vendor.radio.fx3_modem_stage=pci_ready", "vendor.radio.fx3_modem_ready=1"]:
            assert tok in rc, f"init.fx3-5.15.rc missing {tok}"
        print("[PASS] extracted init.fx3-5.15.rc verified")

    print(f"\nALL CHECKS PASSED: {IMG} ({IMG.stat().st_size} bytes, sha256={sha256(IMG)})")


if __name__ == "__main__":
    main()
