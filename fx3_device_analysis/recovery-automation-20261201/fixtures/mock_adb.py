#!/usr/bin/env python3
"""Mock adb transport for offline fake tests. Rejects every unrecognized action."""
import json
import os
import pathlib
import sys

args = sys.argv[1:]
audit = pathlib.Path(os.environ["MOCK_ADB_AUDIT"])
serial = os.environ.get("MOCK_ADB_SERIAL", "7f95dee9")
case = os.environ.get("MOCK_ADB_CASE", "ok")
root = pathlib.Path(os.environ["MOCK_ADB_FIXTURE_DIR"])
audit.parent.mkdir(parents=True, exist_ok=True)
with audit.open("a", encoding="utf-8") as f:
    f.write(json.dumps(args) + "\n")

def fail(message, rc=1):
    print(message, file=sys.stderr)
    raise SystemExit(rc)

if args == ["devices", "-l"]:
    print("List of devices attached")
    print(f"{serial} device usb:5-1 product:PEDM00 model:PEDM00 device:OP4E5D transport_id:1")
    raise SystemExit(0)
if args[:3] == ["-s", serial, "get-serialno"]:
    print(serial)
    raise SystemExit(0)
if len(args) >= 4 and args[:2] == ["-s", serial] and args[2] == "shell":
    remote = " ".join(args[3:])
    values = {
        "su -c 'id -u'": "0",
        "getprop ro.product.model": "PEDM00",
        "getprop ro.product.device": "OP4E5D",
        "getprop ro.board.platform": "kona",
        "getprop ro.boot.hardware": "qcom",
        "getprop ro.hardware": "qcom",
        "getprop ro.soc.model": "SM8150",
        "uname -r": "4.19.325-perf+",
        "uname -v": "#155 SMP PREEMPT Tue Nov 10 11:31:45 CST 2026",
        "getprop ro.build.version.incremental": "C.3601857-f47121-f4775e",
        "getprop sys.boot_completed": "1",
        "getprop ro.boot.slot_suffix": "",
        "cat /proc/sys/kernel/random/boot_id": "11111111-2222-3333-4444-555555555555",
    }
    if remote not in values:
        fail("mock adb rejected shell action: " + remote)
    print(values[remote])
    raise SystemExit(0)
if len(args) >= 6 and args[:2] == ["-s", serial] and args[2] == "exec-out" and args[3:5] == ["su", "-c"]:
    remote = args[5]
    if remote == "cat /dev/block/sdf17":
        if case == "missing_sdf17":
            fail("cat: /dev/block/sdf17: No such file or directory")
        path = root / "post.img"
    elif remote == "cat /proc/boot_dmesg":
        path = root / "post-sidecar.raw"
    elif remote == "cat /proc/cmdline":
        path = root / "cmdline.raw"
    elif remote == "ls -lan /sys/fs/pstore":
        path = root / "pstore-listing.txt"
    else:
        fail("mock adb rejected exec-out action: " + remote)
    if not path.is_file():
        fail("mock fixture missing: " + str(path))
    with path.open("rb") as src:
        while block := src.read(1024 * 1024):
            sys.stdout.buffer.write(block)
    raise SystemExit(0)
fail("mock adb rejected command: " + repr(args))
