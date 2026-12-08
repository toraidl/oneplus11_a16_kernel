# Stage B build and flash checklist

Offline build of the owner-mediated, zero-new-write identity read. **Not flashed,
not loaded, not run.** The device still has the stock stopgap module
(`ca0df7a2…`, extracted from the boot-45 ramdisk).

## Why this variant

The deployed module inside the boot-45 ramdisk is the **gauge-ksu** build
(`lib/modules/5.15/fx3-bq28z610-bms.ko` = `ca0df7a2bebfd88814e2084db94854159b8faed05c877e288b13ebf3aa02f931`),
not the `impl/gauge` one. The Stage B diff applies to the gauge-ksu source with
1-line offsets and was rebased here against that file.

## Artifact

| Item | Value |
| --- | --- |
| source | gauge-ksu `fx3-bq28z610-bms.c` + `stage-b-owner-readonly.diff` |
| build | external Kbuild against the pinned e5-src / out-ksu |
| peer symbols | `arm_smmu-breadcrumb-20261129/evidence/peer-modules-only.symvers` (modules-only; the full peer symvers collides with vmlinux exports) |
| `.ko` | `fx3-bq28z610-bms.ko`, 454,784 B |
| SHA-256 | see `SHA256SUMS` in this directory |
| vermagic | `5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64` (identical to deployed) |
| exports | none, same as deployed |

## Verification performed

* Strict modpost clean; no unresolved symbols.
* **41/41 imports** CRC-match the pinned `out-ksu/Module.symvers` plus the
  modules-only peer symvers. Deployed module has 36 imports; the five added are
  `jiffies`, `jiffies_to_msecs`, `ktime_get_with_offset`, `sysfs_emit_at` and
  `qcom_smem_get` — timing, one sysfs emitter, and the read-only SMEM summary.
* **No write-capable import added**: no `regmap_write`, no `i2c_smbus_write*`,
  no `i2c_master_send`. The single bus primitive is the existing `i2c_transfer`.
* Source audit of the added block: no CONTROL write, no MAC command, no
  selector. It re-reads the already-selected CONTROL result and standard
  registers only; firmware/chemistry/design-capacity/serial/HMAC are emitted as
  `UNAVAILABLE_ZERO_WRITE_POLICY`.

## Placement (this is the part that must not be improvised)

The module lives in the **boot ramdisk**, not `/vendor`:

* `lib/modules/5.15/fx3-bq28z610-bms.ko` — replace in place;
* `lib/modules/5.15/modules.load` — the gauge row must stay **immediately before**
  `qpnp-smb5-main.ko` (SMB5 consumes the bms supply). Do not reorder.
* `lib/modules/5.15/modules.dep` — the gauge has no dependencies, so no row is
  added; if a packer asserts a row, fix the packer, not the module.

According to `MODULE_LAYOUT.md`, everything else stays where it is; the vendor
partition is untouched by this change.

## Offline gates before the image is offered

1. repack boot, verify unpacked readback hash of the new `.ko` and that
   `modules.load` still has the gauge row directly above `qpnp-smb5-main.ko`;
2. size gate: packed boot ≤ 100,663,296 B (boot-45 baseline is 91,033,600 B and
   the module grows by 29,440 B);
3. `modules.dep` parses and the gauge appears with no dependency line;
4. unpacked boot contains exactly one changed member (the gauge `.ko`);
5. record the new boot hash and keep boot-45 as the named rollback.

## Device run after that flash (read-only)

```sh
adb -s 7f95dee9 shell 'su -c "cat /sys/bus/i2c/devices/3-0055/identity_snapshot"'
```

Expected, and every line matters:

| Line | Pass condition |
| --- | --- |
| `read_scope=owner_direct_standard_commands_zero_new_write` | confirms the zero-write path ran |
| `probe_device_type=0xffa5` | BQ28Z610 at probe time |
| `probe_identity_valid=1` | probe-time type was accepted |
| `control_live=0xffa5` | the sticky CONTROL readback still selects DEVICE_TYPE |
| `*_rc=0` for every register | no NACK or short read |
| `fw_version=UNAVAILABLE_ZERO_WRITE_POLICY` etc. | expected, not a failure |

Then, in the same capture, compare `current` from `identity_snapshot` with
`/sys/class/power_supply/battery/current_now` and `bms/current_now`. That
resolves the sign contradiction recorded in
`runs/202608128T0717Z/STAGE-A-RESULT.md` (bms −287 mA vs battery +287 mA).

## STOP list for the run

1. `identity_snapshot` missing → module did not replace or did not bind; do not
   retry blindly, re-check the ramdisk member and modules.load order;
2. `control_live` not `0xffa5`, or `probe_identity_valid=0` → STOP, no further
   probing, preserve output;
3. any register `_rc` nonzero → preserve, treat as inconclusive;
4. any sign of a second owner of 0x55, a rebind, or a suspend/resume during the
   sequence;
5. any proposal to write a register, MAC-select, seal, program firmware, or run
   a charging operation — out of scope for this probe permanently.

## Rollback

Re-flash the boot image that contains `ca0df7a2…` (boot-45). Nothing on the
device is changed by the read itself; the only persistent change is the module
image.
