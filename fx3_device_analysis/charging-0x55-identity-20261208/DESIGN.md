# Find X3 0x55 gauge identity probe design

**Status: offline design only.** Nothing in this delivery was executed on the
device, and no kernel or module was built. The execution asset is the host
script in this directory; the kernel change is only a reviewed unified diff in
`evidence/stage-b-owner-readonly.diff`.

## Identity claim and zero-write boundary

The question is not whether `oplus,bq27541-battery` matched. That compatible
only describes the driver binding. The useful claim has three levels:

1. **Physical functional identity** — the same sole owner at `3-0055` can read
   a BQ28Z610 device-type result and a coherent set of live gauge telemetry
   from the BQ27541/BQ28Z610 standard-command map.
2. **Configuration identity** — the effective OF node carries
   `qcom,batt_bq28z610`, so the board integration expects the BQ28Z610 2S
   gauge. This is only intent, not physical proof.
3. **Cryptographic pack authenticity** — a challenge/response or protected
   battery authentication result. A fresh authentication exchange is impossible
   under the zero-register-write rule: the reference implementation writes the
   authentication data and checksum registers before reading the response
   (`/home/bruce/android_kernel_oneplus_sm8250/drivers/power/oplus/gauge_ic/oplus_bq27541.c:5945-5963`).
   This design therefore does not claim fresh cryptographic authenticity.

"Read-only" here means no data-bearing write to a gauge register or data-flash
location. A normal two-message I2C register read still uses a write phase that
carries only the one-byte register selector, exactly as the existing shim does
in `fx3_bq_read_word()` (`fx3_device_analysis/review-charging-20261205/impl/gauge/fx3-bq28z610-bms.c:185-202`).
By contrast, writing a CONTROL subcommand such as DEVICE_TYPE or FW_VERSION is
a data-bearing register write, even though TI treats the subcommand itself as
read-only information. The existing shim already performed one DEVICE_TYPE
selection during probe (`fx3_device_analysis/review-charging-20261205/impl/gauge/fx3-bq28z610-bms.c:204-220`);
Stage B may expose and re-read that already-selected CONTROL result, but it
must not select another subcommand.

## Stage A — passive, zero new bus access of our own

Stage A uses only state and telemetry already exposed by the bound owner. It is
the first stage and must always run before Stage B. It proves consistency,
freshness of the returned telemetry at syscall granularity, and ownership; it
does not by itself prove chip identity.

### Ownership and DT facts

| Path / attribute | Fact yielded | Can be stale or synthesized? |
| --- | --- | --- |
| `/sys/bus/i2c/devices/3-0055` symlink and resolved target `/sys/devices/platform/soc/888000.i2c/i2c-3/3-0055` | The client exists on adapter `i2c-3` at address 0x55. | Not telemetry; can only show instantiation, not electrical identity. |
| `/sys/bus/i2c/devices/3-0055/name` | Expected `bq27541-battery`. | Kernel-client name from DT/driver core, not chip identity. |
| `/sys/bus/i2c/devices/3-0055/modalias` | Expected OF modalias containing `oplus,bq27541-battery`. | Binding metadata only. |
| `/sys/bus/i2c/devices/3-0055/uevent` | `DRIVER=fx3-bq28z610-bms`, OF name/fullname/compatible. | Binding metadata only; proves current owner at read time. |
| `/sys/bus/i2c/devices/3-0055/driver` symlink | Expected `../../../../../../bus/i2c/drivers/fx3-bq28z610-bms`. | Can change across an unbind/rebind race; must be compared before and after the sample. |
| `/sys/bus/i2c/devices/3-0055/of_node` symlink | Expected `/soc/i2c@888000/bq27541-battery@55`. | DT linkage only. |
| `/sys/firmware/devicetree/base/soc/i2c@888000/bq27541-battery@55/qcom,batt_bq28z610` | Presence of the BQ28Z610 selector. | Pure configuration; not physical evidence. The effective-DT property is visible in `fx3_device_analysis/dtbo/dtbo.0.dts:16295-16302`. |
| `/proc/modules` row `fx3_bq28z610_bms` | Module is loaded and live. | Does not prove it still owns the client; use the driver symlink too. |
| `dmesg` line `read-only external gauge online, device_type=0x....` | Probe-time device-type result if retained in the ring. | Same-boot but may be absent because the 4 MiB ring rotates; absence is not a failure of identity, and presence is probe-time rather than fresh evidence. |

The same-boot capture already established the concrete ownership baseline:
`3-0055` was bound to `fx3-bq28z610-bms`, while `3-000a` and `3-0068` were
unbound (`fx3_device_analysis/geni-sameboot-capture-20261208/runs/20261208T1120Z/REPORT-RUN.md:25-38`).

### Direct owner telemetry: `/sys/class/power_supply/bms`

The shim registers a notifier-only power supply named `bms`; it does not create
a second `battery` supply (`fx3_device_analysis/review-charging-20261205/impl/gauge/fx3-bq28z610-bms.c:438-457`,
`fx3_device_analysis/review-charging-20261205/impl/gauge/fx3-bq28z610-bms.c:519-534`).
Every supported non-`present` property performs a synchronous refresh before
selecting the returned property (`fx3_device_analysis/review-charging-20261205/impl/gauge/fx3-bq28z610-bms.c:302-370`,
`fx3_device_analysis/review-charging-20261205/impl/gauge/fx3-bq28z610-bms.c:388-435`).
Thus a successful read is fresh within the enclosing sysfs/adb round trip, but
there is no kernel-exported per-register timestamp. The host script records
host nanosecond timestamps immediately before and after each read and treats
that round trip as the freshness bound.

| Attribute | Meaning in this shim | Units/sign/freshness | Stale/synthesis caveat |
| --- | --- | --- | --- |
| `type` | Constant `Mains` from the shim's descriptor/property handler. | None. | Entirely synthesized by the driver and useless for battery identity. |
| `capacity` | SOC register 0x2c. | Integer percent 0–100. Fresh only if the full refresh succeeds. | Not design capacity; both `soc` and `real_soc` are the same value in this shim. |
| `voltage_now` | Voltage register 0x08. | µV, positive pack voltage; raw mV × 1000; accepted only in 2.5–9.5 V. | Pack voltage, not either cell voltage. |
| `current_now` | Average-current register 0x14 as signed mA, negated by the shim. | µA, **positive while discharging**, negative while charging in this shim's donor convention (`fx3_device_analysis/review-charging-20261205/impl/gauge/fx3-bq28z610-bms.c:256-263`). | Sign convention differs from other power-supply consumers; do not compare sign without conversion. |
| `temp` | Temperature register 0x06. | deci-°C; raw 0.1 K minus 2731 (`fx3_device_analysis/review-charging-20261205/impl/gauge/fx3-bq28z610-bms.c:265-268`). | Pack/gauge temperature only; not connector or skin temperature. |
| `charge_counter` | Remaining-capacity register 0x10. | µAh; raw mAh × 1000. | Remaining capacity, not passed charge. |
| `charge_full` | Full-charge-capacity register 0x12. | µAh; raw mAh × 1000. | Learned FCC, not design capacity. |
| `cycle_count` | Cycle-count register 0x2a. | Count. | Failure of this optional register does not fail the aggregate refresh in the existing shim. |
| `time_to_full_now` | Time-to-full register 0x18. | Seconds; raw minutes × 60. | Zero can be a valid gauge answer when not charging; failure must be distinguished by read rc, not by zero. |
| `present` | Reads flags register 0x0a and then unconditionally returns 1 if the read succeeds. | Boolean, but really "flags read succeeded". | Synthesized present bit; not a physical battery-present bit. |

Missing attributes are also evidence: there is no `serial_number`,
`manufacturer`, `model_name`, `technology`, `charge_full_design`, `status`,
per-cell voltage, or authentication property in the current shim.

### SMB5 `battery` cross-check

`/sys/class/power_supply/battery/*` belongs to the SMB5 owner, not the gauge.
The SMB5 fallback reads the `bms` power supply when the DT QG IIO list is
absent (`fx3_device_analysis/review-charging-20261205/impl/smb5-bms-fallback.diff:41-88`).
Read `capacity`, `voltage_now`, `current_now`, `temp`, `charge_counter`,
`charge_full`, `status`, and `present` only as a consumer-side consistency
check. They can be transformed, cached, signed differently, or absent for SMB5
reasons and are never identity evidence.

### IIO and debugfs

The shim registers `iio:deviceN` as a child of `3-0055` with channel types for
energy/current/voltage/temp/count/timestamp/index (`fx3_device_analysis/review-charging-20261205/impl/gauge/fx3-bq28z610-bms.c:160-183`).
Because the channel specs do not set `.indexed`, several energy channels map to
the same sysfs name shape (`in_energy_processed`); the IIO core names
non-indexed channels only by direction/type/postfix (`/home/bruce/kernel_build/fx3_device_analysis/review-ksu-20261205/build-v3.2.2/e5-src/drivers/iio/industrialio-core.c:1120-1132`).
Stage A therefore records the IIO directory and values but does not use them as
proof. The shim defines no driver debugfs interface.

### What Stage A proves

Stage A proves: correct same-boot client/owner/OF binding; live synchronous
telemetry responses through the sole owner; consumer consistency or mismatch;
and no obvious placeholder-only path. It cannot prove that the silicon is a
BQ28Z610 because no device-type attribute is exposed by the current shim.

## Stage B — owner-mediated read-only identity snapshot

Stage B is the intended sufficient engineering probe. It requires the small
shim addition in `evidence/stage-b-owner-readonly.diff` to be present in the
running module. The patch adds one read-only sysfs attribute:

`/sys/bus/i2c/devices/3-0055/identity_snapshot`

A single `cat` enters the owner's existing mutex, performs a bounded sequence
of direct standard-command reads through the existing client, and emits both
per-register return codes and decoded values. The owner remains the only I2C
client owner. No second client, no unbind/rebind, no bus scan, and no register
write is added.

### Executable zero-write register set

| Register | Name in shim/reference | Why it is in the snapshot | Semantics emitted by Stage B |
| --- | --- | --- | --- |
| `0x00` CONTROL | `BQ_REG_CNTL` in the shim; `BQ27541_REG_CNTL` in reference | Re-reads the result of the DEVICE_TYPE selection that the existing owner already performed at probe. A live `0xffa5` is the strongest zero-new-write identity datum. Reference constants: DEVICE_TYPE subcommand `0x0001` and BQ28Z610 value `0xffa5` at `/home/bruce/android_kernel_oneplus_sm8250/drivers/power/oplus/gauge_ic/oplus_bq27541.h:53-60,162-166`. | Raw u16 plus rc; marked `sticky_last_selected`, not a fresh subcommand selection. |
| `0x06` Temperature | shim `BQ_REG_TEMP`, reference `BQ27541_REG_TEMP` | A plausible, changing temperature is live telemetry evidence. | raw 0.1 K; decoded deci-°C = raw − 2731. |
| `0x08` Voltage | shim `BQ_REG_VOLT`, reference `BQ27541_REG_VOLT` | Confirms a plausible 2S pack measurement rather than a dead or synthetic supply. | raw mV; decoded µV, positive magnitude. |
| `0x0a` Flags | shim `BQ_REG_FLAGS`, reference `BQ27541_REG_FLAGS` | Provides gauge status bits and a second live control-independent response. | raw u16 bitfield only; no overdecoded bits. |
| `0x10` RemainingCapacity | shim `BQ_REG_RM`, reference `BQ27541_REG_RM` | Capacity telemetry coherence with SOC/FCC. | raw mAh; decoded µAh. |
| `0x12` FullChargeCapacity | shim `BQ_REG_FCC`, reference `BQ27541_REG_FCC` | Distinguishes learned pack capacity from missing/zero placeholders. | raw mAh; decoded µAh; explicitly not design capacity. |
| `0x14` AverageCurrent | shim `BQ_REG_AI`, reference `BQ27541_REG_AI` | Signed live current is the strongest quickly changing telemetry authenticity check. | raw s16 mA; decoded shim-convention µA positive discharge. |
| `0x16` TimeToEmpty | shim `BQ_REG_TTE`, reference `BQ27541_REG_TTE` | Cross-check for current/sign/state. | raw minutes; decoded seconds. |
| `0x18` TimeToFull | shim `BQ_REG_TTF`, reference `BQ27541_REG_TTF` | Cross-check when charging. | raw minutes; decoded seconds; valid zero remains zero. |
| `0x2a` CycleCount | shim `BQ_REG_CC`, reference `BQ27541_REG_CC` | Pack-history telemetry coherence. | raw count. |
| `0x2c` StateOfCharge | shim `BQ_REG_SOC`, reference `BQ27541_REG_SOC` | Primary user-visible gauge telemetry. | integer percent. |

The reference driver uses the same CONTROL mechanism for device type and FW
version (`/home/bruce/android_kernel_oneplus_sm8250/drivers/power/oplus/gauge_ic/oplus_bq27541.c:4126-4147`)
and implements CONTROL writes through `bq27541_cntl_cmd()` (`/home/bruce/android_kernel_oneplus_sm8250/drivers/power/oplus/gauge_ic/oplus_bq27541.c:1622-1625`).
That is exactly why FW version is excluded here.

### Identity facts explicitly unavailable under the zero-write rule

These must be reported as `UNAVAILABLE_ZERO_WRITE_POLICY`, never as zero:

| Desired fact | Reference mechanism | Why excluded |
| --- | --- | --- |
| FW version | CONTROL subcommand `0x0002`, then read CONTROL (`oplus_bq27541.h:53-57`, use at `oplus_bq27541.c:4145-4147`) | Requires a new data-bearing CONTROL write. |
| Chemistry ID/string | BQ27541 CONTROL CHEM_ID `0x0008`; BQ28Z610 device-chemistry block command `0x4b` through `0x3e` then block `0x40` (`oplus_bq27541.h:275-278`, implementation `oplus_bq27541.c:2201-2222`) | Both paths require a selector/command write. |
| Design capacity | Data-flash/MAC configuration, not a direct standard telemetry register | Requires data-flash/MAC selection/write access; also easy to confuse with learned FCC. |
| Serial/manufacture date/VDM block | BQ28Z610 MAC/block commands such as `0x004c`/`0x004d`/`0x0070` in the newer OPLUS header (`oneplus11_a16/vendor/oplus/kernel/charger/v2/gauge_ic/oplus_hal_bq27541.h:294-296,350-355`) | Requires a MAC/block selector write. |
| Fresh pack authentication | Writes authentication data and checksum, then reads the HMAC response (`oplus_bq27541.c:5945-5963`) | Active writes and cryptographic protocol state are outside the approved window. |
| Seal state / operation status / balancing state | BQ28Z610 MAC operation-status command `0x0054` through `0x3e` (`oplus_bq27541.h:269-274`, implementation `oplus_bq27541.c:2242-2265`) | Requires a MAC selector write; balancing is an excluded operational domain. |

The diff additionally reads the Qualcomm shared-memory battery authentication
handoff block (item 418) as memory only. The 4.19 layout is three 44-byte
SHA1 result records plus a 16-byte wireless record (`oplus_bq27541.h:431-453`),
and the reference driver obtains it with `qcom_smem_get()` (`oplus_bq27541.c:5985-6043`).
The snapshot emits only item size, result integers, and nonzero-byte booleans,
never the challenge/response bytes. This is **authentication-relevant boot
evidence**, not fresh authentication proof: the Linux driver normally uses
those messages in an active exchange (`oplus_bq27541.c:3074-3105`), which this
probe deliberately does not perform.

### What Stage B proves and assumes

If all gates pass and `control_live=0xffa5`, Stage B proves physical functional
identity to engineering standard: a device behind the sole owner at 0x55
preserved the owner's probe-time DEVICE_TYPE selection and continues to answer
the BQ28Z610/BQ27541 standard telemetry map with coherent, freshly read values.
It assumes the CONTROL selection is sticky because no other owner or control
write exists. It does not prove firmware revision, chemistry string, design
capacity, serial number, or cryptographic authenticity.

## Stage C — direct bus read: not needed and not implemented

Stage C is unnecessary because Stage B can obtain every zero-write fact that a
direct host transfer could obtain, while keeping the existing owner and its
mutex in the path. It is therefore intentionally stopped at B.

A blanket scan (`i2cdetect` or equivalent) is forbidden because it is not a
pure read: depending on mode it issues SMBus quick commands or byte writes to
every address, including the unbound RK826 at 0x0a and DA9313 at 0x68 on the
same bus. Those devices are part of the charging/converter topology and must
not receive opportunistic commands. Even a single-address `/dev/i2c-3` transfer
would bypass the owner mutex, can collide with SMB5-triggered shim telemetry,
can confuse NACK/short-read attribution, and may itself require a write phase
or SMBus command mode that is indistinguishable from a register write at the
transaction level. If Stage B is absent or fails, the correct outcome is STOP,
not escalation to C.

## Invalidation and falsification conditions

Any of the following invalidates the affected sample and stops the run:

- boot ID changes, adb disconnects, or the device reboots during the window;
- `sys.boot_completed` is not 1, uptime is too fresh, SELinux is not Enforcing,
  or the command line indicates a charger/EFI/factory/recovery mode rather than
  normal Android boot;
- the client path, OF node, `qcom,batt_bq28z610` selector, or owner symlink is
  absent or changes before/after sampling;
- another driver owns `3-0055`, the shim is rebound between samples, or a
  second matching owner appears;
- tracing is already active, meaning another agent may own the coordinated
  observation window (the probe does not clear or alter that buffer);
- a required read returns an error, empty output, malformed value, NACK
  (`-ENXIO`/`rc` failure surfaced by the kernel), short transfer, or SELinux
  denial (`Permission denied`/`avc` evidence);
- suspend/resume interleaves the sample, or the adapter runtime-PM status is
  not active at both boundaries while telemetry is being read;
- CONTROL is not `0xffa5`, probe-cached device type differs from live CONTROL,
  or identity is one of the accepted compatibility aliases (`0x0541`/`0xa5ff`)
  when the question is specifically BQ28Z610;
- telemetry is implausible or internally inconsistent: voltage outside
  2.5–9.5 V, SOC outside 0–100, temperature outside −50.0–100.0 °C, FCC/RM
  negative, or host timestamps show a suspiciously identical repeated block
  across readings that should have been re-read;
- any unexpected write-like intent is observed in the command stream or any
  agent reports concurrent work on SMB5/USB-PD/baseband/camera resources.

"Read failed" and "read zero" are distinct in all outputs: failure preserves
the numeric/missing rc and stderr; zero is valid only when rc=0 and the exact
stdout value is numeric zero. `UNAVAILABLE_ZERO_WRITE_POLICY` is a policy
result, not a hardware zero.

## STOP conditions and first-outcome rule

STOP before any further action on: wrong device/model/serial/boot, non-root or
SELinux denial, wrong owner, active tracing owned by anyone, charging/EFI boot,
adapter PM failure, missing Stage B interface when `--stage=b` was requested,
any NACK/short-read error, any evidence of a second owner, any unexpected
suspend/resume, or any instruction to scan/write/unbind. The first `result.txt`
is never overwritten; later cleanup only appends boundary evidence.

## Rollback

The probe leaves no device state changed: it writes nothing to tracefs, sysfs,
`/data`, `/vendor`, partitions, module state, services, registers, RTC, kmsg,
or `/sys/power`. Host output is the only persistent product. If anything else
goes wrong, the baseline restoration path remains the tested stock #155 path
required by the project authorization; do not attempt local repair by
unbinding, rebinding, flashing, scanning, or writing gauge registers. Preserve
the first capture before any approved rollback.

## SELinux

The root shell used by prior captures is uid 0 in context `u:r:ksu:s0`, and the
same-boot capture already read the relevant client sysfs hierarchy with that
context (`fx3_device_analysis/geni-sameboot-capture-20261208/runs/20261208T1120Z/REPORT-RUN.md:14-18`).
Every probe operation is a sysfs/proc/devicetree read through that context. No
policy change, permissive mode, relabel, `setenforce`, or new SELinux rule is
required or permitted. A denial is a STOP/invalid result, not something to
work around.
