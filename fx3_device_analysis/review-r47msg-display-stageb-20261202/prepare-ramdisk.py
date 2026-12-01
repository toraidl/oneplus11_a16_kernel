#!/usr/bin/env python3
"""Preserve the r47m-sg ramdisk and append the first-probe module set."""
import gzip
import hashlib
import importlib.util
import json
from pathlib import Path
import struct
import subprocess
import sys

D = Path(__file__).resolve().parent
F = D.parent
SG = F / "review-r47m-qseecomd-20261202"
A = F / "review-r47msg-display-stagea-20261202"
A2 = F / "review-r47msg-display-stagea2-20261202"
DIST = F.parent / "oneplus11_a16/kernel_platform/out/kona-thinlto/dist"
TOOLS = F / "review-r47-qseecom-module-20261201/tools"
WORK = D / "work"
MOD = "lib/modules/5.15/"
ORDER = [
    (A, "dispcc-sm8250 gpucc-sm8250"),
    (D, "mdss-pll"),
    (DIST, "llcc-qcom mem_buf_dev msm_dma_iommu_mapping qcom-dcvs mdt_loader refgen"),
    (DIST, "qcom_llcc_pmu qcom-pmu-lib qcom-cpufreq-hw sched-walt"),
    (A2, "msm_performance qcom_va_minidump"),
    (D, "msm_drm"),
    (A, "msm_kgsl"),
]
add = {MOD + name + ".ko": root / (name + ".ko")
       for root, group in ORDER for name in group.split()}
spec = importlib.util.spec_from_file_location("edit_initramfs", TOOLS / "edit-initramfs.py")
reader = importlib.util.module_from_spec(spec)
spec.loader.exec_module(reader)
original = {name.decode(): data for name, _, data, _
            in reader.entries(gzip.decompress((SG / "initramfs-r47m-sg.cpio.gz").read_bytes()))}

if sys.argv[1:] == ["--readback"]:
    image = (D / "E5c-original-dtb.img").read_bytes()
    kernel, ramdisk = struct.unpack_from("<I4xI", image, 8)
    page = struct.unpack_from("<I", image, 36)[0]
    offset = page + (kernel + page - 1) // page * page
    got = {name.decode(): data for name, _, data, _
           in reader.entries(gzip.decompress(image[offset:offset + ramdisk]))}
    for name, path in add.items():
        assert got[name] == path.read_bytes(), name
        print(hashlib.sha256(got[name]).hexdigest(), name)
    for entry, data in original.items():
        if entry not in {MOD + "modules." + n for n in ("load", "dep", "alias", "softdep")}:
            assert data == got[entry], entry
    for name in ("qcom-scm", "qseecom", "sg"):
        entry = MOD + name + ".ko"
        print(hashlib.sha256(got[entry]).hexdigest(), entry, "(base unchanged)")
    sys.exit()

load = original[MOD + "modules.load"].decode().splitlines()
canon = lambda name: name.removesuffix(".ko").replace("-", "_")
providers = {canon(name): name for name in load}
lists = {name: original.get(MOD + "modules." + name, b"").decode().splitlines()
         for name in ("load", "dep", "alias", "softdep")}
for entry, path in add.items():
    name = path.name
    assert entry not in original
    depends = subprocess.check_output(["modinfo", "-F", "depends", path], text=True).strip()
    deps = [providers[canon(item)] for item in depends.split(",") if item]
    lists["dep"].append(f"{name}: {' '.join(deps)}".rstrip())
    lists["load"].append(name)
    providers[canon(name)] = name
    for key in ("alias", "softdep"):
        rows = subprocess.check_output(["modinfo", "-F", key, path], text=True).splitlines()
        for row in rows:
            lists[key].append(f"alias {row} {canon(name)}" if key == "alias" else f"softdep {canon(name)} {row}")
replace = {}
for key, rows in lists.items():
    entry = MOD + "modules." + key
    if rows and entry in original:
        path = WORK / ("modules." + key)
        path.write_text("\n".join(rows) + "\n")
        replace[entry] = str(path)
(WORK / "initramfs-spec.json").write_text(json.dumps({
    "add": {name: str(path) for name, path in add.items()},
    "replace": replace,
    "add_template": MOD + "sg.ko",
}, indent=2) + "\n")
