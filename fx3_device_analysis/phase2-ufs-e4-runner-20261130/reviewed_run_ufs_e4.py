#!/usr/bin/env python3
"""Reviewed, parameterized E4 device-run harness (stock first-stage mount test).

This harness is deliberately narrow:

  * it NEVER flashes, erases, formats, or writes a partition;
  * the only boot mechanism is ``fastboot boot <verified-image>`` (one attempt);
  * every wait is bounded and every retry is explicitly counted;
  * a present STOP_ALL_TESTS file aborts before any device command;
  * the image SHA256 and Android boot-header magic/version are verified twice
    (before fastboot entry and immediately before the one fastboot boot).

``--dry-run`` performs all local checks (image, hash, header, STOP, plan) and
prints the commands it *would* run, without invoking adb or fastboot.
``--self-test`` runs offline unit checks of the parsers, guards and config
logic, also without invoking adb or fastboot.

Execution of a real run requires separate, explicit approval.  This file does
not execute anything by itself.
"""
from __future__ import annotations

import argparse
import dataclasses
import datetime
import hashlib
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import time
from pathlib import Path

TASK = Path(__file__).resolve().parent
ANALYSIS = TASK.parent
LOGS = ANALYSIS / "exp-boot1" / "device-logs"
STOP_FILE = LOGS / "STOP_ALL_TESTS"

DEFAULT_SERIAL = "7f95dee9"
DEFAULT_KERNEL = "4.19.325-perf+"
DEFAULT_HEADER_VERSION = 2
DEFAULT_MIN_BATTERY = 40
DEFAULT_BOOT_TIMEOUT = 300
DEFAULT_RESTORE_TIMEOUT = 180
DEFAULT_FASTBOOT_TIMEOUT = 180
DEFAULT_FASTBOOT_ENTRY_TIMEOUT = 60
DEFAULT_POLL_INTERVAL = 2

# Known stock identity for the sole target device.
EXPECTED_MODEL = "PEDM00"
EXPECTED_DEVICE = "OP4E5D"
EXPECTED_SOC = "kona"
EXPECTED_BUILD = "C.3601857-f47121-f4775e"
EXPECTED_KERNEL_VERSION_MARKER = "#155"
FASTBOOT_HANDOFF_GRACE_S = 10.0

BOOT_MAGIC = b"ANDROID!"
SUPPORTED_HEADER_VERSIONS = (0, 1, 2, 3, 4)
FASTBOOT_ALLOWED_SUBCOMMANDS = {"devices", "boot", "reboot", "getvar", "version"}
FASTBOOT_FORBIDDEN_TOKENS = {
    "flash", "flashing", "erase", "format", "formatting", "update", "wipe",
    "set_active", "set-active", "oem", "unlock", "lock", "reboot-bootloader",
    "reboot-fastboot", "resize", "create-logical-partition",
    "delete-logical-partition", "snapshot-update",
}
INTERESTING_USB_IDS = {
    "05c6:9008",  # Qualcomm EDL
    "05c6:900e",  # Qualcomm emergency/download
    "18d1:4ee7",  # fastbootd / Android
    "1d6b:0104",  # Linux gadget / ADB
    "22d9:2767",  # previous experiment FunctionFS reader
}
MAX_PSTORE_FILES = 32
MAX_CAPTURE_BYTES = 32 * 1024 * 1024
CAPTURE_TIMEOUT_S = 120
HOST_LOG_TRUNCATE = 16 * 1024
MIN_HOST_FREE_BYTES = 1024 ** 3
TAG_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
SHA256_RE = re.compile(r"^[0-9a-fA-F]{64}$")


# ---------------------------------------------------------------------------
# errors
# ---------------------------------------------------------------------------

class HarnessError(RuntimeError):
    """Base class for reviewable, operator-facing failures."""


class Refusal(HarnessError):
    """The harness refuses to start or continue for a safety reason."""


class ImageError(HarnessError):
    """The local image failed hash/header validation."""


class PreflightError(HarnessError):
    """The device is not in the expected verified stock state."""


class DeviceCommandBlocked(HarnessError):
    """A device command was attempted in an offline-only mode."""


class FastbootError(HarnessError):
    """Fastboot entry or boot failed."""


# ---------------------------------------------------------------------------
# small utilities
# ---------------------------------------------------------------------------

def now_iso() -> str:
    return datetime.datetime.now().astimezone().isoformat(timespec="seconds")


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def sanitize_tag(tag: str) -> str:
    if not isinstance(tag, str) or not TAG_RE.fullmatch(tag):
        raise Refusal(
            "tag must match ^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$ "
            "(no slashes, no leading dot, no '..')"
        )
    if ".." in tag:
        raise Refusal("tag must not contain '..'")
    if tag.upper() == "STOP_ALL_TESTS":
        raise Refusal("tag must not collide with the STOP_ALL_TESTS circuit breaker")
    return tag


def write_json(path: Path, payload: object) -> None:
    path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n")


def decode(data: bytes) -> str:
    return data.decode("utf-8", "replace")


def truncate_text(text: str, limit: int = HOST_LOG_TRUNCATE) -> str:
    if len(text) <= limit:
        return text
    return text[:limit] + f"\n... [{len(text) - limit} bytes truncated]\n"


# ---------------------------------------------------------------------------
# Android boot image header
# ---------------------------------------------------------------------------

def parse_boot_header(data: bytes) -> dict:
    """Parse the fields this harness needs from an Android boot image header.

    The boot magic is at offset 0 and header_version is at offset 40 for
    v0..v4.  v0/v1/v2 additionally carry page_size at offset 36 and a v2
    extension at offset 1632.  This is intentionally a validator, not a full
    unpacker.
    """
    if len(data) < 44:
        raise ImageError("image is shorter than the 44-byte boot header prefix")
    if data[:8] != BOOT_MAGIC:
        raise ImageError(f"boot header magic mismatch: {data[:8]!r} != {BOOT_MAGIC!r}")
    version = struct.unpack_from("<I", data, 40)[0]
    if version not in SUPPORTED_HEADER_VERSIONS:
        raise ImageError(f"unsupported boot header version {version}")
    header = {
        "magic": BOOT_MAGIC.decode("ascii"),
        "header_version": version,
        "kernel_size": struct.unpack_from("<I", data, 8)[0],
    }
    if version in (0, 1, 2):
        # v0/v1/v2: kernel_addr at 12, ramdisk_size at 16, page_size 36,
        # header_version 40, os_version 44.
        header["ramdisk_size"] = struct.unpack_from("<I", data, 16)[0]
        header["os_version"] = struct.unpack_from("<I", data, 44)[0]
        page_size = struct.unpack_from("<I", data, 36)[0]
        if page_size < 2048 or page_size > 65536 or (page_size & (page_size - 1)):
            raise ImageError(f"invalid boot page_size {page_size}")
        header["page_size"] = page_size
        header["second_size"] = struct.unpack_from("<I", data, 24)[0]
        header["cmdline"] = (
            data[64:64 + 512].split(b"\0", 1)[0].decode("utf-8", "replace")
        )
        if version == 2:
            if len(data) < 1660:
                raise ImageError("v2 boot header is truncated below 1660 bytes")
            header["header_size"] = struct.unpack_from("<I", data, 1644)[0]
            header["recovery_dtbo_size"] = struct.unpack_from("<I", data, 1632)[0]
            header["dtb_size"] = struct.unpack_from("<I", data, 1648)[0]
        else:
            header["header_size"] = 1632
    else:
        # v3/v4: ramdisk_size at 12, os_version at 16, header_size at 20.
        header["ramdisk_size"] = struct.unpack_from("<I", data, 12)[0]
        header["os_version"] = struct.unpack_from("<I", data, 16)[0]
        header_size = struct.unpack_from("<I", data, 20)[0]
        if header_size < 44:
            raise ImageError(f"invalid v{version} header_size {header_size}")
        header["header_size"] = header_size
        header["page_size"] = 4096
        header["cmdline"] = ""
    if header["kernel_size"] == 0:
        raise ImageError("boot image has kernel_size=0")
    if header["ramdisk_size"] == 0:
        raise ImageError("boot image has ramdisk_size=0 (E4 requires a ramdisk)")
    return header


def minimum_image_size(header: dict) -> int:
    version = header["header_version"]
    if version in (0, 1, 2):
        return (
            header["page_size"]
            + header["kernel_size"]
            + header["ramdisk_size"]
            + header.get("second_size", 0)
            + header.get("recovery_dtbo_size", 0)
            + header.get("dtb_size", 0)
        )
    return header["header_size"] + header["kernel_size"] + header["ramdisk_size"]


def verify_image(path: Path, expected_sha256: str, expected_version: int) -> dict:
    """Verify path, size, SHA256 and boot header magic/version."""
    if not isinstance(path, Path):
        path = Path(path)
    if not expected_sha256 or not SHA256_RE.fullmatch(expected_sha256):
        raise Refusal("--sha256 must be a 64-hex-digit SHA256")
    if not path.is_file():
        raise ImageError(f"image not found or not a regular file: {path}")
    size = path.stat().st_size
    if size < 2048:
        raise ImageError(f"image is too small: {size} bytes")
    with path.open("rb") as handle:
        head = handle.read(4096)
    header = parse_boot_header(head)
    if header["header_version"] != expected_version:
        raise ImageError(
            f"boot header version {header['header_version']} != expected {expected_version}"
        )
    minimum = minimum_image_size(header)
    if size < minimum:
        raise ImageError(
            f"image size {size} is below the header-declared layout minimum {minimum}"
        )
    actual = sha256_file(path)
    if actual.lower() != expected_sha256.lower():
        raise ImageError(
            f"image SHA256 mismatch: actual {actual} expected {expected_sha256.lower()}"
        )
    return {
        "path": str(path.resolve()),
        "size": size,
        "sha256": actual,
        "expected_sha256": expected_sha256.lower(),
        "header": header,
        "minimum_layout_size": minimum,
        "verified_at": now_iso(),
    }


# ---------------------------------------------------------------------------
# config
# ---------------------------------------------------------------------------

@dataclasses.dataclass
class Config:
    image: Path | None = None
    sha256: str | None = None
    tag: str | None = None
    serial: str = DEFAULT_SERIAL
    expected_kernel: str = DEFAULT_KERNEL
    expected_header_version: int = DEFAULT_HEADER_VERSION
    min_battery: int = DEFAULT_MIN_BATTERY
    boot_timeout_s: int = DEFAULT_BOOT_TIMEOUT
    restore_timeout_s: int = DEFAULT_RESTORE_TIMEOUT
    fastboot_timeout_s: int = DEFAULT_FASTBOOT_TIMEOUT
    fastboot_entry_timeout_s: int = DEFAULT_FASTBOOT_ENTRY_TIMEOUT
    poll_interval_s: int = DEFAULT_POLL_INTERVAL


CONFIG_KEYS = {field.name for field in dataclasses.fields(Config)}


def load_config(path: Path) -> Config:
    try:
        raw = json.loads(path.read_text())
    except (OSError, json.JSONDecodeError) as error:
        raise Refusal(f"cannot read config {path}: {error}") from error
    if not isinstance(raw, dict):
        raise Refusal("config must be a JSON object")
    unknown = sorted(set(raw) - CONFIG_KEYS)
    if unknown:
        raise Refusal(f"unknown config key(s): {', '.join(unknown)}")
    cfg = Config()
    for key, value in raw.items():
        try:
            if key == "image":
                image = Path(value)
                if not image.is_absolute():
                    image = (path.parent / image).resolve()
                cfg.image = image
            elif key == "sha256":
                cfg.sha256 = str(value)
            elif key == "tag":
                cfg.tag = str(value)
            elif key in {"serial", "expected_kernel"}:
                setattr(cfg, key, str(value))
            else:
                setattr(cfg, key, int(value))
        except (TypeError, ValueError) as error:
            raise Refusal(f"invalid config value for {key!r}: {value!r}") from error
    return cfg


def build_config(args: argparse.Namespace) -> Config:
    cfg = load_config(args.config) if args.config else Config()
    overrides = {
        "image": args.image,
        "sha256": args.sha256,
        "tag": args.tag,
        "serial": args.serial,
        "expected_kernel": args.expected_kernel,
        "expected_header_version": args.expected_header_version,
        "min_battery": args.min_battery,
        "boot_timeout_s": args.boot_timeout_s,
        "restore_timeout_s": args.restore_timeout_s,
        "fastboot_timeout_s": args.fastboot_timeout_s,
        "fastboot_entry_timeout_s": args.fastboot_entry_timeout_s,
        "poll_interval_s": args.poll_interval_s,
    }
    for key, value in overrides.items():
        if value is not None:
            setattr(cfg, key, Path(value) if key == "image" else value)
    return cfg


def validate_config(cfg: Config, require_tag: bool) -> None:
    if cfg.image is None:
        raise Refusal("--image (or config image) is required")
    if not cfg.sha256:
        raise Refusal("--sha256 (or config sha256) is required; hashes are never auto-trusted")
    if not SHA256_RE.fullmatch(cfg.sha256):
        raise Refusal("--sha256 must be a 64-hex-digit SHA256")
    if require_tag:
        if not cfg.tag:
            raise Refusal("--tag (or config tag) is required for a real run")
        sanitize_tag(cfg.tag)
    elif cfg.tag:
        sanitize_tag(cfg.tag)
    if not re.fullmatch(r"[A-Za-z0-9._-]+", cfg.serial or ""):
        raise Refusal("serial contains characters outside [A-Za-z0-9._-]")
    if cfg.expected_header_version not in SUPPORTED_HEADER_VERSIONS:
        raise Refusal(f"expected header version must be one of {SUPPORTED_HEADER_VERSIONS}")
    if not 0 <= cfg.min_battery <= 100:
        raise Refusal("min_battery must be 0..100")
    for name, value, low, high in [
        ("boot_timeout_s", cfg.boot_timeout_s, 30, 1800),
        ("restore_timeout_s", cfg.restore_timeout_s, 0, 1800),
        ("fastboot_timeout_s", cfg.fastboot_timeout_s, 30, 600),
        ("fastboot_entry_timeout_s", cfg.fastboot_entry_timeout_s, 15, 300),
        ("poll_interval_s", cfg.poll_interval_s, 1, 30),
    ]:
        if not low <= value <= high:
            raise Refusal(f"{name} must be {low}..{high}")


# ---------------------------------------------------------------------------
# command execution and safety guard
# ---------------------------------------------------------------------------

@dataclasses.dataclass
class Result:
    argv: list[str]
    returncode: int
    stdout: bytes
    stderr: bytes
    timed_out: bool = False

    @property
    def text(self) -> str:
        return decode(self.stdout).strip()

    @property
    def error_text(self) -> str:
        return decode(self.stderr).strip()

    @property
    def ok(self) -> bool:
        return self.returncode == 0 and not self.timed_out

    def combined(self) -> bytes:
        return (
            b"$ " + " ".join(self.argv).encode() + b"\n"
            + self.stdout
            + (b"\n--- stderr ---\n" + self.stderr if self.stderr else b"")
        )


def fastboot_subcommand(argv: list[str]) -> str | None:
    if not argv or Path(argv[0]).name != "fastboot":
        return None
    index = 1
    while index < len(argv):
        token = argv[index]
        if token in {"-s", "--serial"}:
            index += 2
            continue
        if token.startswith("-"):
            index += 1
            continue
        return token
    return None


def assert_safe_fastboot(argv: list[str]) -> None:
    """Defense in depth: only read-only/boot-once fastboot verbs are allowed."""
    if not argv or Path(argv[0]).name != "fastboot":
        raise Refusal(f"not a fastboot command: {argv!r}")
    subcommand = fastboot_subcommand(argv)
    if subcommand not in FASTBOOT_ALLOWED_SUBCOMMANDS:
        raise Refusal(f"fastboot subcommand {subcommand!r} is not allowed")
    # Check only option/subcommand tokens; the image path after the
    # subcommand is data and must not trip a filename false positive.
    try:
        sub_index = argv.index(subcommand, 1)
    except ValueError:  # pragma: no cover - fastboot_subcommand found it
        raise Refusal(f"cannot locate fastboot subcommand in {argv!r}")
    for token in argv[: sub_index + 1]:
        if token.lower() in FASTBOOT_FORBIDDEN_TOKENS:
            raise Refusal(f"forbidden fastboot token {token!r} in {argv!r}")


class Runner:
    """Run fixed host commands and keep a timestamped host-side transcript."""

    def __init__(self, log_path: Path | None = None, device_enabled: bool = True):
        self.log_path = log_path
        self.device_enabled = device_enabled

    def _log(self, message: str) -> None:
        if not self.log_path:
            return
        self.log_path.parent.mkdir(parents=True, exist_ok=True)
        with self.log_path.open("a") as handle:
            handle.write(message.rstrip("\n") + "\n")

    def run(self, argv: list[str], timeout: float = 20) -> Result:
        if not self.device_enabled:
            raise DeviceCommandBlocked(f"device command blocked in offline mode: {argv!r}")
        if Path(argv[0]).name == "fastboot":
            assert_safe_fastboot(argv)
        self._log(f"\n[{now_iso()}] $ {' '.join(argv)}")
        started = time.monotonic()
        try:
            completed = subprocess.run(
                argv, capture_output=True, timeout=timeout, check=False
            )
            result = Result(
                argv=argv,
                returncode=completed.returncode,
                stdout=completed.stdout or b"",
                stderr=completed.stderr or b"",
            )
        except subprocess.TimeoutExpired as error:
            result = Result(
                argv=argv,
                returncode=124,
                stdout=error.stdout or b"",
                stderr=(error.stderr or b"") + b"\n[harness: command timed out]",
                timed_out=True,
            )
        except FileNotFoundError as error:
            raise HarnessError(f"host tool not found: {argv[0]}") from error
        elapsed = time.monotonic() - started
        self._log(
            f"[{now_iso()}] rc={result.returncode} elapsed={elapsed:.1f}s"
            + (" TIMEOUT" if result.timed_out else "")
        )
        if result.stdout:
            self._log("stdout:\n" + truncate_text(decode(result.stdout)))
        if result.stderr:
            self._log("stderr:\n" + truncate_text(decode(result.stderr)))
        return result

    def adb(self, args: list[str], timeout: float = 20) -> Result:
        return self.run(["adb", "-s", SERIAL_PLACEHOLDER[0], *args], timeout=timeout)

    def adb_text(self, args: list[str], timeout: float = 20, check: bool = False) -> str:
        result = self.adb(args, timeout=timeout)
        if check and not result.ok:
            raise HarnessError(
                f"adb {' '.join(args)} failed rc={result.returncode}: {result.error_text}"
            )
        return result.text

    def fastboot(self, args: list[str], timeout: float = 20) -> Result:
        return self.run(
            ["fastboot", "-s", SERIAL_PLACEHOLDER[0], *args], timeout=timeout
        )


# The Runner installs the serial at run time; this indirection keeps adb/fastboot
# calls in one place and makes the offline self-test simple.
SERIAL_PLACEHOLDER = [DEFAULT_SERIAL]


def set_serial(serial: str) -> None:
    SERIAL_PLACEHOLDER[0] = serial


# ---------------------------------------------------------------------------
# ADB / fastboot parsing
# ---------------------------------------------------------------------------

def parse_adb_devices(listing: str) -> list[tuple[str, str, str]]:
    entries = []
    for line in listing.splitlines():
        stripped = line.strip()
        if (
            not stripped
            or stripped.startswith("List of devices")
            or stripped.startswith("*")
            or stripped.startswith("adb server")
            or stripped.startswith("adb:")
        ):
            continue
        parts = stripped.split()
        if len(parts) < 2:
            continue
        entries.append((parts[0], parts[1], stripped))
    return entries


def adb_target_state(runner: Runner, serial: str, timeout: float = 5) -> str:
    result = runner.run(["adb", "devices"], timeout=timeout)
    for line_serial, state, _line in parse_adb_devices(result.text):
        if line_serial == serial:
            return state
    return ""


def fastboot_target_present(runner: Runner, serial: str, timeout: float = 10) -> bool:
    result = runner.run(["fastboot", "devices"], timeout=timeout)
    if not result.ok:
        return False
    for line in result.text.splitlines():
        parts = line.split()
        if parts and parts[0] == serial:
            return True
    return False


def usb_snapshot() -> list[str]:
    base = Path("/sys/bus/usb/devices")
    found = []
    if not base.is_dir():
        return found
    for device in sorted(base.iterdir()):
        try:
            vid = (device / "idVendor").read_text().strip().lower()
            pid = (device / "idProduct").read_text().strip().lower()
        except OSError:
            continue
        ident = f"{vid}:{pid}"
        if ident in INTERESTING_USB_IDS:
            try:
                speed = (device / "speed").read_text().strip()
            except OSError:
                speed = "?"
            found.append(f"{ident}@{device.name} speed={speed}")
    return found


def parse_battery_level(text: str) -> int | None:
    match = re.search(r"^\s*level:\s*(\d+)\s*$", text, re.M)
    return int(match.group(1)) if match else None


# ---------------------------------------------------------------------------
# STOP circuit breaker
# ---------------------------------------------------------------------------

def stop_present(path: Path | None = None) -> bool:
    return (path if path is not None else STOP_FILE).exists()


def trip_stop(reason: str, tag: str | None) -> None:
    STOP_FILE.parent.mkdir(parents=True, exist_ok=True)
    prefix = ""
    if STOP_FILE.exists() and STOP_FILE.stat().st_size:
        with STOP_FILE.open("rb") as handle:
            handle.seek(-1, os.SEEK_END)
            if handle.read(1) != b"\n":
                prefix = "\n"
    with STOP_FILE.open("a") as handle:
        handle.write(prefix + f"{now_iso()} tag={tag or '-'} reason={reason}\n")


# ---------------------------------------------------------------------------
# preflight
# ---------------------------------------------------------------------------

def adb_identity(runner: Runner, serial: str) -> dict:
    props = {
        "serial": serial,
        "adb_devices": runner.run(["adb", "devices", "-l"], timeout=20).text,
        "state": runner.adb_text(["get-state"], timeout=15),
        "kernel_release": runner.adb_text(["shell", "uname", "-r"], timeout=15),
        "kernel_version": runner.adb_text(["shell", "uname", "-v"], timeout=15),
        "uname_a": runner.adb_text(["shell", "uname", "-a"], timeout=15),
        "boot_completed": runner.adb_text(
            ["shell", "getprop", "sys.boot_completed"], timeout=15
        ),
        "model": runner.adb_text(["shell", "getprop", "ro.product.model"], timeout=15),
        "device": runner.adb_text(["shell", "getprop", "ro.product.device"], timeout=15),
        "soc": runner.adb_text(["shell", "getprop", "ro.board.platform"], timeout=15),
        "build": runner.adb_text(
            ["shell", "getprop", "ro.build.version.incremental"], timeout=15
        ),
        "slot_suffix": runner.adb_text(
            ["shell", "getprop", "ro.boot.slot_suffix"], timeout=15
        ),
        "boot_id": runner.adb_text(
            ["shell", "cat", "/proc/sys/kernel/random/boot_id"], timeout=15
        ),
        "recovery": runner.adb_text(
            ["shell", "test -f /init.recovery.qcom.rc && echo yes || echo no"],
            timeout=15,
        ),
    }
    battery_text = runner.adb_text(["shell", "dumpsys", "battery"], timeout=25)
    props["battery_level"] = parse_battery_level(battery_text)
    props["captured_at"] = now_iso()
    return props


def preflight(runner: Runner, cfg: Config) -> dict:
    if stop_present():
        raise Refusal(f"STOP_ALL_TESTS present: {STOP_FILE}")
    listing = runner.run(["adb", "devices", "-l"], timeout=20)
    entries = parse_adb_devices(listing.text)
    if len(entries) != 1:
        raise PreflightError(
            "expected exactly one ADB device, got: "
            + (listing.text or "<empty>").replace("\n", " | ")
        )
    serial, state, line = entries[0]
    if serial != cfg.serial:
        raise PreflightError(f"sole ADB serial {serial} != expected {cfg.serial}")
    if state != "device":
        raise PreflightError(f"ADB state is {state!r}, not 'device'")
    if "usb:" not in line:
        raise PreflightError(f"expected a USB ADB transport, got: {line}")
    info = adb_identity(runner, cfg.serial)
    checks = {
        "sole_usb_target": True,
        "state_device": info["state"] == "device",
        "stock_identity": stock_identity_matches(info, cfg),
        "kernel_stock": info["kernel_release"] == cfg.expected_kernel,
        "kernel_version_stock": EXPECTED_KERNEL_VERSION_MARKER in info["kernel_version"],
        "boot_completed": info["boot_completed"] == "1",
        "not_recovery": info["recovery"].strip().lower() == "no",
        "battery_sufficient": (
            info["battery_level"] is not None
            and info["battery_level"] >= cfg.min_battery
        ),
        "model_stock": info["model"] == EXPECTED_MODEL,
        "device_stock": info["device"] == EXPECTED_DEVICE,
        "soc_stock": info["soc"] == EXPECTED_SOC,
        "build_stock": info["build"] == EXPECTED_BUILD,
    }
    info["checks"] = checks
    info["stop_present"] = stop_present()
    failed = [name for name, ok in checks.items() if not ok]
    if failed:
        raise PreflightError(
            "stock preflight failed: "
            + ", ".join(failed)
            + f"; kernel={info['kernel_release']!r} boot_completed="
            + f"{info['boot_completed']!r} battery={info['battery_level']!r}"
        )
    if info["stop_present"]:
        raise Refusal(f"STOP_ALL_TESTS appeared during preflight: {STOP_FILE}")
    return info


def write_preflight(evidence: Path, info: dict) -> None:
    write_json(evidence / "preflight.json", info)
    lines = [
        "E4 stock preflight",
        f"captured_at={info['captured_at']}",
        f"serial={info['serial']}",
        f"adb_state={info['state']}",
        f"kernel_release={info['kernel_release']}",
        f"kernel_version={info['kernel_version']}",
        f"boot_completed={info['boot_completed']}",
        f"battery_level={info['battery_level']}",
        f"model={info['model']} device={info['device']} soc={info['soc']}",
        f"build={info['build']}",
        f"slot_suffix={info['slot_suffix']}",
        f"recovery={info['recovery']}",
        f"boot_id={info['boot_id']}",
        "checks=" + json.dumps(info["checks"], sort_keys=True),
    ]
    (evidence / "preflight.txt").write_text("\n".join(lines) + "\n")


# ---------------------------------------------------------------------------
# evidence capture
# ---------------------------------------------------------------------------

class Capture:
    """Capture one ADB appearance.  Individual failures are recorded, not fatal."""

    def __init__(
        self, evidence: Path, runner: Runner, timeout_s: float = CAPTURE_TIMEOUT_S
    ):
        self.evidence = evidence
        self.runner = runner
        self.index = self._next_index()
        self.directory = evidence / f"adb-{self.index:02d}"
        self.directory.mkdir(parents=True, exist_ok=True)
        self.records: list[dict] = []
        self.deadline = time.monotonic() + max(5.0, float(timeout_s))

    def _time_left(self) -> float:
        return max(0.0, self.deadline - time.monotonic())

    def _skip(self, name: str, args: list[str], reason: str) -> None:
        self.records.append({
            "name": name,
            "args": args,
            "skipped": reason,
            "file": None,
            "bytes": 0,
        })

    def _effective_timeout(self, requested: float) -> float | None:
        left = self._time_left()
        if left < 2:
            return None
        return min(float(requested), left)

    def _next_index(self) -> int:
        used = [
            int(path.name.split("-", 1)[1])
            for path in self.evidence.glob("adb-*")
            if path.is_dir() and path.name.split("-", 1)[1].isdigit()
        ]
        return max(used, default=0) + 1

    def _run_text(self, name: str, args: list[str], timeout: float = 20) -> str:
        effective = self._effective_timeout(timeout)
        if effective is None:
            self._skip(name, args, "capture deadline reached")
            (self.directory / f"{name}.txt").write_text(
                "skipped: capture deadline reached\n"
            )
            return ""
        self.runner._log(f"[{now_iso()}] capture {name}: adb {' '.join(args)}")
        result = self.runner.adb(args, timeout=effective)
        target = self.directory / f"{name}.txt"
        target.write_text(
            f"$ adb -s {SERIAL_PLACEHOLDER[0]} {' '.join(args)}\n"
            f"rc={result.returncode} timed_out={result.timed_out}\n"
            f"--- stdout ---\n{decode(result.stdout)}\n"
            f"--- stderr ---\n{decode(result.stderr)}\n"
        )
        self.records.append({
            "name": name,
            "kind": "text",
            "args": args,
            "returncode": result.returncode,
            "timed_out": result.timed_out,
            "file": target.name,
            "bytes": target.stat().st_size,
            "sha256": sha256_file(target),
        })
        return result.text

    def _run_binary(self, name: str, args: list[str], timeout: float = 30) -> bytes | None:
        effective = self._effective_timeout(timeout)
        if effective is None:
            self._skip(name, args, "capture deadline reached")
            return None
        self.runner._log(f"[{now_iso()}] capture {name}: adb {' '.join(args)}")
        result = self.runner.adb(args, timeout=effective)
        if result.timed_out or result.returncode != 0:
            self.records.append({
                "name": name,
                "kind": "binary",
                "args": args,
                "returncode": result.returncode,
                "timed_out": result.timed_out,
                "error": result.error_text[:500],
                "file": None,
                "bytes": 0,
            })
            return None
        payload = result.stdout
        truncated = len(payload) > MAX_CAPTURE_BYTES
        if truncated:
            payload = payload[:MAX_CAPTURE_BYTES]
        target = self.directory / f"{name}.bin"
        target.write_bytes(payload)
        self.records.append({
            "name": name,
            "kind": "binary",
            "args": args,
            "returncode": result.returncode,
            "timed_out": False,
            "file": target.name,
            "bytes": target.stat().st_size,
            "sha256": sha256_file(target),
            "truncated": truncated,
        })
        return payload

    def capture(self, kind: str, note: str = "") -> dict:
        identity = {
            "kind": kind,
            "note": note,
            "capture_dir": str(self.directory),
            "captured_at": now_iso(),
            "serial": SERIAL_PLACEHOLDER[0],
            "adb_devices": self.runner.run(["adb", "devices", "-l"], timeout=20).text,
            "kernel_release": self._run_text("uname-r", ["shell", "uname", "-r"], 15),
            "kernel_version": self._run_text("uname-v", ["shell", "uname", "-v"], 15),
            "model": self._run_text("model", ["shell", "getprop", "ro.product.model"], 15),
            "device": self._run_text("device", ["shell", "getprop", "ro.product.device"], 15),
            "soc": self._run_text("soc", ["shell", "getprop", "ro.board.platform"], 15),
            "build": self._run_text(
                "build", ["shell", "getprop", "ro.build.version.incremental"], 15
            ),
            "boot_completed": self._run_text(
                "boot_completed", ["shell", "getprop", "sys.boot_completed"], 15
            ),
            "recovery": self._run_text(
                "recovery-probe",
                ["shell", "test -f /init.recovery.qcom.rc && echo yes || echo no"],
                15,
            ),
            "boot_id": self._run_text(
                "boot_id", ["shell", "cat", "/proc/sys/kernel/random/boot_id"], 15
            ),
            "slot_suffix": self._run_text(
                "slot_suffix", ["shell", "getprop", "ro.boot.slot_suffix"], 15
            ),
        }
        self._run_text("uname-a", ["shell", "uname", "-a"])
        self._run_text("cmdline", [
            "shell", "cat /proc/cmdline 2>/dev/null || su -c 'cat /proc/cmdline'"
        ])
        self._run_text("proc-partitions", [
            "shell", "cat /proc/partitions 2>/dev/null || su -c 'cat /proc/partitions'"
        ])
        self._run_text("proc-mounts", [
            "shell", "cat /proc/mounts 2>/dev/null || su -c 'cat /proc/mounts'"
        ])
        self._run_text("getprop-boot", [
            "shell",
            "getprop | grep -E 'ro.boot.(verifiedbootstate|flash.locked|vbmeta.device_state|bootmode|bootreason)'",
        ], 20)
        self._run_text("id", ["shell", "id"])
        self._run_text("pstore-ls", [
            "shell", "ls -la /sys/fs/pstore 2>/dev/null || su -c 'ls -la /sys/fs/pstore'"
        ], 20)

        # /proc/boot_dmesg is an OEM channel used by earlier runs.  It is
        # best-effort and may need root; failures are evidence, not fatal.
        boot_dmesg = self._run_binary(
            "boot_dmesg", ["exec-out", "cat", "/proc/boot_dmesg"], 30
        )
        if boot_dmesg is None:
            self._run_binary(
                "boot_dmesg-su",
                ["exec-out", "su", "-c", "cat /proc/boot_dmesg"],
                30,
            )

        # pstore: list first, then pull a bounded number of regular files.
        listing = (self.directory / "pstore-ls.txt").read_text(errors="replace")
        pstore_dir = self.directory / "pstore"
        pstore_dir.mkdir(exist_ok=True)
        names = []
        name_sizes: dict[str, int] = {}
        for line in listing.splitlines():
            if not line.startswith("-") or line.startswith("---"):
                continue
            parts = line.split()
            if len(parts) < 6:
                continue
            name = parts[-1]
            if name in {".", ".."} or not re.fullmatch(r"[A-Za-z0-9._-]+", name):
                continue
            names.append(name)
            try:
                name_sizes[name] = int(parts[4])
            except (IndexError, ValueError):
                pass
        pstore_records = []
        for name in sorted(dict.fromkeys(names))[:MAX_PSTORE_FILES]:
            left = self._time_left()
            if left < 2:
                pstore_records.append({"name": name, "skipped": "capture deadline reached"})
                continue
            remote = f"/sys/fs/pstore/{name}"
            # The ls line already carries the size; avoid a separate stat
            # that may fail under the stock shell's SELinux policy.
            size = name_sizes.get(name)
            if size is not None and size > MAX_CAPTURE_BYTES:
                pstore_records.append({"name": name, "skipped": "too-large", "size": size})
                continue
            target = pstore_dir / f"{name}.bin"
            left = self._time_left()
            if left < 2:
                pstore_records.append({"name": name, "skipped": "capture deadline reached"})
                continue
            result = self.runner.adb(["exec-out", "cat", remote], timeout=min(30, left))
            if not result.ok:
                left = self._time_left()
                if left < 2:
                    pstore_records.append(
                        {"name": name, "skipped": "capture deadline reached"}
                    )
                    continue
                result = self.runner.adb(
                    ["exec-out", "su", "-c", f"cat {remote}"], timeout=min(30, left)
                )
            if result.ok:
                payload = result.stdout[:MAX_CAPTURE_BYTES]
                target.write_bytes(payload)
                pstore_records.append({
                    "name": name,
                    "file": str(target.relative_to(self.directory)),
                    "bytes": target.stat().st_size,
                    "sha256": sha256_file(target),
                    "truncated": len(result.stdout) > MAX_CAPTURE_BYTES,
                })
            else:
                pstore_records.append({
                    "name": name,
                    "error": f"rc={result.returncode} timed_out={result.timed_out}",
                })
        (self.directory / "pstore-manifest.json").write_text(
            json.dumps(pstore_records, indent=2, sort_keys=True) + "\n"
        )

        # Re-check that this is still the same device/boot after the slow reads.
        identity["boot_id_after"] = self._run_text(
            "boot_id_after", ["shell", "cat", "/proc/sys/kernel/random/boot_id"], 15
        )
        identity["same_boot"] = (
            bool(identity["boot_id"])
            and identity["boot_id_after"] == identity["boot_id"]
        )
        (self.directory / "identity.json").write_text(
            json.dumps(identity, indent=2, sort_keys=True) + "\n"
        )
        (self.directory / "capture-manifest.json").write_text(
            json.dumps(
                {"identity": identity, "records": self.records, "pstore": pstore_records},
                indent=2,
                sort_keys=True,
            ) + "\n"
        )
        try:
            (self.directory / "adb-devices.txt").write_text(
                identity["adb_devices"] + "\n"
            )
        except OSError:
            pass
        return identity


def stock_identity_matches(identity: dict, cfg: Config) -> bool:
    """Require the full known stock identity, not just uname -r.

    A candidate kernel could reuse the same release string; the version
    build marker plus model/device/soc/build make the stock classification
    independent of a single field.  The E4 candidate uses a 5.15 release and
    is therefore classified as experiment even if it reaches Android.
    """
    return (
        (identity.get("kernel_release") or "").strip() == cfg.expected_kernel
        and EXPECTED_KERNEL_VERSION_MARKER
        in (identity.get("kernel_version") or "")
        and (identity.get("model") or "").strip() == EXPECTED_MODEL
        and (identity.get("device") or "").strip() == EXPECTED_DEVICE
        and (identity.get("soc") or "").strip() == EXPECTED_SOC
        and (identity.get("build") or "").strip() == EXPECTED_BUILD
    )


def classify_capture(identity: dict, cfg: Config) -> str:
    kernel = (identity.get("kernel_release") or "").strip()
    recovery = (identity.get("recovery") or "").strip().lower() == "yes"
    if stock_identity_matches(identity, cfg) and recovery:
        return "stock-recovery"
    if stock_identity_matches(identity, cfg):
        return "stock-normal"
    if kernel:
        return "experiment"
    return "unknown-adb"


# ---------------------------------------------------------------------------
# run phases
# ---------------------------------------------------------------------------

def append_timeline(path: Path, line: str) -> None:
    with path.open("a") as handle:
        handle.write(line.rstrip("\n") + "\n")


def wait_for_fastboot(runner: Runner, cfg: Config, evidence: Path) -> None:
    deadline = time.monotonic() + cfg.fastboot_entry_timeout_s
    while time.monotonic() < deadline:
        if stop_present():
            raise Refusal("STOP_ALL_TESTS appeared while waiting for fastboot")
        if fastboot_target_present(runner, cfg.serial, timeout=10):
            return
        time.sleep(min(2, cfg.poll_interval_s))
    raise FastbootError(
        f"device {cfg.serial} did not appear in fastboot within "
        f"{cfg.fastboot_entry_timeout_s}s"
    )


def recheck_before_boot(cfg: Config, original: dict) -> dict:
    if stop_present():
        raise Refusal(f"STOP_ALL_TESTS appeared before boot: {STOP_FILE}")
    current = verify_image(cfg.image, cfg.sha256, cfg.expected_header_version)
    if current["sha256"] != original["sha256"]:
        raise ImageError("image changed between verification and fastboot boot")
    return current


def execute_boot(runner: Runner, cfg: Config, image_info: dict, evidence: Path, pre: dict) -> dict:
    recheck = recheck_before_boot(cfg, image_info)
    write_json(evidence / "image-verify-pre-boot.json", recheck)
    marker = {
        "started_at": now_iso(),
        "tag": cfg.tag,
        "serial": cfg.serial,
        "image": str(cfg.image),
        "image_sha256": recheck["sha256"],
        "header": recheck["header"],
        "pre_boot_id": pre.get("boot_id"),
        "planned_command": [
            "fastboot", "-s", cfg.serial, "boot", str(cfg.image)
        ],
        "execute_flag": True,
        "policy": "fastboot boot only; no flash/erase/format/write",
    }
    with (evidence / "execution-started.json").open("x") as handle:
        json.dump(marker, handle, indent=2, sort_keys=True)
        handle.write("\n")
    result = runner.fastboot(["boot", str(cfg.image)], timeout=cfg.fastboot_timeout_s)
    (evidence / "fastboot-boot.txt").write_bytes(result.combined())
    write_json(evidence / "fastboot-boot.json", {
        "argv": result.argv,
        "returncode": result.returncode,
        "timed_out": result.timed_out,
        "stdout": decode(result.stdout),
        "stderr": decode(result.stderr),
    })
    return {
        "attempted": True,
        "returncode": result.returncode,
        "timed_out": result.timed_out,
        "command": result.argv,
    }


def _current_boot_id(runner: Runner) -> str:
    return runner.adb_text(
        ["shell", "cat", "/proc/sys/kernel/random/boot_id"], timeout=10
    ).strip()


def fastboot_poll_decision(
    state: dict,
    in_fastboot: bool,
    elapsed: float,
    grace_s: float = FASTBOOT_HANDOFF_GRACE_S,
) -> str | None:
    """Decide whether a fastboot sighting is the initial post-boot transition.

    `fastboot boot` can leave the fastboot interface enumerated after the
    command returns, and USB handoff can make it briefly reappear.  The
    harness first requires a continuous fastboot-absent window of at least
    `grace_s`; only a reappearance after that window is a recovery event.
    A bootloader still in fastboot after 30 s gets one bounded fallback.
    """
    if in_fastboot:
        state["fastboot_seen"] = True
        since = state.get("fastboot_absent_since")
        if since is None:
            state["fastboot_initial_seen"] = True
            if elapsed > 30 and not state["fastboot_reboot_requested"]:
                state["fastboot_reboot_requested"] = True
                return "initial-stuck"
            return None
        if elapsed - since < grace_s:
            # Brief handoff reappearance: still the initial transition.
            state["fastboot_grace_reappearance"] = True
            state["fastboot_absent_since"] = None
            return None
        state["fastboot_reappeared"] = True
        if not state["fastboot_reboot_requested"]:
            state["fastboot_reboot_requested"] = True
            return "reappeared"
        return None
    state["fastboot_absent_after_boot"] = True
    if state.get("fastboot_absent_since") is None:
        state["fastboot_absent_since"] = elapsed
    return None



def poll_and_capture(runner: Runner, cfg: Config, evidence: Path) -> dict:
    timeline = evidence / "usb-timeline.log"
    deadline = time.monotonic() + cfg.boot_timeout_s
    started = time.monotonic()
    state = {
        "adb_seen": False,
        "experiment_adb_seen": False,
        "stock_normal_seen": False,
        "stock_recovery_seen": False,
        "fastboot_seen": False,
        "fastboot_initial_seen": False,
        "fastboot_absent_after_boot": False,
        "fastboot_absent_since": None,
        "fastboot_grace_reappearance": False,
        "fastboot_reappeared": False,
        "edl_seen": False,
        "ffs_seen": False,
        "captures": [],
        "reboot_requested": False,
        "fastboot_reboot_requested": False,
        "timeout": False,
    }
    captured_boot_ids: set[str] = set()
    unknown_captures = 0
    last_line = None
    while time.monotonic() < deadline:
        elapsed = time.monotonic() - started
        adb_state = adb_target_state(runner, cfg.serial, timeout=5)
        in_fastboot = fastboot_target_present(runner, cfg.serial, timeout=10)
        usb = usb_snapshot()
        edl = any(item.startswith("05c6:9008") or item.startswith("05c6:900e") for item in usb)
        ffs = any(item.startswith("22d9:2767") for item in usb)
        line = (
            f"{now_iso()} t={elapsed:6.1f}s adb={adb_state or '-'} "
            f"fastboot={'yes' if in_fastboot else '-'} "
            f"edl={'yes' if edl else '-'} ffs={'yes' if ffs else '-'} "
            f"usb={';'.join(usb) or '-'}"
        )
        if line != last_line:
            append_timeline(timeline, line)
            last_line = line
        state["edl_seen"] = state["edl_seen"] or edl
        state["ffs_seen"] = state["ffs_seen"] or ffs
        if edl:
            state["anomaly"] = "EDL USB ID observed"
            return state
        if adb_state == "device":
            state["adb_seen"] = True
            quick_boot_id = _current_boot_id(runner)
            already_captured = bool(
                quick_boot_id and quick_boot_id in captured_boot_ids
            )
            can_capture = (
                ((quick_boot_id and not already_captured)
                 or (not quick_boot_id and unknown_captures < 1))
                and len(captured_boot_ids) < 6
            )
            if can_capture:
                identity = Capture(evidence, runner).capture("adb", "polling appearance")
                boot_id = (identity.get("boot_id") or quick_boot_id or "").strip()
                if boot_id:
                    captured_boot_ids.add(boot_id)
                else:
                    unknown_captures += 1
                kind = classify_capture(identity, cfg)
                state["captures"].append({
                    "kind": kind,
                    "directory": identity.get("capture_dir"),
                    "kernel_release": identity.get("kernel_release"),
                    "boot_completed": identity.get("boot_completed"),
                    "recovery": identity.get("recovery"),
                    "boot_id": boot_id,
                })
                if kind == "stock-normal":
                    state["stock_normal_seen"] = True
                    # Wait (bounded) for boot_completed=1 below.
                elif kind == "stock-recovery":
                    state["stock_recovery_seen"] = True
                    state["recovery_capture"] = identity
                    if not state["reboot_requested"]:
                        state["reboot_requested"] = True
                        runner.adb(["reboot"], timeout=20)
                        append_timeline(
                            timeline,
                            f"{now_iso()} requested adb reboot from stock recovery",
                        )
                elif kind == "experiment":
                    state["experiment_adb_seen"] = True
                    state["experiment_capture"] = identity
                    state["experiment_boot_id"] = boot_id
                    # If the experiment reached a boot-complete Android,
                    # capture it, then request exactly one reboot to return to
                    # stock.  If it is still mid-boot, wait; a reboot is
                    # requested at the end of the bounded window if it persists.
                    if identity.get("boot_completed") == "1" and not state["reboot_requested"]:
                        state["reboot_requested"] = True
                        runner.adb(["reboot"], timeout=20)
                        append_timeline(
                            timeline,
                            f"{now_iso()} requested adb reboot from experiment Android",
                        )
            elif (
                state.get("experiment_adb_seen")
                and not state["reboot_requested"]
                and quick_boot_id
                and quick_boot_id == state.get("experiment_boot_id")
            ):
                # Same experiment boot, not re-captured: check whether it has
                # since reached boot_completed=1 and then request the one reboot.
                if runner.adb_text(
                    ["shell", "getprop", "sys.boot_completed"], timeout=15
                ) == "1":
                    state["reboot_requested"] = True
                    runner.adb(["reboot"], timeout=20)
                    append_timeline(
                        timeline,
                        f"{now_iso()} requested adb reboot from experiment Android "
                        "(completion observed after capture)",
                    )
        # The fastboot interface can still enumerate for a short time
        # immediately after `fastboot boot` returns.  fastboot_poll_decision
        # ignores that transition and only reboots on a genuine reappearance.
        action = fastboot_poll_decision(state, in_fastboot, elapsed)
        if action:
            runner.fastboot(["reboot"], timeout=30)
            append_timeline(
                timeline,
                f"{now_iso()} {action}: requested one fastboot reboot",
            )
        if state["stock_normal_seen"]:
            boot_completed = runner.adb_text(
                ["shell", "getprop", "sys.boot_completed"], timeout=15
            )
            if boot_completed == "1":
                state["stock_restored"] = True
                return state
        time.sleep(cfg.poll_interval_s)
    state["timeout"] = True
    return state


def wait_for_stock(
    runner: Runner,
    cfg: Config,
    evidence: Path,
    fastboot_reboot_used: bool = False,
) -> dict:
    """Bounded post-run wait; used after a single recovery reboot.

    `fastboot_reboot_used` carries the poll-phase fastboot-reboot latch into
    the restore phase so the whole run can request at most one fastboot
    reboot (poll and restore counters are not independent).
    """
    deadline = time.monotonic() + cfg.restore_timeout_s
    timeline = evidence / "usb-timeline.log"
    captured_boot_ids: set[str] = set()
    observed_kind: dict[str, str] = {}
    unknown_captures = 0
    last_kind = ""
    last_boot_id = ""
    fastboot_rebooted = fastboot_reboot_used
    while time.monotonic() < deadline:
        adb_state = adb_target_state(runner, cfg.serial, timeout=5)
        in_fastboot = fastboot_target_present(runner, cfg.serial, timeout=10)
        usb = usb_snapshot()
        append_timeline(
            timeline,
            f"{now_iso()} restore adb={adb_state or '-'} "
            f"fastboot={'yes' if in_fastboot else '-'} usb={';'.join(usb) or '-'}",
        )
        if any(item.startswith("05c6:9008") or item.startswith("05c6:900e") for item in usb):
            return {
                "stock_restored": False,
                "anomaly": "EDL USB ID observed during restore",
            }
        if adb_state == "device":
            quick_boot_id = _current_boot_id(runner)
            if quick_boot_id and quick_boot_id in observed_kind:
                # Do not re-capture; just re-check completion for this boot.
                if observed_kind[quick_boot_id] == "stock-normal":
                    if runner.adb_text(
                        ["shell", "getprop", "sys.boot_completed"], timeout=15
                    ) == "1":
                        return {
                            "stock_restored": True,
                            "boot_id": quick_boot_id,
                            "note": "verified without recapture",
                        }
            elif (
                ((quick_boot_id and quick_boot_id not in captured_boot_ids)
                 or (not quick_boot_id and unknown_captures < 1))
                and len(captured_boot_ids) < 6
            ):
                identity = Capture(evidence, runner).capture("restore", "post-run stock wait")
                boot_id = (identity.get("boot_id") or quick_boot_id or "").strip()
                if boot_id:
                    captured_boot_ids.add(boot_id)
                else:
                    unknown_captures += 1
                kind = classify_capture(identity, cfg)
                last_kind, last_boot_id = kind, boot_id
                if boot_id:
                    observed_kind[boot_id] = kind
                if kind == "stock-normal" and identity.get("boot_completed") == "1":
                    return {"stock_restored": True, "identity": identity}
                if kind == "experiment":
                    append_timeline(
                        timeline,
                        f"{now_iso()} experiment ADB still present during restore wait",
                    )
        if in_fastboot and not fastboot_rebooted:
            # At most one extra fastboot reboot in the bounded restore phase.
            fastboot_rebooted = True
            runner.fastboot(["reboot"], timeout=30)
            append_timeline(timeline, f"{now_iso()} restore: requested fastboot reboot")
        time.sleep(cfg.poll_interval_s)
    result: dict = {"stock_restored": False, "timeout": True}
    if last_kind == "experiment":
        result["anomaly"] = "experiment ADB persisted after reboot"
    return result


def post_check(runner: Runner, cfg: Config) -> dict:
    result = {
        "checked_at": now_iso(),
        "adb_devices": runner.run(["adb", "devices", "-l"], timeout=20).text,
        "stop_present": stop_present(),
    }
    state = adb_target_state(runner, cfg.serial, timeout=5)
    result["adb_state"] = state
    if state != "device":
        result["ok"] = False
        result["error"] = f"target ADB state is {state!r}"
        return result
    result["kernel_release"] = runner.adb_text(["shell", "uname", "-r"], timeout=15)
    result["kernel_version"] = runner.adb_text(["shell", "uname", "-v"], timeout=15)
    result["model"] = runner.adb_text(["shell", "getprop", "ro.product.model"], timeout=15)
    result["device"] = runner.adb_text(["shell", "getprop", "ro.product.device"], timeout=15)
    result["soc"] = runner.adb_text(["shell", "getprop", "ro.board.platform"], timeout=15)
    result["build"] = runner.adb_text(
        ["shell", "getprop", "ro.build.version.incremental"], timeout=15
    )
    result["boot_completed"] = runner.adb_text(
        ["shell", "getprop", "sys.boot_completed"], timeout=15
    )
    result["recovery"] = runner.adb_text(
        ["shell", "test -f /init.recovery.qcom.rc && echo yes || echo no"], timeout=15
    )
    result["boot_id"] = runner.adb_text(
        ["shell", "cat", "/proc/sys/kernel/random/boot_id"], timeout=15
    )
    battery = runner.adb_text(["shell", "dumpsys", "battery"], timeout=25)
    result["battery_level"] = parse_battery_level(battery)
    result["stock_identity_ok"] = stock_identity_matches(result, cfg)
    result["boot_completed_ok"] = result["boot_completed"] == "1"
    result["not_recovery"] = result["recovery"].strip().lower() == "no"
    result["stop_present"] = stop_present()
    result["ok"] = (
        result["stock_identity_ok"]
        and result["boot_completed_ok"]
        and result["not_recovery"]
        and not result["stop_present"]
    )
    return result


# ---------------------------------------------------------------------------
# summary
# ---------------------------------------------------------------------------

def emit_summary(
    verdict: str,
    reason: str,
    evidence: Path | None,
    cfg: Config | None,
    image_info: dict | None = None,
    pre: dict | None = None,
    boot: dict | None = None,
    poll: dict | None = None,
    restore: dict | None = None,
    post: dict | None = None,
    extra: dict | None = None,
) -> int:
    stop_state = "present" if stop_present() else "absent"
    lines = [f"RESULT: {verdict}", f"REASON: {reason}"]
    if cfg:
        lines.append(f"IMAGE: {cfg.image}")
        lines.append(f"IMAGE_SHA256: {cfg.sha256}")
    if image_info:
        header = image_info["header"]
        lines.append(
            f"HEADER: magic={header['magic']} version={header['header_version']} "
            f"kernel={header['kernel_size']}B ramdisk={header['ramdisk_size']}B"
        )
    if pre:
        lines.append(
            f"PREFLIGHT: serial={pre.get('serial')} kernel={pre.get('kernel_release')} "
            f"boot_completed={pre.get('boot_completed')} battery={pre.get('battery_level')}"
        )
    if boot:
        lines.append(
            f"BOOT: attempted={boot.get('attempted')} rc={boot.get('returncode')} "
            f"timed_out={boot.get('timed_out')}"
        )
    if poll:
        lines.append(
            "EXPERIMENT: adb_seen={} experiment_adb={} stock_normal={} "
            "stock_recovery={} fastboot={} edl={} ffs={} timeout={}".format(
                poll.get("adb_seen"),
                poll.get("experiment_adb_seen"),
                poll.get("stock_normal_seen"),
                poll.get("stock_recovery_seen"),
                poll.get("fastboot_seen"),
                poll.get("edl_seen"),
                poll.get("ffs_seen"),
                poll.get("timeout"),
            )
        )
    if post:
        lines.append(
            f"STOCK_RESTORE: verified={post.get('ok')} kernel={post.get('kernel_release')} "
            f"boot_completed={post.get('boot_completed')} recovery={post.get('recovery')}"
        )
    lines.append(f"STOP: {stop_state}")
    if evidence:
        lines.append(f"EVIDENCE: {evidence}")
    text = "\n".join(lines) + "\n"
    print(text, end="")
    if evidence:
        (evidence / "summary.txt").write_text(text)
        write_json(evidence / "summary.json", {
            "verdict": verdict,
            "reason": reason,
            "stop": stop_state,
            "image": image_info,
            "preflight": pre,
            "boot": boot,
            "poll": poll,
            "restore": restore,
            "post_check": post,
            "extra": extra or {},
            "finished_at": now_iso(),
        })
    return {"PASS": 0, "PARTIAL": 2, "FAIL": 1}[verdict]


# ---------------------------------------------------------------------------
# dry run / self test
# ---------------------------------------------------------------------------

def print_plan(cfg: Config, image_info: dict) -> None:
    evidence = LOGS / (cfg.tag or "dry-run")
    print("DRY_RUN_OK (no adb/fastboot was invoked)")
    print(f"image={cfg.image}")
    print(f"image_sha256={image_info['sha256']}")
    print(
        f"header=magic:{image_info['header']['magic']} "
        f"version:{image_info['header']['header_version']} "
        f"page_size:{image_info['header'].get('page_size')} "
        f"kernel:{image_info['header']['kernel_size']}B "
        f"ramdisk:{image_info['header']['ramdisk_size']}B"
    )
    print(f"tag={cfg.tag or '<required at execution>'}")
    print(f"evidence_dir={evidence}")
    print(f"serial={cfg.serial} expected_kernel={cfg.expected_kernel}")
    print(f"min_battery={cfg.min_battery}")
    print(f"boot_timeout_s={cfg.boot_timeout_s} restore_timeout_s={cfg.restore_timeout_s}")
    print("planned_commands:")
    print("  adb devices -l")
    print(f"  adb -s {cfg.serial} reboot bootloader")
    print(f"  fastboot -s {cfg.serial} boot {cfg.image}")
    print(f"  (bounded polling, fastboot -s {cfg.serial} reboot only if fastboot returns)")
    print("guard: STOP_ALL_TESTS absent; fastboot allowlist={boot,devices,reboot,getvar,version}")


def self_test() -> int:
    global STOP_FILE
    checks: list[str] = []

    def ok(name: str) -> None:
        checks.append(name)
        print(f"ok {len(checks):02d} {name}")

    def expect_error(name: str, error_type: type[BaseException], fn) -> None:
        try:
            fn()
        except error_type:
            ok(name)
            return
        except Exception as error:  # noqa: BLE001 - self-test diagnostics
            raise AssertionError(f"{name}: wrong exception {type(error).__name__}: {error}")
        raise AssertionError(f"{name}: expected {error_type.__name__}")

    # --- boot header / image checks -------------------------------------
    def v2_header(kernel_size: int = 16, ramdisk_size: int = 16) -> bytes:
        data = bytearray(4096)
        data[0:8] = BOOT_MAGIC
        struct.pack_into("<I", data, 8, kernel_size)
        struct.pack_into("<I", data, 16, ramdisk_size)
        struct.pack_into("<I", data, 24, 0)
        struct.pack_into("<I", data, 36, 4096)
        struct.pack_into("<I", data, 40, 2)
        struct.pack_into("<I", data, 1632, 0)
        struct.pack_into("<I", data, 1644, 1660)
        struct.pack_into("<I", data, 1648, 0)
        return bytes(data)

    header = parse_boot_header(v2_header())
    assert header["magic"] == "ANDROID!"
    assert header["header_version"] == 2
    assert header["kernel_size"] == 16
    assert header["ramdisk_size"] == 16
    assert header["page_size"] == 4096
    ok("parse v2 boot header")

    v3 = bytearray(4096)
    v3[0:8] = BOOT_MAGIC
    struct.pack_into("<I", v3, 8, 16)
    struct.pack_into("<I", v3, 12, 16)
    struct.pack_into("<I", v3, 16, 0)
    struct.pack_into("<I", v3, 20, 1580)
    struct.pack_into("<I", v3, 40, 3)
    assert parse_boot_header(bytes(v3))["header_version"] == 3
    ok("parse v3 boot header")

    expect_error(
        "reject bad boot magic",
        ImageError,
        lambda: parse_boot_header(b"NOTMAGIC" + b"\0" * 64),
    )
    bad_version = bytearray(v2_header())
    struct.pack_into("<I", bad_version, 40, 9)
    expect_error(
        "reject unsupported boot version", ImageError, lambda: parse_boot_header(bytes(bad_version))
    )
    expect_error("reject truncated header", ImageError, lambda: parse_boot_header(b"ANDROID!"))

    with tempfile.TemporaryDirectory() as temporary:
        root = Path(temporary)
        image = root / "test.img"
        payload = v2_header() + b"K" * 16 + b"R" * 16
        image.write_bytes(payload)
        digest = sha256_file(image)
        info = verify_image(image, digest, 2)
        assert info["sha256"] == digest
        assert info["size"] == len(payload)
        ok("verify_image accepts matching SHA/header")
        expect_error(
            "verify_image rejects wrong SHA",
            ImageError,
            lambda: verify_image(image, "0" * 64, 2),
        )
        expect_error(
            "verify_image rejects wrong header version",
            ImageError,
            lambda: verify_image(image, digest, 3),
        )
        short = root / "short.img"
        short.write_bytes(v2_header())
        expect_error(
            "verify_image rejects layout shorter than header",
            ImageError,
            lambda: verify_image(short, sha256_file(short), 2),
        )

        # --- config ------------------------------------------------------
        config_path = root / "config.json"
        config_path.write_text(json.dumps({
            "image": "test.img",
            "sha256": digest,
            "tag": "selftest-tag",
            "boot_timeout_s": 120,
        }))
        cfg = load_config(config_path)
        assert cfg.image == (root / "test.img").resolve()
        assert cfg.boot_timeout_s == 120
        assert cfg.serial == DEFAULT_SERIAL
        ok("load config and resolve relative image")
        config_path.write_text(json.dumps({"image": "test.img", "typo": 1}))
        expect_error("reject unknown config key", Refusal, lambda: load_config(config_path))
        ok("validate config rules")
        validate_config(cfg, require_tag=True)
        expect_error("reject unsafe tag", Refusal, lambda: sanitize_tag("../escape"))
        expect_error("reject leading-dot tag", Refusal, lambda: sanitize_tag(".hidden"))
        expect_error(
            "reject STOP_ALL_TESTS tag collision",
            Refusal,
            lambda: sanitize_tag("STOP_ALL_TESTS"),
        )

        # --- STOP / guards ----------------------------------------------
        stop = root / "STOP_ALL_TESTS"
        assert not stop_present(stop)
        stop.write_text("test\n")
        assert stop_present(stop)
        ok("STOP presence helper")

        assert_safe_fastboot(["fastboot", "devices"])
        assert_safe_fastboot(["fastboot", "-s", "serial", "boot", "image.img"])
        assert_safe_fastboot(["fastboot", "-s", "serial", "reboot"])
        ok("fastboot allowlist accepts read-only/boot verbs")
        for bad in (
            ["fastboot", "flash", "boot", "x.img"],
            ["fastboot", "erase", "boot"],
            ["fastboot", "-s", "s", "format", "userdata"],
            ["fastboot", "oem", "unlock"],
        ):
            expect_error(
                f"fastboot allowlist rejects {' '.join(bad[1:])}",
                Refusal,
                lambda bad=bad: assert_safe_fastboot(bad),
            )

        # --- parsers -----------------------------------------------------
        entries = parse_adb_devices(
            "List of devices attached\n"
            "* daemon not running; starting now at tcp:5037\n"
            "* daemon started successfully\n"
            "7f95dee9\tdevice usb:1-1 product:x model:y\n"
        )
        assert entries == [("7f95dee9", "device", "7f95dee9\tdevice usb:1-1 product:x model:y")]
        assert parse_adb_devices("List of devices attached\n") == []
        assert parse_battery_level("  level: 87\n  scale: 100\n") == 87
        assert parse_battery_level("no battery") is None
        ok("ADB and battery parsers")

        # --- offline runner guard ---------------------------------------
        original_run = subprocess.run
        calls = []

        def forbidden_run(*args, **kwargs):
            calls.append((args, kwargs))
            raise AssertionError("subprocess.run was invoked in offline self-test")

        subprocess.run = forbidden_run
        try:
            runner = Runner(device_enabled=False)
            expect_error(
                "offline runner blocks adb",
                DeviceCommandBlocked,
                lambda: runner.run(["adb", "devices"]),
            )
        finally:
            subprocess.run = original_run
        assert calls == []
        ok("offline mode never invokes device commands")

        # --- fake ADB simulation (still no subprocess/device) -------------
        class FakeRunner:
            def __init__(self):
                self.log_path = None

            def _log(self, message):
                pass

            def run(self, argv, timeout=20):
                if argv[:2] == ["adb", "devices"]:
                    payload = (
                        b"List of devices attached\n"
                        b"7f95dee9\tdevice usb:1-1 product:x model:y\n"
                    )
                    return Result(argv, 0, payload, b"")
                return Result(argv, 0, b"", b"")

            def adb(self, args, timeout=20):
                text = self.adb_text(args, timeout)
                return Result(
                    ["adb", "-s", DEFAULT_SERIAL, *args],
                    0,
                    text.encode(),
                    b"",
                )

            def adb_text(self, args, timeout=20, check=False):
                mapping = {
                    ("get-state",): "device",
                    ("shell", "uname", "-r"): "4.19.325-perf+",
                    ("shell", "uname", "-v"): "#155 SMP PREEMPT",
                    ("shell", "uname", "-a"): "Linux localhost 4.19.325-perf+ #155",
                    ("shell", "getprop", "sys.boot_completed"): "1",
                    ("shell", "getprop", "ro.product.model"): EXPECTED_MODEL,
                    ("shell", "getprop", "ro.product.device"): EXPECTED_DEVICE,
                    ("shell", "getprop", "ro.board.platform"): EXPECTED_SOC,
                    ("shell", "getprop", "ro.build.version.incremental"): EXPECTED_BUILD,
                    ("shell", "getprop", "ro.boot.slot_suffix"): "_a",
                    ("shell", "cat", "/proc/sys/kernel/random/boot_id"): "stock-boot-1",
                    ("shell", "dumpsys", "battery"): "  level: 88\n  scale: 100\n",
                    ("shell", "ls -la /sys/fs/pstore 2>/dev/null || su -c 'ls -la /sys/fs/pstore'"): "total 0\n",
                    ("shell", "cat /proc/partitions 2>/dev/null || su -c 'cat /proc/partitions'"): "major minor #blocks name\n",
                    ("shell", "cat /proc/mounts 2>/dev/null || su -c 'cat /proc/mounts'"): "",
                    ("shell", "cat /proc/cmdline 2>/dev/null || su -c 'cat /proc/cmdline'"): (
                        "androidboot.hardware=qcom androidboot.serialno=7f95dee9"
                    ),
                    ("shell", "test -f /init.recovery.qcom.rc && echo yes || echo no"): "no",
                    ("shell", "id"): "uid=0(root) gid=0(root)",
                    ("shell", "getprop | grep -E 'ro.boot.(verifiedbootstate|flash.locked|vbmeta.device_state|bootmode|bootreason)'"): "",
                }
                return mapping.get(tuple(args), "")

            def fastboot(self, args, timeout=20):
                return Result(["fastboot", *args], 0, b"", b"")

        fake = FakeRunner()
        cfg2 = Config(
            image=Path("/nonexistent/fake.img"),
            sha256="0" * 64,
            tag="selftest-fake",
            serial=DEFAULT_SERIAL,
            boot_timeout_s=10,
            restore_timeout_s=5,
            poll_interval_s=1,
        )
        original_stop = STOP_FILE
        with tempfile.TemporaryDirectory() as stop_temporary:
            STOP_FILE = Path(stop_temporary) / "STOP_ALL_TESTS"
            try:
                pre = preflight(fake, cfg2)
            finally:
                STOP_FILE = original_stop
        assert pre["checks"]["kernel_stock"]
        assert pre["checks"]["battery_sufficient"]
        assert pre["battery_level"] == 88
        ok("offline fake preflight accepts stock identity")

        with tempfile.TemporaryDirectory() as temporary:
            fake_evidence = Path(temporary)
            fake_stop = original_stop
            STOP_FILE = fake_evidence / "STOP_ALL_TESTS"
            try:
                poll = poll_and_capture(fake, cfg2, fake_evidence)
                assert poll["stock_restored"] is True
                assert poll["stock_normal_seen"] is True
                assert len(poll["captures"]) == 1
                capture_dir = Path(poll["captures"][0]["directory"])
                assert (capture_dir / "uname-r.txt").exists()
                assert (capture_dir / "proc-partitions.txt").exists()
                assert (capture_dir / "pstore-ls.txt").exists()
                assert (capture_dir / "identity.json").exists()
                post = post_check(fake, cfg2)
                assert post["ok"] is True
            finally:
                STOP_FILE = fake_stop
            ok("offline fake poll/capture/post-check")

    # 27: the initial fastboot transition must not trigger a reboot; only a
    # reappearance after an absent poll does.
    st = {
        "fastboot_seen": False,
        "fastboot_initial_seen": False,
        "fastboot_absent_after_boot": False,
        "fastboot_absent_since": None,
        "fastboot_grace_reappearance": False,
        "fastboot_reappeared": False,
        "fastboot_reboot_requested": False,
    }
    assert fastboot_poll_decision(st, True, 0.0) is None
    assert st["fastboot_initial_seen"] is True
    assert st["fastboot_reboot_requested"] is False
    assert fastboot_poll_decision(st, False, 2.0) is None
    assert st["fastboot_absent_after_boot"] is True
    assert st["fastboot_absent_since"] == 2.0
    # Brief handoff reappearance inside the grace window: no reboot.
    assert fastboot_poll_decision(st, True, 4.0) is None
    assert st["fastboot_grace_reappearance"] is True
    assert st["fastboot_reboot_requested"] is False
    assert st["fastboot_absent_since"] is None
    # Continuous absence for > grace, then a real reappearance.
    assert fastboot_poll_decision(st, False, 6.0) is None
    assert st["fastboot_absent_since"] == 6.0
    assert fastboot_poll_decision(st, True, 18.0) == "reappeared"
    assert st["fastboot_reboot_requested"] is True
    assert fastboot_poll_decision(st, True, 20.0) is None
    ok("fastboot handoff grace: brief reappearance ignored, real one reboots once")

    # 28: stock identity must not be satisfied by uname -r alone.
    cfg_stock = Config(expected_kernel=DEFAULT_KERNEL)
    stock = {
        "kernel_release": DEFAULT_KERNEL,
        "kernel_version": "#155 SMP PREEMPT Tue Nov 10 11:31:45 CST 2026",
        "model": EXPECTED_MODEL,
        "device": EXPECTED_DEVICE,
        "soc": EXPECTED_SOC,
        "build": EXPECTED_BUILD,
    }
    assert stock_identity_matches(stock, cfg_stock)
    for field, bad in (
        ("kernel_version", "#154 SMP PREEMPT"),
        ("build", "OTHER-BUILD"),
        ("model", "OTHER-MODEL"),
        ("soc", "other-soc"),
    ):
        mutated = dict(stock)
        mutated[field] = bad
        assert not stock_identity_matches(mutated, cfg_stock), field
    ok("stock identity requires release + #155 + model/device/soc/build")

    # 29: the poll-phase fastboot-reboot latch must carry into restore, so
    # the whole run cannot request a second fastboot reboot.
    class FastbootFake:
        def __init__(self):
            self.calls = []

        def _log(self, message):
            pass

        def run(self, argv, timeout=20):
            if argv[:2] == ["adb", "devices"]:
                return Result(argv, 0, b"List of devices attached\n", b"")
            if argv[:2] == ["fastboot", "devices"]:
                return Result(argv, 0, b"7f95dee9\tfastboot\n", b"")
            return Result(argv, 0, b"", b"")

        def fastboot(self, args, timeout=20):
            self.calls.append(list(args))
            return Result(["fastboot", *args], 0, b"", b"")

    with tempfile.TemporaryDirectory() as temporary:
        cfg_restore = Config(restore_timeout_s=1, poll_interval_s=1)
        used = FastbootFake()
        wait_for_stock(used, cfg_restore, Path(temporary), fastboot_reboot_used=True)
        assert used.calls == [], used.calls
        unused = FastbootFake()
        wait_for_stock(unused, cfg_restore, Path(temporary), fastboot_reboot_used=False)
        assert len(unused.calls) == 1 and unused.calls[0] == ["reboot"], unused.calls
    ok("cross-phase fastboot reboot latch allows at most one reboot")

    print(f"SELF_TEST_OK checks={len(checks)}")
    return 0


# ---------------------------------------------------------------------------
# main
# ---------------------------------------------------------------------------

def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--config", type=Path, help="JSON config; CLI values override")
    parser.add_argument("--image", type=Path, help="E4 boot image")
    parser.add_argument("--sha256", help="pinned SHA256 of the E4 image")
    parser.add_argument("--tag", help="evidence directory name under exp-boot1/device-logs")
    parser.add_argument("--serial", help="target ADB/fastboot serial")
    parser.add_argument("--expected-kernel", help="stock kernel release to verify")
    parser.add_argument("--expected-header-version", type=int)
    parser.add_argument("--min-battery", type=int)
    parser.add_argument("--boot-timeout", type=int, dest="boot_timeout_s")
    parser.add_argument("--restore-timeout", type=int, dest="restore_timeout_s")
    parser.add_argument("--fastboot-timeout", type=int, dest="fastboot_timeout_s")
    parser.add_argument("--fastboot-entry-timeout", type=int, dest="fastboot_entry_timeout_s")
    parser.add_argument("--poll-interval", type=int, dest="poll_interval_s")
    parser.add_argument("--dry-run", action="store_true", help="local checks only; no adb/fastboot")
    parser.add_argument("--self-test", action="store_true", help="offline unit checks; no device")
    parser.add_argument(
        "--execute",
        action="store_true",
        help="required for a real run; execution also requires separate approval",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.self_test:
        try:
            return self_test()
        except Exception as error:  # noqa: BLE001 - report a clean failure
            print(f"SELF_TEST_FAIL: {type(error).__name__}: {error}", file=sys.stderr)
            return 1

    try:
        cfg = build_config(args)
        validate_config(cfg, require_tag=not args.dry_run)
        set_serial(cfg.serial)
        if stop_present():
            raise Refusal(f"STOP_ALL_TESTS present: {STOP_FILE}")
        image_info = verify_image(cfg.image, cfg.sha256, cfg.expected_header_version)
        if args.dry_run:
            print_plan(cfg, image_info)
            return 0
        if not args.execute:
            raise Refusal(
                "real execution requires --execute and separate explicit approval; "
                "use --dry-run for local checks"
            )

        for tool in ("adb", "fastboot"):
            if shutil.which(tool) is None:
                raise Refusal(f"required host tool not found in PATH: {tool}")
        free = shutil.disk_usage(LOGS).free
        if free < MIN_HOST_FREE_BYTES:
            raise Refusal(f"insufficient host free space: {free} bytes")

        evidence = LOGS / cfg.tag
        if (evidence / "execution-started.json").exists():
            raise Refusal(
                f"evidence guard: {evidence / 'execution-started.json'} already exists; "
                "this tag already started a boot and will not be retried"
            )
        evidence.mkdir(parents=True, exist_ok=True)
        runner = Runner(evidence / "host.log")
        write_json(evidence / "image-verify.json", image_info)

        try:
            pre = preflight(runner, cfg)
        except HarnessError as error:
            write_json(evidence / "preflight-failure.json", {
                "failed_at": now_iso(),
                "error": str(error),
                "stop_present": stop_present(),
            })
            return emit_summary(
                "FAIL", f"preflight refused: {error}", evidence, cfg, image_info
            )
        write_preflight(evidence, pre)

        # Enter fastboot exactly once, with a bounded wait.
        try:
            if stop_present():
                raise Refusal("STOP_ALL_TESTS appeared before fastboot entry")
            result = runner.adb(["reboot", "bootloader"], timeout=20)
            (evidence / "adb-reboot-bootloader.txt").write_bytes(result.combined())
            wait_for_fastboot(runner, cfg, evidence)
        except HarnessError as error:
            entry_recovery: dict = {}
            if fastboot_target_present(runner, cfg.serial, timeout=10):
                try:
                    runner.fastboot(["reboot"], timeout=30)
                    entry_recovery["fastboot_reboot"] = "requested"
                except Exception as reboot_error:  # noqa: BLE001 - record only
                    entry_recovery["fastboot_reboot_error"] = str(reboot_error)
                restore = wait_for_stock(
                    runner, cfg, evidence, fastboot_reboot_used=True
                )
            else:
                restore = {"stock_restored": False, "note": "not in fastboot"}
            trip_stop(f"fastboot entry failed: {error}", cfg.tag)
            post = post_check(runner, cfg)
            return emit_summary(
                "FAIL", f"fastboot entry failed: {error}", evidence, cfg,
                image_info, pre, restore=restore, post=post, extra=entry_recovery,
            )

        if stop_present():
            # The device is already in fastboot, so a normal reboot is the
            # bounded, non-writing way to return it to the stock slot.
            stop_reboot: dict = {}
            try:
                runner.fastboot(["reboot"], timeout=30)
            except Exception as error:  # noqa: BLE001 - record only
                stop_reboot["stop_reboot_error"] = str(error)
            restore = wait_for_stock(
                runner, cfg, evidence, fastboot_reboot_used=True
            )
            post = post_check(runner, cfg)
            return emit_summary(
                "FAIL",
                "STOP_ALL_TESTS appeared after fastboot entry; boot not attempted; "
                "one fastboot reboot requested and bounded stock wait performed",
                evidence, cfg, image_info, pre, restore=restore, post=post,
                extra=stop_reboot,
            )

        boot = None
        poll = None
        restore = None
        post = None
        extra: dict = {}
        verdict = "FAIL"
        reason = ""

        try:
            boot = execute_boot(runner, cfg, image_info, evidence, pre)
        except (HarnessError, OSError) as error:
            trip_stop(f"fastboot boot failed: {error}", cfg.tag)
            # One bounded recovery attempt: fastboot reboot is not a write.
            try:
                runner.fastboot(["reboot"], timeout=30)
            except Exception:  # noqa: BLE001 - best effort only
                pass
            restore = wait_for_stock(
                runner, cfg, evidence, fastboot_reboot_used=True
            )
            post = post_check(runner, cfg)
            return emit_summary(
                "FAIL", f"fastboot boot failed: {error}", evidence, cfg,
                image_info, pre, boot, None, restore, post,
            )

        if boot["returncode"] != 0 or boot["timed_out"]:
            trip_stop(
                f"fastboot boot rc={boot['returncode']} timed_out={boot['timed_out']}",
                cfg.tag,
            )
            try:
                runner.fastboot(["reboot"], timeout=30)
            except Exception:  # noqa: BLE001 - best effort only
                pass
            restore = wait_for_stock(
                runner, cfg, evidence, fastboot_reboot_used=True
            )
            post = post_check(runner, cfg)
            return emit_summary(
                "FAIL",
                f"fastboot boot returned rc={boot['returncode']} "
                f"timed_out={boot['timed_out']}",
                evidence, cfg, image_info, pre, boot, None, restore, post,
            )

        try:
            poll = poll_and_capture(runner, cfg, evidence)
        except Exception as error:  # noqa: BLE001 - preserve evidence, then assess
            extra["poll_error"] = f"{type(error).__name__}: {error}"
            poll = poll or {"adb_seen": False, "timeout": True, "poll_error": extra["poll_error"]}

        if poll.get("edl_seen"):
            trip_stop("EDL USB ID observed during poll", cfg.tag)
            post = post_check(runner, cfg)
            return emit_summary(
                "FAIL", "EDL USB ID observed; no EDL/fastboot recovery attempted",
                evidence, cfg, image_info, pre, boot, poll, None, post, extra,
            )

        # If the experiment is still ADB-visible but did not complete, request
        # exactly one reboot (the device returned, so a bounded restore is safe).
        if poll.get("experiment_adb_seen") and not poll.get("stock_restored"):
            if not poll.get("reboot_requested"):
                try:
                    runner.adb(["reboot"], timeout=20)
                    poll["reboot_requested"] = True
                    append_timeline(
                        evidence / "usb-timeline.log",
                        f"{now_iso()} requested adb reboot after bounded experiment window",
                    )
                except Exception as error:  # noqa: BLE001 - record only
                    extra["final_reboot_error"] = str(error)
            restore = wait_for_stock(
                runner, cfg, evidence,
                fastboot_reboot_used=bool(poll.get("fastboot_reboot_requested")),
            )

        elif poll.get("timeout") or not poll.get("stock_restored"):
            # Fastboot may have returned after the window; one bounded reboot.
            if poll.get("fastboot_seen"):
                restore = wait_for_stock(
                    runner, cfg, evidence,
                    fastboot_reboot_used=bool(poll.get("fastboot_reboot_requested")),
                )
            else:
                restore = {"stock_restored": False, "timeout": True}

        post = post_check(runner, cfg)
        if poll.get("anomaly") or (restore and restore.get("anomaly")):
            verdict = "FAIL"
            reason = (
                poll.get("anomaly")
                or (restore or {}).get("anomaly")
                or "device anomaly during restore"
            )
            if not post.get("stop_present"):
                trip_stop(f"device anomaly: {reason}", cfg.tag)
                post = post_check(runner, cfg)
        elif post.get("ok"):
            verdict = "PASS"
            reason = (
                "stock normal restored and verified; no STOP; "
                f"experiment_adb_seen={poll.get('experiment_adb_seen')}"
            )
        elif poll.get("timeout") and not poll.get("stock_restored") and not post.get("stop_present"):
            verdict = "PARTIAL"
            reason = (
                "bounded boot window elapsed without verified stock restore; "
                "no device writes were attempted by this harness"
            )
            trip_stop("bounded boot window elapsed without verified stock restore", cfg.tag)
            post = post_check(runner, cfg)
        else:
            verdict = "FAIL"
            reason = "post-run stock verification failed"
            if not post.get("stop_present"):
                trip_stop(
                    "post-run stock verification failed: "
                    f"kernel={post.get('kernel_release')} "
                    f"boot_completed={post.get('boot_completed')} "
                    f"recovery={post.get('recovery')}",
                    cfg.tag,
                )
                post = post_check(runner, cfg)

        # Final guard: a clean PASS requires no STOP and normal stock.
        if verdict == "PASS" and (stop_present() or not post.get("ok")):
            verdict = "FAIL"
            reason = "final guard failed: STOP present or stock verification changed"

        return emit_summary(
            verdict, reason, evidence, cfg, image_info, pre, boot, poll, restore, post, extra
        )

    except (Refusal, ImageError, HarnessError) as error:
        return emit_summary("FAIL", str(error), None, locals().get("cfg"))
    except OSError as error:
        return emit_summary(
            "FAIL", f"host I/O error: {error}", None, locals().get("cfg")
        )
    except KeyboardInterrupt:
        return emit_summary(
            "PARTIAL", "operator interrupted; inspect device state before any retry",
            None, locals().get("cfg"),
        )


if __name__ == "__main__":
    raise SystemExit(main())
