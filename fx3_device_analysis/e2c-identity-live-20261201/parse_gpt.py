#!/usr/bin/env python3
"""Parse the captured primary/backup GPT and bind it to sdf17 sysfs geometry."""
import json
import re
import struct
import sys
import zlib
from pathlib import Path

SECTOR = 4096  # updated from parent logical_block_size in main()


def guid(b):
    if len(b) != 16:
        return None
    return "%08x-%04x-%04x-%s-%s" % (
        struct.unpack_from("<I", b, 0)[0],
        struct.unpack_from("<H", b, 4)[0],
        struct.unpack_from("<H", b, 6)[0],
        b[8:10].hex(),
        b[10:16].hex(),
    )


def parse_header(blob, off):
    if len(blob) < off + 92:
        raise ValueError("short GPT header")
    h = blob[off:off + 92]
    if h[:8] != b"EFI PART":
        raise ValueError("bad GPT signature")
    revision, hsize, crc = struct.unpack_from("<I I I", h, 8)
    if hsize < 92 or off + hsize > len(blob):
        raise ValueError("bad GPT header size")
    current, backup, first_usable, last_usable = struct.unpack_from("<Q Q Q Q", h, 24)
    disk_guid = guid(h[56:72])
    entries_lba, num_entries, entry_size, entries_crc = struct.unpack_from("<Q I I I", h, 72)
    c = bytearray(h[:hsize])
    struct.pack_into("<I", c, 16, 0)
    if zlib.crc32(c) & 0xffffffff != crc:
        raise ValueError("bad GPT header CRC")
    return {
        "revision": revision, "header_size": hsize, "header_crc": crc,
        "current_lba": current, "backup_lba": backup,
        "first_usable": first_usable, "last_usable": last_usable,
        "disk_guid": disk_guid, "entries_lba": entries_lba,
        "num_entries": num_entries, "entry_size": entry_size,
        "entries_crc": entries_crc,
    }


def parse_entries(blob, header, disk_size_sectors=None):
    off = header["entries_lba"] * SECTOR
    if disk_size_sectors is not None:
        # backup entries live before the backup header; allow either absolute
        # offset in the full disk or relative offset in the last-34 capture.
        if off + header["num_entries"] * header["entry_size"] > len(blob):
            raise ValueError("entries outside capture")
    need = header["num_entries"] * header["entry_size"]
    data = blob[off:off + need]
    if len(data) != need:
        raise ValueError("short GPT entries")
    if zlib.crc32(data) & 0xffffffff != header["entries_crc"]:
        raise ValueError("bad GPT entries CRC")
    out = []
    for i in range(header["num_entries"]):
        e = data[i * header["entry_size"]:(i + 1) * header["entry_size"]]
        if len(e) < 128:
            continue
        if e[:16] == b"\0" * 16:
            continue
        name = e[56:128].decode("utf-16le", "replace").split("\0", 1)[0].rstrip(" \t")
        out.append({
            "index": i + 1,
            "type_guid": guid(e[:16]),
            "unique_guid": guid(e[16:32]),
            "first_lba": struct.unpack_from("<Q", e, 32)[0],
            "last_lba": struct.unpack_from("<Q", e, 40)[0],
            "attributes": struct.unpack_from("<Q", e, 48)[0],
            "name": name,
        })
    return out


def uevent_blocks(text):
    blocks = {}
    cur = {}
    for line in text.splitlines():
        if "=" not in line:
            continue
        k, v = line.split("=", 1)
        if k == "MAJOR" and cur:
            name = cur.get("DEVNAME")
            if name:
                blocks[name] = cur
            cur = {}
        cur[k.strip()] = v.strip()
    if cur and cur.get("DEVNAME"):
        blocks[cur["DEVNAME"]] = cur
    return blocks


def sysfs_values(path):
    vals = {}
    for line in Path(path).read_text(errors="replace").splitlines():
        if line.startswith("### "):
            key = line[4:].strip()
            vals[key] = []
        elif "###" not in line:
            vals.setdefault(key, []).append(line)
    return {k: "\n".join(v).strip() for k, v in vals.items()}


def main():
    global SECTOR
    root = Path(sys.argv[1])
    primary = (root / "raw/gpt-primary.bin").read_bytes()
    backup = (root / "raw/gpt-backup.bin").read_bytes()
    sysfs = sysfs_values(root / "sysfs/sdf17-and-parent.txt")
    SECTOR = int(sysfs.get("parent-logical-block-size", "4096").split()[0])
    uevents = (root / "sysfs/all-block-uevent.txt").read_text(errors="replace")

    ph = parse_header(primary, SECTOR)
    # The backup capture starts 34 sectors before the disk end; its header is
    # the last sector.
    bh = parse_header(backup, 33 * SECTOR)

    if ph["disk_guid"] != bh["disk_guid"]:
        raise SystemExit("primary/backup disk GUID mismatch")
    if ph["num_entries"] != bh["num_entries"] or ph["entry_size"] != bh["entry_size"]:
        raise SystemExit("primary/backup entry geometry mismatch")

    pe = parse_entries(primary, ph)
    # Backup entries are immediately before the backup header.  Convert the
    # header's absolute entry LBA to this last-34-sector capture.
    disk_size = bh["current_lba"] + 1
    capture_start = disk_size - 34
    bh_rel = dict(bh)
    bh_rel["entries_lba"] = bh["entries_lba"] - capture_start
    be = parse_entries(backup, bh_rel)

    blocks = uevent_blocks(uevents)
    u = blocks.get("sdf17", {})
    uevent_matches = 1 if u.get("PARTNAME") == "oplusreserve5" else 0
    partn = int(u.get("PARTN", "0") or "0")
    start = int(sysfs.get("start", "-1"))
    size = int(sysfs.get("size", "-1"))
    exact = size == 131072
    mult = SECTOR // 512
    start_lba512 = start // mult
    size_lba512 = size // mult
    # OPPO kernels expose GPT name "opporeserve5" as PARTNAME
    # "oplusreserve5" (and oplusreserve1..4 similarly).  Bind by PARTN and
    # geometry; record the raw GPT name instead of requiring the alias.
    part = next((e for e in pe if e["index"] == partn), None)
    name_ok = part is not None and part["name"] in ("opporeserve5", "oplusreserve5")
    backup_part = next((e for e in be if e["index"] == partn), None)
    backup_ok = backup_part is not None and backup_part == part
    ok = (
        uevent_matches == 1 and partn > 0 and part is not None and name_ok
        and part["first_lba"] == start_lba512
        and part["last_lba"] - part["first_lba"] + 1 == size_lba512
        and exact and backup_ok
    )

    result = {
        "valid": bool(ok),
        "sysfs": {"start": start, "size": size, "exact_64mib": exact,
                  "logical_block_size": SECTOR,
                  "start_lba_in_logical_sectors": start_lba512,
                  "size_in_logical_sectors": size_lba512},
        "uevent": {"partname_oplusreserve5": uevent_matches,
                    "partn": partn, "devname": u.get("DEVNAME"),
                    "major_minor": "%s:%s" % (u.get("MAJOR"), u.get("MINOR"))},
        "primary_header": ph,
        "backup_header": bh,
        "primary_match": part,
        "backup_match": backup_part,
        "gpt_name_alias": {"gpt": part["name"] if part else None,
                           "kernel_partname": u.get("PARTNAME")},
        "partition_count": len(pe),
    }
    print(json.dumps(result, indent=2, ensure_ascii=False))
    if not ok:
        raise SystemExit(2)


if __name__ == "__main__":
    main()
