# boot-37 — ADFR `msm_drm.ko` with correct module load order — PASS OFFLINE

**Date:** 2026-12-07  
**Device target:** OPPO Find X3 `PEDM00` (kona / SM8250), ColorOS 17, 5.15.197  
**Base:** boot-36 USB/PD-PHY image, kernel + DTB + cmdline + bootconfig unchanged  
**Status:** packed and offline-validated only; **not flashed, no device access**.

## Image

| Item | Value |
|---|---|
| Image | `boot-integrated-37-adfr.img` |
| SHA-256 | `9d3af4058b11989fce04664888db4b1cafce5076432cc9587afc8c81dfb73c9a` |
| Size | 91,033,600 B |
| Cap / headroom | 100,663,296 B / **9,629,696 B** |
| Base (boot-36) | `e6036ad54c70cde784e83e9815535e0690bd650c171fcda9cfdff98e90052c00`, 90,669,056 B |
| Candidate module | `0b0c6de8ce6ee7d888ad263c866ab8190fff995f7007b7ee6656e86bab8833c8`, 5,899,008 B |
| Packaged module SHA | same as candidate |
| Kernel SHA | `6f1c834c48037d43175b3632437ddc2bf80ec042d2c0438ba2fa2c5cad2247f5` |
| DTB SHA | `f8a9b18df87dd7f092c837c5e473b7549262814b020f9765fefb7ca2511d4201` |

Image delta vs boot-36: **+364,544 B** (ramdisk gzip +365,580 B, absorbed by page padding). Headroom remains 9,629,696 B.

## What changed (and only this)

1. `lib/modules/5.15/msm_drm.ko` → ADFR candidate `0b0c6de8…`.
2. `lib/modules/5.15/modules.load`: `boot_mode.ko` moved from line 100 to line 76, immediately before `msm_drm.ko` (now line 77). All other 134 entries keep their relative order.
3. `lib/modules/5.15/modules.dep`: only the `msm_drm.ko:` line changed; it gains `device_info.ko` and `boot_mode.ko` at the end, preserving all nine existing dependencies:

```
before: msm_drm.ko: qcom_iommu_util.ko msm_dma_iommu_mapping.ko mem_buf_dev.ko qcom_rpmh.ko llcc-qcom.ko spmi-pmic-arb.ko pinctrl-msm.ko qcom_va_minidump.ko qcom-scm.ko
after:  msm_drm.ko: qcom_iommu_util.ko msm_dma_iommu_mapping.ko mem_buf_dev.ko qcom_rpmh.ko llcc-qcom.ko spmi-pmic-arb.ko pinctrl-msm.ko qcom_va_minidump.ko qcom-scm.ko device_info.ko boot_mode.ko
```

Diffs: `modules.load.diff`, `modules.dep.diff`.

Everything else is byte-identical to boot-36: kernel, DTB, second/recovery DTBO, cmdline, bootconfig footer, and **172 of the 175** CPIO records (including metadata). The three changed CPIO records preserve their original uid/gid/mode/mtime/order; only the file size field changes. The boot header differs only at the three bytes of the ramdisk-size field (offset 16–18).

## Why the load order is the gate

The candidate `.modinfo` says:

```
vermagic: 5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64
depends:  qcom_iommu_util,mem_buf_dev,pinctrl-msm,qcom-scm,device_info,boot_mode
```

It imports `get_boot_mode()` from `boot_mode.ko` and `register_device_proc()` from `device_info.ko`. The boot-36 ramdisk loads `msm_drm.ko` (line 76) **before** `boot_mode.ko` (line 100), and its `modules.dep` does not list `boot_mode.ko` on the `msm_drm.ko` line. If the new module were inserted without this fix, `finit_module` would fail with an unresolved `get_boot_mode`, and because msm_drm owns the display, **a failed load means no display**.

The offline gates prove more than just string presence:

- `modules_load_boot_mode_before_msm_drm`: line 76 < 77.
- `all_msm_drm_dep_modules_before_msm_drm`: every dependency on the final `msm_drm.ko:` `modules.dep` line (all 11) exists in `modules.load` **before** line 77; the lists of missing/after deps are both empty.
- `get_boot_mode_crc_matches` / `register_device_proc_crc_matches`: the candidate's `__versions` CRCs (`0xd827893f`, `0x7ff55a91`) equal the provider modules' `__crc_*` values.
- `boot_mode_exports_get_boot_mode` / `device_info_exports_register_device_proc`: the packaged provider modules actually export those symbols.
- `modules_dep_msm_drm_has_both`, `modules_dep_preserves_existing`, `modules_dep_boot_mode_line_unchanged`, `modules_dep_only_one_line_changed`.

The `boot_mode.ko` line in `modules.dep` remains exactly `boot_mode.ko:` (it has no module dependencies), so moving it earlier adds no new prerequisite chain.

## modules.dep: depmod vs minimal hand edit

`depmod -b work/depmod-root-candidate -a 5.15` was run against the exact packaged module set (candidate substituted). It returns 0 and independently detects both new providers:

```
msm_drm.ko: device_info.ko pinctrl-msm.ko qcom_iommu_util.ko mem_buf_dev.ko secure_buffer.ko boot_mode.ko qcom-scm.ko
```

The full depmod output was **not** used as the final file: the boot-36 `modules.dep` is a stale snapshot, and a full regeneration changes **44 unrelated module lines** plus the intended `msm_drm.ko` line (the depmod and boot-36 files disagree on several existing dependency sets; see `work/depmod/depmod-compare.json`). Replacing all 44 would be an unrelated loader change. The final file is therefore a one-line hand edit that preserves every existing `msm_drm` dependency and appends the two providers; the depmod line above corroborates that both providers are genuinely required. The `boot_mode.ko` line is untouched.

## Offline validation (31/31 gates PASS)

Full machine-readable result: `validation.json`; human log: `offline-validation.log`; independent cross-check: `work/independent-verify.log`.

| Gate group | Evidence |
|---|---|
| Base/candidate identity | boot-36 SHA `e6036ad5…` and size 90,669,056 B; candidate SHA `0b0c6de8…` and size 5,899,008 B |
| Kernel/DTB/cmdline/bootconfig | byte-identical readback; bootconfig checksum valid; header only ramdisk-size bytes changed |
| CPIO minimality | 175 entries, same names/order; exactly `modules.load`, `modules.dep`, `msm_drm.ko` payloads changed; all other records byte-identical; changed records keep metadata |
| Packaged module | `modinfo`: name `msm_drm`, exact vermagic, depends includes `device_info` + `boot_mode`; SHA equals candidate |
| Dependency order | `boot_mode.ko` line 76 < `msm_drm.ko` line 77; all 11 `msm_drm` deps are earlier in `modules.load`; no missing/after deps |
| ABI/CRC | candidate imports both symbols; provider modules export both; candidate `__versions` CRCs equal provider `__crc_*` values |
| modules.dep | both new deps on the `msm_drm.ko:` line; all old deps retained; `boot_mode.ko:` unchanged; only one line changed |
| Capacity | 91,033,600 B < 100,663,296 B; headroom 9,629,696 B |
| Rollback | boot-36 `e6036ad5…`, 90,669,056 B, untouched |

### Boot SHA readback plan (after a separate flash step, not done here)

Expected image SHA is `9d3af4058b11989fce04664888db4b1cafce5076432cc9587afc8c81dfb73c9a` over exactly 91,033,600 B (`91,033,600 / 4096 = 22,225` pages). On a booted device with root, read the boot partition and compare:

```sh
adb shell "su -c 'dd if=/dev/block/by-name/boot bs=4096 count=22225 2>/dev/null | sha256sum'"
# expected: 9d3af4058b11989fce04664888db4b1cafce5076432cc9587afc8c81dfb73c9a  -
```

This mirrors the boot-36 readback method that produced `e6036ad5…` live. The image is **not** flashed in this work.

## First on-device checks (because failure means no display)

1. **Module load first, before anything else**:
   - `adb shell 'lsmod | grep -E "^(msm_drm|boot_mode|device_info) "'`
   - `adb shell 'cat /proc/modules | grep -E "msm_drm|boot_mode|device_info"'`
   - If `msm_drm` is absent, stop: display will not come up; capture `dmesg` and roll back to boot-36.
2. **Load-failure evidence**:
   - `adb shell 'dmesg | grep -iE "msm_drm|unknown symbol|get_boot_mode|register_device_proc|finit_module"'`
   - The expected success path has `msm_drm` probed and no `Unknown symbol get_boot_mode`.
3. **ADFR presence**:
   - `adb shell 'ls -l /sys/kernel/oplus_display'`
   - `adb shell 'cat /sys/kernel/oplus_display/adfr_config'` (expected `0x7` outside factory mode; `0x0` if factory boot detected)
   - `adb shell 'dmesg | grep -i adfr'` — look for `oplus_adfr_init`, `oplus_adfr_config:0x7`, `te source vsync switch`, and any probe errors.
4. **Garble trigger** (only after 1–3 pass): Gallery GIF playback, switch `modeId 13` (`timing@oplus_fhd_60`, OA/TE0) ↔ `modeId 0` (`timing@sdc_fhd_120`, SDC/TE1), capture `dmesg` and `sde_evtlog`.
5. **Rollback image**: boot-36 `boot-integrated-36-usb-pdphy-runtime-phandle.img`, SHA `e6036ad54c70cde784e83e9815535e0690bd650c171fcda9cfdff98e90052c00`, 90,669,056 B.

## ADFR caveat (expected, not a regression)

This boot only gets the ADFR code loaded and logging. As established in the ADFR report (`../adfr-oplus-fix/PLAN_B_REPORT.md`), the Find X3 DT only supplies `oplus,adfr-config = <0x07>` and fakeframe config; it lacks the `te1_active`/`te1_suspend` pinctrl states, `h-sync-skew` discrimination, mux GPIO property, min-fps/high-precision tables, and `oplus,ddic-scaler-need-wait-te` that this 5.15 kalama/OP11 generation expects. `qcom,vsync-switch-gpio` is not consumed by this driver generation. Therefore `oplus_adfr_timing_te_source_vsync_switch()` may still resolve TE as TP for the 120↔60 switch, and the pre-switch command remains gated. **This image is not claiming the garble is fixed**; it is the vehicle to capture the first real `msm_drm`+ADFR boot evidence.

## Residual risks

- No hardware validation: image is offline-only. The dependency-order gates are strong but the actual `finit_module` + probe is unobserved.
- `modules.dep` is a minimal hand edit, not a full depmod regeneration. Full depmod changed 44 unrelated lines because the baseline file is stale; only the intended line was changed. `boot_mode.ko`'s own line is unchanged.
- `boot_mode.ko` now loads earlier than before. It has no module dependencies and was already required by `tfa98xx-v6_dlkm.ko`; earlier loading should be harmless.
- The ADFR module adds 67 exported symbols (covered in `../adfr-oplus-fix/PLAN_B_REPORT.md`); existing shipping export CRCs are unchanged.
- No DT/DTBO, kernel, vendor, or shared build-tree changes; boot-33 through boot-36 were not overwritten. boot-36 was re-hashed after packing and remains `e6036ad5…`.

## Files

- [boot-integrated-37-adfr.img](/home/bruce/kernel_build/fx3_device_analysis/bringup-20261207/boot37-adfr/boot-integrated-37-adfr.img)
- [validation.json](/home/bruce/kernel_build/fx3_device_analysis/bringup-20261207/boot37-adfr/validation.json)
- [offline-validation.log](/home/bruce/kernel_build/fx3_device_analysis/bringup-20261207/boot37-adfr/offline-validation.log)
- [pack-boot37-adfr.py](/home/bruce/kernel_build/fx3_device_analysis/bringup-20261207/boot37-adfr/pack-boot37-adfr.py)
- [modules.load.diff](/home/bruce/kernel_build/fx3_device_analysis/bringup-20261207/boot37-adfr/modules.load.diff)
- [modules.dep.diff](/home/bruce/kernel_build/fx3_device_analysis/bringup-20261207/boot37-adfr/modules.dep.diff)
- [work/readback/msm_drm.ko](/home/bruce/kernel_build/fx3_device_analysis/bringup-20261207/boot37-adfr/work/readback/msm_drm.ko)
- [work/depmod/depmod-compare.json](/home/bruce/kernel_build/fx3_device_analysis/bringup-20261207/boot37-adfr/work/depmod/depmod-compare.json)
- [work/independent-verify.log](/home/bruce/kernel_build/fx3_device_analysis/bringup-20261207/boot37-adfr/work/independent-verify.log)
