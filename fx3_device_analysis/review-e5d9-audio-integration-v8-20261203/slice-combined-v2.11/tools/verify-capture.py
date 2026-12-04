#!/usr/bin/env python3
"""Validate both reserve channels from the real-C logger replay."""
import sys
from pathlib import Path

from parse_reserve5_v26 import parse_image

report = parse_image(Path(sys.argv[1]))
assert report["valid"] and report["heartbeat"]["state"] == "valid"
assert report["checkpoint_summary"]["valid"] == 64
assert not report["main"]["frozen_full"]
main = [r["raw"].decode(errors="replace") for r in report["records"]]
ckp = [r["text"] for r in report["checkpoints"]]
for stream in (main, ckp):
    joined = "".join(stream)
    assert "repeat_sentinel" not in joined
    assert "suppressed repeat failure" not in joined
    for marker in (
        "phase_outer_populate_enter", "phase_outer_populate_return rc=0",
        "phase_bolero_held", "q6core_child_exit", "phase_gate_open",
        "phase_bolero_queue", "phase_bolero_entry", "phase_macro_registered",
        "phase_swr_clock_req stage=return dev=swrm rc=-5",
        "phase_swr_first_reg_access stage=return", "phase_populate_done",
        "WARNING: retain this fault", "Call trace: retain plain trace",
        "preserve audio", "preserve unrelated RX", "first cap", "logger_tick",
        "session_limit=801/800",
    ):
        assert marker in joined, marker
    assert joined.count("phase_stall phase=bolero t_ms=9001 tid=83") == 1
    assert joined.count("phase_stall phase=swr_first_reg t_ms=9001 tid=84") == 1
    assert joined.count("phase_stall phase=") == 2
assert any("dev_open comm=sscrpcd" in r and "rc=-5" in r for r in ckp)
print("CAPTURE GATE PASS: main/FX3CKP01 filter, first failures, phase and fault retention, "
      "bounded stall, unrelated FastRPC, and aggregate counters")
