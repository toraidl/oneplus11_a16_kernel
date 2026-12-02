#!/usr/bin/env python3
"""Build a Kona APR/Q6 diagnostic image from the verified E5BF candidate."""

import difflib
import json
import os
from pathlib import Path
import runpy
import struct
import subprocess

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
BASE = ROOT / "review-e5bf-fastrpc-start-20261203"
BASE_SHA = "7bb4305180053da7e2444dc64d9717a0901eb8cee667032d7160ca690fdb0886"
RUNNER_SHA = "790648431352c45d318be89c925c1c9c7c3714f7a0aabc2072cfbde4c799cb96"
DTC_HOST = ROOT.parent / "oneplus11_a16/kernel_platform/out/kona-thinlto/external/dtc"
DTBO = ROOT / "iommu-cma-provider-stage-a-20261129/source/dt/stock-dtbo-entry-0"
DTBO_SHA = "568bfdda1182c544dff3c6b3d5f1aeed0c75210b4c59b5435527c967792c1cf6"
FDT = runpy.run_path(str(ROOT / "review-r47msg-display-stagec1-20261202/tools/fdt.py"))
BUILD = runpy.run_path(str(ROOT / "build-pid1-diag.py"))
GATE = BUILD["GATE"]
MODDIR = BUILD["MODDIR"]
K = BUILD["K"]
TOOLS = BUILD["TOOLS"]

APR = "/soc/qcom,glink/adsp/qcom,apr_tal_rpmsg"
CARD = "/soc/qcom,msm-audio-apr/qcom,q6core-audio/sound"
SERVICES = ((3, "q6core"), (4, "q6afe"), (7, "q6asm"), (8, "q6adm"))
ADD = ("qcom_apr.ko", "q6core.ko", "q6dsp-common.ko", "q6afe.ko", "q6adm.ko", "q6asm.ko")
META = ("modules.load", "modules.dep", "modules.alias")


def u32(value):
    return struct.pack(">I", value)


def fdt_tools(work):
    libdir = work / "fdt-host"
    libdir.mkdir(exist_ok=True)
    lib = libdir / "libfdt.so.1"
    lib.unlink(missing_ok=True)
    lib.symlink_to(DTC_HOST / "libfdt/libfdt-1.6.0.so")
    env = dict(os.environ, LD_LIBRARY_PATH=str(libdir))

    def run(tool, *args):
        subprocess.run([DTC_HOST / tool, *args], env=env, check=True)

    return run


def stage_dtb(work, original):
    edit = fdt_tools(work)
    old = work / "base.dtb"
    new = work / "e5bh.dtb"
    old.write_bytes(original)
    new.write_bytes(original)
    for typ, name, value in (("s", "compatible", "qcom,apr-v2"),
                             ("x", "qcom,apr-domain", "4"),
                             ("x", "#address-cells", "1"),
                             ("x", "#size-cells", "0")):
        edit("fdtput", "-t", typ, new, APR, name, value)
    for svc_id, name in SERVICES:
        node = f"{APR}/apr-service@{svc_id:x}"
        edit("fdtput", "-c", new, node)
        edit("fdtput", "-t", "s", new, node, "compatible", f"qcom,{name}")
        edit("fdtput", "-t", "x", new, node, "reg", f"{svc_id:x}")

    def check_delta(before, after):
        assert before[APR]["qcom,glink-channels"] == b"apr_audio_svc\0"
        assert before[APR]["qcom,intents"] == u32(0x200) + u32(0x14)
        expected = {path: dict(props) for path, props in before.items()}
        expected[APR].update({"compatible": b"qcom,apr-v2\0", "qcom,apr-domain": u32(4),
                              "#address-cells": u32(1), "#size-cells": u32(0)})
        for svc, name in SERVICES:
            path = f"{APR}/apr-service@{svc:x}"
            assert path not in before
            expected[path] = {"compatible": f"qcom,{name}\0".encode(), "reg": u32(svc)}
        if expected != after:
            raise ValueError("unexpected DTB property or node delta")

    check_delta(*[FDT["load"](path)[0] for path in (old, new)])
    BUILD["checked"](DTBO, DTBO_SHA)
    effective = []
    for path in (old, new):
        merged = work / (path.stem + "-effective.dtb")
        edit("fdtoverlay", "-i", path, "-o", merged, DTBO)
        effective.append(FDT["load"](merged)[0])
    check_delta(*effective)
    assert effective[1][CARD]["qcom,model"] == b"kona-mtp-snd-card\0"
    assert b"msm-lsm-client\0" in effective[1][CARD]["asoc-platform-names"]
    assert b"bolero_codec\0" in effective[1][CARD]["asoc-codec-names"]
    normalized = [BUILD["dtc"]("-s", "-q", "-I", "dtb", "-O", "dts", path,
                               capture_output=True).stdout.decode().splitlines(True)
                  for path in (old, new)]
    (HERE / "dtb-delta.diff").write_text("".join(
        difflib.unified_diff(*normalized, fromfile="E5BF", tofile="E5BH")))
    return new


def stage_modules(work, members):
    modules = HERE / "modules"
    info = {name: GATE["modinfo"]((modules / name).read_bytes()) for name in ADD}
    key = BUILD["path_key"]
    available = {GATE["modinfo"](data)["name"][0].replace("-", "_"): Path(path.decode()).name
                 for path, data in members.items() if path.startswith(MODDIR.encode())
                 and path.endswith(b".ko")}
    for name, fields in info.items():
        modname = fields["name"][0].replace("-", "_")
        if key(name) in members or modname in available:
            raise ValueError(f"already present: {name}")
        available[modname] = name

    load = members[key("modules.load")].decode().splitlines()
    at = load.index("frpc-adsprpc.ko") + 1
    load[at:at] = ADD
    dep = members[key("modules.dep")].decode()
    alias = members[key("modules.alias")].decode()
    for name, fields in info.items():
        dependencies = [available[d.replace("-", "_")]
                        for d in fields.get("depends", [""])[0].split(",") if d]
        if any(load.index(d) >= load.index(name) for d in dependencies):
            raise ValueError(f"provider order violation: {name}")
        dep += f"{name}:" + "".join(f" {d}" for d in dependencies) + "\n"
        alias += "".join(f"alias {a} {fields['name'][0]}\n" for a in fields.get("alias", []))
    for name, data in zip(META, ("\n".join(load) + "\n", dep, alias)):
        (work / name).write_text(data)
    return {"add": {MODDIR + name: str(modules / name) for name in ADD},
            "replace": {MODDIR + name: str(work / name) for name in META},
            "add_template": MODDIR + "smem.ko"}


def stage_runner(work, image):
    source = BUILD["checked"](BASE / "work/run-e5bf-8t.sh", RUNNER_SHA).decode()
    for old, new in (("/data/local/tmp/fx3-e5bf", "/data/local/tmp/fx3-e5bh"),
                     ("E5BF-fastrpc-start.img", image.name),
                     ("CAP_END=$(( T0 + 62 ))", "CAP_END=$(( T0 + 120 ))")):
        if source.count(old) != 1:
            raise ValueError(f"runner template mismatch: {old}")
        source = source.replace(old, new)
    start = source.index("\nsnapshot() {")
    stop = source.index("\n# Recovery timing", start)
    source = source[:start] + "\n" + (HERE / "audio-capture-8t.sh").read_text() + source[stop:]
    runner = work / "run-e5bh-8t.sh"
    runner.write_text(source)
    runner.chmod(0o755)
    subprocess.run(["sh", "-n", runner], check=True)
    return runner


def main():
    work = HERE / "work"
    work.mkdir(exist_ok=True)
    (HERE / "logs").mkdir(exist_ok=True)
    baseline = BUILD["checked"](BASE / "E5BF-fastrpc-start.img", BASE_SHA)
    before = BUILD["unpack"](baseline)
    kernel = K / "arch/arm64/boot/Image"
    assert BUILD["checked"](kernel, BUILD["IMAGE_SHA"]) == before["kernel"]
    cpio = work / "base.cpio.gz"
    cpio.write_bytes(before["ramdisk"])
    members = BUILD["blob_map"](before["ramdisk"])
    spec = stage_modules(work, members)
    spec_path = work / "spec.json"
    spec_path.write_text(json.dumps(spec, indent=2) + "\n")
    ramdisk = work / "e5bh.cpio.gz"
    ramdisk.unlink(missing_ok=True)
    BUILD["run_to_file"](["python3", TOOLS / "edit-initramfs.py", cpio, ramdisk, spec_path],
                         HERE / "logs/ramdisk.log")

    dtb = stage_dtb(work, before["dtb"])
    cmdline = BUILD["cmdline_fields"](baseline)
    image = HERE / "E5BH-kona-audio-apr.img"
    BUILD["run_to_file"](["python3", ROOT / "exp-boot1/pack_boot.py", image, kernel, ramdisk,
                          dtb, b"".join(cmdline).decode("ascii")], HERE / "logs/pack.log")
    packed = image.read_bytes()
    readback = BUILD["unpack"](packed)
    header = bytearray(packed[:4096])
    for offset in (16, 1648):
        header[offset:offset + 4] = baseline[offset:offset + 4]
    if (readback != {"kernel": before["kernel"], "ramdisk": ramdisk.read_bytes(), "dtb": dtb.read_bytes()}
            or header != baseline[:4096] or BUILD["cmdline_fields"](packed) != cmdline
            or len(packed) >= 96 * 1024**2):
        raise ValueError("payload or boot v2 header check failed")
    expected = members.copy()
    for path, file in (spec["add"] | spec["replace"]).items():
        expected[path.encode()] = Path(file).read_bytes()
    if BUILD["blob_map"](readback["ramdisk"]) != expected:
        raise ValueError("unexpected ramdisk delta")

    BUILD["run_to_file"](["python3", TOOLS / "offline-gate.py", K / "vmlinux",
                          K / "modules.builtin", image], HERE / "offline-gate.txt")
    runner = stage_runner(work, image)
    sha = BUILD["digest"]
    image_sha = sha(packed)
    proofs = [f"image {image_sha} {len(packed)} bytes", f"E5BF base {BASE_SHA}",
              *(f"{name} {sha(blob)} {len(blob)} bytes" for name, blob in readback.items()),
              f"cmdline[512] {cmdline[0].decode().rstrip()}",
              f"extra_cmdline[1024] {cmdline[1].decode()}",
              f"CPIO additions: {' '.join(ADD)}", f"CPIO replacements: {' '.join(META)}",
              f"DT delta applies only to {APR} and children (raw and stock DTBO #0 merged).",
              "PASS exact E5BF kernel, ADSP helper, PAS and remaining ramdisk members"]
    (HERE / "payload-readback.txt").write_text("\n".join(proofs) + "\n")
    artifacts = (image, dtb, ramdisk, runner, *(HERE / "modules" / name for name in ADD))
    (HERE / "SHA256SUMS").write_text("".join(
        f"{sha(path.read_bytes())}  {path.relative_to(HERE)}\n" for path in artifacts))
    (HERE / "ALLOW_RUN").write_text(
        "One temporary E5BH audio APR diagnostic boot on USB serial 7f95dee9 (PEDM00/OP4E5D).\n"
        f"{image_sha}  {image.name}\n"
        "Operator reviews the existing STOP_ALL_TESTS disposition before staging.\n")
    print("\n".join(proofs))


if __name__ == "__main__":
    main()
