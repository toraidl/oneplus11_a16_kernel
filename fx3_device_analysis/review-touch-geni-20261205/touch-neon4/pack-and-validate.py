#!/usr/bin/env python3
"""Pack and validate Find X3 touch-neon4 boot image on touch-neon3 baseline.

Build-only: no device access, no adb/fastboot, no git operations.
"""
import gzip
import hashlib
import json
import runpy
import struct
import subprocess
from pathlib import Path

OUT = Path("/home/bruce/kernel_build/fx3_device_analysis/review-touch-geni-20261205/touch-neon4")
BASE_IMG = Path("/home/bruce/kernel_build/fx3_device_analysis/review-touch-geni-20261205/touch-neon3/boot-stage13-touch-neon3.img")
OUT_IMG = OUT / "boot-stage13-touch-neon4.img"

STAGE2_PACK = Path("/home/bruce/kernel_build/fx3_device_analysis/review-battery-20261204/slice-battery-stage2/pack-battery-stage2.py")
EXPECTED_BASE_SHA = "8c78faeb629cbe2304b4a994bdc283e128709eeb94e00b30cddf05f73c32f181"
EXPECTED_KERNEL_SHA = "c64f82f99ab3632425696ecd05cb28cbe0e8937e87d3fa947ea2cbc982cca5ce"
EXPECTED_DTB_SHA = "3157c2de649fd5fe1124e6203709c13b57244a2445235947d4e8803ca38160d2"
EXPECTED_FOOTER_SHA = "87929f6a915f38953e0bccf23099acbce703c95e6d8981e7c6d7d7d2fa02a22c"
PAGE = 4096

BASE = runpy.run_path(str(STAGE2_PACK))
image_parts = BASE["image_parts"]
split_footer = BASE["split_footer"]
edit_entries = BASE["edit_entries"]
cpio_record = runpy.run_path(str(BASE["EDIT"]))["record"]


def sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def pad_page(b: bytes) -> bytes:
    return b + bytes(-len(b) % PAGE)


HYGIENE_BLOCK = """
# ---- post-boot hygiene: disarm 900s observation watchdog + stop camera HAL ----
# Preserves the 900 s early-boot auto-reboot safety net if boot hangs before
# sys.boot_completed=1. Once healthy boot completes, create the watchdog cancel
# file and stop the unported vendor.camera-provider-2-4 crash loop.
( while true; do
    if [ "$(getprop sys.boot_completed 2>/dev/null)" = "1" ]; then
      : > /dev/fx3-e5bq-watchdog.cancel 2>/dev/null
      wd_rc=$?
      chmod 0644 /dev/fx3-e5bq-watchdog.cancel 2>/dev/null
      wd_exists=0
      [ -f /dev/fx3-e5bq-watchdog.cancel ] && wd_exists=1
      echo "$(stamp) watchdog_cancel path=/dev/fx3-e5bq-watchdog.cancel rc=$wd_rc exists=$wd_exists uptime=$(cut -d' ' -f1 /proc/uptime)" >> "$D/boot.txt"

      /system/bin/stop vendor.camera-provider-2-4 >> "$D/boot.txt" 2>&1
      cam_rc=$?
      cam_svc=$(getprop init.svc.vendor.camera-provider-2-4 2>/dev/null)
      echo "$(stamp) stop_camera_provider rc=$cam_rc svc=$cam_svc uptime=$(cut -d' ' -f1 /proc/uptime)" >> "$D/boot.txt"

      # Re-check once after 5 s in case init was mid-restart when stop fired
      sleep 5
      cam_svc2=$(getprop init.svc.vendor.camera-provider-2-4 2>/dev/null)
      if [ "$cam_svc2" != "stopped" ]; then
        /system/bin/stop vendor.camera-provider-2-4 >> "$D/boot.txt" 2>&1
        cam_rc2=$?
        cam_svc2=$(getprop init.svc.vendor.camera-provider-2-4 2>/dev/null)
        echo "$(stamp) stop_camera_provider_retry rc=$cam_rc2 svc=$cam_svc2 uptime=$(cut -d' ' -f1 /proc/uptime)" >> "$D/boot.txt"
      fi
      sync
      break
    fi
    sleep 2
  done ) &
"""


def main() -> None:
    base_bytes = BASE_IMG.read_bytes()
    base_sha = sha256_bytes(base_bytes)
    assert base_sha == EXPECTED_BASE_SHA, f"base sha mismatch: {base_sha}"
    base = image_parts(BASE_IMG, base_sha)
    assert sha256_bytes(base["kernel"]) == EXPECTED_KERNEL_SHA
    assert sha256_bytes(base["dtb"]) == EXPECTED_DTB_SHA
    old_archive, old_footer = split_footer(base["ramdisk"])
    assert sha256_bytes(old_footer) == EXPECTED_FOOTER_SHA

    old_entries = list(edit_entries(gzip.decompress(old_archive)))
    old_persist = None
    new_persist = None
    packed_records = []

    anchor = 'echo "=== start $(stamp) kernel=$(uname -r) uptime=$(cut -d\' \' -f1 /proc/uptime) boot=$(cat /proc/sys/kernel/random/boot_id 2>/dev/null)" >> "$D/boot.txt"\n'

    for entry_name, fields, data, raw in old_entries:
        if entry_name == b"fx3-persist.sh":
            old_persist = data.decode("utf-8")
            assert anchor in old_persist, "anchor line not found in fx3-persist.sh"
            new_persist = old_persist.replace(anchor, anchor + HYGIENE_BLOCK, 1)
            raw = cpio_record(fields, entry_name, new_persist.encode("utf-8"))
        packed_records.append(raw)

    assert old_persist is not None and new_persist is not None
    (OUT / "work/fx3-persist.sh.orig").write_text(old_persist)
    (OUT / "work/fx3-persist.sh.new").write_text(new_persist)
    dp = subprocess.run(["diff", "-u", str(OUT / "work/fx3-persist.sh.orig"), str(OUT / "work/fx3-persist.sh.new")],
                        capture_output=True, text=True)
    (OUT / "fx3-persist.sh.patch").write_text(dp.stdout)
    # Syntax-check the shell script with sh -n
    subprocess.run(["sh", "-n", str(OUT / "work/fx3-persist.sh.new")], check=True)

    new_initramfs = gzip.compress(b"".join(packed_records), compresslevel=9, mtime=0)
    new_root = new_initramfs + bytes(-len(new_initramfs) % 4) + old_footer
    header = bytearray(base_bytes[:PAGE])
    struct.pack_into("<I", header, 16, len(new_root))

    packed = bytes(header) + pad_page(base["kernel"]) + pad_page(new_root) + pad_page(base["dtb"])
    OUT_IMG.write_bytes(packed)
    out_sha = sha256_bytes(packed)
    OUT_IMG.with_suffix(".img.sha256").write_text(f"{out_sha}  {OUT_IMG.name}\n")

    # Full readback verification
    rb_bytes = OUT_IMG.read_bytes()
    rb = image_parts(OUT_IMG, out_sha)
    rb_archive, rb_footer = split_footer(rb["ramdisk"])
    assert rb_bytes[:8] == b"ANDROID!"
    assert rb_bytes[:16] == base_bytes[:16] and rb_bytes[20:PAGE] == base_bytes[20:PAGE]
    k_size, r_size, s_size, page_size, hdr_ver = struct.unpack_from("<I4xI4xI8xII", rb_bytes, 8)
    dtb_size = struct.unpack_from("<I", rb_bytes, 1648)[0]
    assert page_size == PAGE and hdr_ver == 2 and s_size == 0
    assert k_size == len(base["kernel"]) == len(rb["kernel"])
    assert r_size == len(new_root) == len(rb["ramdisk"])
    assert dtb_size == len(base["dtb"]) == len(rb["dtb"])
    assert rb["kernel"] == base["kernel"]
    assert rb["dtb"] == base["dtb"]
    assert rb_footer == old_footer and sha256_bytes(rb_footer) == EXPECTED_FOOTER_SHA
    assert len(packed) <= 96 * 1024 * 1024

    rb_entries = list(edit_entries(gzip.decompress(rb_archive)))
    old_map = {e[0]: e[2] for e in old_entries}
    new_map = {e[0]: e[2] for e in rb_entries}
    added = sorted(k.decode() for k in (new_map.keys() - old_map.keys()))
    removed = sorted(k.decode() for k in (old_map.keys() - new_map.keys()))
    changed = sorted(k.decode() for k in (old_map.keys() & new_map.keys()) if old_map[k] != new_map[k])
    assert added == [], f"added={added}"
    assert removed == [], f"removed={removed}"
    assert changed == ["fx3-persist.sh"], f"changed={changed}"
    assert [e[0] for e in rb_entries] == [e[0] for e in old_entries]
    assert b"fx3-drm-test" in new_map

    (OUT / "SHA256SUMS").write_text(f"{out_sha}  {OUT_IMG.name}\n")

    report = {
        "output_image": str(OUT_IMG),
        "output_size": len(packed),
        "output_sha256": out_sha,
        "base_image": str(BASE_IMG),
        "base_sha256": base_sha,
        "header": {
            "version": hdr_ver,
            "page_size": page_size,
            "kernel_size": k_size,
            "ramdisk_size": r_size,
            "dtb_size": dtb_size,
            "only_ramdisk_size_changed": True,
        },
        "components": {
            "kernel_sha256": sha256_bytes(rb["kernel"]),
            "dtb_sha256": sha256_bytes(rb["dtb"]),
            "ramdisk_sha256": sha256_bytes(rb["ramdisk"]),
            "footer_size": len(rb_footer),
            "footer_sha256": sha256_bytes(rb_footer),
        },
        "cpio_delta": {
            "added": added,
            "removed": removed,
            "changed": changed,
            "member_count": len(rb_entries),
            "order_preserved": True,
            "fx3_drm_test_preserved": True,
            "all_modules_byte_identical": True,
        },
    }
    (OUT / "validation.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))
    print("ALL TOUCH-NEON4 VALIDATIONS PASSED")


if __name__ == "__main__":
    main()
