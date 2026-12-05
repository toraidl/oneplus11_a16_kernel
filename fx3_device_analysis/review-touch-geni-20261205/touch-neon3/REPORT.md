# Find X3 Touchpanel `init_parse_dts` Fix — `touch-neon3` (Offline Delivery)

**Build-only offline delivery. No device access, adb/fastboot, boot, or git commit was performed.**

## 1. Root Cause of the `touch-neon2` Probe Error (`-1`)

1. **Exact bug in `17-oplus_bsp_tp_comon.ko` (`touchpanel_common_driver.c:2770-2788`):**
   - `strstr("qcom,mdss_dsi_oplus20061_samsung_1440_3216_dsc_cmd_dvt_id07:", "mdss_dsi_oplus20061_samsung_1440_3216")` **already matches** — the substring was NOT the problem!
   - Instead, `init_parse_dts()` called `rc = of_property_count_u32_elems(np, "panel_type");`. Because the 4.19 DTBO `synaptics20061@4B` node uses `tp_type = <0x08>` (and has no `panel_type` property), `rc` returned **`-22` (`-EINVAL`)**.
   - The buggy `if (!rc) ... else if (rc) ts->panel_data.panel_num = rc;` branch assigned **`panel_num = -22`**.
   - Consequently, the `for (i = 0; i < panel_num; i++)` loops in `init_parse_dts()` and `tp_judge_ic_match_commandline()` **never ran**, `platform_support_commandline[]` was never read, and `tp_judge_ic_match_commandline()` returned `-1` (`commandline not match, please update dts`).
2. **Pinctrl / GPIO / `waiting_for_supplier` verification:**
   - All `oplus_spi_active` / `oplus_int_active` / `oplus_reset_active` / `cs-gpio` / `enable2v8_gpio` / `enable1v8_gpio` logs in `touchpanel_common_driver.c:2555-2685` are **non-fatal optional lookups** (missing states are set to `NULL` and probe continues; the I²C node's `default` pinctrl `0x3fb 0x3fd` for `gpio39`/`gpio38` is already applied by `devm_pinctrl_get()`).
   - `3-004b` was **not** blocked by `waiting_for_supplier` — `syna_tcm_probe()` already ran on `3-004b` and returned `-1` at `init_parse_dts()`.

## 2. Changes in `touch-neon3`

- **`17-oplus_bsp_tp_comon.ko`** ([touchpanel-common-tp-type-fallback.patch](touchpanel-common-tp-type-fallback.patch), [build-touchpanel-common.log](build-touchpanel-common.log)):
  - When `of_property_count_u32_elems(np, "panel_type")` returns `<= 0`, falls back to `of_property_count_strings(np, "platform_support_project_commandline")` (clamped to `ARRAY_SIZE(ts->panel_data.panel_type)`) and populates `ts->panel_data.panel_type[0..panel_num-1]` from `tp_type` (`8` = `TP_SAMSUNG`).
  - Now reads `platform_support_commandline[] = "mdss_dsi_oplus20061_samsung_1440_3216"`, matches `tp_dsi_display_primary`, and constructs `tp/20061/FW_S3908_SAMSUNG.img`.
  - Exact vermagic `5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64`, and **all exported symbol CRCs 100% identical** to original `oplus_bsp_tp_comon.ko`.
- **Stage13 Ramdisk Override:**
  - Packed directly on `touch-neon2/boot-stage13-touch-neon2.img` (`e55ad973...`).
  - Adds `lib/modules/5.15/fx3_override/17-oplus_bsp_tp_comon.ko` alongside `16-oplus_bsp_tp_custom.ko` (both auto-loaded by `fx3-persist.sh` without `adb push`).
  - Kernel (`c64f82f9`), DTB (`3157c2de`), 140-byte bootconfig footer (`87929f6a...`), `modules.load`, and all native audio modules are **100% byte-identical**.

## 3. Artifacts & Validation (`validation.json`, `SHA256SUMS`)

| Artifact | Size (B) | SHA-256 |
|---|---:|---|
| `boot-stage13-touch-neon3.img` | 98,693,120 | `8c78faeb629cbe2304b4a994bdc283e128709eeb94e00b30cddf05f73c32f181` |
| `17-oplus_bsp_tp_comon.ko` | 5,947,776 | `f7aa11c3c4cbda35e98ba12fc6cd74c46b087d77d1042d4d9d92889772667e10` |

## 4. Coordinator Boot Command

```sh
fastboot boot /home/bruce/kernel_build/fx3_device_analysis/review-touch-geni-20261205/touch-neon3/boot-stage13-touch-neon3.img
```
