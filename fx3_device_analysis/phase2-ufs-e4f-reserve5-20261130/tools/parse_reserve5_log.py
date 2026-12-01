#!/usr/bin/env python3
"""Host parser for the E4f oplusreserve5 tail log.

The parser is read-only for input images.  It accepts either a complete 64 MiB
reserve5 image (default tail offset 62 MiB) or an extracted 2 MiB tail file.
"""
import argparse
import json
import subprocess
import struct
import sys
import tempfile
import zlib
from pathlib import Path

MAGIC_HEADER = b"FX3E4LG1"
MAGIC_BLOCK = b"FX3BLK01"
VERSION = 1
BLOCK_SIZE = 4096
BLOCK_COUNT = 511
SUPPORTED_BLOCK_COUNTS = (510, 511)
TAIL_LEN = 2 * 1024 * 1024
DEFAULT_TAIL_OFFSET = 62 * 1024 * 1024
RESERVE_SIZE = 64 * 1024 * 1024
PAYLOAD_OFF = 64
PAYLOAD_CAP = BLOCK_SIZE - PAYLOAD_OFF
COMMIT = 0xC0FFEE01
HEADER_STRUCT = struct.Struct("<8sIIIIQQQQII")
BLOCK_STRUCT = struct.Struct("<8sQIIIIIIQQII")
RECORD_STRUCT = struct.Struct("<QII")

FLAG_NAMES = {
    1: "truncated",
    2: "control",
    4: "error",
    8: "seqgap",
}


def crc32(data):
    return zlib.crc32(data) & 0xffffffff


def u32le(data, off):
    return struct.unpack_from("<I", data, off)[0]


def parse_header(block):
    if len(block) != BLOCK_SIZE:
        raise ValueError("header block length is not 4096")
    magic, version, block_size, block_count, head, total_seq, lost, boot_magic, blocks_written, hcrc, reserved = HEADER_STRUCT.unpack_from(block, 0)
    errors = []
    if magic != MAGIC_HEADER:
        errors.append("bad header magic")
    if version != VERSION:
        errors.append(f"unsupported header version {version}")
    if block_size != BLOCK_SIZE:
        errors.append(f"bad block_size {block_size}")
    if block_count not in SUPPORTED_BLOCK_COUNTS:
        errors.append(f"bad block_count {block_count}")
    if head >= BLOCK_COUNT:
        errors.append(f"head out of range {head}")
    expected_head = blocks_written % block_count if block_count else 0
    if head != expected_head:
        errors.append(f"head/blocks_written mismatch: head={head} expected={expected_head}")
    if blocks_written and total_seq == 0:
        errors.append("blocks_written is nonzero but total_seq is zero")
    if not blocks_written and (head != 0 or total_seq != 0):
        errors.append("empty header has nonzero head or total_seq")
    if crc32(block[:56]) != hcrc:
        errors.append("header crc mismatch")
    if reserved != 0:
        errors.append("header reserved word nonzero")
    return {
        "magic": magic.decode("ascii", "replace"),
        "version": version,
        "block_size": block_size,
        "block_count": block_count,
        "head": head,
        "total_seq": total_seq,
        "lost": lost,
        "boot_magic": boot_magic,
        "boot_magic_hex": f"0x{boot_magic:016x}",
        "blocks_written": blocks_written,
        "crc": hcrc,
        "crc_ok": crc32(block[:56]) == hcrc,
        "reserved": reserved,
        "errors": errors,
    }


def parse_block(block, index):
    magic, first_seq, record_count, payload_len, payload_crc, commit, block_index, flags, boot_magic, write_seq, hcrc, reserved = BLOCK_STRUCT.unpack_from(block, 0)
    errors = []
    records = []
    if magic != MAGIC_BLOCK:
        errors.append("bad block magic")
    if block_index != index:
        errors.append(f"block index mismatch header={block_index} physical={index}")
    if payload_len > PAYLOAD_CAP:
        errors.append(f"payload_len out of range {payload_len}")
    elif crc32(block[PAYLOAD_OFF:PAYLOAD_OFF + payload_len]) != payload_crc:
        errors.append("payload crc mismatch")
    if commit != COMMIT:
        errors.append(f"bad commit word 0x{commit:08x}")
    if crc32(block[:56]) != hcrc:
        errors.append("block header crc mismatch")
    if reserved != 0:
        errors.append("block reserved word nonzero")
    payload = block[PAYLOAD_OFF:PAYLOAD_OFF + min(payload_len, PAYLOAD_CAP)]
    pos = 0
    while pos + RECORD_STRUCT.size <= len(payload):
        seq, rflag, rlen = RECORD_STRUCT.unpack_from(payload, pos)
        pos += RECORD_STRUCT.size
        if pos + rlen > len(payload):
            errors.append(f"record at payload+{pos - RECORD_STRUCT.size} overruns payload")
            break
        raw = payload[pos:pos + rlen]
        pos += rlen
        records.append({
            "seq": seq,
            "flags": rflag,
            "flag_names": [name for bit, name in FLAG_NAMES.items() if rflag & bit],
            "len": rlen,
            "raw": raw,
        })
    if pos != payload_len:
        errors.append(f"payload parse ended at {pos}, expected {payload_len}")
    if len(records) != record_count:
        errors.append(f"record_count mismatch header={record_count} parsed={len(records)}")
    return {
        "physical_index": index,
        "first_seq": first_seq,
        "record_count": record_count,
        "payload_len": payload_len,
        "payload_crc": payload_crc,
        "commit": commit,
        "commit_ok": commit == COMMIT,
        "block_index": block_index,
        "flags": flags,
        "boot_magic": boot_magic,
        "write_seq": write_seq,
        "header_crc": hcrc,
        "header_crc_ok": crc32(block[:56]) == hcrc,
        "records": records,
        "parsed_record_count": len(records),
        "record_count_ok": len(records) == record_count,
        "errors": errors,
        "all_zero": not any(block),
    }


def extract_tail(data, offset, length):
    if length != TAIL_LEN:
        raise ValueError("only the fixed 2 MiB E4f tail format is supported")
    if offset < 0 or offset + length > len(data):
        raise ValueError(f"tail range [{offset},{offset + length}) outside input length {len(data)}")
    return data[offset:offset + length]


def parse_tail(tail):
    if len(tail) != TAIL_LEN:
        raise ValueError(f"tail length {len(tail)} != {TAIL_LEN}")
    errors = []
    header = parse_header(tail[:BLOCK_SIZE])
    errors.extend("header: " + x for x in header["errors"])
    block_count = header["block_count"]
    blocks = []
    for i in range(block_count):
        off = BLOCK_SIZE + i * BLOCK_SIZE
        b = parse_block(tail[off:off + BLOCK_SIZE], i)
        blocks.append(b)
    marker_page = tail[-BLOCK_SIZE:].startswith(b"FX3MKR01")
    current = [b for b in blocks if not b["all_zero"] and b["boot_magic"] == header["boot_magic"]]
    valid = [b for b in current if not b["errors"]]
    invalid_current = [b for b in current if b["errors"]]
    ordered = sorted(valid, key=lambda b: (b["write_seq"], b["physical_index"]))
    records = []
    block_errors = []
    blocks_written = header["blocks_written"]
    expected_current_count = min(blocks_written, block_count)
    if len(current) != expected_current_count:
        block_errors.append(
            f"current block count {len(current)} inconsistent with blocks_written {blocks_written} "
            f"(expected {expected_current_count})"
        )
    current_write_seqs = []
    for b in current:
        write_seq = b["write_seq"]
        current_write_seqs.append(write_seq)
        if write_seq == 0 or write_seq > blocks_written:
            block_errors.append(
                f"block {b['physical_index']}: write_seq {write_seq} outside committed range 1..{blocks_written}"
            )
        elif b["physical_index"] != (write_seq - 1) % block_count:
            block_errors.append(
                f"block {b['physical_index']}: physical index inconsistent with write_seq {write_seq}"
            )
    if len(current_write_seqs) != len(set(current_write_seqs)):
        block_errors.append("duplicate current block write_seq values")
    expected_write_seqs = set(range(max(1, blocks_written - block_count + 1), blocks_written + 1))
    if set(current_write_seqs) != expected_write_seqs:
        block_errors.append("current block write_seq set inconsistent with blocks_written/head")
    for b in ordered:
        if b["first_seq"] != (b["records"][0]["seq"] if b["records"] else b["first_seq"]):
            block_errors.append(f"block {b['physical_index']}: first_seq does not match first record")
        for rec in b["records"]:
            item = dict(rec)
            item["block_index"] = b["physical_index"]
            item["block_write_seq"] = b["write_seq"]
            records.append(item)
    seq_gaps = []
    prev = None
    for rec in records:
        seq = rec["seq"]
        if prev is not None:
            if seq <= prev:
                seq_gaps.append({"type": "non_monotonic", "previous": prev, "seq": seq})
            elif seq != prev + 1:
                seq_gaps.append({"type": "gap", "previous": prev, "seq": seq, "missing": seq - prev - 1})
        prev = seq
    for b in invalid_current:
        block_errors.append(f"block {b['physical_index']}: " + "; ".join(b["errors"]))
    max_record_seq = max((r["seq"] for r in records), default=0)
    if max_record_seq > header["total_seq"]:
        block_errors.append(
            f"record seq {max_record_seq} exceeds header total_seq {header['total_seq']}"
        )
    gap_missing = sum(g.get("missing", 0) for g in seq_gaps)
    loss_summary = {
        "lost_count": header["lost"],
        "seq_gap_count": len(seq_gaps),
        "seq_gap_missing_records": gap_missing,
        "non_monotonic_count": sum(g["type"] == "non_monotonic" for g in seq_gaps),
    }
    stale_blocks = [b["physical_index"] for b in blocks if not b["all_zero"] and b["boot_magic"] != header["boot_magic"]]
    report = {
        "format": "FX3E4LG1",
        "tail_length": len(tail),
        "header": header,
        "marker_page": marker_page,
        "block_summary": {
            "physical_blocks": BLOCK_COUNT,
            "current_boot_blocks": len(current),
            "valid_current_blocks": len(valid),
            "invalid_current_blocks": len(invalid_current),
            "stale_or_foreign_blocks": stale_blocks,
        },
        "records": {
            "count": len(records),
            "first_seq": records[0]["seq"] if records else None,
            "last_seq": records[-1]["seq"] if records else None,
            "seq_gaps": seq_gaps,
        },
        "loss_summary": loss_summary,
        "block_errors": block_errors,
        "errors": errors,
        "valid": not errors and not block_errors,
    }
    return report, records, blocks


def decode_text(raw):
    return raw.decode("utf-8", "replace")


def write_outputs(report, records, outdir, input_name):
    outdir.mkdir(parents=True, exist_ok=True)
    jsonl = outdir / "reserve5-records.jsonl"
    txt = outdir / "reserve5-log.txt"
    rep = outdir / "reserve5-parse-report.json"
    with jsonl.open("w", encoding="utf-8") as f:
        for rec in records:
            row = {k: v for k, v in rec.items() if k != "raw"}
            row["text"] = decode_text(rec["raw"])
            f.write(json.dumps(row, sort_keys=True) + "\n")
    with txt.open("w", encoding="utf-8", errors="replace") as f:
        f.write(f"# source={input_name}\n")
        loss = report["loss_summary"]
        f.write(
            f"# boot_magic={report['header']['boot_magic_hex']} records={len(records)} "
            f"lost={loss['lost_count']} seq_gap_count={loss['seq_gap_count']} "
            f"seq_gap_missing={loss['seq_gap_missing_records']} valid={report['valid']}\n"
        )
        for rec in records:
            text = decode_text(rec["raw"])
            f.write(text)
            if not text.endswith("\n"):
                f.write("\n")
    public_report = dict(report)
    public_report["outputs"] = {
        "records_jsonl": str(jsonl),
        "text_log": str(txt),
        "parse_report": str(rep),
    }
    rep.write_text(json.dumps(public_report, indent=2, sort_keys=True) + "\n")
    return public_report


def put32(buf, off, val):
    struct.pack_into("<I", buf, off, val)


def put64(buf, off, val):
    struct.pack_into("<Q", buf, off, val)


def synthetic_block(records, index, boot_magic, write_seq):
    block = bytearray(BLOCK_SIZE)
    payload = bytearray()
    first_seq = records[0][0] if records else 0
    for seq, flags, raw in records:
        payload += RECORD_STRUCT.pack(seq, flags, len(raw)) + raw
    if len(payload) > PAYLOAD_CAP:
        raise ValueError("synthetic payload too large")
    block[0:8] = MAGIC_BLOCK
    put64(block, 8, first_seq)
    put32(block, 16, len(records))
    put32(block, 20, len(payload))
    put32(block, 24, crc32(payload))
    put32(block, 28, COMMIT)
    put32(block, 32, index)
    put32(block, 36, 0)
    put64(block, 40, boot_magic)
    put64(block, 48, write_seq)
    put32(block, 56, crc32(block[:56]))
    block[PAYLOAD_OFF:PAYLOAD_OFF + len(payload)] = payload
    return bytes(block)


def synthetic_tail(record_groups, boot_magic=0x123456789ABCDEF0, head=None, total_seq=None, lost=0):
    tail = bytearray(TAIL_LEN)
    written = len(record_groups)
    for i, records in enumerate(record_groups):
        block = synthetic_block(records, i, boot_magic, i + 1)
        off = BLOCK_SIZE + i * BLOCK_SIZE
        tail[off:off + BLOCK_SIZE] = block
    hdr = bytearray(BLOCK_SIZE)
    hdr[0:8] = MAGIC_HEADER
    put32(hdr, 8, VERSION)
    put32(hdr, 12, BLOCK_SIZE)
    put32(hdr, 16, BLOCK_COUNT)
    put32(hdr, 20, written % BLOCK_COUNT if head is None else head)
    put64(hdr, 24, max((r[0] for group in record_groups for r in group), default=0) if total_seq is None else total_seq)
    put64(hdr, 32, lost)
    put64(hdr, 40, boot_magic)
    put64(hdr, 48, written)
    put32(hdr, 56, crc32(hdr[:56]))
    tail[:BLOCK_SIZE] = hdr
    return bytes(tail)


def run_self_test():
    results = []
    def check(name, cond, detail=""):
        results.append({"name": name, "ok": bool(cond), "detail": detail})
        return cond

    raw1 = b"6,100,123456,-;synthetic kernel line\n"
    raw2 = b"4,101,123557,c; continuation fragment\n"
    ctl = b"FX3E4L EV=LOGGER_READY ERR=0 OFF=0x0 AUX=4194304\n"
    groups = [[(1, 0, raw1), (2, 0, raw2), (3, 2, ctl)]]
    tail = synthetic_tail(groups)
    report, records, _ = parse_tail(tail)
    check("synthetic_valid", report["valid"] and len(records) == 3 and records[0]["raw"] == raw1 and records[1]["raw"] == raw2)
    check("synthetic_crc_commit", report["block_summary"]["valid_current_blocks"] == 1)

    gap_groups = [[(1, 0, raw1), (2, 0, raw2), (4, 0, b"6,103,123999,-;after gap\n")]]
    gap_report, gap_records, _ = parse_tail(synthetic_tail(gap_groups, total_seq=4, lost=1))
    gaps = gap_report["records"]["seq_gaps"]
    check("seq_gap_detected", bool(gaps and gaps[0]["type"] == "gap" and gaps[0]["missing"] == 1), json.dumps(gaps))
    check("loss_summary_counts", gap_report["loss_summary"] == {
        "lost_count": 1, "seq_gap_count": 1, "seq_gap_missing_records": 1,
        "non_monotonic_count": 0,
    }, json.dumps(gap_report["loss_summary"], sort_keys=True))

    bad_head = bytearray(tail)
    put32(bad_head, 20, 0)
    put32(bad_head, 56, crc32(bad_head[:56]))
    bad_head_report, _, _ = parse_tail(bytes(bad_head))
    check("header_head_consistency", not bad_head_report["valid"] and
          any("head/blocks_written" in e for e in bad_head_report["errors"]))

    bad_blocks_written = bytearray(tail)
    put32(bad_blocks_written, 20, 2)
    put64(bad_blocks_written, 48, 2)
    put32(bad_blocks_written, 56, crc32(bad_blocks_written[:56]))
    bad_blocks_report, _, _ = parse_tail(bytes(bad_blocks_written))
    check("header_blocks_written_consistency", not bad_blocks_report["valid"] and
          any("blocks_written" in e for e in bad_blocks_report["block_errors"]))

    bad_total_seq = bytearray(tail)
    put64(bad_total_seq, 24, 2)
    put32(bad_total_seq, 56, crc32(bad_total_seq[:56]))
    bad_total_report, _, _ = parse_tail(bytes(bad_total_seq))
    check("header_total_seq_consistency", not bad_total_report["valid"] and
          any("exceeds header total_seq" in e for e in bad_total_report["block_errors"]))

    bad = bytearray(tail)
    bad[BLOCK_SIZE + PAYLOAD_OFF + 20] ^= 0x5A
    bad_report, _, _ = parse_tail(bytes(bad))
    check("corrupt_payload_detected", not bad_report["valid"] and bad_report["block_errors"])

    bad2 = bytearray(tail)
    bad2[56] ^= 1
    bad2_report, _, _ = parse_tail(bytes(bad2))
    check("corrupt_header_crc_detected", not bad2_report["valid"] and bad2_report["errors"])

    bad3 = bytearray(tail)
    struct.pack_into("<I", bad3, BLOCK_SIZE + 28, 0)
    # Recompute the block header CRC so commit, rather than CRC, is the failing field.
    struct.pack_into("<I", bad3, BLOCK_SIZE + 56, crc32(bad3[BLOCK_SIZE:BLOCK_SIZE + 56]))
    bad3_report, _, _ = parse_tail(bytes(bad3))
    check("bad_commit_detected", not bad3_report["valid"] and any("commit" in x for x in bad3_report["block_errors"]))

    with tempfile.TemporaryDirectory(prefix="e4f-parser-cli-") as td:
        root = Path(td)
        gap_tail = synthetic_tail(gap_groups, total_seq=4, lost=1)
        fixture = root / "tail.bin"
        fixture.write_bytes(gap_tail)
        outdir = root / "parsed"
        proc = subprocess.run(
            [sys.executable, str(Path(__file__).resolve()), str(fixture), "-o", str(outdir)],
            capture_output=True, text=True,
        )
        try:
            cli = json.loads(proc.stdout)
            saved = json.loads((outdir / "reserve5-parse-report.json").read_text())
            cli_ok = (proc.returncode == 0 and cli["lost_count"] == 1 and
                      cli["seq_gap_count"] == 1 and cli["seq_gap_missing_records"] == 1 and
                      saved["loss_summary"] == cli["loss_summary"])
        except Exception:
            cli_ok = False
            cli = {"stdout": proc.stdout, "stderr": proc.stderr, "returncode": proc.returncode}
        check("cli_and_json_surface_loss_counts", cli_ok, json.dumps(cli, sort_keys=True))

    ok = all(r["ok"] for r in results)
    print(json.dumps({"self_test_ok": ok, "checks": results}, indent=2, sort_keys=True))
    return 0 if ok else 1


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("input", nargs="?", help="64 MiB reserve5 image or extracted 2 MiB tail")
    ap.add_argument("-o", "--outdir", help="output directory")
    ap.add_argument("--offset", type=lambda x: int(x, 0), default=None, help="tail offset in input (default: 62 MiB for full image, 0 for 2 MiB input)")
    ap.add_argument("--length", type=lambda x: int(x, 0), default=TAIL_LEN, help="tail length; fixed format requires 2 MiB")
    ap.add_argument("--self-test", action="store_true", help="run synthetic format tests and exit")
    args = ap.parse_args(argv)
    if args.self_test:
        return run_self_test()
    if not args.input:
        ap.error("input is required unless --self-test is used")
    src = Path(args.input)
    data = src.read_bytes()
    offset = args.offset
    if offset is None:
        offset = 0 if len(data) == TAIL_LEN else DEFAULT_TAIL_OFFSET
    try:
        tail = extract_tail(data, offset, args.length)
        report, records, _blocks = parse_tail(tail)
    except Exception as exc:
        print(json.dumps({"valid": False, "error": str(exc)}, indent=2, sort_keys=True))
        return 2
    outdir = Path(args.outdir) if args.outdir else src.parent / (src.name + ".parsed")
    public = write_outputs(report, records, outdir, str(src))
    print(json.dumps({
        "input": str(src),
        "offset": offset,
        "valid": public["valid"],
        "boot_magic": public["header"]["boot_magic_hex"],
        "records": public["records"]["count"],
        "valid_current_blocks": public["block_summary"]["valid_current_blocks"],
        "seq_gaps": public["records"]["seq_gaps"],
        "lost_count": public["loss_summary"]["lost_count"],
        "seq_gap_count": public["loss_summary"]["seq_gap_count"],
        "seq_gap_missing_records": public["loss_summary"]["seq_gap_missing_records"],
        "loss_summary": public["loss_summary"],
        "errors": public["errors"] + public["block_errors"],
        "outdir": str(outdir),
    }, indent=2, sort_keys=True))
    return 0 if public["valid"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
