# v2.14 codec-registration pinpoint and clock-first test

One separately authorized temporary boot. Verify `boot.img` against
`boot.img.sha256` and run `./verify.sh` before touching the device. Confirm Find
X3 serial `7f95dee9` (PEDM00 / SM8250), active slot, and stock #155 recovery
path. Preserve every first capture.

## Two-step execution (same flow as v2.12/v2.13)

1. From stock boot, clear stale trigger files and pre-plant ONLY
   `/data/local/tmp/fx3_adsp_start` (`start\n`, atomic rename). Confirm
   `/data/local/tmp/fx3_populate_start` and `/data/local/tmp/fx3_bolero_release`
   are absent.
2. Temporarily boot `slice-combined-v2.14/boot.img` once. Confirm START was
   consumed, rproc running, 9 APR services bound, both channels up, and
   `audio_pd_up` / `apr_allow reason=remote-up` observed.
3. Submit POPULATE live once via atomic rename (no root needed), verify outer
   return `rc=0` + direct children + two fresh same-boot liveness samples, then
   create `/data/local/tmp/fx3_bolero_release` ONCE via atomic rename.
4. After observation or stock #155 recovery, immediately pull the 2 MiB
   `oplusreserve5` tail (offset 62 MiB) and parse with
   `slice-combined-v2.14/tools/parse_reserve5_v26.py`.

## Decision table (from 37-slot `FX3EVN01` durable events)

| Observed durable `FX3EVN01` boundary | Meaning / verdict |
| --- | --- |
| **Stops after Slot 24 (`phase_bolero_codec_reg_enter`), before Slot 32 (`phase_clock_first_request`)** | Fault inside `pm_runtime_get_sync(VA_MACRO)` (check Slot 30 `phase_bolero_audio_vote_enter`) or `bolero_clk_rsc_request_clock()` itself. |
| **Stops after Slot 33 (`phase_component_reg_pre`), before Slot 34 (`phase_soc_codec_probe_entry`)** | Fault inside `snd_soc_register_component()` before `bolero_soc_codec_probe` is entered (ASoC component registration / card bind / DAI registration). |
| **Stops after Slot 34 (`phase_soc_codec_probe_entry`), before Slot 35 (`phase_regmap_init_done`)** | Fault inside `dev_get_drvdata()` or `snd_soc_component_init_regmap(component, priv->regmap)`. |
| **Stops after Slot 35 (`phase_regmap_init_done`), before Slot 25 (`phase_bolero_ver_read_enter`)** | Fault inside the `priv->version` assignment block (`bolero-cdc.c:1209-1223`). |
| **Stops after Slot 25 (`phase_bolero_ver_read_enter`) or Slot 26..29 (`phase_macro_init_enter id=k`)** | Clock-first vote got past registration; fault is at VA-macro version read (`0x3370000`) or macro `k` init (`wsa` `0x3240000` if `k=2`). |
| **Survives through Slot 36 (`phase_component_reg_post rc=0`) and system remains serviceable** | The fault was a missing vote/clock before codec registration, and the clock-first change fixed it. Check `/proc/asound/cards`, `/proc/asound/pcm`, and `sys.boot_completed=1`. |
