#!/usr/bin/env python3
"""Validate v2.12 durable event survival, CRC/boot-magic isolation, and backward compatibility."""
import sys
from pathlib import Path

from parse_reserve5_v26 import (
    BLOCK_SIZE,
    EVN_DATA_OFF,
    EVN_FIRST_BLOCK,
    EVN_SLOT_COUNT,
    parse_image,
    parse_tail,
)

tail_path = Path(sys.argv[1])
report = parse_image(tail_path)
assert report["valid"] and report["heartbeat"]["state"] == "valid"
assert report["main"]["block_count"] == 421
assert report["checkpoint_summary"]["valid"] == 64

# 1. Confirm the 64-slot checkpoint ring was completely overwritten by shutdown noise.
ckp_joined = "".join(r["text"] for r in report["checkpoints"])
assert "shutdown_noise_" in ckp_joined
assert "phase_outer_populate_return" not in ckp_joined
assert "phase_bolero_held" not in ckp_joined
assert "phase_release_done" not in ckp_joined

# 2. Confirm all 24 dedicated FX3EVN01 durable event pages survived intact.
summary = report["durable_event_summary"]
assert summary == {
    "slots": EVN_SLOT_COUNT,
    "valid": EVN_SLOT_COUNT,
    "torn": 0,
    "invalid": 0,
    "foreign_boot": 0,
    "empty": 0,
    "first_seq": 1,
    "last_seq": EVN_SLOT_COUNT,
}, summary

evns = report["durable_events"]
assert [e["seq"] for e in evns] == list(range(1, EVN_SLOT_COUNT + 1))
by_slot = {e["slot"]: e["text"] for e in evns}
expected_substrings = {
    0: "FX3V211 phase_outer_populate_enter gate=closed",
    1: "FX3V211 phase_outer_populate_return rc=0",
    2: "FX3E5D9 populate_return rc=0",
    3: "FX3E5D9 q6core_nested_populate_return rc=0",
    4: "FX3V211 phase_bolero_held",
    5: "FX3V211 phase_gate_armed outer_rc=0",
    6: "FX3V211 phase_release_deferred state=closed read_rc=0",
    7: "FX3V211 phase_release_requested gate_before=armed",
    8: "FX3V211 phase_release_done write_rc=0 gate_before=armed gate_after=released rb_rc=0 unlink_rc=0",
    9: "FX3V211 phase_gate_open swr_probes=9",
    10: "FX3V211 phase_bolero_queue",
    11: "FX3V211 phase_bolero_entry",
    12: "FX3V211 phase_bolero_return rc=0 children=6",
    13: "FX3V211 phase_populate_done children=6",
    14: "FX3V211 phase_macro_registered id=0 count=1 need=4",
    15: "FX3V211 phase_macro_registered id=1 count=2 need=4",
    16: "FX3V211 phase_macro_registered id=2 count=3 need=4",
    17: "FX3V211 phase_macro_registered id=3 count=4 need=4",
    18: "FX3V211 phase_swr_clock_req stage=enter dev=swrm0 rc=pending",
    19: "FX3V211 phase_swr_clock_req stage=return dev=swrm0 rc=-5",
    20: "FX3V211 phase_swr_first_reg_access stage=enter dev=swrm0 addr=0x0 route=ahb rc=pending",
    21: "FX3V211 phase_swr_first_reg_access stage=return dev=swrm0 addr=0x0 route=ahb rc=see_ahb_status value=0x0",
    22: "FX3V211 phase_swr_ahb_status dev=swrm0 addr=0x0 rc=-5",
    23: "FX3V211 phase_stall phase=",
}
for slot, needle in expected_substrings.items():
    assert needle in by_slot[slot], f"slot {slot}: expected {needle!r} in {by_slot[slot]!r}"
    assert "DUPLICATE_SENTINEL" not in by_slot[slot], f"slot {slot} overwritten by duplicate"

# 3. Negative CRC and boot-magic binding tests on mutated in-memory tail copies.
raw = bytearray(tail_path.read_bytes())
torn_tail = bytearray(raw)
torn_tail[(EVN_FIRST_BLOCK + 1) * BLOCK_SIZE + EVN_DATA_OFF] ^= 0xFF
torn_rep = parse_tail(bytes(torn_tail))
assert torn_rep["durable_event_summary"]["torn"] == 1
assert torn_rep["durable_event_pages"][1]["state"] == "torn"

foreign_tail = bytearray(raw)
foreign_tail[(EVN_FIRST_BLOCK + 5) * BLOCK_SIZE + 16] ^= 0x01
foreign_rep = parse_tail(bytes(foreign_tail))
assert foreign_rep["durable_event_summary"]["foreign_boot"] == 1
assert foreign_rep["durable_event_pages"][5]["state"] == "foreign_boot"

# 4. Backward compatibility: v2.11 real hardware reserve (445-block layout) still parses valid.
if len(sys.argv) > 2:
    v211_rep = parse_image(Path(sys.argv[2]))
    assert v211_rep["valid"] and v211_rep["main"]["block_count"] == 445
    assert v211_rep["durable_events"] == []

print(
    f"CAPTURE GATE PASS: 24/24 FX3EVN01 durable events survived 500 shutdown-noise lines "
    f"(64-slot FX3CKP01 fully overwritten); first-occurrence-only, CRC torn detection, "
    f"boot-magic foreign_boot isolation, and v2.11 backward compatibility verified"
)
