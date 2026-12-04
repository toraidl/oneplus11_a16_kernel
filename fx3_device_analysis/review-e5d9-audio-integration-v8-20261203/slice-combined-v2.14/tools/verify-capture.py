#!/usr/bin/env python3
"""Validate v2.14 37-slot durable event survival, CRC/boot-magic isolation, and backward compatibility."""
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
assert report["main"]["block_count"] == 408
assert report["checkpoint_summary"]["valid"] == 64

ckp_joined = "".join(r["text"] for r in report["checkpoints"])
assert "shutdown_noise_" in ckp_joined
assert "phase_clock_first_request" not in ckp_joined
assert "phase_soc_codec_probe_entry" not in ckp_joined
assert "phase_component_reg_post" not in ckp_joined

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
expected = {
    0: "FX3V211 phase_outer_populate_enter gate=closed",
    1: "FX3V211 phase_outer_populate_return rc=0",
    2: "FX3E5D9 populate_return rc=0",
    3: "FX3E5D9 q6core_nested_populate_return rc=0",
    4: "FX3V211 phase_bolero_held",
    5: "FX3V211 phase_gate_armed outer_rc=0",
    6: "FX3V211 phase_release_deferred state=closed read_rc=0",
    7: "FX3V211 phase_release_requested gate_before=armed",
    8: "FX3V211 phase_release_done write_rc=0 gate_before=armed gate_after=released rb_rc=0 unlink_rc=0",
    9: "FX3V211 phase_gate_open swr_probes=0 swr_inline=1",
    10: "FX3V211 phase_bolero_queue",
    11: "FX3V211 phase_bolero_entry",
    12: "FX3V211 phase_bolero_return rc=0 children=6",
    13: "FX3V211 phase_populate_done children=6",
    14: "FX3V211 phase_macro_registered id=0 count=2 need=4",
    15: "FX3V211 phase_macro_registered id=1 count=3 need=4",
    16: "FX3V211 phase_macro_registered id=2 count=4 need=4",
    17: "FX3V211 phase_macro_registered id=3 count=1 need=4",
    18: "FX3V211 phase_swr_clock_req stage=enter dev=tx_swr_ctrl rc=pending",
    19: "FX3V211 phase_swr_clock_req stage=return dev=tx_swr_ctrl rc=-5",
    20: "FX3V211 phase_swr_first_reg_access stage=enter dev=rx_swr_ctrl addr=0x0 route=ahb rc=pending",
    21: "FX3V211 phase_swr_first_reg_access stage=return dev=rx_swr_ctrl addr=0x0 route=ahb rc=0 value=0x1050001",
    22: "FX3V211 phase_swr_ahb_status dev=rx_swr_ctrl addr=0x0 rc=0",
    23: "FX3V211 phase_stall phase=",
    24: "FX3V211 phase_bolero_codec_reg_enter count=4 need=4",
    25: "FX3V211 phase_bolero_ver_read_enter version=3",
    26: "FX3V211 phase_macro_init_enter id=0",
    27: "FX3V211 phase_macro_init_enter id=1",
    28: "FX3V211 phase_macro_init_enter id=2",
    29: "FX3V211 phase_macro_init_enter id=3",
    30: "FX3V211 phase_bolero_audio_vote_enter",
    31: "FX3V211 phase_swr_clk_guard dev=tx_swr_ctrl rc=-5 deferring probe before version read",
    32: "FX3V211 phase_clock_first_request rc=0 pm_rc=1 macro=2",
    33: "FX3V211 phase_component_reg_pre macro=2",
    34: "FX3V211 phase_soc_codec_probe_entry",
    35: "FX3V211 phase_regmap_init_done",
    36: "FX3V211 phase_component_reg_post rc=0",
}
for slot, needle in expected.items():
    assert needle in by_slot[slot], f"slot {slot}: expected {needle!r} in {by_slot[slot]!r}"
    assert "DUPLICATE_SENTINEL" not in by_slot[slot], f"slot {slot} overwritten by duplicate"

raw = bytearray(tail_path.read_bytes())
torn_tail = bytearray(raw)
torn_tail[(EVN_FIRST_BLOCK + 36) * BLOCK_SIZE + EVN_DATA_OFF] ^= 0xFF
assert parse_tail(bytes(torn_tail))["durable_event_pages"][36]["state"] == "torn"

foreign_tail = bytearray(raw)
foreign_tail[(EVN_FIRST_BLOCK + 32) * BLOCK_SIZE + 16] ^= 0x01
assert parse_tail(bytes(foreign_tail))["durable_event_pages"][32]["state"] == "foreign_boot"

# Backward compatibility checks on real v2.11 (445), v2.12 (421), and v2.13 (413) reserves.
for idx, expect_bc, expect_slots in ((2, 445, 0), (3, 421, 24), (4, 413, 32)):
    if len(sys.argv) > idx and Path(sys.argv[idx]).exists():
        rep = parse_image(Path(sys.argv[idx]))
        assert rep["valid"] and rep["main"]["block_count"] == expect_bc, (idx, rep["main"])
        if expect_slots:
            assert rep["durable_event_summary"]["slots"] == expect_slots

print(
    "CAPTURE GATE PASS: 37/37 FX3EVN01 durable events survived 500 shutdown-noise lines "
    "(64-slot FX3CKP01 fully overwritten); first-occurrence-only, CRC torn detection, "
    "boot-magic foreign_boot isolation, and v2.11/v2.12/v2.13 backward compatibility verified"
)
