# Coordinator discriminator result — run 02 (20261208T0422Z)

Executed the planned one-shot capture on `7f95dee9`, boot ID
`4a864625-1342-4e70-b053-e3bf70ccfc95` (a newer boot than the one that produced
the original 92-line burst; the earlier capture run and its slots belong to
`3238efde`). One `freeze` cycle: PM suspend entry at 100.787525 s, exit at
100.852259 s (65 ms). `suspend_command_rc=1` is the host timeout killing the
blocking adb shell, not a failed suspend. `trace.txt` (7.5 MB) is committed
as raw evidence.

## What the trace shows

| Observation | Count |
| --- | ---: |
| `rpm_return_int` with a negative return | 1,448 |
| of which `ret=-13` (`-EACCES`) | 719 + 116 + 116 + 15 + 15 + 14 + 14 + 11 ≈ 1,020 |
| `ret=-11` (`-EAGAIN`) | 134 + 20 + 15 ≈ 170 |
| `ret=-16` (`-EBUSY`, `988000.i2c`) | 81 |
| `power_supply_changed_work` executions | 12 |
| `turning SE resources` in the captured dmesg | **0** |
| i2c trace events at address `0x55` | **0** |

`-13` appears from `rpm_idle` **and** `rpm_resume` across many unrelated
devices in the same window: `soc`, `soc:regulator-dbb1`,
`soc:qcom,smp2p-npu`, `ac50000.qcom,cci`, `ac4f000.qcom,cci`,
`15000000.apps-smmu`, `5-0008` and more. `888000.i2c` itself shows only
`-EAGAIN`, never `-13`, in this cycle.

## Interpretation against the delegated root cause

**Confirmed (DEVICE_VERIFIED):**

* `-EACCES` on this kernel is the generic runtime-PM-disabled result during the
  system-suspend edge, not a GENI, clock, interconnect, pinctrl or regulator
  permission failure. A single 65 ms freeze cycle produces ~1,020 `-13`
  returns from many unrelated devices, exactly as
  `rpm_resume(): disable_depth > 0 -> -EACCES` predicts.
* `rpm_callback()` rewrites a callback's `-EACCES` to `-EIO`
  (drivers/base/power/runtime.c:537), so a callback resource failure could not
  have produced the original `-13` log text. That inference is now backed by a
  live measurement of the same code returning `-13` broadly with no resource
  involvement.
* The suspend edge is real and short, and non-freezable work
  (`power_supply_changed_work`, 12 executions) does run inside it.

**Not reproduced (UNVERIFIED, and deliberately not claimed):**

* The GENI-specific burst did not recur: zero `turning SE resources` lines and
  zero `0x55` transfers in this 65 ms window. This cycle ended before any gauge
  poll landed inside the gap, so the actor remains unconfirmed.
* The 92-line burst still cannot be tied to a boot or vendor image, because
  reserve5 slot residue mixes boots.

## Consequence

The mechanism is settled; the *trigger* is not. To confirm the actor, the
capture needs the gauge to transfer inside the PM gap, which means a longer
armed window or an induced power-supply change inside it — a separate run with
its own approval, not a retry of this one.

No code change follows from this run. When the real OPLUS gauge replaces the
`fx3-bq28z610-bms` stopgap, the amplification (a full ten-transfer refresh on
every `power_supply_changed`) is the thing to design out, and the suspend-gap
behaviour should be handled in the client's suspend path rather than by
weakening GENI runtime PM.
