#!/usr/bin/env python3
"""Parse the v2.6 oplusreserve5 tail (main ring + bounded checkpoint ring +
independent heartbeat) and the legacy E4f/E5 510/511-block tails.

Layout when the header block_count is 445:
  page 0            FX3E4LG1 main-ring header
  pages 1..445      main ring data blocks
  pages 446..509    FX3CKP01 checkpoint slots (64)
  page 510          FX3HBT01 independent logger heartbeat
  page 511          FX3MKR01 marker page

The parser is read-only.  A 64 MiB reserve image uses the fixed 62 MiB tail;
a 2 MiB extracted tail is also accepted.
"""
import argparse
import json
import re
import struct
import sys
import zlib
from pathlib import Path

MAGIC_HEADER = b"FX3E4LG1"
MAGIC_BLOCK = b"FX3BLK01"
MAGIC_EVN = b"FX3EVN01"
MAGIC_CKP = b"FX3CKP01"
MAGIC_HB = b"FX3HBT01"
MAGIC_MARKER = b"FX3MKR01"
VERSION = 1
BLOCK_SIZE = 4096
TAIL_LEN = 2 * 1024 * 1024
TAIL_OFFSET = 62 * 1024 * 1024
RESERVE_SIZE = 64 * 1024 * 1024
PAYLOAD_OFF = 64
PAYLOAD_CAP = BLOCK_SIZE - PAYLOAD_OFF
COMMIT = 0xC0FFEE01
EVN_DATA_OFF = 56
EVN_DATA_CAP = BLOCK_SIZE - EVN_DATA_OFF
EVN_HDR_CRC_LEN = 48
EVN_SLOT_COUNT_V212 = 24
EVN_FIRST_BLOCK_V212 = 422
EVN_SLOT_COUNT_V213 = 32
EVN_FIRST_BLOCK_V213 = 414
EVN_SLOT_COUNT_V214 = 37
EVN_FIRST_BLOCK_V214 = 409
EVN_SLOT_COUNT = 64
EVN_FIRST_BLOCK = 382
WD_FIRST_BLOCK = 377
WD_FIRST_SLOT = 64
WD_NAMES = ("ARMED", "CANCELLED", "DEADLINE", "RESET_REQUEST", "RESET_RETURN")
WD_TOKEN = re.compile(r"(?:^| )run_token=([a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12})(?: |$)")
EVN_SLOT_NAMES = (
    "phase_outer_populate_enter",
    "phase_outer_populate_return",
    "populate_return",
    "q6core_nested_populate_return",
    "phase_bolero_held",
    "phase_gate_armed",
    "phase_release_deferred",
    "phase_release_requested",
    "phase_release_done",
    "phase_gate_open",
    "phase_bolero_queue",
    "phase_bolero_entry",
    "phase_bolero_return",
    "phase_populate_done",
    "phase_macro_registered_id0",
    "phase_macro_registered_id1",
    "phase_macro_registered_id2",
    "phase_macro_registered_id3",
    "phase_swr_clock_req_enter",
    "phase_swr_clock_req_return",
    "phase_swr_first_reg_access_enter",
    "phase_swr_first_reg_access_return",
    "phase_swr_ahb_status",
    "phase_stall_or_probe_error",
    "phase_bolero_codec_reg_enter",
    "phase_bolero_ver_read_enter",
    "phase_macro_init_enter_id0",
    "phase_macro_init_enter_id1",
    "phase_macro_init_enter_id2",
    "phase_macro_init_enter_id3",
    "phase_bolero_audio_vote_enter",
    "phase_swr_clk_guard",
    "phase_clock_first_request",
    "phase_component_reg_pre",
    "phase_soc_codec_probe_entry",
    "phase_regmap_init_done",
    "phase_component_reg_post",
    "phase_child_work_entry_tx",
    "phase_child_work_return_tx",
    "phase_child_work_entry_rx",
    "phase_child_work_return_rx",
    "phase_child_work_entry_wsa",
    "phase_child_work_return_wsa",
    "phase_child_create_tx_swr_ctrl",
    "phase_child_created_tx_swr_ctrl",
    "phase_child_create_rx_swr_ctrl",
    "phase_child_created_rx_swr_ctrl",
    "phase_child_create_wsa_swr_ctrl",
    "phase_child_created_wsa_swr_ctrl",
    "phase_swrm_probe_enter_tx",
    "phase_swrm_probe_exit_tx",
    "phase_swrm_probe_enter_rx",
    "phase_swrm_probe_exit_rx",
    "phase_swrm_probe_enter_wsa",
    "phase_swrm_probe_exit_wsa",
    "phase_wcd938x_probe_enter",
    "phase_wcd938x_probe_exit",
    "phase_wcd938x_bind_enter",
    "phase_wcd938x_bind_exit",
    "phase_child_work_stall",
    "phase_swr_clock_req_wsa_enter",
    "phase_swr_clock_req_wsa_return",
    "phase_swr_first_reg_wsa_enter",
    "phase_swr_first_reg_wsa_return",
)
CKP_DATA_OFF = 48
CKP_DATA_CAP = BLOCK_SIZE - CKP_DATA_OFF
CKP_HDR_CRC_LEN = 44
CKP_HB_HDR_LEN = 96
CKP_HB_DATA_OFF = 104
CKP_HB_DATA_CAP = BLOCK_SIZE - CKP_HB_DATA_OFF
SUPPORTED_BLOCK_COUNTS = (376, 381, 408, 413, 421, 445, 510, 511)
V216_BLOCK_COUNT = 376
V215_BLOCK_COUNT = 381
V214_BLOCK_COUNT = 408
V213_BLOCK_COUNT = 413
V212_BLOCK_COUNT = 421
V26_BLOCK_COUNT = 445
CKP_SLOT_COUNT = 64
CKP_FIRST_BLOCK = 1 + V26_BLOCK_COUNT
CKP_HB_BLOCK = CKP_FIRST_BLOCK + CKP_SLOT_COUNT
HEADER_STRUCT = struct.Struct("<8sIIIIQQQQII")
BLOCK_STRUCT = struct.Struct("<8sQIIIIIIQQII")
RECORD_STRUCT = struct.Struct("<QII")


def crc32(data):
    return zlib.crc32(data) & 0xFFFFFFFF


def u32le(data, off):
    return struct.unpack_from("<I", data, off)[0]


def u64le(data, off):
    return struct.unpack_from("<Q", data, off)[0]


def text(raw):
    return raw.decode("utf-8", "replace")


def parse_header(block):
    (magic, version, block_size, block_count, head, total_seq, lost,
     boot_magic, blocks_written, hcrc, reserved) = HEADER_STRUCT.unpack_from(block, 0)
    errors = []
    if magic != MAGIC_HEADER:
        errors.append("bad header magic")
    if version != VERSION:
        errors.append(f"unsupported header version {version}")
    if block_size != BLOCK_SIZE:
        errors.append(f"bad block_size {block_size}")
    if block_count not in SUPPORTED_BLOCK_COUNTS:
        errors.append(f"bad block_count {block_count}")
    if block_count and head >= block_count:
        errors.append(f"head out of range {head}")
    if block_count and head != blocks_written % block_count:
        errors.append(f"head/blocks_written mismatch: head={head} "
                      f"expected={blocks_written % block_count}")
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
        "crc_ok": crc32(block[:56]) == hcrc,
        "reserved": reserved,
        "errors": errors,
    }


def parse_block(block, index):
    (magic, first_seq, record_count, payload_len, payload_crc, commit,
     block_index, flags, boot_magic, write_seq, hcrc, reserved) = \
        BLOCK_STRUCT.unpack_from(block, 0)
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
        records.append({"seq": seq, "flags": rflag, "len": rlen,
                        "raw": payload[pos:pos + rlen]})
        pos += rlen
    return {
        "physical_index": index,
        "first_seq": first_seq,
        "record_count": record_count,
        "payload_len": payload_len,
        "commit_ok": commit == COMMIT,
        "block_index": block_index,
        "flags": flags,
        "boot_magic": boot_magic,
        "write_seq": write_seq,
        "header_crc_ok": crc32(block[:56]) == hcrc,
        "records": records,
        "errors": errors,
        "all_zero": not any(block),
    }


def parse_durable_event(page, slot, boot_magic):
    name = EVN_SLOT_NAMES[slot] if slot < len(EVN_SLOT_NAMES) else f"slot_{slot}"
    if not any(page):
        return {"slot": slot, "name": name, "state": "empty"}
    if page[:8] != MAGIC_EVN:
        return {"slot": slot, "name": name, "state": "empty"}
    version = u32le(page, 8)
    seq = u32le(page, 12)
    page_boot = u64le(page, 16)
    t_ms = u64le(page, 24)
    slot_id = u32le(page, 32)
    length = u32le(page, 36)
    flags = u32le(page, 40)
    data_crc = u32le(page, 44)
    hdr_crc = u32le(page, 48)
    reserved = u32le(page, 52)
    out = {"slot": slot, "name": name, "state": "valid", "version": version,
           "seq": seq, "boot_magic": page_boot,
           "boot_magic_hex": f"0x{page_boot:016x}", "t_ms": t_ms,
           "slot_id": slot_id, "len": length, "flags": flags}
    if version != 1:
        out["state"] = "invalid"
        out["error"] = f"bad version {version}"
    elif boot_magic is not None and page_boot != boot_magic:
        out["state"] = "foreign_boot"
    elif slot_id != slot:
        out["state"] = "invalid"
        out["error"] = f"slot_id {slot_id} != physical {slot}"
    elif reserved != 0:
        out["state"] = "invalid"
        out["error"] = f"reserved word nonzero {reserved}"
    elif length > EVN_DATA_CAP:
        out["state"] = "invalid"
        out["error"] = f"len {length} > cap {EVN_DATA_CAP}"
    elif crc32(page[:EVN_HDR_CRC_LEN]) != hdr_crc:
        out["state"] = "torn"
        out["error"] = "durable event header crc mismatch"
    elif crc32(page[EVN_DATA_OFF:EVN_DATA_OFF + length]) != data_crc:
        out["state"] = "torn"
        out["error"] = "durable event data crc mismatch"
    else:
        out["text"] = text(page[EVN_DATA_OFF:EVN_DATA_OFF + length])
    return out


def parse_watchdog_events(tail, header):
    pages = []
    for i, name in enumerate(WD_NAMES):
        off = (WD_FIRST_BLOCK + i) * BLOCK_SIZE
        # The writer also works if the audio logger never wrote its header.
        # Validate each page independently and expose the relationship to the
        # main boot. The caller must still match the pre-reset run token.
        event = parse_durable_event(tail[off:off + BLOCK_SIZE], WD_FIRST_SLOT + i, None)
        event["name"] = name
        if event["state"] == "valid":
            line = event["text"]
            token = WD_TOKEN.search(line)
            if not token or not line.startswith(f"FX3WD state={name} "):
                event.update(state="invalid", error="missing watchdog state or run token")
            else:
                event["run_token"] = token.group(1)
                event["main_boot_match"] = (
                    not header["errors"] and header["block_count"] == V216_BLOCK_COUNT
                    and event["boot_magic"] == header["boot_magic"]
                )
        pages.append(event)
    return pages


def parse_checkpoint(page, slot, boot_magic):
    if not any(page):
        return {"slot": slot, "state": "empty"}
    if page[:8] != MAGIC_CKP:
        return {"slot": slot, "state": "empty"}
    version = u32le(page, 8)
    seq = u32le(page, 12)
    page_boot = u64le(page, 16)
    t_ms = u64le(page, 24)
    length = u32le(page, 32)
    flags = u32le(page, 36)
    data_crc = u32le(page, 40)
    hdr_crc = u32le(page, 44)
    out = {"slot": slot, "state": "valid", "version": version, "seq": seq,
           "boot_magic": page_boot, "boot_magic_hex": f"0x{page_boot:016x}",
           "t_ms": t_ms, "len": length, "flags": flags}
    if version != 1:
        out["state"] = "invalid"
        out["error"] = f"bad version {version}"
    elif page_boot != boot_magic:
        out["state"] = "foreign_boot"
    elif length > CKP_DATA_CAP:
        out["state"] = "invalid"
        out["error"] = f"len {length} > cap {CKP_DATA_CAP}"
    elif crc32(page[:CKP_HDR_CRC_LEN]) != hdr_crc:
        out["state"] = "torn"
        out["error"] = "checkpoint header crc mismatch"
    elif crc32(page[CKP_DATA_OFF:CKP_DATA_OFF + length]) != data_crc:
        out["state"] = "torn"
        out["error"] = "checkpoint data crc mismatch"
    else:
        out["text"] = text(page[CKP_DATA_OFF:CKP_DATA_OFF + length])
    return out


def parse_heartbeat(page, boot_magic):
    if page[:8] != MAGIC_HB:
        return {"state": "absent"}
    version = u32le(page, 8)
    seq = u32le(page, 12)
    page_boot = u64le(page, 16)
    length = u32le(page, 88)
    hdr_crc = u32le(page, 96)
    data_crc = u32le(page, 100)
    out = {
        "state": "valid", "version": version, "seq": seq,
        "boot_magic": page_boot, "boot_magic_hex": f"0x{page_boot:016x}",
        "t_ms": u64le(page, 24),
        "mem_next_seq": u64le(page, 32),
        "disk_next_seq": u64le(page, 40),
        "blocks_written": u64le(page, 48),
        "lost_count": u64le(page, 56),
        "ram_evicted": u64le(page, 64),
        "ckp_seq": u32le(page, 72),
        "ckp_write_errors": u32le(page, 76),
        "kmsg_write_errors": u64le(page, 80),
        "len": length,
        "disk_frozen": u32le(page, 92),
    }
    if version != 1:
        out.update(state="invalid", error=f"bad version {version}")
    elif page_boot != boot_magic:
        out.update(state="foreign_boot")
    elif length > CKP_HB_DATA_CAP:
        out.update(state="invalid", error=f"len {length} > cap {CKP_HB_DATA_CAP}")
    elif crc32(page[:CKP_HB_HDR_LEN]) != hdr_crc:
        out.update(state="torn", error="heartbeat header crc mismatch")
    elif crc32(page[CKP_HB_DATA_OFF:CKP_HB_DATA_OFF + length]) != data_crc:
        out.update(state="torn", error="heartbeat data crc mismatch")
    else:
        out["text"] = text(page[CKP_HB_DATA_OFF:CKP_HB_DATA_OFF + length])
    return out


def parse_marker(tail):
    page = tail[-BLOCK_SIZE:]
    if page[:8] != MAGIC_MARKER:
        return {"state": "absent"}
    length = u32le(page, 12)
    if length > BLOCK_SIZE - 16:
        return {"state": "invalid", "error": f"len {length}"}
    return {"state": "valid", "seq": u32le(page, 8), "len": length,
            "text": text(page[16:16 + length])}


def parse_tail(tail):
    if len(tail) != TAIL_LEN:
        raise ValueError("tail must be exactly 2 MiB")
    header = parse_header(tail[:BLOCK_SIZE])
    errors = ["header: " + e for e in header["errors"]]
    block_count = header["block_count"]
    blocks = [parse_block(tail[BLOCK_SIZE + i * BLOCK_SIZE:BLOCK_SIZE + (i + 1) * BLOCK_SIZE], i)
              for i in range(block_count)]
    current = [b for b in blocks if not b["all_zero"] and
               b["boot_magic"] == header["boot_magic"]]
    valid = [b for b in current if not b["errors"]]
    ordered = sorted(valid, key=lambda b: b["write_seq"])
    records = []
    block_errors = []
    for b in ordered:
        for rec in b["records"]:
            item = dict(rec)
            item["block_index"] = b["physical_index"]
            item["block_write_seq"] = b["write_seq"]
            records.append(item)
    if len(current) != min(header["blocks_written"], block_count):
        block_errors.append(
            f"current block count {len(current)} inconsistent with "
            f"blocks_written {header['blocks_written']}")
    for b in current:
        if b["write_seq"] == 0 or b["write_seq"] > header["blocks_written"]:
            block_errors.append(
                f"block {b['physical_index']}: write_seq {b['write_seq']} "
                f"outside committed range")
        elif b["physical_index"] != (b["write_seq"] - 1) % block_count:
            block_errors.append(
                f"block {b['physical_index']}: index/write_seq mismatch")
    seq_gaps = []
    prev = None
    for rec in records:
        if prev is not None and rec["seq"] != prev + 1:
            seq_gaps.append({"previous": prev, "seq": rec["seq"]})
        prev = rec["seq"]
    report = {
        "header": header,
        "main": {
            "block_count": block_count,
            "blocks_present": len(current),
            "valid_blocks": len(valid),
            "record_count": len(records),
            "first_seq": records[0]["seq"] if records else None,
            "last_seq": records[-1]["seq"] if records else None,
            "seq_gaps": seq_gaps,
            "frozen_full": header["blocks_written"] >= block_count and
                           block_count in (376, 381, 408, 413, 421, 445, 510),
        },
        "records": records,
        "block_errors": block_errors,
        "errors": errors,
    }
    report["durable_events"] = []
    report["watchdog_event_pages"] = parse_watchdog_events(tail, header)
    report["watchdog_events"] = sorted(
        (e for e in report["watchdog_event_pages"] if e["state"] == "valid"),
        key=lambda e: (e["run_token"], e["seq"]),
    )
    report["checkpoints"] = []
    report["heartbeat"] = {"state": "absent"}
    report["marker"] = parse_marker(tail)
    evn_layouts = {
        V212_BLOCK_COUNT: (EVN_FIRST_BLOCK_V212, EVN_SLOT_COUNT_V212),
        V213_BLOCK_COUNT: (EVN_FIRST_BLOCK_V213, EVN_SLOT_COUNT_V213),
        V214_BLOCK_COUNT: (EVN_FIRST_BLOCK_V214, EVN_SLOT_COUNT_V214),
        V215_BLOCK_COUNT: (EVN_FIRST_BLOCK, EVN_SLOT_COUNT),
        V216_BLOCK_COUNT: (EVN_FIRST_BLOCK, EVN_SLOT_COUNT),
    }
    if block_count in evn_layouts:
        evn_first, evn_slots = evn_layouts[block_count]
        evns = []
        for slot in range(evn_slots):
            off = (evn_first + slot) * BLOCK_SIZE
            evns.append(parse_durable_event(tail[off:off + BLOCK_SIZE], slot,
                                            header["boot_magic"]))
        valid_evns = [e for e in evns if e["state"] == "valid"]
        valid_evns.sort(key=lambda e: e["seq"])
        report["durable_events"] = valid_evns
        report["durable_event_pages"] = evns
        report["durable_event_summary"] = {
            "slots": evn_slots,
            "valid": len(valid_evns),
            "torn": sum(e["state"] == "torn" for e in evns),
            "invalid": sum(e["state"] == "invalid" for e in evns),
            "foreign_boot": sum(e["state"] == "foreign_boot" for e in evns),
            "empty": sum(e["state"] == "empty" for e in evns),
            "first_seq": valid_evns[0]["seq"] if valid_evns else None,
            "last_seq": valid_evns[-1]["seq"] if valid_evns else None,
        }
    if block_count in (V26_BLOCK_COUNT, V212_BLOCK_COUNT, V213_BLOCK_COUNT,
                       V214_BLOCK_COUNT, V215_BLOCK_COUNT, V216_BLOCK_COUNT):
        ckps = []
        for slot in range(CKP_SLOT_COUNT):
            off = (CKP_FIRST_BLOCK + slot) * BLOCK_SIZE
            ckps.append(parse_checkpoint(tail[off:off + BLOCK_SIZE], slot,
                                         header["boot_magic"]))
        valid_ckps = [c for c in ckps if c["state"] == "valid"]
        valid_ckps.sort(key=lambda c: c["seq"])
        report["checkpoints"] = valid_ckps
        report["checkpoint_pages"] = ckps
        report["checkpoint_summary"] = {
            "slots": CKP_SLOT_COUNT,
            "valid": len(valid_ckps),
            "torn": sum(c["state"] == "torn" for c in ckps),
            "foreign_boot": sum(c["state"] == "foreign_boot" for c in ckps),
            "empty": sum(c["state"] == "empty" for c in ckps),
            "first_seq": valid_ckps[0]["seq"] if valid_ckps else None,
            "last_seq": valid_ckps[-1]["seq"] if valid_ckps else None,
        }
        hb = tail[CKP_HB_BLOCK * BLOCK_SIZE:(CKP_HB_BLOCK + 1) * BLOCK_SIZE]
        report["heartbeat"] = parse_heartbeat(hb, header["boot_magic"])
    report["valid"] = not errors and not block_errors
    return report


def parse_image(path):
    data = Path(path).read_bytes()
    if len(data) == RESERVE_SIZE:
        tail = data[TAIL_OFFSET:TAIL_OFFSET + TAIL_LEN]
    elif len(data) == TAIL_LEN:
        tail = data
    else:
        raise ValueError(f"input length {len(data)} is neither 64 MiB nor 2 MiB")
    return parse_tail(tail)


def write_outputs(report, outdir, stem):
    outdir.mkdir(parents=True, exist_ok=True)
    records = report.pop("records", [])
    jsonl = outdir / f"{stem}-records.jsonl"
    with jsonl.open("w", encoding="utf-8") as f:
        for rec in records:
            row = {k: v for k, v in rec.items() if k != "raw"}
            row["text"] = text(rec["raw"])
            f.write(json.dumps(row, sort_keys=True) + "\n")
        for ev in report["durable_events"]:
            f.write(json.dumps({"channel": "durable_event", **ev}, sort_keys=True) + "\n")
        for ev in report["watchdog_events"]:
            f.write(json.dumps({"channel": "watchdog_event", **ev}, sort_keys=True) + "\n")
        for ckp in report["checkpoints"]:
            f.write(json.dumps({"channel": "checkpoint", **ckp}, sort_keys=True) + "\n")
        f.write(json.dumps({"channel": "heartbeat", **report["heartbeat"]},
                           sort_keys=True) + "\n")
    txt = outdir / f"{stem}-log.txt"
    with txt.open("w", encoding="utf-8", errors="replace") as f:
        f.write(f"# boot_magic={report['header']['boot_magic_hex']} "
                f"main_blocks={report['main']['blocks_present']} "
                f"main_records={report['main']['record_count']} "
                f"durable_events={len(report['durable_events'])} "
                f"checkpoints={len(report['checkpoints'])} "
                f"hb={report['heartbeat'].get('seq')} valid={report['valid']}\n")
        for rec in records:
            t = text(rec["raw"])
            f.write(t if t.endswith("\n") else t + "\n")
    rep = outdir / f"{stem}-report.json"
    rep.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
    return jsonl, txt, rep, report.get("checkpoint_pages", [])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("input")
    ap.add_argument("--outdir", default=".")
    ap.add_argument("--stem", default="reserve5-v26")
    args = ap.parse_args()
    report = parse_image(args.input)
    jsonl, txt, rep, pages = write_outputs(report, Path(args.outdir), args.stem)
    print(f"valid={report['valid']} main_records={report['main']['record_count']} "
          f"durable_events={len(report['durable_events'])} "
          f"checkpoints={len(report['checkpoints'])} "
          f"torn={report.get('checkpoint_summary', {}).get('torn', 0)} "
          f"hb={report['heartbeat'].get('state')} "
          f"outputs={jsonl},{txt},{rep}")
    return 0 if report["valid"] else 1


if __name__ == "__main__":
    sys.exit(main())
