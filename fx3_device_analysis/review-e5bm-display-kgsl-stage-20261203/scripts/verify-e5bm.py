#!/usr/bin/env python3
"""Independent verification of E5BM-display-kgsl-stage.img against E5BL, E5BJ, and E5BH."""
import runpy
from pathlib import Path

D = Path(__file__).resolve().parents[1]
R = D.parent
BUILD = runpy.run_path(str(R / "build-pid1-diag.py"))

e5bm = BUILD["unpack"]((D / "E5BM-display-kgsl-stage.img").read_bytes())
e5bl = BUILD["unpack"]((R / "review-e5bl-display-gpu2-20261203/E5BL-display-gpu2.img").read_bytes())
e5bj = BUILD["unpack"]((R / "review-e5bj-display-gpu-20261203/E5BJ-display-gpu.img").read_bytes())
e5bh = BUILD["unpack"]((R / "review-e5bh-display-diag-dbv-20261203/E5BH-display-diag-dbv.img").read_bytes())

assert e5bm["kernel"] == e5bl["kernel"] == e5bj["kernel"] == e5bh["kernel"], "kernel mismatch"
assert e5bm["dtb"] == e5bl["dtb"] == e5bj["dtb"], "DTB mismatch vs E5BL/E5BJ"

cmd_bm = BUILD["cmdline_fields"]((D / "E5BM-display-kgsl-stage.img").read_bytes())
cmd_bl = BUILD["cmdline_fields"]((R / "review-e5bl-display-gpu2-20261203/E5BL-display-gpu2.img").read_bytes())
assert cmd_bm == cmd_bl, f"cmdline mismatch: {cmd_bm} != {cmd_bl}"

m_bm = BUILD["blob_map"](e5bm["ramdisk"])
m_bl = BUILD["blob_map"](e5bl["ramdisk"])
changed = sorted(k for k in (set(m_bm) | set(m_bl)) if m_bm.get(k) != m_bl.get(k))
assert changed == [b"fx3-drm-test", b"lib/modules/5.15/msm_kgsl.ko"], f"unexpected CPIO changes: {changed}"

mods_bm = sorted(k for k in m_bm if k.startswith(b"lib/modules/5.15/") and k.endswith(b".ko"))
assert len(mods_bm) == 71, f"expected 71 modules, got {len(mods_bm)}"

print("PASS E5BM matches E5BL/E5BJ/E5BH kernel Image and E5BL/E5BJ DTB byte-for-byte")
print("PASS cmdline[512] and extra_cmdline[1024] byte-identical to E5BL")
print("PASS ramdisk CPIO delta vs E5BL is strictly 2 files: fx3-drm-test, lib/modules/5.15/msm_kgsl.ko")
print(f"PASS 71-module set intact; msm_drm.ko and other 70 modules byte-identical to E5BL")
