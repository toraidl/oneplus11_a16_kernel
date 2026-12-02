#!/usr/bin/env python3
"""Pack the E5BD composition diagnostic from E5ax without changing its modules."""

import json
import runpy
import subprocess
from pathlib import Path

D = Path(__file__).resolve().parent
R = D.parent
BUILD = runpy.run_path(str(R / "build-pid1-diag.py"))
K = BUILD["K"]
TOOLS = R / "review-r47-qseecom-module-20261201" / "tools"


def stage_runner(work, image):
    runner = BUILD["stage_runner"](work, "e5bd", "composition", image)
    script = runner.read_text()
    first = script.index("\nsnapshot() {")
    last = script.index('\nif [ "$LIVE" -eq 1 ]; then', first)
    script = script[:first] + "\n" + (D / "display-capture-8t.sh").read_text() + script[last:]
    script = script.replace("FX3SEL E5B[AB]|pil", "FX3SEL E5BD|wr_ptr|rd_ptr|tearcheck|"
                            "commit_done|SDE|cold_post_on|qsee_ion|dma.heap|dma.buf|"
                            "PRIME|ADDFB|kgsl|fence|pil")
    script = script.replace("for point in 35 65 95;", "for point in 36 66 96;")
    runner.write_text(script)
    subprocess.run(["sh", "-n", runner], check=True)
    return runner


def main():
    work = D / "work"
    work.mkdir(exist_ok=True)
    (D / "logs").mkdir(exist_ok=True)
    pick = lambda name: BUILD[name]
    image = D / "E5BD-android-composition.img"
    ax = pick("checked")(pick("AX") / "E5ax-qcom-heap.img", pick("AX_SHA"))
    ay = pick("checked")(pick("AY") / "E5ay-fastrpc-bright.img", pick("AY_SHA"))
    expected = pick("unpack")(ax)
    members = pick("blob_map")(expected["ramdisk"])
    ay_members = pick("blob_map")(pick("unpack")(ay)["ramdisk"])
    if members[b"init.stock"] != ay_members[b"init.stock"]:
        raise ValueError("stock init differs between E5ay and E5ax")
    kernel = K / "arch/arm64/boot/Image"
    if pick("checked")(kernel, pick("IMAGE_SHA")) != expected["kernel"]:
        raise ValueError("unexpected kernel in E5ax")
    dtb = work / "e5bd.dtb"
    dtb.write_bytes(expected["dtb"])
    base = work / "base.cpio.gz"
    base.write_bytes(expected["ramdisk"])
    wrapper = work / "init-wrapper"
    wrapper.write_bytes(ay_members[b"init"])
    helper = work / "fx3-drm-test"
    subprocess.run([pick("NDK") / "aarch64-linux-android35-clang", "-static", "-O2", "-Wall",
                    "-Wextra", "-Werror", "-I", R, D / "src/fx3-e5bd-display.c",
                    "-o", helper], check=True)
    spec = {"replace": {"init": str(wrapper)}, "add": {"fx3-drm-test": str(helper)},
            "add_template": "fx3-early-adb"}
    specfile = work / "spec.json"
    specfile.write_text(json.dumps(spec, indent=2) + "\n")
    ramdisk = work / "e5bd.cpio.gz"
    ramdisk.unlink(missing_ok=True)
    pick("run_to_file")(["python3", TOOLS / "edit-initramfs.py", base, ramdisk, specfile],
                        D / "logs/ramdisk.log")

    cmdline, extra = pick("cmdline_fields")(ax)
    if extra or b"log_buf_len=" in cmdline:
        raise ValueError("unexpected E5ax boot-v2 command line")
    extra = b"log_buf_len=16M"
    command = cmdline.ljust(512, b" ") + extra
    pick("run_to_file")(["python3", R / "exp-boot1/pack_boot.py", image, kernel,
                        ramdisk, dtb, command.decode("ascii")], D / "logs/pack.log")
    packed = image.read_bytes()
    actual = pick("unpack")(packed)
    header = bytearray(packed[:4096])
    for offset, size in ((16, 4), (64, 512), (608, 1024)):
        header[offset:offset+size] = ax[offset:offset+size]
    if (header != ax[:4096] or actual != {**expected, "ramdisk": ramdisk.read_bytes()}
        or pick("cmdline_fields")(packed) != [cmdline.ljust(512, b" "), extra]
        or len(packed) >= 96 * 1024**2):
        raise ValueError("boot-v2 header, payload or size failed readback")
    verified = pick("blob_map")(actual["ramdisk"])
    if verified != {**members, b"init": wrapper.read_bytes(), b"fx3-drm-test": helper.read_bytes()}:
        raise ValueError("unexpected CPIO delta")

    pick("run_to_file")(["python3", TOOLS / "offline-gate.py", K / "vmlinux",
                        K / "modules.builtin", image], D / "offline-gate.txt")
    runner = stage_runner(work, image)
    sha = pick("digest")
    proof = [f"image {sha(packed)} {len(packed)} bytes", f"E5ax base {pick('AX_SHA')}"]
    proof.extend(f"{name} {sha(blob)} {len(blob)} bytes" for name, blob in actual.items())
    proof += [f"cmdline[512] {cmdline.decode()} (space padding={512-len(cmdline)})",
              f"extra_cmdline[1024] {extra.decode()}",
              "CPIO changes: init replaced, fx3-drm-test added",
              "PASS exact E5ax kernel, DTB and all module/loader records"]
    (D / "payload-readback.txt").write_text("\n".join(proof) + "\n")
    artifacts = [image, dtb, ramdisk, helper, runner]
    (D / "SHA256SUMS").write_text("".join(
        f"{sha(p.read_bytes())}  {p.relative_to(D)}\n" for p in artifacts))
    (D / "ALLOW_RUN").write_text("One temporary E5BD composition boot on USB serial 7f95dee9 (PEDM00/OP4E5D).\n"
                                 f"{sha(packed)}  {image.name}\n"
                                 "Operator must verify the active STOP_ALL_TESTS disposition before staging.\n")
    print("\n".join(proof))


if __name__ == "__main__":
    main()
