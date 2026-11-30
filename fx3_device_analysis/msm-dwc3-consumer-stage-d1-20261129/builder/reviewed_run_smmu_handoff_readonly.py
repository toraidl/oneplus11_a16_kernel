#!/usr/bin/env python3
"""Collect verified host snapshots around one reviewed temporary msm-dwc3 D1 boot.

Package: r2 chain + DT ssusb iommus removed + dwc3-msm gdsc_only=1 (no arm_smmu).
Without --boot this only prepares read-only pre evidence. The strict runner
performs the temporary fastboot boot/recovery unchanged. Image is pinned.

Authorization: one boot, granted by the user for this package. No flash, no
partition write. Any second execution is refused by the evidence guard.
"""
import argparse
import datetime
import hashlib
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

TASK = Path(__file__).resolve().parents[1]
ROOT = TASK.parents[1]
ANALYSIS = ROOT / "fx3_device_analysis"
LOGS = ANALYSIS / "exp-boot1/device-logs"
SERIAL = "7f95dee9"
ARMS = {
    "msm-dwc3-smmu-handoff-readonly": (
        "msm-dwc3-smmu-handoff-readonly",
        "usbfix-msm-dwc3-smmu-handoff-readonly-20261130",
        "8f1f47a89ab639ac361a85042ef6fff2d16f814be965687f4958d470a47b6cb5",
        "../phase2-smmu-handoff-readonly-20261130/candidate/phase2-smmu-handoff-readonly.img",
    ),
}


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def adb(*args):
    return subprocess.run(["adb", "-s", SERIAL, *args], check=True,
                          capture_output=True, timeout=20).stdout.decode().strip()


def identity():
    listing = subprocess.run(["adb", "devices", "-l"], capture_output=True,
                             text=True, check=True, timeout=20).stdout
    entries = [line for line in listing.splitlines() if line and not line.startswith("List of devices")]
    if len(entries) != 1 or entries[0].split()[:2] != [SERIAL, "device"] or "usb:" not in entries[0]:
        raise RuntimeError("sole expected USB ADB device is not ready")
    props = {name: adb("shell", "getprop", prop) for name, prop in {
        "model": "ro.product.model", "device": "ro.product.device", "soc": "ro.board.platform",
        "build": "ro.build.version.incremental", "boot_completed": "sys.boot_completed",
        "slot_suffix": "ro.boot.slot_suffix",
    }.items()}
    props.update(serial=SERIAL, kernel=adb("shell", "uname", "-r"),
                 kernel_version=adb("shell", "uname", "-v"),
                 boot_id=adb("shell", "cat", "/proc/sys/kernel/random/boot_id"), adb_devices=listing)
    expected = {"model": "PEDM00", "device": "OP4E5D", "soc": "kona",
                "build": "C.3601857-f47121-f4775e", "kernel": "4.19.325-perf+", "boot_completed": "1"}
    if any(props[key] != value for key, value in expected.items()) or "#155" not in props["kernel_version"]:
        raise RuntimeError("stock identity or boot completion check failed")
    battery = adb("shell", "dumpsys", "battery")
    match = re.search(r"^  level:\s+(\d+)", battery, re.M)
    if not match or int(match[1]) < 40:
        raise RuntimeError("battery preflight failed")
    props.update(battery_level=int(match[1]), capture_time=datetime.datetime.now().astimezone().isoformat(),
                 source="combined-armb-scm-r1-stagea-r1 candidate wrapper; direct live identity")
    return props


def snapshot(directory, phase, info):
    records = []
    for filename, remote, expected_size in [
        (f"oplusreserve5-{phase}.raw", "/dev/block/sdf17", 67108864),
        (f"proc-boot_dmesg-{phase}.raw", "/proc/boot_dmesg", None),
    ]:
        target = directory / filename
        if target.exists():
            raise RuntimeError(f"refusing to replace original snapshot: {target}")
        temporary = directory / (filename + ".capturing")
        command = ["adb", "-s", SERIAL, "exec-out", "su", "-c", "cat " + remote]
        with temporary.open("wb") as output:
            result = subprocess.run(command, stdout=output, stderr=subprocess.PIPE, timeout=45)
        (directory / (filename + ".stderr.txt")).write_bytes(result.stderr)
        if result.returncode or not temporary.stat().st_size or (
            expected_size is not None and temporary.stat().st_size != expected_size
        ):
            raise RuntimeError(f"snapshot failed or has wrong size: {remote}")
        temporary.rename(target)
        records.append({"file": filename, "bytes": target.stat().st_size,
                        "sha256": sha(target), "command": command})
    if adb("shell", "cat", "/proc/sys/kernel/random/boot_id") != info["boot_id"]:
        raise RuntimeError("device rebooted during snapshot collection")
    (directory / f"{phase}-identity.json").write_text(json.dumps(info, indent=2) + "\n")
    report = {"identity": info, "files": records, "same_boot_verified": True}
    (directory / f"{phase}-snapshot-manifest.json").write_text(json.dumps(report, indent=2) + "\n")
    return report


def parse_snapshots(directory, comparison=False):
    command = [sys.executable, str(ANALYSIS / "reserve5-tools/reserve5_analyze.py")]
    if comparison:
        command += ["--pre", str(directory / "oplusreserve5-pre.raw"), "--post", str(directory / "oplusreserve5-post.raw"),
                    "--pre-sidecar", str(directory / "proc-boot_dmesg-pre.raw"),
                    "--post-sidecar", str(directory / "proc-boot_dmesg-post.raw"),
                    "--identity-json", str(directory / "post-identity.json"), "--out", str(directory / "reserve5-analysis")]
    else:
        command += ["--raw", str(directory / "oplusreserve5-pre.raw"),
                    "--sidecar", str(directory / "proc-boot_dmesg-pre.raw"),
                    "--identity-json", str(directory / "pre-identity.json"), "--out", str(directory / "pre-analysis")]
    subprocess.run(command, check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("arm", choices=ARMS)
    parser.add_argument("--boot", action="store_true", help="execute the separately reviewed single arm after pre capture")
    args = parser.parse_args()
    arm, tag, expected_hash, image_rel = ARMS[args.arm]
    image = TASK / image_rel
    if sha(image) != expected_hash:
        raise RuntimeError("reviewed image digest mismatch")
    if (LOGS / "STOP_ALL_TESTS").exists():
        raise RuntimeError("STOP_ALL_TESTS present")
    if shutil.disk_usage(LOGS).free < 1024**3:
        raise RuntimeError("insufficient host space")
    directory = LOGS / tag
    directory.mkdir(parents=True, exist_ok=True)
    if (directory / "execution-started.json").exists() or (directory / "test.log").exists():
        raise RuntimeError("this arm already has execution evidence; no automatic retry")
    current = identity()
    saved = directory / "pre-snapshot-manifest.json"
    if saved.exists():
        evidence = json.loads(saved.read_text())
        if evidence["identity"]["boot_id"] != current["boot_id"]:
            raise RuntimeError("saved pre snapshot belongs to a different stock boot")
        for record in evidence["files"]:
            path = directory / record["file"]
            if path.stat().st_size != record["bytes"] or sha(path) != record["sha256"]:
                raise RuntimeError("saved pre snapshot differs from its manifest")
    else:
        snapshot(directory, "pre", current)
    parse_snapshots(directory)
    if not args.boot:
        print(f"READ_ONLY_PRE_READY arm={args.arm} tag={tag}")
        return
    if (LOGS / "STOP_ALL_TESTS").exists() or identity()["boot_id"] != current["boot_id"]:
        raise RuntimeError("device or STOP changed after pre capture")
    command = ["timeout", "330s", "bash", str(ANALYSIS / "exp-boot1/run-safe-ffs-test.sh"), str(image), tag, "300"]
    with (directory / "execution-started.json").open("x") as output:
        json.dump({"command": command, "image_sha256": expected_hash, "pre_boot_id": current["boot_id"]}, output, indent=2)
    print(f"TEMPORARY_BOOT_START arm={args.arm} image_sha256={expected_hash}", flush=True)
    watch_log = directory / "usb-watch.log"
    watch_cmd = ("while true; do printf '%s ' \"$(date +%s)\"; "
                 "lsusb 2>/dev/null | grep -E '1d6b:0104|22d9:2767' | tr '\n' ';'; "
                 "echo; sleep 1; done")
    watch = subprocess.Popen(["bash", "-c", watch_cmd], stdout=open(watch_log, "w"),
                             stderr=subprocess.STDOUT)
    try:
        result = subprocess.run(command)
    finally:
        watch.terminate()
        try:
            watch.wait(timeout=5)
        except Exception:
            watch.kill()
    (directory / "runner-return.json").write_text(json.dumps({"returncode": result.returncode}) + "\n")
    try:
        snapshot(directory, "post", identity())
        parse_snapshots(directory, comparison=True)
    except Exception as error:
        (directory / "post-collection-error.txt").write_text(str(error) + "\n")
        raise
    raise SystemExit(result.returncode)


if __name__ == "__main__":
    main()
