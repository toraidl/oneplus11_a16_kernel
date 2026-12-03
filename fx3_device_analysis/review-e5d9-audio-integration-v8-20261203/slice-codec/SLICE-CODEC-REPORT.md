# WCD938x / MBHC link slice report

**Date:** 2026-12-04  
**Scope:** offline source, DT, and module-link validation for the pinned Kona/PEDM00 slice. No phone, commit, or push was used.

## Result

All ten WCD938x imports that blocked module linking now have real providers. The five MBHC functions link from `mbhc_dlkm`; the three class-H functions and two calibration functions link from `wcd_core_dlkm`. The source reuses the OEM implementations already present in the read-only 4.19 audio tree. No stubs or guessed calibration values were added.

The 5.15 core does not provide ABI-equivalent `wcd_mbhc_*`, `wcd_cls_h_*`, or `wcdcal_*` functions. Generic ASoC jack reporting is not a replacement for Qualcomm MBHC's impedance, IRQ, and calibration behavior. The class-H and calibration providers therefore retain the OEM implementation and are built in the target core-v2 module.

The NXP stereo lookup now checks both component and DAI names through 5.15's exported `snd_soc_find_dai_with_mutex()`, and only selects the stereo link when both endpoint DAIs are present. The PEDM00 effective DT values match the names constructed by the TFA98xx and ASoC naming code.

## Proposal decisions and shared compatibility

- **Adopted:** the canonical codec port-type binding and Qualcomm MBHC jack-bit ABI staged by P5. The jack values are the stock 4.19 values and match the target ABI evidence; no values were guessed.
- **Superseded:** P5's tentative Type-C power-supply compatibility path. The target has no `POWER_SUPPLY_PROP_TYPEC_MODE`, but it exposes Type-C mode as the SMB5 IIO channel `usb_typec_mode`. MBHC now consumes that channel using 5.15 IIO APIs. FSA4480 notifier events use `TYPEC_ACCESSORY_*`, a different enum from the SMB5 QTI mode enum, and the callback now compares the correct event values.
- **Extended in place:** `port-shims/shared/audio-qcom-compat.h` now defines the shared SMB5 IIO channel name and documents the Type-C source. The provider code includes the shared header for the existing hwdep ABI value; the duplicate local codec-hwdep definition was removed. The canonical `sound/wcd-dsp-mgr.h` and `qcom,bolero-clk-rsc.h` remain shared and were not forked.

## Import-by-import resolution

| WCD938x import | 5.15 core equivalent | Provider in this slice | Result |
| --- | --- | --- | --- |
| `wcd_mbhc_init` | None; generic ASoC jack setup lacks Qualcomm MBHC init/config behavior | `wcd-mbhc-v2.c` → `mbhc_dlkm` | Export present; strict MODPOST resolved it |
| `wcd_mbhc_deinit` | None | `wcd-mbhc-v2.c` → `mbhc_dlkm` | Export present; strict MODPOST resolved it |
| `wcd_mbhc_start` | None | `wcd-mbhc-v2.c` → `mbhc_dlkm` | Export present; strict MODPOST resolved it |
| `wcd_mbhc_stop` | None | `wcd-mbhc-v2.c` → `mbhc_dlkm` | Export present; strict MODPOST resolved it |
| `wcd_mbhc_get_impedance` | None | `wcd-mbhc-v2.c` / MBHC implementation → `mbhc_dlkm` | Export present; strict MODPOST resolved it |
| `wcd_cls_h_init` | None; class-H sequencing is codec-specific | OEM `wcd-clsh.c` → `wcd_core_dlkm` | Export present; strict MODPOST resolved it |
| `wcd_cls_h_fsm` | None | OEM `wcd-clsh.c` → `wcd_core_dlkm` | Export present; strict MODPOST resolved it |
| `wcd_clsh_set_hph_mode` | None | OEM `wcd-clsh.c` → `wcd_core_dlkm` | Export present; strict MODPOST resolved it |
| `wcdcal_get_fw_cal` | No WCD calibration provider in the target core | OEM `wcdcal-hwdep.c` → `wcd_core_dlkm` | Export present; strict MODPOST resolved it |
| `wcd_cal_create_hwdep` | Generic hwdep core exists, but not this WCD calibration ABI | OEM `wcdcal-hwdep.c` → `wcd_core_dlkm` | Export present; strict MODPOST resolved it |

The 5.15 kernel does provide the primitives used by the port: `snd_soc_jack_report()`, `iio_read_channel_processed()`, and `devm_of_iio_channel_get_by_name()`. It does not provide the ten Qualcomm symbols or the removed Type-C power-supply property. The compatibility layer preserves the existing Qualcomm jack and hwdep numeric ABI.

## MBHC, Type-C, and power safety

The SMB5 IIO binding assigns `PSY_IIO_TYPEC_MODE` index `0x01`; the target SMB5 provider exports the channel as `usb_typec_mode`, and its processed value is the `QTI_POWER_SUPPLY_TYPEC_*` mode enum. The Kona sound node now declares that consumer channel and enables `oplus,mbhc-use-usbc-detect`. The delayed initial read runs 50 ms after notifier registration so an already-connected audio adapter is detected. Missing channel acquisition aborts MBHC initialization when this feature is enabled. A later failed sample is logged and leaves the current detection state unchanged; an unknown mode does not trigger insertion. The code does not guess a mode. If the Oplus enable property is absent, the existing MBHC behavior remains disabled.

The compatibility jack bits are the legacy ABI values `SND_JACK_OC_HPHL=0x0040`, `SND_JACK_OC_HPHR=0x0080`, `SND_JACK_UNSUPPORTED=0x0100`, and `SND_JACK_MICROPHONE2=0x0200`; `SND_JACK_ANC_HEADPHONE` is the OR of the standard headphone, microphone, and microphone2 bits. These are copied from the read-only 4.19 header and retained because 5.15 lacks the added Qualcomm definitions.

The FSA4480 callback now treats `TYPEC_ACCESSORY_AUDIO` and `TYPEC_ACCESSORY_NONE` as notifier events. It no longer compares those event values against the SMB5 power-supply mode enum. The target tree's FSA notifier provider and touchscreen `switch_headset_state` export are included as real external symbol inputs for the strict module check; neither is stubbed.

Class-H uses the existing OEM state machine (`wcd-clsh.c`, byte-identical to the read-only origin). Initialization starts at `WCD_CLSH_STATE_IDLE`, interpolation modes are `CLS_NONE`, and buck/flyback user counts are zero. Valid PRE_DAC transitions perform the existing ordered enable sequence; POST_PA transitions restore normal/default mode and disable the supplies. Existing 100 µs and 500 µs hardware delays are retained. The change adds no voltage setpoint, no forced class-H mode at init, and no no-op provider. This is static sequencing evidence, not a physical overvoltage measurement.

Calibration uses the OEM firmware/calibration path and codec hwdep ABI. No zero-filled substitute or invented calibration default was introduced. `SNDRV_HWDEP_IFACE_AUDIO_CODEC` comes from the canonical shared header and retains the legacy value immediately after the target's hwdep interface range.

## PEDM00 NXP stereo lookup

The effective tree has `i2c2 = /soc/i2c@884000`, with TFA98xx nodes at `0x34` and `0x35`. Its OEM selectors are:

| Channel | I2C node | Component name | DAI name |
| --- | --- | --- | --- |
| Left (`tfa_channel = 0`) | `tfa98xx@35` | `tfa98xx.2-0035` | `tfa98xx-aif-2-35` |
| Right (`tfa_channel = 1`) | `tfa98xx@34` | `tfa98xx.2-0034` | `tfa98xx-aif-2-34` |

The TFA driver appends bus and address to the DAI name; target ASoC's I2C component naming produces the component strings above. The target 5.15 `snd_soc_find_dai_with_mutex()` compares both component name and DAI name. The new helper checks each pair, and the stereo replacement requires both checks to succeed. The four-device path likewise requires all four endpoints. This verifies the lookup inputs and matching semantics against PEDM00 DT data; it does not claim the DAIs were registered at runtime.

## Kona registration re-proof

The effective DT plus the unchanged preprocessed Kona link tables were re-audited with the v8 link checker after adding the IIO properties: 103 active links, all referenced phandles enabled, eight listen FE links retained, and 89 DT routes (87 after the existing WSA-route filter). The NXP selector values remained the two stereo endpoints listed above.

The Kona source remains byte-identical to the v8 machine slice and calls `snd_soc_register_card()` at `asoc/kona.c:8841`. The rebuilt `machine_dlkm.ko` passed strict MODPOST with the WCD938x peer interface inputs. This proves the offline path reaches the registration call with the patched provider set and the effective link topology; it does not prove a runtime card-registration return value or sound output.

## Build and DT verification

The strict builds used the scratch copy `/tmp/opencode/port-codec/`, Android Clang `r450784e` 14.0.7, `-Werror`, and the pinned v8 `.config` / `Module.symvers` hashes recorded in [verification.txt](verification.txt). Strict MODPOST completed with no undefined-symbol errors for:

1. `wcd_core_dlkm.ko` and `mbhc_dlkm.ko`;
2. `wcd938x_dlkm.ko` and its slave module;
3. `machine_dlkm.ko`.

`wcd-mbhc-v2.o`, `wcd-mbhc-adc.o`, `wcdcal-hwdep.o`, and `audio_extend_drv.o` were compiled under `-Werror`. All ten exports appear in the provider `Module.symvers`; module hashes and the exact `fdtget` output are recorded in [verification.txt](verification.txt).

The broader aggregate audio build still reports unrelated imports outside this slice (including `get_boot_mode`, `qcom_dump`, PDR helpers, and `msm_gpio_mpm_wake_set`). The strict results above are for the requested WCD938x, MBHC/core provider, and Kona machine modules; they do not claim that every module in the broader audio tree is closed.

## Mixer and route status; first-boot check

The offline check establishes DT selectors and link resolution inputs. It does not verify TFA DSP firmware readiness, mixer-control values, DAPM power transitions, actual stereo playback, or acoustic left/right orientation.

For the first PEDM00 boot with the final modules and DT:

1. Capture `adb shell 'cat /proc/asound/cards; cat /proc/asound/pcm'` and `adb shell 'dmesg | grep -Ei "Sound card .*registered|tfa98xx|wcd938x|mbhc|ASoC.*(failed|no backend|DAPM)"'`. Confirm the Kona card registers and both TFA components appear without DAI/DAPM errors.
2. Capture the mixer state with `adb shell 'tinymix -D <card-number>'`. Identify the stock speaker playback path and its gain control; use the stock low-gain setting before playback.
3. Prepare a stereo 48 kHz/16-bit WAV with a 523 Hz, 5%-full-scale left-only tone, silence, then a 659 Hz, 5%-full-scale right-only tone. Push it to `/data/local/tmp/nxp-stereo-lr.wav`, then run `adb shell 'tinyplay /data/local/tmp/nxp-stereo-lr.wav -D <card-number> -d <speaker-pcm-number>'`, selecting the card and speaker PCM from step 1. Confirm the left-only segment comes from the `0x35` / channel-0 speaker and the right-only segment from the `0x34` / channel-1 speaker. Save `tinymix`, dmesg, and the audible result with that boot's evidence.

The test file is deliberately low amplitude; the mixer must still be set to the documented low-gain path before playback. Headset insertion/removal and USB-C analog audio detection need a separate physical check after the speaker path passes.
