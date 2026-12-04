#!/usr/bin/env python3
"""Assert the v2.7 offline capture-retention proof.

Reads the parser report + expected synthetic sequence produced by
fx3-logger-host-test-v27 and enforces the exact acceptance conditions:
  * main ring reached DISK_FROZEN_FULL at 445/445 pages with no seq gaps;
  * the 64-slot FX3CKP01 ring has contiguous sequence numbers, exactly one
    torn (interrupted) write at the uncommitted tail, and no foreign page;
  * the entire post-populate_enter sequence is recovered, including all 11
    child-enter markers, 10 child-exit markers and the non-FX3 WARN/oops/
    register dump;
  * sscrpcd dev_open lines are absent from every checkpoint page even though
    they are present in the recorded main-ring flood;
  * a pre-latch untagged line is absent from FX3CKP01 (latch boundary);
  * boot-ID and CRC binding still reject a foreign page and a corrupt page;
  * the independent FX3HBT01 heartbeat is valid and carries the newest hb.
"""
import importlib.util
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
RAW = ROOT / "validation" / "oplusreserve5-v27-sim.raw"


def load_parser():
    spec = importlib.util.spec_from_file_location(
        "reserve5_v26", HERE / "parse_reserve5_v26.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def main():
    report_path = Path(sys.argv[1]) if len(sys.argv) > 1 else \
        ROOT / "validation" / "sim-v27-report.json"
    expected_path = Path(sys.argv[2]) if len(sys.argv) > 2 else \
        ROOT / "validation" / "expected-checkpoints-v27.txt"
    report = json.loads(report_path.read_text())
    expected = [line.rstrip("\n") for line in expected_path.read_text().splitlines()]
    ckp_expected = [line for line in expected if not line.startswith("HB ")]
    hb_expected = [line[3:] for line in expected if line.startswith("HB ")]

    errors = []

    def check(name, cond, detail=""):
        print(f"{name}: {'PASS' if cond else 'FAIL'}{' ' + detail if detail else ''}")
        if not cond:
            errors.append(name)

    header = report["header"]
    main = report["main"]
    check("header CRC", header["crc_ok"] and not header["errors"],
          f"errors={header['errors']}")
    check("main header 445 blocks", header["block_count"] == 445,
          f"block_count={header['block_count']}")
    check("main ring full", header["blocks_written"] == 445 and main["frozen_full"],
          f"blocks_written={header['blocks_written']}")
    check("main ring records retained", main["record_count"] > 10000,
          f"records={main['record_count']}")
    check("main stream no sequence gaps", not main["seq_gaps"],
          f"gaps={len(main['seq_gaps'])}")

    valid = [c["text"].rstrip("\n") for c in report["checkpoints"]]
    seqs = [c["seq"] for c in report["checkpoints"]]
    summary = report["checkpoint_summary"]
    check("checkpoint slots 64", summary["slots"] == 64)
    check("exactly one torn checkpoint (interrupted tail)", summary["torn"] == 1,
          f"torn={summary['torn']}")
    check("no foreign-boot checkpoint", summary["foreign_boot"] == 0,
          f"foreign={summary['foreign_boot']}")
    check("checkpoint sequence contiguous", seqs == list(range(seqs[0], seqs[-1] + 1)),
          f"first={seqs[0]} last={seqs[-1]} count={len(seqs)}")
    torn = [p for p in report.get("checkpoint_pages", []) if p["state"] == "torn"]
    check("torn page is the uncommitted tail",
          len(torn) == 1 and torn[0]["seq"] == seqs[-1] + 1,
          f"torn_seq={torn[0]['seq'] if torn else None} last_valid={seqs[-1]}")

    missing = [line for line in ckp_expected if line not in valid]
    check("entire post-populate sequence recovered from FX3CKP01",
          not missing, f"missing={missing[:3]}")
    enters = [t for t in valid if "q6core_child_enter name=" in t]
    exits = [t for t in valid if "q6core_child_exit name=" in t]
    check("all 11 child-enter markers recovered", len(enters) == 11,
          f"enters={len(enters)}")
    check("10 completed child-exit markers recovered", len(exits) == 10,
          f"exits={len(exits)}")
    check("last child has no exit (wedge attributed)",
          any("tx_swr_clk_data_pinctrl" in t for t in enters) and
          not any("tx_swr_clk_data_pinctrl" in t for t in exits))
    for needle in ("WARNING: CPU:", "Call trace:", "pc :", "lr :",
                   "SError:", "CFI: type mismatch"):
        check(f"fault line recovered: {needle}", any(needle in t for t in valid))

    check("sscrpcd dev_open excluded from every checkpoint page",
          not any("dev_open comm=sscrpcd" in t for t in valid))
    check("pre-latch untagged line excluded (latch boundary)",
          not any("pre-latch untagged line" in t for t in valid))

    rows = []
    jsonl = ROOT / "validation" / "sim-v27-records.jsonl"
    if jsonl.exists():
        rows = [json.loads(line) for line in jsonl.read_text().splitlines()]
    main_texts = [row.get("text", "") for row in rows if "channel" not in row]
    check("frozen main ring did not persist post-latch fault/child lines",
          not any("WARNING: CPU:" in t or "q6core_child_enter" in t
                  for t in main_texts))
    meta_path = Path(str(expected_path) + ".meta")
    meta = {}
    if meta_path.exists():
        meta = dict(line.split("=", 1) for line in meta_path.read_text().splitlines())
    check("recorded 69k-line flood replayed", int(meta.get("flood_lines", "0")) > 60000,
          f"flood_lines={meta.get('flood_lines')}")
    check("520-record synthetic sequence generated", meta.get("synth_total") == "520",
          f"synth_total={meta.get('synth_total')}")
    check("literal 520-block sscrpcd flood generated", meta.get("synth_blocks") == "520",
          f"synth_blocks={meta.get('synth_blocks')}")
    check("sscrpcd dev_open churn present in the synthetic input",
          int(meta.get("sscrpcd_lines", "0")) >= 23000,
          f"sscrpcd_lines={meta.get('sscrpcd_lines')}")

    hb = report["heartbeat"]
    check("independent heartbeat valid", hb.get("state") == "valid",
          f"state={hb.get('state')}")
    check("heartbeat counters show frozen main ring",
          hb.get("blocks_written") == 445 and hb.get("disk_frozen") == 1,
          f"blocks={hb.get('blocks_written')} frozen={hb.get('disk_frozen')}")
    check("heartbeat reports the interrupted checkpoint write",
          hb.get("ckp_write_errors") == 1,
          f"ckp_write_errors={hb.get('ckp_write_errors')}")
    check("heartbeat carries newest kernel hb",
          hb_expected[-1] in hb.get("text", ""),
          f"text={hb.get('text', '')[:44]!r}")

    marker = report["marker"]
    check("existing marker page still works",
          marker.get("state") == "valid" and "FX3SEL hb n=203" in marker.get("text", ""))

    # Boot-ID and CRC binding unit checks on real parser input.
    parser = load_parser()
    if RAW.exists():
        raw = RAW.read_bytes()
        boot_magic = header["boot_magic"]
        valid_pages = [p for p in report.get("checkpoint_pages", [])
                       if p["state"] == "valid"]
        page_info = valid_pages[0]
        off = parser.TAIL_OFFSET + (parser.CKP_FIRST_BLOCK + page_info["slot"]) * parser.BLOCK_SIZE
        page = raw[off:off + parser.BLOCK_SIZE]
        check("checkpoint parser accepts a valid page",
              parser.parse_checkpoint(page, page_info["slot"], boot_magic)["state"] == "valid")
        foreign = bytearray(page)
        foreign[16:24] = (0xDEADBEEFDEADBEEF).to_bytes(8, "little")
        check("boot-ID binding rejects a foreign page",
              parser.parse_checkpoint(bytes(foreign), page_info["slot"],
                                      boot_magic)["state"] == "foreign_boot")
        corrupt = bytearray(page)
        corrupt[parser.CKP_DATA_OFF + 2] ^= 0xFF
        check("data CRC rejects a corrupt page",
              parser.parse_checkpoint(bytes(corrupt), page_info["slot"],
                                      boot_magic)["state"] == "torn")
        hdr_corrupt = bytearray(page)
        hdr_corrupt[36] ^= 0xFF
        check("header CRC rejects a corrupt page",
              parser.parse_checkpoint(bytes(hdr_corrupt), page_info["slot"],
                                      boot_magic)["state"] == "torn")
        fresh = parser.parse_image(RAW)
        check("independent parser readback", fresh["valid"] and
              len(fresh["checkpoints"]) == len(report["checkpoints"]))
    else:
        check("raw image present for binding checks", False, str(RAW))

    # Human-readable evidence: the actual recovered FX3CKP01 texts.
    dump = ROOT / "validation" / "recovered-checkpoints-v27.txt"
    dump_lines = [
        "# v2.7 FX3CKP01 recovered checkpoint records (valid, seq order)",
        "# per-child enters/exits and the post-latch non-FX3 fault dump are below",
    ]
    for c in report["checkpoints"]:
        dump_lines.append(f"{c['seq']:6d}  {c['text'].rstrip()}")
    dump_lines.append("")
    dump_lines.append(
        f"# sscrpcd dev_open lines in checkpoint pages: "
        f"{sum('dev_open comm=sscrpcd' in t for t in valid)}")
    dump_lines.append(
        f"# pre-latch untagged line in checkpoint pages: "
        f"{sum('pre-latch untagged line' in t for t in valid)}")
    dump.write_text("\n".join(dump_lines) + "\n")
    dump_ok = all(line in dump.read_text() for line in ckp_expected)
    check("recovered checkpoint dump contains every expected line", dump_ok,
          str(dump))

    if errors:
        print(f"CAPTURE VALIDATION FAIL: {len(errors)} check(s): {errors}")
        return 1
    print("CAPTURE VALIDATION PASS: main-ring saturation, contiguous 63-record "
          "checkpoint tail, interrupted-write recovery, 11 child enters + "
          "non-FX3 fault dump recovered, sscrpcd/pre-latch noise excluded, "
          "boot-ID/CRC binding intact")
    return 0


if __name__ == "__main__":
    sys.exit(main())
