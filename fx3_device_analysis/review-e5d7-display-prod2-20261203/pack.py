#!/usr/bin/env python3
"""Pack E5D7: production-fix candidate on the verified E5D0 base.

TWO payload regions, three source-level changes, everything else
byte-identical to E5D0:
(1) DTB: same single-cell edit as E5D5/E5D6 — /soc/qcom,mdss_mdp@ae00000
    qcom,sde-ubwc-version <0x400> -> <0x40000000>, same-length 4-byte
    cell patched in place at the FDT struct value offset (re-derived,
    blobs never copied).
(2) msm_kgsl.ko: rebuilt with ADRENO_APRIV removed from
    adreno_gpu_core_a650v2 .features ONLY (patches/0007, inherited from
    E5D6) PLUS the KMD preemption postamble wrapped in
    CP_SET_PROTECTED_MODE(0/1) in a6xx_preemption_init (patches/0008,
    E5D7 NEW: CP_REG_RMW 0x50e + CP_WAIT_REG_MEM 0x50f postamble in
    device scratch, 11 -> 15 dwords). perfcounter stays default 0
    (REAL config — the run must pass without the workaround).

Kernel Image, other 70 modules, helper, boot command line and
bootconfig footer: byte-identical to E5D0.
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
E5D0_DIR = R / "review-e5d0-kgsl-full-20261203"
WORK = HERE / "work"
IMAGE = HERE / "E5D7-kona-display-prod2.img"
IMAGE_NAME = "E5D7-kona-display-prod2.img"
BASE_NAME = "E5D0-kona-kgsl-full.img"
CONFIG = HERE / "gpu-firmware.bootconfig"

E5BT_CHECK = runpy.run_path(str(R / "review-e5bt-kgsl-securefix-20261203/scripts/verify-e5bt.py"))
BUILD = E5BT_CHECK["BUILD"]
TOOLS = E5BT_CHECK["TOOLS"]
MOD = E5BT_CHECK["MOD"]
KGSL = E5BT_CHECK["KGSL"]
PAGE = 4096

NODE_PATH = "/soc/qcom,mdss_mdp@ae00000"
PROP_NAME = "qcom,sde-ubwc-version"
OLD_VALUE = struct.pack(">I", 0x400)
NEW_VALUE = struct.pack(">I", 0x40000000)

FDT_BEGIN_NODE = 1
FDT_END_NODE = 2
FDT_PROP = 3
FDT_NOP = 4
FDT_END = 9


def base_sha():
    """Re-read the E5D0 base SHA from its SHA256SUMS file (never trust memory)."""
    for line in (E5D0_DIR / "SHA256SUMS").read_text().splitlines():
        sha, name = line.split(None, 1)
        if name.strip() == BASE_NAME:
            return sha
    raise ValueError(f"{BASE_NAME} not listed in E5D0 SHA256SUMS")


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


def patch_dtb(old_dtb):
    """Apply the single-property edit; return (new_dtb, value_offset)."""
    _, props = fdt_props(old_dtb)
    hits = [p for p in props if p[3] == PROP_NAME]
    if len(hits) != 1:
        raise ValueError(f"expected exactly one {PROP_NAME}, found {len(hits)}")
    node, voff, plen, _, val = hits[0]
    if node != NODE_PATH:
        raise ValueError(f"property lives at unexpected node {node}")
    if plen != 4 or val != OLD_VALUE:
        raise ValueError(f"unexpected old value {val.hex()} len={plen}")
    new_dtb = old_dtb[:voff] + NEW_VALUE + old_dtb[voff + 4:]
    if len(new_dtb) != len(old_dtb):
        raise ValueError("DTB length changed")
    _, new_props = fdt_props(new_dtb)
    new_hits = [p for p in new_props if p[3] == PROP_NAME]
    if len(new_hits) != 1 or new_hits[0][4] != NEW_VALUE or new_hits[0][1] != voff:
        raise ValueError("patched property failed re-parse")
    old_map = {(p[0], p[3]): p[4] for p in props}
    new_map = {(p[0], p[3]): p[4] for p in new_props}
    if set(old_map) != set(new_map):
        raise ValueError("DT property set changed")
    changed = [k for k in old_map if old_map[k] != new_map[k]]
    if changed != [(NODE_PATH, PROP_NAME)]:
        raise ValueError(f"more than one DT property changed: {changed}")
    return new_dtb, voff


def packed_image(header, payload):
    def pad(data):
        return data + bytes(-len(data) % PAGE)

    return bytes(header) + b"".join(pad(payload[name]) for name in ("kernel", "ramdisk", "dtb"))


def dtb_diff_text(old_dtb, new_dtb, voff):
    lines = [
        f"node: {NODE_PATH}",
        f"property: {PROP_NAME}",
        f"old: <0x400> bytes {OLD_VALUE.hex(' ')} (big-endian u32 0x00000400)",
        f"new: <0x40000000> bytes {NEW_VALUE.hex(' ')} (big-endian u32 0x40000000)",
        f"DTB struct value offset: {voff} (0x{voff:x}), length 4, same-length in-place edit",
        f"old DTB SHA-256 {BUILD['digest'](old_dtb)} {len(old_dtb)} bytes",
        f"new DTB SHA-256 {BUILD['digest'](new_dtb)} {len(new_dtb)} bytes",
        "",
        "decompile excerpt (FDT struct parse, before -> after):",
        f"  {NODE_PATH} {{",
        f"-     {PROP_NAME} = <0x400>;",
        f"+     {PROP_NAME} = <0x40000000>;",
        f"  }};",
        "",
        "full-property comparison: identical node/property set on both sides;",
        "exactly one (node, property) value differs: "
        f"({NODE_PATH}, {PROP_NAME}).",
    ]
    n = min(len(old_dtb), len(new_dtb))
    diffs = [i for i in range(n) if old_dtb[i] != new_dtb[i]]
    lines.append(
        f"raw byte delta: {len(diffs)} differing bytes at DTB offsets "
        + ", ".join(f"{i} (0x{i:x}): {old_dtb[i]:02x}->{new_dtb[i]:02x}" for i in diffs)
        + f"; lengths equal: {len(old_dtb) == len(new_dtb)}"
    )
    return "\n".join(lines) + "\n"


def substitute_tokens(digest, size):
    for name in ("REPORT.md", "RUN-ONE-SHOT.md"):
        path = HERE / name
        text = path.read_text()
        if "@E5D7_SHA@" not in text or "@E5D7_SIZE@" not in text:
            raise ValueError(f"{name}: report tokens missing before substitution")
        path.write_text(text.replace("@E5D7_SHA@", digest).replace("@E5D7_SIZE@", str(size)))


def write_sums():
    artifacts = [
        IMAGE, HERE / "ALLOW_RUN", HERE / "offline-gate.txt",
        HERE / "payload-readback.txt", HERE / "REPORT.md", HERE / "RUN-ONE-SHOT.md",
        HERE / "build.sh", HERE / "build-modules.sh", HERE / "pack.py",
        HERE / "verify.py", HERE / "verify.sh",
        HERE / "dtb-diff.txt", HERE / "gpu-firmware.bootconfig",
        HERE / "patches/0006-kgsl-e5d0-stop0.patch",
        HERE / "patches/0007-kgsl-e5d6-apriv-removal.patch",
        HERE / "patches/0008-kgsl-e5d7-postamble-protect.patch",
    ]
    missing = [str(p) for p in artifacts if not p.exists()]
    if missing:
        raise ValueError("missing artifacts for manifest: " + ",".join(missing))
    (HERE / "SHA256SUMS").write_text("".join(
        f"{BUILD['digest'](p.read_bytes())}  {p.relative_to(HERE)}\n" for p in artifacts
    ))


def build():
    sha = base_sha()
    baseline = BUILD["checked"](E5D0_DIR / BASE_NAME, sha)
    before = BUILD["unpack"](baseline)

    # Payload 1: DTB single-cell edit (re-derived in place).
    new_dtb, voff = patch_dtb(before["dtb"])
    (HERE / "dtb-diff.txt").write_text(dtb_diff_text(before["dtb"], new_dtb, voff))

    # Payload 2: rebuilt msm_kgsl.ko swapped into the ramdisk.
    new_kgsl = (WORK / "msm_kgsl.ko").read_bytes()
    if not new_kgsl:
        raise ValueError("work/msm_kgsl.ko missing — run build-modules.sh first")
    magic = b"#BOOTCONFIG\n"
    ramdisk = before["ramdisk"]
    if not ramdisk.endswith(magic):
        raise ValueError("E5D0 ramdisk missing bootconfig footer")
    footer = len(ramdisk) - len(magic) - 8
    size, checksum = struct.unpack_from("<II", ramdisk, footer)
    if not (0 < size <= footer):
        raise ValueError("invalid bootconfig extent")
    config = ramdisk[footer - size:footer]
    if sum(config) != checksum:
        raise ValueError("bootconfig checksum mismatch")
    old_archive = ramdisk[:footer - size]
    source_archive = WORK / "e5d7-base.cpio.gz"
    output_archive = WORK / "e5d7-kgsl.cpio.gz"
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

    new_ramdisk = WORK / "e5d7-initrd.gz"
    new_ramdisk.write_bytes(output_archive.read_bytes())
    subprocess.run([WORK / "bootconfig", "-a", CONFIG, new_ramdisk], check=True)

    header = bytearray(baseline[:PAGE])
    new_payload = {**before, "ramdisk": new_ramdisk.read_bytes(), "dtb": new_dtb}
    struct.pack_into("<I", header, 16, len(new_payload["ramdisk"]))
    staged = HERE / "work" / IMAGE_NAME
    staged.write_bytes(packed_image(header, new_payload))

    from verify import verify as verify_image
    proof, gate = verify_image(staged)
    (HERE / "payload-readback.txt").write_text(proof)
    (HERE / "offline-gate.txt").write_text(gate)
    (HERE / "ALLOW_RUN").write_text(
        "E5D7 offline-gated temporary Find X3 candidate for PEDM00/OP4E5D, USB serial 7f95dee9.\n"
        f"{BUILD['digest'](staged.read_bytes())}  {IMAGE_NAME}\n"
        "One temporary boot after the operator reviews the package and resolves any active STOP_ALL_TESTS gate.\n"
        "No partition writes. TWO payload regions vs E5D0: DTB qcom,sde-ubwc-version <0x400> -> <0x40000000> "
        "AND msm_kgsl.ko with ADRENO_APRIV removed from adreno_gpu_core_a650v2 .features plus the KMD "
        "preemption postamble wrapped in CP_SET_PROTECTED_MODE(0/1); "
        "perfcounter stays default 0 (REAL config). Kernel Image, other 70 modules, helper unchanged.\n"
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
