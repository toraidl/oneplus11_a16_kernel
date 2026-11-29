#!/usr/bin/env python3
"""Focused real-archive checks and malformed-input CLI rejection checks."""

from __future__ import annotations

import importlib.util
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PARSER = HERE / "reserve5_analyze.py"
LOGS = ROOT / "fx3_device_analysis/exp-boot1/device-logs"
STOCK = LOGS / "reserve-snapshot-stock-20261128-2340"
V30I = LOGS / "usbfix-tlmm-v30i-gpio23"

spec = importlib.util.spec_from_file_location("reserve5_analyze", PARSER)
module = importlib.util.module_from_spec(spec)
assert spec and spec.loader
spec.loader.exec_module(module)


def require(condition: bool, message: str) -> None:
    if not condition:
        raise AssertionError(message)


def expect_cli_failure(*args: str, contains: str) -> str:
    result = subprocess.run([sys.executable, str(PARSER), *args], text=True, capture_output=True)
    require(result.returncode == 2, f"expected CLI exit 2, got {result.returncode}: {result.stdout} {result.stderr}")
    require(contains in result.stderr, f"expected {contains!r} in stderr: {result.stderr}")
    return result.stderr.strip()


def main() -> int:
    stock = module.parse_image(STOCK / "oplusreserve5.raw", STOCK / "proc-boot_dmesg.raw")
    require([s["bootcount"] for s in sorted(stock["slots"], key=lambda s: s["bootcount"])] == list(range(1472, 1480)), "stock counts differ")
    slot7 = next(s for s in stock["slots"] if s["physical_slot"] == 7)
    require(slot7["sidecar_writer_evidence"]["writer_extent"]["write_block_cnt"] == 142, "stock same-boot writer count did not bind")
    require(slot7["active_boundary"]["end_exclusive_lower_bound"] == 0x128F000 and slot7["active_boundary"]["end_exclusive_upper_bound"] == 0x1290000, "stock partial-block end range differs")
    require(any(x["kind"] == "system_server_timeout" and x["boundary_relation"] == "beyond_same_boot_writer_upper_bound" for x in slot7["stale_tail_candidates"]), "stock stale timeout marker was not separated")

    pre = module.parse_image(V30I / "oplusreserve5-pre.raw", V30I / "proc-boot_dmesg-pre.raw")
    post = module.parse_image(V30I / "oplusreserve5-post.raw", V30I / "proc-boot_dmesg-post.raw")
    comparison = module._compare(pre, post)
    require(comparison["changed_slots"] == [0, 1], f"changed slots differ: {comparison['changed_slots']}")
    require(comparison["unchanged_slots"] == [2, 3, 4, 5, 6, 7], f"unchanged slots differ: {comparison['unchanged_slots']}")
    post_slot1 = next(s for s in post["slots"] if s["physical_slot"] == 1)
    require(post_slot1["sidecar_writer_evidence"]["writer_extent"]["write_block_cnt"] == 138, "post writer count did not bind to 1481")
    require(post_slot1["active_boundary"]["end_exclusive_lower_bound"] == 0x68B000 and post_slot1["active_boundary"]["end_exclusive_upper_bound"] == 0x68C000, "post partial-block end range differs")

    failures: list[dict[str, str]] = []
    with tempfile.TemporaryDirectory(prefix="reserve5-selfcheck-") as temp_name:
        temp = Path(temp_name)
        truncated = temp / "truncated.raw"
        truncated.write_bytes((STOCK / "oplusreserve5.raw").read_bytes()[:1024 * 1024])
        stderr = expect_cli_failure("--raw", str(truncated), "--out", str(temp / "out-truncated"), contains="geometry rejected")
        failures.append({"case": "truncated image", "stderr": stderr})

        wrong_count = temp / "wrong-slot-count.raw"
        shutil.copyfile(STOCK / "oplusreserve5.raw", wrong_count)
        with wrong_count.open("r+b") as stream:
            data = stream.read()
            token = b"log number:[0 / 8]"
            absolute = module.LOG_AREA_START + data[module.LOG_AREA_START:module.LOG_AREA_START + module.SLOT_SIZE].find(token)
            require(absolute >= module.LOG_AREA_START, "could not find slot-zero header token")
            stream.seek(absolute)
            stream.write(b"log number:[0 / 7]")
        stderr = expect_cli_failure("--raw", str(wrong_count), "--out", str(temp / "out-slot-count"), contains="header reports 7 slots")
        failures.append({"case": "reported slot count mismatch", "stderr": stderr})

        wrong_slot = temp / "wrong-slot-number.raw"
        shutil.copyfile(STOCK / "oplusreserve5.raw", wrong_slot)
        with wrong_slot.open("r+b") as stream:
            data = stream.read()
            token = b"log number:[0 / 8]"
            absolute = module.LOG_AREA_START + data[module.LOG_AREA_START:module.LOG_AREA_START + module.SLOT_SIZE].find(token)
            stream.seek(absolute)
            stream.write(b"log number:[1 / 8]")
        stderr = expect_cli_failure("--raw", str(wrong_slot), "--out", str(temp / "out-slot-index"), contains="embedded log number is 1")
        failures.append({"case": "physical/log-number mismatch", "stderr": stderr})

        stop_only_sidecar = temp / "stop-only-sidecar.raw"
        sidecar_bytes = (V30I / "proc-boot_dmesg-post.raw").read_bytes()
        stop_only_sidecar.write_bytes(b"".join(line for line in sidecar_bytes.splitlines(keepends=True) if b"Finish!" not in line))
        stop_only = module.parse_image(V30I / "oplusreserve5-post.raw", stop_only_sidecar)
        stop_slot1 = next(s for s in stop_only["slots"] if s["physical_slot"] == 1)
        require(stop_slot1["active_boundary"]["status"] == "same_boot_lower_bound_only", "Stop record was incorrectly treated as final writer bound")
        require(stop_slot1["active_boundary"]["end_exclusive_lower_bound"] == 0x681000 and stop_slot1["active_boundary"]["end_exclusive_upper_bound"] == 0x801000, "Stop-only sidecar interval differs")
        require(any(x["boundary_relation"] == "unknown_without_final_writer_bound" for x in stop_slot1["stale_tail_candidates"]), "Stop-only record falsely classified a stale tail")

    result = {
        "result": "PASS",
        "checks": [
            "stock snapshot bootcounts 1472..1479 and same-boot slot7 writer extent 142 blocks with one possible partial-block interval",
            "stock slot7 timeout marker outside the writer upper bound is surfaced as stale-tail candidate",
            "v30i pre/post exact byte comparison changes only slots 0,1; slots 2..7 are byte-identical",
            "v30i post Finish! sidecar writer extent 138 blocks binds to bootcount 1481/slot1 with the expected partial-block interval",
            "Stop record without Finish! is lower-bound-only; stale-tail attribution stays unknown through writer finalization",
            "truncated image, reported /7 slot count, and physical/log-number mismatch fail closed with clear CLI errors",
        ],
        "negative_cases": failures,
    }
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
