# v2.13 staged Bolero + SoundWire discrimination test

One separately authorized temporary boot. Verify `boot.img` against
`boot.img.sha256` and run `./verify.sh` before touching the device. Confirm Find
X3 serial `7f95dee9` (PEDM00 / SM8250), active slot, and stock #155 recovery
path. Preserve every first capture.

## Two-step execution (same flow as v2.12)

1. From stock boot, clear stale trigger files and pre-plant ONLY
   `/data/local/tmp/fx3_adsp_start` (`start\n`, atomic rename). Confirm
   `/data/local/tmp/fx3_populate_start` and `/data/local/tmp/fx3_bolero_release`
   are absent.
2. Temporarily boot `slice-combined-v2.13/boot.img` once. Confirm START was
   consumed, rproc is running, 9 APR services bound, both channels up, and
   `audio_pd_up` / `apr_allow reason=remote-up` observed.
3. Submit POPULATE live once via atomic rename (no root needed):
   ```sh
   adb -s 7f95dee9 shell '
     set -e
     cat /proc/uptime
     printf "populate\n" > /data/local/tmp/.fx3_populate_start.tmp
     mv /data/local/tmp/.fx3_populate_start.tmp /data/local/tmp/fx3_populate_start
   '
   ```
4. Confirm outer return `rc=0` + direct children present + two consecutive
   fresh same-boot liveness samples (same `boot_id`, strictly increasing
   `/proc/uptime`), then create `/data/local/tmp/fx3_bolero_release` ONCE:
   ```sh
   adb -s 7f95dee9 shell '
     set -e
     cat /proc/uptime
     printf "release\n" > /data/local/tmp/.fx3_bolero_release.tmp
     mv /data/local/tmp/.fx3_bolero_release.tmp /data/local/tmp/fx3_bolero_release
   '
   ```
5. After observation or recovery via stock #155, immediately pull the 2 MiB
   `oplusreserve5` tail (offset 62 MiB) and parse with
   `slice-combined-v2.13/tools/parse_reserve5_v26.py`.

## Decision table (from 32-slot `FX3EVN01` durable events)

| Observed durable `FX3EVN01` state | Verdict | Next action |
| --- | --- | --- |
| **Slot 31 (`phase_swr_clk_guard`) present AND box stays serviceable** (all 4 macros `id=0..3` registered, `bolero_codec_reg_enter` completed) | **Rank #2 confirmed** (`swrm_clk_request` failed and the v2.13 guard prevented the unclocked `SWRM_COMP_HW_VERSION` read; fix is already in!) | Inspect `rc=` in slot 19/31 to fix why `swrm_clk_request` failed, and check `/proc/asound/cards`. |
| **Box stops right after Slot 24 (`phase_bolero_codec_reg_enter`)** (slot 25 absent) | Fault inside `snd_soc_register_component()` / `snd_soc_bind_card()` before `bolero_soc_codec_probe` version read | Inspect `bolero_soc_codec_probe` entry / card binding. |
| **Box stops right after Slot 25 (`phase_bolero_ver_read_enter`)** (slot 26 absent) | **Rank #1 confirmed at VA-macro AHB read** (`BOLERO_CDC_VA_TOP_CSR_CORE_ID_0` at `0x3370000`, `bolero-cdc.c:1185`) | Fix VA-macro clock/power-domain vote before `bolero_ahb_read_device()`. |
| **Box stops right after Slot 26..29 (`phase_macro_init_enter id=k`)** (slot `k+1` absent) | **Rank #1 confirmed at macro `k` AHB register init** (`k=0` TX, `1` RX, `2` WSA `0x3240000`, `3` VA) | Fix macro `k` clock/power-domain vote before `*_macro_init_reg()`. |
| **Box stops right after Slot 30 (`phase_bolero_audio_vote_enter`)** | **Rank #3 confirmed**: `lpass_audio_hw_vote` (`bolero-cdc.c:1464`) hung or faulted | Inspect `lpass_audio_hw_vote` clock provider / ADSP vote path. |
| **Box stops right after Slot 20 (`phase_swr_first_reg_access stage=enter`)** (slot 21 absent, slot 19 `rc=0`) | `swrm_clk_request` returned `0`, yet `swr_master_read(SWRM_COMP_HW_VERSION)` at `swr-mstr-ctrl.c:2907` hung the AHB bus | Inspect `swrm_clk_request` / `tx_macro_swrm_clock` / `swrm_core_vote_request` — clock reported success without un-gating SWRM AHB. |
| **All slots complete cleanly (`id=0..3`, `codec_reg`, `ver_read`, `macro_init 0..3`, `swr_first_reg_return`) AND box stays serviceable** | Bolero + SWR bring-up succeeded; check `/proc/asound/cards`, `/proc/asound/pcm`, and `sys.boot_completed=1`. | Proceed to ALSA/userspace audio verification. |
