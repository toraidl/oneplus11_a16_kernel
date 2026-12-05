# AW8697 first runtime candidate

## Result

**PASS**. The candidate was packed offline only. It was not booted, flashed, pushed, or tested on a device.

- Candidate: `/home/bruce/kernel_build/fx3_device_analysis/review-aw8697-20261205/boot-stage13-touch-neon4-ksu-v3.2.2-kgsl-abi-fix-aw8697.img`
- Size: `99282944` bytes (`1380352` bytes below the `100663296` cap)
- SHA-256: `ae1cc01773037dd6dd88a057dae0ab2e7e0fedfae6212eb61fcc48125654c44d`
- Base image SHA-256: `31bff422c55f3921ff2448d2560fef0159e3ad678aadc776780f53584d0318e2`
- Exact validation JSON: `/home/bruce/kernel_build/fx3_device_analysis/review-aw8697-20261205/runtime-candidate-validation.json`

## Exact boot command for the coordinator

Do not execute it from this workspace without explicit authorization:

```sh
fastboot boot /home/bruce/kernel_build/fx3_device_analysis/review-aw8697-20261205/boot-stage13-touch-neon4-ksu-v3.2.2-kgsl-abi-fix-aw8697.img
```

## Payload delta

Only these payload records differ from the pinned KGSL base ramdisk:

1. `lib/modules/5.15/haptic_feedback.ko` — added, `367968` bytes, SHA-256 `f53e52a6c5dbf38f592dc83bd721cacbcd94e4eb12ac2b9a10589d7bcb3acf87`
2. `lib/modules/5.15/aw8697.ko` — added, `1544696` bytes, SHA-256 `20502cdf752879ab46e8647cb3c45fea2d0f8b7859c2610facc25a58ef8641c0`
3. `lib/modules/5.15/modules.load` — appended exactly:
   ```text
   haptic_feedback.ko
   aw8697.ko
   ```
4. `lib/modules/5.15/modules.dep` — appended exactly:
   ```text
   haptic_feedback.ko:
   aw8697.ko:
   ```

`lib/modules/5.15/haptic.ko` is deliberately absent because it uses the same `awinic,aw8697_haptic` compatible and may win probe ordering against the primary stock driver.

## Byte-preservation evidence

Validation reads the candidate back and confirms:

- kernel/Image byte-identical, SHA-256 `6f1c834c48037d43175b3632437ddc2bf80ec042d2c0438ba2fa2c5cad2247f5`
- DTB byte-identical, SHA-256 `3157c2de649fd5fe1124e6203709c13b57244a2445235947d4e8803ca38160d2`
- bootconfig footer byte-identical, SHA-256 `87929f6a915f38953e0bccf23099acbce703c95e6d8981e7c6d7d7d2fa02a22c`
- bootconfig payload byte-identical
- `lib/modules/5.15/msm_kgsl.ko` byte-identical, SHA-256 `a688a05500fd431da5f3591917ac2cdc2e6fcbb6166a3d37f716e1afc476bf1b`
- all unrelated CPIO records byte-identical, including raw metadata/padding
- all pre-existing CPIO member order preserved
- the only boot-header byte differences are the ramdisk-size field bytes 16–19
- second and recovery_dtbo sections remain empty
- section extents exactly consume the output image
- `validation.json` lists every candidate CPIO record with its index, status, size, mode, inode, and payload SHA-256

## First authorized runtime checklist

The runtime tester must distinguish probe/bind from physical vibration and from the QTI fallback:

1. Boot only with `fastboot boot`; do not flash.
2. Confirm base platform health first: touch, KSU, UI, audio, and no new crash.
3. Confirm `i2c@a8c000` / GENI adapter exists and the AW8697 driver binds the client at address `0x5a`.
4. Look for stock-style probe evidence in `dmesg`: AW8697 probe enter, GPIO parsing, `device_id=833`, chip detection, probe completion, and firmware-load success or explicit firmware errors.
5. Confirm `/dev/awinic_haptic` exists.
6. Confirm `/sys/class/leds/vibrator` exists and inspect its sysfs attributes.
7. Confirm `/proc/vibrator/touch_style` exists if userspace uses it.
8. Use `cmd vibrator_manager synced` and `cmd vibrator_manager feedback` only after the AW8697 probe evidence is captured; record whether physical vibration occurs.
9. Do **not** treat an input force-feedback device as required: AW8697 stock code has no input-FF registration path. Input FF evidence such as `qti-haptics` is the separate QTI fallback.
10. Capture complete `dmesg`, focusing on AW8697 firmware, I2C, probe-order, and unresolved-symbol errors.
11. If AW8697 does not physically vibrate, keep the already validated QTI PM8150B module as the fallback rather than loading `haptic.ko` in the first proof.

## Unverified claims

Offline packing proves image structure and byte preservation only. It does not prove live `insmod` symbol resolution, runtime unsigned-module policy acceptance, firmware availability, I2C probe success, physical vibration, or absence of runtime regressions.
