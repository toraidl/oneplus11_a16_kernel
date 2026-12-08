# Coordinated-window runbook: 0x55 identity probe

## Ask the peer agents first

Before spending the window, obtain explicit yes/no answers from the baseband,
camera, display/input, and charging coordinators:

1. Is serial `7f95dee9` in the same normal Android boot they expect, with no
   reboot, suspend test, camera firmware pass, baseband recovery, or display
   stress test scheduled in the next two minutes?
2. Is any agent using ftrace, perf, suspend/resume, USB-PD/SMB5 control, or an
   I2C transfer injector?
3. Is anyone about to load/unload/rebind `fx3_bq28z610_bms`, `qpnp_smb5_main`,
   any camera/baseband module, or any module on `888000.i2c`?
4. Is the SMB5/USB-PD path expected to remain passive? The probe must not be
   interleaved with a charger attach/detach experiment or PD contract change.
5. Has anyone already captured a first-failure state that must be preserved?
   If yes, do not run this probe in that window.

Any "yes" to items 2/3/5, or any scheduled activity in item 1/4, is a NO-GO.

## Exact command order

Run from the repository root on the host. Use a fresh host output directory;
do not overwrite an earlier capture.

```sh
# 1. Existing shared preflight, still required.
fx3_device_analysis/charging-s2idle-20261208/preflight.sh 7f95dee9

# 2. Apply the additional checks in PREFLIGHT-ADDITIONS.md.  For a Stage B run:
#    IDENTITY_STAGE=b while evaluating those checks.

# 3. Coordinated probe.  The normal executable target is Stage B.
OUT=/tmp/fx3-0x55-identity-$(date -u +%Y%m%dT%H%M%SZ)
fx3_device_analysis/charging-0x55-identity-20261208/probe-identity.sh \
  7f95dee9 "$OUT" --stage=b

# 4. Preserve the first outcome exactly as produced.
cat "$OUT/result.txt"
cat "$OUT/exit-trap.txt"
```

If Stage B is not yet integrated in the running shim, do not improvise. Use:

```sh
fx3_device_analysis/charging-0x55-identity-20261208/probe-identity.sh \
  7f95dee9 "$OUT" --stage=a
```

Stage A is a consistency/telemetry capture only; it is not an identity proof.

## Expected duration

- preflight: about 10–20 seconds;
- Stage A probe: about 15–30 seconds, dominated by adb round trips and one
  deliberate two-second separation between samples;
- Stage B addition: one extra sysfs snapshot, normally under one second on top
  of Stage A;
- total coordinated occupancy: under about 60 seconds, with a hard expectation
  of less than two minutes. If adb stalls, the command timeouts bound each
  device read at 20 seconds; treat any stall as a failed/invalid window rather
  than retrying immediately.

## STOP list

Stop before any further action and preserve the first output if any condition
occurs:

1. adb state is not `device`, identity is not `PEDM00/OP4E5D/7f95dee9`, or
   `sys.boot_completed` is not 1.
2. SELinux is not Enforcing, root is not in the expected `u:r:ksu:s0` context,
   or any read returns `Permission denied`/an SELinux denial.
3. Kernel command line is not normal Android boot mode, or the boot is a
   charger/EFI/factory/recovery mode.
4. `3-0055` is missing, is not the `bq27541-battery` OF child at 0x55, lacks
   `qcom,batt_bq28z610`, or is not owned by `fx3-bq28z610-bms`.
5. Ownership, boot ID, adapter runtime state, or power-supply topology changes
   between the before/after boundary reads.
6. `888000.i2c` is suspended or its runtime-PM state cannot be read.
7. ftrace is already active or another event is enabled; someone else owns the
   observation window.
8. A required read returns empty output, nonzero rc, a short read, an I2C
   NACK/transfer error, malformed text, or an SELinux error.
9. Stage B is requested but `/sys/bus/i2c/devices/3-0055/identity_snapshot`
   is absent, or the snapshot reports any per-register error.
10. CONTROL/probe identity is not exactly `0xffa5`, or FW/chemistry/design
    capacity appears as anything other than `UNAVAILABLE_ZERO_WRITE_POLICY`.
11. Suspend/resume, reboot, charger attach/detach test, PD contract change,
    camera/baseband activity, or any concurrent agent action interleaves the
    probe.
12. Anyone proposes `i2cdetect`, opening `/dev/i2c-3`, a second client,
    unbind/rebind, a register write, seal/unseal, firmware/balancing/ship-mode
    activity, or a charging operation.

## What to inspect after the run

- `result.txt` — first and authoritative verdict.
- `prior-state.txt` — boot/window identity.
- `prior-*.record/stdout/stderr` — ownership, DT, adapter, interrupts.
- `stage-a-r*-bms-*.record/stdout/stderr` — direct owner telemetry.
- `stage-a-r*-battery-*` — SMB5 consumer cross-check only.
- `stage-b-identity-snapshot.stdout` — owner-mediated identity bundle.
- `exit-trap.txt` — post-run ownership/boot/PM boundary.

Do not rerun in the same output directory. If a STOP occurs, copy or preserve
`$OUT` before any device recovery or rollback. The probe itself changes no
persistent device state, so rollback is evidence preservation plus the already
approved stock #155 restoration path if an unrelated failure occurs.
