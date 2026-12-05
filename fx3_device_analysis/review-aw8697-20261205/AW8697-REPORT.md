# AW8697 5.15 external-module port — offline report

Status: **built and offline-validated; not booted and no runtime claim**.
No device access, adb/fastboot, push, partition write, flash/boot, git
commit/push, or secret was used.  `/home/bruce/kernel_build/.kernel-sources/e5-src`
was treated as read-only and no full kernel build was run.  The complete scoped
artifact set is about 16 MiB, below the 500 MiB limit.

## Result

The stock OnePlus 4.19 AWINIC AW8697 driver set was copied from
`/home/bruce/android_kernel_oneplus_sm8250/drivers/misc/aw8697_haptic/` and
adapted as external modules for the prepared 5.15.197 kernel:

| module | bytes | SHA-256 | ELF depends | aliases |
|---|---:|---|---|---|
| `aw8697.ko` | 1,544,696 | `20502cdf752879ab46e8647cb3c45fea2d0f8b7859c2610facc25a58ef8641c0` | none | `i2c:aw8697_haptic` |
| `haptic.ko` | 1,598,440 | `b59e352b9c11acdec9c4c1ec7ff58b42d9dcae2b9ac10ca49e4bd5f4819ab00f` | `haptic_feedback` | `i2c:haptic_hv` |
| `haptic_feedback.ko` | 367,968 | `f53e52a6c5dbf38f592dc83bd721cacbcd94e4eb12ac2b9a10589d7bcb3acf87` | none | none |

Packable bundle: `aw8697-modules-5.15.197.tar.gz` (829 KiB), plus the
unpacked files in `bundle/`.  The exact vermagic of all three modules is:

```text
5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64
```

The kernel has `CONFIG_MODULE_SIG=y` but `CONFIG_MODULE_SIG_FORCE` unset;
therefore the unsigned external modules are not an offline insertion blocker.
Runtime userspace/module policy is still unverified.

## Confirmed offline facts

1. The exact effective DT node exists and is enabled:

```text
i2c@a8c000/aw8697_haptic@5A
compatible = "awinic,aw8697_haptic"
reg = <0x5a>
reset-gpio = <tlmm 72 0>
irq-gpio = <tlmm 47 0>
qcom,device_id = <0x341>  /* 833 decimal */
status = "ok"
pinctrl-0 = <aw_irq_gpio_default>
```

The parent `i2c@a8c000` node is `status = "ok"` and uses compatible
`qcom,i2c-geni`.  In the 5.15 kernel configuration `CONFIG_I2C=y` and
`CONFIG_I2C_QCOM_GENI=y`, so the I2C bus provider is built in.

2. The DT pinctrl state selects GPIO47 as GPIO input with pull-up and drive
strength 2.  GPIO72 is the reset line directly from the node.  The base
ramdisk evidence loads `pinctrl-msm.ko` at position 40 and `pinctrl-kona.ko`
at position 41; this is the correct provider order.  Because these are vendor
modules, AW8697 insertion must happen after that base ramdisk initialization,
which appending/late loading naturally satisfies.

3. The effective DT also contains `feedback_fb` with compatible
`oplus,haptic-feedback`, matching `haptic_feedback.ko`.

4. Stock 4.19 runtime evidence in
`fx3_device_analysis/stock-noise-baseline-20261203/dmesg-stock.txt` shows the
older `aw8697` driver, not merely `haptic_hv`, binding at `6-005a`: it logs
`aw8697 driver version v1.3.6`, `aw8697_i2c_probe enter`, device id 833,
`aw8697 detected`, probe completion, firmware upload, and later
`vendor.oplus.haptic`/lmvibrator ioctls.  This supports `aw8697.ko` as the
primary port and runtime proof.

5. Neither stock `aw8697.c` nor `haptic_hv.c` contains an input-force-feedback
registration path (`input_register_device`/`FF_RUMBLE`).  The AW8697 user
surface is instead the LED-class vibrator device named `vibrator`, a large
sysfs attribute group under that device, `/dev/awinic_haptic` misc ioctls,
and `/proc/vibrator/touch_style`.  Therefore absence of a new input FF device
is **not** an AW8697 failure.  The input FF evidence belongs to the separate
QTI PM8150B fallback path.

## Source adaptation

The full porting patch is
`evidence/aw8697-4.19-to-5.15.patch` (215 lines).  No register sequence,
waveform index table, firmware selection logic, probe order, GPIO/IRQ logic,
LED/sysfs/misc-ioctl actuator path, or DT compatible string was changed.

Confirmed adaptations:

1. External `src/Makefile` builds the same three stock objects as modules and
   preserves the OnePlus OOS mode with `-DCONFIG_OPLUS_HAPTIC_OOS`.  It also
   supplies `-DOPLUS_FEATURE_CHG_BASIC`; this is required for the stock
   `qcom,device_id` parsing path in `aw8697.c`.  Without it the driver would
   incorrectly keep device id zero instead of 833.  This macro did not add any
   unresolved external dependency in the built objects.
2. `aw8697.c`: defined the pre-6.1 boolean `FW_ACTION_HOTPLUG` as 1 for
   `request_firmware_nowait()`, matching the already forward-ported
   `haptic_hv.c` pattern.
3. `aw8697.c`: removed a dead weak `do_gettimeofday()` shim.  On 5.15 all its
   call sites are compiled out because `KERNEL_VERSION_49` is false; the live
   code already uses `ktime_get()`.
4. `aw8697.c`: converted the removed pre-5.x PM QoS API to
   `cpu_latency_qos_request_active/add/update`, preserving the original
   add-once/update-value semantics.
5. `aw8697.c`: converted `/proc/vibrator/touch_style` to `struct proc_ops` for
   5.10+.
6. `aw8697.c` and `haptic_hv.c`: passed the `struct file *` argument required
   by the 5.15 arm64 `calc_vm_flag_bits(file, flags)` inline API in the mmap
   validation path.
7. `haptic_feedback.c/h`: converted the telemetry timestamp storage to
   `struct timespec64` and `ktime_get_real_ts64()`.
8. `haptic_feedback.h`: added a local layout-compatible fallback definition of
   `struct kernel_packet_info` only when neither OPLUS feedback backend config
   exists.  The stock code already compiles out the actual
   `fb_kevent_send_to_user()` transmission in that configuration.
9. Added empty/minimal local headers `soc/oplus/system/oplus_project.h` and
   `soc/oplus/system/boot_mode.h`.  The compiled AW8697 object does not call
   `is_project()`.  Since `CONFIG_QGKI` is absent, `get_boot_mode()` is not
   referenced; the stock preprocessor path assigns `MSM_BOOT_MODE__NORMAL`.

Exact documented behavior deltas:

- OPLUS factory/RF/WLAN boot-mode gain override is not active because the
  5.15 tree has no OPLUS boot-mode provider/config and the compiled path uses
  normal boot mode.  Normal-boot behavior is unchanged.
- OPLUS DCS telemetry is not transmitted to userspace because the OPLUS
  feedback backend is absent.  Haptic feedback events are still tracked,
  packed, and locally acknowledged by `haptic_feedback.ko`; this is a telemetry
  loss only, not an actuator-path removal.
- No AAC/Richtap, misc-device ioctl, LED/sysfs, firmware upload, RTP, or
  waveform path was disabled.

## Build

Build script: `build.sh`.  Exact command:

```sh
make -C /home/bruce/kernel_build/.kernel-sources/e5-src \
  M=/home/bruce/kernel_build/fx3_device_analysis/review-aw8697-20261205/src \
  ARCH=arm64 LLVM=1 LLVM_IAS=1 CROSS_COMPILE=aarch64-linux-gnu- \
  KBUILD_EXTRA_SYMBOLS=/home/bruce/kernel_build/fx3_device_analysis/review-aw8697-20261205/evidence/Module.symvers.supplement \
  modules
```

Toolchain: Android clang-r450784e / clang 14.0.7, used only as a toolchain.
The forbidden `oneplus11_a16/kernel_platform/common` tree was not used as a
kernel source.  Kernel release input: `5.15.197-o-g5f6c469e916c-dirty`.

The clean rebuild completed with no compiler warnings or errors in
`logs/build.log`.  `KBUILD_EXTRA_SYMBOLS` contains exactly one line for
`shmem_aops` CRC `0xf0cce7e1`.  This is necessary only because the in-tree
`Module.symvers` timestamp/content is stale relative to the current vmlinux:
`.tmp_symversions.lds` in the exact same kernel tree contains the same
`shmem_aops` CRC.  The import itself is real and arises through the arm64
`calc_vm_flag_bits()`/`shmem_file()` inline path used by the preserved mmap
validation code.

## Offline ABI validation

Machine-readable evidence: `validation/validation.json`; text evidence is in
`validation/modinfo.txt`, `validation/modversions.txt`,
`validation/undefined-symbols.txt`, and `validation/validate-summary.txt`.

| module | modversions resolved | unresolved | CRC mismatch | undefined lacking version record |
|---|---:|---:|---:|---:|
| `aw8697.ko` | 90/90 | 0 | 0 | 0 |
| `haptic.ko` | 99/99 | 0 | 0 | 0 |
| `haptic_feedback.ko` | 42/42 | 0 | 0 | 0 |

`haptic.ko` imports the three expected telemetry symbols exported by
`haptic_feedback.ko` (`oplus_haptic_track_dev_err`,
`oplus_haptic_track_fre_cail`, `oplus_haptic_track_mem_alloc_err`).  All other
versioned imports resolve to vmlinux, including `module_layout` CRC
`0x0222dd63` and `shmem_aops` CRC `0xf0cce7e1`.

Both I2C modules preserve the stock lack of `MODULE_DEVICE_TABLE(of, ...)`;
thus they have legacy I2C aliases but **no OF modalias**.  They must be listed
explicitly in `modules.load` or manually inserted.  This is intentional stock
behavior, not a porting omission.

## modules.load / modules.dep ordering

Primary AW8697 proof order:

```text
haptic_feedback.ko
aw8697.ko
```

Dependency lines:

```text
haptic_feedback.ko:
aw8697.ko:
haptic.ko: haptic_feedback.ko
```

`aw8697.ko` has no ELF module dependency.  `haptic_feedback.ko` can be loaded
before or after it, but stock initialization order puts feedback first.
Because all three are manual-load external modules, inserting them after the
retained base ramdisk module sequence means the GENI I2C core, clocks, RPMh,
and `pinctrl-msm.ko`/`pinctrl-kona.ko` providers are already initialized.

`haptic.ko` is included for completeness but must **not** be part of the first
AW8697 proof.  Both `aw8697.ko` and `haptic.ko` register drivers for the same
compatible `awinic,aw8697_haptic`.  Stock evidence identifies the older
`aw8697` driver as the operational OnePlus path.  Loading `haptic.ko` first
could claim or confuse ownership of the same I2C device and invalidate the
experiment.  It is an optional secondary experiment only after the primary
result is captured.

## First authorized runtime checklist

Do not treat probe, input-device existence, and physical vibration as one
result.  Record them separately.

1. **Preload state**
   - Preserve the first-run dmesg and `/proc/device-tree` evidence.
   - Confirm `aw8697_haptic@5A` exists on the running 5.15 DT.
   - Confirm the stock/OPlus firmware files are present in the runtime firmware
     search path, especially `aw8697_haptic_235_19161.bin` and
     `aw8697_rtp.bin` (stock 4.19 logs show both are requested through the
     sysfs firmware fallback).  These binary firmware files are not part of
     this source bundle.
   - Decide explicitly whether `qti-haptics.ko` is loaded.  For the first
     AW8697 physical-vibration proof, keep the QTI module absent or inactive
     so PM8150B cannot be mistaken for the actuator source.
2. **Insert only the primary modules**: `haptic_feedback.ko`, then
   `aw8697.ko`.
3. **Probe/bind evidence, not vibration**:
   - dmesg contains `aw8697 driver version v1.3.6`,
     `aw8697_i2c_probe enter`, `aw8697->device_id=833`,
     `aw8697 detected`, and `probe completed successfully`.
   - `/sys/bus/i2c/devices/6-005a/driver` resolves to the `aw8697_haptic`
     driver (bus number may be verified live; stock evidence used `6-005a`).
   - No `haptic_hv`/AWINIC v0.0.0.13 probe claim is present for the same
     address.
4. **Userspace surface evidence, still not vibration**:
   - `/dev/awinic_haptic` exists.
   - `/sys/class/leds/vibrator/` exists and contains the AW8697 attributes
     (`activate`, `duration`, `f0`, `gain`, `seq`, `rtp`, `device_id`, etc.;
     exact list should be captured live).
   - `/proc/vibrator/touch_style` exists.
   - Do not require an AW8697 input FF device: the driver does not implement
     one.  Any `qti-haptics` input FF device is evidence for the fallback path,
     not AW8697.
5. **Firmware evidence**:
   - Capture whether `aw8697_haptic_235_19161.bin` and `aw8697_rtp.bin` load
     successfully, including checksum/size lines.  Firmware failure is a
     distinct failure from I2C probe failure.
6. **Physical actuation evidence**:
   - Trigger the stock HAL path (`cmd vibrator_manager feedback` / synced
     feedback, as appropriate for the build) and separately try a controlled
     LED/sysfs activation only if the operator approves.
   - Record whether physical vibration is actually felt/observed.  A successful
     probe or successful sysfs write without physical motion is **not** a pass.
   - Capture dmesg before/during/after; confirm no crash, WARN, I2C storm, or
     uncontrolled continuous vibration.
7. **Regression checks**: confirm touch, audio playback, display/UI, suspend
   path, and unrelated input devices remain operational.
8. **Fallback distinction**: if AW8697 probes but does not physically vibrate,
   only then run a separately labeled QTI PM8150B test with
   `qti-haptics.ko`.  A vibration in that second test must be reported as QTI
   fallback evidence, not as an AW8697 success.

## Risks and unverified claims

Unverified:

- Whether the external modules load under the real runtime rootfs/ramdisk
  policy.
- Whether the AW8697 chip responds on I2C address 0x5a in the 5.15 boot.
- Whether required firmware binaries are present in the 5.15 runtime image.
- Whether physical vibration occurs.
- Whether suspend/resume and long-running RTP streaming are stable.
- Whether the optional `haptic.ko` driver is useful on this hardware; stock
  evidence makes it secondary, not primary.

Risks:

- `haptic.ko` and `aw8697.ko` compete for the same compatible if both are
  loaded before binding order is controlled.  Use the primary-only order
  above.
- The mmap/Richtap path is preserved and now depends on the genuine exported
  `shmem_aops` symbol through arm64 inline validation.  It is ABI-validated
  offline but not runtime-tested.
- OPLUS telemetry and factory-boot-mode special behavior are reduced as
  documented above.  Neither is expected to affect normal physical actuation.
- The driver performs direct register access, firmware uploads, mmaped RTP
  streaming, and LED/sysfs actuation.  Runtime testing must be single-shot,
  evidence-preserving, and immediately stopped if continuous vibration or an
  I2C error storm appears.

Fallback: keep `fx3_device_analysis/review-haptics-20261205/qti-haptics.ko`
unchanged as the separately validated QTI PM8150B fallback.  Do not mix the
two physical-vibration conclusions; each authorized runtime test must label
which driver owned the actuator path.
