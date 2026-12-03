#!/usr/bin/env python3
"""Verify the E5C6 image, firmware bootconfig, inherited 71-module ABI and E5C5 delta."""

import gzip
import os
import re
import runpy
import struct
import subprocess
import tempfile
from pathlib import Path

D = Path(__file__).resolve().parent
R = D.parent
WORK = D / "work"
E5BU_DIR = R / "review-e5bu-gpu-fw-20261203"
E5C5_DIR = R / "review-e5c5-kgsl-stop9-20261203"
E5BU_CHECK = runpy.run_path(str(E5BU_DIR / "verify.py"))
E5BT_CHECK = E5BU_CHECK["BT_CHECK"]
BUILD = E5BU_CHECK["BUILD"]
BASE = E5BU_DIR / "E5BU-kona-gpu-fw.img"
BASE_SHA = "6e60464271b9f5db01e47e4ecda5fa7058ebde33aaec27e1151044185fae440c"
E5C5_IMAGE = E5C5_DIR / "E5C5-kona-kgsl-stop9.img"
E5C5_SHA = "efef3fe2c346a166fdfd19558c0fe613f98e9fd1ae0cb3c625dbdd48bfe13c86"
E5BT_IMAGE_SHA = "828bd2d8011e3cb97cdb1ed148ff8683c29e5833a3a95a7489485c67e2affb0d"
IMAGE = D / "E5C6-kona-kgsl-stop10.img"
CONFIG = D / "gpu-firmware.bootconfig"
MOD = E5BT_CHECK["MOD"]
KGSL = E5BT_CHECK["KGSL"]
SEC = E5BT_CHECK["SEC"]
TOOLS = E5BT_CHECK["TOOLS"]
KERNEL = E5BT_CHECK["KERNEL"]
PAGE = E5BU_CHECK["PAGE"]
require = E5BU_CHECK["require"]


def packed_image(header, payload):
    def pad(data):
        return data + bytes(-len(data) % PAGE)

    return bytes(header) + b"".join(
        pad(payload[name]) for name in ("kernel", "ramdisk", "dtb")
    )


def read_archive(ramdisk, original):
    magic = b"#BOOTCONFIG\n"
    require(ramdisk.endswith(magic), "missing bootconfig footer")
    footer = len(ramdisk) - len(magic) - 8
    size, checksum = struct.unpack_from("<II", ramdisk, footer)
    require(0 < size <= footer, "invalid bootconfig extent")
    config = ramdisk[footer - size:footer]
    require(sum(config) == checksum, "bootconfig checksum mismatch")
    require(
        config.rstrip(b"\0") == b'kernel.firmware_class.path = "/vendor/firmware"\n',
        "E5BU firmware bootconfig changed",
    )
    archive = ramdisk[:footer - size]
    if original is not None:
        require(archive == original, "E5BU base CPIO differs from E5BT")
    return archive, size, checksum


def compare_record_sets(old_records, new_records, changed_names, label):
    require(
        [record[0] for record in old_records] == [record[0] for record in new_records],
        f"{label}: CPIO entry order changed",
    )
    changed = set()
    for (old_name, old_fields, old_data, old_record), (
        new_name, new_fields, new_data, new_record
    ) in zip(old_records, new_records):
        require(old_name == new_name, f"{label}: CPIO entry name changed")
        require(
            old_fields[:6] == new_fields[:6] and old_fields[7:] == new_fields[7:],
            f"{label}: CPIO metadata changed for {old_name!r}",
        )
        if old_record != new_record:
            require(
                old_name in changed_names and old_data != new_data,
                f"{label}: unexpected CPIO content change for {old_name!r}",
            )
            changed.add(old_name)
    require(changed == changed_names, f"{label}: expected only msm_kgsl.ko to change, found {changed!r}")


def elf_section_data(blob):
    shoff = struct.unpack_from("<Q", blob, 0x28)[0]
    shentsize, shnum, shstrndx = struct.unpack_from("<HHH", blob, 0x3A)
    headers = [
        struct.unpack_from("<IIQQQQIIQQ", blob, shoff + index * shentsize)
        for index in range(shnum)
    ]
    str_offset = headers[shstrndx][4]
    sections = {}
    for header in headers:
        end = blob.find(b"\0", str_offset + header[0])
        name = blob[str_offset + header[0]:end].decode()
        sections[name] = blob[header[4]:header[4] + header[5]]
    return sections


def byte_diff_summary(old, new):
    """Return exact byte mismatch/span counts for the overlapping byte range."""
    n = min(len(old), len(new))
    mismatches = 0
    spans = 0
    active = False
    span_start = 0
    first_span = None
    last_span = None
    for offset in range(n):
        if old[offset] == new[offset]:
            if active:
                span = (span_start, offset - 1)
                if first_span is None:
                    first_span = span
                last_span = span
                active = False
            continue
        mismatches += 1
        if not active:
            spans += 1
            active = True
            span_start = offset
    if active:
        span = (span_start, n - 1)
        if first_span is None:
            first_span = span
        last_span = span
    return {
        "mismatches": mismatches,
        "spans": spans,
        "first": first_span,
        "last": last_span,
        "same_length": len(old) == len(new),
        "old_len": len(old),
        "new_len": len(new),
    }


def verify(image):
    base = BUILD["checked"](BASE, BASE_SHA)
    e5c5_blob = BUILD["checked"](E5C5_IMAGE, E5C5_SHA)
    candidate = image.read_bytes()
    before, after, e5c5 = map(BUILD["unpack"], (base, candidate, e5c5_blob))
    require(len(candidate) < 96 * 1024**2, "boot image exceeds 96 MiB")
    require(
        base[:16] == candidate[:16]
        and base[20:64] == candidate[20:64]
        and base[576:608] == candidate[576:608]
        and base[1632:PAGE] == candidate[1632:PAGE],
        "unexpected boot header change",
    )
    require(
        BUILD["cmdline_fields"](base) == BUILD["cmdline_fields"](candidate),
        "E5BU boot command line changed",
    )

    bh = R / "review-e5bh-display-diag-dbv-20261203/E5BH-display-diag-dbv.img"
    bj = R / "review-e5bj-display-gpu-20261203/E5BJ-display-gpu.img"
    require(
        after["kernel"] == before["kernel"] == e5c5["kernel"] == BUILD["unpack"](bh.read_bytes())["kernel"],
        "E5BH Image changed",
    )
    require(
        after["dtb"] == before["dtb"] == e5c5["dtb"] == BUILD["unpack"](bj.read_bytes())["dtb"],
        "E5BJ DTB changed",
    )

    e5bt_image = BUILD["checked"](E5BT_CHECK["IMAGE"], E5BT_IMAGE_SHA)
    original_cpio = BUILD["unpack"](e5bt_image)["ramdisk"]
    old_archive, old_size, old_sum = read_archive(before["ramdisk"], original_cpio)
    new_archive, new_size, new_sum = read_archive(after["ramdisk"], None)
    e5c5_archive, e5c5_size, e5c5_sum = read_archive(e5c5["ramdisk"], None)
    require((old_size, old_sum) == (new_size, new_sum) == (e5c5_size, e5c5_sum),
            "bootconfig footer changed")

    old_records = E5BT_CHECK["records"](old_archive)
    new_records = E5BT_CHECK["records"](new_archive)
    e5c5_records = E5BT_CHECK["records"](e5c5_archive)
    compare_record_sets(old_records, new_records, {KGSL}, "E5BU base")
    compare_record_sets(e5c5_records, new_records, {KGSL}, "E5C5 base")

    members = {name: data for name, _, data, _ in new_records}
    old_members = {name: data for name, _, data, _ in old_records}
    e5c5_members = {name: data for name, _, data, _ in e5c5_records}
    modules = {
        name for name in members
        if name.startswith(MOD) and name.endswith(b".ko")
    }
    load = members[MOD + b"modules.load"].split()
    require(
        len(modules) == len(load) == 71
        and modules == {MOD + name for name in load},
        "expected the same 71 modules in modules.load",
    )
    require(
        all(members[name] == old_members[name] for name in modules if name != KGSL),
        "a module other than msm_kgsl.ko changed from E5BU",
    )
    require(
        all(members[name] == e5c5_members[name] for name in modules if name != KGSL),
        "a module other than msm_kgsl.ko changed from E5C5",
    )
    require(
        members[MOD + b"modules.dep"] == old_members[MOD + b"modules.dep"]
        and members[MOD + b"modules.options"] == old_members[MOD + b"modules.options"]
        and members[b"fx3-drm-test"] == old_members[b"fx3-drm-test"],
        "module metadata or helper changed",
    )
    require(
        b"msm_kgsl" not in members[MOD + b"modules.options"],
        "KGSL module options override exists",
    )
    require(
        b"kgsl_override_removed" in members[b"fx3-drm-test"]
        and b"data/local/tmp/fx3_kgsl_stage" not in members[b"fx3-drm-test"]
        and b"data/local/tmp/fx3_kgsl_wdt_sec" not in members[b"fx3-drm-test"],
        "KGSL /data overrides were restored",
    )
    defaults = E5BT_CHECK["DEFAULTS"](
        members[KGSL], ("fx3_kgsl_stop_stage", "fx3_kgsl_wdt_sec")
    )
    require(
        defaults["fx3_kgsl_stop_stage"]["value"] == 10
        and defaults["fx3_kgsl_wdt_sec"]["value"] == 0,
        "wrong compiled KGSL parameters",
    )
    require(
        b"compiled default 10" in members[KGSL]
        and b"FX3_KGSL: preemption_init ret=%d\n" in members[KGSL],
        "KGSL stop-stage description or preemption marker is missing",
    )
    require(
        members[SEC] == old_members[SEC] == e5c5_members[SEC]
        and members[MOD + b"msm_drm.ko"] == old_members[MOD + b"msm_drm.ko"] == e5c5_members[MOD + b"msm_drm.ko"],
        "E5BU/E5C5 secure-buffer or display module changed",
    )

    e5c5_prefix = b"/home/bruce/kernel_build/fx3_device_analysis/review-e5c5-kgsl-stop9-20261203"
    e5c6_prefix = b"/home/bruce/kernel_build/fx3_device_analysis/review-e5c6-kgsl-stop10-20261203"
    require(len(e5c6_prefix) == len(e5c5_prefix) + 1, "review path prefixes are not comparable")
    old_elf = elf_section_data(e5c5_members[KGSL])
    new_elf = elf_section_data(members[KGSL])
    require(e5c6_prefix in b"".join(new_elf.values()), "E5C6 provenance prefix missing from KGSL")
    # Normalize each section separately: replacing the whole ELF would change
    # its length and invalidate the embedded section-header offsets.
    norm_elf = {
        name: data.replace(e5c6_prefix, e5c5_prefix)
        for name, data in new_elf.items()
    }
    require(
        not any(e5c6_prefix in data for data in norm_elf.values()),
        "E5C6 provenance normalization incomplete",
    )
    runtime_identical = (
        ".text", ".init.text", ".exit.text", "__versions", ".BTF",
        ".debug_loc", ".debug_abbrev", ".debug_ranges", ".debug_frame",
    )
    require(
        all(old_elf[name] == new_elf[name] for name in runtime_identical),
        "KGSL executable, ABI, BTF or invariant debug sections changed unexpectedly",
    )

    # .data is exactly the compiled stop-stage byte 09 -> 0a at the E5C5 offset.
    data_delta = byte_diff_summary(old_elf[".data"], norm_elf[".data"])
    require(
        data_delta["same_length"] and data_delta["mismatches"] == 1
        and data_delta["spans"] == 1 and data_delta["first"] == data_delta["last"],
        "KGSL .data differs by more than the compiled stop-stage byte",
    )
    data_offset = data_delta["first"][0]
    require(
        old_elf[".data"][data_offset] == 9 and norm_elf[".data"][data_offset] == 10,
        "KGSL .data stop-stage byte is not 09 -> 0a",
    )
    require(data_offset == 0xBD10, "KGSL stop-stage byte moved from E5C5 offset 0xbd10")

    # .modinfo is E5C5->E5C6 plus 9->10 (one extra digit), 3 differing bytes.
    oi, ni = old_elf[".modinfo"], norm_elf[".modinfo"]
    diffs = [
        index for index, (old_byte, new_byte)
        in enumerate(zip(oi, ni)) if old_byte != new_byte
    ]
    require(
        len(ni) == len(oi) + 1
        and diffs[0] == 0x96 and diffs[1] == 0xE4
        and ni[len(ni) - 468:] == oi[len(oi) - 468:],
        "KGSL .modinfo differs beyond the E5C6/10 description bytes",
    )
    require(
        oi[diffs[0]] == ord("5") and ni[diffs[0]] == ord("6")
        and oi[diffs[1]] == ord("9") and ni[diffs[1]] == ord("1")
        and ni[diffs[1] + 1] == ord("0")
        and ni[:diffs[0]] == oi[:diffs[0]]
        and ni[diffs[0] + 1:diffs[1]] == oi[diffs[0] + 1:diffs[1]]
        and ni[diffs[1] + 2:] == oi[diffs[1] + 1:],
        "KGSL .modinfo delta is not E5C5->E5C6 plus 9->10",
    )

    # The one-character-longer build path changes only DWARF bookkeeping:
    # .debug_line string-reference bytes +1, one .debug_info string offset +1,
    # and identical FX3_KGSL format strings in .rodata. LTO may reorder the
    # string table, so those raw offsets are not semantic deltas.
    line_old, line_new = old_elf[".debug_line"], norm_elf[".debug_line"]
    line_diffs = [
        i for i, (a, b) in enumerate(zip(line_old, line_new)) if a != b
    ]
    require(
        len(line_old) == len(line_new)
        and len(line_diffs) == 250
        and all(line_new[i] - line_old[i] == 1 for i in line_diffs),
        "KGSL .debug_line differs beyond the one-character path length",
    )
    info = byte_diff_summary(old_elf[".debug_info"], norm_elf[".debug_info"])
    require(
        info["same_length"] and info["mismatches"] == 1
        and norm_elf[".debug_info"][info["first"][0]] - old_elf[".debug_info"][info["first"][0]] == 1,
        "KGSL .debug_info differs beyond the one-character path length",
    )

    def fx3_strings(blob):
        found = []
        offset = 0
        while True:
            index = blob.find(b"FX3_KGSL", offset)
            if index < 0:
                return found
            start = blob.rfind(b"\0", 0, index) + 1
            end = blob.find(b"\0", index)
            found.append(blob[start:end])
            offset = index + 1

    require(
        sorted(fx3_strings(old_elf[".rodata"])) == sorted(fx3_strings(new_elf[".rodata"])),
        "KGSL FX3_KGSL trace strings changed",
    )

    with tempfile.TemporaryDirectory(dir=WORK) as tmp:
        temp = Path(tmp)
        initrd = temp / "e5c6-initrd.gz"
        initrd.write_bytes(after["ramdisk"])
        bootconfig = subprocess.check_output(
            [WORK / "bootconfig", "-l", initrd], text=True
        ).strip()
        require(
            bootconfig == 'kernel.firmware_class.path = "/vendor/firmware"',
            f"wrong kernel firmware path {bootconfig!r}",
        )

        gate_image = temp / "e5c6-gate.img"
        header = bytearray(candidate[:PAGE])
        struct.pack_into("<I", header, 16, len(new_archive))
        gate_image.write_bytes(
            packed_image(header, {**after, "ramdisk": new_archive})
        )
        gate = subprocess.check_output(
            [
                "python3", "-B", TOOLS / "offline-gate.py",
                KERNEL / "vmlinux", KERNEL / "modules.builtin", gate_image,
            ],
            env={**os.environ, "TMPDIR": tmp},
            text=True,
        )
        require(
            "ramdisk modules: 71; modules.load entries: 71" in gate
            and "RESULT PASS" in gate,
            gate,
        )

    module_counts = re.search(r"ramdisk modules: (\d+); modules\.load entries: (\d+)", gate)
    vmlinux_crcs = re.search(r"__crc entries: (\d+)", gate)
    module_crcs = re.search(r"GATE4 __versions entries=(\d+) crc_mismatch=(\d+) unresolved=(\d+)", gate)
    load_gate = re.search(
        r"GATE5 unresolved_undefined=(\d+) provider_not_in_dep_closure=(\d+) load_order_errors=(\d+)",
        gate,
    )
    require(module_counts and vmlinux_crcs and module_crcs and load_gate,
            "could not parse offline gate counts")
    require(
        module_counts.groups() == ("71", "71")
        and module_crcs.groups()[1:] == ("0", "0")
        and load_gate.groups() == ("0", "0", "0"),
        "offline gate count mismatch",
    )

    digest = BUILD["digest"]
    kgsl_delta = byte_diff_summary(e5c5_members[KGSL], members[KGSL])
    if kgsl_delta["same_length"]:
        length_text = f"both {kgsl_delta['new_len']} bytes"
    else:
        length_text = f"E5C5 {kgsl_delta['old_len']} bytes -> E5C6 {kgsl_delta['new_len']} bytes"
    if kgsl_delta["first"] is None:
        span_text = "no differing bytes in overlapping range"
    else:
        span_text = (
            f"{kgsl_delta['mismatches']} differing bytes in {kgsl_delta['spans']} contiguous spans; "
            f"first 0x{kgsl_delta['first'][0]:x}-0x{kgsl_delta['first'][1]:x}, "
            f"last 0x{kgsl_delta['last'][0]:x}-0x{kgsl_delta['last'][1]:x}"
        )
    uncompressed_old = gzip.decompress(e5c5_archive)
    uncompressed_new = gzip.decompress(new_archive)

    lines = [
        f"image {digest(candidate)} {len(candidate)} bytes",
        f"E5BU base {BASE_SHA}",
        f"E5C5 base {E5C5_SHA}",
        f"kernel Image {digest(after['kernel'])} {len(after['kernel'])} bytes",
        f"DTB {digest(after['dtb'])} {len(after['dtb'])} bytes",
        f"ramdisk {digest(after['ramdisk'])} {len(after['ramdisk'])} bytes",
        f"gzip CPIO {digest(new_archive)} {len(new_archive)} bytes",
        f"{KGSL.decode()} {digest(members[KGSL])} {len(members[KGSL])} bytes",
        f"{SEC.decode()} {digest(members[SEC])} {len(members[SEC])} bytes",
        f"{(MOD + b'msm_drm.ko').decode()} "
        f"{digest(members[MOD + b'msm_drm.ko'])} "
        f"{len(members[MOD + b'msm_drm.ko'])} bytes",
        f"compiled fx3_kgsl_stop_stage={defaults['fx3_kgsl_stop_stage']['value']}",
        f"compiled fx3_kgsl_wdt_sec={defaults['fx3_kgsl_wdt_sec']['value']}",
        f"bootconfig {new_size} data bytes checksum 0x{new_sum:08x}: {bootconfig}",
        "E5C6 vs E5C5: kernel Image, DTB, bootconfig footer, CPIO order, CPIO metadata, "
        "70 other modules and all non-KGSL files byte-identical",
        f"E5C6 vs E5C5 uncompressed CPIO: {len(uncompressed_old)} -> {len(uncompressed_new)} bytes; "
        f"KGSL ELF {length_text}; raw offset-aligned overlap: {span_text}",
        "E5C6 vs E5C5 KGSL sections: .text/.init.text/.exit.text/__versions/.BTF byte-identical; "
        f".data one byte 09->0a at 0x{data_offset:x}; .modinfo E5C5->E5C6 plus 9->10; "
        ".debug_line 250 +1 string-reference bytes and .debug_info one +1 string offset "
        "from the one-character-longer build path; FX3_KGSL rodata strings identical",
        "PASS only lib/modules/5.15/msm_kgsl.ko changed from E5BU and from E5C5",
        "PASS E5BH Image, E5BJ DTB, E5BU bootconfig, CPIO metadata and helper preserved",
        f"PASS {module_counts[1]} ramdisk modules and {module_counts[2]} modules.load entries; "
        "module set, modules.dep and modules.options unchanged",
        "PASS compiled stop_stage=10 and wdt_sec=0 read back from KGSL ELF",
        "PASS secure-buffer, msm_drm and /data override removal match E5BU/E5C5",
        f"PASS CRC gate: {module_crcs[1]} module __versions entries, "
        f"{module_crcs[2]} mismatches, {module_crcs[3]} unresolved; "
        f"vmlinux __crc entries {vmlinux_crcs[1]}",
        f"PASS dependency/load-order gate: unresolved={load_gate[1]}, "
        f"missing-closure={load_gate[2]}, load-order-errors={load_gate[3]}",
    ]
    normalized_gate = (
        "Input: packed E5C6 readback with bootconfig footer removed and ramdisk size normalized.\n"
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
