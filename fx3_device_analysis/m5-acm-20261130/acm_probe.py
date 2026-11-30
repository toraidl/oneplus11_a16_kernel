#!/usr/bin/env python3
"""M5 host-side probe for the FX3 configfs CDC-ACM gadget (1d6b:0104).

Standard library only (no pyserial).  The probe:

  1. polls `lsusb` (sysfs fallback) until 1d6b:0104 appears;
  2. picks the matching /dev/ttyACM* (preferring a newly appeared node,
     cross-checked against the USB idVendor/idProduct in sysfs);
  3. opens it O_RDWR|O_NOCTTY, sets raw 115200 8N1, VMIN=1/VTIME=0;
  4. writes "FX3-ACM-PING\\n" and reads for up to --read-timeout seconds;
  5. expects "FX3ACM:FX3-ACM-PING" and prints a JSON result.

Exit codes:
  0 pass
  1 gadget seen, tty opened, but echo mismatch
  2 gadget 1d6b:0104 not seen within --wait
  3 no /dev/ttyACM* for the gadget (sysfs node may still exist)
  4 open/termios failure
  5 read error or device disconnected

The --tty option skips USB discovery and is intended only for the offline
pty self-test (builder/test_acm_probe_pty.py), not for device runs.
"""
from __future__ import annotations

import argparse
import errno
import fcntl
import glob
import json
import os
import select
import struct
import subprocess
import sys
import termios
import time

DEFAULT_VIDPID = "1d6b:0104"
PING = b"FX3-ACM-PING\n"
EXPECT = b"FX3ACM:FX3-ACM-PING"
SCHEMA = "fx3-m5-acm-probe/1"


def mono() -> float:
    return time.monotonic()


def read_text(path: str):
    try:
        with open(path, "r", encoding="ascii", errors="replace") as f:
            return f.read().strip()
    except OSError:
        return None


def parse_vidpid(value: str) -> tuple[str, str]:
    parts = value.strip().lower().split(":")
    if len(parts) != 2 or len(parts[0]) != 4 or len(parts[1]) != 4:
        raise ValueError(f"bad --vidpid {value!r}; expected xxxx:xxxx")
    int(parts[0], 16)
    int(parts[1], 16)
    return parts[0], parts[1]


def lsusb_seen(vid: str, pid: str):
    """Return (line, source) for the first matching USB device, or (None, None)."""
    needle = f"{vid}:{pid}"
    try:
        proc = subprocess.run(
            ["lsusb"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            timeout=5, check=False,
        )
        text = proc.stdout.decode("utf-8", "replace")
        for line in text.splitlines():
            if needle in line.lower():
                return line.strip(), "lsusb"
    except (OSError, subprocess.SubprocessError):
        pass
    # sysfs fallback: works without usbutils installed
    for dev in sorted(glob.glob("/sys/bus/usb/devices/*")):
        v = read_text(os.path.join(dev, "idVendor"))
        p = read_text(os.path.join(dev, "idProduct"))
        if v and p and v.lower() == vid and p.lower() == pid:
            return f"sysfs:{os.path.basename(dev)} idVendor={v} idProduct={p}", "sysfs"
    return None, None


def tty_usb_ids(path: str):
    """Walk /sys/class/tty/<name>/device upwards until idVendor/idProduct."""
    name = os.path.basename(path)
    current = os.path.realpath(f"/sys/class/tty/{name}/device")
    for _ in range(8):
        v = read_text(os.path.join(current, "idVendor"))
        p = read_text(os.path.join(current, "idProduct"))
        if v and p:
            return v.lower(), p.lower()
        parent = os.path.dirname(current.rstrip("/"))
        if not parent or parent == current:
            break
        current = parent
    return None


def tty_sysfs_dev(path: str):
    return read_text(f"/sys/class/tty/{os.path.basename(path)}/dev")


def discover_ttys(vid: str, pid: str):
    all_ttys = sorted(glob.glob("/dev/ttyACM*"))
    matches = [t for t in all_ttys if tty_usb_ids(t) == (vid, pid)]
    return all_ttys, matches


def sysfs_acm_nodes():
    rows = []
    for node in sorted(glob.glob("/sys/class/tty/ttyACM*")):
        rows.append({
            "sysfs": node,
            "dev": read_text(os.path.join(node, "dev")),
            "usb_ids": tty_usb_ids(node),
        })
    return rows


def write_all(fd: int, data: bytes, deadline: float) -> None:
    view = memoryview(data)
    while view:
        try:
            n = os.write(fd, view)
            view = view[n:]
        except BlockingIOError:
            left = deadline - mono()
            if left <= 0:
                raise TimeoutError("write timeout")
            select.select([], [fd], [], min(0.1, left))


def read_until(fd: int, expect: bytes, deadline: float):
    data = bytearray()
    while mono() < deadline:
        left = deadline - mono()
        if left <= 0:
            break
        try:
            ready, _, _ = select.select([fd], [], [], min(0.2, left))
        except OSError as exc:
            return bytes(data), f"select: {exc}"
        if not ready:
            continue
        try:
            chunk = os.read(fd, 4096)
        except BlockingIOError:
            continue
        except OSError as exc:
            return bytes(data), f"read: {exc}"
        if not chunk:
            return bytes(data), None
        data.extend(chunk)
        if expect in data:
            break
    return bytes(data), None


def emit(result: dict, json_out: str | None) -> None:
    text = json.dumps(result, indent=2, ensure_ascii=False)
    print(text)
    if json_out:
        with open(json_out, "w", encoding="utf-8") as f:
            f.write(text + "\n")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(
        description="Probe the M5 FX3 CDC-ACM gadget echo (1d6b:0104).",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    ap.add_argument("--vidpid", default=DEFAULT_VIDPID,
                    help="gadget VID:PID")
    ap.add_argument("--wait", type=float, default=120.0,
                    help="seconds to wait for the gadget to appear")
    ap.add_argument("--tty-wait", type=float, default=15.0,
                    help="seconds to wait for /dev/ttyACM* after the gadget appears")
    ap.add_argument("--read-timeout", type=float, default=5.0,
                    help="seconds to wait for the echoed bytes")
    ap.add_argument("--poll-interval", type=float, default=0.25,
                    help="USB/tty re-scan interval")
    ap.add_argument("--tty", default=None,
                    help="explicit tty path (offline self-test only)")
    ap.add_argument("--json-out", default=None,
                    help="also write the JSON result to this path")
    args = ap.parse_args(argv)

    start = mono()
    result = {
        "schema": SCHEMA,
        "status": "fail",
        "reason": None,
        "match": False,
        "mode": "explicit-tty" if args.tty else "usb-wait",
        "gadget": {"vidpid": args.vidpid.lower(), "seen": False},
        "tty": {},
        "sent_ascii": PING.decode("ascii").rstrip("\n"),
        "sent_hex": PING.hex(),
        "expected": EXPECT.decode("ascii"),
        "received_ascii": "",
        "received_hex": "",
        "timings": {},
        "errors": [],
        "hint": "",
    }
    errors = result["errors"]

    try:
        vid, pid = parse_vidpid(args.vidpid)
    except ValueError as exc:
        result.update(status="skip", reason="bad_vidpid", hint=str(exc))
        emit(result, args.json_out)
        return 2

    baseline = set(glob.glob("/dev/ttyACM*"))
    result["baseline_ttys"] = sorted(baseline)

    # ---- 1. gadget discovery ----
    selected = args.tty
    seen_at = None
    matches: list[str] = []
    new_ttys: list[str] = []
    if not selected:
        gadget = None
        deadline = start + max(0.0, args.wait)
        while mono() < deadline:
            line, source = lsusb_seen(vid, pid)
            if line:
                gadget = {
                    "vidpid": args.vidpid.lower(),
                    "seen": True,
                    "line": line,
                    "source": source,
                    "after_s": round(mono() - start, 3),
                }
                seen_at = mono()
                break
            time.sleep(max(0.02, args.poll_interval))
        if not gadget:
            result.update(
                status="skip",
                reason="gadget_not_seen",
                hint=(
                    f"lsusb/sysfs did not show {args.vidpid} within "
                    f"{args.wait:g}s. Check the device reached "
                    "'FX3DIAG: GADGET result=BOUND', that the host sees "
                    "1d6b:0104 in lsusb, and that the initramfs ACM window "
                    "has not already ended."
                ),
            )
            result["timings"] = {"total_s": round(mono() - start, 3)}
            emit(result, args.json_out)
            return 2
        result["gadget"] = gadget

        # ---- 2. tty discovery ----
        tty_deadline = (seen_at or mono()) + max(0.0, args.tty_wait)
        while True:
            all_ttys, matches = discover_ttys(vid, pid)
            new_ttys = [t for t in all_ttys if t not in baseline]
            # Prefer a newly appeared node (requirement), with a
            # sysfs VID/PID match breaking ties inside that set; fall back
            # to a matching node that existed before the probe started.
            ordered = (
                [t for t in new_ttys if t in matches]
                + [t for t in new_ttys if t not in matches]
                + [t for t in matches if t not in new_ttys]
            )
            if ordered:
                selected = ordered[0]
                break
            if mono() >= tty_deadline:
                break
            time.sleep(max(0.02, args.poll_interval))
        if not selected:
            result.update(
                status="skip",
                reason="no_ttyacm_dev_node",
                tty={
                    "baseline": sorted(baseline),
                    "all_ttys": all_ttys,
                    "usb_matches": matches,
                    "new_ttys": new_ttys,
                    "sysfs_acm": sysfs_acm_nodes(),
                },
                hint=(
                    "The gadget was seen but no /dev/ttyACM* appeared. "
                    "Check `dmesg | grep -i cdc_acm` on the host. If "
                    "/sys/class/tty/ttyACM* exists without a /dev node, "
                    "udev did not run; as root create it from the sysfs "
                    "'dev' major:minor (mknod /dev/ttyACM0 c MAJ MIN)."
                ),
            )
            result["timings"] = {
                "gadget_after_s": round((seen_at or start) - start, 3),
                "total_s": round(mono() - start, 3),
            }
            emit(result, args.json_out)
            return 3

    result["tty"] = {
        "path": selected,
        "sysfs": f"/sys/class/tty/{os.path.basename(selected)}",
        "dev": tty_sysfs_dev(selected),
        "usb_ids": tty_usb_ids(selected),
        "baseline": sorted(baseline),
        "usb_matches": matches,
        "new_ttys": new_ttys,
    }

    # ---- 3. open + raw 115200 8N1 ----
    fd = None
    open_error = None
    open_deadline = mono() + 2.0
    while mono() < open_deadline:
        try:
            fd = os.open(selected, os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK)
            break
        except OSError as exc:
            open_error = exc
            if exc.errno in (errno.EACCES, errno.EPERM, errno.ENOENT):
                break
            time.sleep(0.1)
    if fd is None:
        result.update(
            status="fail",
            reason="open_failed",
            hint=(
                "Could not open the tty. For EACCES add the user to the "
                "dialout group; for ENOENT re-run and let udev settle."
            ),
        )
        result["errors"].append(
            f"open {selected}: {open_error}" if open_error else f"open {selected}: unknown")
        result["timings"] = {"total_s": round(mono() - start, 3)}
        emit(result, args.json_out)
        return 4

    termios_ok = True
    try:
        attrs = termios.tcgetattr(fd)
        iflag, oflag, cflag, lflag, _ispeed, _ospeed, cc = attrs
        iflag = 0
        oflag = 0
        lflag = 0
        cflag &= ~(termios.CSIZE | termios.PARENB | termios.CSTOPB
                   | getattr(termios, "CRTSCTS", 0))
        cflag |= termios.CS8 | termios.CREAD | termios.CLOCAL
        cc = list(cc)
        cc[termios.VMIN] = 1
        cc[termios.VTIME] = 0
        termios.tcsetattr(
            fd, termios.TCSANOW,
            [iflag, oflag, cflag, lflag, termios.B115200, termios.B115200, cc],
        )
    except termios.error as exc:
        termios_ok = False
        result["errors"].append(f"termios: {exc}")
    try:
        bits = getattr(termios, "TIOCM_DTR", 0x002) | getattr(termios, "TIOCM_RTS", 0x004)
        fcntl.ioctl(fd, getattr(termios, "TIOCMBIS", 0x5416), struct.pack("I", bits))
    except OSError:
        pass
    try:
        termios.tcflush(fd, termios.TCIOFLUSH)
    except termios.error:
        pass

    # ---- 4. ping + bounded read ----
    send_at = mono()
    try:
        write_all(fd, PING, send_at + 2.0)
        result["timings"]["send_s"] = round(mono() - send_at, 3)
    except (TimeoutError, OSError) as exc:
        result["errors"].append(f"write: {exc}")
    read_deadline = mono() + max(0.0, args.read_timeout)
    received, read_error = read_until(fd, EXPECT, read_deadline)
    try:
        os.close(fd)
    except OSError:
        pass
    if read_error:
        result["errors"].append(read_error)

    match = EXPECT in received
    result.update(
        status="pass" if match else "fail",
        reason="echo_match" if match else (
            "read_error" if read_error else "echo_mismatch"),
        match=match,
        received_ascii=received.decode("ascii", "replace"),
        received_hex=received.hex(),
    )
    result["tty"]["termios_ok"] = termios_ok
    result["timings"].update({
        "gadget_after_s": round((seen_at - start), 3) if seen_at else None,
        "read_s": round(mono() - send_at, 3),
        "total_s": round(mono() - start, 3),
    })
    if match:
        result["hint"] = "ACM echo verified: host TX reached ttyGS0 and the device reply reached the host."
    elif received:
        result["hint"] = (
            "Bytes were received but the FX3ACM prefix/marker is absent. "
            "Check the device capture for 'FX3DIAG: ACM-ECHO bytes=' and "
            "'ACM-ECHO verdict='; if the device logged NO-HOST-DATA with a "
            "positive fault_delta, treat it as an SMMU DMA fault."
        )
    else:
        result["hint"] = (
            "No bytes came back. On the device, ACM-ECHO verdict tells "
            "whether ttyGS0 saw host data (rx>0) or not; a positive "
            "fault_delta points at SMMU DMA, otherwise suspect the host "
            "cdc_acm binding / ACM interface."
        )
    emit(result, args.json_out)
    if match:
        return 0
    if read_error:
        return 5
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
