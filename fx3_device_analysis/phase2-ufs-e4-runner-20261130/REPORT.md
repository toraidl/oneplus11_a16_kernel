# E4 Device-Run Harness — Implementation and Offline Audit Report

**Date:** 2026-11-30
**Status:** implementation complete; offline-audited only. **No device command was
run. No `fastboot boot` was issued. No partition was written. No git commit was
made.**
**Execution:** requires separate, explicit approval. See `RUNBOOK.md` §12.

## 1. Deliverables

| File | SHA256 | Bytes | Role |
|---|---|---:|---|
| `reviewed_run_ufs_e4.py` | `6cc83c0f75cf3ab457ecc98bd90a274dc8f0ed519603a0e1fb0b0e5dfa3b6fec` | 78,959 | parameterized harness |
| `RUNBOOK.md` | `9f32582224a205d254146c336c2753b160514865612a37214e0dda4c86b4c41f` | 14,103 | exact commands, safety, risks |
| `AUDIT.txt` | `8dbbb9f7eef0c365705ee7f49f1f55e5541e42bdd609f7d260a072410bff4fd1` | 3,037 | captured compile/self-test/dry-run output |

Absolute directory:
`/home/bruce/kernel_build/fx3_device_analysis/phase2-ufs-e4-runner-20261130/`

The harness was based on
`/home/bruce/kernel_build/fx3_device_analysis/msm-dwc3-consumer-stage-d1-20261129/builder/reviewed_run_ufs_e2c.py`
but is a new, independently parameterized implementation. The reference file was
not modified.

## 2. Requirement mapping

| Requirement | Implementation |
|---|---|
| `--image` + `--sha256`, or config | `--config` JSON plus CLI overrides; `--sha256` is mandatory and never auto-trusted |
| Refuse on STOP | checked before preflight, before fastboot entry, immediately before boot, and at final verdict |
| Stock preflight | sole USB ADB `7f95dee9`, state `device`, `uname -r` `4.19.325-perf+`, `sys.boot_completed=1`, battery ≥40%, plus PEDM00/OP4E5D/kona/build identity and non-recovery |
| Image verification | size, `ANDROID!` magic, header version, layout minimum, full SHA256; repeated immediately before boot |
| `fastboot boot` only | fastboot allowlist `devices/boot/reboot/getvar/version`; explicit rejection of flash/erase/format/wipe/oem/unlock/lock |
| Host + ADB capture | timestamped `host.log`; `usb-timeline.log`; per-boot-ID `uname`, cmdline, `/proc/partitions`, mounts, pstore listing/files, `/proc/boot_dmesg` |
| Timeout if no ADB | bounded poll records `timeout=True` and USB/adb/fastboot states |
| Stock restore only if device returns | no action when absent; one ADB reboot if ADB returns; one fastboot reboot if fastboot returns; bounded `wait_for_stock` |
| Bounded retries | one `fastboot boot`, at most one recovery reboot per phase, 6 boot-ID captures, 120 s capture deadline, all waits timed |
| Post-run verification | stock kernel, normal (not recovery), `boot_completed=1`, STOP absent |
| PASS/PARTIAL/FAIL + evidence path | printed summary, `summary.txt`/`summary.json`; evidence path included |
| RUNBOOK with approval note | `RUNBOOK.md` §6 and §12 |
| Offline audit | `py_compile`, `--self-test` (28 checks), `--dry-run`; no adb/fastboot invoked |
| No git | no repository operation performed |

## 3. Audit results

### 3.1 Compile

```text
$ python3 -m py_compile reviewed_run_ufs_e4.py
COMPILE_OK
```

### 3.2 Self-test (offline; no device commands)

```text
$ python3 reviewed_run_ufs_e4.py --self-test
...
SELF_TEST_OK checks=29
```

The full 26-line output is in `AUDIT.txt`. Covered:

- v2 and v3 boot-header parsing;
- bad magic, unsupported version, truncated header;
- image SHA256/header/layout acceptance and rejection;
- config load, relative image resolution, unknown-key rejection;
- tag validation, including `STOP_ALL_TESTS` collision;
- fastboot allowlist acceptance/rejection;
- ADB daemon-line filtering and battery parsing;
- offline runner refusing all device commands;
- fake preflight accepting a stock identity;
- fake poll/capture/post-check without subprocess.

The self-test is isolated from the real STOP file: it passes even when a STOP
file exists on the host.

### 3.3 Dry-run

The E4 image is being built in parallel, so the dry-run was exercised with the
existing E2c v2 image strictly as a **stand-in for local header/hash handling**;
it is not an E4 candidate and no E4 claim is made.

```text
DRY_RUN_OK (no adb/fastboot was invoked)
header=magic:ANDROID! version:2 page_size:4096 kernel:41875968B ramdisk:36925629B
...
```

The dry-run created no evidence directory. A wrong SHA256 was refused with
`RESULT: FAIL` and exit 1. A real invocation without `--execute` was refused
before any evidence directory or device command.

### 3.4 Additional offline fake-runner simulations

These were temporary import-level tests (not shipped as part of
`--self-test`) using a fake ADB/fastboot responder and a temporary evidence
root:

1. **Stock return:** boot issued, stock ADB appears, `boot_completed=1` →
   `PASS`, exit 0, `execution-started.json` present.
2. **Experiment then stock:** ADB reports `5.15.197-perf+`, capture completes,
   one `adb reboot` is requested, stock `4.19.325-perf+` returns →
   `PASS`, exit 0.
3. **Stock recovery return:** ADB reports stock recovery, pstore/identity
   capture runs, one `adb reboot` returns normal stock → `PASS`, exit 0.
4. **No return:** bounded poll expires with no ADB/fastboot → `PARTIAL`, exit
   2, STOP appended, `summary.json` verdict PARTIAL.
5. **Refusals:** existing STOP → FAIL before evidence creation; existing
   `execution-started.json` → FAIL without a second boot.
6. **Bounded waits:** a no-device poll with a 1 s test timeout returned in
   1.00 s; restore timeout returned in 1.00 s; an EDL USB ID returned
   immediately as an anomaly.

## 4. Design notes and decisions

- **`--execute` gate.** Image/hash/tag/config alone are insufficient; a real
  run additionally requires `--execute`. This prevents a config/dry-run copy
  from accidentally starting a boot.
- **Double image verification.** The image is hashed before fastboot entry and
  again immediately before the single boot, with the pre-boot result written to
  `image-verify-pre-boot.json`.
- **One tag = one boot.** `execution-started.json` is written with `open("x")`
  immediately before `fastboot boot`; an existing marker refuses a retry.
- **Timeout/uncertainty is not success.** A bounded expiry produces PARTIAL and
  appends STOP; the harness never claims stock restoration without a live
  post-check.
- **No EDL recovery.** EDL is recorded and fails the run; the harness does not
  attempt emergency download recovery.
- **Capture is best-effort but bounded.** Core identity and pstore listing are
  requested first; extraction has a 120 s total capture deadline and a 6-boot-ID
  cap.
- **Recovery is read-only first.** The harness reads pstore before any reboot;
  if a stock recovery ADB appears, it captures, then requests exactly one
  reboot to normal stock.

## 5. Risks and limitations

1. **Guest-side writes are possible.** `fastboot boot` does not write the boot
   partition, but stock first-stage `check,formattable` on `/metadata` and
   second-stage Android can write metadata/data. Approval must accept this.
2. **A stock-init first-stage failure may panic with no ADB.** The harness can
   only record USB disappearance and a bounded timeout; it cannot distinguish
   panic from hard hang.
3. **pstore retention across reset is unproven.** An empty pstore is not proof
   of no panic; reserve5 is not a reliable 5.15 panic source.
4. **No AVB success claim.** Existing vbmeta signatures are invalid in the
   unlocked baseline; E4 tests the stock mount/switch_root path, not
   cryptographic AVB.
5. **No E4 image at audit time.** The dry-run used E2c only for local
   hash/header validation. The real E4 path/hash must be supplied and reviewed.
6. **Strict identity can refuse after an OTA.** Model/device/soc/build are
   pinned to the current stock baseline.
7. **Exactly one ADB device required at preflight.** Other connected devices
   must be disconnected or the run refused.
8. **TOCTOU window.** The image can change between the immediate pre-boot hash
   and `fastboot boot`; keep the image immutable during the run.
9. **ADB `unauthorized`/`offline` is not bypassed.** The timeline records it,
   but file capture is not possible until the device authorizes ADB.
10. **Evidence contains device identifiers.** Handle the evidence directory
    under the project's normal data policy.
11. **No automatic retry.** A second execution with the same tag is refused; a
    new tag/boot requires new approval.

## 6. Pre-execution checklist

- [ ] Separate explicit approval for the exact image SHA256 and tag.
- [ ] E4 image built, immutable, and hash independently confirmed.
- [ ] E4 capture review conditions accepted (metadata backup, AVB boundary,
      possible guest-side writes).
- [ ] STOP absent; device stock `4.19.325-perf+`, `boot_completed=1`, battery
      ≥40%, sole USB ADB target.
- [ ] Fresh tag; no `execution-started.json` for that tag.
- [ ] Operator understands that PARTIAL/FAIL appends STOP and that no automatic
      rerun is allowed.

## 7. Final statement

This report covers an **offline implementation and audit only**. Nothing in
this directory was executed against the phone, and no device state was read or
changed. Execution of `reviewed_run_ufs_e4.py --execute` requires the separate
approval described in `RUNBOOK.md`.
