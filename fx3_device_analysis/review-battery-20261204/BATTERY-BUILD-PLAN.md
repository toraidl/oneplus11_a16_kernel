# Find X3 PEDM00 battery gauge bring-up plan (E5 5.15)

Date: 2026-12-04  
Scope: research/buildability only; no implementation, no device access, no commit.

## Executive verdict

**PASS with constraints: build the existing target-tree OPLUS v1 charger as `oplus_chg.ko`; do not port the origin stack wholesale and do not enable QG.** The E5 target tree already carries the OPLUS charger stack, including the SM8250/MSM8250 charger implementation and the BQ27541 gauge. The Find X3 stock DTBO already contains the required `qcom,qpnp-smb5` and `oplus,bq27541-battery` nodes. The real integration work is therefore build-system selection, include-path shim/repair, module packaging, and avoiding a driver race with Qualcomm's parallel `qpnp-smb5-main.ko` implementation.

**QG remains explicitly rejected.** `CONFIG_QPNP_QG` / `qcom,qpnp-qg` is the wrong hardware model for PEDM00. The stock FG node is disabled and stock telemetry is external BQ27541-family gauge traffic through OPLUS code.

## Authoritative context and path correction

The requested origin path `/home/bruce/oplus_kernel_oneplus_sm8250` does not exist on this host. The era-correct Find X3 source actually present and used here is:

- kernel: `/home/bruce/oplus_kernel_sm8250/android_kernel_oppo_sm8250-oppo-sm8250_u_14.0.0_oppo_find_x3`
- modules/devicetree: `/home/bruce/oplus_kernel_sm8250/android_kernel_modules_and_devicetree_oppo_sm8250-oppo-sm8250_u_14.0.0_oppo_find_x3`

Target:

- E5 tree: `/home/bruce/kernel_build/oneplus11_a16`
- E5 .config evidence: `/home/bruce/kernel_build/oneplus11_a16/kernel_platform/out/kona-thinlto/msm-kernel/.config`
- E5D9 work dir: `/home/bruce/kernel_build/fx3_device_analysis/review-e5d9-display-apriv-bracket-20261203/work/`

No `*.dtb`/`*.dts` pair useful for battery was present in the E5D9 `work/` directory; that directory primarily carries ramdisk/cpio and graphics-kernel outputs. DT evidence below therefore uses the already extracted stock boot DTB/DTBO and the target output tree.

## 1. Origin inventory: exact paths

Origin charger root:

`/home/bruce/oplus_kernel_sm8250/android_kernel_modules_and_devicetree_oppo_sm8250-oppo-sm8250_u_14.0.0_oppo_find_x3/vendor/oplus/kernel/charger`

Key origin files/directories:

- `Makefile` — selects v1/v2 by `CONFIG_OPLUS_CHG` / `CONFIG_OPLUS_CHG_V2`.
- `Kconfig` — root OPLUS charger Kconfig; `OPLUS_CHG` and `OPLUS_CHG_V2` are tristate.
- `v1/Makefile` — monolithic `oplus_chg` object list.
- `v1/Kconfig` — v1 feature symbols.
- `oplus_gauge.c`, `oplus_gauge.h` — gauge abstraction/glue.
- `oplus_charger.c`, `oplus_charger.h` — battery power-supply class integration.
- `oplus_chg_core.c`, `oplus_chg_comm.c`, `oplus_chg_voter.c`, `oplus_chg_track.c` — framework core.
- `gauge_ic/oplus_bq27541.c`, `gauge_ic/oplus_bq27541.h` — BQ27541/BQ28Z610-family external gauge implementation; matches DT compatible `oplus,bq27541-battery`.
- `charger_ic/oplus_battery_msm8250.c`, `charger_ic/oplus_battery_msm8250.h` — Find X3/SM8250 SMB5-derived charger platform implementation; matches DT compatible `qcom,qpnp-smb5`.
- `charger_ic/oplus_charge_pump.c`, `charger_ic/oplus_da9313.c`, `charger_ic/oplus_mp2650.c`, `charger_ic/oplus_usbtemp.c` — SM8250 wired/wireless ancillary charger ICs.
- `vooc_ic/oplus_rk826.c`, `vooc_ic/oplus_stm8s.c` — VOOC MCU/front-end drivers; RK826 is enabled in stock DT, STM8S is disabled.
- `v1/charger_ic`, `v1/gauge_ic`, etc. — symlinks into the shared top-level implementation directories.
- `v2/gauge_ic/oplus_hal_bq27541.c` and the rest of `v2/` — newer charger framework, present but **not** the stock Find X3 v1 implementation path.

Origin DT evidence:

- `vendor/qcom/proprietary/devicetree-4.19/20061/kona-mtp.dtsi`
  - `pm8150b_fg` is `status = "disabled"`.
  - `pm8150b_charger` is enabled.
  - `bq27541-battery@55` uses `compatible = "oplus,bq27541-battery"`, `reg = <0x55>`, plus `qcom,modify-soc-smooth`, `qcom,modify-soc-calibration`, `qcom,batt_bq28z610`.
  - `rk826_fastcg@0a` uses `compatible = "oplus,rk826-fastcg"`.
  - `stm8s_fastcg@26` is disabled.
  - `oplus,battery_log` and `oplus,track-charge` nodes exist.

## 2. Target-tree inventory and per-file verdicts

Target charger root already exists:

`/home/bruce/kernel_build/oneplus11_a16/vendor/oplus/kernel/charger`

Important point: the target files are not byte-identical to origin for most framework/gauge files, but the target is the newer in-tree OPLUS implementation already carried by the E5 source. The two most hardware-specific MSM8250 files are byte-identical to origin:

- `charger_ic/oplus_battery_msm8250.c`: origin SHA256 `37bf6ed0f584b7d3a901282e0ca33b6a3e77f4fe6fb590e0720139c9b79b21cf`; target SHA256 identical.
- `charger_ic/oplus_battery_msm8250.h`: origin SHA256 `08b24d85b3b0046d711e0cc45180ac94aa3efda85d9be28c69460c63c2e8500d`; target SHA256 identical.

### Per-file/component verdicts

| Target path | Verdict | Evidence / required shim |
|---|---:|---|
| `vendor/oplus/kernel/charger/Makefile` | **clean** | Already selects `v1/` for `CONFIG_OPLUS_CHG` and `v2/` for `CONFIG_OPLUS_CHG_V2`. |
| `vendor/oplus/kernel/charger/Kconfig` / `Kconfig.ddk` | **needs-shim** | `OPLUS_CHG` exists as tristate, but `OPLUS_SM8250_CHARGER` is referenced by Makefiles/code without a visible Kconfig entry in the target v1 Kconfig. Add/restore a bool entry or otherwise wire platform selection explicitly. |
| `vendor/oplus/kernel/charger/v1/Makefile` | **needs-shim** | Builds monolithic `oplus_chg`. Contains unconditional core objects and conditional platform objects. `CONFIG_OPLUS_SM8250_CHARGER` selection is currently not represented in target Kconfig. |
| `vendor/oplus/kernel/charger/v1/charger_ic -> ../charger_ic` and `v1/gauge_ic -> ../gauge_ic` | **clean** | Symlink layout exists and matches v1 Makefile expectations. |
| `vendor/oplus/kernel/charger/gauge_ic/oplus_bq27541.c/.h` | **needs-shim** | Implements the required i2c driver and `oplus,bq27541-battery` match. Uses ordinary i2c/power_supply/proc/debugfs/IIO-consumer style dependencies. Not a standalone module in v1; it is linked into `oplus_chg`. Compile must be validated in the DDK/Kleaf module environment because current E5 output has no object artifact. |
| `vendor/oplus/kernel/charger/oplus_gauge.c/.h` | **clean-to-needs-shim** | Gauge glue is present and uses stable module/kernel interfaces. Compile validation still required because no existing object artifact was produced. |
| `vendor/oplus/kernel/charger/oplus_charger.c/.h` | **needs-shim** | Exposes battery power-supply properties (`status`, `present`, `capacity`, `voltage_now`, `current_now`, `temp`). Uses 5.15-compatible power-supply class idioms. Compile validation required with the rest of v1. |
| `vendor/oplus/kernel/charger/charger_ic/oplus_battery_msm8250.c/.h` | **needs-shim (main build risk)** | Required SM8250 platform driver, byte-identical to origin. It matches `qcom,qpnp-smb5`. It includes downstream SMB5 internal headers through `../../../../kernel/msm-4.19/drivers/power/supply/qcom/{smb5-reg.h,schgm-flash.h,battery.h,step-chg-jeita.h,storm-watch.h}`. Those headers exist in E5 at `kernel_platform/msm-kernel/drivers/power/supply/qcom/`, but no `msm-4.19` directory exists in the target. Repair include paths or provide a compatibility include directory/symlink in the build overlay. |
| `vendor/oplus/kernel/charger/charger_ic/oplus_charge_pump.c` | **needs-shim** | Required by SM8250 object list. Uses i2c/power_supply/regmap-style downstream interfaces; compile as part of v1. |
| `vendor/oplus/kernel/charger/charger_ic/oplus_da9313.c` | **needs-shim** | Required by SM8250 object list and stock DT contains `oplus,da9313-divider@68`. |
| `vendor/oplus/kernel/charger/charger_ic/oplus_mp2650.c` | **needs-shim** | Required by SM8250 object list and stock DT contains `oplus,mp2650-charger`; registers an i2c driver and OPLUS charger ops. |
| `vendor/oplus/kernel/charger/charger_ic/oplus_usbtemp.c` | **needs-shim** | Required by SM8250 object list; uses IIO/ADC inputs supplied by PMIC ADC channels. |
| `vendor/oplus/kernel/charger/vooc_ic/oplus_rk826.c` | **needs-shim** | Stock DT enables RK826. Needed for complete stock charging behavior, though gauge-only smoke test can proceed before VOOC validation. |
| `vendor/oplus/kernel/charger/vooc_ic/oplus_stm8s.c` | **clean but inactive** | Present; stock DT disables STM8S. Build inclusion is harmless if already in v1, but no runtime probe is expected. |
| `vendor/oplus/kernel/charger/v2/gauge_ic/oplus_hal_bq27541.c` and `v2/` | **not needed / do not use for this milestone** | Target has a newer v2 framework, but the Find X3 stock DT and origin implementation align with v1. Enabling v2 would expand scope and require different IC configuration/DT. Keep `CONFIG_OPLUS_CHG_V2` off. |
| `drivers/power/supply/bq27xxx_battery*.c` upstream driver | **not applicable** | Mainline BQ27xxx driver exists upstream, but stock DT compatible is `oplus,bq27541-battery` and stock behavior depends on OPLUS gauge glue. Do not substitute it for this milestone. |

### Existing E5 config facts

From `kernel_platform/out/kona-thinlto/msm-kernel/.config`:

- `CONFIG_POWER_SUPPLY=y`
- `CONFIG_I2C=y`
- `CONFIG_REGMAP_I2C=y`
- `CONFIG_EXTCON=y`
- `CONFIG_IIO=y`
- `CONFIG_QPNP_SMB5=m`
- `CONFIG_QPNP_QNOVO5=m`
- `# CONFIG_QPNP_QG is not set` — correct; keep it off.
- `CONFIG_OPLUS_CHG=m` — already selected.
- `# CONFIG_OPLUS_CHG_V2 is not set` — correct for this plan.
- `# CONFIG_OPLUS_CHARGER is not set` — root umbrella currently off even though `OPLUS_CHG=m` is present; treat config generation as inconsistent and repair it deliberately.
- No `CONFIG_OPLUS_SM8250_CHARGER` entry is present.
- No built `oplus_chg*.ko`, `oplus_chg*.o`, or `oplus_bq27541*.o` artifact exists under `kernel_platform/out/kona-thinlto`, despite `CONFIG_OPLUS_CHG=m`. This is direct evidence that the current build invocation does not actually compile/package the v1 module.

## 3. Dependency/API drift assessment

No broad power-supply-class or i2c API blocker was found. The target files are already in a 5.15-era tree and use interfaces still present in 5.15:

- `power_supply_register`, `power_supply_get_property`, `power_supply_changed`, notifier use — available through `CONFIG_POWER_SUPPLY=y`.
- i2c SMBus APIs — available through `CONFIG_I2C=y`.
- regmap — `CONFIG_REGMAP_I2C=y`.
- IIO consumers — `CONFIG_IIO=y`; PMIC ADC channel availability still depends on Qualcomm SPMI/ADC modules already used by the E5 build.
- extcon — `CONFIG_EXTCON=y`.

Exact build hazards:

1. **Internal SMB5 header path hazard** in `oplus_battery_msm8250.c/.h`: references `../../../../kernel/msm-4.19/drivers/power/supply/qcom/...`, but E5 has these headers under `kernel_platform/msm-kernel/drivers/power/supply/qcom/` and has no `msm-4.19` directory. This must be fixed either by include-path-compatible shim headers or a small source patch.
2. **Kconfig/platform selection hazard**: `OPLUS_SM8250_CHARGER` is referenced but not exposed in target v1 Kconfig. Without it, the msm8250 object is not part of the module.
3. **Driver-binding race/conflict**: both Qualcomm `drivers/power/supply/qcom/qpnp-smb5*` and OPLUS `oplus_battery_msm8250` match `qcom,qpnp-smb5`. The current E5 build already produces `qpnp-smb5-main.ko`. If both are present, whichever probes first owns the node. For stock-compatible behavior, do not load `qpnp-smb5-main.ko` for this experiment; preferably remove it from the ramdisk/module load set for the battery test image. Keep other dependencies only if `oplus_chg.ko` unresolved-symbol/modprobe evidence requires them.
4. **Module packaging hazard**: `CONFIG_OPLUS_CHG=m` in `.config` is not sufficient. No object/module artifact exists in current output, so the DDK/Kleaf target must explicitly include `oplus_chg` in the module build/dist list.

## 4. Device-tree assessment

### Stock runtime DT used by E5D9 compatibility shim

The active E5D9 strategy documented in `PROGRESS.md` is stock base DTB plus stock DTBO. That is sufficient for this milestone; **no DT delta is required for the first battery bring-up image**.

Extracted stock DTBO evidence:

- `fx3_device_analysis/dtbo-fragments/fragment-77.dts`
  - `bq27541-battery@55`, `status = "okay"`, `compatible = "oplus,bq27541-battery"`, `reg = <0x55>`, `qcom,modify-soc-smooth`, `qcom,modify-soc-calibration`, `qcom,batt_bq28z610`.
  - `rk826_fastcg@0a`, `status = "okay"`, `compatible = "oplus,rk826-fastcg"`.
  - `stm8s_fastcg@26`, `status = "disabled"`.
  - `da9313-divider@68`, `compatible = "oplus,da9313-divider"`.
- `fx3_device_analysis/dtbo-fragments/fragment-02.dts`
  - `qcom,qpnp-smb5` under `qcom,pm8150b@2`, with IIO channel names including `mid_voltage`, `usb_in_current`, `sbux_res`, `vph_voltage`, `chg_temp`, `usb_temp_adc`, `usb_supplementary_temp_adc`.
  - qnovo/pmic/revid nodes present.
- `fx3_device_analysis/dtbo-fragments/fragment-78.dts`
  - `oplus,track-charge` and `oplus,battery_log` nodes.

Thus:

- `oplus,bq27541-battery`: **present/enabled**.
- `qcom,qpnp-smb5`: **present/enabled**.
- `qcom,qpnp-fg`/`pm8150b_fg`: intentionally disabled in stock/source model; do not enable.
- `qcom,qpnp-qg`: absent; do not add.

### Native 5.15 Kona DT output

The target output tree currently builds generic Kona/IoT/Kalama/Crow DT artifacts, but those are not the effective E5D9 runtime DT. Do not use `out/kona-thinlto/dist/kona-iot*.dtb` as acceptance evidence for this battery milestone. If/when the project moves off the stock-DT compatibility shim, port the exact stock DT fragments above into the native 5.15 DT overlay as a second phase.

## 5. Integration plan

### Patch list (files only; implementation left to follow-up task)

Required source/build patches:

1. `vendor/oplus/kernel/charger/v1/Kconfig` and/or `vendor/oplus/kernel/charger/v1/Kconfig.ddk`  
   Add/restore `config OPLUS_SM8250_CHARGER` as a bool, or wire platform selection through the product defconfig mechanism if that is the tree's existing convention.
2. `vendor/oplus/kernel/charger/charger_ic/oplus_battery_msm8250.c` and possibly `oplus_battery_msm8250.h`  
   Repair the five internal SMB5 header include paths, or add a shim include layout that maps them to `kernel_platform/msm-kernel/drivers/power/supply/qcom/`.
3. `vendor/oplus/kernel/charger/bazel/BUILD.bazel`, `vendor/oplus/kernel/charger/v1/modules.bzl`, and/or the product module-list file used by the E5 build  
   Ensure the v1 `oplus_chg` module is actually compiled and copied to dist. The exact product hook must be chosen by the implementation task after inspecting the active E5 build target; the current `.config` alone demonstrably does not produce the module.
4. Ramdisk/module packaging script used for E5D9 image assembly (exact script to be selected by implementation owner)  
   Stage `oplus_chg.ko`, generate/update `modules.load`, and remove/exclude `qpnp-smb5-main.ko` for this test image.

No origin-file copying is required for the core plan. Use the target tree's current OPLUS files; they already contain the MSM8250 implementation and are newer than origin for supporting glue.

### `.config` deltas

Required/intended:

```text
CONFIG_POWER_SUPPLY=y        # already y
CONFIG_I2C=y                 # already y
CONFIG_REGMAP_I2C=y          # already y
CONFIG_IIO=y                 # already y
CONFIG_EXTCON=y              # already y
CONFIG_OPLUS_CHARGER=y       # enable/repair root umbrella if required by Kconfig hierarchy
CONFIG_OPLUS_CHG=m           # already m; preserve
CONFIG_OPLUS_SM8250_CHARGER=y # add missing symbol/selection
# CONFIG_OPLUS_CHG_V2 is not set
# CONFIG_QPNP_QG is not set
```

Packaging/runtime policy, not necessarily a `.config` delta:

```text
Do not load qpnp-smb5-main.ko in the battery-test ramdisk.
```

If the implementation owner chooses to disable it in config instead, use:

```text
# CONFIG_QPNP_SMB5 is not set
```

but only after proving `oplus_chg.ko` has no unresolved dependency on objects packaged inside `qpnp-smb5-main.ko`. The safer first step is exclusion from the test ramdisk while preserving the build output for dependency comparison.

Do not enable:

```text
CONFIG_QPNP_QG
CONFIG_OPLUS_CHG_V2
upstream BATTERY_BQ27XXX as a substitute
```

### DT deltas

**None for the E5D9 stock-DT compatibility-shim milestone.** The stock DTBO already contains all required nodes and the gauge is enabled.

Second phase/native-DT only: port stock DTBO fragments 02, 77, and 78 equivalents into the native Kona overlay. Do not do this in the first battery test.

### Ramdisk staging and module load entries

Stage under the first-stage vendor ramdisk module tree used by the existing E5D9 image, preserving the kernel version directory. Expected shape:

```text
/lib/modules/<kernel-release>/oplus_chg.ko
/lib/modules/<kernel-release>/modules.dep
/lib/modules/<kernel-release>/modules.load
```

Minimum `modules.load` delta:

```text
oplus_chg.ko
```

Ordering rule:

```text
oplus_chg.ko must load before userspace/Android battery service starts.
qpnp-smb5-main.ko must not be present/loaded before oplus_chg.ko.
```

If `modprobe`/`insmod` reports unresolved symbols, resolve by adding the exact provider modules disclosed by `modinfo oplus_chg.ko` / `modules.dep`; do not blindly load all Qualcomm charger modules.

### Acceptance checks

Run on the next test boot with USB charger connected.

#### Kernel/module evidence

```sh
cat /proc/modules | grep oplus_chg
lsmod | grep oplus_chg
```

Expected: `oplus_chg` present.

```sh
dmesg | grep -Ei 'bq27541|oplus.*chg|qpnp-smb5|i2c.*55'
```

Expected positive signs:

- successful registration/probe for `qcom,qpnp-smb5` by the OPLUS msm8250 driver;
- successful registration/probe for `bq27541-battery` at i2c address `0x55`;
- no repeated `gauge_i2c` read/write errors;
- no unresolved-symbol failure for `oplus_chg.ko`.

#### sysfs evidence

```sh
ls /sys/class/power_supply
```

Expected at minimum:

```text
battery
usb
main
```

Names may include Qualcomm-derived additional supplies; the decisive node is `battery`.

Then:

```sh
for f in status present technology capacity voltage_now current_now temp charge_full charge_counter; do
  [ -e /sys/class/power_supply/battery/$f ] && printf '%s=' "$f" && cat /sys/class/power_supply/battery/$f
done
```

Expected value ranges on USB power:

- `status`: `Charging` or `Full` (or `Not charging` only if thermal/policy logic intentionally suppresses charge; investigate if `Unknown` persists).
- `present`: `1`.
- `technology`: `Li-ion`.
- `capacity`: integer `0..100`, not permanently `0` or `50` unless those are the real gauge values.
- `voltage_now`: approximately `3500000..4400000` µV for a seated battery (the v1 driver multiplies mV to µV).
- `current_now`: nonzero while charging/discharging; sign may be implementation-specific, so record rather than assume sign.
- `temp`: approximately `150..450` in decidegC under normal room conditions.
- `charge_counter`: nonzero if exposed.
- `charge_full`: plausible design/full value if exposed; PEDM00 is a dual-cell/parallel capacity reporting configuration, so do not fail on one fixed mAh guess—compare against stock on the same device.

Optional direct i2c evidence:

```sh
ls /sys/bus/i2c/devices/*/name 2>/dev/null
```

Expected: a device whose driver/name resolves to `bq27541-battery` at address `0x55` on the stock charger i2c bus.

#### Android evidence

```sh
dumpsys battery
```

Expected fields:

```text
present: true
level: 1..100 (real gauge value; not stuck at 0)
voltage: roughly 3500..4400 mV
temperature: roughly 150..450 (tenths of °C as Android reports)
technology: Li-ion
status: 2 (Charging) or 5 (Full) on USB power; investigate persistent 1 (Unknown)
```

Also verify no reboot/shutdown regression:

```sh
uptime
dmesg | grep -Ei 'power_supply|battery|watchdog|swt|panic'
```

Expected: no battery-induced panic/reset loop; SWT disposition remains governed by the existing display/boot gate, not by QG/BMS absence.

## 6. Risks / open checks for implementation owner

1. Compile may fail at the msm8250 internal SMB5 include paths; this is the first expected error. Fix exactly there, not by enabling QG.
2. If link/modpost reports unresolved symbols, capture the complete symbol list and map each symbol to its provider module. Do not paper over it by loading both SMB5 drivers.
3. If `oplus_chg.ko` probes but gauge reads fail, first confirm the stock DT fragment and i2c bus are active, then inspect whether the QUP/GENI i2c controller driver is present in the test ramdisk.
4. If battery sysfs appears but Android remains unknown, check OEM userspace expectations around `oplus` battery nodes/configfs; do not conflate framework sysfs success with Android service integration.
5. The v2 charger framework is deliberately out of scope for this milestone.

## Final recommendation

Proceed with a v1 `oplus_chg.ko` build integration task. The first implementation milestone should be: compile module, package it in the E5D9 ramdisk without `qpnp-smb5-main.ko`, boot once, and collect the exact sysfs/dumpsys evidence above. Do not copy the origin tree wholesale, do not enable QG, and do not alter DT for the first test.
