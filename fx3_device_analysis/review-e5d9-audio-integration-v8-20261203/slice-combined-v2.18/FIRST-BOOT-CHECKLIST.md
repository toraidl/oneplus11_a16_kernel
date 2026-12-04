# v2.18 First-Boot Checklist (Sound Card Registration Gate)

## Pre-Run Checks

1. Verify `slice-combined-v2.18/SHA256SUMS` (`sha256sum --strict -c SHA256SUMS`).
2. Confirm `boot.img` SHA-256 is `251d282b5166733080989c1baf7daa010d6eb2b2c39e228d2d8a220e0b9c2e7c` (95,993,856 bytes).
3. Run the standard single-boot sequence (outer populate trigger → wait for `gate=armed` → touch `/data/local/tmp/fx3_bolero_release` → verify live audio card & capture `oplusreserve5.raw`).
4. Parse `oplusreserve5.raw` with `slice-combined-v2.18/tools/parse_reserve5_v26.py`.

## Success Criteria

After release, ALL of the following must hold:
1. **Sound card registered**: `/proc/asound/cards` lists `kona-mtp-snd-card`.
2. **Machine driver bound**: `/sys/bus/platform/devices/soc:qcom,msm-audio-apr:qcom,q6core-audio:sound/driver` points to `kona-asoc-snd` (and `/sys/bus/platform/drivers/kona-asoc-snd/` lists the bound `sound` device).
3. **APR bus bound**: `/sys/bus/aprbus/devices` has 9 bound APR devices.
4. **Android boot completes**: `getprop sys.boot_completed` rises to `1`.
5. **Durable slots confirm clean card bind**:
   - Slot `67`/`68`: `phase_kona_skip_link link=ext_disp` and `link=wcn_bt`
   - Slot `71`: `phase_kona_register_card_ok card=kona-mtp-snd-card`
   - Slot `73`: `phase_kona_probe_ok card=kona-mtp-snd-card`
   - Slots `34`/`35`/`25..29`: `bolero_soc_codec_probe` completed during card bind.

## On Failure

Report the exact failing line and step from durable slots `65..74` (and live `dmesg | grep FX3V211`):
- **Slot `72` (`phase_kona_probe_error`)**: gives exact `line=<L> step=<S> rc=<R>` inside `msm_asoc_machine_probe()`.
- **Slot `70` (`phase_kona_register_card_defer`) + Slot `74` (`phase_kona_defer_missing`)**: names the exact remaining missing codec or aux-dev component (`kind=codec|aux`, `link=...`, `node=...`/`name=...`, `pdev=0|1`).
- **Stops after slot `34`/`35`/`25..29` without slot `71`**: fault inside `bolero_soc_codec_probe()` or macro `init()` during card bind.
