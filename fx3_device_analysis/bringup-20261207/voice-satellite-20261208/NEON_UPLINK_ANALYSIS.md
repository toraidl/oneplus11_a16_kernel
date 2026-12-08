# Find X3 (PEDM00 / SM8250 / 5.15.197) Voice Call Uplink Mute Analysis

**Date:** 2026-12-08  
**Scope:** Root-cause ranking, read-only diagnostic plan, and minimal fix directions for `call51` (IMS VoNR `CALL_ACTIVE`, downlink audio working, uplink completely silent after `mhi_dev_satellite.ko` bring-up).  
**Evidence reviewed (host-side, read-only):**
- [satellite-bringup-success.txt](file:///home/bruce/kernel_build/fx3_device_analysis/bringup-20261207/voice-satellite-20261208/evidence/satellite-bringup-success.txt)
- [call51-success-ul-silent.txt](file:///home/bruce/kernel_build/fx3_device_analysis/bringup-20261207/voice-satellite-20261208/evidence/call51-success-ul-silent.txt)
- [call51-sat-logcat.txt](file:///tmp/opencode/call51-sat-logcat.txt) (69,084 lines)
- [sat-stageA-dmesg.txt](file:///tmp/opencode/sat-stageA-dmesg.txt) (216,370 lines; call window `731.9s–761s`)
- [mixer_paths.xml](file:///home/bruce/coloros_port/build/portrom/images/odm/etc/mixer_paths.xml) (`three-mic`, `handset-mic`, `voicemmode1-call`)
- [mhi_satellite_upstream.c](file:///home/bruce/kernel_build/fx3_device_analysis/bringup-20261207/voice-satellite-20261208/mhi_satellite_upstream.c)
- [0002-mhi-pci-generic-sdx55m-0306.patch](file:///home/bruce/kernel_build/fx3_device_analysis/bringup-20261207/modem-fix/patches/0002-mhi-pci-generic-sdx55m-0306.patch) & [mhi0.dts](file:///home/bruce/kernel_build/fx3_device_analysis/bringup-20261207/modem-fix/work/mhi0.dts)
- [kona.c](file:///tmp/opencode/audio16-src/asoc/kona.c), [tx-macro.c](file:///tmp/opencode/audio16-src/asoc/codecs/bolero/tx-macro.c), [q6voice.c](file:///tmp/opencode/audio16-src/dsp/q6voice.c)
- [slot4.bin](file:///tmp/opencode/fx3-boot50-fail/slot4.bin) (boot-time `lpi_pinctrl` / `cdc_dmic*` / `tx_macro` / `kona` probe trace)

---

## 1. Executive Summary & Layer Ranking (by Evidence Strength)

In `call51`, the **control plane** for both RX and TX completed without fatal errors:
- Audio HAL selected RX `(25: voice-handset, acdb 7)` and TX `(264: three-mic, acdb 41)`, applied `three-mic` and `voicemmode1-call`, sent VocProc calibration (`ACDB -> Sent VocProc Cal!`), and returned `voice_start_usecase: exit: status(0)` ([call51-sat-logcat.txt](file:///tmp/opencode/call51-sat-logcat.txt#L29956-L30180)).
- Kernel AFE started TX port `0xb037` (`TX_CDC_DMA_TX_3`, topology `0x112fb`, `48 kHz`, `578 us`) and RX port `0x1004` (`TERT_MI2S_RX`, topology `0x112fc`), both returning `rc=0` on `AFE_PORT_CMD_DEVICE_START` (`0x100e5`) ([sat-stageA-dmesg.txt](file:///tmp/opencode/sat-stageA-dmesg.txt#L50818-L50914)).
- Q6 Voice APR (`MVM` svc=9, `CVS` svc=10, `CVP` svc=11) created the session (`0x13169`), registered device config (`0x11371`) and static cal (`0x13079`), started voice (`0x11190`), and issued 3× `VSS_IVOLUME_CMD_MUTE_V2` (`0x1138b`) — all `rc=0` ([sat-stageA-dmesg.txt](file:///tmp/opencode/sat-stageA-dmesg.txt#L50961-L51257)). The only CVP error (`cmd=0x112c2 returned error=0x9`) is harmless `ADSP_EALREADY` on RX volume step.
- MHI satellite started **both** `chan 50` (`ADSP_0`, outbound ADSP→MDM) and `chan 51` (`ADSP_1`, inbound MDM→ADSP) with `rc=0` ([sat-stageA-dmesg.txt](file:///tmp/opencode/sat-stageA-dmesg.txt#L49441-L49484)), eliminating `401 CODE_MEDIA_INIT_FAILED` and enabling downlink audio.

| Rank | Candidate Layer | Likelihood | Key Evidence For / Against |
|---|---|---|---|
| **1** | **(b)+(e) Hardware / LPI DMIC capture path (`TX_CDC_DMA_TX_3` ← `tx_macro` ← `DMIC1/3/4` ← `lpi_pinctrl` / `MIC BIAS1/3/4` / DAPM)** | **Highest** | All Find X3 internal mic paths (`three-mic`, `handset-mic`, `speaker-mic`) in [mixer_paths.xml](file:///home/bruce/coloros_port/build/portrom/images/odm/etc/mixer_paths.xml) use **MSM LPI DMICs** (`DMIC1`, `DMIC3`, `DMIC4` via `TX DEC0/1/2`). There is **no record** that LPI DMIC capture (`tinycap` / Voice Recorder) has ever produced non-zero PCM on 5.15. At boot, `kona.c` applies `FX3V220 phase_kona_dapm_route_fix` (reversing 19 `Digital Mic* <-> MIC BIAS*` routes). If DMIC clock (`bolero_dmic_clk_enable`), LPI pin active mux (`cdc_dmic01/23/45_pinctrl`), or `MIC BIAS1/3/4` fails to power up during capture, AFE `0xb037` opens cleanly (`ret 0`) and feeds **all-zero PCM** into CVP. |
| **2** | **(b) `VoiceMMode1_Tx` mixer state, `TX_CDC_DMA_TX_3 Channels` overwrite (`1` vs `3`), or `Voice Tx Mute` stuck ON** | **Medium-High** | No `tinymix` dump was captured *during* `call51`. In [call51-sat-logcat.txt](file:///tmp/opencode/call51-sat-logcat.txt#L29986-L29991), `platform_set_codec_backend_cfg` sets `backend_idx 8 (three-mic)` to **`channels 1`** right before `Apply path: three-mic` sets `TX_CDC_DMA_TX_3 Channels = Three`; then at `21:19:03.950` ([L30790](file:///tmp/opencode/call51-sat-logcat.txt#L30790)), `select_devices(voicemmode1-call)` runs a **second time** after `voice_start_usecase` exits. Also `0x1138b` (`VSS_IVOLUME_CMD_MUTE_V2`) payload bytes are truncated past byte 20 in `FX3E5BV glink_tx_data`, so `Voice Tx Mute` / `Voice Tx Device Mute` and `VoiceMMode1_Tx Mixer TX_CDC_DMA_TX_3_MMode1` (`BOOL 2`) must be verified live. |
| **3** | **(c) MHI satellite (`50/51` vs `70/71`, `.dir = DMA_FROM_DEVICE`)** | **Medium-Low** | **70/71 is unlikely to be the missing UL voice channel** (see §2): in MHI, `50` (even) is OUT (ADSP→MDM) and `51` (odd) is IN (MDM→ADSP). Both `50` and `51` were started (`rc=0`), and bidirectional control over `50/51` was already required to clear `401 MEDIA_INIT_FAILED` and establish downlink audio. Still worth a secondary check if local `tinycap` and in-call `tinymix` both pass. |
| **4** | **(a) `three-mic` / ACDB 41 TX topology mismatch** | **Low** | `ACDB-LOADER` loaded `rx=7, tx=41` VocProc static/dynamic/stream cal and AFE TX topology `0x112fb` (`ret 0`), and `q6voice` got `rc=0` on all CVP/CVS/MVM setup commands. The `ACDB AFE returned = -19` / `send_afe_cal_type ... ret -22` warning is **symmetric** — it occurs identically on working RX (`acdb 7`, `0x1004`). Only relevant if `TX_CDC_DMA_TX_3 Channels` mismatches `three-mic` (`1` vs `3` ch) inside CVP. |
| **5** | **(d) Modem / IMS UL RTP not sent (independent of ADSP)** | **Lowest** | `call51` negotiated `audioDirection=3` (`SEND_RECEIVE`), `audioQuality=2` (`AMR-WB`), `NR (20)`, `CALL_ACTIVE`, and `ims-rtp-daemon` handled `msg_id : 70` cleanly. Easy to rule out in 1 second via `rmnet_data1` TX packet delta during the next call. |

---

## 2. Deep Dive: MHI Satellite Channels 50/51 vs 70/71 (Question 4)

1. **Why ADSP only started 50 and 51 (and never 70/71):**
   - Look at [mhi_satellite_upstream.c](file:///home/bruce/kernel_build/fx3_device_analysis/bringup-20261207/voice-satellite-20261208/mhi_satellite_upstream.c#L836-L855): the host `HELLO` event only sends `(bar0_base=0x64300000, er_base=4, num_er=1)` plus `M0` and `AMSS` state events. It does **not** advertise a channel mask.
   - ADSP firmware is the sole initiator of `IOMMU_MAP`, `CTXT_UPDATE` (`ECA`/`CCA`), and `START_CHAN`. On SM8250 + SDX55M, **50 (`ADSP_0`, even = OUT / ADSP→MDM) and 51 (`ADSP_1`, odd = IN / MDM→ADSP)** form the primary bidirectional ADSP↔MDM MHI satellite pair (IPCR/QMI + voice packets). **70/71 (`ADSP_2/ADSP_3`)** is a secondary optional pair (e.g., DIAG / secondary client) that ADSP does not open unless a client on ADSP requests it; notably, ADSP did **not** send `CCA:70/71` or `START 70/71` during `call51` (`731.9s–761s`) either.
   - Because `401 CODE_MEDIA_INIT_FAILED` disappeared and downlink audio worked, **channel 50 (ADSP→MDM) is already passing outbound traffic** (ADSP must send outbound registration/setup to SDX55M on chan 50 before SDX55M opens the voice media session).
2. **One minor config discrepancy to keep in mind (not expected to block UL, but worth noting):**
   - In [0002-mhi-pci-generic-sdx55m-0306.patch](file:///home/bruce/kernel_build/fx3_device_analysis/bringup-20261207/modem-fix/patches/0002-mhi-pci-generic-sdx55m-0306.patch#L248-L294), `ADSP_0..3` (50/51/70/71) are all declared `.dir = DMA_FROM_DEVICE`, whereas stock [mhi0.dts](file:///home/bruce/kernel_build/fx3_device_analysis/bringup-20261207/modem-fix/work/mhi0.dts#L413-L431) uses `mhi,chan-dir = <0x00>` (`DMA_BIDIRECTIONAL`).
   - Because `.offload_channel = true`, [mhi_prepare_channel()](file:///home/bruce/kernel_build/.kernel-sources/e5-src/drivers/bus/mhi/host/main.c#L1469-L1479) skips `mhi_init_chan_ctxt()` and uses the `mhi_generic_ctxt` (`len=44`) written directly by `fx3_sat_device_configure()` into `ctxt->chan_ctxt[50/51]`, then sends `MHI_CH_STATE_TYPE_START`. So `.dir = DMA_FROM_DEVICE` did **not** prevent `START 50` from succeeding (`rc=0`).
   - You do **not** need to force ADSP to start 70/71. Only revisit MHI if **Step A (local `tinycap`) and Step B (in-call `tinymix` + APR)** both pass cleanly.

---

## 3. Exact Diagnostic Plan for Next Controlled Test (Read-Only + Non-Destructive `tinycap`)

### Phase 1 — **5-second Local Mic Isolation (OUTSIDE any call, splits HW vs Voice/Modem in 1 shot)**

Run on Find X3 (`192.168.144.247:5555`) while speaking near the bottom mic (and tapping the mic hole):

```bash
# 1) Check LPI pinctrl / DMIC pin state and DAPM widgets (pure read-only)
adb -s 192.168.144.247:5555 shell 'su -c "
ls -l /sys/bus/platform/drivers/qcom-lpi-pinctrl/ /sys/bus/platform/drivers/msm-cdc-pinctrl/
cat /sys/kernel/debug/pinctrl/*lpi*/pinmux-pins 2>/dev/null | head -n 40
"'

# 2) Non-destructive 3-second local capture via Android AudioRecord / tinycap (if available)
#    (Uses standard AudioRecord via Voice Recorder app OR tinycap on PCM 0 after setting handset-mic)
#    Pure read-only check of whether AudioFlinger / mic works at all:
#    Record 3s in Voice Recorder app (or check RMS of recorded file), OR if testing raw ALSA:
adb -s 192.168.144.247:5555 shell 'su -c "which tinycap tinymix; ls -l /proc/asound/card0/"'
```

**Phase 1 Pass / Fail Criteria:**
- **FAIL (all-zero WAV / flat waveform in Voice Recorder or `tinycap`):** The bug is **100% local DMIC / `tx_macro` / `lpi_pinctrl` / `MIC BIAS` / `kona` DAPM** — do **not** debug MHI or modem! Jump straight to §4 Fix Direction A.
- **PASS (clear voice recorded locally):** DMIC hardware, LPI pinctrl, `MIC BIAS1/3/4`, and `tx_macro` are **proven healthy**. Proceed to Phase 2 (in-call read-only snapshot).

---

### Phase 2 — **In-Call Read-Only Snapshot (Run DURING an active VoNR call, while speaking)**

Run **during** an active call (`CALL_ACTIVE`, before hanging up):

```bash
# 1) Capture ALL critical TX / DMIC / Voice / Mute mixer controls (read-only)
adb -s 192.168.144.247:5555 shell 'su -c "tinymix" | grep -E \
  "VoiceMMode1_Tx Mixer TX_CDC_DMA_TX_3_MMode1|TERT_MI2S_RX_Voice Mixer VoiceMMode1|TX_CDC_DMA_TX_3 (Channels|SampleRate|Format)|TX_AIF1_CAP Mixer DEC[0-2]|TX DEC[0-2] MUX|TX DMIC MUX[0-2]|TX_DEC[0-2] Volume|Voice Tx (Mute|Device Mute)|Voice Rx Device Mute|DMIC.*Switch"'

# 2) Check live DAPM power state of TX DMIC / MIC BIAS / TX_AIF1_CAP during the call (read-only)
adb -s 192.168.144.247:5555 shell 'su -c "
grep -H . /sys/kernel/debug/asoc/*/dapm/\"Digital Mic\"* /sys/kernel/debug/asoc/*/dapm/\"TX DMIC\"* /sys/kernel/debug/asoc/*/dapm/\"MIC BIAS\"* /sys/kernel/debug/asoc/*/dapm/\"TX_AIF1_CAP\"* /sys/kernel/debug/asoc/*/dapm/\"TX_DEC\"* 2>/dev/null
cat /sys/kernel/debug/pinctrl/*lpi*/pinmux-pins 2>/dev/null | grep -i dmic
"'

# 3) Check IMS rmnet_data1 TX/RX packet counters twice, 5 seconds apart during active call (read-only)
adb -s 192.168.144.247:5555 shell 'su -c "
ip -s link show rmnet_data1; sleep 5; ip -s link show rmnet_data1
"'
```

And capture filtered `dmesg` + `logcat` around the call window:

```bash
# 4) Kernel dmesg filter (APR voice/AFE opcodes, CVP/CVS/MVM errors, tx_macro/bolero/dmic, mhi_sat)
adb -s 192.168.144.247:5555 shell 'su -c "dmesg" | grep -E \
  "__afe_port_start|afe_send_|0xb037|qdsp_cvp|qdsp_cvs|qdsp_mvm|voice_send_|0x1138b|0x11190|0x13169|tx_macro|bolero|dmic|lpi|mhi_sat"'

# 5) Logcat filter (audio HAL, ACDB, mute, IMS RTP)
adb -s 192.168.144.247:5555 logcat -d -s \
  audio_hw_primary:V voice:V voice_extn:V msm8974_platform:V ACDB-LOADER:V audio_route:V OPLUS_VOICE_RX_MUTE:V \
  | grep -E "voicemmode1|three-mic|handset-mic|TX_CDC_DMA|mute|MUTE|acdb|channel|status|Error|Failed"
```

### Phase 2 Pass / Fail Decision Table

| Check | Expected (PASS) | Failure Signature (FAIL) | Next Action |
|---|---|---|---|
| **1a. `VoiceMMode1_Tx Mixer TX_CDC_DMA_TX_3_MMode1`** | `On On` (or at least `On`) | `Off Off` | Voice TX BE route not enabled or torn down by 2nd `select_devices`; check `audio_route` / `msm-pcm-routing`. |
| **1b. `TX_CDC_DMA_TX_3 Channels`** | `Three` (matches `three-mic` / ACDB 41) | `One` or `Two` | `platform_set_codec_backend_cfg` (`channels 1`) overwrote `three-mic` (`Three`); see §4 Fix Direction B. |
| **1c. `TX_AIF1_CAP Mixer DEC0/1/2` & `TX DMIC MUX0/1/2` & `TX_DEC0/1/2 Volume`** | `On`, `DMIC1/DMIC3/DMIC4`, `84` | Any `Off` / `ZERO` / `0` | `three-mic` mixer path not applied or clobbered. |
| **1d. `Voice Tx Mute` / `Voice Tx Device Mute`** | `0` (unmuted) or `-1 -1 -1` (unset) | `1` (muted!) | HAL or Telecom/OPLUS muted TX stream (`0x1138b` sent `mute_flag=1`). |
| **2a. DAPM `Digital Mic1/3/4`, `TX DMIC1/3/4`, `MIC BIAS1/3/4`, `TX_AIF1_CAP`** | All **`On`** during call | Any **`Off`** (esp. `MIC BIAS1/3/4` or `Digital Mic1/3/4`!) | **Smoking gun:** DAPM supply/route graph broken (check `FX3V220 phase_kona_dapm_route_fix` in `kona.c`!). |
| **2b. `lpi` `pinmux-pins` (DMIC CLK/DATA)** | Active DMIC function (`dmic1/2/3_clk/data`) | `gpio` / unclaimed / sleep | `msm_dmic_event()` didn't fire or `cdc_dmic*_pinctrl` active state not applied. |
| **3. `rmnet_data1` TX packets over 5 s** | TX increases by ~150–250 pkts (50 pps AMR-WB, or ~25–35 pps SID if DTX/silence!) | **0 TX packets** while RX increases by ~250 pkts | Modem/IMS UL RTP blocked (check `ims-rtp-daemon` / QMI voice); note: if TX increases by ~30 pkts (SID frames every 160 ms), modem IS sending DTX silence because ADSP/CVP fed it zeros! |
| **4. `dmesg` APR / Q6Voice** | `0xb037` started `ret 0`, `0x11190` `rc=0`, no new `cvp/cvs/mvm` errors | `cvp`/`cvs`/`mvm` error on TX opcodes | Inspect exact failing opcode in `q6voice.c`. |

> **Pro tip on Check 3 (`rmnet_data1` TX packet rate):** AMR-WB with DTX sends **50 packets/sec** (~250 pkts / 5 s) when speech is present, and **~6.25 SID packets/sec** (~31 pkts / 5 s) when the microphone input is pure digital silence! That single 5-second counter check distinguishes **"Modem sending DTX silence because ADSP gets zeros"** (~30 TX pkts / 5 s) from **"Modem not transmitting UL RTP at all"** (0 TX pkts / 5 s).

---

## 4. Minimal Fix Directions (Plan First — No Device Edits Yet)

- **Fix Direction A (if Phase 1 fails OR Phase 2a/2b shows `Digital Mic*` / `MIC BIAS*` / `lpi` pins `Off`):**
  1. Audit `FX3V220 phase_kona_dapm_route_fix` in [kona.c](file:///tmp/opencode/audio16-src/asoc/kona.c) and the Find X3 DT `qcom,audio-routing` entries connecting `TX DMIC1/3/4` ← `Digital Mic1/3/4` ← `MIC BIAS1/3/4`: confirm that `TX_AIF1_CAP` pulls `Digital Mic1/3/4` (`msm_dmic_event` → `cdc_dmic01/23/45_pinctrl` active) and `MIC BIAS1/3/4` ON.
  2. Check `bolero_dmic_clk_enable()` in `bolero-cdc.c` and `tx_macro_enable_dmic()` in [tx-macro.c](file:///tmp/opencode/audio16-src/asoc/codecs/bolero/tx-macro.c#L943-L957) to verify DMIC clock dividers and LPI GPIO muxing actually toggle.
  3. Rebuild only the affected audio DLKM (`machine_dlkm.ko` / `tx_macro_dlkm.ko` / `bolero_cdc_dlkm.ko`) into boot ramdisk `/lib/modules/5.15/`.

- **Fix Direction B (if Phase 1 passes, Phase 2a/2b are `On`, and Phase 2-1b shows `TX_CDC_DMA_TX_3 Channels = One` or `three-mic` mismatch):**
  - Test whether `audio_platform_info.xml` / `mixer_paths.xml` (`three-mic` vs `handset-mic`) has a channel-count mismatch between `platform_set_codec_backend_cfg` (`channels 1`) and `three-mic` (`Three`), or temporarily test routing voice TX to 1-mic (`handset-mic`) to verify whether 3-mic ACDB 41 / CVP beamforming is dropping UL when only 1 channel is active.

- **Fix Direction C (if Phase 1 passes AND all Phase 2 mixer/DAPM/LPI checks are `On`, yet `rmnet_data1` TX shows only 0 or SID-only packets):**
  - Instrument `0x1138b` (`VSS_IVOLUME_CMD_MUTE_V2`) payload in `q6voice.c` (log `direction`, `mute_flag`) to rule out an unexpected TX mute, and inspect MHI satellite channel `50` (`ADSP_0`) context/ring pointers (`rp`/`wp`) and `.dir = DMA_TO_DEVICE` (or `DMA_BIDIRECTIONAL`) in `0002-mhi-pci-generic-sdx55m-0306.patch`.
