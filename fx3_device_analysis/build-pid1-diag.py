#!/usr/bin/env python3
"""Build the E5ba or E5bb boot image from its frozen Android boot-v2 base."""

import argparse
import difflib
import gzip
import hashlib
import json
import re
import runpy
import shutil
import struct
import subprocess
from pathlib import Path

R = Path(__file__).resolve().parent
AY = R / "review-e5ay-fastrpc-bright-20261203"
AX = R / "review-e5ax-qcom-heap-20261202"
AZ = R / "review-e5az-smp2p-20261203"
A = R / "review-e5ba-fastrpc-20261203"
B = R / "review-e5bb-brightness-20261203"
TOOLS = R / "review-r47-qseecom-module-20261201" / "tools"
K = R / "review-e5aw-dmaheap-20261202" / "kernel"
MODDIR = "lib/modules/5.15/"
IMAGE_SHA = "94c4cc162a5891b9a116fdfd3e1af230874e5a6faccf829ff9a9ba0c6143ef53"
AY_SHA = "4799d6d23ac0149928699835967b2e076ff13f25ec5763b439ba12d4a94d19c7"
AX_SHA = "187e664d489c803366a22bb2fab738b400f76aaf5522845a60c67105d1d623ae"
NDK = Path("/home/bruce/android-sdk/ndk/28.2.13676358/toolchains/llvm/prebuilt/linux-x86_64/bin")
GATE = runpy.run_path(str(TOOLS / "offline-gate.py"))


def digest(data):
    return hashlib.sha256(data).hexdigest()


def checked(path, sha):
    data = path.read_bytes()
    if digest(data) != sha:
        raise ValueError(f"unexpected SHA-256 for {path}")
    return data


def u32(data, offset):
    return struct.unpack_from("<I", data, offset)[0]


def unpack(image):
    page = u32(image, 36)
    if image[:8] != b"ANDROID!" or u32(image, 40) != 2 or page != 4096:
        raise ValueError("expected Android boot v2, 4096-byte page")
    if any(u32(image, off) for off in (24, 1632)):
        raise ValueError("unexpected second stage or recovery DTBO")
    off = page
    sections = {}
    for name, size_field in (("kernel", 8), ("ramdisk", 16), ("dtb", 1648)):
        size = u32(image, size_field)
        end = off + size
        next_page = (end + page - 1) // page * page
        if not size or next_page > len(image) or any(image[end:next_page]):
            raise ValueError(f"bad extent/padding for {name}")
        sections[name] = image[off:end]
        off = next_page
    if off != len(image):
        raise ValueError("unexpected trailer")
    return sections


def cmdline_fields(image):
    return [image[off:off + length].rstrip(b"\0")
            for off, length in ((64, 512), (608, 1024))]


def path_key(name):
    return (MODDIR + name).encode()


def blob_map(ramdisk):
    return GATE["newc"](gzip.decompress(ramdisk))


def dtc(*args, capture_output=False, stderr=None):
    return subprocess.run([K / "scripts/dtc/dtc", *args], check=True,
                          capture_output=capture_output, stderr=stderr)


def edit_dtb(base, work, dtb, log):
    text = dtc("-q", "-I", "dtb", "-O", "dts", base, capture_output=True).stdout.decode("latin1")
    block = runpy.run_path(str(AY / "dtb/patch-dtb.py"))["block"]
    updated = text
    for node in ("qcom,lpass@17300000", "qcom,turing@8300000", "qcom,ssc@5c00000"):
        start, end = block(updated, r"^\t\t" + re.escape(node) + r" \{", node)
        body = updated[start:end]
        for prop in ("mboxes", "mbox-names"):
            body, count = re.subn(r"^\t\t\t" + prop + r"\s*=[^\n]+\n", "", body, flags=re.M)
            if count != 1:
                raise ValueError(f"{node}: expected one {prop}, got {count}")
        if node == "qcom,lpass@17300000":
            body = body[:-1] + ('\treg-names = "vdd_cx", "vdd_mx";\n'
                                '\t\t\tvdd_cx-uV-uA = <0x180 0x00>;\n'
                                '\t\t\tvdd_mx-uV-uA = <0x180 0x00>;\n\t\t}')
        if node == "qcom,turing@8300000":
            if re.search(r"^\s*status\s*=", body, re.M):
                raise ValueError(f"{node}: unexpected baseline status")
            body = body[:-1] + '\tstatus = "disabled";\n\t\t}'
        updated = updated[:start] + body + updated[end:]
    dts = work / "candidate.dts"
    dts.write_bytes(updated.encode("latin1"))
    with log.open("wb") as errors:
        dtc("-I", "dts", "-O", "dtb", "-o", dtb, dts, stderr=errors)
    # Compare nodes and properties after normalization, independently of the
    # textual stringlist encoding used by dtc on its first decompile.
    tree = dtc("-q", "-s", "-I", "dtb", "-O", "dts", dtb, capture_output=True).stdout
    orig = dtc("-q", "-s", "-I", "dtb", "-O", "dts", base, capture_output=True).stdout
    return "".join(difflib.unified_diff(orig.decode("latin1").splitlines(True),
                                        tree.decode("latin1").splitlines(True),
                                        "E5ay", "E5ba"))


def stage_fastrpc(stage, base):
    modules = stage / "modules"
    additions = ("qcom_ipcc.ko", "smp2p.ko", "msm_qmp.ko")
    for name in additions[:2]:
        shutil.copyfile(AZ / "modules" / name, modules / name)
    shutil.copyfile(R / "review-e5b-qmp-unblock-20261203" / "modules" / additions[2],
                    modules / additions[2])
    replacements = ("frpc-adsprpc.ko", "qcom_q6v5_pas.ko")
    installed = base.copy()
    for name in additions + replacements:
        installed[path_key(name)] = (modules / name).read_bytes()
    names = {Path(p.decode()).stem.replace("-", "_"): Path(p.decode()).name
             for p in installed if p.startswith(MODDIR.encode()) and p.endswith(b".ko")}
    load = base[path_key("modules.load")].decode().splitlines()
    at = load.index("mdt_loader.ko") + 1
    load[at:at] = additions[:2]
    load.insert(load.index("qcom_aoss.ko") + 1, additions[2])
    deps = dict(line.split(":", 1) for line in
                base[path_key("modules.dep")].decode().splitlines() if line)
    aliases = base[path_key("modules.alias")].decode().splitlines()
    for name in additions + replacements:
        info = GATE["modinfo"](installed[path_key(name)])
        needed = info.get("depends", [""])[0].split(",")
        deps[name] = "".join(" " + names[dep.replace("-", "_")] for dep in needed if dep)
        if name in additions:
            aliases.extend(f"alias {alias} {info['name'][0]}" for alias in info.get("alias", []))
    (modules / "modules.load").write_text("\n".join(load) + "\n")
    (modules / "modules.dep").write_text("".join(f"{key}:{value}\n" for key, value in deps.items()))
    (modules / "modules.alias").write_text("\n".join(aliases) + "\n")
    return {
        "replace": {MODDIR + name: str(modules / name)
                    for name in replacements + ("modules.load", "modules.dep", "modules.alias")},
        "add": {MODDIR + name: str(modules / name) for name in additions},
        "add_template": MODDIR + "smem.ko",
    }


def run_to_file(cmd, output):
    with output.open("wb") as log:
        subprocess.run(cmd, stdout=log, stderr=subprocess.STDOUT, check=True)


def stage_runner(work, tag, mode, image):
    runner = work / f"run-{tag}-8t.sh"
    source = (R / "run-pid1-diag-8t.sh").read_text()
    config = f"BASE=/data/local/tmp/fx3-{tag}\nNAME={image.name}\nMODE={mode}"
    text, count = re.subn(r'^case "\$\{1:-\}" in\n.*?^esac$', config, source,
                          flags=re.M | re.S)
    if count != 1:
        raise ValueError("runner profile block changed")
    runner.write_text(text)
    runner.chmod(0o755)
    subprocess.run(["sh", "-n", runner], check=True)
    return runner


def build(mode):
    fast = mode == "fastrpc"
    stage, tag = (A, "e5ba") if fast else (B, "e5bb")
    image = stage / (f"{tag.upper()}-{mode}.img")
    work = stage / "work"
    dtb = (stage / "dtb" if fast else work) / f"{tag}.dtb"
    work.mkdir(parents=True, exist_ok=True)
    dtb.parent.mkdir(parents=True, exist_ok=True)
    (stage / "logs").mkdir(exist_ok=True)
    if fast:
        (stage / "modules").mkdir(exist_ok=True)
    e5ay = checked(AY / "E5ay-fastrpc-bright.img", AY_SHA)
    base_image = e5ay if fast else checked(AX / "E5ax-qcom-heap.img", AX_SHA)
    base = unpack(base_image)
    kernel = K / "arch/arm64/boot/Image"
    if checked(kernel, IMAGE_SHA) != base["kernel"]:
        raise ValueError("baseline kernel is not the frozen E5aw Image")
    (work / "base.cpio.gz").write_bytes(base["ramdisk"])
    (work / "base.dtb").write_bytes(base["dtb"])
    members = blob_map(base["ramdisk"])
    if fast:
        dt_diff = edit_dtb(work / "base.dtb", work, dtb, stage / "logs/dtc.log")
        (stage / "dtb" / "delta.diff").write_text(dt_diff)
        spec = stage_fastrpc(stage, members)
    else:
        dtb.write_bytes(base["dtb"])
        ay_members = blob_map(unpack(e5ay)["ramdisk"])
        if members[b"init.stock"] != ay_members[b"init.stock"]:
            raise ValueError("stock init differs between baselines")
        (work / "init-wrapper").write_bytes(ay_members[b"init"])
        spec = {"replace": {"init": str(work / "init-wrapper")}, "add": {},
                "add_template": "fx3-early-adb"}

    helper = work / "fx3-drm-test"
    subprocess.run([NDK / "aarch64-linux-android35-clang", "-static", "-O2", "-Wall",
                    "-Wextra", "-Werror", "-I", R, stage / f"src/fx3-{tag}-root-helper.c",
                    "-o", helper], check=True)
    spec["replace" if fast else "add"]["fx3-drm-test"] = str(helper)
    spec_path = work / "spec.json"
    spec_path.write_text(json.dumps(spec, indent=2) + "\n")
    ramdisk = work / f"{tag}.cpio.gz"
    if ramdisk.exists():
        ramdisk.unlink()
    run_to_file(["python3", TOOLS / "edit-initramfs.py", work / "base.cpio.gz",
                 ramdisk, spec_path], stage / "logs/ramdisk.log")
    args0, args1 = cmdline_fields(base_image)
    if args1 or b"log_buf_len=" in args0 or b"firmware_class.path=" in args0:
        raise ValueError("unexpected command line in frozen base")
    added = b"log_buf_len=16M"
    if fast:
        added = b"firmware_class.path=/vendor/firmware_mnt/image " + added
    cmd = args0.ljust(512, b" ") + added
    run_to_file(["python3", R / "exp-boot1/pack_boot.py", image, kernel, ramdisk, dtb,
                 cmd.decode("ascii")], stage / "logs/pack.log")
    packed = image.read_bytes()
    out = unpack(packed)
    expected = {"kernel": base["kernel"], "ramdisk": ramdisk.read_bytes(), "dtb": dtb.read_bytes()}
    if out != expected or cmdline_fields(packed) != [args0.ljust(512, b" "), added]:
        raise ValueError("boot payload or command line failed readback")
    masked_header = bytearray(packed[:4096])
    for off, size in ((16, 4), (1648, 4), (64, 512), (608, 1024)):
        masked_header[off:off + size] = base_image[off:off + size]
    if masked_header != base_image[:4096] or len(packed) >= 96 * 1024**2:
        raise ValueError("unexpected header delta or image size")
    live_members = blob_map(out["ramdisk"])
    if set(live_members) - set(members) != {k.encode() for k in spec["add"]}:
        raise ValueError("unexpected added CPIO records")
    for name, before in members.items():
        actual = live_members[name]
        key = name.decode()
        want = Path(spec["replace"][key]).read_bytes() if key in spec["replace"] else before
        if actual != want:
            raise ValueError(f"unexpected CPIO content for {key}")
    if fast:
        for name in ("qcom_q6v5_pas.ko", "frpc-adsprpc.ko"):
            before = set(GATE["versions"](members[path_key(name)]))
            after = set(GATE["versions"](live_members[path_key(name)]))
            if before != after:
                raise ValueError(f"{name} __versions changed: -{before-after} +{after-before}")
    run_to_file(["python3", TOOLS / "offline-gate.py", K / "vmlinux",
                 K / "modules.builtin", image], stage / "offline-gate.txt")
    readback = [f"image {digest(packed)} {len(packed)} bytes",
                f"frozen_base {digest(base_image)}",
                *(f"{n} {digest(blob)} {len(blob)} bytes" for n, blob in out.items()),
                f"cmdline[512] {args0.decode()}",
                f"extra_cmdline[1024] {added.decode()}",
                "PASS boot-v2 header, payload bytes, both cmdline fields, CPIO diff and ABI"]
    (stage / "payload-readback.txt").write_text("\n".join(readback) + "\n")
    entries = [image, dtb, ramdisk, helper, stage_runner(work, tag, mode, image)]
    if fast:
        entries.extend(stage / "modules" / name for name in
                       ("qcom_ipcc.ko", "smp2p.ko", "msm_qmp.ko", "qcom_q6v5_pas.ko", "frpc-adsprpc.ko"))
    (stage / "SHA256SUMS").write_text("".join(
        f"{digest(path.read_bytes())}  {path.relative_to(stage)}\n" for path in entries))
    (stage / "ALLOW_RUN").write_text(
        f"One temporary {tag.upper()} {mode} boot on USB serial 7f95dee9 (PEDM00/OP4E5D).\n"
        f"{digest(packed)}  {image.name}\n"
        "Operator must verify the active STOP_ALL_TESTS disposition before staging.\n"
    )
    print("\n".join(readback))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("fastrpc", "brightness"))
    build(parser.parse_args().mode)
