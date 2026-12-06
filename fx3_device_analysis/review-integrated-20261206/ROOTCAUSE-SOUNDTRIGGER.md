# SoundTrigger boot loop -- root cause and fix state

Date: 2026-12-06. Coordinator: DeepSeek V4.1 Flash. Device: PEDM00 (7f95dee9),
recovered to stock 4.19 #155 after each run.

## Confirmed chain

1. The integrated ramdisk gates ADSP start, APR populate and Bolero release
   behind three one-shot files in `/data/local/tmp`:
   `fx3_adsp_start`, `fx3_populate_start`, `fx3_bolero_release`.
   The integrated `fx3-stage4-probe` was inherited from the charging image and
   did **not** plant them. The planting fix already existed in
   `review-touch-geni-20261205/soundtrigger-fix` but was never integrated.
2. With ADSP not started, the vendor soundtrigger HAL cannot initialise
   (`getProperties_2_3` returns -19). The framework's
   `SoundTriggerMiddlewareService.onStart` retries the HAL attach, the main
   thread never returns to the looper, and Watchdog kills system_server;
   `sys.boot_completed` is never set.
3. Fixed the planting gap: rebuilt `fx3-stage4-probe` from
   `review-charging-20261205/impl/tools/stage4-probe.c` plus
   `plant_audio_triggers()` (atomic `.tmp`+rename, `/dev` sentinel once per
   boot). Binary `c5c3fdbc...`; image `91749406...`. On the next boot the
   sentinel appeared and all three triggers were consumed: ADSP start, APR
   populate and Bolero release executed.
4. The card still did not register. `wcd938x-slave.d01170224` (SoundWire
   slave) never enumerates; `wcd938x_slave_bind` retries
   `swr_get_logical_dev_num` only briefly, then returns `-EPROBE_DEFER`, and
   `snd_soc_register_card` defers forever. `/proc/asound/cards` stays empty
   and the same SoundTrigger retry loop kills system_server.
5. Restored the gated v2.20 audio modules: bolero, q6 and adsp_loader were
   recovered from the Git-hosted v2.20 source tree (`fx3-phase.c`,
   `fx3_populate_gate`), rebuilt against the pinned vmlinux (`e301aa12`),
   ABI-verified (vermagic exact, `module_layout 0x0222dd63`). Image
   `1ea03ab7...`. The q6 populate monitor and the bolero release child in the
   integrated ramdisk drive the gates exactly as in v2.21; the card still
   does not register because the SWR slave does not enumerate.
6. Ruled out:
   - DT: the audio subtree of the integrated DTB (891934a4 + stock dtbo.0)
     is byte-identical to the known-good 8f5378f8 + dtbo.0 audio subtree.
   - Kernel config: the audio/SWR/PM/clock/regulator options match the v2.21
     kernel.
   - Kernel binary: a diagnostic image with the v2.21 kernel `94c4cc16` plus
     the integrated ramdisk and gated modules (`57df9e14...`) also fails to
     register the card.
7. The v2.21 hardware run (kernel `94c4cc16`, stage13 ramdisk, triggers
   planted on stock before boot) did register the card at 12.1 s and bound
   both slaves `d01170223`/`d01170224`
   (`slice-combined-v2.21/run1/parsed/reserve5-v26-log.txt`). The remaining
   difference is therefore the ramdisk: v2.21 `init` + `fx3-drm-test-v221`
   with pre-boot trigger planting, versus the integrated charging `init` +
   base `fx3-drm-test` with probe planting.

## Artifacts

| Image | SHA-256 | Contents |
|---|---|---|
| `impl-fix/boot-integrated-2-pedm00-5.15.img` | `91749406...` | integrated + trigger-planting probe |
| `impl-gated/boot-integrated-3-pedm00-5.15.img` | `1ea03ab7...` | above + gated bolero/q6/adsp |
| `impl-gated/boot-diag-94c4cc16.img` | `57df9e14...` | v2.21 kernel + integrated ramdisk/DTB |

Probe: `impl/tools/stage4-probe-integrated.c`, binary `c5c3fdbc...`.
Gated modules: bolero `f69b061c...`, q6 `d42d59c1...`, adsp_loader `7103088c...`.

## Next step

Rebuild the v2.21 ramdisk pair (`init` + `fx3-drm-test-v221`, both recoverable
from Git like the modules), carry over the charging/gauge changes, plant the
three triggers on stock before boot, and boot that on the integrated kernel.
If `kona-mtp-snd-card` registers and both SWR slaves bind, the ramdisk
difference is confirmed; then port the charging changes onto the v2.21 init
and repack. If it still fails, the slave bind needs a bounded retry across
SWR master resume (`wcd938x_slave_bind` only retries 100 us x N).

Do not treat the mock/zero-module HAL or a patched framework as the fix; both
hide the audio-card failure rather than resolving it.

## CONFIRMED FIX (2026-12-06, live capture by Antigravity Neon 4 Medium)

The earlier "DT ruled out" conclusion compared only the audio subtree. The real
cause is outside it, under `/soc/pinctrl@f000000/`:

- The DTB repack decodes with `dtc -s` (alphabetical sort) and recompiles the
  sorted text. That moved `config` before `mux` in `wcd938x_reset_active` and
  `wcd938x_reset_sleep`.
- Both `mux` nodes carry `function = "func2"`, which does not exist in
  pinctrl-kona for gpio32. `create_pinctrl()` keeps only the last map entry's
  return value, so with `mux` last `devm_pinctrl_get()` returned `-EINVAL`,
  `soc:msm_cdc_pinctrl@32` never probed, and the codec stayed in hardware reset.
- Fix: set `function = "gpio"` in both `.../wcd938x_reset_{active,sleep}/mux`
  nodes (gpio32's valid function) and allowlist the two updates. No kernel,
  module or framework change.
- Verified on image `93c50214...`: `msm-cdc-pinctrl` bound, `gpio32 out high`,
  `kona-mtp-snd-card` registered, `sys.boot_completed=1` at ~130 s, no
  SoundTrigger `-19`/Watchdog. Details:
  `review-soundtrigger-neon4-20261206/CONFIRMED-FIX.md`.
