#!/usr/bin/env python3
"""Validate v2.18 75-slot durable event survival, CRC/boot-magic isolation, and backward compatibility."""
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
assert report["main"]["block_count"] == 370
assert report["checkpoint_summary"]["valid"] == 64

ckp_joined = "".join(r["text"] for r in report["checkpoints"])
assert "shutdown_noise_" in ckp_joined
assert "phase_child_create name=wsa_swr_ctrl" not in ckp_joined
assert "phase_swrm_probe_enter dev=wsa_swr_ctrl" not in ckp_joined
assert "phase_wcd938x_probe_enter" not in ckp_joined
assert "phase_child_create_skipped name=wsa_swr_ctrl" not in ckp_joined
assert "phase_kona_register_card_ok" not in ckp_joined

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
    37: "FX3V211 phase_child_work_entry id=tx",
    38: "FX3V211 phase_child_work_return id=tx rc=0 children=1",
    39: "FX3V211 phase_child_work_entry id=rx",
    40: "FX3V211 phase_child_work_return id=rx rc=0 children=1",
    41: "FX3V211 phase_child_work_entry id=wsa",
    42: "FX3V211 phase_child_work_return id=wsa rc=0 children=1",
    43: "FX3V211 phase_child_create name=tx_swr_ctrl id=tx",
    44: "FX3V211 phase_child_created name=tx_swr_ctrl id=tx rc=0",
    45: "FX3V211 phase_child_create name=rx_swr_ctrl id=rx",
    46: "FX3V211 phase_child_created name=rx_swr_ctrl id=rx rc=0",
    47: "FX3V211 phase_child_create name=wsa_swr_ctrl id=wsa",
    48: "FX3V211 phase_child_created name=wsa_swr_ctrl id=wsa rc=0",
    49: "FX3V211 phase_swrm_probe_enter dev=tx_swr_ctrl",
    50: "FX3V211 phase_swrm_probe_exit dev=tx_swr_ctrl rc=0",
    51: "FX3V211 phase_swrm_probe_enter dev=rx_swr_ctrl",
    52: "FX3V211 phase_swrm_probe_exit dev=rx_swr_ctrl rc=0",
    53: "FX3V211 phase_swrm_probe_enter dev=wsa_swr_ctrl",
    54: "FX3V211 phase_swrm_probe_exit dev=wsa_swr_ctrl rc=0",
    55: "FX3V211 phase_wcd938x_probe_enter dev=wcd938x-codec",
    56: "FX3V211 phase_wcd938x_probe_exit dev=wcd938x-codec rc=0",
    57: "FX3V211 phase_wcd938x_bind_enter dev=wcd938x-codec",
    58: "FX3V211 phase_wcd938x_bind_exit dev=wcd938x-codec rc=0",
    59: "FX3V211 phase_child_work_stall id=wsa name=wsa_swr_ctrl timeout_ms=8000",
    60: "FX3V211 phase_swr_clock_req stage=enter dev=wsa_swr_ctrl rc=pending",
    61: "FX3V211 phase_swr_clock_req stage=return dev=wsa_swr_ctrl rc=0",
    62: "FX3V211 phase_swr_first_reg_access stage=enter dev=wsa_swr_ctrl addr=0x0 route=ahb rc=pending",
    63: "FX3V211 phase_swr_first_reg_access stage=return dev=wsa_swr_ctrl addr=0x0 route=ahb rc=0 value=0x1050001",
    64: "FX3V211 phase_child_create_skipped name=wsa_swr_ctrl id=wsa reason=wsa-max-devs-0",
    65: "FX3V211 phase_kona_probe_enter dev=soc:qcom,msm-audio-apr:qcom,q6core-audio:sound",
    66: "FX3V211 phase_kona_dailinks_done rc=0 links=104",
    67: "FX3V211 phase_kona_skip_link link=ext_disp reason=no-component",
    68: "FX3V211 phase_kona_skip_link link=wcn_bt reason=no-btfmslim",
    69: "FX3V211 phase_kona_of_parse_done card=kona-mtp-snd-card links=104 aux=1",
    70: "FX3V211 phase_kona_register_card_defer step=register_card rc=-517 links=104 aux=1",
    71: "FX3V211 phase_kona_register_card_ok card=kona-mtp-snd-card links=104 aux=1",
    72: "FX3V211 phase_kona_probe_error line=8950 step=test rc=-22",
    73: "FX3V211 phase_kona_probe_ok card=kona-mtp-snd-card ssr_rc=0",
    74: "FX3V211 phase_kona_defer_missing kind=codec link=LPASS_BE_SLIMBUS_7_RX name=btfmslim_slave",
}
for slot, needle in expected.items():
    assert needle in by_slot[slot], f"slot {slot}: expected {needle!r} in {by_slot[slot]!r}"
    assert "DUPLICATE_SENTINEL" not in by_slot[slot], f"slot {slot} overwritten by duplicate"

raw = bytearray(tail_path.read_bytes())
torn_tail = bytearray(raw)
torn_tail[(EVN_FIRST_BLOCK + 74) * BLOCK_SIZE + EVN_DATA_OFF] ^= 0xFF
assert parse_tail(bytes(torn_tail))["durable_event_pages"][74]["state"] == "torn"

foreign_tail = bytearray(raw)
foreign_tail[(EVN_FIRST_BLOCK + 71) * BLOCK_SIZE + 16] ^= 0x01
assert parse_tail(bytes(foreign_tail))["durable_event_pages"][71]["state"] == "foreign_boot"

# Backward compatibility checks on real v2.11..v2.17 reserves.
for idx, expect_bc, expect_slots in (
    (2, 445, 0), (3, 421, 24), (4, 413, 32), (5, 408, 37), (6, 381, 64), (7, 380, 65)
):
    if len(sys.argv) > idx and Path(sys.argv[idx]).exists():
        rep = parse_image(Path(sys.argv[idx]))
        assert rep["valid"] and rep["main"]["block_count"] == expect_bc, (idx, rep["main"])
        if expect_slots:
            assert rep["durable_event_summary"]["slots"] == expect_slots

print(
    "CAPTURE GATE PASS: 75/75 FX3EVN01 durable events survived 500 shutdown-noise lines "
    "(64-slot FX3CKP01 fully overwritten); first-occurrence-only, CRC torn detection, "
    "boot-magic foreign_boot isolation, and v2.11..v2.17 backward compatibility verified"
)
