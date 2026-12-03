#!/usr/bin/env python3
"""Pack E5D5: one-property DTB isolation run on the verified E5D0 base.

Change ONLY /soc/qcom,mdss_mdp@ae00000/qcom,sde-ubwc-version in the packed
E5D0 DTB from <0x400> to <0x40000000>. Same-length 4-byte cell, patched
in place at the FDT struct value offset, so totalsize, all other offsets
and every other byte of the image are unchanged.

Kernel Image, ramdisk (all 71 modules, helper, fstab, bootconfig),
boot header, cmdline and bootconfig footer: byte-identical to E5D0.
"""

import argparse
import gzip
import runpy
import struct
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
R = HERE.parent
E5D0_DIR = R / "review-e5d0-kgsl-full-20261203"
IMAGE = HERE / "E5D5-kona-display-ubwc.img"
IMAGE_NAME = "E5D5-kona-display-ubwc.img"
BASE_NAME = "E5D0-kona-kgsl-full.img"

E5BT_CHECK = runpy.run_path(str(R / "review-e5bt-kgsl-securefix-20261203/scripts/verify-e5bt.py"))
BUILD = E5BT_CHECK["BUILD"]
TOOLS = E5BT_CHECK["TOOLS"]
KERNEL = E5BT_CHECK["KERNEL"]
MOD = E5BT_CHECK["MOD"]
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
        if "@E5D5_SHA@" not in text or "@E5D5_SIZE@" not in text:
            raise ValueError(f"{name}: report tokens missing before substitution")
        path.write_text(text.replace("@E5D5_SHA@", digest).replace("@E5D5_SIZE@", str(size)))


def write_sums():
    artifacts = [
        IMAGE, HERE / "ALLOW_RUN", HERE / "offline-gate.txt",
        HERE / "payload-readback.txt", HERE / "REPORT.md", HERE / "RUN-ONE-SHOT.md",
        HERE / "build.sh", HERE / "pack.py", HERE / "verify.py", HERE / "verify.sh",
        HERE / "dtb-diff.txt", HERE / "gpu-firmware.bootconfig",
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
    new_dtb, voff = patch_dtb(before["dtb"])
    diff_text = dtb_diff_text(before["dtb"], new_dtb, voff)
    (HERE / "dtb-diff.txt").write_text(diff_text)

    header = bytearray(baseline[:PAGE])
    if header != baseline[:PAGE]:
        raise ValueError("header copy changed")
    staged = HERE / "work" / IMAGE_NAME
    staged.write_bytes(packed_image(header, {**before, "dtb": new_dtb}))

    from verify import verify as verify_image
    proof, gate = verify_image(staged)
    (HERE / "payload-readback.txt").write_text(proof)
    (HERE / "offline-gate.txt").write_text(gate)
    (HERE / "ALLOW_RUN").write_text(
        "E5D5 offline-gated temporary Find X3 candidate for PEDM00/OP4E5D, USB serial 7f95dee9.\n"
        f"{BUILD['digest'](staged.read_bytes())}  {IMAGE_NAME}\n"
        "One temporary boot after the operator reviews the package and resolves any active STOP_ALL_TESTS gate.\n"
        "No partition writes. Single DTB property change vs E5D0 "
        "(qcom,sde-ubwc-version <0x400> -> <0x40000000>); kernel, ramdisk, modules, helper unchanged.\n"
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
