#!/usr/bin/env python3
"""Verify E5D9: exactly one payload delta vs the verified E5D8 base.

Gates: boot header identical (except ramdisk-size field); cmdline (both
fields) identical; kernel Image byte-identical; DTB byte-identical to
E5D8 (UBWC 0x40000000 carried); ramdisk CPIO identical EXCEPT
lib/modules/5.15/msm_kgsl.ko; the new KGSL carries the APRIV restore
(a650v2 features u64 0x21ca -> 0x29ca at the unique struct-head anchor,
PREEMPTION BIT(2) stays clear, APRIV BIT(11) set) plus the 0x50e
protected-mode bracket and bounded stage-8/AFIRST telemetry in .text
(E5D8 text-identity expectation updated: .text MUST differ by the
bracket+telemetry; .init.text/.exit.text/__versions/.modinfo/.data/
.ref.data stay identical); 71-module ABI + load-order gate PASS. The
work graphics-kernel tree the KO was built from must byte-match the E5D8 work tree plus the E5D9 stack
(0009+0010+0011 forward-applied to a copy — proves build input).
"""

import collections
import gzip
import os
import runpy
import struct
import subprocess
import tempfile
from pathlib import Path

D = Path(__file__).resolve().parent
R = D.parent
E5D8_DIR = R / "review-e5d8-display-no-preempt-20261203"
BASE_NAME = "E5D8-kona-display-no-preempt.img"
IMAGE = D / "E5D9-kona-display-apriv-bracket.img"

E5BT_CHECK = runpy.run_path(str(R / "review-e5bt-kgsl-securefix-20261203/scripts/verify-e5bt.py"))
BUILD = E5BT_CHECK["BUILD"]
MOD = E5BT_CHECK["MOD"]
KGSL = E5BT_CHECK["KGSL"]
SEC = E5BT_CHECK["SEC"]
TOOLS = E5BT_CHECK["TOOLS"]
KERNEL = E5BT_CHECK["KERNEL"]
require = E5BT_CHECK["require"]
PAGE = 4096

NODE_PATH = "/soc/qcom,mdss_mdp@ae00000"
PROP_NAME = "qcom,sde-ubwc-version"
CARRIED_VALUE = struct.pack(">I", 0x40000000)
PREEMPT_BIT = 1 << 2
APRIV_BIT = 1 << 11
OLD_FEATURES = 0x21CA
NEW_FEATURES = 0x29CA
# a650v2 struct head in .rodata: gpurev=650, core=6, major=5, minor=0,
# patchid=ANY_ID, compatible=NULL (file zeros, relocated at load), pad32,
# then the features u64. The 20-byte head is unique to adreno_gpu_core_a650v2.
A650V2_ANCHOR = struct.pack("<5I", 650, 6, 5, 0, 0xFFFFFFFF) + b"\0" * 12
OLD_DIRNAME = b"review-e5d8-display-no-preempt-20261203"
NEW_DIRNAME = b"review-e5d9-display-apriv-bracket-20261203"
GPU_WORK = D / "work" / "graphics-kernel"
PATCHES = [
    D / "patches/0006-kgsl-e5d0-stop0.patch",
    D / "patches/0007-kgsl-e5d6-apriv-removal.patch",
    D / "patches/0008-kgsl-e5d8-preempt-removal.patch",
    D / "patches/0009-kgsl-e5d9-apriv-restore.patch",
    D / "patches/0010-kgsl-e5d9-protected-bracket.patch",
    D / "patches/0011-kgsl-e5d9-telemetry.patch",
]
# Files touched by the E5D9 patch stack (cumulative reverse-apply set).
PATCHED_FILES = [
    "adreno-gpulist.h",
    "adreno_a6xx_gmu.c",
    "adreno_a6xx_ringbuffer.c",
    "kgsl_iommu.c",
]

FDT_BEGIN_NODE = 1
FDT_END_NODE = 2
FDT_PROP = 3
FDT_NOP = 4
FDT_END = 9


def base_sha():
    for line in (E5D8_DIR / "SHA256SUMS").read_text().splitlines():
        sha, name = line.split(None, 1)
        if name.strip() == BASE_NAME:
            return sha
    raise ValueError(f"{BASE_NAME} not listed in E5D8 SHA256SUMS")


def fdt_props(dtb):
    magic, totalsize, off_struct, off_strings, off_rsv, version, lastcomp = struct.unpack_from(
        ">7I", dtb, 0
    )
    require(magic == 0xD00DFEED, "bad FDT magic")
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
    return (magic, totalsize, off_struct, off_strings, off_rsv, version, lastcomp), props


def elf_sections(elf):
    """Parse ELF64 section headers; return {name: (offset, size, bytes)}."""
    require(elf[:4] == b"\x7fELF", "not an ELF")
    require(elf[4] == 2 and elf[5] == 1, "not 64-bit LE ELF")
    shoff, _, _, _, _, shentsize, shnum, shstrndx = struct.unpack_from("<QIHHHHHH", elf, 0x28)
    require(shentsize == 64, "unexpected shentsize")
    headers = []
    for i in range(shnum):
        headers.append(struct.unpack_from("<IIQQQQIIQQ", elf, shoff + i * 64))
    str_off, str_size = headers[shstrndx][4], headers[shstrndx][5]
    strs = elf[str_off:str_off + str_size]
    out = {}
    for name_off, _, _, _, off, size, _, _, _, _ in headers:
        end = strs.index(b"\0", name_off)
        out[strs[name_off:end].decode()] = (off, size, bytes(elf[off:off + size]))
    return out


def packed_image(header, payload):
    def pad(data):
        return data + bytes(-len(data) % PAGE)

    return bytes(header) + b"".join(pad(payload[name]) for name in ("kernel", "ramdisk", "dtb"))


def verify(image):
    if isinstance(image, Path):
        image = image.read_bytes()
    sha = base_sha()
    base = BUILD["checked"](E5D8_DIR / BASE_NAME, sha)
    before, after = BUILD["unpack"](base), BUILD["unpack"](image)
    require(len(image) < 96 * 1024**2, "boot image exceeds 96 MiB")
    # Boot header: only the ramdisk-size field (bytes 16:20) may move with
    # the rebuilt KO; every other header byte (incl. both cmdline areas)
    # must be identical.
    require(
        base[:16] == image[:16]
        and base[20:64] == image[20:64]
        and base[576:608] == image[576:608]
        and base[1632:PAGE] == image[1632:PAGE],
        "unexpected boot header change",
    )
    require(struct.unpack_from("<I", image, 16)[0] == len(after["ramdisk"]),
            "header ramdisk size does not match packed ramdisk")

    old_fields, new_fields = BUILD["cmdline_fields"](base), BUILD["cmdline_fields"](image)
    require(old_fields == new_fields, "boot cmdline changed (both 512/1024 fields must match)")
    require(after["kernel"] == before["kernel"], "kernel Image changed (must be byte-identical)")

    # DTB: byte-identical to E5D8 (UBWC edit carried, no new edit).
    require(len(after["dtb"]) == len(before["dtb"]), "DTB length changed")
    require(after["dtb"] == before["dtb"], "DTB differs from E5D8 (must be byte-identical)")
    _, props = fdt_props(after["dtb"])
    hits = [p for p in props if p[3] == PROP_NAME]
    require(len(hits) == 1, f"expected exactly one {PROP_NAME}")
    node, _, plen, _, val = hits[0]
    require(node == NODE_PATH, f"UBWC property at unexpected node {node}")
    require((plen, val) == (4, CARRIED_VALUE), "DTB does not carry UBWC <0x40000000>")

    # Ramdisk deep readback: CPIO identical EXCEPT msm_kgsl.ko.
    EDIT = runpy.run_path(str(TOOLS / "edit-initramfs.py"))
    magic = b"#BOOTCONFIG\n"
    require(after["ramdisk"].endswith(magic), "missing bootconfig footer")
    footer = len(after["ramdisk"]) - len(magic) - 8
    size, checksum = struct.unpack_from("<II", after["ramdisk"], footer)
    require(0 < size <= footer, "invalid bootconfig extent")
    config = after["ramdisk"][footer - size:footer]
    require(sum(config) == checksum, "bootconfig checksum mismatch")
    old_footer = len(before["ramdisk"]) - len(magic) - 8
    old_size, old_checksum = struct.unpack_from("<II", before["ramdisk"], old_footer)
    require(0 < old_size <= old_footer, "invalid E5D8 bootconfig extent")
    old_config = before["ramdisk"][old_footer - old_size:old_footer]
    require(sum(old_config) == old_checksum, "E5D8 bootconfig checksum mismatch")
    require(config == old_config, "bootconfig footer changed")
    bootconfig_text = config.rstrip(b"\0")
    require(bootconfig_text == b'kernel.firmware_class.path = "/vendor/firmware"\n',
            "bootconfig text changed")
    old_archive = before["ramdisk"][:old_footer - old_size]
    new_archive = after["ramdisk"][:footer - size]
    old_records = list(EDIT["entries"](gzip.decompress(old_archive)))
    new_records = list(EDIT["entries"](gzip.decompress(new_archive)))
    require([r[0] for r in old_records] == [r[0] for r in new_records],
            "CPIO entry order changed")
    require(all((o[1] == n_[1] and o[3] == n_[3] if o[0] != KGSL
                 else o[1][:6] == n_[1][:6] and o[1][7:] == n_[1][7:])
                for o, n_ in zip(old_records, new_records)),
            "CPIO metadata changed (only KGSL filesize may move)")
    old_members = {name: data for name, _, data, _ in old_records}
    new_members = {name: data for name, _, data, _ in new_records}
    differing = sorted(name for name in old_members if old_members[name] != new_members[name])
    require(differing == [KGSL],
            f"expected ONLY msm_kgsl.ko to differ vs E5D8, found {differing}")
    modules = {name for name in new_members
               if name.startswith(MOD) and name.endswith(b".ko")}
    load = new_members[MOD + b"modules.load"].split()
    require(len(modules) == len(load) == 71
            and modules == {MOD + name for name in load},
            "expected the same 71 modules in modules.load")
    for name in modules:
        if name == KGSL:
            continue
        require(new_members[name] == old_members[name], f"non-KGSL module changed: {name}")
    require(new_members[MOD + b"modules.dep"] == old_members[MOD + b"modules.dep"]
            and new_members[MOD + b"modules.options"] == old_members[MOD + b"modules.options"]
            and new_members[b"fx3-drm-test"] == old_members[b"fx3-drm-test"]
            and new_members[b"fstab.qcom"] == old_members[b"fstab.qcom"]
            and new_members[b"fx3-early-adb"] == old_members[b"fx3-early-adb"]
            and new_members[b"oplus.fstab"] == old_members[b"oplus.fstab"],
            "helper/fstab/metadata changed")

    # Build-input gate: the work tree the KO was built from must equal the
    # E5D8 work tree plus exactly the E5D9 stack (0009+0010+0011 on top of
    # the carried 0006+0007+0008). Mechanism: copy E5D8's 4 touched files,
    # forward-apply 0009..0011 with git apply (strict, exact-match), and
    # byte-compare against the built tree. Any misapplication fails loudly.
    # NOTE: the environment's GNU patch 2.8 rejects even exact hunks with
    # --fuzz=0 (verified with a trivial exact patch), and E5BT's legacy
    # patches carry `diff -ruN` headers that git apply rejects — so the
    # build uses GNU patch (default fuzz) for E5BT 0001-0004 and strict
    # git apply for the E5D9 stack; this gate pins the result either way.
    require(GPU_WORK.is_dir(), "work/graphics-kernel tree missing")
    E5D8_WORK = E5D8_DIR / "work" / "graphics-kernel"
    require(E5D8_WORK.is_dir(), "E5D8 work/graphics-kernel tree missing")
    gpulist_src = (GPU_WORK / "adreno-gpulist.h").read_text()
    require("ADRENO_IFPC | ADRENO_ACD |" in gpulist_src,
            "PREEMPTION removal missing from built tree")
    # Strict: the a650v2 block must mention APRIV but not PREEMPTION.
    a650v2_block = gpulist_src.split("adreno_gpu_core_a650v2")[1].split(".gpudev")[0]
    require("ADRENO_PREEMPTION" not in a650v2_block,
            "built tree a650v2 block still has PREEMPTION")
    require("ADRENO_APRIV" in a650v2_block,
            "built tree a650v2 block lacks restored APRIV")
    rb_src = (GPU_WORK / "adreno_a6xx_ringbuffer.c").read_text()
    require("cp_protected_mode(adreno_dev" in rb_src
            and "0x06050002" in rb_src,
            "protected-mode bracket missing from built context-switch")
    require("E5D9_STAGE8" in (GPU_WORK / "adreno_a6xx_gmu.c").read_text(),
            "stage-8 telemetry missing from built tree")
    require("AFIRST gfx3d_user" in (GPU_WORK / "kgsl_iommu.c").read_text(),
            "AFIRST telemetry missing from built tree")
    for patch_file in PATCHES:
        require(patch_file.exists(), f"patch missing: {patch_file.name}")
    with tempfile.TemporaryDirectory(dir=D / "work") as rtmp:
        rroot = Path(rtmp) / "gpu"
        rroot.mkdir()
        for fname in PATCHED_FILES:
            (rroot / fname).write_bytes((E5D8_WORK / fname).read_bytes())
        for patch_file in PATCHES[3:]:
            fwd = subprocess.run(
                ["git", "apply", "-p1",
                 "--whitespace=nowarn", str(patch_file)],
                cwd=str(rroot), capture_output=True)
            require(fwd.returncode == 0,
                    f"E5D8 tree does not take E5D9 {patch_file.name}: "
                    f"{fwd.stderr.decode(errors='replace')[:500]}")
        for fname in PATCHED_FILES:
            require((rroot / fname).read_bytes() == (GPU_WORK / fname).read_bytes(),
                    f"built tree {fname} differs from E5D8 tree + E5D9 stack")

    # KGSL ELF: APRIV restore (rodata u64) + bracket/telemetry (.text); all
    # substance checks below. E5D8 text-identity expectation UPDATED: .text
    # MUST differ (4-dword bracket + 2 bounded telemetry logs).
    old_elf, new_elf = old_members[KGSL], new_members[KGSL]
    require(len(new_elf) > 0 and len(old_elf) > 0, "empty KGSL ELF")
    old_sec, new_sec = elf_sections(old_elf), elf_sections(new_elf)
    require(".text" in old_sec and ".text" in new_sec, "KGSL .text missing")
    old_text, new_text = old_sec[".text"][2], new_sec[".text"][2]
    require(old_text != new_text,
            "KGSL .text identical to E5D8 (bracket+telemetry must change it)")
    # Per-function .text gate: LTO fully inlines a6xx_rb_context_switch into
    # a6xx_drawctxt_switch (no standalone symbol in either build), so the
    # carriers are a6xx_gpu_boot (stage-8, +152), a6xx_drawctxt_switch
    # (bracket, +356) and kgsl_iommu_fault_handler (AFIRST, +396); the 5
    # .llvm.* renames are byte-identical bodies (LTO salt only); every other
    # .text function instance is byte-identical. Multiset compare handles
    # duplicate local symbol names (e.g. two a6xx_gpu_boot copies).
    def text_func_instances(elf_bytes, sections):
        shoff, _, _, _, _, shentsize, shnum, shstrndx = struct.unpack_from(
            "<QIHHHHHH", elf_bytes, 0x28)
        hdrs = [struct.unpack_from("<IIQQQQIIQQ", elf_bytes, shoff + i * 64)
                for i in range(shnum)]
        soff, ssize = hdrs[shstrndx][4], hdrs[shstrndx][5]
        strs = elf_bytes[soff:soff + ssize]
        snames = [strs[hdrs[i][0]:strs.index(b"\0", hdrs[i][0])].decode()
                  for i in range(shnum)]
        text_idx = snames.index(".text")
        text = sections[".text"][2]
        sym_off, sym_size = sections[".symtab"][0], sections[".symtab"][1]
        str_off = sections[".strtab"][0]
        strtab = elf_bytes[str_off:str_off + sections[".strtab"][1]]
        out = []
        for i in range(sym_size // 24):
            nm, info, _, shndx, val, sz = struct.unpack_from(
                "<IBBHQQ", elf_bytes, sym_off + i * 24)
            if (info & 0xF) == 2 and shndx == text_idx and sz > 0:
                end = strtab.index(b"\0", nm)
                out.append((strtab[nm:end].decode(errors="replace"),
                            sz, bytes(text[val:val + sz])))
        return collections.Counter(out)
    old_funcs = text_func_instances(old_elf, old_sec)
    new_funcs = text_func_instances(new_elf, new_sec)
    old_only = list((old_funcs - new_funcs).elements())
    new_only = list((new_funcs - old_funcs).elements())
    # Byte-identical LTO renames first (same size+bytes, name differs).
    rest_new = list(new_only)
    rest_old = []
    renames = []
    for name, size, body in old_only:
        hit = next((x for x in rest_new if x[1] == size and x[2] == body), None)
        if hit is None:
            rest_old.append((name, size, body))
        else:
            rest_new.remove(hit)
            renames.append((name, hit[0]))
    require(all(a != b for a, b in renames),
            "rename pairing matched identical names (gate logic error)")
    require(len(rest_old) == len(rest_new),
            f"unpaired .text function change: {rest_old} vs {rest_new}")
    growth = {}
    for (old_name, old_size, _), (new_name, new_size, _) in zip(
            sorted(rest_old), sorted(rest_new)):
        require(old_name == new_name,
                f".text change is not same-name growth: {old_name} vs {new_name}")
        require(new_size > old_size, f".text function {new_name} did not grow")
        growth[new_name] = new_size - old_size
    require(set(growth) == {"a6xx_gpu_boot", "a6xx_drawctxt_switch",
                            "kgsl_iommu_fault_handler"},
            f"unexpected .text carriers changed: {sorted(growth)}")
    require(sum(growth.values()) == len(new_text) - len(old_text),
            "function growth does not explain the .text delta")
    for sec in (".init.text", ".exit.text", "__versions"):
        if sec in old_sec and sec in new_sec:
            require(old_sec[sec][2] == new_sec[sec][2],
                    f"KGSL {sec} changed (E5D9 touches .text/.rodata only)")
    for sec in (".modinfo",):
        require(sec in old_sec and sec in new_sec, f"KGSL {sec} missing")
        require(old_sec[sec][2] == new_sec[sec][2],
                "KGSL .modinfo changed (stop_stage=0/wdt_sec=0 defaults must be unchanged)")
    require(b"E5D9 staged probe" not in new_elf,
            "unexpected E5D9 modinfo string (0006 patch untouched, desc stays E5D0)")
    require(b"review-e5d9-display-apriv-bracket" in new_elf, "E5D9 provenance prefix missing from KGSL")
    require(b"review-e5d8-display-no-preempt" not in new_elf, "stale E5D8 provenance in KGSL")
    require(b"review-e5d6-display-prod" not in new_elf, "stale E5D6 provenance in KGSL")
    require(b"review-e5d0-kgsl-full" not in new_elf, "stale E5D0 provenance in KGSL")
    require(b"review-e5d5-display-ubwc" not in new_elf, "stale E5D5 provenance in KGSL")
    require(b"review-e5d7-display-prod2" not in new_elf, "stale E5D7 provenance in KGSL")
    old_ro, new_ro = old_sec[".rodata"][2], new_sec[".rodata"][2]
    require(old_ro.count(OLD_DIRNAME) == new_ro.count(NEW_DIRNAME)
            and new_ro.count(OLD_DIRNAME) == 0 and old_ro.count(NEW_DIRNAME) == 0,
            "KGSL .rodata provenance path-embed count mismatch")
    # .rodata growth = dirname embeds (+4/occurrence vs E5D8) plus the two
    # telemetry format strings; bounded above to catch stray additions.
    embed_delta = ((len(NEW_DIRNAME) - len(OLD_DIRNAME))
                   * new_ro.count(NEW_DIRNAME))
    require(len(new_ro) - len(old_ro) >= embed_delta,
            ".rodata growth smaller than the provenance embeds")
    require(len(new_ro) - len(old_ro) <= embed_delta + 1024,
            ".rodata growth exceeds embeds + telemetry strings")
    require(".ref.data" in old_sec and ".ref.data" in new_sec, "KGSL .ref.data missing")
    require(old_sec[".ref.data"][1] == new_sec[".ref.data"][1]
            and old_sec[".ref.data"][2] == new_sec[".ref.data"][2],
            "KGSL .ref.data changed (E5D9 must not touch it)")
    # .data: same size; the ONLY delta is five u32 words each +22 — CFI
    # call-site line metadata downstream of the two 22-line 0011 inserts
    # (2 in a6xx_gpu_boot region, 3 in kgsl_iommu_fault_handler region;
    # each word is the source line number of an indirect call, verified
    # line-for-line against both trees). Anything else fails loudly.
    require(".data" in old_sec and ".data" in new_sec, "KGSL .data missing")
    old_data, new_data = old_sec[".data"][2], new_sec[".data"][2]
    require(len(old_data) == len(new_data), "KGSL .data size changed")
    data_diffs = []
    for off in range(0, len(old_data), 4):
        old_w = struct.unpack_from("<I", old_data, off)[0]
        new_w = struct.unpack_from("<I", new_data, off)[0]
        if old_w != new_w:
            data_diffs.append((off, old_w, new_w))
    require(len(data_diffs) == 5
            and all(new_w - old_w == 22 for _, old_w, new_w in data_diffs),
            f"KGSL .data changed beyond the +22 line-shift ripple: {data_diffs}")
    old_sig = A650V2_ANCHOR + struct.pack("<Q", OLD_FEATURES)
    new_sig = A650V2_ANCHOR + struct.pack("<Q", NEW_FEATURES)
    require(old_ro.count(old_sig) == 1 and old_ro.count(new_sig) == 0,
            "E5D8 KGSL lacks the unique a650v2 0x21ca features anchor")
    require(new_ro.count(new_sig) == 1 and new_ro.count(old_sig) == 0,
            "E5D9 KGSL lacks the unique a650v2 0x29ca features anchor "
            "(APRIV BIT(11) restored, PREEMPTION BIT(2) clear)")
    require(NEW_FEATURES == OLD_FEATURES | APRIV_BIT
            and NEW_FEATURES & APRIV_BIT and not NEW_FEATURES & PREEMPT_BIT,
            "features delta is not exactly APRIV BIT(11) restore")
    digest = BUILD["digest"]
    require(digest(new_members[SEC]) == digest(old_members[SEC]), "secure_buffer.ko changed")
    require(digest(new_members[MOD + b"msm_drm.ko"]) == digest(old_members[MOD + b"msm_drm.ko"]),
            "msm_drm.ko changed")

    with tempfile.TemporaryDirectory(dir=D / "work") as tmp:
        temp = Path(tmp)
        initrd = temp / "e5d9-initrd.gz"
        initrd.write_bytes(after["ramdisk"])
        bootconfig = subprocess.check_output(
            [D / "work" / "bootconfig", "-l", initrd], text=True
        ).strip()
        require(bootconfig == 'kernel.firmware_class.path = "/vendor/firmware"',
                f"wrong kernel firmware path {bootconfig!r}")

        gate_image = temp / "e5d9-gate.img"
        header = bytearray(image[:PAGE])
        struct.pack_into("<I", header, 16, len(new_archive))
        gate_image.write_bytes(packed_image(header, {**after, "ramdisk": new_archive}))
        gate = subprocess.check_output(
            ["python3", "-B", TOOLS / "offline-gate.py",
             KERNEL / "vmlinux", KERNEL / "modules.builtin", gate_image],
            env={**os.environ, "TMPDIR": tmp}, text=True)

    require("ramdisk modules: 71; modules.load entries: 71" in gate
            and "RESULT PASS" in gate, gate)
    import re
    module_counts = re.search(r"ramdisk modules: (\d+); modules\.load entries: (\d+)", gate)
    vmlinux_crcs = re.search(r"__crc entries: (\d+)", gate)
    module_crcs = re.search(r"GATE4 __versions entries=(\d+) crc_mismatch=(\d+) unresolved=(\d+)", gate)
    load_gate = re.search(
        r"GATE5 unresolved_undefined=(\d+) provider_not_in_dep_closure=(\d+) load_order_errors=(\d+)",
        gate)
    require(module_counts and vmlinux_crcs and module_crcs and load_gate,
            "could not parse offline gate counts")
    require(module_counts.groups() == ("71", "71")
            and module_crcs.groups() == ("4918", "0", "0")
            and load_gate.groups() == ("0", "0", "0"),
            "offline gate count mismatch")

    old_text, new_text = old_sec[".text"][2], new_sec[".text"][2]
    lines = [
        f"image {digest(image)} {len(image)} bytes",
        f"E5D8 base {sha}",
        f"kernel Image {digest(after['kernel'])} {len(after['kernel'])} bytes (byte-identical to E5D8)",
        f"DTB {digest(after['dtb'])} {len(after['dtb'])} bytes "
        f"(byte-identical to E5D8, UBWC 0x40000000 carried)",
        f"ramdisk {digest(after['ramdisk'])} {len(after['ramdisk'])} bytes "
        f"(only msm_kgsl.ko differs vs E5D8)",
        f"gzip CPIO {digest(new_archive)} {len(new_archive)} bytes (only msm_kgsl.ko differs)",
        f"DTB carried {NODE_PATH}/{PROP_NAME} = <0x40000000>; raw DTB delta 0 bytes vs E5D8",
        f"KGSL APRIV restore: a650v2 features u64 0x21ca -> 0x29ca at unique struct-head anchor "
        f"(APRIV BIT(11) set, PREEMPTION BIT(2) stays clear); "
        f".text {len(old_text)} -> {len(new_text)} bytes "
        f"(delta {len(new_text) - len(old_text)} = "
        + " + ".join(f"{name} +{delta}" for name, delta in sorted(growth.items()))
        + "; 5 byte-identical LTO renames; all other .text instances identical); "
        f".init.text/.exit.text/__versions/.modinfo/.ref.data identical; "
        f".data same size with five +22 CFI call-site line words "
        f"({', '.join('0x%x' % off for off, _, _ in data_diffs)}); "
        f".rodata +{len(new_ro) - len(old_ro)} bytes (embeds + telemetry strings); "
        f"old {len(old_elf)} -> {len(new_elf)} bytes",
        f"compiled fx3_kgsl_stop_stage=0 fx3_kgsl_wdt_sec=0 (unchanged .modinfo, E5D8 defaults kept)",
        f"bootconfig {size} data bytes checksum 0x{checksum:08x}: {bootconfig}",
        "E5D9 vs E5D8: ONLY msm_kgsl.ko differs; kernel Image, DTB (incl UBWC edit), header (except ramdisk-size field), "
        "cmdline[512]+cmdline[1024], "
        "bootconfig footer, CPIO order/metadata, other 70 modules, helper, fstab set "
        "byte-identical",
        f"PASS {module_counts[1]} ramdisk modules and {module_counts[2]} modules.load entries; "
        "module set, modules.dep/options and load order unchanged",
        f"PASS CRC gate: {module_crcs[1]} module __versions entries, "
        f"{module_crcs[2]} mismatches, {module_crcs[3]} unresolved; "
        f"vmlinux __crc entries {vmlinux_crcs[1]}",
        f"PASS dependency/load-order gate: unresolved={load_gate[1]}, "
        f"missing-closure={load_gate[2]}, load-order-errors={load_gate[3]}",
    ]
    normalized_gate = (
        "Input: packed E5D9 readback with bootconfig footer removed and ramdisk size normalized.\n"
        + gate
    )
    return "\n".join(lines) + "\n", normalized_gate


if __name__ == "__main__":
    proof, gate = verify(IMAGE)
    require((D / "payload-readback.txt").read_text() == proof, "payload readback differs")
    require((D / "offline-gate.txt").read_text() == gate, "offline gate differs")
    image_line = f"{BUILD['digest'](IMAGE.read_bytes())}  {IMAGE.name}"
    require(image_line in (D / "ALLOW_RUN").read_text().splitlines(),
            "ALLOW_RUN image hash differs")
    subprocess.run(["sha256sum", "-c", "SHA256SUMS"], cwd=D, check=True)
    print(proof, end="")
