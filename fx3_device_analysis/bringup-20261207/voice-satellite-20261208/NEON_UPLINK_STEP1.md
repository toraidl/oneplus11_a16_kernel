# Find X3 Uplink Mute — Step 1 (`tinycap` & `bolero-cdc: -5`) Follow-Up Analysis

**Date:** 2026-12-08  
**Input:** Coordinator Step 1 test on `boot51` (`three-mic` + `MultiMedia1 Mixer TX_CDC_DMA_TX_3=1` + `tinycap -D 0 -d 0 -c 3 -r 48000 -b 16 -t 3` → `start error, Captured 0 frames`, plus `bolero-cdc: -5`, `msm_pcm_volume_ctl_get substream not found`, `msm_pcm_chmap_ctl_get`).

---

## 1. Verdict on `bolero-cdc: ASoC: error at soc_component_read_no_lock ...: -5`

**`bolero-cdc: -5` (`-EIO`) is a benign `tinymix` side-effect (red herring), NOT a codec power/clock/SoundWire/SPMI failure and NOT the cause of uplink mute.**

**Code-level proof:**
1. In [bolero-cdc.c:93-146](file:///tmp/opencode/audio16-src/asoc/codecs/bolero/bolero-cdc.c#L93-L146) (`__bolero_reg_read`) and [bolero-cdc-utils.c:43-88](file:///tmp/opencode/audio16-src/asoc/codecs/bolero/bolero-cdc-utils.c#L43-L88) (`regmap_bus_read`):
   - Any real clock/power failure logs `Failed to enable clock, ret:...` and `Codec read failed (%d), reg: 0x%x`. Neither was printed.
   - Instead, [soc_component_read_no_lock()](file:///home/bruce/kernel_build/.kernel-sources/e5-src/sound/soc/soc-component.c#L682-L702) calls `regmap_read(component->regmap, reg, &val)`.
   - When `tinymix` dumps all ~4,500 ALSA controls, controls backed by `SND_SOC_NOPM` (`-1`) or non-readable registers cause [bolero_is_readable_register()](file:///tmp/opencode/audio16-src/asoc/codecs/bolero/bolero-cdc-regmap.c#L741-L764) to return `false`, making `regmap_read()` immediately return `-EIO` (`-5`) **without touching hardware**.
2. **Confirmed by prior logs & live sysfs (read-only):**
   - The exact same burst of `bolero-cdc: -5` (~30× in 250 ms) already occurred in [sat-stageA-dmesg.txt:176780](file:///tmp/opencode/sat-stageA-dmesg.txt#L176780) (`1142.594s`) alongside `msm_pcm_volume_ctl_get substream not found` and `msm_pcm_chmap_ctl_get: substream ref_count:0 invalid` — all three are the exact signature of a full `tinymix` dump.
   - Live read-only sysfs on `boot51` confirmed:
     - `/sys/kernel/debug/regmap/soc:qcom,msm-audio-apr:qcom,q6core-audio:bolero-cdc` and `wcd938x-slave.d01170223-wcd938x_csr` both exist;
     - `bolero-codec`, `tx_macro`, and `qcom-lpi-pinctrl` are all bound;
     - LPI `pinmux-pins` 0–5 (`tx_swr_clk_data_pinctrl` / `rx_swr_clk_data_pinctrl`) are muxed (`func1`/`func2`).

---

## 2. Verdict on `FX3V220 phase_kona_dapm_route_fix` (Question 2)

**Do NOT disable `FX3V220` — it is required by Linux 5.15 ASoC.**

- In [kona.c:8452-8467](file:///tmp/opencode/audio16-src/asoc/kona.c#L8452-L8467):
  - 5.15 `snd_soc_dapm_add_path()` rejects `SND_SOC_DAPM_SUPPLY` as a sink with `-EINVAL`.
  - `FX3V220` reverses `Digital Mic* -> MIC BIAS*` into `MIC BIAS* (source) -> Digital Mic* (sink)`, which is the **correct** 5.15 DAPM supply direction so enabling `Digital Mic*` powers up `MIC BIAS*`.
  - Disabling `FX3V220` will make `snd_soc_register_card()` fail with `-EINVAL` (`-22`) and break all audio (including RX).

---

## 3. Why `tinycap -D 0 -d 0 -c 3 -r 48000 -b 16 -t 3` Returned `start error`

Without the exact `dmesg` lines from `tinycap` (not `tinymix`), the two most likely reasons `tinycap -c 3` failed to start on `MultiMedia1` (`-d 0`) are:
1. **3-channel (`-c 3`) raw `tinycap` on `MultiMedia1` without HAL `app_type` / channel map** — raw `tinycap` skips Audio HAL ACDB/app_type/chmap setup; testing **1-channel (`-c 1`)** on `dmic1`/`handset-mic` (`TX_CDC_DMA_TX_3 Channels = One`) or recording via **Android Audio HAL** (Voice Recorder / `AudioRecord`) avoids raw 3-ch ASM setup quirks.
2. **Incomplete manual mixer setup** — `three-mic` in [mixer_paths.xml](file:///home/bruce/coloros_port/build/portrom/images/odm/etc/mixer_paths.xml) has **13** controls (including `TX_AIF1_CAP Mixer DEC0/1/2` and `TX_DEC0/1/2 Volume`), plus `TX_CDC_DMA_TX_3 SampleRate = KHZ_48`, `TX_CDC_DMA_TX_3 Format = S16_LE`, and `MultiMedia1 Mixer TX_CDC_DMA_TX_3 = 1` (a `BOOL 2` control).

---

## 4. Next-Round Commands & Pass/Fail Criteria (Zero Kernel Changes Yet)

> Note: `192.168.144.247:5555` went briefly `offline` during WiFi sleep; run once adb is awake.

### A. Pure Read-Only DAPM / Regmap / LPI Inspection (Baseline)
```bash
# 1) Verify DAPM graph wiring for Digital Mic1/3/4 -> TX DMIC1/3/4 -> TX_AIF1_CAP & MIC BIAS1/3/4
adb -s 192.168.144.247:5555 shell 'su -c "
for f in \"Digital Mic1\" \"Digital Mic3\" \"Digital Mic4\"; do
  echo === \$f ===; cat \"/sys/kernel/debug/asoc/kona-mtp-snd-card/dapm/\$f\" 2>/dev/null
done
for f in \"TX DMIC1\" \"TX DMIC3\" \"TX DMIC4\" \"TX_AIF1_CAP\"; do
  echo === \$f ===; cat \"/sys/kernel/debug/asoc/kona-mtp-snd-card/soc:qcom,msm-audio-apr:qcom,q6core-audio:bolero-cdc/dapm/\$f\" 2>/dev/null
done
"'

# 2) Check bolero runtime PM & regmap cache state
adb -s 192.168.144.247:5555 shell 'su -c "
cat /sys/devices/platform/soc/soc:qcom,msm-audio-apr/soc:qcom,msm-audio-apr:qcom,q6core-audio/soc:qcom,msm-audio-apr:qcom,q6core-audio:bolero-cdc/power/runtime_status
cat /sys/kernel/debug/regmap/soc:qcom,msm-audio-apr:qcom,q6core-audio:bolero-cdc/cache_only
"'
```

**Pass/Fail for A:**
- **PASS:** `Digital Mic1/3/4` shows `in "MIC BIAS1/3/4"` AND `out "TX DMIC1/3/4"` (continuous DAPM path).
- **FAIL:** If `Digital Mic1/3/4` has **no** `out` link to `TX DMIC1/3/4` (or `MIC BIAS1/3/4` is missing from `in`), then `msm_dmic_event()` (`cdc_dmic*_pinctrl` active) and `MIC BIAS` will **never** power up during capture/call → **root cause found in `kona.c` / DT `qcom,audio-routing`!**

### B. Clean 1-Channel `tinycap` + Exact Kernel Error Capture (No `tinymix` dump in between!)
```bash
# Clear or mark dmesg, set minimal 1-mic path (DMIC1 -> DEC0 -> TX_CDC_DMA_TX_3 -> MultiMedia1), capture 3s
adb -s 192.168.144.247:5555 shell 'su -c "
dmesg -C
tinymix \"TX_CDC_DMA_TX_3 Channels\" \"One\"
tinymix \"TX_CDC_DMA_TX_3 SampleRate\" \"KHZ_48\"
tinymix \"TX_CDC_DMA_TX_3 Format\" \"S16_LE\"
tinymix \"TX_AIF1_CAP Mixer DEC0\" 1
tinymix \"TX DEC0 MUX\" \"MSM_DMIC\"
tinymix \"TX DMIC MUX0\" \"DMIC1\"
tinymix \"TX_DEC0 Volume\" 84
tinymix \"MultiMedia1 Mixer TX_CDC_DMA_TX_3\" 1
tinycap /data/local/tmp/mic1.wav -D 0 -d 0 -c 1 -r 48000 -b 16 -t 3 &
CAP_PID=\$!
sleep 1
echo === LPI PINMUX DURING CAPTURE ===
cat /sys/kernel/debug/pinctrl/*lpi*/pinmux-pins 2>/dev/null
echo === DAPM DURING CAPTURE ===
head -n 3 /sys/kernel/debug/asoc/kona-mtp-snd-card/dapm/\"Digital Mic1\" \
  /sys/kernel/debug/asoc/kona-mtp-snd-card/soc:qcom,msm-audio-apr:qcom,q6core-audio:bolero-cdc/dapm/\"TX DMIC1\" \
  /sys/kernel/debug/asoc/kona-mtp-snd-card/soc:qcom,msm-audio-apr:qcom,q6core-audio:bolero-cdc/dapm/\"TX_AIF1_CAP\" 2>/dev/null
wait \$CAP_PID
ls -l /data/local/tmp/mic1.wav
echo === DMESG FROM TINYCAP ===
dmesg | grep -vE \"FX3E5BV|FX3E5C9|FX3E5BP|FX3_KGSL|rd_ptr_irq|oplus_panel_cmd_print|KernelSU:\" | tail -n 80
"'
```

### C. Decision Matrix (Points Directly to the Exact 5.15 Component)

| Observation in Step B | Root Cause | Minimal Fix Target |
|---|---|---|
| `mic1.wav` > 44 B and has **non-zero voice PCM** (RMS > 0) | Local DMIC + `tx_macro` + `bolero` + `lpi_pinctrl` are **100% healthy**! `tinycap -c 3` failed only on 3-ch raw ASM. | Move immediately to **in-call** `tinymix` + `rmnet_data1` TX counter (Phase 2 of [NEON_UPLINK_ANALYSIS.md](file:///home/bruce/kernel_build/fx3_device_analysis/bringup-20261207/voice-satellite-20261208/NEON_UPLINK_ANALYSIS.md)). |
| `mic1.wav` > 44 B but **all zeros** + LPI pins 6–13 stay `MUX UNCLAIMED` | `msm_dmic_event()` in `kona.c` never ran (DAPM link missing) or `cdc_dmic01_pinctrl` active state failed. | Fix `qcom,audio-routing` / `msm_dmic_event()` in `kona.c` (`machine_dlkm.ko`) or `pinctrl_lpi_dlkm.ko`. |
| `mic1.wav` > 44 B, **all zeros**, LPI pins ARE active DMIC, `Digital Mic1` is `On` | DMIC clock (`bolero_dmic_clk_enable`) or `tx_macro` unmute/SWR/MIC BIAS failed. | Inspect `bolero_dmic_clk_enable()` in `bolero_cdc_dlkm.ko` and `wcd938x` `MIC BIAS1` regulator. |
| `mic1.wav` still fails `start error` (44 B) | Exact kernel error will now be printed cleanly in `DMESG FROM TINYCAP` (no `tinymix` spam) — look for `q6asm_open_read`, `msm_pcm_routing`, `afe_port_start`, or `ASoC: dpcm`. | Fix the exact failing driver reported in that dmesg snippet. |
