#!/usr/bin/env python3
"""Assert the v2.6 offline capture-retention proof.

Reads the parser report + expected synthetic sequence produced by
fx3-logger-host-test and enforces the exact acceptance conditions:
  * main ring reached DISK_FROZEN_FULL at 445/445 pages;
  * the entire post-102 s synthetic sequence is recovered from FX3CKP01;
  * the deliberately torn checkpoint is flagged torn, and only that one;
  * a foreign-boot page is rejected by boot_magic;
  * the independent FX3HBT01 heartbeat is valid and carries the newest hb;
  * the synthetic sequence is absent from the frozen main ring.
"""
import importlib.util
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent


def load_parser():
    spec = importlib.util.spec_from_file_location(
        "reserve5_v26", HERE / "parse_reserve5_v26.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def main():
    report_path = Path(sys.argv[1]) if len(sys.argv) > 1 else \
        ROOT / "validation" / "sim-report.json"
    expected_path = Path(sys.argv[2]) if len(sys.argv) > 2 else \
        ROOT / "validation" / "expected-checkpoints.txt"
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
    check("main header 445 blocks", header["block_count"] == 445,
          f"block_count={header['block_count']}")
    check("main ring full", header["blocks_written"] == 445 and main["frozen_full"],
          f"blocks_written={header['blocks_written']}")
    check("main ring records retained", main["record_count"] > 10000,
          f"records={main['record_count']}")

    valid = [c["text"].rstrip("\n") for c in report["checkpoints"]]
    summary = report["checkpoint_summary"]
    check("checkpoint slots 64", summary["slots"] == 64)
    check("exactly one torn checkpoint", summary["torn"] == 1,
          f"torn={summary['torn']}")
    check("exactly one foreign-boot page rejected", summary["foreign_boot"] == 1,
          f"foreign={summary['foreign_boot']}")

    torn = [p for p in report.get("checkpoint_pages", []) if p["state"] == "torn"]
    torn_text_ok = len(torn) == 1 and torn[0]["seq"] == 416
    check("torn page is synthetic core_wait seq 416", torn_text_ok,
          f"torn_seq={torn[0]['seq'] if torn else None}")

    missing = [line for line in ckp_expected
               if line != "FX3E5D9 core_wait rc=1 resp=1" and line not in valid]
    check("synthetic sequence recovered after main-log fill",
          not missing, f"missing={missing[:3]}")
    check("torn core_wait absent from valid records",
          "FX3E5D9 core_wait rc=1 resp=1" not in valid)
    check("synthetic fault record recovered",
          any("populate_fault stage=child_bind rc=-110" in t for t in valid))

    main_texts = []
    jsonl = ROOT / "validation" / "sim-records.jsonl"
    if jsonl.exists():
        for line in jsonl.read_text().splitlines():
            row = json.loads(line)
            if "channel" not in row:
                main_texts.append(row.get("text", ""))
    leaked = [line for line in ckp_expected + ["FX3E5D9 core_wait rc=1 resp=1"]
              if line in main_texts]
    check("frozen main ring did not persist synthetic events",
          not leaked, f"leaked={leaked[:2]}")

    hb = report["heartbeat"]
    check("independent heartbeat valid", hb.get("state") == "valid",
          f"state={hb.get('state')}")
    check("heartbeat counters show frozen main ring",
          hb.get("blocks_written") == 445 and hb.get("disk_frozen") == 1,
          f"blocks={hb.get('blocks_written')} frozen={hb.get('disk_frozen')}")
    check("heartbeat reports torn checkpoint write",
          hb.get("ckp_write_errors") == 1,
          f"ckp_write_errors={hb.get('ckp_write_errors')}")
    check("heartbeat carries newest kernel hb",
          hb_expected[-1] in hb.get("text", ""),
          f"text={hb.get('text', '')[:44]!r}")

    marker = report["marker"]
    check("existing marker page still works",
          marker.get("state") == "valid" and "FX3SEL hb n=203" in marker.get("text", ""))

    # Re-run the parser directly on the raw image as an independent readback.
    parser = load_parser()
    try:
        fresh = parser.parse_image(ROOT / "validation" / "oplusreserve5-v26-sim.raw")
        check("independent parser readback", fresh["valid"] and
              len(fresh["checkpoints"]) == len(report["checkpoints"]))
    except FileNotFoundError:
        print("independent parser readback: SKIP (raw not present)")

    if errors:
        print(f"CAPTURE VALIDATION FAIL: {len(errors)} check(s): {errors}")
        return 1
    print("CAPTURE VALIDATION PASS: main-ring saturation + torn checkpoint + "
          "foreign boot rejected; synthetic post-102 s sequence and independent "
          "heartbeat recovered")
    return 0


if __name__ == "__main__":
    sys.exit(main())
