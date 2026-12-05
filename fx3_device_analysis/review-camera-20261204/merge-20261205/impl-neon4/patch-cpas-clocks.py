#!/usr/bin/env python3
"""Surgically remove the unavailable gcc_ahb_clk consumer from the CPAS node.

This is a byte-stream FDT patcher, not a dtc decompile/recompile.  It rewrites
only the three direct CPAS clock properties whose array geometry is coupled:

  * clock-names: remove the first string, "gcc_ahb_clk"
  * clocks:      remove the first <phandle,clock-id> specifier <0x16 0x0a>
  * clock-rates: remove the first clock's all-zero column so that
                 len(clock-rates) % len(clock-names) remains zero

The strings block, memory reserve map, node names, property ordering, padding,
and every unrelated structure-block byte are preserved exactly.  Only the FDT
header fields totalsize, off_dt_strings and size_dt_struct are adjusted for the
52-byte structure-block shrink.
"""

import argparse
import difflib
import hashlib
import json
import struct
import subprocess
from dataclasses import dataclass
from pathlib import Path

FDT_MAGIC = 0xD00DFEED
FDT_BEGIN_NODE = 0x1
FDT_END_NODE = 0x2
FDT_PROP = 0x3
FDT_NOP = 0x4
FDT_END = 0x9
TARGET_NODE = "/soc/qcom,cam-cpas@ac40000"
REMOVED_CLOCK = "gcc_ahb_clk"
EXPECTED_CLOCK_NAMES = [
    "gcc_ahb_clk",
    "gcc_axi_hf_clk",
    "gcc_axi_sf_clk",
    "slow_ahb_clk_src",
    "cpas_ahb_clk",
    "cpas_core_ahb_clk",
    "camnoc_axi_clk_src",
    "camnoc_axi_clk",
]
EXPECTED_CLOCK_CELLS = [
    0x16, 0x0A,
    0x16, 0x0B,
    0x16, 0x0C,
    0x6C, 0x6D,
    0x6C, 0x0D,
    0x6C, 0x0C,
    0x6C, 0x06,
    0x6C, 0x05,
]


def align4(value: int) -> int:
    return (value + 3) & ~3


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def read_cstring(data: bytes, offset: int):
    end = data.index(b"\0", offset)
    return data[offset:end], end + 1


@dataclass
class PropRef:
    path: str
    name: str
    token_off: int
    len_off: int
    nameoff_off: int
    nameoff: int
    data_off: int
    data_len: int
    pad_len: int
    record_end: int
    data: bytes
    padding: bytes


@dataclass
class FdtInfo:
    header: dict
    props: list
    node_paths: set

    def direct_props(self, path: str):
        result = {}
        for prop in self.props:
            if prop.path == path:
                result.setdefault(prop.name, []).append(prop)
        return result


def parse_fdt(data: bytes) -> FdtInfo:
    if len(data) < 40:
        raise ValueError("FDT too small for header")
    values = struct.unpack_from(">10I", data, 0)
    keys = (
        "magic", "totalsize", "off_dt_struct", "off_dt_strings",
        "off_mem_rsvmap", "version", "last_comp_version",
        "boot_cpuid_phys", "size_dt_strings", "size_dt_struct",
    )
    header = dict(zip(keys, values))
    if header["magic"] != FDT_MAGIC:
        raise ValueError(f"bad FDT magic 0x{header['magic']:08x}")
    if header["totalsize"] != len(data):
        raise ValueError(f"FDT totalsize {header['totalsize']} != file length {len(data)}")

    struct_start = header["off_dt_struct"]
    struct_end = struct_start + header["size_dt_struct"]
    strings_start = header["off_dt_strings"]
    strings_end = strings_start + header["size_dt_strings"]
    if not (0 <= struct_start < struct_end <= strings_start <= strings_end <= len(data)):
        raise ValueError("invalid FDT block extents")

    def property_name(nameoff: int) -> str:
        if nameoff >= header["size_dt_strings"]:
            raise ValueError(f"property name offset {nameoff} outside strings block")
        raw, _ = read_cstring(data, strings_start + nameoff)
        return raw.decode("latin1")

    pos = struct_start
    stack = []
    props = []
    node_paths = set()
    saw_end = False
    while pos < struct_end:
        token_off = pos
        token = struct.unpack_from(">I", data, pos)[0]
        pos += 4
        if token == FDT_BEGIN_NODE:
            raw_name, after_name = read_cstring(data, pos)
            pos = align4(after_name)
            node_name = raw_name.decode("latin1")
            if not stack:
                path = "/" if not node_name else "/" + node_name
            else:
                path = stack[-1].rstrip("/") + "/" + node_name
            stack.append(path)
            node_paths.add(path)
        elif token == FDT_END_NODE:
            if not stack:
                raise ValueError(f"unbalanced FDT_END_NODE at 0x{token_off:x}")
            stack.pop()
        elif token == FDT_PROP:
            if not stack:
                raise ValueError(f"FDT_PROP outside a node at 0x{token_off:x}")
            len_off = pos
            data_len, nameoff = struct.unpack_from(">II", data, pos)
            nameoff_off = pos + 4
            data_off = pos + 8
            data_end = data_off + data_len
            record_end = align4(data_end)
            if record_end > struct_end:
                raise ValueError(f"truncated property at 0x{token_off:x}")
            props.append(PropRef(
                path=stack[-1],
                name=property_name(nameoff),
                token_off=token_off,
                len_off=len_off,
                nameoff_off=nameoff_off,
                nameoff=nameoff,
                data_off=data_off,
                data_len=data_len,
                pad_len=record_end - data_end,
                record_end=record_end,
                data=data[data_off:data_end],
                padding=data[data_end:record_end],
            ))
            pos = record_end
        elif token == FDT_NOP:
            pass
        elif token == FDT_END:
            saw_end = True
            if pos != struct_end:
                raise ValueError(f"FDT_END at 0x{token_off:x} does not finish the structure block")
            pos = struct_end
            break
        else:
            raise ValueError(f"unknown FDT token 0x{token:x} at 0x{token_off:x}")

    if not saw_end:
        raise ValueError("FDT_END token missing")
    if stack:
        raise ValueError("unclosed node at end of structure block")
    return FdtInfo(header=header, props=props, node_paths=node_paths)


def split_nul_strings(data: bytes):
    if not data or not data.endswith(b"\0") or b"\0\0" in data:
        raise ValueError("invalid NUL-separated string list")
    return [item.decode("latin1") for item in data[:-1].split(b"\0")]


def join_nul_strings(strings) -> bytes:
    return b"".join(item.encode("latin1") + b"\0" for item in strings)


def u32_cells(data: bytes):
    if len(data) % 4:
        raise ValueError("u32 cell array length is not a multiple of four")
    return list(struct.unpack(">" + "I" * (len(data) // 4), data))


def cells_bytes(cells) -> bytes:
    return struct.pack(">" + "I" * len(cells), *cells)


def patched_cpas_properties(info: FdtInfo):
    if TARGET_NODE not in info.node_paths:
        raise ValueError(f"target node {TARGET_NODE} not found")
    direct = info.direct_props(TARGET_NODE)
    for name in ("clock-names", "clocks", "clock-rates"):
        if len(direct.get(name, [])) != 1:
            raise ValueError(f"expected exactly one direct {name} property in {TARGET_NODE}")

    names_prop = direct["clock-names"][0]
    clocks_prop = direct["clocks"][0]
    rates_prop = direct["clock-rates"][0]

    names = split_nul_strings(names_prop.data)
    if names != EXPECTED_CLOCK_NAMES:
        raise ValueError(f"unexpected CPAS clock-names: {names}")
    clock_cells = u32_cells(clocks_prop.data)
    if clock_cells != EXPECTED_CLOCK_CELLS:
        raise ValueError("unexpected CPAS clocks cell list")
    rates = u32_cells(rates_prop.data)
    old_clock_count = len(names)
    if len(rates) % old_clock_count:
        raise ValueError("original clock-rates array is not divisible by the clock count")
    levels = len(rates) // old_clock_count
    rows = [rates[i * old_clock_count:(i + 1) * old_clock_count] for i in range(levels)]
    if any(row[0] != 0 for row in rows):
        raise ValueError("the removed gcc_ahb_clk clock-rates column is not all zero")

    new_names = names[1:]
    new_names_data = join_nul_strings(new_names)
    new_clocks_data = clocks_prop.data[8:]
    new_rates_cells = [cell for row in rows for cell in row[1:]]
    new_rates_data = cells_bytes(new_rates_cells)

    replacements = {
        names_prop.token_off: (names_prop, new_names_data),
        clocks_prop.token_off: (clocks_prop, new_clocks_data),
        rates_prop.token_off: (rates_prop, new_rates_data),
    }
    return replacements, {
        "target_node": TARGET_NODE,
        "removed_clock": REMOVED_CLOCK,
        "removed_clock_phandle": EXPECTED_CLOCK_CELLS[0],
        "removed_clock_id": EXPECTED_CLOCK_CELLS[1],
        "old_clock_count": old_clock_count,
        "new_clock_count": len(new_names),
        "clock_levels": levels,
        "removed_clock_rate_column": [row[0] for row in rows],
        "old_lengths": {
            "clock-names": names_prop.data_len,
            "clocks": clocks_prop.data_len,
            "clock-rates": rates_prop.data_len,
        },
        "new_lengths": {
            "clock-names": len(new_names_data),
            "clocks": len(new_clocks_data),
            "clock-rates": len(new_rates_data),
        },
        "offsets": {
            name: {
                "token_off": prop.token_off,
                "data_off": prop.data_off,
                "data_len": prop.data_len,
                "record_end": prop.record_end,
            }
            for name, prop in (
                ("clock-names", names_prop),
                ("clocks", clocks_prop),
                ("clock-rates", rates_prop),
            )
        },
    }


def rebuild_property(prop: PropRef, new_data: bytes) -> bytes:
    shrink = prop.data_len - len(new_data)
    if shrink < 0 or shrink % 4:
        raise ValueError(f"internal error: non-aligned shrink {shrink} for {prop.name}")
    new_pad_len = align4(len(new_data)) - len(new_data)
    if new_pad_len != prop.pad_len:
        raise ValueError(f"internal error: padding length changed for {prop.name}")
    return (
        struct.pack(">III", FDT_PROP, len(new_data), prop.nameoff)
        + new_data
        + prop.padding
    )


def patch_fdt(data: bytes):
    info = parse_fdt(data)
    replacements, metadata = patched_cpas_properties(info)
    header = info.header
    struct_start = header["off_dt_struct"]
    struct_end = struct_start + header["size_dt_struct"]
    strings_start = header["off_dt_strings"]
    gap = data[struct_end:strings_start]

    ordered = [replacements[key] for key in sorted(replacements)]
    new_struct = bytearray()
    cursor = struct_start
    shrink = 0
    for prop, new_data in ordered:
        if prop.token_off < cursor:
            raise ValueError("overlapping replacement records")
        new_struct += data[cursor:prop.token_off]
        replacement = rebuild_property(prop, new_data)
        new_struct += replacement
        shrink += prop.record_end - prop.token_off - len(replacement)
        cursor = prop.record_end
    new_struct += data[cursor:struct_end]

    if shrink != 52:
        raise ValueError(f"unexpected structure shrink {shrink}, expected 52")
    if len(new_struct) != header["size_dt_struct"] - shrink:
        raise ValueError("rebuilt structure size mismatch")

    output = bytearray()
    output += data[:struct_start]
    output += new_struct
    output += gap
    output += data[strings_start:]
    if len(output) != len(data) - shrink:
        raise ValueError("output length mismatch")

    struct.pack_into(">I", output, 4, header["totalsize"] - shrink)
    struct.pack_into(">I", output, 12, header["off_dt_strings"] - shrink)
    struct.pack_into(">I", output, 36, header["size_dt_struct"] - shrink)

    patched = bytes(output)
    patched_info = parse_fdt(patched)
    direct = patched_info.direct_props(TARGET_NODE)
    new_names = split_nul_strings(direct["clock-names"][0].data)
    if new_names != EXPECTED_CLOCK_NAMES[1:]:
        raise ValueError("patched clock-names semantic check failed")
    if u32_cells(direct["clocks"][0].data) != EXPECTED_CLOCK_CELLS[2:]:
        raise ValueError("patched clocks semantic check failed")
    new_rates = u32_cells(direct["clock-rates"][0].data)
    if len(new_rates) % len(new_names):
        raise ValueError("patched clock-rates geometry mismatch")
    original_rates = u32_cells(info.direct_props(TARGET_NODE)["clock-rates"][0].data)
    original_rows = [
        original_rates[i * len(EXPECTED_CLOCK_NAMES):(i + 1) * len(EXPECTED_CLOCK_NAMES)]
        for i in range(len(original_rates) // len(EXPECTED_CLOCK_NAMES))
    ]
    expected_new_rates = [cell for row in original_rows for cell in row[1:]]
    if new_rates != expected_new_rates:
        raise ValueError("patched clock-rates semantic check failed")

    metadata.update({
        "input_sha256": sha256_bytes(data),
        "output_sha256": sha256_bytes(patched),
        "input_size": len(data),
        "output_size": len(patched),
        "structure_shrink_bytes": shrink,
        "strings_block_preserved_byte_exact": data[info.header["off_dt_strings"]:] == patched[patched_info.header["off_dt_strings"]:],
        "memory_reserve_map_preserved_byte_exact": data[info.header["off_mem_rsvmap"]:struct_start] == patched[patched_info.header["off_mem_rsvmap"]:struct_start],
    })
    return patched, metadata


def decompile(dtc: Path, dtb: Path, dts: Path):
    result = subprocess.run(
        [str(dtc), "-I", "dtb", "-O", "dts", "-o", str(dts), str(dtb)],
        capture_output=True,
        text=True,
    )
    if result.returncode:
        raise RuntimeError(f"dtc failed for {dtb}: {result.stderr}")
    return result.stderr


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("input", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--metadata", type=Path, required=True)
    parser.add_argument("--before-dts", type=Path)
    parser.add_argument("--after-dts", type=Path)
    parser.add_argument("--diff", type=Path)
    parser.add_argument("--dtc", type=Path, default=Path("/tmp/e5d9-v8-kernel-out/scripts/dtc/dtc"))
    args = parser.parse_args()

    original = args.input.read_bytes()
    patched, metadata = patch_fdt(original)
    args.output.write_bytes(patched)
    args.metadata.write_text(json.dumps(metadata, indent=2) + "\n")

    if args.before_dts and args.after_dts and args.diff:
        before_stderr = decompile(args.dtc, args.input, args.before_dts)
        after_stderr = decompile(args.dtc, args.output, args.after_dts)
        before_lines = args.before_dts.read_text().splitlines(keepends=True)
        after_lines = args.after_dts.read_text().splitlines(keepends=True)
        diff = "".join(difflib.unified_diff(
            before_lines,
            after_lines,
            fromfile="camera-dtb-before.dts",
            tofile="camera-dtb-after.dts",
        ))
        args.diff.write_text(diff)
        metadata["dtc_before_warning_lines"] = len([line for line in before_stderr.splitlines() if line.strip()])
        metadata["dtc_after_warning_lines"] = len([line for line in after_stderr.splitlines() if line.strip()])
        metadata["decompiled_diff_bytes"] = len(diff.encode())
        args.metadata.write_text(json.dumps(metadata, indent=2) + "\n")

    print(json.dumps(metadata, indent=2))


if __name__ == "__main__":
    main()
