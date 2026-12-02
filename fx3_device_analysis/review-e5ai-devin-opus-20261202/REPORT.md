# E5ai review: why the E5ag repeat hard-hung, and what to change next

Scope: read-only analysis of E5ag run 1 (`e4f-e5ag-run-20261202T062216Z`, clean) and the repeat run (`e4f-e5ag-run-20261202T063009Z`, hard hang). Both used image `b480129913d7d59645eb674da8daac1b6058aa1409166171b42c5b5d0fa5ea8e`. Nothing was flashed, booted or pushed. The only build was an offline NDK compile of the helper sources in this directory.

Abbreviations:
- `S` = `fx3_device_analysis/review-e5t-dsi-build-20261202/src/display-drivers/msm`, the vendor SDE/DSI source of the running `msm_drm.ko`.
- `R1` and `R2` = the two run directories above.

## Summary

1. **Hang (proximate cause).** In R2 the B page flip hit a command-mode frame-done timeout, and the vendor driver then took its **fatal debug path**. It ran a full SDE register and debug-bus dump, and the next statement is `SDE_DBG_DUMP(0x0, "panic")`. This build has `panic_on_err=1` and no user-space HW-recovery listener (no HWC). The log stops inside this path, 26 ms after the debug-bus dump began. R1 reached the same failure state but never entered this path, because of two timing outcomes (details below). This explains why one run survived and the other did not.
2. **Trigger (both runs).** After frame A the encoder enters idle power collapse after about 72 ms. The B commit then restarts the DSI clocks. While doing so the v4 PHY enable finds the DSI0 PLL still running and **asserts PLL core reset**. The external `mdss_pll` driver still thinks the PLL is on (`pll_on`) and prepared, so `clk_set_rate` and prepare are no-ops. The pixel RCG then cannot latch its update (`rcg didn't update its configuration`), and the link has no clock. The most likely reason the PLL stayed prepared across idle is the ACK **clock hold_state**: dispcc's `sync_state` is still pending, so it holds a prepare/enable on the boot-enabled `disp_cc_mdss_pclk0_clk` and its parents. The vendor `mdss_pll` design expects the VCO to be unprepared at the first idle power collapse.
3. **First-frame underflow (A).** The helper forced 1080x2412@120 while the PLL was still in the splash handoff state. In that state `vco_7nm_set_rate()` returns 0 without reprogramming (`if (rsc->pll_on) return 0`). Unless the splash mode already runs at 825.6 Mbps/lane, the link stays at the bootloader rate while MDP timing changes. This fits the 2x/7x DSI FIFO underflows. The splash mode itself was never logged, so this part is still a hypothesis.
4. **ESD worker race: refuted for the RCG fault.** The RCG WARN stack is the `crtc_commit:126` kthread in **both** runs, not the status worker. The ESD logic matters only because the commit thread calls it inside the timeout handler, where it decides between panic and no panic.

## Timeline reconciliation

All times are kernel seconds. Printk and `ktime_get()` timestamps in the dump line differ by a few ms (different clock bases).

| Step | R1 (survived) | R2 (hung) |
|---|---|---|
| Helper start, route, `initial_crtc fb=0 mode_valid=1` | 3.20 | about 3.4 |
| A `SETCRTC` 1080x2412@120, `clk_rate=825600000` [R1 3136](/home/bruce/kernel_build/fx3_device_analysis/e4f-e5ag-run-20261202T062216Z/oplusreserve5-post.img.parsed/reserve5-log.txt:3136) | 3.264–3.407 | about 3.62 |
| DSI FIFO underflow during A | 2x, 3.283/3.286 [R1](/home/bruce/kernel_build/fx3_device_analysis/e4f-e5ag-run-20261202T062216Z/oplusreserve5-post.img.parsed/reserve5-log.txt:3142) | 7x, 3.623–3.627 |
| A's WR_PTR never arrives; the commit thread runs the ESD read, which fails and is rescued by the GPIO-TE fallback, so A "completes" | 3.386 [R1](/home/bruce/kernel_build/fx3_device_analysis/e4f-e5ag-run-20261202T062216Z/oplusreserve5-post.img.parsed/reserve5-log.txt:3320) | (not captured) |
| Idle power collapse (no log line; implied by the next row) | about 3.5 | about 3.7 |
| B `PAGE_FLIP` | 5.907 | 6.257 [R2](/home/bruce/kernel_build/fx3_device_analysis/e4f-e5ag-run-20261202T063009Z/live-dmesg.txt:604) |
| `PLL turned on before configuring PHY` (commit thread) | 5.9227 [R1](/home/bruce/kernel_build/fx3_device_analysis/e4f-e5ag-run-20261202T062216Z/oplusreserve5-post.img.parsed/reserve5-log.txt:4861) | 6.2578 [R2](/home/bruce/kernel_build/fx3_device_analysis/e4f-e5ag-run-20261202T063009Z/live-dmesg.txt:606) |
| pclk0 RCG WARN, stack `sde_kms_commit → resource_control → dsi_link_hs_clk_start → clk_set_rate` | 5.924 [R1](/home/bruce/kernel_build/fx3_device_analysis/e4f-e5ag-run-20261202T062216Z/oplusreserve5-post.img.parsed/reserve5-log.txt:4878) | 6.259 [R2](/home/bruce/kernel_build/fx3_device_analysis/e4f-e5ag-run-20261202T063009Z/live-dmesg.txt:623) |
| WR_PTR wait times out; **`get_start_state(ctl)`** decides the branch | CTL start clear → ESD path (6.19–6.24) → OK via TE fallback → retire fence signalled | CTL start still pending → `wr_ptr_irq wait failed` 6.364 [R2](/home/bruce/kernel_build/fx3_device_analysis/e4f-e5ag-run-20261202T063009Z/live-dmesg.txt:682) → `wait_for_idle` |
| Flip event | 6.249 cookie OK [R1](/home/bruce/kernel_build/fx3_device_analysis/e4f-e5ag-run-20261202T062216Z/oplusreserve5-post.img.parsed/reserve5-log.txt:5014) | none |
| Frame-done timeout handler → `sde_connector_esd_status()` | not entered | ESD read fails 6.668–6.674; GPIO-TE fallback **passes**, so status is "alive" [R2](/home/bruce/kernel_build/fx3_device_analysis/e4f-e5ag-run-20261202T063009Z/live-dmesg.txt:879) |
| `kickoff timed out ctl 0 koff_cnt 1` → `SDE_DBG_DUMP(ALL)` | — | 6.708; reg dump 6.6945–6.7211; VBIF `xin halt` 6.773 [R2](/home/bruce/kernel_build/fx3_device_analysis/e4f-e5ag-run-20261202T063009Z/live-dmesg.txt:945) |
| Next statement: `SDE_DBG_DUMP(0x0,"panic")` | — | log ends (reserve5 last record 6.799; host `dmesg` ran at 6.804) |
| ESD worker (first check about A + 5 s) | 8.49–8.73: read fails with no TE fallback → `esd_recovery_pending=1`, `PANEL_DEAD` [R1](/home/bruce/kernel_build/fx3_device_analysis/e4f-e5ag-run-20261202T062216Z/oplusreserve5-post.img.parsed/reserve5-log.txt:6909) | never reached |
| Cleanup commit on fd close | 9.71 wr_ptr fail → frame-done timeout → `ESD recovery already pending` → **skips dump/panic** [R1](/home/bruce/kernel_build/fx3_device_analysis/e4f-e5ag-run-20261202T062216Z/oplusreserve5-post.img.parsed/reserve5-log.txt:6976) | — |

Notes:
- **R2's live dmesg ends at 6.8 s because it was captured at 6.804.** Its last line is the `dmesg` command's own audit record. The hang happened after that capture: the next unbounded `adb shell` (live-drm) never returned.
- `reg-dump logging time` appears **only** in R2 among all saved E5 runs. No other run entered the dump path.

R1 survived because of two timing outcomes:
- (a) At B's WR_PTR timeout CTL_START had cleared, so the ESD shortcut signalled the fence.
- (b) The cleanup commit's frame-done timeout came after the ESD worker had already set `esd_recovery_pending`, and that flag makes `sde_connector_esd_status()` return `-ETIMEDOUT` before the dump.

R2 lost (a) on the very first B commit.

## Q1: ranked candidates for the R2 hard hang

| Rank | Candidate | Verdict and evidence | Discriminator |
|---|---|---|---|
| 1 | **SDE fatal debug path**: `_sde_encoder_phys_cmd_handle_framedone_timeout` runs `SDE_DBG_DUMP(SDE_DBG_BUILT_IN_ALL)`, then `SDE_DBG_DUMP(0x0,"panic")` | **Supported.** Code: [dump](/home/bruce/kernel_build/fx3_device_analysis/review-e5t-dsi-build-20261202/src/display-drivers/msm/sde/sde_encoder_phys_cmd.c:691), [panic call](/home/bruce/kernel_build/fx3_device_analysis/review-e5t-dsi-build-20261202/src/display-drivers/msm/sde/sde_encoder_phys_cmd.c:704), [`panic(name)`](/home/bruce/kernel_build/fx3_device_analysis/review-e5t-dsi-build-20261202/src/display-drivers/msm/sde_dbg.c:1370), `DEFAULT_PANIC 1` (sde_dbg.c:28). Boot log: `evtlog_status: enable:11, panic:1` (R1 reserve5:2843). The panic is skipped only if a recovery listener exists (none without HWC) or ESD reports dead. ESD reported alive because of the GPIO-TE fallback in [dsi_display.c:1310](/home/bruce/kernel_build/fx3_device_analysis/review-e5t-dsi-build-20261202/src/display-drivers/msm/dsi/dsi_display.c:1310). The log stops inside the dump; only R2 has the dump. | With the E5ai guard (evtlog `enable=0`, `panic=0`), the hang must not recur when the same timeout appears. Absence of `reg-dump logging` proves the guard worked. |
| 1a | Terminal step inside rank 1: `panic()` runs but restart never completes | Possible. `CONFIG_PANIC_TIMEOUT=-1`, `reboot=panic_warm`, `qcom-scm download_mode=0`. A completed panic should reset, but the phone stayed USB-enumerated. Panic notifiers (`qcom_va_minidump`, SDE minidump notifier) or the warm-reset PSCI path could wedge. | A `debug-bus logging time` line would mean the dump finished and the wedge is at or after `panic()`. Not resolvable from R2 (lines after 6.799 were never persisted). |
| 1b | Terminal step inside rank 1: CPU wedged on an MMIO read during the DSI/VBIF debug-bus dump of a block whose link clock is dead | Possible. The dump started at 6.773 (VBIF) and the DSI debug bus is next. An unclocked AHB read can stall a core indefinitely. There is no watchdog (`CONFIG_QCOM_WDT` unset, no msm watchdog module). | Same guard removes both 1a and 1b. Distinguishing them needs pstore/ramoops, which is currently empty. |
| 2 | B flip / RCG timing (idle-exit clock restart) | **Trigger, not the hang.** It creates the dead link that causes the WR_PTR and frame-done timeouts. R1 lived about 90 s in this same state. | B1 inside the idle window should show no `PLL turned on`/RCG WARN; B2 after idle should show both. See TEST-PLAN. |
| 3 | 7x vs 2x FIFO underflow | Secondary. It worsens A's state and may change whether CTL_START is still pending at B, but the hang starts at B. | Count underflows with A at the splash mode. |
| 4 | ESD status worker racing a commit | **Refuted for the RCG fault and for the hang.** In R2 the worker never ran (due about A + 5 s ≈ 8.6 s). Both WARN stacks are `crtc_commit:126`. In R1 the worker's `esd_recovery_pending` is what *prevented* a panic. | — |
| 5 | Clock/RCG handshake deadlock | Refuted. `update_config` returned `-EBUSY` after 500 µs, and the commit thread continued (wr_ptr at 6.36, ESD at 6.67, dump at 6.69–6.77). | — |
| 6 | DRM modeset/commit lock deadlock | Refuted as the primary cause. It would block only DRM clients; `adbd` and the shell do not take DRM locks. | — |
| 7 | Interrupt storm | No evidence. FX3SEL heartbeat IRQ counts at 6.38/6.64 s are normal (≤ about 430 per 250 ms per CPU). | `/proc/interrupts` deltas (E5ai snapshots). |

**Why adb shell and reboot died, not just the display.** A panic stops all CPUs (`smp_send_stop`). A bus-stalled MMIO load also wedges its CPU while holding the `sde_dbg` mutex, the encoder `rc_lock`, the connector lock and the panel lock; RCU and workqueues then stall. Either way `adbd` can no longer be scheduled, so no shell spawns and the reboot request is never processed. The DWC3 controller keeps the USB link up without the CPU and the host sees no disconnect, so `adb get-state` keeps reporting `device`. No hardware watchdog driver is loaded and the soft-lockup detector is non-panicking, so nothing resets the SoC. A manual force reset was required.

## Q2: root cause of the first-frame underflow and the pclk0 RCG timeout

### RCG timeout (both runs, also E5af at 8.68 s)

1. After A, the encoder enters `SDE_ENC_RC_STATE_IDLE` after `IDLE_POWERCOLLAPSE_DURATION` (72 ms) and drops its DSI clock vote ([sde_encoder.c:2296](/home/bruce/kernel_build/fx3_device_analysis/review-e5t-dsi-build-20261202/src/display-drivers/msm/sde/sde_encoder.c:2296)). The DSI pre-clock-off callback calls `dsi_display_phy_idle_off` ([dsi_display.c:4083](/home/bruce/kernel_build/fx3_device_analysis/review-e5t-dsi-build-20261202/src/display-drivers/msm/dsi/dsi_display.c:4083)).
2. B's kickoff turns the clocks back on. `dsi_post_clkon_cb` → `dsi_display_phy_idle_on` → `dsi_phy_hw_v4_0_enable` ([dsi_display.c:4140](/home/bruce/kernel_build/fx3_device_analysis/review-e5t-dsi-build-20261202/src/display-drivers/msm/dsi/dsi_display.c:4140)). It warns that the PLL is on ([dsi_phy_hw_v4_0.c:527](/home/bruce/kernel_build/fx3_device_analysis/review-e5t-dsi-build-20261202/src/display-drivers/msm/dsi/dsi_phy_hw_v4_0.c:527)), then writes `DSIPHY_CMN_PLL_CNTRL=0` ("Assert PLL core reset", [line 441](/home/bruce/kernel_build/fx3_device_analysis/review-e5t-dsi-build-20261202/src/display-drivers/msm/dsi/dsi_phy_hw_v4_0.c:441)). The PLL stops.
3. `dsi_link_hs_clk_start` → `clk_set_rate(pixel)` ([dsi_clk_manager.c:491](/home/bruce/kernel_build/fx3_device_analysis/review-e5t-dsi-build-20261202/src/display-drivers/msm/dsi/dsi_clk_manager.c:491)). In `mdss_pll`, `vco_7nm_set_rate` returns early when `rsc->pll_on` ([dsi_pll_7nm.c:993](/home/bruce/kernel_build/fx3_device_analysis/review-r47msg-display-stageb-20261202/src/mdss-pll/dsi_pll_7nm.c:993)). Because the VCO is still prepared, `vco_7nm_prepare`/`dsi_pll_enable` (which re-locks) are not called either. The pclk RCG source (`CFG_RCGR=0x100`, selector 1 = DSI0 PLL dsiclk) is dead, so `CMD_UPDATE` stays set → WARN, and the commit carries on with no link clock.
4. **Why the VCO was still prepared at idle.** `mdss_pll` expects `vco_7nm_unprepare` to run at the first idle power collapse in command mode, which clears `handoff_resources` and stops the PLL ([comment at dsi_pll_7nm.c:1526](/home/bruce/kernel_build/fx3_device_analysis/review-r47msg-display-stageb-20261202/src/mdss-pll/dsi_pll_7nm.c:1526)). No `Turning OFF PHY while PLL is on` warning was logged, so the PHY was not disabled while the PLL ran; the PLL simply never stopped.
   - The likeliest extra holder is ACK `clk_core_hold_state()` ([clk.c:1902](/home/bruce/kernel_build/fx3_device_analysis/review-r47-qseecom-module-20261201/kernel/drivers/clk/clk.c:1902)). It takes `prepare_enable` on every boot-enabled clock of a provider with `sync_state` until that provider's `sync_state()` runs.
   - `dispcc-sm8250` sets `CLK_DONT_HOLD_STATE` only on AHB/MDP/non-GDSC branches. `disp_cc_mdss_pclk0_clk` lacks it ([dispcc-sm8250.c:1418](/home/bruce/kernel_build/fx3_device_analysis/review-r47msg-display-stagea-20261202/src/clocks/dispcc-sm8250.c:1418)). The hold propagates to `pclk0_clk_src` → `dsi0_phy_pll_out_dsiclk` → … → `dsi0pll_vco_clk`.
   - dispcc's `sync_state` can stay pending forever when some fw_devlink consumer (DSI1/DP/writeback, disabled by E5t patch 0001) never binds.
   - This is **inferred, not yet observed**. E5ai's `S2_idle` clock snapshot checks it directly: `dsi0pll_vco_clk prepare≥1` while the encoder is idle, plus `state_synced=0`.

### First-frame FIFO underflow (A)

- The first commit is a modeset during continuous splash. `dsi_clk_manager` skips `phy_config_cb`/`phy_pll_toggle_cb` while `is_cont_splash_enabled` ([dsi_clk_manager.c:665](/home/bruce/kernel_build/fx3_device_analysis/review-e5t-dsi-build-20261202/src/display-drivers/msm/dsi/dsi_clk_manager.c:665)). `mdss_pll` treats the PLL as handed off (`pll_on`, `handoff_resources`; prepare is skipped at [line 1573](/home/bruce/kernel_build/fx3_device_analysis/review-r47msg-display-stageb-20261202/src/mdss-pll/dsi_pll_7nm.c:1573)).
- The helper requested FHD+@120: `clk_rate=825600000` per lane, DSC slice 540x36, transfer 6392 µs. The WQHD timings in DT use 1,372,000,000 bps per lane and DSC slice 720x24 (stock dtbo, `timing@sdc_wqhd_*`). Because `vco_7nm_set_rate` is a no-op while `pll_on`, the link keeps the bootloader VCO rate if the splash mode is WQHD. The DSI link then drains faster than the MDP interface fills (and the DSC slice geometry also changes), which produces the FIFO underflow. The underflow count (2 vs 7) depends on how long the transfer runs before the error handler and is not deterministic.
- **Unknown:** the splash mode. The helper logged `mode_valid=1` but no timing. E5ai logs the full initial mode and the `dsi0pll_vco_clk` rate before A.

### Separate defect (not the hang): RDPTR/WRPTR never delivered

Neither A nor B ever got WR_PTR, and every RSC vblank wait failed (`-110`). Meanwhile the panel's GPIO TE is alive (the ESD fallback passed), and DSI controller IRQs are delivered (the underflow handler ran). That points to TE not reaching the MDP pingpong tear-check: the GPIO66 `mdp_vsync` mux state or the vsync source. It could also be the PP IRQ mapping. This makes every command-mode commit end in a timeout, which is what exposes the rank-1 path. E5ai captures `/proc/interrupts` deltas. The host captures `pinmux-pins` for GPIO66.

## Q3: the coordinator's mode-change hypothesis

- **Partly validated.** The mode change in the first commit is the most plausible cause of the **A underflow**: handoff blocks PLL reprogramming, so the link rate stays at splash while MDP timing changes.
- **Refuted as the cause of the hang and the RCG WARN.** Those come from the idle-exit clock restart, which is mode-independent; it also hit E5af's ESD revote.

Recommendation: **preserve the active CRTC mode exactly**.
1. `GETCRTC` the active CRTC.
2. Require `fb_id==0` and `mode_valid==1`.
3. Use `initial.mode` unchanged (all timing fields, flags, name) for the dumb buffers (`hdisplay`x`vdisplay`) and for `SETCRTC`.
4. Never fall back to another mode in the same boot.

Do not hard-code 1440x3216@120: the connector lists two 1440x3216x120 timings and the splash may be 60 Hz. The exact active mode is the only single-variable choice. Only after this passes should a later boot exercise a mode change, and only after the first idle collapse has cleared handoff (or with the clock fix).

## Q4: minimal next test

One boot with the E5ai helper:
1. **Guard.** Disable the SDE fatal dump/panic (debugfs evtlog `enable=0` + `panic=0`, read back), or register the SDE HW-recovery event if debugfs is unavailable. If neither guard is verified, no commit is made.
2. **A at the splash mode.**
3. **B1 immediately**, inside the idle window, so no clock restart.
4. **1.5 s idle**, then an `S2_idle` clock snapshot.
5. **B2** flip back to A after idle, only with the debugfs guard and before A + 3 s.
6. **S4** snapshot after the first ESD check.

Readout:
- Mode change: underflows at A at the native mode (0 supports it).
- DSI clock/PHY: no WARN at B1; WARN plus `PLL turned on` at B2; `S2_idle` shows the VCO still prepared.
- ESD race: the WARN stack is in the commit thread, B2 runs well before the A + 5 s ESD check, and S4 shows ESD separately.

Bounded host commands, the hard timeout and the force-reset plan are in [TEST-PLAN.md](TEST-PLAN.md).

## Q5: GPU/allocator

Keep the next image **display-only**. See [GPU-SEPARATION.md](GPU-SEPARATION.md).

## Q6: fastboot top-band corruption

A colorful noise band over roughly the top 1/5, with correct text below, looks like the panel GRAM top rows were written by a transfer that started and then aborted. DSC-compressed data decoded with a mismatched PPS/slice setup looks like color noise. That fits A's underflowing first frame, or a partial frame during the dead-clock commit.

For it to persist into ABL fastboot, two things must hold:
- The panel was not power-cycled or reset across the reboot. 5.15's shutdown with a dead link cannot send panel-off commands.
- ABL redraws only part of the frame (partial update / column-page window), or reuses a 2A/2B window the 5.15 session left set.

This does not indicate permanent damage: the text below renders.

Attribution is unproven. The band was photographed at the fastboot entry for the *repeat* run, after a stock boot. Capture:
- A baseline photo of stock → `reboot bootloader` before E5ai.
- Whether the band survives a stock boot animation/UI and a full power-off.
- A photo after E5ai.

If a full power-off clears it, it is panel RAM/register residue (handoff state), not link damage.

## Blockers and limits

- No direct evidence exists past 6.799 s in R2, so ranks 1a and 1b cannot be separated offline. The panic-path conclusion rests on code plus the only-R2 dump signature.
- `hold_state` as the VCO holder is inferred. A competing explanation is another consumer holding `pclk0`.
- The provenance of the running `dispcc_sm8250.ko` source was assumed from `review-r47msg-display-stagea`. Its flags match the mirror.
- The E5ai helper writes two debugfs values. The E5ag plan forbade debugfs writes, so this departure needs explicit approval.
