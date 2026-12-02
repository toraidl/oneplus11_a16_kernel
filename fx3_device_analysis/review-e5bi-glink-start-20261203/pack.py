#!/usr/bin/env python3
"""Replace the two GLINK modules in the frozen E5BH boot-v2 image."""

import gzip
import json
from pathlib import Path
import runpy
import subprocess

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
BASE = ROOT / "review-e5bh-kona-audio-20261203"
BASE_SHA = "df36e773de2149499accc23571605f1441825fbe384981efd4f6e27daea3b0a1"
IMAGE = "E5BI-kona-glink-start.img"
REPLACE = ("glink_probe.ko", "qcom_glink.ko")
SMEM_START = "qcom_glink_smem_start"
VERMAGIC = "5.15.197-g8b939bbf6d30-dirty SMP preempt mod_unload modversions aarch64"

BUILD = runpy.run_path(str(BASE / "pack.py"))["BUILD"]
GATE = BUILD["GATE"]
TOOLS = BUILD["TOOLS"]
K = BUILD["K"]
EDIT = runpy.run_path(str(TOOLS / "edit-initramfs.py"))
DIGEST = BUILD["digest"]


def cmdline_fields(baseline):
    first, extra = [field.split() for field in BUILD["cmdline_fields"](baseline)]
    if extra.count(b"log_buf_len=16M") != 1:
        raise ValueError("unexpected E5BH log buffer argument")
    extra.remove(b"log_buf_len=16M")
    diagnostic = [b"audit=0", b"log_buf_len=8M"]
    while len(b" ".join(first + diagnostic)) >= 512:
        extra.insert(0, first.pop())
    # The inherited packer splits at byte 512. Keep a separator at the boundary.
    return b" ".join(first + diagnostic).ljust(512, b" "), b" ".join(extra + diagnostic)


def verify_abi(work, baseline, modules):
    proof = []
    for name, path in modules.items():
        before = baseline[BUILD["path_key"](name)]
        after = path.read_bytes()
        old = work / ("e5bh-" + name)
        old.write_bytes(before)
        if GATE["modinfo"](before) != GATE["modinfo"](after):
            raise ValueError(f"{name}: module metadata changed")
        if GATE["modinfo"](after)["vermagic"] != [VERMAGIC]:
            raise ValueError(f"{name}: unexpected vermagic")
        if GATE["symbols"](old) != GATE["symbols"](path):
            raise ValueError(f"{name}: exported symbols or CRCs changed")

        old_imports = {row[-1] for row in GATE["nm"](old, "-u")}
        new_imports = {row[-1] for row in GATE["nm"](path, "-u")}
        added = {SMEM_START} if name == "glink_probe.ko" else set()
        if new_imports != old_imports | added or old_imports & added:
            raise ValueError(f"{name}: unexpected import delta {old_imports ^ new_imports}")
        old_versions = dict(GATE["versions"](before))
        new_versions = dict(GATE["versions"](after))
        if new_versions.keys() != old_versions.keys() | added or any(
                new_versions[symbol] != crc for symbol, crc in old_versions.items()):
            raise ValueError(f"{name}: unexpected __versions delta")
        if b"FX3E5BI" not in after:
            raise ValueError(f"{name}: instrumentation missing")
        proof.extend([f"{name} vermagic={VERMAGIC}",
                      f"{name} exports/CRCs and existing imports/CRCs match E5BH",
                      f"{name} __versions={len(new_versions)}",
                      f"{name} E5BH {DIGEST(before)}",
                      f"{name} E5BI {DIGEST(after)}"])
        for symbol in sorted(added):
            proof.append(f"{name} new import {symbol} CRC=0x{new_versions[symbol]:08x}")
        if name == "glink_probe.ko":
            proof.extend(f"                 U {s}" for s in sorted(new_imports)
                         if s.startswith("qcom_glink_smem_"))
    (HERE / "module-abi.txt").write_text("\n".join(proof) + "\n")


def verify_cpio(old, new, replacements):
    before = list(EDIT["entries"](gzip.decompress(old)))
    after = list(EDIT["entries"](gzip.decompress(new)))
    if len(before) != len(after):
        raise ValueError("CPIO entry count changed")
    for (name, fields, _, raw), entry in zip(before, after):
        if name in replacements:
            expected = EDIT["record"](fields, name, replacements[name].read_bytes())
        else:
            expected = raw
        if entry[3] != expected:
            raise ValueError(f"unexpected CPIO record delta for {name!r}")
    return len(after), sum(name.endswith(b".ko") for name, *_ in after)


def main():
    work = HERE / "work"
    logs = HERE / "logs"
    baseline = BUILD["checked"](BASE / "E5BH-kona-audio-apr.img", BASE_SHA)
    before = BUILD["unpack"](baseline)
    kernel = K / "arch/arm64/boot/Image"
    if BUILD["checked"](kernel, BUILD["IMAGE_SHA"]) != before["kernel"]:
        raise ValueError("E5BH kernel Image mismatch")

    modules = {name: HERE / "modules" / name for name in REPLACE}
    verify_abi(work, BUILD["blob_map"](before["ramdisk"]), modules)
    cpio = work / "base.cpio.gz"
    cpio.write_bytes(before["ramdisk"])
    replacements = {BUILD["path_key"](name): path for name, path in modules.items()}
    spec = {"replace": {key.decode(): str(path) for key, path in replacements.items()},
            "add_template": BUILD["path_key"]("glink_probe.ko").decode()}
    spec_path = work / "spec.json"
    spec_path.write_text(json.dumps(spec, indent=2) + "\n")
    ramdisk = work / "e5bi.cpio.gz"
    ramdisk.unlink(missing_ok=True)
    BUILD["run_to_file"](["python3", TOOLS / "edit-initramfs.py", cpio, ramdisk, spec_path],
                         logs / "ramdisk.log")
    dtb = work / "e5bi.dtb"
    dtb.write_bytes(before["dtb"])
    cmdline = cmdline_fields(baseline)
    staged = work / IMAGE
    BUILD["run_to_file"](["python3", ROOT / "exp-boot1/pack_boot.py", staged, kernel, ramdisk,
                          dtb, b"".join(cmdline).decode("ascii")], logs / "pack.log")
    packed = staged.read_bytes()
    after = BUILD["unpack"](packed)
    header = bytearray(packed[:4096])
    for start, end in ((16, 20), (64, 576), (608, 1632)):
        header[start:end] = baseline[start:end]
    if (after != {**before, "ramdisk": ramdisk.read_bytes()} or header != baseline[:4096]
            or BUILD["cmdline_fields"](packed) != list(cmdline) or len(packed) >= 96 * 1024**2):
        raise ValueError("payload or boot-v2 header check failed")
    nrecords, nmodules = verify_cpio(before["ramdisk"], after["ramdisk"], replacements)
    runner = work / "run-e5bi-8t.sh"
    subprocess.run(["sh", "-n", runner], check=True)
    if rb"\b" in runner.read_bytes():
        raise ValueError("Toybox-incompatible word-boundary pattern in runner")
    BUILD["run_to_file"](["python3", TOOLS / "offline-gate.py", K / "vmlinux",
                          K / "modules.builtin", staged], HERE / "offline-gate.txt")

    image = HERE / IMAGE
    staged.replace(image)
    sha = DIGEST(packed)
    proof = [f"image {sha} {len(packed)} bytes", f"E5BH base {BASE_SHA}",
             *(f"{name} {DIGEST(blob)} {len(blob)} bytes" for name, blob in after.items()),
             f"cmdline[512] {cmdline[0].decode().rstrip()}",
             f"extra_cmdline[1024] {cmdline[1].decode()}",
             f"CPIO same order and metadata, {nrecords} records, {nmodules} modules",
             f"CPIO replacements {' '.join(REPLACE)}",
             f"PASS exact E5BH Image, DTB, helper, other {nmodules - len(REPLACE)} modules and CPIO records"]
    (HERE / "payload-readback.txt").write_text("\n".join(proof) + "\n")
    artifacts = (image, dtb, ramdisk, runner, *modules.values())
    (HERE / "SHA256SUMS").write_text("".join(
        f"{DIGEST(p.read_bytes())}  {p.relative_to(HERE)}\n" for p in artifacts))
    (HERE / "ALLOW_RUN").write_text(
        "One reviewed temporary E5BI GLINK diagnostic boot on USB serial 7f95dee9 (PEDM00/OP4E5D).\n"
        f"{sha}  {IMAGE}\n"
        "Coordinator reviews the existing STOP_ALL_TESTS disposition before staging.\n")
    subprocess.run(["sha256sum", "-c", "SHA256SUMS"], cwd=HERE, check=True)
    if f"{sha}  {IMAGE}" not in (HERE / "ALLOW_RUN").read_text().splitlines():
        raise ValueError("ALLOW_RUN image SHA mismatch")
    print("\n".join(proof), flush=True)


if __name__ == "__main__":
    main()
