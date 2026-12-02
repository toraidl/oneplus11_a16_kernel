#!/usr/bin/env python3
"""Pack and verify the E5BC PAS probe diagnostic from the frozen E5BA image."""

import json
import runpy
import subprocess
from pathlib import Path

C = Path(__file__).resolve().parent
R = C.parent
BA = R / "review-e5ba-fastrpc-20261203"
TOOLS = R / "review-r47-qseecom-module-20261201" / "tools"
BUILD = runpy.run_path(str(R / "build-pid1-diag.py"))
GATE = BUILD["GATE"]
K = BUILD["K"]
BASE_SHA = "d6243072aed5abcb4d768e7257d0ab9c33e9d17dcd3d3efa8a3dcf85eb213f51"
MODULES = ("qcom_q6v5_pas.ko", "qcom_q6v5.ko")


def stage_runner(work, image):
    runner = BUILD["stage_runner"](work, "e5bc", "fastrpc", image)
    script = runner.read_text()
    changes = {
        '        ls -l /dev/adsprpc* 2>&1':
            '        ls -l /dev/adsprpc* 2>&1\n        cat /dev/fx3-e5bc-diag.txt',
        'FX3SEL E5B[AB]|pil': 'FX3SEL E5BC|FX3E5BC|pil',
        '    if ! grep -aqE':
            '    bounded "$CAP_END" 4 "$ADB" -s "$S" exec-out cat /dev/fx3-e5bc-diag.txt \\\n'
            '        > "$RUN/root-diagnostics.txt" 2> "$RUN/root-diagnostics.err"\n'
            '    if ! grep -aqE',
    }
    for old, new in changes.items():
        if script.count(old) != 1:
            raise ValueError(f"unexpected runner template at {old}")
        script = script.replace(old, new)
    runner.write_text(script)
    subprocess.run(["sh", "-n", runner], check=True)
    return runner


def main():
    work = C / "work"
    work.mkdir(exist_ok=True)
    (C / "logs").mkdir(exist_ok=True)
    image = C / "E5BC-fastrpc-probe.img"
    original = BUILD["checked"](BA / "E5BA-fastrpc.img", BASE_SHA)
    base = BUILD["unpack"](original)
    original_members = BUILD["blob_map"](base["ramdisk"])
    dtb = work / "e5bc.dtb"
    dtb.write_bytes(base["dtb"])
    source_ramdisk = work / "base.cpio.gz"
    source_ramdisk.write_bytes(base["ramdisk"])
    kernel = K / "arch/arm64/boot/Image"
    if BUILD["checked"](kernel, BUILD["IMAGE_SHA"]) != base["kernel"]:
        raise ValueError("unexpected kernel in E5BA")
    helper = work / "fx3-drm-test"
    subprocess.run([BUILD["NDK"] / "aarch64-linux-android35-clang", "-static", "-O2",
                    "-Wall", "-Wextra", "-Werror", "-I", R,
                    C / "src/fx3-e5bc-root-helper.c", "-o", helper], check=True)
    moddir = BUILD["MODDIR"]
    replacement = {moddir + name: str(C / "modules" / name) for name in MODULES}
    replacement["fx3-drm-test"] = str(helper)
    spec = {"replace": replacement, "add_template": moddir + "smem.ko"}
    (work / "spec.json").write_text(json.dumps(spec, indent=2) + "\n")
    ramdisk = work / "e5bc.cpio.gz"
    ramdisk.unlink(missing_ok=True)
    BUILD["run_to_file"](["python3", TOOLS / "edit-initramfs.py", source_ramdisk,
                          ramdisk, work / "spec.json"], C / "logs/ramdisk.log")
    command = BUILD["cmdline_fields"](original)
    BUILD["run_to_file"](["python3", R / "exp-boot1/pack_boot.py", image, kernel,
                          ramdisk, dtb, b"".join(command).decode("ascii")],
                         C / "logs/pack.log")
    packed = image.read_bytes()
    actual = BUILD["unpack"](packed)
    header = bytearray(packed[:4096])
    header[16:20] = original[16:20]
    if (header != original[:4096] or actual != {**base, "ramdisk": ramdisk.read_bytes()}
        or BUILD["cmdline_fields"](packed) != command or len(packed) >= 96 * 1024**2):
        raise ValueError("boot-v2 header, payload or size failed readback")
    members = BUILD["blob_map"](actual["ramdisk"])
    if members.keys() != original_members.keys():
        raise ValueError("CPIO member set changed")
    changed = {key.decode() for key, val in members.items() if val != original_members[key]}
    if changed != replacement.keys() or any(
        members[key.encode()] != Path(file).read_bytes() for key, file in replacement.items()
    ):
        raise ValueError(f"unexpected CPIO replacements {changed}")
    abi = []
    for name in MODULES:
        key = BUILD["path_key"](name)
        old = dict(GATE["versions"](original_members[key]))
        new = dict(GATE["versions"](members[key]))
        old_info = GATE["modinfo"](original_members[key])
        new_info = GATE["modinfo"](members[key])
        if not old.items() <= new.items() or old_info.get("depends") != new_info.get("depends"):
            raise ValueError(f"{name}: changed baseline CRC or dependency")
        before = work / ("e5ba-" + name)
        before.write_bytes(original_members[key])
        old_exports, old_crc = GATE["symbols"](before)
        new_exports, new_crc = GATE["symbols"](C / "modules" / name)
        if old_exports != new_exports or any(old_crc[k] != new_crc[k] for k in old_exports):
            raise ValueError(f"{name}: changed export ABI")
        abi.append(f"{name} preserves {len(old)} import CRCs and {len(old_exports)} export CRCs; "
                   f"diagnostic imports {', '.join(sorted(new.keys() - old.keys()))}")
    BUILD["run_to_file"](["python3", TOOLS / "offline-gate.py", K / "vmlinux",
                          K / "modules.builtin", image], C / "offline-gate.txt")
    runner = stage_runner(work, image)
    sha = BUILD["digest"]
    data = [f"image {sha(packed)} {len(packed)} bytes", f"base {BASE_SHA}"]
    data.extend(f"{name} {sha(blob)} {len(blob)} bytes" for name, blob in actual.items())
    primary = command[0].rstrip(b" ")
    data.extend([f"cmdline[512] {primary.decode()} (space padding={len(command[0])-len(primary)})",
                 f"extra_cmdline[1024] {command[1].decode()}",
                 f"CPIO replacements: {', '.join(sorted(changed))}", *abi,
                 "PASS identical kernel, DTB and both cmdline fields; exact CPIO and ABI"])
    (C / "payload-readback.txt").write_text("\n".join(data) + "\n")
    artifacts = [image, dtb, ramdisk, helper, runner, *(C / "modules" / n for n in MODULES)]
    (C / "SHA256SUMS").write_text("".join(
        f"{sha(p.read_bytes())}  {p.relative_to(C)}\n" for p in artifacts))
    (C / "ALLOW_RUN").write_text("One temporary E5BC FastRPC probe boot on USB serial 7f95dee9 (PEDM00/OP4E5D).\n"
                                 f"{sha(packed)}  {image.name}\n"
                                 "Operator must verify the active STOP_ALL_TESTS disposition before staging.\n")
    print("\n".join(data))


if __name__ == "__main__":
    main()
