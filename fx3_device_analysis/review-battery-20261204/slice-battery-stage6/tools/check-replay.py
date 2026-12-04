#!/usr/bin/env python3
import struct
import sys
from pathlib import Path

sys.dont_write_bytecode = True
from parse_reserve5_stage4 import (
    BLOCK_SIZE, EVN_FIRST_BLOCK_STAGE4, crc32, parse_tail,
)


def context(text):
    return [line for line in text.splitlines() if line.startswith("kmsg_us=")]


def main():
    clean, torn = (Path(name).read_bytes() for name in sys.argv[1:])
    report = parse_tail(clean)
    assert report["valid"] and report["main"]["ring_wrapped"]
    assert not report["heartbeat"]["disk_frozen"]
    assert report["heartbeat"]["t_ms"] == 568000
    assert report["heartbeat"]["ram_evicted"] == 0
    assert report["main"]["last_seq"] == report["header"]["total_seq"]
    progress = [c for c in report["checkpoints"] if "FX3ST4 boot_progress" in c["text"]]
    assert len(progress) == 48 and " t_ms=565000 " in progress[-1]["text"]
    assert " t_ms=560000 " in progress[-2]["text"]
    assert any(b"FX3ST4 boot_progress" in r["raw"] and b" t_ms=565000 " in r["raw"]
               for r in report["records"])
    assert any(b"FX3ST4 retry_counts" in r["raw"] for r in report["records"])
    latest = report["last_known"]
    assert latest["t_ms"] == 568000 and " kmsg_count=3" in latest["text"]
    assert report["durable_event_pages"][79]["t_ms"] == 566000
    assert " t_ms=565000 " in latest["text"]  # Latest independent 5 s snapshot.
    expected = []
    for ms in (567500, 567750, 568000):
        message = (f"replay_control t_ms={ms} "
                   "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ1234567890 EXTRA")
        expected.append(f"kmsg_us={ms * 1000} {message[:80]}")
    assert context(latest["text"]) == expected
    ev = report["durable_event_pages"][80]
    assert ev["state"] == "valid" and ev["name"] == "lockup_config"
    assert "hardlockup_panic=-2" in ev["text"] and "hung_task_timeout_secs=-13" in ev["text"]
    print("PASS 48 five-second checkpoints, independent two-second last_known, "
          "three admitted lines in order clipped to 80 characters, and lockup_config")
    print(latest["text"], end="")

    report = parse_tail(torn)
    assert report["valid"]
    assert report["durable_event_pages"][79]["state"] == "torn"
    assert report["last_known"]["t_ms"] == 568000
    assert context(report["last_known"]["text"]) == expected
    print("PASS torn 570 s alternate write preserves the complete 568 s frame")

    foreign = bytearray(clean)
    new_slot = (EVN_FIRST_BLOCK_STAGE4 + 78) * BLOCK_SIZE
    struct.pack_into("<Q", foreign, new_slot + 16, 0x1234)
    struct.pack_into("<I", foreign, new_slot + 48, crc32(foreign[new_slot:new_slot + 48]))
    report = parse_tail(foreign)
    assert report["durable_event_pages"][78]["state"] == "foreign_boot"
    assert report["last_known"]["t_ms"] == 566000
    foreign[56] ^= 1
    report = parse_tail(foreign)
    assert not report["valid"] and report["last_known"] is None
    assert len(report["last_known_recovery_candidates"]) == 2
    print("PASS foreign-boot rejection and CRC-valid candidates with a torn main header")


if __name__ == "__main__":
    main()
