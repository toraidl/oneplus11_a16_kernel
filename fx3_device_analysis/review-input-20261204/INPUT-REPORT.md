# PEDM00 Touch + Power-Key Module Build

## Result

Built and staged the PEDM00 Synaptics S3908 touch stack and the QPNP PMIC power-key driver into a new boot image derived from `slice-battery-stage6`. Offline build, module symbol/CRC closure, and boot-image readback verification pass. No device was accessed; live touch, key, suspend, and firmware behavior remain unverified.

## Target and device matching

- Base image: `slice-battery-stage6/boot.img`, SHA-256 `4ca8cc64082d37b366cacbbcc98291de276d29a27ccd534e29484d1bf0156748`.
- Target kernel release: `5.15.197-o-g5f6c469e916c-dirty`.
- Exact module vermagic: `5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64`.
- Pinned output hashes checked before and after build: `vmlinux` `e301aa127094b0c4226fb79b5f3b4f2b0b53b0bcda638233e6c4f88a5c48bb92`; `Module.symvers` `b728e000817dc26692a2a6f2dd69fbd8104a47e83cbbcd764f29a23dd79ea90f`; `.config` `e9e5fa7ba91b2a11b97036abf80f2b63a2411530a979386fa349b76e93eb8786`.
- PEDM00 stock DTBO identifies `synaptics20061@4B`, `compatible = "synaptics-s3908"`, `chip-name = "S3908"`, and project IDs `0x4e5d` / `0x4e5e`. Its `platform_support_project_commandline` is `mdss_dsi_oplus20061_samsung_1440_3216`. The Syna TCM on-cell module has the matching `synaptics-s3908` OF match. See [DTBO panel node](../dtbo/dtbo.0.dts:15664) and [Synaptics match table](../../oneplus11_a16/vendor/oplus/kernel/touchpanel/oplus_touchscreen_v2/Synaptics/Syna_tcm_oncell/synaptics_tcm_oncell.c:7705).
- The same DTBO exposes `goodix_fp` with `compatible = "goodix,goodix_fp"`; the Goodix UFF SPI bridge source has that match and exports `opticalfp_irq_handler`, which the touch framework imports. See [DTBO fingerprint node](../dtbo/dtbo.0.dts:15387) and [Goodix SPI match table](work/fingerprint/ree_spi/fingerprint_ree_spi.c:598).
- The DTBO PMIC nodes use `compatible = "qcom,qpnp-power-on"`; the platform `qpnp-power-on.c` driver has the same OF match. The target `.config` does not enable `CONFIG_INPUT_QPNP_POWER_ON`, so it was built as an external module. It is explicitly listed in `modules.load` (the source does not emit a `modinfo` alias).

## Modules staged

All 12 files in `ko/` have the exact target vermagic. `smem.ko` replaces the same-named Stage 6 record because the base file has the older `5.15.197-g8b939bbf6d30-dirty` vermagic and the Oplus project provider needs target-ABI SMEM exports. The other 11 modules are additions.

| Module | Role | SHA-256 |
|---|---|---|
| `smem.ko` | Target-ABI SMEM provider; replaces stale base file | `e63e3ff49ddf93bba4b26608e5679a026b07b6102ea037a24a8a7f136ee74028` |
| `buildvariant.ko` | Oplus build-variant provider | `a622a73ac29493e107ca57c45252afb51d89d04ff3d86d87ed0028f0ae3913c1` |
| `oplusboot.ko` | Oplus boot-mode and verified-boot provider | `9b010eb69c65a41cfdef449aa4253973a696674c528af540f9cdae3db861653a` |
| `oplus_project.ko` | Oplus project provider | `31b32dbcee195c93fa9be1110f1b10529775ec7f2fc80a7b3a236c5b370a7ac9` |
| `oplus_bsp_fw_update.ko` | Touch firmware-selection provider | `962288f052bda86e6595d291289ba3d95e60163394af2d8d2516664c302ccf9e` |
| `panel_event_notifier.ko` | QCOM panel-event API provider used by touch core | `43bf72b9f06e1ba22da1b6e22f3fc4ef28cd05fe67f6cb38bd69ed0951b7d668` |
| `fingerprint_spi.ko` | Goodix UFF SPI / optical-fingerprint bridge | `10169b3cbafddf2a4a893d7e8f3b08096bd135a1556a4d0388c193612ce82a5b` |
| `oplus_bsp_tp_custom.ko` | Oplus touch custom/project and firmware naming hooks | `481eaaf357d9d760025d5804eaffb3784682c9d399897c985e489c2e87575576` |
| `oplus_bsp_tp_comon.ko` | Oplus touch framework core | `e6d4cd957a7aaf1d5861277542aa6af0658bc88cabcf1e3f4d1a25b0700aa603` |
| `oplus_bsp_tp_syna_comnon.ko` | Synaptics common layer | `077a29466d103a3943a1c3b1e3bb8a51b29b2b9e2d37840738f344f02efe53fa` |
| `oplus_bsp_tp_tcm_oncell.ko` | S3908 Synaptics TCM on-cell driver | `0b18c8dc598c13416fafd1d3255da9a64a7bbc4a9fa4a378ae70f1c55b34e718` |
| `qpnp-power-on.ko` | PM8150 QPNP power-on / key input driver | `1d3a1ca6cf7d86cdffb0e805a43b98d39ac506000439797591965086c37bc0dc` |

The machine-readable manifest is [SHA256SUMS](SHA256SUMS). Full `modinfo -F vermagic` and `nm -u` output is in [module metadata](logs/module-metadata.txt) and [nm-u.txt](logs/nm-u.txt).

## Symbol closure and load order

All external-module MODPOST steps completed. The independent verifier checks every `nm -u` import against the pinned `/tmp/e5d9-v8-kernel-out/Module.symvers`, the staged modules' `Module.symvers`, and the exact-ABI base `device_info.ko` / `boot_mode.ko` reference tables. It parses each module's `__versions` section and requires an exact CRC match for every import. There are no missing imports or CRC mismatches; details are in [symbol-closure.txt](logs/symbol-closure.txt). The two base providers are byte-identical to the Stage 6 CPIO records and have the target vermagic.

The appended `modules.load` rows are:

```text
buildvariant.ko
oplusboot.ko
oplus_project.ko
oplus_bsp_fw_update.ko
panel_event_notifier.ko
fingerprint_spi.ko
oplus_bsp_tp_custom.ko
oplus_bsp_tp_comon.ko
oplus_bsp_tp_syna_comnon.ko
oplus_bsp_tp_tcm_oncell.ko
qpnp-power-on.ko
```

The appended `modules.dep` rows are:

```text
buildvariant.ko:
oplusboot.ko:
oplus_project.ko: buildvariant.ko oplusboot.ko smem.ko
oplus_bsp_fw_update.ko:
panel_event_notifier.ko:
fingerprint_spi.ko:
oplus_bsp_tp_custom.ko: oplus_project.ko
oplus_bsp_tp_comon.ko: boot_mode.ko device_info.ko fingerprint_spi.ko oplus_bsp_fw_update.ko oplus_bsp_tp_custom.ko oplusboot.ko panel_event_notifier.ko
oplus_bsp_tp_syna_comnon.ko: oplus_bsp_tp_comon.ko
oplus_bsp_tp_tcm_oncell.ko: oplus_bsp_tp_comon.ko oplus_bsp_tp_custom.ko oplus_bsp_tp_syna_comnon.ko
qpnp-power-on.ko:
```

`smem.ko` stays at its original `modules.load` position. `qpnp-smb5-main.ko` stays at original line 44, no existing module rows are reordered, and `fx3_battery_bringup.ko` remains absent.

The existing `modules.options` mechanism is used to pass the S3908 project match string:

```text
options oplus_bsp_tp_custom dsi_display0=synaptics-s3908,mdss_dsi_oplus20061_samsung_1440_3216
```

That value includes the IC string checked by `tp_judge_ic_match()` and the DTBO project commandline substring checked by `tp_judge_ic_match_commandline()`. The original Stage 6 options are preserved.

## Image and CPIO verification

- Output image: `boot.img`, SHA-256 `31acfa57cbefc4b92cb2bccf5cc5fff412bc87f49351dbeea6d61ffba7257fda` (100,196,352 bytes).
- Image kernel SHA-256 remains `94c4cc162a5891b9a116fdfd3e1af230874e5a6faccf829ff9a9ba0c6143ef53`; DTB remains `8f5378f8da963857d58a7c5ddf65acfb29fcc399015355915b617d354b45dfae`.
- The 140-byte bootconfig/footer is byte-identical, SHA-256 `87929f6a915f38953e0bccf23099acbce703c95e6d8981e7c6d7d7d2fa02a22c`. The boot header differs only in the ramdisk-size field.
- CPIO additions: 11 module records listed above, excluding the in-place `smem.ko` replacement.
- CPIO changed records: `lib/modules/5.15/modules.dep`, `modules.load`, `modules.options`, and `smem.ko`. No records were removed; all other existing raw CPIO records and member order are preserved.
- Full delta is in [CPIO-DELTA.txt](CPIO-DELTA.txt); the pinned-hash/readback transcript is [pack-verify.log](logs/pack-verify.log).

The verifier is reproducible with `./verify.sh`; the build recipe is `./build-modules.sh`. Scratch-only source/build adaptations are recorded in [source-deltas.patch](logs/source-deltas.patch), with full build logs under `logs/`.

## Scratch-only build adaptations

- Touch source was copied from the vendor v2 tree. Its external-module Makefiles and include paths were adjusted in `work/`; the touch core uses the QCOM panel-event branch because the pinned `.config` does not enable `CONFIG_QCOM_PANEL_EVENT_NOTIFIER` and the default build leaves `tp_suspend_work` unavailable.
- The QCOM `panel_event_notifier.c` provider was built from the pinned platform tree. The touch core was rebuilt with `CONFIG_QCOM_PANEL_EVENT_NOTIFIER=1` in scratch flags; no kernel config, Image, DTB, or original source tree was changed.
- The fingerprint REE SPI bridge was built as a standalone external module. Scratch compatibility edits use the 5.15 two-argument `access_ok(addr, size)`, move declarations before statements, remove one unused local, close an unterminated comment, and suppress two unused static helpers with `-Wno-unused-function`. Exact edits are in the source patch.
- The project provider uses the platform's GKI `oplus_project.c` variant and a minimal external-module Makefile. Supporting providers (`buildvariant`, `oplusboot`, `smem`, and firmware update) were built only to close the touch module's real symbol imports.
- The power-key module comes from the pinned `kernel_platform/msm-kernel/drivers/input/misc/qpnp-power-on.c` source with scratch-copied headers and a minimal external-module Makefile.
- The touch build emits a non-fatal LLD warning that `init_touchpanel_proc` has a 2304-byte stack frame (limit 2048); MODPOST and linking still pass. See [touchpanel-build.log](logs/touchpanel-build.log).

## Residual risks and blockers

- This is offline package/build proof only. No module was loaded on hardware, and no physical touch or power-key event was observed.
- The pinned Stage 6 `msm_drm.ko` has vermagic `5.15.197-g8b939bbf6d30-dirty` and does not import `panel_event_notification_trigger` (`logs/base-display-notifier.txt`). The touch stack and notifier provider close statically, but Stage 6's display binary does not prove it will dispatch the blank/unblank events expected by the QCOM touch notifier branch. Verify touch operation after a screen-off/on cycle before calling the stack runtime-ready.
- The firmware is intentionally not added. The selected S3908 project path derives `tp/20061/FW_S3908_SAMSUNG.img`; confirm that the device's existing vendor firmware search path supplies it. See `FIRST-BOOT-CHECKLIST.md`.
- The power-key source has an OF match table but no `modinfo` alias. It is explicitly included in `modules.load`, so it does not depend on modalias-based autoload.

