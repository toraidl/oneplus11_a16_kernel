# Reviewed E4 Device-Run Harness — RUNBOOK

**Status:** authored and offline-audited 2026-11-30. The harness has **not**
been run against the device. No adb/fastboot command was issued during its
creation or audit.

> **Execution requires separate, explicit approval.** Do not run the final
> command because this file exists. The operator must obtain approval for the
> exact image SHA256, tag, and one-boot scope, then run it deliberately.

## 1. Purpose and scope

This harness performs one reviewed, temporary E4 attempt:

- boot the pinned E4 image with **`fastboot boot` only**;
- record host adb/fastboot/USB state and, if ADB appears, uname, cmdline,
  `/proc/partitions`, mounts, pstore listing/files and OEM `/proc/boot_dmesg`;
- wait a bounded time for stock return, with at most one fastboot recovery
  reboot and one ADB recovery reboot;
- verify stock uname/boot_completed afterwards and check STOP_ALL_TESTS.

It does **not** flash, erase, format, write a partition, mount a partition,
unlock/lock the bootloader, or run EDL recovery. It does not prove AVB or
first-stage success; it captures evidence and judges only harness safety and
stock restoration.

## 1.1 Run1 harness fix (2026-11-30)

Run 1 exposed a race: the poll still saw the initial fastboot interface
immediately after `fastboot boot` and requested `fastboot reboot`.  The
fixed harness requires a continuous fastboot-absent window of at least
10 s before a reappearance can trigger a recovery reboot; a brief
handoff reappearance is ignored.  The whole run now shares one
fastboot-reboot latch across poll and restore, so at most one fastboot
reboot is requested.  Stock classification requires the full identity
(release + `uname -v #155` + PEDM00/OP4E5D/kona/build), not just
`uname -r`.  Self-test is 29/29.

## 2. Hard safety invariants

1. `STOP_ALL_TESTS` at
   `/home/bruce/kernel_build/fx3_device_analysis/exp-boot1/device-logs/STOP_ALL_TESTS`
   causes refusal before any device command. It is re-checked immediately
   before fastboot entry and before `fastboot boot`.
2. The local image SHA256 and Android boot-header magic/version are verified
   before fastboot entry and again immediately before the single boot.
3. Fastboot is allowlisted to `devices`, `boot`, `reboot`, `getvar`, `version`.
   Any `flash`/`erase`/`format`/`wipe`/`oem`/`unlock`/`lock` token or
   subcommand is refused.
4. Exactly one `fastboot boot` attempt per tag. A tag with an existing
   `execution-started.json` is refused; there is no automatic boot retry.
   A real run additionally requires the explicit `--execute` flag; image, hash
   and tag alone are not enough.
5. Every wait is bounded by a configurable timeout. The harness never loops
   forever.
6. Stock preflight requires the sole USB ADB target `7f95dee9`, state
   `device`, stock kernel `4.19.325-perf+`, `sys.boot_completed=1`, battery
   at least 40%, and the known PEDM00/OP4E5D/kona/build identity.
7. Post-run verification requires stock `4.19.325-perf+`, normal (not
   recovery) `boot_completed=1`, and no STOP file for **PASS**.
8. A failure/uncertain/timeout outcome appends to STOP_ALL_TESTS; the harness
   never deletes or truncates it.

## 3. Prerequisites

Before requesting approval:

- [ ] Device is the sole USB ADB target, serial `7f95dee9`, stock normal,
      `uname -r` = `4.19.325-perf+`, `sys.boot_completed=1`, battery ≥ 40%.
- [ ] `STOP_ALL_TESTS` is absent on the host.
- [ ] The E4 image is complete and immutable. The builder has published its
      absolute path and SHA256; the hash is recorded in the approval request.
- [ ] The E4 run scope has been reviewed against the E4 capture review:
      metadata/super/AVB evidence and the metadata backup exist, and the team
      accepts that stock first-stage `check,formattable` may write/format
      metadata or that second-stage Android may write other data partitions.
      `fastboot boot` protects the boot partition only; it does not make the
      guest read-only.
- [ ] The host has `adb` and `fastboot` in PATH, at least 1 GiB free under
      `exp-boot1/device-logs`, and no other ADB device that could be confused
      with the target.
- [ ] A fresh tag is chosen (for example `ufs-e4-run1`). One tag = one boot.

## 4. Offline audit (safe, no device)

Run these before requesting execution approval:

```bash
cd /home/bruce/kernel_build/fx3_device_analysis/phase2-ufs-e4-runner-20261130
python3 -m py_compile reviewed_run_ufs_e4.py
python3 reviewed_run_ufs_e4.py --self-test
```

Expected final line:

```text
SELF_TEST_OK checks=29
```

The self-test uses temporary files and a fake ADB responder. It does not run
`adb` or `fastboot`. The `--dry-run` mode also does not invoke either tool:

```bash
E4_IMAGE=/absolute/path/to/phase2-ufs-e4.img
E4_SHA256=<64 lowercase hex digits from the builder manifest>
TAG=ufs-e4-run1

python3 reviewed_run_ufs_e4.py \
  --image "$E4_IMAGE" \
  --sha256 "$E4_SHA256" \
  --tag "$TAG" \
  --dry-run
```

Expected final line: `DRY_RUN_OK (no adb/fastboot was invoked)`. The dry-run
still refuses if STOP is present or if the image/hash/header check fails.

## 5. Configuration form

The same values may be supplied in a JSON config. Relative `image` paths are
resolved relative to the config file. CLI options override config values.

```json
{
  "image": "/absolute/path/to/phase2-ufs-e4.img",
  "sha256": "0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef",
  "tag": "ufs-e4-run1",
  "serial": "7f95dee9",
  "expected_kernel": "4.19.325-perf+",
  "expected_header_version": 2,
  "min_battery": 40,
  "boot_timeout_s": 300,
  "restore_timeout_s": 180,
  "fastboot_timeout_s": 180,
  "fastboot_entry_timeout_s": 60,
  "poll_interval_s": 2
}
```

Defaults match the values above. `expected_header_version` defaults to 2; change
it only after reviewing a differently formatted image. All timeouts are
bounded by validation (boot 30–1800 s, restore 0–1800 s, fastboot 30–600 s,
entry 15–300 s, poll 1–30 s).

## 6. Execution command (separate approval required)

After approval of the exact image hash and tag:

```bash
cd /home/bruce/kernel_build/fx3_device_analysis/phase2-ufs-e4-runner-20261130

python3 reviewed_run_ufs_e4.py \
  --image "$E4_IMAGE" \
  --sha256 "$E4_SHA256" \
  --tag "$TAG" \
  --execute
```

or, with a reviewed config:

```bash
python3 /home/bruce/kernel_build/fx3_device_analysis/phase2-ufs-e4-runner-20261130/reviewed_run_ufs_e4.py \
  --config /absolute/path/to/e4-run.json \
  --execute
```

`--execute` is intentionally not implied by `--image`/`--sha256`/`--config`;
without it the harness refuses before any device command.

Do **not** run either command as part of an unapproved batch. Do not add
`fastboot flash`, `erase`, `format`, `set_active`, EDL tools, or a second boot
to recover from a failure.

## 7. What the harness does, step by step

1. Validates config/tag, checks STOP, verifies image size, boot magic
   (`ANDROID!`), header version, layout minimum, and SHA256. A real run also
   refuses unless `--execute` was given.
2. Checks `adb`/`fastboot` presence and host free space.
3. Refuses an existing `execution-started.json` for the tag.
4. Runs strict stock preflight and writes `preflight.json`/`.txt`.
5. Records the verified image in `image-verify.json`.
6. Runs `adb -s 7f95dee9 reboot bootloader` and waits up to 60 s for fastboot.
7. Re-checks STOP, image hash/header and writes `execution-started.json`, then
   runs exactly one `fastboot -s 7f95dee9 boot <image>`.
8. Polls adb/fastboot/sysfs USB IDs for up to 300 s, recording a timeline.
   EDL IDs (`05c6:9008/900e`) stop the run immediately.
9. On the first ADB appearance per boot ID, captures:
   `uname -r/-a`, `sys.boot_completed`, recovery probe, boot ID, slot,
   `/proc/cmdline`, `/proc/partitions`, `/proc/mounts`, boot props, `id`,
   `/sys/fs/pstore` listing and best-effort files, and best-effort
   `/proc/boot_dmesg` (plain then `su`).
10. Captures are repeated only for a new boot ID, up to 6 boot IDs; the whole
    capture has a 120 s deadline. A slow or vanishing device cannot cause an
    unbounded capture.
11. If experiment/recovery ADB is present, requests at most one `adb reboot`
    in the poll phase; if the poll did not request one, one final `adb reboot`
    is allowed after the bounded window. If fastboot returns, requests at most
    one `fastboot reboot` in the poll phase and one in the bounded restore
    phase. Then waits a bounded restore period for normal stock. The total
    number of recovery reboots is fixed and small; there is no unbounded retry
    loop.
12. Runs post-check (stock kernel, normal recovery=no, `boot_completed=1`,
    no STOP), writes `post-check.json`, `summary.json`, and `summary.txt`.
13. Prints a concise PASS/PARTIAL/FAIL summary with the evidence directory.

## 8. Evidence directory

`/home/bruce/kernel_build/fx3_device_analysis/exp-boot1/device-logs/<tag>/`

Typical contents:

```text
host.log                     timestamped command/rc/output transcript
preflight.json / .txt        stock identity and checks
preflight-failure.json       only when preflight refused
image-verify.json            pre-entry hash/header/layout
image-verify-pre-boot.json   immediate pre-boot re-check
execution-started.json       one-shot marker; written before fastboot boot
adb-reboot-bootloader.txt    adb reboot-bootloader output
fastboot-boot.txt / .json    the single fastboot boot output
usb-timeline.log             monotonic adb/fastboot/USB/EDL/FFS timeline
adb-01/ ... adb-06/          per-boot-ID ADB evidence
  identity.json
  capture-manifest.json
  uname-r.txt, uname-a.txt
  boot_completed.txt, recovery-probe.txt, boot_id.txt, slot_suffix.txt
  cmdline.txt, proc-partitions.txt, proc-mounts.txt
  getprop-boot.txt, id.txt
  pstore-ls.txt, pstore-manifest.json, pstore/*.bin
  boot_dmesg.bin or boot_dmesg-su.bin
post-check.json
summary.json / summary.txt
STOP creation is outside the tag, at device-logs/STOP_ALL_TESTS.
```

## 9. Verdicts and exit codes

| Verdict | Exit | Meaning |
|---|---:|---|
| `PASS` | 0 | Boot was issued; normal stock `4.19.325-perf+` restored, `boot_completed=1`, not recovery, no STOP. Experiment ADB may or may not have appeared. |
| `PARTIAL` | 2 | Boot was issued but the bounded window ended without verified normal stock restore. STOP is appended. The device may be panicked, hung, in an unknown mode, or still booting. |
| `FAIL` | 1 | Refused before boot (STOP/image/preflight/guard/tool), `fastboot boot` failed, EDL observed, a device anomaly occurred, or post-run stock verification failed. |

A `PASS` is a harness/stock-restoration verdict, **not** proof that E4
first-stage mounted super/system or that AVB passed. Check the captured
`uname`, `cmdline`, partitions, pstore and `/proc/boot_dmesg` for the
experiment result.

## 10. Failure handling

- **STOP exists or is created:** leave it in place. Do not delete, truncate,
  or bypass it. Preserve the tag directory and the full serial/USB timeline.
- **No device return / PARTIAL:** the harness has already exited. Do not
  rerun the same image or tag. Inspect the device physically; if it is in
  fastboot, a normal bootloader reboot to the stock slot is the only recovery
  action described here. Do not flash or erase.
- **EDL (`05c6:9008/900e`):** the harness does not attempt EDL recovery.
  Stop and obtain separate device-recovery approval.
- **Fastboot boot non-zero:** the harness requests one fastboot reboot and
  waits for stock; STOP is appended regardless. Review `fastboot-boot.txt`.
- **Post-run not stock / recovery / boot incomplete:** STOP is appended;
  preserve evidence; do not claim stock restoration.
- **Metadata concern:** stock first-stage may run `e2fsck` or second-stage may
  format a formattable `/metadata`. Compare the run evidence and, if needed,
  the preserved metadata backup/hash. This harness cannot prevent guest-side
  writes and does not write metadata itself.
- **pstore empty:** an empty pstore does **not** prove there was no panic;
  cross-reset retention is unproven. `reserve5` is not a reliable 5.15 panic
  source. Record the limitation.

## 11. Risks and limitations (read before approval)

1. **Guest-side writes are possible.** `fastboot boot` does not write the boot
   partition, but stock Android first-stage/second-stage can write metadata,
   super logical partitions, or data. The E4 review flags
   `check,formattable` on `/metadata`. Approval must accept this.
2. **A stock-init first-stage failure may panic with no ADB and no FFS
   reader.** The harness can only record USB disappearance and a bounded
   timeout; it cannot classify panic vs hard hang from the host.
3. **pstore retention across reset is not proven.** Empty or unreadable
   pstore is not evidence of no panic.
4. **No AVB success claim.** The existing vbmeta signatures are invalid in the
   unlocked/third-party baseline; E4 tests the stock mount/switch_root path in
   that environment, not cryptographic AVB.
5. **Bounded but not instantaneous.** A failing ADB device can consume up to
   the capture deadline (120 s) plus command timeouts; the overall boot window
   remains bounded at 300 s by default and restore at 180 s.
6. **Strict identity can refuse after an OTA.** Model/device/soc/build are
   pinned to the current stock baseline. Re-review rather than bypassing.
7. **Exactly one ADB device is required at preflight.** Disconnect other
   devices or use a dedicated host.
8. **TOCTOU window.** The image is re-hashed immediately before boot, but a
   writer could still change it between that check and `fastboot boot`. Keep
   the image immutable during the run.
9. **`su` fallbacks may fail.** `/proc/boot_dmesg` and pstore extraction are
   best-effort; the pstore **listing** and core identity files are the
   guaranteed capture attempts.
10. **ADB authorization is not bypassed.** If Android shows `unauthorized` or
    `offline`, the timeline records it but the harness cannot capture files;
    approve USB debugging on the device if that state persists.
11. **Evidence may contain device identifiers.** `cmdline`, `uname`,
    partitions and pstore can include serial/model/build data. Handle the
    evidence directory under the project's normal data-handling policy.
12. **No automatic retry.** A second execution with the same tag is refused;
    a new tag/boot requires new approval.

## 12. Approval statement

> This harness is offline-audited only. Execution against `7f95dee9` with a
> specific E4 image SHA256 and tag requires separate, explicit approval. The
> approver must confirm the image hash, the one-boot scope, the metadata/data
> write risk, and the STOP/failure handling above.
