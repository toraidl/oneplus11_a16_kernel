# Same-boot GENI capture — run 20261208T1120Z (executed)

**Executed on the device.** Read-only, no partition write, no module load, no
reboot, no register access, no `i2cdetect`. Boot ID
`3238efde-3f2f-4ad1-9b94-38e40b3e8e54`, uptime ≈ 800 s at arm S.

Image identity: the running boot is **boot-45** (exact prefix match), and its
kernel payload is **byte-identical to boot-28**. See [ATTRIBUTION.md](ATTRIBUTION.md).
The collector's attestation gate stays open because it is pinned to boot-28;
that gap is reported, not explained away.

## Arms

| Arm | Receipt | Result |
| --- | --- | --- |
| S, shell (uid 2000) | `S/receipt.json` | CAPTURED_REVIEW_PENDING |
| P, root via `su -c` (uid 0, `u:r:ksu:s0`), read-only | `P/receipt.json`, `P-approval.json` | CAPTURED_REVIEW_PENDING |
| Review | `review.json` | **STOP_UNVERIFIED**, 9 gaps listed below |

Both arms bind to the same boot ID, slot and serial; the P approval binds to the
sealed S receipt hash.

## What the capture establishes

**DEVICE_VERIFIED, 888000.i2c (BQ gauge bus)**

* Platform device bound to `geni_i2c`; adapter `i2c-3` registered.
* Live OF children instantiated: `3-000a` (`rk826_fastcg@0a`), `3-0055`
  (`bq27541-battery@55`), `3-0068` (`da9313-divider@68`).
* `3-0055` is **BOUND** to `fx3-bq28z610-bms` (the earlier stopgap BMS module).
* `3-000a` and `3-0068` are **UNBOUND** with no driver in this kernel; neither
  appears in `/sys/kernel/debug/devices_deferred` (root arm), so this is a
  missing-driver condition, not a resource or supplier failure.
* IRQ 116 count progressed 257,564 → 263,054 across the two passive samples
  (≈5.5k interrupts): the bus is genuinely transferring while sampled.
* `/power/runtime_status = active`, `runtime_active_time = 288,500 ms`,
  `runtime_suspended_time = 980,428 ms` (P arm, sample p1).
* fw_devlink suppliers present and active: `100000.qcom,gcc`, `f000000.pinctrl`.

**DEVICE_VERIFIED, 994000.i2c (charger bus)**

* Bound to `geni_i2c`; adapter `i2c-6` registered.
* Live child `6-005c` (`mp2650-charger@5c`) instantiated, **UNBOUND** (no driver
  ported yet), not deferred.
* IRQ 119 count 0 in every sample; `/power/runtime_status = suspended`,
  `runtime_active_time = 311 ms` — idle because no client is bound.

**SOURCE_VERIFIED**

* `i2c-qcom-geni` is built in: P arm `/proc/modules` (163 modules) lists
  `msm_geni_serial`, `qpnp_smb5_main`, `fx3_bq28z610_bms` and no
  `i2c_qcom_geni`.
* Live raw FDT sha256 `0d70cdefe8dede87f32adba3bdeceb32f6cf6ad261885a05707b3477dee677dc`
  (1,122,378 B, root-read from `/sys/firmware/fdt`, committed as a hash only).
* Kernel payload identical between boot-28 and boot-45: `6f1c834c…` (see
  ATTRIBUTION.md). The GENI driver under test therefore lives in identical
  bytes on both images.

## Gate verdict

| Question | Answer |
| --- | --- |
| Do both GENI controllers have real resources and a real binding on one boot? | **YES** — DEVICE_VERIFIED |
| Are the four charging I2C clients instantiated from live DT? | **YES** — DEVICE_VERIFIED |
| Why are RK826 / DA9313 / MP2650 unbound? | No driver in this kernel, and not deferred — DEVICE_VERIFIED |
| Is the bus actually transferring? | 888000 yes (IRQ growth), 994000 no (no client) — DEVICE_VERIFIED |
| Which GENI transfer mode (FIFO vs SE DMA) is used? | **UNVERIFIED** — no transfer-mode evidence; the tool refuses to infer it |
| Is the live image the pinned boot-28 baseline? | **NO** — it is boot-45 with an identical kernel payload (ATTRIBUTION.md) |
| Is vendor.img identity established? | **NO** — UNVERIFIED, not measured |

**Consequence for Phase 4.2** — the GENI prerequisite for attaching an I2C
client to the provider registry is satisfied for this image, with one design
constraint the capture made concrete: **`3-0055` already has an owner**
(`fx3-bq28z610-bms`). The original OPLUS gauge cannot bind that address until
the stopgap is retired from the same package; otherwise two drivers contend for
0x55. That is now a named single-owner item, not a discovery.

## Collector defects found by running it (all fixed here)

The tool was written but never executed against hardware; the first live runs
found four defects. All first outcomes are preserved under
`runs/20261208T1058Z` (STOP `slot_unreadable`) and `runs/20261208T1112Z`
(captured, but with the mis-keyed PM blocks).

1. **A/B assumption.** `slot_suffix` is empty on PEDM00 (no `_a`/`_b` by-name
   partitions, `ro.build.ab_update` empty). The guard stopped with
   `slot_unreadable`. Fixed by normalising to `aonly` only when both non-A/B
   discriminators agree, and recording both discriminators as evidence.
2. **Script/parser key mismatch.** `device-capture.sh` emitted `$tag/product`
   while the parser requires `model`, so a clean capture stopped with
   "missing or changed model". Fixed; a contract test now asserts that every
   identity key the parser needs is actually emitted by the script.
3. **`/power/runtime_usage` on 5.15.** That attribute does not exist on this
   kernel, so the PM gate could never pass. Fixed to require `runtime_status`
   plus an active/suspended time counter, and to state the 5.15 counter set.
4. **Shell helper variable shadowing.** `pm()` assigned the global `tag`, which
   rewrote its caller's prefix and produced `p0/888000/994000/...`, silently
   losing the second controller's PM data (`runs/20261208T1112Z`). Fixed by
   using `pm_tag`/`pm_entry`, `snap_tag` and `id_tag`; a contract test now
   forbids bare `tag=`/`entry=`/`node=` assignments in helpers.

## Remaining gaps (9, all deliberately open)

Same-boot attribution per the collector's pinned baseline; kernel boot start
(dmesg ring rotated, 4 MB); bind reason for `000a`/`0068`/`005c` (measured
absent rather than driver-supplied); GENI transfer mode for both controllers;
994000 activity (no client). None of these are inferred, estimated or filled
from the stock reference.

## Reproduce

```sh
python3 fx3_device_analysis/geni-sameboot-capture-20261208/collect.py preflight
python3 fx3_device_analysis/geni-sameboot-capture-20261208/collect.py shell --output <new-dir>/S
# coordinator review of the sealed S receipt, then a new P-approval.json
python3 fx3_device_analysis/geni-sameboot-capture-20261208/collect.py privileged \
  --shell <new-dir>/S --approval <new-dir>/P-approval.json --output <new-dir>/P
python3 fx3_device_analysis/geni-sameboot-capture-20261208/collect.py review \
  --shell <new-dir>/S --privileged <new-dir>/P --output <new-dir>/review.json
```
