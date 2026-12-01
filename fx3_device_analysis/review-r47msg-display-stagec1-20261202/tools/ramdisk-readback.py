#!/usr/bin/env python3
"""Read the ramdisk back out of E5d-display-dt.img and prove that it equals the
Stage B 69-module initramfs except for lib/modules/5.15/msm_drm.ko, which must
equal the Stage C rebuild (E5d image).  Also refreshes work/rd/ for the DT/ELF gate."""
import gzip, hashlib, importlib.util, struct
from pathlib import Path

D = Path(__file__).resolve().parent.parent
F = D.parent
SB = F / "review-r47msg-display-stageb-20261202"
spec = importlib.util.spec_from_file_location(
    "e", F / "review-r47-qseecom-module-20261201/tools/edit-initramfs.py")
e = importlib.util.module_from_spec(spec)
spec.loader.exec_module(e)
sha = lambda b: hashlib.sha256(b).hexdigest()

img = (D / "E5d-display-dt.img").read_bytes()
ksz, rsz = struct.unpack_from("<I4xI", img, 8)
page = struct.unpack_from("<I", img, 36)[0]
off = page + (ksz + page - 1) // page * page
got = [(n.decode(), f, d) for n, f, d, _ in e.entries(gzip.decompress(img[off:off + rsz]))]
ref = [(n.decode(), f, d) for n, f, d, _ in e.entries(gzip.decompress((SB / "initramfs-e5c.cpio.gz").read_bytes()))]
assert [n for n, _, _ in got] == [n for n, _, _ in ref], "entry list/order differs"
DRM = "lib/modules/5.15/msm_drm.ko"
changed = [n for (n, f, d), (_, rf, rd) in zip(got, ref) if (d, f[:6] + f[7:]) != (rd, rf[:6] + rf[7:])]
assert changed == [DRM], changed
new = dict((n, d) for n, _, d in got)
assert new[DRM] == (D / "msm_drm.ko").read_bytes()
print(f"ramdisk: {len(got)} cpio entries, order identical to Stage B initramfs-e5c (aff94d92)")
print(f"ramdisk: only {DRM} differs: {sha(dict((n, d) for n, _, d in ref)[DRM])[:16]} -> {sha(new[DRM])}")
mods = [n for n in new if n.startswith("lib/modules/5.15/") and n.endswith(".ko")]
load = new["lib/modules/5.15/modules.load"].decode().split()
print(f"ramdisk: {len(mods)} .ko files, modules.load {len(load)} entries, last 3: {load[-3:]}")
for n in ("qcom-scm", "qseecom", "sg", "mdss-pll", "dispcc-sm8250", "gpucc-sm8250"):
    p = f"lib/modules/5.15/{n}.ko"
    print(sha(new[p]), p, "(unchanged)")
rd = D / "work/rd"
for n, f, d in got:
    if n.startswith("lib/modules/5.15/"):
        (rd / n).parent.mkdir(parents=True, exist_ok=True)
        (rd / n).write_bytes(d)
