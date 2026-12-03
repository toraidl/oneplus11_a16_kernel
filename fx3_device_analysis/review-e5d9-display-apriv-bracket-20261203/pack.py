#!/usr/bin/env python3
"""Pack E5D9: APRIV restore + protected-mode bracket + telemetry on the verified E5D8 base.

ONE payload vs E5D8, everything else byte-identical to E5D8:
- Kernel Image: byte-identical to E5D8 (carried verbatim).
- DTB: byte-identical to E5D8 (UBWC qcom,sde-ubwc-version <0x40000000>
  carried verbatim, no re-patch).
- msm_kgsl.ko: rebuilt with ADRENO_APRIV restored in
  adreno_gpu_core_a650v2 .features (0x21ca -> 0x29ca, PREEMPTION stays
  clear), the 0x50e counter-clear write bracketed by
  cp_protected_mode(0/1) scoped to chip 0x06050002 APRIV-enabled, plus
  bounded first-boot telemetry (stage-8 APRIV/RPTR log, AFIRST
  gfx3d_user fault log). Patches 0009+0010+0011 on top of the carried
  0006+0007+0008 stack. perfcounter stays default 0 (REAL config).

Other 70 modules, helper, fstab, boot command line and bootconfig
footer: byte-identical to E5D8.
"""

import argparse
import gzip
import json
import runpy
import struct
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
R = HERE.parent
E5D8_DIR = R / "review-e5d8-display-no-preempt-20261203"
WORK = HERE / "work"
IMAGE = HERE / "E5D9-kona-display-apriv-bracket.img"
IMAGE_NAME = "E5D9-kona-display-apriv-bracket.img"
BASE_NAME = "E5D8-kona-display-no-preempt.img"
CONFIG = HERE / "gpu-firmware.bootconfig"

E5BT_CHECK = runpy.run_path(str(R / "review-e5bt-kgsl-securefix-20261203/scripts/verify-e5bt.py"))
BUILD = E5BT_CHECK["BUILD"]
TOOLS = E5BT_CHECK["TOOLS"]
MOD = E5BT_CHECK["MOD"]
KGSL = E5BT_CHECK["KGSL"]
PAGE = 4096

NODE_PATH = "/soc/qcom,mdss_mdp@ae00000"
PROP_NAME = "qcom,sde-ubwc-version"
CARRIED_VALUE = struct.pack(">I", 0x40000000)

FDT_BEGIN_NODE = 1
FDT_END_NODE = 2
FDT_PROP = 3
FDT_NOP = 4
FDT_END = 9


def base_sha():
    """Re-read the E5D8 base SHA from its SHA256SUMS file (never trust memory)."""
    for line in (E5D8_DIR / "SHA256SUMS").read_text().splitlines():
        sha, name = line.split(None, 1)
        if name.strip() == BASE_NAME:
            return sha
    raise ValueError(f"{BASE_NAME} not listed in E5D8 SHA256SUMS")


def fdt_props(dtb):
    """Return (header_tuple, list of (node_path, value_offset, length, name, value))."""
    magic, totalsize, off_struct, off_strings, off_rsv, version, lastcomp = struct.unpack_from(
        ">7I", dtb, 0
    )
    if magic != 0xD00DFEED:
        raise ValueError("bad FDT magic")
    pos = off_struct
    stack = []
    props = []
    while True:
        tok = struct.unpack_from(">I", dtb, pos)[0]
        pos += 4
        if tok == FDT_BEGIN_NODE:
            end = dtb.index(b"\0", pos)
            stack.append(dtb[pos:end].decode())
            pos = (end + 1 + 3) & ~3
        elif tok == FDT_END_NODE:
            stack.pop()
        elif tok == FDT_NOP:
            pass
        elif tok == FDT_PROP:
            plen, noff = struct.unpack_from(">2I", dtb, pos)
            pos += 8
            voff = pos
            val = bytes(dtb[pos:pos + plen])
            send = dtb.index(b"\0", off_strings + noff)
            pname = dtb[off_strings + noff:send].decode()
            props.append(("/".join(stack), voff, plen, pname, val))
            pos = (pos + plen + 3) & ~3
        elif tok == FDT_END:
            break
        else:
            raise ValueError(f"unknown FDT token {tok:#x}")
    header = (magic, totalsize, off_struct, off_strings, off_rsv, version, lastcomp)
    return header, props


def packed_image(header, payload):
    def pad(data):
        return data + bytes(-len(data) % PAGE)

    return bytes(header) + b"".join(pad(payload[name]) for name in ("kernel", "ramdisk", "dtb"))


def dtb_carry_text(base_dtb):
    _, props = fdt_props(base_dtb)
    hits = [p for p in props if p[3] == PROP_NAME]
    if len(hits) != 1:
        raise ValueError(f"expected exactly one {PROP_NAME}, found {len(hits)}")
    node, voff, plen, _, val = hits[0]
    if node != NODE_PATH:
        raise ValueError(f"property lives at unexpected node {node}")
    if plen != 4 or val != CARRIED_VALUE:
        raise ValueError(f"E5D8 DT value is not <0x40000000>: {val.hex()} len={plen}")
    lines = [
        f"node: {NODE_PATH}",
        f"property: {PROP_NAME}",
        "carried: <0x40000000> bytes 40 00 00 00 (big-endian u32 0x40000000), identical to E5D8",
        f"DTB struct value offset: {voff} (0x{voff:x}), length 4, copied verbatim (no re-patch)",
        f"E5D8 DTB SHA-256 {BUILD['digest'](base_dtb)} {len(base_dtb)} bytes",
        f"E5D9 DTB SHA-256 {BUILD['digest'](base_dtb)} {len(base_dtb)} bytes (byte-identical)",
        "",
        "raw byte delta vs E5D8: 0 differing bytes; lengths equal: True",
    ]
    return "\n".join(lines) + "\n"


def substitute_tokens(digest, size):
    for name in ("REPORT.md", "RUN-ONE-SHOT.md"):
        path = HERE / name
        text = path.read_text()
        if "@E5D9_SHA@" not in text or "@E5D9_SIZE@" not in text:
            raise ValueError(f"{name}: report tokens missing before substitution")
        path.write_text(text.replace("@E5D9_SHA@", digest).replace("@E5D9_SIZE@", str(size)))


def write_sums():
    artifacts = [
        IMAGE, HERE / "ALLOW_RUN", HERE / "offline-gate.txt",
        HERE / "payload-readback.txt", HERE / "REPORT.md", HERE / "RUN-ONE-SHOT.md",
        HERE / "build.sh", HERE / "build-modules.sh", HERE / "pack.py",
        HERE / "verify.py", HERE / "verify.sh",
        HERE / "dtb-diff.txt", HERE / "gpu-firmware.bootconfig",
        HERE / "patches/0006-kgsl-e5d0-stop0.patch",
        HERE / "patches/0007-kgsl-e5d6-apriv-removal.patch",
        HERE / "patches/0008-kgsl-e5d8-preempt-removal.patch",
        HERE / "patches/0009-kgsl-e5d9-apriv-restore.patch",
        HERE / "patches/0010-kgsl-e5d9-protected-bracket.patch",
        HERE / "patches/0011-kgsl-e5d9-telemetry.patch",
    ]
    missing = [str(p) for p in artifacts if not p.exists()]
    if missing:
        raise ValueError("missing artifacts for manifest: " + ",".join(missing))
    (HERE / "SHA256SUMS").write_text("".join(
        f"{BUILD['digest'](p.read_bytes())}  {p.relative_to(HERE)}\n" for p in artifacts
    ))


def build():
    sha = base_sha()
    baseline = BUILD["checked"](E5D8_DIR / BASE_NAME, sha)
    before = BUILD["unpack"](baseline)

    # Payload 1: kernel Image + DTB carried verbatim from E5D8 (prove UBWC value, then copy).
    (HERE / "dtb-diff.txt").write_text(dtb_carry_text(before["dtb"]))
    new_kernel = bytes(before["kernel"])
    new_dtb = bytes(before["dtb"])

    # Payload 2: rebuilt msm_kgsl.ko swapped into the ramdisk.
    new_kgsl = (WORK / "msm_kgsl.ko").read_bytes()
    if not new_kgsl:
        raise ValueError("work/msm_kgsl.ko missing — run build-modules.sh first")
    magic = b"#BOOTCONFIG\n"
    ramdisk = before["ramdisk"]
    if not ramdisk.endswith(magic):
        raise ValueError("E5D8 ramdisk missing bootconfig footer")
    footer = len(ramdisk) - len(magic) - 8
    size, checksum = struct.unpack_from("<II", ramdisk, footer)
    if not (0 < size <= footer):
        raise ValueError("invalid bootconfig extent")
    config = ramdisk[footer - size:footer]
    if sum(config) != checksum:
        raise ValueError("bootconfig checksum mismatch")
    old_archive = ramdisk[:footer - size]
    source_archive = WORK / "e5d9-base.cpio.gz"
    output_archive = WORK / "e5d9-kgsl.cpio.gz"
    output_archive.unlink(missing_ok=True)
    source_archive.write_bytes(old_archive)
    spec = WORK / "replace-kgsl.json"
    spec.write_text(json.dumps({
        "replace": {KGSL.decode(): str(WORK / "msm_kgsl.ko")},
        "add_template": "fx3-early-adb",
    }, indent=2) + "\n")
    subprocess.run([
        "python3", TOOLS / "edit-initramfs.py", source_archive, output_archive, spec
    ], check=True)
    compressed = output_archive.read_bytes()
    compressed += bytes(-len(compressed) % 4)
    output_archive.write_bytes(compressed)

    new_ramdisk = WORK / "e5d9-initrd.gz"
    new_ramdisk.write_bytes(output_archive.read_bytes())
    subprocess.run([WORK / "bootconfig", "-a", CONFIG, new_ramdisk], check=True)

    header = bytearray(baseline[:PAGE])
    new_payload = {"kernel": new_kernel, "ramdisk": new_ramdisk.read_bytes(), "dtb": new_dtb}
    struct.pack_into("<I", header, 16, len(new_payload["ramdisk"]))
    staged = HERE / "work" / IMAGE_NAME
    staged.write_bytes(packed_image(header, new_payload))

    from verify import verify as verify_image
    proof, gate = verify_image(staged)
    (HERE / "payload-readback.txt").write_text(proof)
    (HERE / "offline-gate.txt").write_text(gate)
    (HERE / "ALLOW_RUN").write_text(
        "E5D9 offline-gated temporary Find X3 candidate for PEDM00/OP4E5D, USB serial 7f95dee9.\n"
        f"{BUILD['digest'](staged.read_bytes())}  {IMAGE_NAME}\n"
        "One temporary boot after the operator reviews the package and resolves any active STOP_ALL_TESTS gate.\n"
        "No partition writes. ONE payload vs E5D8: kernel Image + DTB byte-identical (UBWC 0x40000000 carried) "
        "AND msm_kgsl.ko with ADRENO_APRIV restored in adreno_gpu_core_a650v2 .features (0x21ca -> 0x29ca, "
        "PREEMPTION stays clear), 0x50e counter-clear bracketed by cp_protected_mode(0/1) on 0x06050002 "
        "APRIV-enabled, bounded stage-8 + AFIRST telemetry; perfcounter stays default 0 (REAL config). "
        "Other 70 modules unchanged.\n"
    )
    digest = BUILD["digest"](staged.read_bytes())
    substitute_tokens(digest, len(staged.read_bytes()))
    staged.replace(IMAGE)
    write_sums()
    print(proof, end="")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify", action="store_true", help="recheck the published image")
    args = parser.parse_args()
    if args.verify:
        from verify import verify as verify_image
        print(verify_image(IMAGE)[0], end="")
    else:
        build()


if __name__ == "__main__":
    main()
