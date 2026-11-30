#!/usr/bin/env bash
set -Eeuo pipefail

# One-shot, read-only post-recovery capture. All device output is streamed to
# host files with adb exec-out; no device-side temporary file is created.

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
FX3_DIR="$(cd -- "$SCRIPT_DIR/.." && pwd)"
DEFAULT_STOP="$FX3_DIR/exp-boot1/device-logs/STOP_ALL_TESTS"
SERIAL="7f95dee9"
OUT_ROOT=""
STOP_FILE="$DEFAULT_STOP"
ADB_BIN="${ADB_BIN:-adb}"

usage() {
  cat <<'EOF'
Usage: capture_recovery.sh --out-root HOST_DIR [--serial SERIAL]
                           [--stop-file HOST_FILE] [--adb ADB_EXECUTABLE]

Creates one UTC timestamped capture directory under HOST_DIR. The default
historical Find X3 serial is 7f95dee9. STOP_ALL_TESTS must already exist and
is only read and hash-checked; this script never removes or edits it.
EOF
}

while (($#)); do
  case "$1" in
    --out-root) OUT_ROOT="${2:?missing value for --out-root}"; shift 2 ;;
    --serial) SERIAL="${2:?missing value for --serial}"; shift 2 ;;
    --stop-file) STOP_FILE="${2:?missing value for --stop-file}"; shift 2 ;;
    --adb) ADB_BIN="${2:?missing value for --adb}"; shift 2 ;;
    -h|--help) usage; exit 0 ;;
    *) echo "unknown argument: $1" >&2; usage >&2; exit 2 ;;
  esac
done

if [[ -z "$OUT_ROOT" ]]; then
  echo "--out-root is required" >&2
  exit 2
fi

mkdir -p -- "$OUT_ROOT"
STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
RUN_DIR="$OUT_ROOT/recovery-$STAMP"
suffix=0
while ! mkdir -- "$RUN_DIR" 2>/dev/null; do
  suffix=$((suffix + 1))
  RUN_DIR="$OUT_ROOT/recovery-$STAMP-$suffix"
done
mkdir -p -- "$RUN_DIR/raw" "$RUN_DIR/identity"
COMMANDS_FILE="$RUN_DIR/command-status.tsv"
: > "$COMMANDS_FILE"

STATUS="failed"
FAIL_REASON="capture did not reach completion"
START_UTC="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
COMPLETED_UTC=""
STOP_SHA_BEFORE=""
STOP_SHA_AFTER=""
STOP_PRESENT_BEFORE=false
STOP_PRESENT_AFTER=false
BOOT_ID_BEFORE=""
BOOT_ID_AFTER=""
SERIAL_TRANSPORT=""
HASH_CHECK_OK=false
IMAGE_SIZE_BYTES=""
IMAGE_SHA256=""

record_command() {
  local name="$1" rc="$2" description="$3"
  printf '%s\t%s\t%s\n' "$name" "$rc" "$description" >> "$COMMANDS_FILE"
}

run_host_file() {
  local name="$1" destination="$2"; shift 2
  local rc=0
  if "$@" > "$destination" 2> "$destination.stderr"; then rc=0; else rc=$?; fi
  record_command "$name" "$rc" "$*"
  return "$rc"
}

run_shell_file() {
  local name="$1" remote="$2" destination="$3"
  local rc=0
  if "$ADB_BIN" -s "$SERIAL" shell "$remote" > "$destination" 2> "$destination.stderr"; then rc=0; else rc=$?; fi
  record_command "$name" "$rc" "adb -s $SERIAL shell $remote"
  return "$rc"
}

run_exec_file() {
  local name="$1" remote="$2" destination="$3"
  local rc=0
  if "$ADB_BIN" -s "$SERIAL" exec-out su -c "$remote" > "$destination" 2> "$destination.stderr"; then rc=0; else rc=$?; fi
  record_command "$name" "$rc" "adb -s $SERIAL exec-out su -c $remote"
  return "$rc"
}

read_value() {
  tr -d '\r\n' < "$1"
}

sha_file() {
  sha256sum -- "$1" | awk '{print $1}'
}

finish() {
  local original_rc=$?
  trap - EXIT
  COMPLETED_UTC="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
  STOP_PRESENT_AFTER=false
  if [[ -f "$STOP_FILE" ]]; then
    STOP_PRESENT_AFTER=true
    STOP_SHA_AFTER="$(sha_file "$STOP_FILE" 2>/dev/null || true)"
  fi
  if [[ "$STATUS" == "complete" && ( "$STOP_PRESENT_AFTER" != true || "$STOP_SHA_AFTER" != "$STOP_SHA_BEFORE" ) ]]; then
    STATUS="failed"
    FAIL_REASON="STOP_ALL_TESTS changed or disappeared during capture"
    original_rc=1
  fi
  export RUN_DIR SERIAL STATUS FAIL_REASON START_UTC COMPLETED_UTC STOP_FILE STOP_SHA_BEFORE STOP_SHA_AFTER
  export STOP_PRESENT_BEFORE STOP_PRESENT_AFTER BOOT_ID_BEFORE BOOT_ID_AFTER SERIAL_TRANSPORT
  export HASH_CHECK_OK IMAGE_SIZE_BYTES IMAGE_SHA256 COMMANDS_FILE
  python3 - <<'PY' || original_rc=1
import hashlib, json, os, pathlib, re

run = pathlib.Path(os.environ["RUN_DIR"])
def file_info(path):
    p = pathlib.Path(path)
    if not p.is_file():
        return {"path": str(p), "present": False, "size_bytes": None, "sha256": None, "sha256_recheck": None, "hash_stable": False}
    def digest():
        h = hashlib.sha256()
        with p.open("rb") as f:
            for block in iter(lambda: f.read(1024 * 1024), b""):
                h.update(block)
        return h.hexdigest()
    first, second = digest(), digest()
    return {"path": str(p), "present": True, "size_bytes": p.stat().st_size,
            "sha256": first, "sha256_recheck": second, "hash_stable": first == second}

commands = []
cmdfile = pathlib.Path(os.environ["COMMANDS_FILE"])
if cmdfile.exists():
    for line in cmdfile.read_text(errors="replace").splitlines():
        parts = line.split("\t", 2)
        if len(parts) == 3:
            try: rc = int(parts[1])
            except ValueError: rc = None
            commands.append({"name": parts[0], "exit_code": rc, "command": parts[2]})

files = {}
for key, rel in {
    "reserve5_post": "raw/oplusreserve5-post.img",
    "boot_dmesg_post": "raw/proc-boot_dmesg-post.raw",
    "cmdline": "raw/proc-cmdline.raw",
    "pstore_listing": "raw/pstore-listing.txt",
}.items():
    files[key] = file_info(run / rel)

identity = {}
for key in ("adb-serial", "root-uid", "model", "device", "board-platform", "boot-hardware",
            "hardware", "soc-model", "kernel-release", "kernel-version", "build-incremental",
            "boot-completed", "slot-suffix", "boot-id-before", "boot-id-after"):
    p = run / "identity" / f"{key}.txt"
    if p.exists(): identity[key.replace("-", "_")] = p.read_text(errors="replace").strip()

manifest = {
    "schema_version": 1,
    "capture_status": os.environ["STATUS"],
    "failure_reason": os.environ["FAIL_REASON"] or None,
    "started_utc": os.environ["START_UTC"],
    "completed_utc": os.environ["COMPLETED_UTC"],
    "read_only": True,
    "device_action": "adb shell/exec-out read-only collection; no reboot, push, sync, or device temp file",
    "serial_expected": os.environ["SERIAL"],
    "serial_transport": os.environ["SERIAL_TRANSPORT"] or None,
    "identity": identity,
    "same_boot_id": bool(os.environ["BOOT_ID_BEFORE"] and os.environ["BOOT_ID_BEFORE"] == os.environ["BOOT_ID_AFTER"]),
    "boot_id_before": os.environ["BOOT_ID_BEFORE"] or None,
    "boot_id_after": os.environ["BOOT_ID_AFTER"] or None,
    "stop_all_tests": {
        "path": os.environ["STOP_FILE"],
        "present_before": os.environ["STOP_PRESENT_BEFORE"] == "true",
        "present_after": os.environ["STOP_PRESENT_AFTER"] == "true",
        "sha256_before": os.environ["STOP_SHA_BEFORE"] or None,
        "sha256_after": os.environ["STOP_SHA_AFTER"] or None,
        "unchanged": bool(os.environ["STOP_SHA_BEFORE"] and os.environ["STOP_SHA_BEFORE"] == os.environ["STOP_SHA_AFTER"]),
    },
    "reserve5_size_bytes": int(os.environ["IMAGE_SIZE_BYTES"]) if os.environ["IMAGE_SIZE_BYTES"].isdigit() else None,
    "reserve5_sha256": os.environ["IMAGE_SHA256"] or None,
    "hash_check_ok": os.environ["HASH_CHECK_OK"] == "true",
    "files": files,
    "commands": commands,
}
(run / "capture_manifest.json").write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n")
PY
  printf 'CAPTURE_DIR=%s\n' "$RUN_DIR"
  if ((original_rc != 0)); then exit "$original_rc"; fi
  exit 0
}
trap finish EXIT

if [[ -f "$STOP_FILE" ]]; then
  STOP_PRESENT_BEFORE=true
  STOP_SHA_BEFORE="$(sha_file "$STOP_FILE")"
else
  FAIL_REASON="STOP_ALL_TESTS is not present at $STOP_FILE"
  exit 1
fi

if ! run_host_file adb_devices "$RUN_DIR/adb-devices.txt" "$ADB_BIN" devices -l; then
  FAIL_REASON="adb devices -l failed"
  exit 1
fi
if ! awk -v serial="$SERIAL" '$1 == serial && $2 == "device" { n++ } END { exit !(n == 1) }' "$RUN_DIR/adb-devices.txt"; then
  FAIL_REASON="expected exactly one authorized adb transport for serial $SERIAL"
  exit 1
fi
if ! run_host_file adb_get_serialno "$RUN_DIR/identity/adb-serial.txt" "$ADB_BIN" -s "$SERIAL" get-serialno; then
  FAIL_REASON="adb get-serialno failed"
  exit 1
fi
SERIAL_TRANSPORT="$(read_value "$RUN_DIR/identity/adb-serial.txt")"
if [[ "$SERIAL_TRANSPORT" != "$SERIAL" ]]; then
  FAIL_REASON="adb transport serial mismatch: got $SERIAL_TRANSPORT expected $SERIAL"
  exit 1
fi

identity_command() {
  local key="$1" remote="$2" destination="$RUN_DIR/identity/$1.txt"
  if ! run_shell_file "identity_$key" "$remote" "$destination"; then
    FAIL_REASON="identity command failed: $remote"
    exit 1
  fi
}

identity_command root-uid "su -c 'id -u'"
identity_command model "getprop ro.product.model"
identity_command device "getprop ro.product.device"
identity_command board-platform "getprop ro.board.platform"
identity_command boot-hardware "getprop ro.boot.hardware"
identity_command hardware "getprop ro.hardware"
identity_command soc-model "getprop ro.soc.model"
identity_command kernel-release "uname -r"
identity_command kernel-version "uname -v"
identity_command build-incremental "getprop ro.build.version.incremental"
identity_command boot-completed "getprop sys.boot_completed"
identity_command slot-suffix "getprop ro.boot.slot_suffix"
identity_command boot-id-before "cat /proc/sys/kernel/random/boot_id"
BOOT_ID_BEFORE="$(read_value "$RUN_DIR/identity/boot-id-before.txt")"

model="$(read_value "$RUN_DIR/identity/model.txt")"
device="$(read_value "$RUN_DIR/identity/device.txt")"
platform="$(read_value "$RUN_DIR/identity/board-platform.txt")"
boot_hardware="$(read_value "$RUN_DIR/identity/boot-hardware.txt")"
hardware="$(read_value "$RUN_DIR/identity/hardware.txt")"
soc="$(read_value "$RUN_DIR/identity/soc-model.txt")"
release="$(read_value "$RUN_DIR/identity/kernel-release.txt")"
version="$(read_value "$RUN_DIR/identity/kernel-version.txt")"
build="$(read_value "$RUN_DIR/identity/build-incremental.txt")"
completed="$(read_value "$RUN_DIR/identity/boot-completed.txt")"
root_uid="$(read_value "$RUN_DIR/identity/root-uid.txt")"
if [[ "$root_uid" != "0" || "$model" != "PEDM00" || "$device" != "OP4E5D" ||
      "$release" != "4.19.325-perf+" || "$version" != *"#155"* || "$completed" != "1" ||
      -z "$BOOT_ID_BEFORE" || "$build" != "C.3601857-f47121-f4775e" ]]; then
  FAIL_REASON="device identity/stock-boot gate failed (uid/model/device/kernel/build/boot_completed/boot_id)"
  exit 1
fi
if [[ "${platform,,}" != *kona* && "${boot_hardware,,}" != *kona* && "${hardware,,}" != *kona* && "${soc,,}" != *kona* ]]; then
  FAIL_REASON="SoC/platform identity does not include kona"
  exit 1
fi

if ! run_exec_file reserve5_post "cat /dev/block/sdf17" "$RUN_DIR/raw/oplusreserve5-post.img"; then
  FAIL_REASON="read of /dev/block/sdf17 failed; preserving partial host output"
  exit 1
fi
IMAGE_SIZE_BYTES="$(stat -c %s "$RUN_DIR/raw/oplusreserve5-post.img")"
if [[ "$IMAGE_SIZE_BYTES" != "67108864" ]]; then
  FAIL_REASON="reserve5 size mismatch: got $IMAGE_SIZE_BYTES expected 67108864"
  exit 1
fi
IMAGE_SHA256="$(sha_file "$RUN_DIR/raw/oplusreserve5-post.img")"
IMAGE_SHA256_RECHECK="$(sha_file "$RUN_DIR/raw/oplusreserve5-post.img")"
if [[ ! "$IMAGE_SHA256" =~ ^[0-9a-f]{64}$ || "$IMAGE_SHA256" != "$IMAGE_SHA256_RECHECK" ]]; then
  FAIL_REASON="reserve5 SHA-256 calculation/recheck failed"
  exit 1
fi
HASH_CHECK_OK=true

if ! run_exec_file boot_dmesg_post "cat /proc/boot_dmesg" "$RUN_DIR/raw/proc-boot_dmesg-post.raw"; then
  FAIL_REASON="read of /proc/boot_dmesg failed"
  exit 1
fi
if [[ ! -s "$RUN_DIR/raw/proc-boot_dmesg-post.raw" ]]; then
  FAIL_REASON="same-boot /proc/boot_dmesg is empty"
  exit 1
fi
if ! run_exec_file cmdline "cat /proc/cmdline" "$RUN_DIR/raw/proc-cmdline.raw"; then
  FAIL_REASON="read of /proc/cmdline failed"
  exit 1
fi
if [[ ! -s "$RUN_DIR/raw/proc-cmdline.raw" ]]; then
  FAIL_REASON="/proc/cmdline is empty"
  exit 1
fi
# pstore may legitimately be empty or unavailable; preserve its command status.
run_exec_file pstore_listing "ls -lan /sys/fs/pstore" "$RUN_DIR/raw/pstore-listing.txt" || true

identity_command boot-id-after "cat /proc/sys/kernel/random/boot_id"
BOOT_ID_AFTER="$(read_value "$RUN_DIR/identity/boot-id-after.txt")"
if [[ -z "$BOOT_ID_AFTER" || "$BOOT_ID_AFTER" != "$BOOT_ID_BEFORE" ]]; then
  FAIL_REASON="boot_id changed or disappeared during capture"
  exit 1
fi

# Re-hash every primary capture and fail closed on any host-side mismatch.
for raw in "$RUN_DIR/raw/oplusreserve5-post.img" "$RUN_DIR/raw/proc-boot_dmesg-post.raw" "$RUN_DIR/raw/proc-cmdline.raw"; do
  first="$(sha_file "$raw")"
  second="$(sha_file "$raw")"
  if [[ ! "$first" =~ ^[0-9a-f]{64}$ || "$first" != "$second" ]]; then
    FAIL_REASON="capture SHA-256 recheck failed for $raw"
    exit 1
  fi
done

STATUS="complete"
FAIL_REASON=""
exit 0
