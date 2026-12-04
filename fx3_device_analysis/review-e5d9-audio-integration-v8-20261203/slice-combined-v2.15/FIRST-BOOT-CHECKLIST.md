# v2.15 First-Boot Checklist & Decision Table

## Pre-Run Checks

1. Verify `slice-combined-v2.15/SHA256SUMS` (`sha256sum --strict -c SHA256SUMS`).
2. Confirm `boot.img` SHA-256 is `79f70b495e23d7d99fb9074a2b84ac4a0f897914988ff7bc0553e450d3011b43` (95,985,664 bytes).
3. Run the standard single-boot sequence (outer populate trigger -> wait for `gate=armed` -> touch `/data/local/tmp/fx3_bolero_release` -> observe & capture `oplusreserve5.raw`).
4. Parse `oplusreserve5.raw` with `slice-combined-v2.15/tools/parse_reserve5_v26.py`.

## Decision Table (from `durable_events` in `reserve5-v26-report.json`)

| Observed Durable-Slot Tail | Localization | Next Action |
|---|---|---|
| Stops after `phase_child_work_entry` (`37`/`39`/`41`) before first `phase_child_create` (`43`/`45`/`47`) | Fault inside that macro's `add_child_devices` worker before `platform_device_add()` (DT walk, `platform_device_alloc`, or `platform_device_add_data`). | Inspect that macro worker's setup path. |
| Stops after `phase_child_create` (`43`/`45`/`47`) before `phase_child_created` (`44`/`46`/`48`), with NO `phase_swrm_probe_enter` (`49`/`51`/`53`) | `platform_device_add()` for child `N` never returned and did not reach `swrm_probe()` (driver-core / device-add / bus lockup). Check slot `59` (`phase_child_work_stall`) and slot `23` (`phase_stall`). | Inspect device-add / pinctrl / resource binding for child `N`. |
| Stops after `phase_swrm_probe_enter` (`49`/`51`/`53`) before `phase_swrm_probe_exit` (`50`/`52`/`54`) | Fault inside `swrm_probe()` for that specific master (`tx_swr_ctrl`, `rx_swr_ctrl`, or `wsa_swr_ctrl`). For `wsa_swr_ctrl`, check slots `60..63` (`swr_clock_req` / `swr_first_reg_access`) and slot `31` (`phase_swr_clk_guard`). | Instrument or guard the failing step inside `swrm_probe()` for that master (e.g., `swrm_master_init` or `of_register_swr_devices` / `wsa881x` slaves). |
| Stops after `phase_wcd938x_probe_enter` (`55`) or `phase_wcd938x_bind_enter` (`57`) before matching exit (`56`/`58`) | Fault inside WCD938x codec probe (supplies/reset) or component bind (SWR slave regmap/IRQ). | Instrument `wcd938x_probe()` or `wcd938x_bind()` substeps. |
| All three `phase_child_work_return` (`38`/`40`/`42`), all three `phase_swrm_probe_exit` (`50`/`52`/`54`), and `phase_wcd938x_*_exit` (`56`/`58`) return cleanly, yet system still stops | Fault is downstream of child creation and SWR/WCD938x probe (ASoC card bind / `kona` machine driver / `bolero_soc_codec_probe` — check slots `34`/`35`/`25..29`). | Instrument `kona` machine driver & card bind next. |
