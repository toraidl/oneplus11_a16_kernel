# E4 safe execution, capture, and rollback runbook

Date: 2026-11-30  
Scope: offline design only. No device action, image build, flash, or test was run while preparing this document.

## Execution disposition

**NO-GO under an absolute “no partition writes” rule.** `fastboot boot` sends the image to RAM and does not write the boot partition, but E4 uses the stock `/fstab.qcom` entry for `/metadata` with `check,formattable,first_stage_mount`. The stock init/fs_mgr path can run `e2fsck -y`; if first-stage metadata mounting fails, the system may proceed and a later stage may format it. Android startup can also write data partitions. Therefore the E4 image cannot guarantee zero partition writes. Do not run E4 while the no-write rule includes these automatic side effects.

The commands below are the conditional runbook if the experiment is separately authorized with the metadata/system-write risk accepted. They still prohibit host-issued `flash`, `erase`, `format`, `dd of=`, and all other partition-write commands. If the rule remains absolute, stop at gate G0 and do not execute the boot command.

The archived 16 MiB `metadata.img` is **evidence only**. It is not a restoration image and must never be written back. A changed or unavailable post-run metadata image is a STOP condition; do not restore it with `dd`, fastboot, or any other write path.

## Fixed facts and unresolved inputs

| Item | Known value / interpretation |
|---|---|
| Expected stock state | `uname -r` = `4.19.325-perf+`; `uname -v` contains `#155`; `sys.boot_completed=1` before E4 and after rollback |
| E4 payload | Stock Android 12 first-stage ramdisk + 5.15 kernel + 49 modules; exact image path and SHA-256 are not supplied here and must be pinned from the reviewed E4 artifact before proceeding |
| Stock boot backup | `/home/bruce/kernel_build/fx3_device_analysis/phase2-ufs-e4-backup-20261130/boot.img`; SHA-256 `edc59e6afe62bfc2f98576b59d996b6a57226ae5afb3ca9804ac72911fdecb67` |
| Metadata evidence | `phase2-ufs-e4-backup-20261130/metadata.img`, 16,777,216 bytes, SHA-256 `2f672a580d2f6718b02bab529dc6d1ec12c0420bb4b473f2318de86279228477`; evidence only, not for writeback |
| E3 storage facts | `sda7=metadata`, `sda10=super`; primary LP metadata geometry/checksums passed; metadata is clean ext4 in the archived read-only capture |
| E3 AVB baseline | `vbmeta`, `vbmeta_system`, and `vbmeta_vendor` each report flags `3`; stored authentication hashes do not match recomputed hashes. E3 also records a bootloader `HASH_MISMATCH` on boot data while stock first-stage later mounted successfully on the unlocked/orange baseline. Neither fact proves init cryptographic AVB success. |
| Panic capture | DT describes a 4 MiB ramoops area and both kernels enable PSTORE_RAM. Retention after reset, bootloader scrubbing, and 5.15-to-4.19 cross-kernel readability are unknown until the separate validation in §4 passes |
| Console | UART/serial console unavailable. USB event history and screen observations are auxiliary; neither alone distinguishes panic from a hang or early USB absence |
| STOP gate | The current experiment's authoritative STOP state must be checked before each run. Never clear or rename a STOP marker to pass this gate |

## 1. Preflight gates

Create a unique evidence directory on the host. Set the four required values using the actual, independently verified device and artifact details. The E4 SHA-256 must come from a reviewed manifest, not from hashing an unreviewed image and treating that result as approval.

```bash
set -euo pipefail
RUN_ROOT=/home/bruce/kernel_build/fx3_device_analysis/review-e4-exec-20261130
RUN_ID=$(date -u +%Y%m%dT%H%M%SZ)
RUN_DIR="$RUN_ROOT/runs/$RUN_ID"
mkdir -p "$RUN_DIR"

SERIAL='<confirmed USB serial>'
E4_IMG='<absolute path to reviewed E4 image>'
E4_SHA256='<reviewed E4 image SHA-256>'
ACTIVE_STOP_MARKER='<authoritative active STOP_ALL_TESTS path, if one is defined>'
BACKUP_DIR=/home/bruce/kernel_build/fx3_device_analysis/phase2-ufs-e4-backup-20261130
STOCK_BOOT="$BACKUP_DIR/boot.img"
```

G0. Confirm in the run record whether the no-partition-write rule permits incidental Android/fs_mgr writes. If not, stop here: E4 is NO-GO. Do not treat the read-only metadata backup as permission to proceed.

G1. Confirm the active STOP gate is clear by the established project protocol. Save the marker path and the person/time that checked it. If a STOP marker exists, is ambiguous, or the authoritative path is unknown, abort. The empty new `RUN_DIR` is not evidence that another experiment's STOP state is clear.

After setting `ACTIVE_STOP_MARKER` to the canonical marker path from that protocol, verify it without clearing anything:

```bash
test "$ACTIVE_STOP_MARKER" != '<authoritative active STOP_ALL_TESTS path, if one is defined>'
if test -e "$ACTIVE_STOP_MARKER"; then echo 'STOP_ALL_TESTS present: abort'; exit 1; fi
printf 'STOP marker absent at %s\n' "$ACTIVE_STOP_MARKER" | tee "$RUN_DIR/stop-gate.txt"
```

G2. Identify one physical device, confirm serial and model, and ensure no other device can be targeted accidentally:

```bash
adb devices -l | tee "$RUN_DIR/adb-devices-pre.txt"
adb -s "$SERIAL" get-state | tee "$RUN_DIR/adb-state-pre.txt"
adb -s "$SERIAL" shell 'getprop ro.product.model; getprop ro.product.device; getprop ro.boot.hardware; cat /proc/version; uname -r; uname -v; getprop sys.boot_completed' | tee "$RUN_DIR/stock-identity-pre.txt"
```

Required: intended Find X3/PEDM00 identity, `4.19.325-perf+`, version string containing `#155`, and `sys.boot_completed=1`. Abort on mismatch, `offline`, `unauthorized`, ambiguous serial, or any non-stock kernel. Record the serial; do not use automatic device selection.

G3. Check power and thermal state. Require battery at least 60%, external power connected where stable, and no thermal warning. If the host USB connection is the only power source, record that fact; do not count it as adequate power if the device reports discharging or low battery.

```bash
adb -s "$SERIAL" shell 'dumpsys battery; for f in /sys/class/power_supply/battery/capacity /sys/class/power_supply/battery/status /sys/class/thermal/thermal_zone0/temp; do test ! -r "$f" || { printf "%s=" "$f"; cat "$f"; }; done' | tee "$RUN_DIR/power-pre.txt"
```

G4. Verify the E4 image identity, stock backup and archived evidence without modifying them:

```bash
test -r "$E4_IMG"
printf '%s  %s\n' "$E4_SHA256" "$E4_IMG" | sha256sum -c - | tee "$RUN_DIR/e4-image-sha256.txt"
printf '%s  %s\n' edc59e6afe62bfc2f98576b59d996b6a57226ae5afb3ca9804ac72911fdecb67 "$STOCK_BOOT" | sha256sum -c - | tee "$RUN_DIR/stock-boot-sha256.txt"
sha256sum -c "$BACKUP_DIR/SHA256SUMS" | tee "$RUN_DIR/backup-sha256-check.txt"
```

Abort if any check fails, if the E4 digest is not pinned by its reviewed manifest, or if E4's manifest does not establish exactly 49 intended modules and explicitly exclude `fx3kmsg.ko`. Do not substitute another artifact.

G5. Confirm the host fastboot binary is available while still in stock Android:

```bash
fastboot --version | tee "$RUN_DIR/fastboot-version.txt"
```

G6. Preserve a fresh read-only metadata pre-image from the current stock boot, then compare it with the archived E3 evidence. This is a block-device read to the host, not a device write:

```bash
adb -s "$SERIAL" exec-out su -c 'dd if=/dev/block/sda7 bs=4096 count=4096' > "$RUN_DIR/metadata-pre.img" 2> "$RUN_DIR/metadata-pre-dd.stderr"
test "$(stat -c %s "$RUN_DIR/metadata-pre.img")" -eq 16777216
sha256sum "$RUN_DIR/metadata-pre.img" "$BACKUP_DIR/metadata.img" | tee "$RUN_DIR/metadata-pre-sha256.txt"
cmp -s "$RUN_DIR/metadata-pre.img" "$BACKUP_DIR/metadata.img" || { echo 'STOP: current metadata differs from archived E3 snapshot'; exit 1; }
```

If root read access is unavailable, the file length is wrong, or the fresh image differs from the archived baseline, STOP and resolve offline. Never use the archived image as an input to a device write.

G7. Check the same-boot first-stage inputs and preserve the raw values:

```bash
adb -s "$SERIAL" shell 'cat /proc/cmdline; printf "fstab_vendor_status="; tr -d "\000" < /proc/device-tree/firmware/android/fstab/vendor/status; printf "\nboot_devices="; getprop ro.boot.boot_devices; for d in sda7 sda10 sde16 sde17 sde18; do echo "---$d"; cat /sys/class/block/$d/uevent 2>&1; done' | tee "$RUN_DIR/firststage-inputs-pre.txt"
```

Require expected by-name/device-path mapping and a reviewed interpretation of the runtime DT fstab status. If status is `ok` and stock init would consume the DT fstab instead of `/fstab.qcom`, if UFS block nodes are absent, or if `sda7`/`sda10` DEVPATH does not match `ro.boot.boot_devices`, abort. Do not silently change the DTB or fstab in this E4 run.

G8. After the ADB-only checks and metadata pre-image are complete, switch the same serial to bootloader fastboot and verify identity. ADB and bootloader fastboot are separate modes, so do not expect both transports at once:

```bash
adb -s "$SERIAL" reboot bootloader
fastboot devices -l | tee "$RUN_DIR/fastboot-devices-pre.txt"
fastboot -s "$SERIAL" getvar product 2>&1 | tee "$RUN_DIR/fastboot-product-pre.txt"
fastboot -s "$SERIAL" getvar is-userspace 2>&1 | tee "$RUN_DIR/fastboot-mode-pre.txt"
```

The selected serial must match G2, product must match the intended device, and `is-userspace` must indicate bootloader fastboot, not fastbootd. Abort on no fastboot transport, a different serial/product, fastbootd, or unstable USB. Do not flash to “test” connectivity.

## 2. One-shot E4 boot and observation

Only proceed if all preflight gates pass and the no-write risk has been explicitly dispositioned. Preserve the exact command transcript and monotonic timestamps. UART is unavailable. The stock first-stage init does not contain the custom FunctionFS reader, so do **not** expect USB `22d9:2767`; its absence is not a failure signal.

Start host-side USB event capture before boot. Keep the host connected directly and avoid changing cables/ports during the observation window.

```bash
timeout --foreground 300s udevadm monitor --kernel --property --subsystem-match=usb > "$RUN_DIR/usb-events.txt" 2>&1 &
USB_MONITOR_PID=$!
date -Ins | tee "$RUN_DIR/boot-launch-time.txt"
```

Issue exactly one volatile boot. `fastboot boot` transfers/starts the image from RAM and does not flash a partition. Do not retry this image automatically.

```bash
set +e
timeout --foreground --signal=INT --kill-after=5s 60s fastboot -s "$SERIAL" boot "$E4_IMG" > "$RUN_DIR/fastboot-boot.stdout.txt" 2>&1
FASTBOOT_RC=$?
set -e
printf '%s\n' "$FASTBOOT_RC" > "$RUN_DIR/fastboot-boot.rc"
cat "$RUN_DIR/fastboot-boot.stdout.txt"
```

Expected fastboot output is a successful send/boot handoff, followed by fastboot USB disconnect/re-enumeration. A 60-second timeout or nonzero result is an aborted transfer, not evidence of a kernel hang: preserve output and stop without retrying.

Observe for at most 300 seconds from successful handoff. Poll host ADB and fastboot every five seconds; record device list, USB changes, and screen state if visible. During first-stage there may be no ADB. ADB is expected only if the candidate reaches Android's later USB setup; no ADB during first-stage does not by itself prove a hang.

```bash
for i in $(seq 1 60); do
  date -Ins
  adb devices -l
  fastboot devices -l
  sleep 5
done > "$RUN_DIR/transport-poll.txt" 2>&1
```

At 120 seconds with no transport or visible progress, mark `UNRESPONSIVE/TIMEOUT CANDIDATE`; do not call it a proven panic or hang. Continue passive observation only to the 300-second hard limit. No ADB/fastboot/USB endpoint by 300 seconds is a capture-limited failure requiring controlled recovery. Do not wait for an assumed 240-second watchdog or infer that it will reset.

If ADB becomes available, immediately save raw kernel/userspace evidence before any reboot. Use a single read pass for pstore; do not clear it or reboot first.

```bash
adb -s "$SERIAL" shell 'date; uname -a; cat /proc/cmdline; getprop sys.boot_completed; cat /proc/boot_dmesg' > "$RUN_DIR/live-boot.txt" 2>&1
mkdir -p "$RUN_DIR/pstore-live"
adb -s "$SERIAL" shell su -c 'ls -1 /sys/fs/pstore' > "$RUN_DIR/pstore-live/files.txt" 2> "$RUN_DIR/pstore-live/ls.stderr"
while IFS= read -r f; do
  test -n "$f" || continue
  case "$f" in */*) echo "unsafe pstore filename: $f" >&2; exit 1;; esac
  adb -s "$SERIAL" exec-out su -c "cat /sys/fs/pstore/$f" > "$RUN_DIR/pstore-live/$f"
done < "$RUN_DIR/pstore-live/files.txt"
sha256sum "$RUN_DIR"/pstore-live/* > "$RUN_DIR/pstore-live/SHA256SUMS.txt"
adb -s "$SERIAL" logcat -b all -d -v threadtime > "$RUN_DIR/logcat-all.txt" 2>&1
adb -s "$SERIAL" shell 'cat /proc/self/mountinfo; cat /proc/mounts; dmsetup table 2>&1; getprop ro.boot.vbmeta.device_state; getprop ro.boot.verifiedbootstate; getprop ro.boot.veritymode' > "$RUN_DIR/mount-dm-avb.txt" 2>&1
adb -s "$SERIAL" exec-out screencap -p > "$RUN_DIR/screen.png" 2> "$RUN_DIR/screencap.stderr"
```

If root is required but unavailable, record the denial and downgrade the capture; do not claim absence of errors from inaccessible logs. If the device reaches ADB but `sys.boot_completed` remains `0`, collect once, then classify by the last confirmed milestone. `boot_completed=1` is not itself proof of AVB verification or successful read-only operation.

### Capture channel interpretation

| Channel | Use | Limit |
|---|---|---|
| USB/ADB timeline and fastboot stdout | Handoff, disappearance, enumeration, recovery-state timing | No endpoint cannot distinguish panic, hard hang, early USB failure, or cable/host issue |
| `/proc/boot_dmesg`, logcat, mountinfo, dm table | Primary live evidence after ADB appears | Only accessible once userspace exposes ADB; root may be required; capture can be truncated |
| `/sys/fs/pstore` ramoops | Opportunistic panic/console records; preserve the raw files | 4 MiB region is present, but reset retention, bootloader scrubbing, and cross-kernel compatibility are unproven until §4 passes |
| UART/serial console | Not available for this device/run | No serial transcript can be assumed |
| Display/framebuffer | Photograph visible screen; if ADB exists, a screenshot may be saved | Black/stale screen is not a boot-state diagnosis; no host-readable framebuffer path is established without ADB |
| reserve5 | Optional only if the device is accessible and a separate authorized read is available | Not an assumed 5.15 panic logger; bind raw image to same-boot metadata and preserve untouched |

## 3. Result classification

Record each milestone independently; a later milestone does not retroactively prove an earlier security property.

| Milestone | PASS evidence | PARTIAL / UNKNOWN | FAIL / immediate STOP |
|---|---|---|---|
| Modules | Exactly 49 expected module-load requests from the pinned manifest; no `Failed to insmod`, invalid format, unknown symbol, or required dependency error; `fx3kmsg.ko` absent. Separately record loaded module names/count from `/proc/modules` or `/sys/module` where available | Some load lines inaccessible/truncated; requests logged but module registration not confirmed | Request count differs from 49, expected module missing, any required `insmod` error, oops/reset during loading |
| UFS | `ufs_qcom` driver binds, SCSI host appears, and expected block devices/uevents are enumerated | Only host or partial LUN enumeration | No host/block devices by first-stage deadline, UFS probe error, panic/oops |
| by-name and super | Expected block paths exist; super LP metadata is read and 13 dm-linear logical partitions are created | Devices visible but mapping not proven | LP parse/checksum failure, missing super, dm-linear creation error |
| metadata | `/metadata` mount is explicitly logged and mount table confirms it | Mount failed but init continued, or no readable mount evidence | `e2fsck`, repair, format, wipe, or `formattable` action evidence is an immediate metadata-risk STOP; post-image mismatch or unavailable post-image is STOP/unknown-write |
| system/vendor mounts | Required `/system` and `/vendor` mounts logged and present in mountinfo | One mount proven or log inaccessible | Required mount/AVB/dm-verity setup failure or mount rollback |
| AVB | Report only `SKIPPED`, `TOLERATED/verification-error`, `UNKNOWN`, or `FAILED` based on same-boot cmdline/logs and E3 baseline | Any successful mount without decisive AVB status remains UNKNOWN | Required AVB setup error blocks mount; preserve exact error. Never describe this as cryptographic PASS |
| SwitchRoot/second stage | `SwitchRoot("/system")` and `init second stage started!` appear in order | Mounts pass but second-stage marker is absent | PID1 fatal/exit, panic, oops, watchdog reset, or bootloop |

Overall `FIRST_STAGE_PASS` requires all 49 module attempts, UFS/partition enumeration, logical mapping, metadata outcome recorded, required system/vendor mounts, and switch-root/second-stage marker. `FIRST_STAGE_PARTIAL` means some milestones passed but evidence or second-stage completion is missing without a confirmed fatal. `FIRST_STAGE_FAIL` means any fatal error, panic/oops/reset, required mount failure, or explicit abort. Separately record Android `boot_completed` as yes/no; it is not required to claim first-stage success.

Treat a module request/load result, module registration, and driver probe/bind as separate evidence: a zero return or a `Loading module` line alone does not prove the expected device bound.

**AVB must be reported separately.** E3 found flags `3` (`HASHTREE_DISABLED | VERIFICATION_DISABLED`) and invalid authentication hashes on all three vbmeta images. Under the current unlocked/orange baseline the mount path may be skipped or tolerate verification errors. `kSuccess`, `/system` mounted, and `boot_completed=1` do not establish valid signatures, trusted key chains, rollback acceptance, or dm-verity enforcement. Cryptographic AVB success is not supported by this baseline.

## 4. Separate ramoops/panic-capture validation (design only; do not run as E4)

This is a distinct, intentionally crashing control experiment. It must use an already available, hash-pinned 5.15 control image with SysRq enabled and an already verified stock 4.19 boot backup. Do not build an image for this task and do not combine this validation with E4. Because the test intentionally panics the kernel, it requires a separate explicit device-test authorization and a clear STOP gate.

1. Apply §§1 G1–G7, capture and hash the pre-existing stock `/sys/fs/pstore` files using the raw-file procedure below, and record the control image digest. If the control artifact is not already available or its SysRq path is not known to work, abort; do not improvise a trigger.

```bash
mkdir -p "$RUN_DIR/pstore-control-pre"
adb -s "$SERIAL" shell su -c 'ls -1 /sys/fs/pstore' > "$RUN_DIR/pstore-control-pre/files.txt" 2> "$RUN_DIR/pstore-control-pre/ls.stderr"
while IFS= read -r f; do
  test -n "$f" || continue
  case "$f" in */*) echo "unsafe pstore filename: $f" >&2; exit 1;; esac
  adb -s "$SERIAL" exec-out su -c "cat /sys/fs/pstore/$f" > "$RUN_DIR/pstore-control-pre/$f"
done < "$RUN_DIR/pstore-control-pre/files.txt"
sha256sum "$RUN_DIR"/pstore-control-pre/* > "$RUN_DIR/pstore-control-pre/SHA256SUMS.txt"
```

Then switch to bootloader fastboot and verify serial/product as in G8 before the control image `fastboot boot`.
2. Boot the control image once with `fastboot boot` and verify the live kernel is the expected 5.15 build, ADB root works, and `/proc/sys/kernel/sysrq` is readable. If any condition fails, recover to stock and mark validation `INCONCLUSIVE`; do not trigger a crash.
3. Use a unique marker, then trigger the controlled SysRq crash. This is the only destructive action in that separate experiment and must not be issued on a production/stock boot:

```bash
MARKER="FX3_RAMOOPS_TEST_$(date -u +%Y%m%dT%H%M%SZ)"
adb -s "$SERIAL" shell su -c "echo 1 > /proc/sys/kernel/sysrq; echo $MARKER > /dev/kmsg; sleep 1; echo c > /proc/sysrq-trigger"
```

4. If the kernel does not reset on its own, preserve the host USB timeline, then use the validated physical recovery procedure to reach fastboot. Do not assume watchdog reset. Temporarily boot the verified stock backup; never flash it.
5. Before another reboot, read `/sys/fs/pstore` once from stock 4.19 root ADB and save the raw files and hashes:

```bash
mkdir -p "$RUN_DIR/pstore-validation"
adb -s "$SERIAL" shell su -c 'ls -1 /sys/fs/pstore' > "$RUN_DIR/pstore-validation/files.txt" 2> "$RUN_DIR/pstore-validation/ls.stderr"
while IFS= read -r f; do
  test -n "$f" || continue
  case "$f" in */*) echo "unsafe pstore filename: $f" >&2; exit 1;; esac
  adb -s "$SERIAL" exec-out su -c "cat /sys/fs/pstore/$f" > "$RUN_DIR/pstore-validation/$f"
done < "$RUN_DIR/pstore-validation/files.txt"
sha256sum "$RUN_DIR"/pstore-validation/* > "$RUN_DIR/pstore-validation/SHA256SUMS.txt"
```

`RAMOOPS_PASS` requires: the control kernel actually reached the verified 5.15 build; the trigger caused the intended SysRq crash; after temporary stock 4.19 boot, at least one non-empty pstore console/dmesg file contains the exact unique marker and panic/SysRq context; raw file and SHA-256 are retained; and the reset route is recorded. This proves only the tested reset route and this bootloader/kernel pairing, not every E4 panic path. If physical forced reboot was needed, report PASS only for that forced-reboot route; it does not validate an automatic panic/watchdog reset route.

`RAMOOPS_FAIL` if the controlled panic is confirmed but no non-empty matching pstore record is readable after stock boot. `RAMOOPS_INCONCLUSIVE` if the crash trigger was not confirmed, ADB/root was unavailable, pstore could not be read, or recovery path differed. In either case, do not claim E4 panic capture is reliable. If E4 requires recoverable failure logs, do not proceed until a separate design addresses the missing channel.

Abort this validation before the crash if battery is below 60%, USB/fastboot identity is ambiguous, STOP is active, stock backup hash fails, or the control image is not pinned. After the intentional panic, do not perform additional crash attempts in the same session.

## 5. Metadata write-risk evidence

On the first stock/Recovery ADB opportunity after E4, before another reboot, collect logs and make a fresh 16 MiB read-only copy of `sda7` to the host:

```bash
adb -s "$SERIAL" exec-out su -c 'dd if=/dev/block/sda7 bs=4096 count=4096' > "$RUN_DIR/metadata-post.img" 2> "$RUN_DIR/metadata-post-dd.stderr"
test "$(stat -c %s "$RUN_DIR/metadata-post.img")" -eq 16777216
sha256sum "$RUN_DIR/metadata-pre.img" "$RUN_DIR/metadata-post.img" "$BACKUP_DIR/metadata.img" | tee "$RUN_DIR/metadata-pre-post-sha256.txt"
cmp -s "$RUN_DIR/metadata-pre.img" "$RUN_DIR/metadata-post.img"; printf 'metadata_cmp_rc=%s\n' "$?" | tee "$RUN_DIR/metadata-cmp.txt"
```

Also preserve the E4 log lines for `e2fsck`, `check_fs`, repair, `Formatted`, `mke2fs`, `wipe`, metadata mount failure, and second-stage mount-all. A hash difference proves persistent content changed; an identical hash does not prove no write occurred (writes may be idempotent or transient). If post-read is unavailable, record `POST_IMAGE_UNAVAILABLE` and treat write state as unknown. Do not write the 16 MiB archive back under any condition.

## 6. Rollback and stock verification

Rollback target is the verified stock boot backup above. It is a RAM boot, not a partition restore. It cannot undo metadata or data writes that may already have occurred.

If ADB is responsive, request bootloader mode. If it is not, preserve host observations and use only the already validated device-specific physical forced-reboot/bootloader procedure. The PEDM00/OP4E5D button sequence is not established by the reviewed reports; do not guess a key combination. If fastboot remains unavailable, stop repeated reboot attempts and follow the device owner's validated hardware recovery process. Do not issue `flash`, `erase`, `format`, or bootloader unlock/lock commands.

```bash
adb -s "$SERIAL" reboot bootloader
fastboot devices -l | tee "$RUN_DIR/fastboot-devices-rollback.txt"
fastboot -s "$SERIAL" getvar product 2>&1 | tee "$RUN_DIR/fastboot-product-rollback.txt"
printf '%s  %s\n' edc59e6afe62bfc2f98576b59d996b6a57226ae5afb3ca9804ac72911fdecb67 "$STOCK_BOOT" | sha256sum -c -
fastboot -s "$SERIAL" boot "$STOCK_BOOT" > "$RUN_DIR/fastboot-stock-boot.txt" 2>&1
timeout 180s adb -s "$SERIAL" wait-for-device
adb -s "$SERIAL" shell 'cat /proc/version; uname -r; uname -v; getprop sys.boot_completed' | tee "$RUN_DIR/stock-identity-post.txt"
```

Stock rollback passes only when the selected serial is correct, `/proc/version`/`uname` report `4.19.325-perf+` and `#155`, and `sys.boot_completed=1`. Otherwise preserve output and stop; do not flash the backup. A failed stock recovery or inaccessible fastboot is a recovery incident, not permission to write partitions.

## 7. Unresolved unknowns

- Exact E4 image path and reviewed SHA-256 are not present in the supplied reports; this runbook intentionally leaves them as required inputs.
- The current 5.15 candidate's first-stage runtime DT fstab status and matching UFS DEVPATH must be captured in that same boot before E4 can be accepted.
- Whether the vendor init exactly follows AOSP failure, metadata-check, and second-stage formattable behavior is not proven from source identity; preserve target logs as primary evidence.
- Panic-to-reset timing and mode are unknown; no 240-second watchdog assumption is safe.
- 4 MiB ramoops presence does not prove retention, no bootloader scrub, or 5.15-write/4.19-read compatibility until §4 passes.
- Empty pstore, lost USB, or a black screen cannot classify a panic.
- E3's invalid vbmeta authentication hashes plus flags `3` make cryptographic AVB success unavailable as an E4 claim even if all mounts succeed.
- A metadata post-image comparison detects persistent content change but cannot prove absence of all writes.

## Source reports

- `fx3_device_analysis/review-e4-capture-20261130/report.md`
- `fx3_device_analysis/track-a-firststage-20261130/report.md`
- `fx3_device_analysis/phase2-ufs-e4-backup-20261130/E3-AVB-BACKUP.md`
- `fx3_device_analysis/review-ufs-avb-20261130/report.md`
- `fx3_device_analysis/phase2-ufs-clockfix-20261130/UFS-ENUM-PASS.md`
