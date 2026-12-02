#!/usr/bin/env python3
"""Pack the bounded Q6 retry and recovery watchdog onto E5BI."""

import json
from pathlib import Path
import runpy
import subprocess

HERE = Path(__file__).resolve().parent
BASE = HERE.parent / "review-e5bi-glink-start-20261203"
BASE_IMAGE = "E5BI-kona-glink-start.img"
BASE_SHA = "914491849e78c664ee9af71ab221ac35e0bc5c4471d4293be9405a5bc9106e87"
IMAGE = "E5BK-kona-q6-retry.img"
MODULE = "q6core.ko"
HELPER = b"fx3-drm-test"

E5BI = runpy.run_path(str(BASE / "pack.py"))
BUILD = E5BI["BUILD"]
GATE = BUILD["GATE"]
TOOLS = BUILD["TOOLS"]
K = BUILD["K"]
SHA = BUILD["digest"]


def verify_abi(work, old_bytes, module):
    new_bytes = module.read_bytes()
    old = work / "e5bi-q6core.ko"
    old.write_bytes(old_bytes)
    before, after = (GATE["modinfo"](blob) for blob in (old_bytes, new_bytes))
    old_scm = before.pop("scmversion", [])
    new_scm = after.pop("scmversion", [])
    if before != after or after["vermagic"] != [E5BI["VERMAGIC"]]:
        raise ValueError("unexpected q6core module metadata")
    if GATE["symbols"](old) != GATE["symbols"](module):
        raise ValueError("q6core export ABI changed")

    removed = {"cancel_work_sync", "msleep", "queue_work_on"}
    added = {"cancel_delayed_work_sync", "delayed_work_timer_fn", "init_timer_key",
             "jiffies", "jiffies_to_msecs", "queue_delayed_work_on"}
    baseline, current = ({line[-1] for line in GATE["nm"](p, "-u")} for p in (old, module))
    if baseline - current != removed or current - baseline != added:
        raise ValueError("unexpected q6core import delta")
    baseline, current = (dict(GATE["versions"](blob)) for blob in (old_bytes, new_bytes))
    if (baseline.keys() - current.keys() != removed or current.keys() - baseline.keys() != added
            or any(baseline[name] != current[name] for name in baseline.keys() & current.keys())):
        raise ValueError("unexpected q6core import CRC delta")
    for marker in (b"FX3E5BH q6core_get_state", b"FX3E5BH LSM service version",
                   b"FX3E5BK q6core_retry", b"FX3E5BK LSM_retry"):
        if marker not in new_bytes:
            raise ValueError(f"missing q6core marker {marker!r}")
    lines = [f"vermagic={after['vermagic'][0]}",
             f"scmversion {old_scm} -> {new_scm}",
             f"__versions {len(baseline)} -> {len(current)}",
             "PASS q6core exports and overlapping import CRCs match E5BI",
             f"q6core.ko E5BI {SHA(old_bytes)}", f"q6core.ko E5BK {SHA(new_bytes)}",
             f"removed imports {' '.join(sorted(removed))}"]
    lines.extend(f"new import {name} 0x{current[name]:08x}" for name in sorted(added))
    (HERE / "module-abi.txt").write_text("\n".join(lines) + "\n")


def main():
    work = HERE / "work"
    logs = HERE / "logs"
    baseline = BUILD["checked"](BASE / BASE_IMAGE, BASE_SHA)
    before = BUILD["unpack"](baseline)
    kernel = K / "arch/arm64/boot/Image"
    if BUILD["checked"](kernel, BUILD["IMAGE_SHA"]) != before["kernel"]:
        raise ValueError("E5BI kernel Image mismatch")
    members = BUILD["blob_map"](before["ramdisk"])
    key = BUILD["path_key"](MODULE)
    module = HERE / "modules" / MODULE
    helper = work / HELPER.decode()
    verify_abi(work, members[key], module)
    if (work / "rebuilt-e5bf-helper").read_bytes() != members[HELPER]:
        raise ValueError("rebuild of the stock diagnostic helper differs from E5BI")
    if b"FX3E5BK watchdog reboot=RB_AUTOBOOT" not in helper.read_bytes():
        raise ValueError("watchdog missing from helper")

    replacements = {key: module, HELPER: helper}
    base_cpio = work / "base.cpio.gz"
    base_cpio.write_bytes(before["ramdisk"])
    spec = work / "spec.json"
    spec.write_text(json.dumps({"replace": {k.decode(): str(v) for k, v in replacements.items()},
                                "add_template": key.decode()}, indent=2) + "\n")
    ramdisk = work / "e5bk.cpio.gz"
    ramdisk.unlink(missing_ok=True)
    BUILD["run_to_file"](["python3", TOOLS / "edit-initramfs.py", base_cpio, ramdisk, spec],
                         logs / "ramdisk.log")
    dtb = work / "e5bk.dtb"
    dtb.write_bytes(before["dtb"])
    cmdline = BUILD["cmdline_fields"](baseline)
    staged = work / IMAGE
    BUILD["run_to_file"](["python3", HERE.parent / "exp-boot1/pack_boot.py", staged,
                          kernel, ramdisk, dtb, b"".join(cmdline).decode("ascii")],
                         logs / "pack.log")
    packed = staged.read_bytes()
    after = BUILD["unpack"](packed)
    header = bytearray(packed[:4096])
    header[16:20] = baseline[16:20]
    if (after != {**before, "ramdisk": ramdisk.read_bytes()} or header != baseline[:4096]
            or BUILD["cmdline_fields"](packed) != cmdline or len(packed) >= 96 * 1024**2):
        raise ValueError("unexpected E5BI payload or boot-v2 header delta")
    nrecords, nmodules = E5BI["verify_cpio"](before["ramdisk"], after["ramdisk"], replacements)
    for path, file in replacements.items():
        if members[path] == file.read_bytes():
            raise ValueError(f"unchanged diagnostic payload at {path!r}")
    runner = work / "run-e5bk-8t.sh"
    subprocess.run(["sh", "-n", runner], check=True)
    if rb"\b" in runner.read_bytes():
        raise ValueError("unsupported runner word-boundary escape")
    BUILD["run_to_file"](["python3", TOOLS / "offline-gate.py", K / "vmlinux",
                          K / "modules.builtin", staged], HERE / "offline-gate.txt")

    image = HERE / IMAGE
    staged.replace(image)
    digest = SHA(packed)
    lines = [f"image {digest} {len(packed)} bytes", f"E5BI input {BASE_SHA}",
             *(f"{name} {SHA(blob)} {len(blob)} bytes" for name, blob in after.items()),
             f"CPIO {nrecords} records, {nmodules} modules, metadata and order preserved",
             f"CPIO replaced only {key.decode()} and {HELPER.decode()}",
             f"helper E5BI {SHA(members[HELPER])}", f"helper E5BK {SHA(helper.read_bytes())}",
             f"PASS exact E5BI kernel, DTB, boot command fields and other {nmodules - 1} modules"]
    (HERE / "payload-readback.txt").write_text("\n".join(lines) + "\n")
    files = (image, dtb, ramdisk, module, helper, runner)
    (HERE / "SHA256SUMS").write_text("".join(
        f"{SHA(path.read_bytes())}  {path.relative_to(HERE)}\n" for path in files))
    line = f"{digest}  {IMAGE}"
    (HERE / "ALLOW_RUN").write_text(
        "One reviewed temporary E5BK Q6 retry boot on PEDM00/OP4E5D USB 7f95dee9.\n"
        f"{line}\n"
        "Coordinator reviews STOP_ALL_TESTS and stock recovery disposition before staging.\n")
    subprocess.run(["sha256sum", "-c", "SHA256SUMS"], cwd=HERE, check=True)
    if line not in (HERE / "ALLOW_RUN").read_text().splitlines():
        raise ValueError("ALLOW_RUN image SHA mismatch")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
