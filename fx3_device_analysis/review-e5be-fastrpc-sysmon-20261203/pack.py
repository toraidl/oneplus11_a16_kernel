#!/usr/bin/env python3
"""Build E5BE by replacing the PAS module in the frozen E5BC boot image."""

import json
import runpy
import subprocess
from pathlib import Path

E = Path(__file__).resolve().parent
R = E.parent
BC = R / "review-e5bc-fastrpc-probe-20261203"
TOOLS = R / "review-r47-qseecom-module-20261201" / "tools"
BUILD = runpy.run_path(str(R / "build-pid1-diag.py"))
GATE = BUILD["GATE"]
K = BUILD["K"]
BASE_SHA = "c9ab7b89856d4b6ecf328943d64e5e691102c721aac5f9785a25ebab9c959958"
RUNNER_SHA = "3ea94b8d6ea37ec0ec59784c4ac5fc66590aae5afb8d2d9ee79c2895612552ae"
MODULE = "qcom_q6v5_pas.ko"


def stage_runner(work, image):
    source = BUILD["checked"](BC / "work/run-e5bc-8t.sh", RUNNER_SHA).decode()
    for old, new in (
        ("BASE=/data/local/tmp/fx3-e5bc", "BASE=/data/local/tmp/fx3-e5be"),
        ("NAME=E5BC-fastrpc-probe.img", f"NAME={image.name}"),
    ):
        if source.count(old) != 1:
            raise ValueError(f"unexpected runner template at {old}")
        source = source.replace(old, new)
    runner = work / "run-e5be-8t.sh"
    runner.write_text(source)
    runner.chmod(0o755)
    subprocess.run(["sh", "-n", runner], check=True)
    return runner


def check_abi(work, module, before):
    after = module.read_bytes()
    old_imports = dict(GATE["versions"](before))
    new_imports = dict(GATE["versions"](after))
    if old_imports != new_imports:
        raise ValueError("PAS import CRC set changed")
    old_info = GATE["modinfo"](before)
    new_info = GATE["modinfo"](after)
    for field in ("name", "depends", "alias", "parm", "vermagic"):
        if old_info.get(field) != new_info.get(field):
            raise ValueError(f"PAS {field} changed")
    baseline = work / ("e5bc-" + MODULE)
    baseline.write_bytes(before)
    old_exports, old_crc = GATE["symbols"](baseline)
    new_exports, new_crc = GATE["symbols"](module)
    if old_exports != new_exports or any(old_crc[key] != new_crc[key] for key in old_exports):
        raise ValueError("PAS export ABI changed")
    if b"sysmon_optional\0" not in after or b"fx3_probe_trace" not in after:
        raise ValueError("PAS diagnostics missing from rebuilt module")
    return len(old_imports), len(old_exports)


def main():
    work = E / "work"
    work.mkdir(exist_ok=True)
    (E / "logs").mkdir(exist_ok=True)
    image = E / "E5BE-fastrpc-sysmon.img"
    original = BUILD["checked"](BC / "E5BC-fastrpc-probe.img", BASE_SHA)
    base = BUILD["unpack"](original)
    members = BUILD["blob_map"](base["ramdisk"])
    kernel = K / "arch/arm64/boot/Image"
    if BUILD["checked"](kernel, BUILD["IMAGE_SHA"]) != base["kernel"]:
        raise ValueError("unexpected kernel in E5BC")

    dtb = work / "e5be.dtb"
    dtb.write_bytes(base["dtb"])
    base_ramdisk = work / "base.cpio.gz"
    base_ramdisk.write_bytes(base["ramdisk"])
    module = E / "modules" / MODULE
    entry = BUILD["MODDIR"] + MODULE
    imports, exports = check_abi(work, module, members[entry.encode()])
    spec = {"replace": {entry: str(module)}, "add_template": BUILD["MODDIR"] + "smem.ko"}
    specfile = work / "spec.json"
    specfile.write_text(json.dumps(spec, indent=2) + "\n")
    ramdisk = work / "e5be.cpio.gz"
    ramdisk.unlink(missing_ok=True)
    BUILD["run_to_file"](["python3", TOOLS / "edit-initramfs.py", base_ramdisk,
                          ramdisk, specfile], E / "logs/ramdisk.log")

    command = BUILD["cmdline_fields"](original)
    BUILD["run_to_file"](["python3", R / "exp-boot1/pack_boot.py", image, kernel,
                          ramdisk, dtb, b"".join(command).decode("ascii")],
                         E / "logs/pack.log")
    packed = image.read_bytes()
    actual = BUILD["unpack"](packed)
    header = bytearray(packed[:4096])
    header[16:20] = original[16:20]
    if (header != original[:4096] or actual != {**base, "ramdisk": ramdisk.read_bytes()}
        or BUILD["cmdline_fields"](packed) != command or len(packed) >= 96 * 1024**2):
        raise ValueError("boot-v2 header, payload or size failed readback")
    readback = BUILD["blob_map"](actual["ramdisk"])
    if readback != {**members, entry.encode(): module.read_bytes()}:
        raise ValueError("unexpected CPIO delta")
    if members[entry.encode()] == readback[entry.encode()]:
        raise ValueError("PAS payload did not change")
    BUILD["run_to_file"](["python3", TOOLS / "offline-gate.py", K / "vmlinux",
                          K / "modules.builtin", image], E / "offline-gate.txt")

    runner = stage_runner(work, image)
    sha = BUILD["digest"]
    primary = command[0].rstrip(b" ")
    proof = [f"image {sha(packed)} {len(packed)} bytes", f"E5BC base {BASE_SHA}"]
    proof.extend(f"{name} {sha(blob)} {len(blob)} bytes" for name, blob in actual.items())
    proof += [f"cmdline[512] {primary.decode()} (space padding={len(command[0])-len(primary)})",
              f"extra_cmdline[1024] {command[1].decode()}",
              f"CPIO sole replacement: {entry}",
              f"PAS import CRCs unchanged: {imports}; export CRCs unchanged: {exports}",
              "PASS exact E5BC Image, DTB, both cmdline fields and helper"]
    (E / "payload-readback.txt").write_text("\n".join(proof) + "\n")
    artifacts = [image, dtb, ramdisk, module, runner]
    (E / "SHA256SUMS").write_text("".join(
        f"{sha(p.read_bytes())}  {p.relative_to(E)}\n" for p in artifacts))
    (E / "ALLOW_RUN").write_text("One temporary E5BE ADSP/FastRPC boot on USB serial 7f95dee9 (PEDM00/OP4E5D).\n"
                                 f"{sha(packed)}  {image.name}\n"
                                 "Operator must verify the active STOP_ALL_TESTS disposition before staging.\n")
    print("\n".join(proof))


if __name__ == "__main__":
    main()
