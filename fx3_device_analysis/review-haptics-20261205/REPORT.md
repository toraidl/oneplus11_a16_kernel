# QTI haptics 5.15 external-module port — offline report

Status: **built and offline-validated; not booted and no runtime claim**.  No
device, adb/fastboot, partition write, flash/boot, git commit/push, or secret
was used.  `/home/bruce/kernel_build/.kernel-sources/e5-src` was treated as
read-only; no full kernel build was run.  The complete scoped artifact set is
5.6 MiB.

## Result

The stock OnePlus/QTI 4.19 PM8150B haptics driver was ported as an external
module for the prepared 5.15.197 kernel.  The module is ABI-clean against the
exact kernel build tree and matches the stock effective DT compatible.

| artifact | bytes | SHA-256 |
|---|---:|---|
| `qti-haptics.ko` | 629,992 | `23032b2d641ae75839e8564f6744a1fe27a677d31540ccf62dfc0a318532403a` |
| adapted `src/qti-haptics.c` | 51,164 | `d547ca289523fe9946dc789f6c8dd95d38ad03b3262334e58bbb071f48c7b5d9` |
| stock 4.19 reference source | 51,161 | `7d35a24f0b4b0cb558504a84433038e4e7d1fa6dd9945eefebba3f5b57042116` |

The exact module vermagic is:

```text
5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64
```

`modinfo` reports name `qti_haptics`, license `GPL v2`, an empty `depends`
field, and no aliases.  No signer field is present; this is consistent with an
unsigned external module.  The kernel configuration has
`CONFIG_MODULE_SIG_FORCE` unset, so this is not an offline insertion blocker,
but runtime module policy still must be respected.

## Source adaptation

The source was copied from:

```text
/home/bruce/android_kernel_oneplus_sm8250/drivers/input/misc/qti-haptics.c
```

The entire porting diff is in
`evidence/qti-haptics-4.19-to-5.15.patch`.  It contains only four small edits:

1. `const static char * const` -> `static const char * const` for
   `wf_src_str` declaration-order cleanliness.
2. Three fixed-size debugfs formatting calls use `scnprintf()` rather than
   `snprintf()`.

No register sequence, compatible string, probe flow, interrupt flow, force
feedback callback, waveform handling, or device-tree parsing behavior was
changed.  The compatible table remains:

```text
qcom,haptics
qcom,pm660-haptics
qcom,pm8150b-haptics
```

The stock source intentionally has no `MODULE_DEVICE_TABLE(of, ...)`; this was
preserved.  Consequently the module has no OF modalias and must be explicitly
listed in `modules.load`.

No extra `-DCONFIG_*` flags were needed.  The external Kbuild file is only:

```make
obj-m += qti-haptics.o
```

## Exact build

Build script: `build.sh`.  Exact command:

```sh
make -C /home/bruce/kernel_build/.kernel-sources/e5-src \
  M=/home/bruce/kernel_build/fx3_device_analysis/review-haptics-20261205/src \
  ARCH=arm64 LLVM=1 LLVM_IAS=1 CROSS_COMPILE=aarch64-linux-gnu- modules
```

Toolchain: Android clang-r450784e, clang 14.0.7, from
`oneplus11_a16/kernel_platform/prebuilts/clang/host/linux-x86/clang-r450784e`.
This use was toolchain-only; the forbidden `kernel_platform/common` tree was
not used as a build source.  Kernel release input was
`5.15.197-o-g5f6c469e916c-dirty`.

The build completed without warnings in the captured log.  It emitted
`qti-haptics.o`, `qti-haptics.lto.o`, module `modpost` data, and
`qti-haptics.ko`.  The build log is `logs/build.log` with SHA-256 recorded in
`SHA256SUMS`.  Key pre-existing kernel-tree files retained their pre-build
timestamps and no files in `e5-src` were modified during the external-module
build.

## Offline validation

Machine-readable evidence is in `validation/validation.json`; the concise
result is:

- vermagic: exact match.
- undefined ELF symbols: 69.
- modversion records: 70, including `module_layout`.
- records resolved against the 5.15 `Module.symvers`: 70/70.
- unresolved versioned symbols: zero.
- CRC mismatches: zero.
- undefined symbols lacking a version record: zero.
- providers: all vmlinux; no peer-module symbol dependency.
- module aliases: none, as expected from the stock source.

`module_layout` CRC is `0x0222dd63`.

## Device-tree validation

The stable decompiled effective DT evidence contains:

```text
/soc/qcom,spmi@c440000                       compatible = "qcom,spmi-pmic-arb"
/soc/qcom,spmi@c440000/qcom,pm8150b@3/qcom,haptics@c000
                                             compatible = "qcom,haptics"
```

The retained stock live `/proc/device-tree` snapshot confirms the same node
with:

- `compatible = "qcom,haptics"`
- `reg = <0xc000 0x100>`
- interrupt names `hap-sc-irq`, `hap-play-irq`
- actuator `lra`
- `qcom,vmax-mv = 3600`
- `qcom,play-rate-us = 6667`
- `vdd-supply` present
- six `wf_N` waveform children

Thus the module's static OF match table matches the effective DT node.  The
absence of modinfo OF aliases is not a mismatch; it is stock metadata behavior
and means manual/module-list insertion is required.

## Load order and packaging note

See `LOAD-ORDER.md`.  The important facts are:

1. The retained base ramdisk already loads `regmap-spmi.ko`,
   `spmi-pmic-arb.ko`, `qti-regmap-debugfs.ko`, and `qcom-spmi-pmic.ko` at
   lines 2-5.
2. `qti-haptics.ko` is absent from that base and has no ELF dependency row.
3. Deterministic insertion is immediately after `pinctrl-kona.ko` because the
   haptics `vdd_hap_boost` fixed regulator is GPIO/pinctrl backed:

   ```diff
    pinctrl-msm.ko
    pinctrl-kona.ko
   +qti-haptics.ko
    phy-msm-snps-hs.ko
   ```

4. Appending at end is also symbol-dependency safe.
5. Add flattened `modules.dep` row `qti-haptics.ko:`.

## Optional fallback SPMI build

A small reference-only fallback bundle was also built under
`optional-spmi-deps/src/` because the bare kernel `.config` leaves the SPMI
providers as external modules:

| fallback module | SHA-256 |
|---|---|
| `regmap-spmi.ko` | `5a2ec4230b8bd6676dd0764040a8f51070b17385a074b4b3ec2e6a22d6da93c0` |
| `spmi-pmic-arb.ko` | `9b9a692bbcffcd0bf798839225eaaf49ff221deb0a5b960d4980ae7345d1cfc7` |
| `qcom-spmi-pmic.ko` | `541aa299c9bca872ec83c6d78cbfc8cf0bb9cf704f0e80add3684c805332803f` |

All three have exact vermagic and zero unresolved/CRC-mismatched imports when
checked against vmlinux plus their local peer `Module.symvers`.  They are not
the preferred payload for the retained base because that base already ships
same-named SPMI providers and its vendor `qcom-spmi-pmic.ko` has an extra
`qti-regmap-debugfs.ko` dependency/behavior.  Do not replace the base provider
modules as part of a haptics-only change.

No packed boot image was produced.  A boot image would cost roughly 99 MiB of
the 200 MiB artifact budget and would have to guess which rapidly moving base
image (camera/KSU/launcher/WiFi) is intended.  The cheap offline candidate is
therefore the validated module plus exact ramdisk fragments in
`LOAD-ORDER.md`.

## Runtime checklist for a later authorized boot

These checks were **not** run:

1. Confirm `uname -r` is `5.15.197-o-g5f6c469e916c-dirty` and that the base
   SPMI modules loaded in the order above.
2. Confirm `qti_haptics` is loaded and there is no probe error in `dmesg`.
3. Expect an input force-feedback device named `qti-haptics`, visible in
   `/proc/bus/input/devices` and under `/sys/class/input/`.  Do **not** use
   `/sys/class/leds` as the primary success criterion: this driver registers an
   input FF device, not an LED class device.
4. Confirm the expected device path resembles the stock path:
   `.../qcom,spmi:qcom,pm8150b@3:qcom,haptics@c000/input/inputX`.
5. Exercise the Android-facing vibration path requested by the coordinator,
   including `cmd vibrator_manager feedback` and/or `synced` as appropriate to
   the image's command syntax, and record logcat plus kernel logs.
6. Establish physically whether the actuator moves.  Capture a control through
   the input FF device if possible so PM8150B actuation is separated from HAL
   routing.
7. Confirm no crash, no SPMI interrupt storm, and no touch/audio/UI regression
   in the same boot.

## Risks and blockers

1. **Physical actuator ownership is the main open risk.**  Stock boots show both
   this PM8150B QTI input device (`input: qti-haptics ... input4`) and a fully
   probing separate I2C `awinic,aw8697_haptic` device.  Stock/OPLUS userspace
   logs actively use `LinearmotorVibrator` and AW8697 ioctls.  Therefore a
   successful QTI probe proves the PM8150B input FF path only; it does **not**
   prove that Android `vibrator 0` or physical actuation is routed through
   PM8150B rather than AW8697.  If the runtime test binds QTI but still has no
   physical vibration, the next evidence-backed step is to evaluate the AW8697
   driver/HAL path rather than iterating blindly on this module.
2. The module cannot autoload from an OF uevent because stock source emits no
   OF aliases.  It must be present in `modules.load`.
3. If inserted before the PMIC/SPMI or TLMM providers, probe can defer.  The
   recommended post-`pinctrl-kona.ko` placement avoids the deterministic part
   of that risk; deferred probing would still be nonfatal.
4. The fallback SPMI modules are reference-only.  Mixing them with the base
   vendor provider cohort could duplicate or diverge from existing behavior.
5. This was not runtime-tested.  Any first boot should be a single reviewed,
   bounded run with first-run evidence preserved.
