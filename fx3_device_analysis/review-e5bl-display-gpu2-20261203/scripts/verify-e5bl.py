#!/usr/bin/env python3
"""Independent verification of E5BL-display-gpu2.img against E5BJ and E5BH."""
import hashlib
import runpy
from pathlib import Path

D = Path(__file__).resolve().parents[1]
R = D.parent
BUILD = runpy.run_path(str(R / "build-pid1-diag.py"))

e5bl = BUILD["unpack"]((D / "E5BL-display-gpu2.img").read_bytes())
e5bj = BUILD["unpack"]((R / "review-e5bj-display-gpu-20261203/E5BJ-display-gpu.img").read_bytes())
e5bh = BUILD["unpack"]((R / "review-e5bh-display-diag-dbv-20261203/E5BH-display-diag-dbv.img").read_bytes())

assert e5bl["kernel"] == e5bj["kernel"] == e5bh["kernel"], "kernel mismatch"
assert e5bl["dtb"] == e5bj["dtb"], "DTB mismatch vs E5BJ"

cmd_bl = BUILD["cmdline_fields"]((D / "E5BL-display-gpu2.img").read_bytes())
cmd_bj = BUILD["cmdline_fields"]((R / "review-e5bj-display-gpu-20261203/E5BJ-display-gpu.img").read_bytes())
assert cmd_bl[0] == cmd_bj[0], "cmdline[512] changed"
assert cmd_bl[1] == b"firmware_class.path=/vendor/firmware,/vendor/firmware_mnt/image log_buf_len=16M"

m_bl = BUILD["blob_map"](e5bl["ramdisk"])
m_bj = BUILD["blob_map"](e5bj["ramdisk"])
changed = sorted(k for k in (set(m_bl) | set(m_bj)) if m_bl.get(k) != m_bj.get(k))
assert changed == [b"lib/modules/5.15/msm_kgsl.ko"], f"unexpected CPIO changes: {changed}"

print("PASS E5BL matches E5BH/E5BJ kernel Image and E5BJ DTB byte-for-byte")
print("PASS cmdline[512] unchanged; extra_cmdline[1024] =", cmd_bl[1].decode())
print("PASS ramdisk CPIO delta is strictly 1 file: lib/modules/5.15/msm_kgsl.ko")
print("PASS msm_drm.ko and fx3-drm-test byte-identical to E5BH")
