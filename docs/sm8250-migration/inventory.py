#!/usr/bin/env python3
"""Offline comparison of trusted local SM8250 archives. Prints JSON only."""
import argparse
import hashlib
import json
from pathlib import Path
import runpy
import subprocess
import tempfile

BASE = "217291b39de40270a18771fcaa0b891333b3ff86"
REV = "7231617de46aa339cba3ab2eb1c84a5aa9a4da46"
ROOT = Path(__file__).resolve().parents[2]
FX = ROOT / "fx3_device_analysis/bringup-20261207/fp-ofp-fix-20261211/r5"
KB = ROOT / "kebab_device_analysis/boot-v61-cam-fp-20261211"
KSU = ROOT / "fx3_device_analysis/review-ksu-20261205/impl"
MOD = "lib/modules/5.15/"
INI = "WCNSS_qcom_cfg.ini"


def sha(data):
    return hashlib.sha256(data).hexdigest()


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def boot(path, parser):
    data = path.read_bytes()
    parts = parser["parse_boot_v2"](data)
    cpio, trailer = parser["decompress_ramdisk"](parts["ramdisk"])
    files = {}
    for raw, _, payload in parser["parse_cpio"](cpio):
        name = raw.decode().removeprefix("./")
        if name.startswith(MOD) and name.endswith((".ko", "modules.load", "modules.dep")):
            if name in files:
                raise ValueError(f"Duplicate boot entry {name}")
            files[name] = sha(payload)
    if not any(name.endswith(".ko") for name in files):
        raise ValueError(f"No modules in {path}")
    return dict(image=sha(data), kernel=sha(parts["kernel"]), dtb=sha(parts["dtb"]),
                trailer=sha(trailer), files=files)


def vendor(path, extractor):
    configs = ["etc/wifi/qca6390/" + INI,
               "firmware/wlan/qca_cld/qca_cld3_wlan/" + INI,
               "etc/data/netmgr_config.xml"]
    with tempfile.TemporaryDirectory() as tmp:
        for directory in [MOD.rstrip("/")] + [str(Path(c).parent) for c in configs]:
            subprocess.run([extractor, "-i", path, "-X", directory, "-o", tmp],
                           stdout=subprocess.DEVNULL, check=True)
        root, = [p for p in Path(tmp).iterdir() if (p / MOD).is_dir()]
        files = {c: digest(root / c) for c in configs}
        for f in sorted((root / MOD).rglob("*")):
            if f.is_file() and (f.suffix == ".ko" or f.name in ("modules.dep", "modules.load")):
                files[str(f.relative_to(root))] = digest(f)
        if not any(name.endswith(".ko") for name in files):
            raise ValueError(f"No modules in {path}")
        return dict(image=digest(path), files=files)


def compare(a, b):
    left, right = [{s for s in row["files"] if s.endswith(".ko")} for row in (a, b)]
    diff = sorted(s for s in left & right if a["files"][s] != b["files"][s])
    return dict(left=len(left), right=len(right), identical=len(left & right) - len(diff),
                changed=diff, left_only=sorted(left - right), right_only=sorted(right - left))


def inventory(repo, extractor):
    def git(*args):
        return subprocess.check_output(["git", "-C", repo, *args])

    pack = repo / "tools/sm8250/pack_boot.py"
    if pack.read_bytes() != git("show", REV + ":tools/sm8250/pack_boot.py"):
        raise ValueError(f"Use pack_boot.py from {REV}")
    parser = runpy.run_path(str(pack))
    boots = {"findx3-r5": boot(FX / "boot-fp-ofp-fix-r5-20261211.img", parser)}
    for v in (61, 64):
        boots[f"kebab-v{v}"] = boot(repo / f"out/kebab/boot-kebab-v{v}-pure.img", parser)
    vendors = {
        "findx3-r5": vendor(FX / "vendor-fp-ofp-r5-20261211.img", extractor),
        "kebab-v3": vendor(KB / "out/vendor-kebab-5.15-v3.img", extractor),
    }
    camera = FX.parents[1] / "camera-cvp-synx-20261211/SHA256SUMS"
    manifest = {}
    for line in camera.read_text().splitlines():
        expected, path = line.split(maxsplit=1)
        if digest(ROOT / path) != expected:
            raise ValueError(f"Camera archive drift: {path}")
        manifest[MOD + Path(path).name] = expected
    if len(manifest) != 9:
        raise ValueError("Expected nine archived camera modules")
    other = vendors["kebab-v3"]["files"]
    camera_matches = [p for p in manifest if other.get(p) == manifest[p]]
    pairs = {
        "boot_findx3_r5_vs_kebab_v61": compare(boots["findx3-r5"], boots["kebab-v61"]),
        "boot_kebab_v61_vs_v64": compare(boots["kebab-v61"], boots["kebab-v64"]),
        "vendor_findx3_r5_vs_kebab_v3": compare(vendors["findx3-r5"], vendors["kebab-v3"]),
    }
    refs = {p.name: digest(p) for p in [KSU / "Image-ksu-v3.2.2",
            KSU / "Image-control-noksu-v3.2.2", KSU / "vmlinux.symvers-ksu-v3.2.2",
            KSU / "vmlinux.symvers-control-noksu", KSU / "config-ksu-v3.2.2"]}
    src = ROOT / ".kernel-sources/e5-src"
    refs["e5-config"] = digest(src / ".config")
    refs["defconfig"] = sha(git("show", REV + ":arch/arm64/configs/vendor/sm8250_515_defconfig"))
    changed = {}
    scanned = 0
    for line in git("ls-tree", "-r", BASE).decode().splitlines():
        meta, name = line.split("\t", 1)
        mode, _, obj = meta.split()
        if not mode.startswith("100") or not name.endswith((".c", ".h", ".S", ".mk", ".rs", "Kconfig", "Makefile")):
            continue
        scanned += 1
        data = (src / name).read_bytes()
        blob = hashlib.sha1(f"blob {len(data)}\0".encode() + data).hexdigest()
        if blob != obj:
            changed[name] = dict(base_git_blob=obj, e5_sha256=sha(data))
    return dict(kernel_revision=REV, import_revision=BASE, source_files_compared=scanned,
                findx3_camera_manifest=manifest, camera_matches_kebab_v3=sorted(camera_matches),
                source_deltas=changed, references=refs, comparisons=pairs, boot=boots, vendor=vendors)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--kernel", type=Path, default=Path.home() / "kernel_sm8250_5.15")
    cli.add_argument("--extractor", type=Path,
                     default=Path.home() / "coloros_port/bin/Linux/x86_64/extract.erofs")
    args = cli.parse_args()
    print(json.dumps(inventory(args.kernel, args.extractor), indent=2, sort_keys=True))
