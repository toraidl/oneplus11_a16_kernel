# Volume-Key and Microphone Source/DT Audit (PEDM00 / SM8250 / 5.15.197)

Date: 2026-12-07
Scope: offline source, DT, config and packaged-artifact audit. No `adb`, no device access, no source/DT modification.
Author: research sub-agent (PMIC/SPMI + Qualcomm audio bring-up review).

## Inputs

| Input | Path |
|---|---|
| Running effective DT | `/home/bruce/kernel_build/fx3_device_analysis/review-integrated-20261206/impl-wifi18/work/final-effective.dts` |
| Running kernel source | `/home/bruce/kernel_build/.kernel-sources/e5-src` |
| Running kernel config (claimed) | `/home/bruce/kernel_build/fx3_device_analysis/review-ksu-20261205/build-v3.2.2/out-ksu/.config` |
| Boot-18 image | `/home/bruce/kernel_build/fx3_device_analysis/review-integrated-20261206/impl-wifi18/boot-integrated-18-wifinative.img` |
| Boot-18 Image config (extracted from the Image itself) | `/tmp/opencode/b18/running.config` (`scripts/extract-ikconfig`) |
| 5.15 QCOM reference | `/home/bruce/kernel_build/oneplus11_a16/kernel_platform/msm-kernel` |
| 4.19 SM8250 reference | `/home/bruce/kernel_build/android_kernel_oneplus_sm8250` |
| OPLUS kona DT reference | `/home/bruce/kernel_build/lineage_sm8250_sparse/arch/arm64/boot/dts/vendor/oplus/{kebab,lemonades,instantnoodle,instantnoodlep}` |
| Audio module sources / build | `/tmp/opencode/gated-src/` (module stage used by the audio DLKMs) |
| Closest 5.15 boot log with audio | `/home/bruce/kernel_build/fx3_device_analysis/review-integrated-20261206/impl-cnss2fix2/run-20261206/boot21-5.15.kmsg` |
| Boot-17 audio tail log | `/home/bruce/kernel_build/fx3_device_analysis/review-integrated-20261206/impl-wifi17/run-20261206/kmsg17.txt` |
| Older 5.15 boot where the patched PMIC-GPIO module loaded (kernel `g8b939bbf`) | `/home/bruce/kernel_build/fx3_device_analysis/e4f-r33-dwc3nopm-20261201/run-20261201T071012Z/tail-parse/reserve5-log.txt` |
| 4.19 OPPO audio reference | `/home/bruce/kernel_build/android_kernel_oneplus_sm8250/techpack/audio/` |

The provided `out-ksu/.config` is **not** the boot-18 Image config. The boot-18 Image embeds
`5.15.197-o-g5f6c469e916c-dirty #18` and its extracted config is the authoritative one. Both happen to
agree on the SPMI/PMIC-GPIO symbols, so the conclusions below are unchanged; use the extracted config for
future work.

---

# Audit 1 — Physical volume keys (PM8150 GPIO6/GPIO7, `qpnp-power-on` `pon_2`)

## 1.1 Verdict

**Not a DT mapping bug and not a keymap bug. The PM8150 GPIO controller never binds, so the built-in
`gpio-keys` driver never registers `input0`.** Three independent blockers exist in boot-18:

1. The Image is built with the whole SPMI/PMIC-GPIO stack disabled:
   `CONFIG_SPMI_MSM_PMIC_ARB=n`, `CONFIG_PINCTRL_QCOM_SPMI_PMIC=n`, `CONFIG_REGMAP_SPMI=n`,
   `CONFIG_MFD_SPMI_PMIC=n`.
2. The in-Image modules that could supply it (`spmi-pmic-arb.ko`, `regmap-spmi.ko`,
   `qcom-spmi-pmic.ko`, `pinctrl-spmi-gpio.ko`) were built for release
   `5.15.197-g8b939bbf6d30-dirty`, while the kernel is `5.15.197-o-g5f6c469e916c-dirty`.
   `CONFIG_MODULE_FORCE_LOAD=n`, so the kernel rejects them with a vermagic error.
3. Even if a matching module is force-supplied, the effective DT uses the downstream generic
   compatible `"qcom,spmi-gpio"`, which the 5.15 mainline `pinctrl-spmi-gpio` match table does not
   contain. The match table only has per-PMIC compatibles such as `"qcom,pm8150-gpio"`.

Fix class: **loadable module is sufficient for a bring-up fix; the durable fix is Image-level plus a
DT compatible change (or the generic-match driver patch). DT-only is not sufficient.**

## 1.2 Effective DT is internally correct

`/soc/gpio_keys` (`final-effective.dts:7696-7727`):

```
7696  gpio_keys {
7697      compatible = "gpio-keys";
7698      label = "gpio-keys";
7699      pinctrl-0 = <0x78b 0x78c>;      /* key_vol_up_default, key_vol_down_default */
7700      pinctrl-names = "default";
7702      vol_down {
7705          gpios = <0x70d 0x07 0x01>;  /* &pm8150_gpios 7 GPIO_ACTIVE_LOW */
7708          linux,code = <0x72>;        /* KEY_VOLUMEDOWN */
7715          gpios = <0x70d 0x06 0x01>;  /* &pm8150_gpios 6 GPIO_ACTIVE_LOW */
7718          linux,code = <0x73>;        /* KEY_VOLUMEUP */
```

`0x70d` is the PM8150 pinctrl controller (`final-effective.dts:34413`), not PM8150B/L:

```
34407  pinctrl@c000 {
34408      #gpio-cells = <0x02>;
34409      compatible = "qcom,spmi-gpio";
34410      gpio-controller;
34411      interrupt-names = "pm8150_gpio1", "pm8150_gpio3",
                            "pm8150_gpio6", "pm8150_gpio7",
                            "pm8150_gpio9", "pm8150_gpio10";
34412      interrupts = <0 0xc0 0 0  0 0xc2 0 0  0 0xc5 0 0
                        0 0xc6 0 0  0 0xc8 0 0  0 0xc9 0 0>;
34413      phandle = <0x70d>;
34414      qcom,gpios-disallowed = <2 4 5 8>;
34415      reg = <0xc000 0xa00>;          /* 10 GPIOs */
```

Pin states (`final-effective.dts:34509-34533`):

```
34511  key_vol_down_default { bias-pull-up; function = "normal"; input-enable;
34516                         pins = "gpio7"; power-source = <1>; }
34523  key_vol_up_default   { bias-pull-up; function = "normal"; input-enable;
34528                         pins = "gpio6"; power-source = <1>; }
```

This exactly matches the OPLUS 4.19 kona reference:

- `lineage_sm8250_sparse/arch/arm64/boot/dts/vendor/oplus/kebab/kona-mtp.dtsi:103`
  `gpios = <&pm8150_gpios 6 GPIO_ACTIVE_LOW>` (vol up)
- `.../kebab/kona-mtp.dtsi:113` `gpios = <&pm8150_gpios 7 GPIO_ACTIVE_LOW>` (vol down)
- `.../kebab/kona-pmic-overlay.dtsi:69-87` `pins = "gpio6"` / `"gpio7"`,
  `bias-pull-up`, `power-source = <1>`

The task brief says "GPIO5/6"; the hardware and all OPLUS reference DTs use **GPIO6 (up) and GPIO7
(down)**. GPIO5 is in `qcom,gpios-disallowed`, so it cannot be a key. The DT mapping is not the bug.

`qcom,pon_2` (RESIN) is additionally mapped to `KEY_VOLUMEDOWN`
(`final-effective.dts:34638-34641`), and `pon_1` to `KEY_POWER` (`:34631-34633`). This is the stock
OPLUS convention and is not required for the GPIO keys to work.

## 1.3 SPMI/IPC properties are valid

`final-effective.dts:34311-34324`:

```
34311 qcom,spmi@c440000 {
34313     #interrupt-cells = <0x04>;
34316     compatible = "qcom,spmi-pmic-arb";
34319     interrupts-extended = <&pdc 1 IRQ_TYPE_LEVEL_HIGH>;
34322     qcom,ee = <0x00>;
34323     reg = <0xc440000 0x1100 ...>;
```

- SID 0 / PM8150 `reg = <0 0>` (`final-effective.dts:34360-34364`) — correct.
- `qcom,ee = 0` — correct for APSS.
- 4-cell interrupt specifier — matches the 5.15 `qpnpint_irq_domain_translate`
  (`drivers/spmi/spmi-pmic-arb.c:705-726`, requires `param_count == 4`, `intspec[0] <= 0xF`,
  `intspec[1] <= 0xFF`, `intspec[2] <= 0x7`).
- PPID mapping: `0xc0 + (gpio - 1)`, so GPIO6 -> `0xc5`, GPIO7 -> `0xc6`. The DT lists both.
- SPMI controller version: the 5.15 boot log prints `PMIC arbiter version v5 (0x50010000)`
  (`e4f-r33.../reserve5-log.txt:730`); e5-src has v5 `irq_status`/`irq_clear` ops
  (`drivers/spmi/spmi-pmic-arb.c:1144-1145`), so v5 is supported.
- `interrupt-parent` is intentionally absent on the pinctrl node; `of_irq_find_parent()`
  walks up to the SPMI node because it has `#interrupt-cells = <4>`
  (`drivers/of/irq.c`, `of_irq_find_parent`). The pinctrl node also lacks
  `interrupt-controller`/`#interrupt-cells`; the 5.15 girq-based driver creates the child
  domain from `girq->fwnode` and does not require those properties.
- `pmic_gpio_populate_parent_fwspec()` generates `<usid, ppid, 0, type>` and the parent domain
  checks `apid_data[apid].irq_ee == ee` (`spmi-pmic-arb.c:660-676`). No EE/APID anomaly is visible for
  PM8150; the PON IRQs on the same SID work in the 5.15 logs (`input: qpnp_pon` at
  `boot21-5.15.kmsg:4498`).
- The only SPMI errors in the logs are for **SID 0xA / PM8009**:
  `pmic_arb_wait_for_done: 0xa 0x805 ... transaction failed (0x3)` and
  `Register read failed ... rc=-5` (`boot21-5.15.kmsg:4492-4494`). PM8009 is a camera companion
  PMIC on some kona boards; this is unrelated to PM8150 GPIO6/7.

## 1.4 The kernel has no PM8150 GPIO driver

Extracted boot-18 Image config (`/tmp/opencode/b18/running.config`):

```
793   # CONFIG_MODULE_FORCE_LOAD is not set
1770  # CONFIG_REGMAP_SPMI is not set
2550  CONFIG_KEYBOARD_GPIO=y
2970  CONFIG_SPMI=y
2972  # CONFIG_SPMI_MSM_PMIC_ARB is not set
3016  # CONFIG_PINCTRL_QCOM_SPMI_PMIC is not set
3330  # CONFIG_MFD_SPMI_PMIC is not set
```

`CONFIG_PINCTRL_QCOM_SPMI_PMIC` is the tristate that builds `pinctrl-spmi-gpio.c` and
`pinctrl-spmi-mpp.c` (`drivers/pinctrl/qcom/Makefile:24-25`); it also `select REGMAP_SPMI`
(`drivers/pinctrl/qcom/Kconfig:185-195`). `CONFIG_SPMI_MSM_PMIC_ARB` builds
`spmi-pmic-arb.c` (`drivers/spmi/Makefile:8`). With all three off, the DT `spmi@c440000` node has no
driver, no SPMI bus is created, no PM8150 child device exists, and `pinctrl@c000` cannot probe.

The boot-18 kernel `System.map`
(`review-wifi-20261205/wifi-8b/work/kernel-src/System.map`) contains **zero** symbols matching
`spmi_pmic_arb`, `pmic_gpio_probe`, or `qpnp_pon`, confirming the drivers are not built in.

## 1.5 The in-Image modules are ABI-incompatible

Extracted from `boot-integrated-18-wifinative.img` (`/tmp/opencode/b18/rd/lib/modules/5.15/`):

| Module | SHA-256 | vermagic |
|---|---|---|
| `spmi-pmic-arb.ko` | `2e4b46ec939f51e20294e18cc2dd9523c1d4d717ae262a56209aae495a9d1cd4` | `5.15.197-g8b939bbf6d30-dirty` |
| `regmap-spmi.ko` | `b8a599e8300401cc95f6d518f8d0442cb76365b2f67f17ce6d34cb438a813952` | `5.15.197-g8b939bbf6d30-dirty` |
| `qcom-spmi-pmic.ko` | `f6db15f8ac87b722bd90e17b503f1dbcaf4855fc5a52864f2083870c705d3cb7` | `5.15.197-g8b939bbf6d30-dirty` |
| `pinctrl-spmi-gpio.ko` | `01b02e984334308cfc3725c6f1b6fc98340b9b46bdda1367c1378d42abcd291f` | `5.15.197-g8b939bbf6d30-dirty` |

The running kernel is `5.15.197-o-g5f6c469e916c-dirty #18` (string in the extracted `Image`).
`kernel/module.c:3374-3390` compares the vermagic and returns `-ENOEXEC` on mismatch;
`try_to_force_load()` is compiled out when `CONFIG_MODULE_FORCE_LOAD=n`
(`kernel/module.c:1266-1275`). Android first-stage `init` loads `/lib/modules/5.15/modules.load`
with flags 0, so these four modules **cannot load**.

Scale of the packaging problem: **76 of the 130 `.ko` files in the boot-18 ramdisk** carry the stale
`g8b939bbf` vermagic; only 54 match `o-g5f6c469e`. The stale set includes the entire PMIC/SPMI block,
clocks, interconnect, UFS PHY, etc.; the matching set is mostly the audio DLKMs and a few late modules.
This is an integration regression, not a code bug.

## 1.6 The 5.15 driver does not match `"qcom,spmi-gpio"`

`drivers/pinctrl/qcom/pinctrl-spmi-gpio.c` (e5-src):

```
104   #define PMIC_GPIO_PHYSICAL_OFFSET 1
934   fwspec->param[0] < 1 || > chip.ngpio -> -EINVAL
949   pmic_gpio_child_to_parent_hwirq(): parent = child + pid_base
1017  state->pid_base = reg >> 8;              /* 0xc0 for PM8150 */
1060  state->chip.ngpio = npins;               /* 10 */
1069  parent_node = of_irq_find_parent(dev->of_node);   /* -> spmi node */
1088  girq->default_type = IRQ_TYPE_NONE;
1097  gpiochip_add_data(&state->chip, state);
```

Match table (`pinctrl-spmi-gpio.c:1137-1163`) contains:

```
{ .compatible = "qcom,pm8008-gpio",  .data = (void *) 2  },
{ .compatible = "qcom,pm8150-gpio",  .data = (void *) 10 },
{ .compatible = "qcom,pm8150b-gpio", .data = (void *) 12 },
{ .compatible = "qcom,pm8150l-gpio", .data = (void *) 12 },
```

It does **not** contain `"qcom,spmi-gpio"`, and it does not contain `"qcom,pm8009-gpio"`.
The same is true in `oneplus11_a16/.../pinctrl-spmi-gpio.c:1148-1154` and in the 4.19 downstream
driver (which additionally supports `qcom,gpios-disallowed`).

Consequence: a *vanilla* 5.15 `pinctrl-spmi-gpio.ko` loaded from
`/data/local/tmp/fx3mods` (the module list in `boot21-5.15.kmsg:4165` shows
`pinctrl_spmi_gpio(OE)`) will **load but not bind** to the effective DT node. This is consistent with
the absence of any `PMIC_GPIO_GENERIC`/`qcom-spmi-gpio` probe line in the 5.15 logs. The only driver
in the tree that matches the generic compatible is the OPPO/generic patch in
`exp-boot1/candidates/.../pinctrl-spmi-gpio-build/build-source/` (adds `qcom,spmi-gpio` and derives
`ngpios` from `reg_size`), and the boot-18 image ships that patch only as the ABI-stale
`g8b939bbf` module.

## 1.7 Why the keys produce zero events

1. `gpio-keys` is built in (`CONFIG_KEYBOARD_GPIO=y`, config:2550), but `gpio_keys_probe()`
   (`drivers/input/keyboard/gpio_keys.c:800`) calls `devm_gpiod_get_array()`; with no PM8150
   gpiochip it returns `-EPROBE_DEFER` and the device stays on the deferred list forever.
2. The 5.15 boot logs show the input device numbering:
   - `input1 = touchpanel` (`boot21-5.15.kmsg:3898`)
   - `input2 = touchpanel_kpd` (`:3900`)
   - `input3 = qpnp_pon` (`:4498`)
   There is **no `input0`** and no `input: gpio-keys` line. On a boot where gpio-keys works,
   it is input0 (see `e4f-r33.../reserve5-log.txt:764`,
   `input: gpio-keys as /devices/platform/soc/soc:gpio_keys/input/input0`, taken on an older
   `g8b939bbf` kernel that could load the patched module).
3. `live-recon-20261207.txt` shows a `gpio-keys` input0 and `spmi-gpio 5/6` IRQs. That capture cannot
   come from the boot-18 Image as built (no in-image driver), and its IRQ counts for both volume keys
   are 0. It is consistent with a stock/earlier boot or with an out-of-tree patched module being
   loaded from `/data`. It must not be used as proof that boot-18 exposes the PM8150 gpiochip.
4. `gpio_keys` requests both edges (`gpio_keys.c:602`,
   `IRQF_TRIGGER_RISING | IRQF_TRIGGER_FALLING`) and does not share the IRQ because
   `linux,can-disable` is set (`gpio_keys.c:667-670`). That part is correct and would work once the
   gpiochip exists.

## 1.8 Fix options (ranked)

**A. Module-level bring-up fix (no Image rebuild; recommended for the next boot):**

- Build `spmi-pmic-arb.ko`, `regmap-spmi.ko`, and `pinctrl-spmi-gpio.ko` against the **exact**
  `5.15.197-o-g5f6c469e916c-dirty` tree/config.
- Use either the generic-match patched `pinctrl-spmi-gpio.c` (supports `qcom,spmi-gpio`) or change
  the PM8150 node compatible to `"qcom,pm8150-gpio"` (and PM8150B/L to their per-PMIC compatibles)
  in the DT/DTBO.
- Load them from `/data/local/tmp/fx3mods` (the `fx3-persist.sh` loader) or replace the stale
  ramdisk copies. `gpio-keys` is built in and will bind on the next deferred-probe retry; no
  userspace action is needed.
- This is a `.ko` fix plus a DT-compatible edit; it does not require a new `Image`.

**B. Durable Image-level fix (recommended for the integrated image):**

Enable in the kernel config:

```
CONFIG_SPMI=y
CONFIG_REGMAP_SPMI=y                 # selected by PINCTRL_QCOM_SPMI_PMIC
CONFIG_SPMI_MSM_PMIC_ARB=y
CONFIG_PINCTRL_QCOM_SPMI_PMIC=y
CONFIG_KEYBOARD_GPIO=y               # already set
```

and either (a) change the five `compatible = "qcom,spmi-gpio"` nodes to the per-PMIC strings
(`pm8008-gpio`, `pm8150-gpio`, `pm8150b-gpio`, `pm8150l-gpio`; PM8009 has no mainline compatible),
or (b) fold the generic-match patch into the in-tree driver. Without one of these, enabling the
Kconfig symbols alone still leaves the node unbound.

Do **not** enable `CONFIG_REGULATOR_QCOM_SPMI`, `CONFIG_QCOM_SPMI_ADC5`, or
`CONFIG_QCOM_SPMI_TEMP_ALARM` just for the keys; they are not needed by the pinctrl driver and would
add unrelated PMIC regulator/ADC ownership. `CONFIG_MFD_SPMI_PMIC` (revid) is optional.

`qpnp-power-on` is not in the e5-src tree under the `qcom,qpnp-power-on` compatible
(the tree only has `CONFIG_INPUT_PM8941_PWRKEY` / `qcom,pm8941-pwrkey`). The port loads
`20-qpnp-power-on.ko` from `/data/local/tmp/fx3mods`; that is why `qpnp_pon` exists in the logs.
It is not required for the GPIO volume keys, but it is required for `pon_2`/RESIN and the power key.

## 1.9 Verification (next reviewed boot; do not run from this audit)

```sh
# 1. SPMI bus and PMIC devices
ls -l /sys/bus/spmi/devices
cat /proc/device-tree/soc/qcom,spmi@c440000/qcom,pm8150@0/pinctrl@c000/compatible

# 2. gpiochip and gpio-keys
gpioinfo | grep -A4 -i pm8150
ls -l /sys/bus/platform/devices/soc:gpio_keys/input/
dmesg | grep -E "version magic|spmi|spmi-gpio|gpio-keys|input:"

# 3. Key events (press both keys)
getevent -lt /dev/input/event0
```

Pass criteria: `spmi-gpio` IRQs exist, `/dev/input/event0` is `gpio-keys`, and `getevent` reports
`KEY_VOLUMEUP`/`KEY_VOLUMEDOWN` with both press and release.

## 1.10 What is not the cause (rule-outs)

- Not a wrong GPIO: GPIO6/7 is correct for PEDM00 and the OPLUS reference; GPIO5 is disallowed.
- Not a wrong key code: `linux,code` 0x72/0x73 and `linux,input-type = <1>` are correct.
- Not a wrong polarity: both keys are `GPIO_ACTIVE_LOW` with pull-up, matching the stock DT.
- Not a missing `pinctrl-0`: the node references `key_vol_up_default`/`key_vol_down_default`
  and those states are present.
- Not an SPMI address/EE/PPID error: SID 0, `qcom,ee = 0`, PPID 0xc5/0xc6, 4-cell specifier
  are all correct for `spmi-pmic-arb` v5.
- Not a keymap/userspace issue: `CONFIG_KEYBOARD_GPIO=y`, `CONFIG_INPUT_EVDEV=y`; the device
  never reaches the input layer.

---

# Audit 2 — Microphone / `soc_component_read_no_lock ... -5` / TX Macro / Bolero

## 2.1 Verdict

The reported `-5` is **not** a TX-macro transport failure. It is produced in two benign places:

1. **`msm-pcm-routing`**: the virtual routing component has neither a regmap nor `.read`/`.write`
   callbacks, so any standard control read/write returns `-EIO` by design.
2. **`bolero-codec`**: the bolero regmap's `.readable_reg` rejects write-only codec registers; the
   regmap core returns `-EIO` before any AHB/SWR access.

Both are visible in the 5.15 boot log. No `wcd938x-codec` `-5` was found in the captured logs.
The **actual** confirmed audio-integration regression is different and more serious: **boot-18 does
not contain the `impl-audio16` CFI fix**. Its `machine_dlkm.ko` still uses `symbol_request()`, its
`audio_extend_dlkm.ko` exports a non-GPL symbol, and the kernel logs 12
`failing symbol_get of non-GPLONLY symbol extend_codec_i2s_be_dailinks` messages. The TFA dailink
extension therefore never runs, which explains the non-functional speaker/volume path. The mic path
is not fixed by audio16 (it only touched the TFA dailink), so the mic failure must be treated
separately; the strongest remaining kernel-side candidates are the TX SWR FIFO overflow and the
missing `OPLUS_BUG_STABILITY` build flags, plus a HAL/control-set mismatch.

Fix class: **`.ko`-level** (restore the audio16 modules; rebuild `swr_ctrl_dlkm`/`tx_macro_dlkm` with
the OPPO flags). No DT change is indicated; no `Image` change is needed for the audio modules.

## 2.2 Where `-5` comes from, exactly

`sound/soc/soc-component.c`:

```
682  static unsigned int soc_component_read_no_lock(component, reg)
687      if (component->regmap)
688          ret = regmap_read(component->regmap, reg, &val);
689      else if (component->driver->read)
690          ret = component->driver->read(component, reg);
691      else
696          ret = -EIO;
697      if (ret < 0)
698          return soc_component_ret(component, ret);
```

`_soc_component_ret()` prints the familiar line at `soc-component.c:26-35`:

```
ASoC: error at %s on %s: %d
```

For a component with a regmap, `regmap_read()` itself returns `-EIO` when
`regmap_readable(map, reg)` is false. The bolero config sets:

```
bolero-cdc-regmap.c:860  const struct regmap_config bolero_regmap_config = {
bolero-cdc-regmap.c:868      .writeable_reg = bolero_is_writeable_register,
bolero-cdc-regmap.c:870      .readable_reg  = bolero_is_readable_register,
```

and `bolero_is_readable_register()` (`bolero-cdc-regmap.c:741-764`) returns false for registers not
marked `RD_REG` in the per-macro access table, or for an unsupported macro. Write-only codec
registers therefore produce `-EIO` on a userspace control read; the bus callback is never invoked,
so there is no `Codec read failed` message from `regmap_bus_read()`. This is exactly what the log shows.

`msm-pcm-routing` has no regmap and no `.read`/`.write`:

```
asoc/msm-pcm-routing-v2.c:31502  static struct snd_soc_component_driver msm_soc_routing_component = {
31503      .name = DRV_NAME,
31504      .hw_params = ...
31505      .close = ...
31506      .prepare = ...
31507      .probe = ...
31508      .pcm_construct = ...
31509      .pcm_destruct = ...
31510  };
```

so the same `-EIO` is expected for any register-style control on it.

There is no path by which `tx_macro` itself returns `-5`: `tx-macro` is a macro registered with the
**bolero** component (`bolero-cdc.c:653-765`), and its `snd_soc_component_read(component, ...)`
calls (`tx-macro.c:469`, `:885`, `:997`) use the bolero regmap initialized at
`bolero-cdc.c:1204` (`snd_soc_component_init_regmap(component, priv->regmap)`) and created at
`bolero-cdc.c:1417` via `bolero_regmap_init()`. A `-5` printed on `bolero-codec` is therefore a
bolero regmap read rejection, not a TX-macro register access failure.

`wcd938x` is different: its regmap is a **SoundWire** regmap,
`wcd938x.c:3724  wcd938x->regmap = devm_regmap_init_swr(wcd938x->tx_swr_dev, ...)`,
initialized into the component at `wcd938x.c:3338`. A `-5` printed on `wcd938x-codec` would mean the
TX SWR bus read failed; none was found in the captured logs.

## 2.3 Log evidence

Closest available 5.15 boot: `impl-cnss2fix2/run-20261206/boot21-5.15.kmsg` (kernel
`5.15.197-o-g5f6c469e916c-dirty #18`; boot-18's own kmsg was not preserved).

| Time | Line | Message |
|---|---|---|
| 14.902-14.931 | 4541-4617 | `msm-pcm-routing ... soc_component_read_no_lock ... -5` (burst), plus `no source widget found for AUDIO_REF_EC_UL30 MUX`, `AUX_PCM_TX/RX`, `PRI_TDM_RX_DL_HL`, `PRI_TDM_RX_VI_FB_MUX` |
| 16.833-16.835 | 7305-7329 | `bolero-codec ... soc_component_read_no_lock ... -5` (25x burst, right after `sound card` registration) |
| 22.047 | 12798 | `bolero-codec ... soc_component_read_no_lock ... -5` (single) |
| 16.924 / 22.300 | 7398 / 16011 | `msm_pcm_volume_ctl_get substream not found` (HAL volume read before a stream) |

The `bolero` burst starts immediately after the card binds at 16.264
(`boot21-5.15.kmsg:6951`, `phase_kona_register_card_return rc=0`) and the Audio HAL starts
enumerating mixer controls. This is the write-only-register read pattern described above.

## 2.4 Audio probe status is healthy up to the codec/macro layer

From `boot21-5.15.kmsg`:

- `tx_macro_probe: va-macro not registered yet, defer` (`:2884`), then
  `bolero_register_macro: register macro successful:0` (`:3214`) and child `tx_swr_ctrl` created
  (`:3267`, `:4039`).
- `rx_macro`, `va_macro`, `wsa_macro` register successfully (`:3211-3217`).
- `wcd938x-codec` probe parses all four supplies and exits rc=0 (`:3004-3009`):
  `cdc-vdd-rxtx`/`cdc-vddio`/`cdc-vdd-buck` 1.8 V, `cdc-vdd-mic-bias` 3.296 V.
- Both WCD938x SWR slaves bind (`:3613-3614`).
- The card registers: `phase_kona_register_card_return rc=0` (`:6951`).
- `msm-pcm-routing` reports missing widgets for TDM/AUXPCM/VoLTE routes (`:4546-4617`), but these are
  not the primary CDC-DMA mic path.

So there is no DT/probe blocker for the mic; the codec, TX macro, SWR master and card all come up.

## 2.5 DT audio audit — no defect found for the mic path

`final-effective.dts`:

- `bolero-cdc` and the four macros at `:29272-29470` (`rx-macro@3200000`, `tx-macro@3220000`,
  `va-macro@3370000`, `wsa-macro@3240000`).
- `wcd938x-codec` at `:29379`:
  - `qcom,cdc-micbias1-mv = <1800>` (`:29386`), `micbias2 = <2700>` (`:29387`),
    `micbias3/4 = <1800>` (`:29388-29389`).
  - `cdc-vdd-mic-bias-supply = <&pm8150a_bob>` (`:29381`, phandle `0x28a` =
    `rpmh-regulator-bobc1` at `:36802`, 3.3 V). `cdc-vdd-rxtx/vddio/vdd-buck` =
    `pm8150_s4` 1.8 V (`:37612`, phandle `0xa9`). These are **RPMh** regulators and work
    without the SPMI PMIC stack.
- `tx_swr_master` at `:29336`: `qcom,swr-master-version = <0x1050001>`, 1 device, 5 ports,
  `qcom,swr-port-mapping` covers ports 1-5; `wcd938x-tx-slave reg = <0x0d 0x1170223>` (`:29356-29358`).
- `lpi_pinctrl@33c0000` at `:29499`: `qcom,num-gpios = <14>`, pins `"gpio6"`/`"gpio7"` for DMIC01
  clock/data (`:29512-29572`), `"gpio8"`/`"gpio9"` for DMIC23 (`:29574-29634`), `"gpio12"`/`"gpio13"`
  for DMIC45 (`:29636-29696`). `cdc_dmic01_pinctrl` / `cdc_dmic23_pinctrl` / `cdc_dmic45_pinctrl`
  reference these with `qcom,lpi-gpios` (`:29469-29498`).
- `sound` node `:31440`: `qcom,audio-routing` (`:31456`) is byte-for-byte the OPLUS 4.19 kebab overlay
  (`lineage_sm8250_sparse/.../kebab/kona-audio-overlay.dtsi:226-...`), including
  AMIC2/MIC BIAS2, TX DMIC0-5, DMIC1-6, VA DMIC0-5, and the TX/RX SWR ADC/DMIC outputs.
  `qcom,cdc-dmic01/23/45-gpios` are present (`:31458-31460`).

The one port-specific workaround is the machine driver's supply-direction fix:

```
asoc/kona.c:8472  if (!route->control && kona_is_mic_endpoint(route->source) &&
8473                  kona_is_mic_bias_supply(route->sink)) {
8474      routes[count].source = route->sink;
8475      routes[count].sink = route->source;
```

It fires 19 times and reports `phase_kona_dapm_route_validate rc=0` (`boot21-5.15.kmsg:2513`),
so the mic-bias routes are installed in the correct direction. No DT change is needed here.

## 2.6 `impl-audio16` delta and the boot-18 regression

`impl-audio16` changed only:

- `machine_dlkm.ko`: removed `symbol_request()`/`devm_add_action_or_reset()` and called
  `extend_codec_i2s_be_dailinks()` directly; removed the CFI-fatal indirect call.
- `audio_extend_dlkm.ko`: replaced five `snd_soc_lookup_component(NULL, ...)` checks with
  `snd_soc_find_dai_with_mutex()`; kept the GPL export.
- `q6_dlkm.ko`: unchanged.

It did **not** touch `tx_macro_dlkm.ko`, `bolero_cdc_dlkm.ko`, `wcd938x_dlkm.ko`,
`pinctrl_lpi_dlkm.ko`, or the ADSP loader.

Boot-18 does **not** contain those fixed modules. Extracted from
`boot-integrated-18-wifinative.img`:

| Module | boot-16 (audio16) SHA-256 | boot-18 SHA-256 | Evidence |
|---|---|---|---|
| `machine_dlkm.ko` | `f1892ae4b369...` | `0b9bb2cda14a...` | boot-18 has `U __symbol_get`; boot-16 has `U extend_codec_i2s_be_dailinks` |
| `audio_extend_dlkm.ko` | `ab5c0ec530e0...` | `733ffa1cc656...` | boot-18 uses `__ksymtab_` (non-GPL); audio16 summary says GPL |
| `q6_dlkm.ko` | `fe1e991af2e3...` | `d42d59c12a67...` | different build |

The kernel log confirms the consequence:

```
boot21-5.15.kmsg:2377  failing symbol_get of non-GPLONLY symbol extend_codec_i2s_be_dailinks.
... (12 occurrences)
```

`machine_dlkm`'s `depends:` in boot-18 does not list `audio_extend_dlkm` (it uses runtime
`symbol_request`), whereas boot-16's does. There is no `use maxim dailink replace` /
`use_extern_spk` line in the boot-18/21 log, so `extend_codec_i2s_be_dailinks()` is never called.
The TFA98xx codec is loaded (`tfa98xx_v6_dlkm` in the module list), but it is not attached to the
I2S BE dailinks, so the speaker amp path and the `TFA98XX Volume` control are not connected to the
PCM path. This directly explains the "UI volume slider does not change loudness" symptom on boot-18.

Fix: replace the three modules in the boot ramdisk with the audio16 hashes (or rebuild from the
audio16 sources) and confirm the `symbol_get` failures and `TFA`/dailink log disappear. This is a
`.ko`-content fix delivered by a ramdisk repack; the kernel `Image` itself does not need rebuilding.
A late insmod from `/data/local/tmp/fx3mods` is not sufficient because Android init has already
loaded the pre-fix ramdisk copies (`File exists`).

## 2.7 Remaining mic hypotheses (ranked)

No captured log shows a `wcd938x` `-5`, a DAC/ADC read failure, or a micbias failure. The following
are the remaining candidates, in order of evidence strength.

**H1 — TX SWR command FIFO overflow / missing OPPO build flags (most concrete).**
`boot21-5.15.kmsg:3571-3833` has 10 occurrences of
`swr-wcd tx_swr_ctrl: swrm_wait_for_fifo_avail err write overflow` during probe
(`14.115` to `14.306` s). The code:

```
soc/swr-mstr-ctrl.c:654  static int swr_master_bulk_write(...)
661      #ifndef OPLUS_BUG_STABILITY
663          usleep_range(10, 12);
664      #else
665          usleep_range(50, 55);
666      #endif
...
793  swrm_wait_for_fifo_avail(...)
824      if (fifo_outstanding_cmd == swrm->wr_fifo_depth) {
...
837          dev_err_ratelimited(swrm->dev, "%s err write overflow\n", __func__);
```

The port's modules were compiled without `OPLUS_BUG_STABILITY`:
`/tmp/opencode/gated-src/soc/.swr-mstr-ctrl.o.cmd` has only `-DOPLUS_ARCH_EXTENDS`. The OPPO 4.19
build sets `OPLUS_BUG_STABILITY=yes` globally
(`android_kernel_oneplus_sm8250/oplus_native_features.mk:9`), and the stock source contains explicit
"overflow/underflow causing headset det issues" comments around this delay. The TX macro's DMIC/AMIC
unmute/HPF delays are also shortened without the flag
(`asoc/codecs/bolero/tx-macro.c:46-57`: 40/300 ms vs 50/500 ms), which can truncate or mute the
start of a capture stream. Rebuild `swr_ctrl_dlkm.ko` and `tx_macro_dlkm.ko` with
`-DOPLUS_BUG_STABILITY` (and `-DOPLUS_BUG_COMPATIBILITY` if the source expects it), then verify the
overflow messages disappear and capture works. **This is a `.ko` fix.**

**H2 — HAL/driver control-set mismatch.**
The 5.15 `msm-pcm-routing` driver does not expose several widgets that the 4.19 ColorOS audio HAL
expects. Evidence: `no source widget found for AUDIO_REF_EC_UL30 MUX`, `AUX_PCM_TX/RX`,
`PRI_TDM_RX_DL_HL`, `PRI_TDM_RX_VI_FB_MUX` (`boot21-5.15.kmsg:4546-4617`), and the missing
`TX_CDC_DMA_TX_3/4 -> PRI_TDM_RX_0 Port Mixer` routes (`:4589-4591`). If the HAL's capture route
uses one of these, the route add fails silently from the HAL's point of view and capture is silent.
Fix: add the missing widgets/routes to `platform_dlkm`/`msm-pcm-routing` (a `.ko` change) or adjust
the HAL's mixer route; no DT change.

**H3 — ADSP/APR session mismatch (boot-17 only).**
`impl-wifi17/run-20261206/kmsg17.txt` has 299 occurrences of
`q6asm_get_audio_client: invalid session: 0` (`:10`, `:20`, ...). The check is in
`dsp/q6asm.c:1462-1478`; it rejects `session_id <= 0` and only recognizes `ASM_CONTROL_SESSION`.
boot21 does not have this flood, so it may be a boot-17/HAL-state artifact rather than a permanent
mic blocker. If it reappears during a capture attempt, it indicates the stock 4.19 ADSP firmware is
sending stream callbacks with session 0 to a 5.15 `q6asm` that expects 1..N. Fix: `q6_dlkm`/ADSP
firmware alignment, not DT.

**H4 — LPI DMIC pinmux/pinctrl (low probability).**
`lpi_pinctrl@33c0000` probes rc=0 (`boot21-5.15.kmsg:2628-2632`), and `cdc_dmic01/23/45_pinctrl`
probe rc=0 (`:2641-2703`). The DT pin numbers (6-9 for DMIC01/23, 12-13 for DMIC45) match the
reference. If H1-H3 are ruled out, verify the active-state pinmux with
`cat /sys/kernel/debug/pinctrl/*/pinmux-pins` during a capture.

**H5 — Micbias/analog mic (low probability).**
Micbias supplies are RPMh BOB/S4 and are independent of the SPMI stack; the codec probe parsed
1800/2700 mV and rc=0. If capture is still silent after H1/H2, measure MIC BIAS1/2 and check
`tinymix` for the `MIC BIAS1`/`MIC BIAS2` widgets.

## 2.8 Verification (next reviewed boot; do not run from this audit)

```sh
# 1. Confirm the audio16 modules are actually loaded
sha256sum /lib/modules/5.15/machine_dlkm.ko /lib/modules/5.15/audio_extend_dlkm.ko
dmesg | grep -E "symbol_get|dailink replace|use_extern_spk"

# 2. Confirm no TX SWR overflow and the card is bound
dmesg | grep -E "swrm_wait_for_fifo_avail|register_card_return"

# 3. Capture smoke test (speaker path independent)
tinymix -D 0 | grep -iE "MIC BIAS|TX SWR|TX DMIC|ADC"
tinycap /data/local/tmp/mic.wav -D 0 -d <capture_pcm> -c 1 -r 48000 -b 16
```

Pass criteria: no `symbol_get` failures, no `swrm_wait_for_fifo_avail err write overflow`, a
non-zero `tinycap` file with audible content, and `TFA98XX Volume` changing speaker loudness.

## 2.9 What is not the cause (rule-outs)

- Not a DT routing error: the mic-bias/LPI/DMIC routes match the OPLUS 4.19 kebab overlay and
  the DAPM supply-direction fix validates rc=0.
- Not a micbias-supply error: the supplies are RPMh BOB/S4, independent of the SPMI stack;
  the codec parsed 1800/2700 mV and probed rc=0.
- Not a missing TX macro: `tx_macro` registers and creates `tx_swr_ctrl`; the WCD938x TX slave
  binds.
- Not a missing LPI pinctrl: `lpi_pinctrl@33c0000` and the three DMIC pinctrl devices probe
  rc=0; pins 6-9/12-13 match the reference.
- The `-EIO` itself is not a transport failure: it is returned by the regmap readable check or
  by a component with no read op, before any AHB/SWR transfer.

---

# Summary table

| Issue | Root cause | Fix level | Confidence |
|---|---|---|---|
| Volume keys dead | No SPMI/PMIC-GPIO in Image + boot-18 modules ABI-stale + DT uses `qcom,spmi-gpio` not matched by 5.15 driver | `.ko` now; `Image` + DT compatible for durable fix | High (static config/vermagic/hash proof) |
| UI volume slider no effect | boot-18 has pre-audio16 `machine_dlkm`/`audio_extend_dlkm`; `symbol_get` fails, TFA dailink extension never runs | `.ko` (restore audio16 modules) | High (hashes, `__symbol_get`, 12 log failures, no dailink replace) |
| `soc_component_read_no_lock -5` | `msm-pcm-routing` has no read op; `bolero` regmap rejects write-only registers; both are benign control-read paths | none (or silence the log) | High (source + log correlation) |
| Mic silent | Not DT; TX SWR FIFO overflow + missing `OPLUS_BUG_STABILITY` delays; possible HAL route mismatch; boot-17 ADSP session-0 flood | `.ko` (`swr_ctrl`/`tx_macro`/`platform`/`q6`) | Medium (no direct capture log yet) |
| `impl-audio16` "already fixed" assumption | False for boot-18: the image ships the pre-fix modules | `.ko` content in a ramdisk repack | High (hash comparison) |

# Artifacts and hashes (reproducible)

```
boot-18 kernel:        5.15.197-o-g5f6c469e916c-dirty #18
extracted config:      /tmp/opencode/b18/running.config
boot-18 DTB (raw):     030555b36bc634b4d0df265c48a1d44df984907ee1d2bf960a7e758f48be92d8
final-effective.dtb:   0771515d4f6d936b7965dbdaaca188a82aaeb72e2b727939aebd7417ef580888
spmi-pmic-arb.ko:      2e4b46ec939f51e20294e18cc2dd9523c1d4d717ae262a56209aae495a9d1cd4  (g8b939bbf)
regmap-spmi.ko:        b8a599e8300401cc95f6d518f8d0442cb76365b2f67f17ce6d34cb438a813952  (g8b939bbf)
qcom-spmi-pmic.ko:     f6db15f8ac87b722bd90e17b503f1dbcaf4855fc5a52864f2083870c705d3cb7  (g8b939bbf)
pinctrl-spmi-gpio.ko:  01b02e984334308cfc3725c6f1b6fc98340b9b46bdda1367c1378d42abcd291f  (g8b939bbf)
boot-18 machine_dlkm:  0b9bb2cda14afebcceaf6247af176baf880632f8654bf648aa2f80ceb2931a17  (pre-audio16)
boot-18 audio_extend:  733ffa1cc6563bcb5c87eb33ee7531bf6c8b03bb191b78e7bb8ec75a5213cf09  (pre-audio16)
boot-18 q6_dlkm:       d42d59c12a67a21d321a99dc076ef579eaa0df00dabe1ee69f140e56a496ba66
boot-16 machine_dlkm:  f1892ae4b369071276e15391e2463840555034883c4765be0612249ca2b25fdf  (audio16)
boot-16 audio_extend:  ab5c0ec530e0e79c86008986cff9737de1de8e3776643fa202a790d9e4ae70b8  (audio16)
boot-16 q6_dlkm:       fe1e991af2e31b0e7f329ce28a0f2cf229e7f453ed13bdddb96059c739ac054c
```

No device, partition, or source file was modified during this audit.
