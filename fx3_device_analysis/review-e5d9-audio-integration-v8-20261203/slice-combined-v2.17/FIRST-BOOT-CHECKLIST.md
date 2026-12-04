# v2.17 First-Boot Checklist (Functional Audio Card Gate)

## Pre-Run Checks

1. Verify `slice-combined-v2.17/SHA256SUMS` (`sha256sum --strict -c SHA256SUMS`).
2. Confirm `boot.img` SHA-256 is `134b2005bf9b768efaa7a62b34e56639045bcbc432e627a9f0fc1ec9cf7c98f7` (95,989,760 bytes).
3. Run the standard single-boot sequence:
   - Outer APR populate trigger → confirm `gate=armed`
   - Touch `/data/local/tmp/fx3_bolero_release` → observe post-release stability & capture `oplusreserve5.raw`
4. Parse `oplusreserve5.raw` with `slice-combined-v2.17/tools/parse_reserve5_v26.py`.

## Functional Success Criteria

After release, ALL of the following must hold:
1. **System stays serviceable**: `adb` remains responsive continuously after release (no bus hang, no unexpected reboot).
2. **WSA SWR skip & clean child completion** in `FX3EVN01`:
   - Slot `64`: `phase_child_create_skipped name=wsa_swr_ctrl id=wsa reason=wsa-max-devs-0`
   - Slot `42`: `phase_child_work_return id=wsa rc=0 children=0`
   - Slot `50`: `phase_swrm_probe_exit dev=tx_swr_ctrl rc=0` and slot `38`: `phase_child_work_return id=tx rc=0`
   - Slot `52`: `phase_swrm_probe_exit dev=rx_swr_ctrl rc=0` and slot `40`: `phase_child_work_return id=rx rc=0`
   - Slots `56`/`58`: `phase_wcd938x_probe_exit rc=0` and `phase_wcd938x_bind_exit rc=0`
3. **Sound card registered**: `/proc/asound/cards` lists the `kona` sound card (`kona-mtp-snd-card`).
4. **APR bus bound**: `/sys/bus/aprbus/devices` shows all 9 bound APR devices.
5. **Android boot completes**: `getprop sys.boot_completed` returns `1`.

## On Failure

Report the last populated durable event slot (`durable_events` sorted by `seq` from `reserve5-v26-report.json`):
- If slot `64` (`phase_child_create_skipped_wsa`) is absent and slot `47`/`53` (`wsa_swr_ctrl`) fired → check `/sys/module/wsa_macro_dlkm/parameters/fx3_wsa_swr` and DT property lookup.
- If slots `64`, `42`, `38`, `40`, `50`, `52`, `58` all completed cleanly, check slots `34` (`phase_soc_codec_probe_entry`), `35` (`phase_regmap_init_done`), `25` (`phase_bolero_ver_read_enter`), `26..29` (`phase_macro_init_enter id=0..3`) to pinpoint whether card bind stopped inside `bolero_soc_codec_probe()` or inside `kona` machine driver probe.
