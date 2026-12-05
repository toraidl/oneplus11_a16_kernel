# Find X3 Touchpanel Driver Binding Fix — `touch-neon2` (Offline Delivery)

**Build-only offline delivery. No device access, adb/fastboot, boot, or git commit was performed.**

## 1. Root Cause Diagnosis (Why Neither Panel Driver Bound)

1. **Real panel for `prjname=20061` / `OP4E5D`:** **Synaptics S3908 at `0x4B`** (`synaptics20061@4B`, `compatible = "synaptics-s3908"`, `chip-name = "S3908"`, `platform_support_project = <0x4e5d 0x4e5e>` = `20061`/`20062`, `tp_type = 8` = `TP_SAMSUNG`, `platform_support_project_commandline = "mdss_dsi_oplus20061_samsung_1440_3216"`). This matches stock 4.19's `[TP] fw_name = tp/20061/FW_S3908_SAMSUNG.img` (Samsung OLED panel + Synaptics S3908 touch IC).
2. **Driver module:** `19-oplus_bsp_tp_tcm_oncell.ko` (`synaptics_tcm_oncell.c`) **is** the I²C panel driver (`TPD_DEVICE = "synaptics-s3908"`, `syna_match_table` includes `"synaptics-s3908"`).
3. **Why `insmod 19-oplus_bsp_tp_tcm_oncell.ko` returned `rc=0` without registering any I²C driver:**
   - `tp_driver_init_syna_tcm()` (`synaptics_tcm_oncell.c:7728`) gates `i2c_add_driver(&syna_i2c_driver)` behind `if (!tp_judge_ic_match(TPD_DEVICE)) goto OUT;` and returns `0` on mismatch!
   - In `16-oplus_bsp_tp_custom.ko` (`touch.c`), **two bugs** blocked Find X3:
     1. `tp_dsi_display_primary` is only wired to `module_param_string(dsi_display0, ...)` (`oplus_bsp_tp_custom.dsi_display0=...`), whereas stock XBL passes `msm_drm.dsi_display0=qcom,mdss_dsi_oplus20061_samsung_1440_3216_dsc_cmd:...` in `/chosen/bootargs`. So `tp_dsi_display_primary` was `""`.
     2. `tp_judge_ic_match()` (`touch.c:67`) only checked `strstr(tp_dsi_display_primary, tp_ic_name) || strstr("synaptics-s3910", tp_ic_name)` — hardcoded for OnePlus 11's `synaptics-s3910`, never matching `"synaptics-s3908"`!
   - Furthermore, once `syna_tcm_probe()` runs, `tp_judge_ic_match_commandline()` (`touch.c:109`) also requires `tp_dsi_display_primary` to contain `"mdss_dsi_oplus20061_samsung_1440_3216"` to match `platform_support_project_commandline` and construct `tp/20061/FW_S3908_SAMSUNG.img`.
4. **Side notes verified:**
   - `/sys/class/i2c-adapter` is absent only because `# CONFIG_I2C_COMPAT is not set` in `.config` (expected in 5.15; `/sys/bus/i2c/devices/i2c-3` is the canonical adapter path).
   - `lib/modules/5.15/touchpanel_common_driver.ko` in the stage13 ramdisk is a no-op `switch_headset_state` stub and does not conflict with `17-oplus_bsp_tp_comon.ko`.
   - Touch regulators (`0x380`, `0x386`) and pinctrls (`0x3fb`, `0x3fd`) are present in `dtb-touch-neon.dtb`, and `touchpanel_common_driver.c` cleanly skips `panel_event_notifier_register` when `active_panel` is NULL.

## 2. Changes in `touch-neon2`

- **`16-oplus_bsp_tp_custom.ko`** ([touch-custom-s3908-match.patch](touch-custom-s3908-match.patch), [build-touch-custom.log](build-touch-custom.log)):
  - Added `fx3_populate_dsi_display_primary()` reading `msm_drm.dsi_display0=` from `/chosen/bootargs` via exported OF APIs (`of_find_node_by_path` + `of_property_read_string`), with fallback to `"mdss_dsi_oplus20061_samsung_1440_3216"` for `get_project() == 20061 || 20062`.
  - Updated `tp_judge_ic_match()` to return `true` for `"synaptics-s3908"` when `prj_id` is `20061`/`20062` or `tp_dsi_display_primary` contains `"oplus20061"`.
  - Updated `tp_judge_ic_match_commandline()` to populate `tp_dsi_display_primary` before matching `platform_support_project_commandline`.
  - Built with `-Werror` (0 warnings), exact vermagic `5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64`, and **8/8 exported symbol CRCs 100% identical** to the original `oplus_bsp_tp_custom.ko`.
- **Stage13 Ramdisk Override** ([fx3-persist.sh.patch](fx3-persist.sh.patch)):
  - Packed directly on hardware-verified `touch-neon/boot-stage13-touch-neon.img` (`a62708cf...`).
  - Kernel (`c64f82f9`), DTB (`3157c2de`), 140-byte bootconfig footer (`87929f6a...`), `modules.load`, and all native audio modules are **100% byte-identical**.
  - Added `lib/modules/5.15/fx3_override/16-oplus_bsp_tp_custom.ko` and updated `fx3-persist.sh` to prefer `/lib/modules/5.15/fx3_override/$bn` over `/data/local/tmp/fx3mods/$bn` when present (so no `adb push` to `/data/local/tmp/fx3mods` is required).

## 3. Artifacts & Validation (`validation.json`, `SHA256SUMS`)

| Artifact | Size (B) | SHA-256 |
|---|---:|---|
| `boot-stage13-touch-neon2.img` | 97,124,352 | `e55ad973b066f50fbbcc85d6c7dfbe4e26d2aa02b52a8968962d1a578cdb832d` |
| `16-oplus_bsp_tp_custom.ko` | 454,600 | `4384db7a09396c3acc455196c48a0a5825ce9cea81f6ab78ca47c6726670b0f0` |

## 4. Coordinator Boot & Verification Commands

```sh
fastboot boot /home/bruce/kernel_build/fx3_device_analysis/review-touch-geni-20261205/touch-neon2/boot-stage13-touch-neon2.img
```

Verify touch binding + input device + native audio:
```sh
uname -r
getprop sys.boot_completed
ls -la /sys/bus/i2c/devices/3-004b/driver /sys/bus/i2c/drivers
cat /proc/bus/input/devices | grep -E 'Name=|Handlers='
dmesg | grep -E '\[TP\]|synaptics|s3908|touchpanel|Geni-I2C|kona-mtp-snd-card' | head -n 80
cat /data/local/tmp/fx3log/modload.log | tail -n 25
cat /proc/asound/cards
```
