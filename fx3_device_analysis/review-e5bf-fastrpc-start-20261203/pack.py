#!/usr/bin/env python3
"""Build E5BF by replacing PAS and the diagnostic helper in the frozen E5BE image."""

import json
import runpy
import subprocess
from pathlib import Path

F = Path(__file__).resolve().parent
R = F.parent
BE = R / "review-e5be-fastrpc-sysmon-20261203"
TOOLS = R / "review-r47-qseecom-module-20261201" / "tools"
BUILD = runpy.run_path(str(R / "build-pid1-diag.py"))
GATE = BUILD["GATE"]
K = BUILD["K"]
BASE_SHA = "3b076fb15660b2ff72a4c4a60793b2ea2427ed37a2f3f0c47150e37c95866191"
RUNNER_SHA = "0958c2a5f0a2cdc30d3d401a6f074331d93ec6ebdd61a45bc42490b9ac6676b4"
MODULE = "qcom_q6v5_pas.ko"


def stage_runner(work, image):
    source = BUILD["checked"](BE / "work/run-e5be-8t.sh", RUNNER_SHA).decode()
    swaps = (
        ("BASE=/data/local/tmp/fx3-e5be", "BASE=/data/local/tmp/fx3-e5bf"),
        ("NAME=E5BE-fastrpc-sysmon.img", f"NAME={image.name}"),
        ("CAP_END=$(( T0 + 120 ))", "CAP_END=$(( T0 + 62 ))"),
        ("/dev/fx3-e5bc-diag.txt", "/dev/fx3-e5bf-diag.txt"),
        ('LIVE_END=$(( T0 + 35 ))\n',
         'LIVE_END=$(( T0 + 35 ))\n' + (F / "early-capture-8t.sh").read_text()),
    )
    for old, new in swaps:
        if old not in source:
            raise ValueError(f"unexpected runner template at {old}")
        source = source.replace(old, new)
    first = source.index('\nif [ "$LIVE" -eq 1 ]; then\n    bounded "$CAP_END"')
    last = source.index("\n# Recovery timing", first)
    source = source[:first] + r"""
if [ "$LIVE" -eq 1 ]; then
    capture_diag first-live
    {
        bounded "$(( T0 + 58 ))" 58 "$ADB" -s "$S" exec-out dmesg -w |
            grep -aiE 'FX3.*E5BF|lpass|q6v5|remoteproc|rpmsg|fastrpc.*(probe|open)|Kernel panic|Internal error: Oops'
    } > "$RUN/dmesg-follow.txt" 2> "$RUN/dmesg-follow.err" &
    snapshot early
    bounded "$CAP_END" 3 "$ADB" -s "$S" exec-out dmesg \
        > "$RUN/dmesg-early.txt" 2> "$RUN/dmesg-early.err"
    while [ "$(elapsed)" -lt 50 ]; do sleep 1; done
    snapshot 50
else
    log "candidate missing by T+35s"
fi
wait "$EARLY_PID" || true
for point in 58 54 50 46 44 42 40 38 36 34 32 30 28 26 24 18 10 first-live; do
    if grep -Fq "boot_id=$CAND_ID" "$RUN/diag-$point.txt" 2>/dev/null &&
        [ -n "$CAND_ID" ]; then
        cp "$RUN/diag-$point.txt" "$RUN/root-diagnostics.txt"
        break
    fi
done
if [ "$LIVE" -eq 1 ]; then
    bounded "$CAP_END" 2 "$ADB" -s "$S" exec-out dmesg \
        > "$RUN/dmesg-final.txt" 2> "$RUN/dmesg-final.err"
fi
""" + source[last:]
    source = source.replace('    wait "$STREAM" 2>/dev/null || true\n', '')
    runner = work / "run-e5bf-8t.sh"
    runner.write_text(source)
    runner.chmod(0o755)
    subprocess.run(["sh", "-n", runner], check=True)
    return runner

def check_abi(work, module, before):
    after = module.read_bytes()
    old_imports = dict(GATE["versions"](before))
    new_imports = dict(GATE["versions"](after))
    if not old_imports.items() <= new_imports.items():
        raise ValueError("PAS import CRC set changed")
    old_info = GATE["modinfo"](before)
    new_info = GATE["modinfo"](after)
    for field in ("name", "depends", "alias", "vermagic"):
        if old_info.get(field) != new_info.get(field):
            raise ValueError(f"PAS {field} changed")
    baseline = work / ("e5be-" + MODULE)
    baseline.write_bytes(before)
    old_exports, old_crc = GATE["symbols"](baseline)
    new_exports, new_crc = GATE["symbols"](module)
    if old_exports != new_exports or any(old_crc[key] != new_crc[key] for key in old_exports):
        raise ValueError("PAS export ABI changed")
    if (b"sysmon_optional\0" not in after or b"fx3_probe_trace" not in after
        or b"fx3_start_trace" not in after):
        raise ValueError("PAS diagnostics missing from rebuilt module")
    return len(old_imports), len(old_exports)


def main():
    work = F / "work"
    work.mkdir(exist_ok=True)
    (F / "logs").mkdir(exist_ok=True)
    image = F / "E5BF-fastrpc-start.img"
    original = BUILD["checked"](BE / "E5BE-fastrpc-sysmon.img", BASE_SHA)
    base = BUILD["unpack"](original)
    members = BUILD["blob_map"](base["ramdisk"])
    kernel = K / "arch/arm64/boot/Image"
    if BUILD["checked"](kernel, BUILD["IMAGE_SHA"]) != base["kernel"]:
        raise ValueError("unexpected kernel in E5BE")

    dtb = work / "e5bf.dtb"
    dtb.write_bytes(base["dtb"])
    base_ramdisk = work / "base.cpio.gz"
    base_ramdisk.write_bytes(base["ramdisk"])
    module = F / "modules" / MODULE
    entry = BUILD["MODDIR"] + MODULE
    imports, exports = check_abi(work, module, members[entry.encode()])
    helper = work / "fx3-drm-test"
    subprocess.run([BUILD["NDK"] / "aarch64-linux-android35-clang", "-static", "-O2",
                    "-Wall", "-Wextra", "-Werror", "-I", R,
                    F / "src/fx3-e5bf-start.c", "-o", helper], check=True)
    spec = {"replace": {entry: str(module), "fx3-drm-test": str(helper)}, "add_template": BUILD["MODDIR"] + "smem.ko"}
    specfile = work / "spec.json"
    specfile.write_text(json.dumps(spec, indent=2) + "\n")
    ramdisk = work / "e5bf.cpio.gz"
    ramdisk.unlink(missing_ok=True)
    BUILD["run_to_file"](["python3", TOOLS / "edit-initramfs.py", base_ramdisk,
                          ramdisk, specfile], F / "logs/ramdisk.log")

    command = BUILD["cmdline_fields"](original)
    BUILD["run_to_file"](["python3", R / "exp-boot1/pack_boot.py", image, kernel,
                          ramdisk, dtb, b"".join(command).decode("ascii")],
                         F / "logs/pack.log")
    packed = image.read_bytes()
    actual = BUILD["unpack"](packed)
    header = bytearray(packed[:4096])
    header[16:20] = original[16:20]
    if (header != original[:4096] or actual != {**base, "ramdisk": ramdisk.read_bytes()}
        or BUILD["cmdline_fields"](packed) != command or len(packed) >= 96 * 1024**2):
        raise ValueError("boot-v2 header, payload or size failed readback")
    readback = BUILD["blob_map"](actual["ramdisk"])
    if readback != {**members, entry.encode(): module.read_bytes(),
                    b"fx3-drm-test": helper.read_bytes()}:
        raise ValueError("unexpected CPIO delta")
    if (members[entry.encode()] == readback[entry.encode()]
        or members[b"fx3-drm-test"] == readback[b"fx3-drm-test"]):
        raise ValueError("PAS payload did not change")
    BUILD["run_to_file"](["python3", TOOLS / "offline-gate.py", K / "vmlinux",
                          K / "modules.builtin", image], F / "offline-gate.txt")

    runner = stage_runner(work, image)
    sha = BUILD["digest"]
    primary = command[0].rstrip(b" ")
    proof = [f"image {sha(packed)} {len(packed)} bytes", f"E5BE base {BASE_SHA}"]
    proof.extend(f"{name} {sha(blob)} {len(blob)} bytes" for name, blob in actual.items())
    proof += [f"cmdline[512] {primary.decode()} (space padding={len(command[0])-len(primary)})",
              f"extra_cmdline[1024] {command[1].decode()}",
              f"CPIO replacements: {entry}, fx3-drm-test",
              f"PAS import CRCs unchanged: {imports}; export CRCs unchanged: {exports}",
              "PASS exact E5BE Image, DTB, both cmdline fields"]
    (F / "payload-readback.txt").write_text("\n".join(proof) + "\n")
    artifacts = [image, dtb, ramdisk, module, helper, runner]
    (F / "SHA256SUMS").write_text("".join(
        f"{sha(p.read_bytes())}  {p.relative_to(F)}\n" for p in artifacts))
    (F / "ALLOW_RUN").write_text("One temporary E5BF ADSP start diagnostic boot on USB serial 7f95dee9 (PEDM00/OP4E5D).\n"
                                 f"{sha(packed)}  {image.name}\n"
                                 "Operator must verify the active STOP_ALL_TESTS disposition before staging.\n")
    print("\n".join(proof))


if __name__ == "__main__":
    main()
