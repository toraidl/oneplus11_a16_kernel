#!/usr/bin/env python3
"""Offline self-test for acm_probe.py using a pseudo-terminal.

A pty pair simulates the device side: everything the probe writes to the
slave is read from the master and answered with "FX3ACM:" + payload.  This
validates the host script's termios/raw setup, write, select/read timeout,
JSON and exit codes without any USB or device access.

Also checks the deterministic "gadget not seen" skip path with an
impossible VID:PID.
"""
from __future__ import annotations

import json
import os
import pty
import select
import subprocess
import sys
import threading
from pathlib import Path

TASK = Path(__file__).resolve().parents[1]
EV = TASK / "evidence"
PROBE = TASK / "acm_probe.py"


def pty_echo_test() -> dict:
    master, slave = pty.openpty()
    slave_name = os.ttyname(slave)
    stop = threading.Event()

    def echo() -> None:
        while not stop.is_set():
            try:
                ready, _, _ = select.select([master], [], [], 0.2)
            except OSError:
                return
            if not ready:
                continue
            try:
                data = os.read(master, 4096)
            except OSError:
                return
            if not data:
                return
            try:
                os.write(master, b"FX3ACM:" + data)
            except OSError:
                return

    thread = threading.Thread(target=echo, daemon=True)
    thread.start()
    out = EV / "acm-probe-pty.json"
    try:
        proc = subprocess.run(
            [sys.executable, str(PROBE), "--tty", slave_name,
             "--read-timeout", "3", "--json-out", str(out)],
            capture_output=True, text=True, timeout=30,
        )
    finally:
        stop.set()
        thread.join(timeout=1.0)
        try:
            os.close(slave)
        except OSError:
            pass
        try:
            os.close(master)
        except OSError:
            pass
    result = json.loads(out.read_text()) if out.exists() else {}
    return {
        "returncode": proc.returncode,
        "stdout": proc.stdout,
        "stderr": proc.stderr,
        "result": result,
        "pass": (proc.returncode == 0 and result.get("status") == "pass"
                 and result.get("match") is True),
    }


def no_device_test() -> dict:
    out = EV / "acm-probe-no-device.json"
    proc = subprocess.run(
        [sys.executable, str(PROBE), "--vidpid", "ffff:ffff",
         "--wait", "0.5", "--tty-wait", "0.5", "--json-out", str(out)],
        capture_output=True, text=True, timeout=30,
    )
    result = json.loads(out.read_text()) if out.exists() else {}
    return {
        "returncode": proc.returncode,
        "stdout": proc.stdout,
        "stderr": proc.stderr,
        "result": result,
        "pass": (proc.returncode == 2 and result.get("status") == "skip"
                 and result.get("reason") == "gadget_not_seen"),
    }


def main() -> int:
    EV.mkdir(exist_ok=True)
    pty_result = pty_echo_test()
    skip_result = no_device_test()
    report = {
        "package": "msm-dwc3-m5-acm",
        "host_only": True,
        "device_operations_performed": False,
        "pty_echo": pty_result,
        "no_device_skip": skip_result,
        "all_pass": pty_result["pass"] and skip_result["pass"],
    }
    (EV / "acm-probe-self-test.json").write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n")
    print(json.dumps({
        "pty_echo_pass": pty_result["pass"],
        "pty_returncode": pty_result["returncode"],
        "pty_status": pty_result["result"].get("status"),
        "no_device_pass": skip_result["pass"],
        "no_device_returncode": skip_result["returncode"],
        "no_device_status": skip_result["result"].get("status"),
    }, indent=2, sort_keys=True))
    return 0 if report["all_pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
