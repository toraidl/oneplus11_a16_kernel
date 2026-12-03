# Audio DLKM merge report

Date: 2026-12-03  
Result: **reduced cohort builds cleanly: 24 loadable `.ko` files, zero final-run compiler errors, and zero final-run MODPOST undefined symbols.** Seven modules were explicitly dropped for 5.15 core/API gaps listed below. This is not a full unmodified 27+3-module cohort.

## Patch selection and overlap resolution

The read-only input scan found 56 patch files and 54 distinct target paths. The only overlaps are the two specified:

| Target | Selected | Discarded |
| --- | --- | --- |
| `asoc/kona.c` | `P1b/kona.c.patch` | `P1/11-kona.c.patch` |
| `asoc/codecs/wcd-dsp-mgr.c` | `P1b/wcd-dsp-mgr.c.patch` | `P1/10-wcd-dsp-mgr.c.patch` |

Applied all 54 effective target patches: 52 non-overlapping paths and the two P1b winners above. All other patches from P1, P1b, P2, P3, P4, and P5 were applied. The measured input has **52** non-overlapping paths, one more than the prompt's stated 51; no additional overlap was found. P1b contributes seven patch files plus its canonical shared-header input.

## Shared headers and compatibility work

Extended `port-shims/shared/` with the merged header set. P1b's canonical WCD DSP manager, codec port-type, and Bolero clock headers are retained in their source locations and target `include/` paths. P2 SH-01 provides the SoundWire ABI declaration; SH-02 and SH-03 remove obsolete 4.19 includes. The P5 regmap-SoundWire declaration is centralized in `include/soc/regmap-swr.h` and duplicate per-file declarations were removed from the merged source.

[`port-shims/shared/audio-qcom-compat.h`](port-shims/shared/audio-qcom-compat.h) consolidates P5 jack-bit and port-type compatibility plus P3/P4 hwdep, compress-codec, render-mode, and metadata constants. The old Type-C spelling is mapped only to the corresponding QTI enum. The unavailable generic `POWER_SUPPLY_PROP_TYPEC_MODE` was not defined. Stateful P4 PCM control helpers remain in their translation units; only complete, verified ABI constants were centralized.

## Build inputs and method

- Working source copy: `/tmp/opencode/port-merge`; origin audio-kernel tree was copied and left unchanged.
- Kernel tree: `/home/bruce/kernel_build/oneplus11_a16/kernel_platform/msm-kernel`, version `5.15.197`.
- Build setup follows [`probe.sh`](probe.sh) and uses its pinned v5 `vendor-out` inputs. Their hashes were verified and preserved: `.config` `1be9c51b559fc69d0110954ddebfc6e0996b2ea74f973a3754538c4d16212ec1`; `Module.symvers` `b728e000817dc26692a2a6f2dd69fbd8104a47e83cbbcd764f29a23dd79ea90f`.
- Compiler: clang-r450784e, clang 14.0.7. Architecture/build flags: `ARCH=arm64 LLVM=1 LLVM_IAS=1 CROSS_COMPILE=aarch64-linux-gnu- MODNAME=audio TARGET_BUILD_VARIANT=user KCFLAGS='-ferror-limit=0 -DOPLUS_ARCH_EXTENDS' -k -j10 --output-sync=target`.
- The audio Kbuild includes IPC/APR and the requested OPPO driver, AK4376, and TFA98xx-v6 sources. TFA's 5.15 Kbuild links its container, DSP, initialization, and SmartPA PM objects.
- The pinned probe `Module.symvers` does not contain all provider symbols required by the modules. [`kernel-module-support.symvers`](kernel-module-support.symvers) adds only 12 missing exports from the matching-config full kernel `out/kona-thinlto/dist/Module.symvers`; it does not replace the pinned file or override its entries. Both pinned and supplemental symbol tables were used via `KBUILD_EXTRA_SYMBOLS`.
- No 5.15 kernel-core source was changed. Integration adjustments in the scratch copy include making existing exported q6asm/SmartPA functions non-static, adapting WCD938x MICBIAS widgets and info-entry creation to the target ASoC API, and using explicit TFA companion objects.

## Explicitly dropped modules

| Module | Reason it cannot be made loadable within the 5.15-only scope | Acceptance impact |
| --- | --- | --- |
| `machine_dlkm` (Kona) | `kona.o` has an unresolved `snd_soc_card_change_online_state`; the symbol is absent from both the pinned and supplemental symbol tables. The donor path also relies on unsupported async DPCM behavior, different dynamic-backend mapping, and CPU-affine QoS behavior. | No Kona machine/card driver or its routing. |
| `mbhc_dlkm` | The target has no public 5.15 `POWER_SUPPLY_PROP_TYPEC_MODE` equivalent; Type-C mode is exposed through a private IIO interface. Defining a fake power-supply property would misrepresent the API. | No WCD MBHC headset/jack detection or analog USB-C headset handling. |
| `wcd938x_dlkm` | Requires `wcd_mbhc_*` exports from the dropped MBHC module. | No main WCD938x codec; the built slave module does not replace it. |
| `wcd9xxx_dlkm` | P1b DSP manager depends on `arch_setup_dma_ops`, which is not exported for modules by this target kernel. | No WCD DSP manager/WCD9XXX audio path. |
| `max98937_dlkm` | Calibration persistence uses `filp_open`, `kernel_read`, and `kernel_write`, which are not exported for modules by the pinned kernel. | No Max98937 driver/calibration persistence. |
| `platform_dlkm` | P3's `.delay_blk` callback has no target equivalent. P4's custom `'U'` PCM ioctls are rejected before component callbacks, and `SET_NEXT_TRACK` is absent from the target compress operations. | No donor QDSP6 PCM/compress frontend behaviors, including the affected delay, custom controls, and gapless path. |
| `native_dlkm` | Its effects handlers are provided by the dropped `platform_dlkm`; MODPOST confirms the dependency is unresolved without that module. | No native effects codec/handlers. |

The Kona check was run explicitly: `llvm-nm -u asoc/kona.o` reports `U snd_soc_card_change_online_state`, and a symbol-table search reports it absent from both inputs. No missing implementation was stubbed.

## Final build evidence and module inventory

The final clean build begins at `FINAL CLEAN BUILD AFTER SHARED-HEADER DEDUPLICATION` in [`MERGE-BUILD.log`](MERGE-BUILD.log). Its last build status is `final_clean_build_exit=0`; the final section contains one MODPOST pass, 24 module links, no compiler errors, and no `ERROR: modpost` / undefined-symbol reports. All 24 modules report this vermagic:

`5.15.197-g8b939bbf6d30-dirty SMP preempt mod_unload modversions aarch64`

Built module inventory (paths relative to `/tmp/opencode/port-merge`):

```text
asoc/codecs/bolero/bolero_cdc_dlkm.ko
asoc/codecs/bolero/rx_macro_dlkm.ko
asoc/codecs/bolero/tx_macro_dlkm.ko
asoc/codecs/bolero/va_macro_dlkm.ko
asoc/codecs/bolero/wsa_macro_dlkm.ko
asoc/codecs/hdmi_dlkm.ko
asoc/codecs/stub_dlkm.ko
asoc/codecs/wcd938x/wcd938x_slave_dlkm.ko
asoc/codecs/wcd_core_dlkm.ko
asoc/codecs/wsa881x_dlkm.ko
dsp/adsp_loader_dlkm.ko
dsp/q6_dlkm.ko
dsp/q6_notifier_dlkm.ko
dsp/q6_pdr_dlkm.ko
dsp/usf_dlkm.ko
ipc/apr_dlkm.ko
oppo/codecs/ak4376/ak4376_dlkm.ko
oppo/codecs/tfa98xx-v6/tfa98xx-v6_dlkm.ko
oppo/driver/audio_extend_dlkm.ko
soc/pinctrl_lpi_dlkm.ko
soc/pinctrl_wcd_dlkm.ko
soc/snd_event_dlkm.ko
soc/swr_ctrl_dlkm.ko
soc/swr_dlkm.ko
```

## Residual limits

This is compile, link, and MODPOST evidence only; no device boot, module insertion, audio routing, codec, headset, or playback behavior was exercised. The seven dropped modules and their acceptance impact remain as stated above. The complete log retains failed intermediate build attempts for diagnosis; the final clean section is the passing result. No commit, push, or phone operation was performed.
