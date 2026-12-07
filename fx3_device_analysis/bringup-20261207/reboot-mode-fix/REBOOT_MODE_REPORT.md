# Find X3 restart-reason bring-up (`adb reboot bootloader` / `recovery`)

Target: OPPO Find X3 (PEDM00 / OP4E5D), SM8250 Kona, 5.15.197-o-g5f6c469e916c-dirty.
Workspace: `/home/bruce/kernel_build/fx3_device_analysis/bringup-20261207/reboot-mode-fix/`

## 1. Symptom

On boot-21/boot-23, `adb reboot bootloader` and `adb reboot recovery` come back to
normal Android. `lsmod` shows `qpnp_power_on`, but no `qcom-reboot-mode`,
`reboot-mode` or `msm-poweroff` module. The reboot therefore never programs the
reason cookie that ABL reads after reset.

## 2. Hardware mechanism (from the 4.19 source and the effective DT)

### 2.1 IMEM restart reason

`final-effective.dts` (`boot19/work/pack/final-effective.dts:32192`):

```
qcom,msm-imem@146bf000 {
        ranges = <0x00 0x146bf000 0x1000>;
        restart_reason@65c {
                compatible = "qcom,msm-imem-restart_reason";
                reg = <0x65c 0x04>;
        };
};
```

so the 32-bit cookie is at **0x146bf000 + 0x65c = 0x146bf65c**. The 4.19
`msm-poweroff.c` maps this node and does `__raw_writel(magic, restart_reason)`
followed by `flush_cache_all()` before dropping PS_HOLD. ABL reads it on the
next boot (it is preserved across a warm reset).

### 2.2 PMIC PON spare

`final-effective.dts` (`:34615`) gives the PM8150 PON node:

```
qcom,power-on@800 {
        compatible = "qcom,qpnp-power-on";
        reg = <0x800 0x100>;
        qcom,store-hard-reset-reason;
        qcom,system-reset;
        ...
};
```

4.19 `qpnp-power-on.c`:

* `QPNP_PON_SOFT_RB_SPARE(pon) = base + 0x8F` -> SPMI address **0x88f** on PM8150.
* `qpnp_pon_set_restart_reason()` writes it only when
  `store_hard_reset_reason` is set (it is, via `qcom,store-hard-reset-reason`):
  * GEN2 PON: mask `GENMASK(7,1)`, value `reason << 1`
  * GEN1 PON: mask `GENMASK(7,2)`, value `reason << 2`
* PM8150 PON is GEN2 (peripheral subtype 0x04), so the shift is 1.

### 2.3 Warm vs hard reset

`msm_restart_prepare()` in 4.19:

```c
if (qpnp_pon_check_hard_reset_stored()) {
        if (get_dload_mode() || cmd == "edl")
                need_warm_reset = true;
} else {
        need_warm_reset = (get_dload_mode() || cmd non-empty);
}
...
if (force_warm_reboot || need_warm_reset)
        qpnp_pon_system_pwr_off(PON_POWER_OFF_WARM_RESET);   /* 0x01 */
else
        qpnp_pon_system_pwr_off(PON_POWER_OFF_HARD_RESET);   /* 0x07 */
```

Because Find X3 sets `qcom,store-hard-reset-reason`, a `reboot bootloader`
takes the **hard reset** path (PS_HOLD_RST_CTL = 0x07), then writes the PON
spare and IMEM and deasserts PS_HOLD. The PON spare is retained by the PMIC
across that reset; IMEM is written as well. Writing **both** cookies is
therefore correct for either reset type, and no reset-type change is needed.

### 2.4 Exact 4.19 magic/reason table

From `drivers/power/reset/msm-poweroff.c` and the PON enum in
`include/linux/input/qpnp-power-on.h`:

| reboot command | IMEM @ 0x146bf65c | PON spare reason (GEN2 value) |
|---|---|---|
| `bootloader` | `0x77665500` | `0x02` (`0x04`) |
| `recovery` | `0x77665502` | `0x01` (`0x02`) |
| `rtc` | `0x77665503` | `0x03` (`0x06`) |
| `dm-verity device corrupted` | `0x77665508` | `0x04` (`0x08`) |
| `dm-verity enforcing` | `0x77665509` | `0x05` (`0x0a`) |
| `keys clear` | `0x7766550a` | `0x06` (`0x0c`) |
| `oem-XX` | `0x6f656d00 \| XX` | untouched |
| `edl` | emergency-download cookie, not restart_reason | untouched |
| anything else non-empty | `0x77665501` (normal) | `0x3e` (`0x7c`) |
| empty / NULL | untouched | `0x3e` |

Notes:

* There is no separate `fastboot` value in this tree; `bootloader` is
  `0x77665500`. `normal` is `0x77665501`.
* `0x4d444544` does not occur anywhere in the 4.19 Find X3 kernel. EDL in
  this tree uses `EMERGENCY_DLOAD_MAGIC1/2/3 = 0x322a4f99 / 0xc67e4350 /
  0x77777777` at the `qcom,msm-imem-emergency_download_mode` node plus an SCM
  download-mode call -- and the Find X3 effective DT does not even carry that
  node. EDL is therefore out of scope and the module deliberately leaves
  `reboot edl` untouched.
* The same table exists in the 5.15 `msm-kernel` `msm-poweroff.c`, but that
  driver is not built (`CONFIG_POWER_RESET_MSM is not set`) and is not loaded.

## 3. Why the 5.15 port loses the reason

* `e5d9-v8` `.config`: `CONFIG_POWER_RESET_MSM is not set`, `ARM_PSCI_FW=y`;
  restart goes through the PSCI path, which writes no reason cookie.
* `qpnp_power_on` is loaded from `/data/local/tmp/fx3mods/20-qpnp-power-on.ko`.
  That file is **not present in this workspace**, so its exports cannot be
  inspected or linked against (its modversion CRCs are not in
  `all-exports.symvers`/`ramdisk-exports.symvers`). The module here therefore
  imports **no** `qpnp_pon_*` symbol and cannot conflict with it at link time.
  It reaches the same PMIC register through the parent SPMI regmap, and only
  on restart events; `20-qpnp-power-on.ko` writes `SOFT_RB_SPARE` only when
  `qpnp_pon_set_restart_reason()` is called (nothing calls it in this port).

## 4. Implementation

`src/fx3_reboot_mode.c`:

* Maps `qcom,msm-imem-restart_reason` with `of_iomap()`.
* Finds the `qcom,qpnp-power-on` node carrying `qcom,system-reset`, reads its
  `reg` base (0x800) and gets the parent SPMI regmap with `dev_get_regmap()`.
* Registers a reboot notifier at priority 255. Only `SYS_RESTART` is handled;
  poweroff/halt are untouched. It writes the IMEM magic and (for commands
  that have one) the PON spare reason, reading the PON subtype at 0x805 to
  pick the GEN1/GEN2 shift.
* Test hooks: `arm` (write `bootloader|recovery|normal` without rebooting) and
  `status` (read back IMEM and PON spare), under
  `/sys/module/fx3_reboot_mode/parameters/`.

## 5. Build and offline verification

Toolchain: Clang r450784e, `ARCH=arm64 LLVM=1 LLVM_IAS=1`, against
`/home/bruce/kernel_build/.kernel-sources/e5d9-v8-kernel-out`
(`CONFIG_CFI_CLANG=y`, `CONFIG_LTO_CLANG_THIN=y`, `CONFIG_MODVERSIONS=y`),
stripped with `llvm-strip --strip-debug`.

`./build.sh` then `./verify.py`:

```
vermagic       5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64
__cfi_check    present
undefined syms 19, all resolved against Module.symvers + ramdisk-exports + all-exports
version imports 20, CRC mismatches 0
debug sections none
module         20968 bytes
sha256         a5866b433cde5dd23be6dd2d7c78b1c50e0c4803582ae1ad94e187885133d6a6
```

Full JSON is in `work/verify.json`; build log in `work/build.log`.

## 6. Live test steps (not run here; no adb in this task)

```sh
adb push out/fx3_reboot_mode.ko /data/local/tmp/
adb shell su -c 'insmod /data/local/tmp/fx3_reboot_mode.ko'
adb shell su -c 'dmesg | grep fx3_reboot_mode'
# expect: PON base 0x800 shift 1
#         ready (imem yes, pon yes)

# Read current cookies
adb shell su -c 'cat /sys/module/fx3_reboot_mode/parameters/status'

# Arm bootloader WITHOUT rebooting and confirm both cookies
adb shell su -c 'echo bootloader > /sys/module/fx3_reboot_mode/parameters/arm'
adb shell su -c 'cat /sys/module/fx3_reboot_mode/parameters/status'
# expect: imem=0x77665500 pon_spare=0x04

# Restore normal before any other reboot
adb shell su -c 'echo normal > /sys/module/fx3_reboot_mode/parameters/arm'

# Real tests
adb reboot bootloader      # expect fastboot screen
adb reboot recovery       # expect recovery
adb reboot                # normal boot still works
adb shell su -c 'reboot -p'  # poweroff still works
```

After a successful boot to fastboot/recovery, ABL consumes the cookie; a
following normal boot should show `imem=0x...` cleared and `pon_spare=0x00`.

## 7. Risks / limits

* The module cannot be hardware-tested from this offline task. If both
  cookies are ignored by ABL on this unit, the next step is to program the
  PON PS_HOLD reset type to warm reset through the same regmap (replicating
  `qpnp_pon_reset_config(PON_POWER_OFF_WARM_RESET)`), which is intentionally
  not done here to avoid changing normal reboot/poweroff behaviour.
* Arming a reason and then powering off (not rebooting) leaves the IMEM value
  in always-on RAM; it is not battery-backed, and any normal reboot overwrites
  it with the normal cookie.
