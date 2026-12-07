# boot-37 regression: boot animation runs at maximum brightness

## Symptom

After flashing boot-37 (ADFR `msm_drm.ko`) via root dd, the display works
(120 Hz, `/sys/kernel/oplus_display` present, ADFR fakeframe logs), but the boot
animation is visibly at maximum brightness.

## Root cause (ADFR path bypasses the qcom brightness default)

1. `msm/sde/sde_connector.c:390-400`
   - `#ifndef OPLUS_FEATURE_DISPLAY`: our cont-splash patch uses
     `brightness_default_level` with a sane fallback.
   - `#else` (now active, because the ADFR build defines `OPLUS_FEATURE_DISPLAY`):
     `props.brightness = bl_config->brightness_default_level;` directly.
2. `oplus/oplus_bl.c:71-81`
   - reads **`oplus,dsi-brightness-default-level`**; if missing falls back to
     `brightness_normal_max_level`;
   - `brightness_normal_max_level` reads **`oplus,dsi-brightness-normal-max-level`**;
     if that is missing too it falls back to `brightness_max_level` (= 4095).
3. The runtime panel node `qcom,mdss_dsi_oplus20061_samsung_1440_3216_dsc_cmd_dvt_id07`
   carries `qcom,mdss-brightness-default-level` (0x190) and
   `qcom,mdss-brightness-normal-max-level`, but **not** the `oplus,dsi-*` names.
4. `msm/dsi/dsi_panel.c:3350` reads the qcom default only under
   `#ifndef OPLUS_FEATURE_DISPLAY`, so with ADFR enabled that value is ignored.

Net effect: `brightness_default_level` becomes 4095 at boot until Android applies
the saved user brightness, hence the bright boot animation.

## Fix direction (boot-38, delegated to the ADFR owner)

In `oplus_bl_parse_dt` (or equivalent), when the `oplus,dsi-*` properties are
missing, fall back to the `qcom,mdss-*` names, and finally to a sane constant
(0x190) instead of max. DT/DTBO untouched; only `msm_drm.ko` is rebuilt and
boot-38 replaces that one ramdisk entry.

## Evidence

- `live-boot37-verify.txt` — boot-37 boot: msm_drm/boot_mode/device_info loaded,
  `/sys/kernel/oplus_display/adfr_config = 0x7`, ADFR fakeframe logs.
- `live-switch-to-60.txt` — 120 -> 60 Hz switch (modeId 2, 60 Hz) for the refresh test.
