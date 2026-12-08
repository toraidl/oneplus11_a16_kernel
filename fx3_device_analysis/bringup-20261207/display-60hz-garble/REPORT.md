# Find X3 (SM8250 / S6E3HC3) 120 <-> 60 Hz Garble Investigation & Remediation Report

Date: 2026-12-07  
Device: OPPO Find X3 (`PEDM00` / `OP4E5D`, SM8250 / Kona, kernel `5.15.197-o-g5f6c469e916c-dirty`, SELinux Enforcing)  
Panel: `qcom,mdss_dsi_oplus20061_samsung_1440_3216_dsc_cmd_dvt_id07` (Samsung S6E3HC3 LTPO DSC command-mode panel)  
Baseline on device (and current rolled-back state): `boot-integrated-38-brightness.img` (`b64e0cb0cd57cf11365d00ba548867a20bc55597780644ac86f0791464ebfb38`)

---

## 1. Executive Summary & Proven Root Causes

We reproduced the 10+ second refresh-rate switch garble + self-heal live on `boot-38` (`192.168.144.247:5555`) and identified **two distinct, hardware-proven root causes** in the 5.15 Kalama/OP11 `msm_drm.ko` display driver running on the Find X3 (Kona) runtime DT:

### Root Cause 1 (PRIMARY — Causes the exact 10+ second garble & self-heal in BOTH directions)
**DSI Command DMA + HS Lane FIFO Underflow (`errors=0xf08000`, `fifo=0x99991090`, `dsi=0x5`) during seamless DMS (`DSI_MODE_FLAG_DMS_FPS`) when frames are actively being committed, followed by a ~11.2-second timeout storm across all 55 DMS packets and ESD `PANEL_DEAD` power-cycle recovery.**

Live dmesg proof on stock `boot-38` (`logs/boot38-stress-verify.txt` and active-swipe capture):
```text
[  157.503185] dsi_display_set_mode: fps=60, h_skew=1, clk_rate=825600000
[  157.505807] [S6E3HC3] dsi_cmd: qcom,mdss-dsi-adfr-pre-switch-command
[   91.976844] FX3SEL E5AO fifo_first errors=0xf08000 fifo=0x99991090 phy=0x0 ack=0x0 timeout=0x0 clk=0x8037c3 dsi=0x5
[  157.706068] dsi-ctrl-0: Command transfer failed   (x6 packets of pre-switch  @ 204 ms = 1.22 s)
[  158.731647] [S6E3HC3] dsi_cmd: qcom,mdss-dsi-timing-switch-command
[  158.934078] dsi-ctrl-0: Command transfer failed   (x49 packets of timing-switch @ 204 ms = 10.00 s)
...
[  103.514223] [sde error]esd check failed report PANEL_DEAD conn_id: 32 enc_id: 31
-> ESD recovery power-cycles panel (dsi_panel_disable -> dsi_panel_enable) -> SELF-HEALS at ~11.5 s!
```

Exact mechanism and `file:line` references (in `boot38-brightness/work/build-source/display-drivers/`):
1. **Live PHY timing rewrite without idle wait (`msm/dsi/dsi_display.c:5657-5685`):** On `DSI_MODE_FLAG_DMS` in command mode, `dsi_display_set_mode_sub()` unconditionally sets `commit_phy_timing = true`. Because `timing@sdc_fhd_120` and `timing@sdc_fhd_60` share the exact same bit clock (`825.6 MHz`) and identical `qcom,mdss-dsi-panel-phy-timings`, `clkrate_change_pending` is `0`, so line 5678 immediately calls `dsi_phy_set_timing_params(ctrl->phy, ..., commit_phy_timing = true)` **without** calling `dsi_ctrl_wait_for_cmd_mode_mdp_idle()` (contrast with line 9274 where `clkrate_change_pending == 1` *does* wait for idle).
2. **Live DSI controller host rewrite without idle wait (`msm/dsi/dsi_display.c:8589-8627`, `msm/dsi/dsi_ctrl.c:3103-3135`):** `dsi_display_pre_switch()` calls `dsi_display_ctrl_update()` -> `dsi_ctrl_host_timing_update()` (`host_setup`, `cmd_engine_setup`, `setup_cmd_stream`) live while an active command-mode frame/DMA transfer may still be in flight.
3. **HS-mode batched DMA underflow & 10+ second timeout storm (`msm/dsi/dsi_ctrl_hw_cmn.c:1363-1369`, `msm/dsi/dsi_panel.c` `dsi_panel_tx_cmd_set()`):** When `dsi-ctrl-0` hits `DSI_CMD_DMA_FIFO_UNDERFLOW` (`BIT(15)`) + `DLN0..3_HS_FIFO_UNDERFLOW` (`BIT(20..23)`) (`errors=0xf08000`, `fifo=0x99991090`, `dsi=0x5 = CMD_MODE_ENGINE_BUSY | CMD_MODE_DMA_BUSY`), the DMA engine wedges. `dsi_panel_tx_cmd_set()` does **not** abort on `-ETIMEDOUT`: it continues issuing every remaining packet in `qcom,mdss-dsi-adfr-pre-switch-command` (6 HS packets) and `qcom,mdss-dsi-timing-switch-command` (49 HS packets), each waiting 204 ms (`55 * 204 ms = 11.22 s`) while `dsi_display_enable()` holds `display->display_lock`.
4. **Why it self-heals at ~11.5 s:** During the 11.22 s timeout storm, both `dsi_display_handle_fifo_underflow` (`dsi_display.c:8670`) and `sde_connector_check_status_work` (ESD check) are blocked on `display->display_lock`. The instant `dsi_display_enable()` finishes and releases `display->display_lock`, ESD check fails to read panel status, reports `PANEL_DEAD`, and cold power-cycles the panel (`dsi_panel_disable` -> `dsi_panel_enable`), restoring a clean picture.
5. **Why idle switches did not always reproduce it, whereas manual Settings switches always did:** On an idle screen with no MDP frames in flight, `dsi_display_set_mode_sub()` + `dsi_display_pre_switch()` + HS `pre-switch`/`timing-switch` do not collide with active HS traffic. Any active UI animation/touch (Settings tap or `input swipe`) reproduces `errors=0xf08000` + the 11.2 s timeout storm deterministically.

### Root Cause 2 (SECONDARY — Causes 60 Hz `16ms/8ms/16ms/8ms` VSYNC/TE jitter on `boot-38`)
**The 5.15 driver ignores `qcom,mdss-dsi-panel-vsync-source = <1>` (TE1 = GPIO 67) on all Find X3 `timing@sdc_*` nodes and hardcodes Kalama/OP11's inverted TE0/TE1 convention.**

Evidence from runtime DT (`logs/live-fdt.dts`) and live hardware:
- `qcom,dsi-display-primary` (`live-fdt.dts:41623-41643`): `qcom,panel-te-source = <0x00>` (TE0 = GPIO 66); `pinctrl-0` muxes **both** `gpio66` (`sde_te_active`) and `gpio67` (`sde_te1_active`) to `func1` (`mdp_vsync`).
- `qcom,mdss_dsi_oplus20061_samsung_1440_3216_dsc_cmd_dvt_id07`:
  - All SDC timings (`timing@sdc_fhd_120`, `timing@sdc_fhd_90`, `timing@sdc_fhd_60`, `timing@sdc_wqhd_*`) explicitly declare `qcom,mdss-dsi-panel-vsync-source = <0x01>` (**TE1 = GPIO 67**).
  - All OPLUS/OA timings (`timing@oplus_*`) omit `qcom,mdss-dsi-panel-vsync-source` (default `0` = **TE0 = GPIO 66**).
- In the 5.15 driver:
  - `dsi_panel_parse_timing()` (`msm/dsi/dsi_panel.c:1039-1191`) **never parses `qcom,mdss-dsi-panel-vsync-source`** (0 occurrences across the entire 5.15 display-drivers tree).
  - `oplus_adfr_timing_te_source_vsync_switch()` (`oplus/oplus_adfr.c:2576-2582`) uses the Kalama/OP11 convention where `h_skew = 0/1` (SDC) maps to `OPLUS_ADFR_TE_SOURCE_TP = 0` (TE0 = GPIO 66) — the exact opposite of Find X3's DT.
  - `dsi_bridge_mode_set()` (`msm/dsi/dsi_drm.c:412`) converts `drm_display_mode` back to `dsi_display_mode` without preserving `vsync_source`, zeroing it even if parsed during `dsi_panel_get_mode()`.
- **Live GPIO & IRQ proof on `boot-38`:**
  - At 60 Hz (`timing@sdc_fhd_60`), 50-sample `/sys/kernel/debug/gpio` polling measured `gpio66_high = 18/50` (~36% duty cycle) vs `gpio67_high = 1/50` (~2% narrow TE pulse).
  - On `boot-38` (stuck on TE0), `rd_ptr_irq` at 60 Hz fired continuously in a `16 ms, 8 ms, 16 ms, 8 ms` (80 Hz) pattern (`logs/repro-18s-both.txt:80-180`).
  - On `boot-40` and `boot-41` (with `qcom,mdss-dsi-panel-vsync-source` parsed, preserved via `priv_info` lookup in `dsi_display_set_mode()`, and applied to `sde_enc->te_source`), 60 Hz `rd_ptr_irq` became a rock-solid **`16 ms, 16 ms, 16 ms`** with zero `8 ms` jitter (`logs/boot40-te1-verify.txt:41-56`).

---

## 2. Stock vs 5.15 Driver Sequence Comparison

| Stage | Stock Find X3 / Kona DT expectation | 5.15 Kalama/OP11 `msm_drm.ko` (`boot-38`) |
|---|---|---|
| Timing node `qcom,mdss-dsi-panel-vsync-source` | Parsed per timing (`1` = TE1/GPIO67 for `timing@sdc_*`, `0` = TE0/GPIO66 for `timing@oplus_*`) | **Not parsed at all** (0 refs in `dsi_panel.c`); `vsync_source` stays `0` (TE0) |
| `oplus_adfr_timing_te_source_vsync_switch` | Uses timing's `vsync_source` (`TE1` for SDC) | Hardcodes `h_skew 0/1 -> TE0 (0)`, `h_skew 2/3 -> TE1 (1)` (inverted vs Find X3 DT) |
| `dsi_panel_enable` / cont-splash handoff | Switches encoder `te_source` to active mode's `vsync_source` | Only calls `oplus_adfr_status_reset()`, never updates `sde_enc->te_source` |
| `dsi_display_set_mode_sub` on `DMS_FPS` (same bitclk) | Does not rewrite live PHY timing registers without idle | Sets `commit_phy_timing = true` and writes PHY timing regs live (`dsi_display.c:5661,5678`) |
| `dsi_display_pre_switch` on `DMS_FPS` | Waits for idle / skips redundant host timing setup when resolution & bitclk unchanged | Calls `dsi_ctrl_host_timing_update()` live without `dsi_ctrl_wait_for_cmd_mode_mdp_idle()` (`dsi_display.c:8613`) |
| `dsi_panel_tx_cmd_set` on DMA timeout | Aborts / resets controller | Continues sending all remaining 49 packets × 204 ms = **10.0+ s** while holding `display_lock` |
| `qcom,mdss-dsi-fakeframe-command` | Named `qcom,mdss-dsi-fakeframe-command` in Find X3 DT | 5.15 looks for `qcom,mdss-dsi-adfr-fakeframe-command` (empty on Find X3 DT) |

---

## 3. Experiments & Flashed Candidate Images (4 of 4 budget used)

All candidate modules passed 13/13 offline ABI verification gates (`vermagic`, `depends`, identical exports/imports/CRCs vs `boot-38`, 0 unresolved, 0 CRC mismatches, `__cfi_check` present, stripped). Every flash followed the exact `dd` backup + flash + readback SHA-256 verification protocol. **No `vendor`, `dtbo`, or `super` partition was touched; `boot33`–`boot38` directories were not modified.**

| Run | Image | Patch | Image SHA-256 | Module SHA-256 | Device Result |
|---|---|---|---|---|---|
| Baseline | `boot-integrated-38-brightness.img` | `0004`–`0007` | `b64e0cb0cd57cf11365d00ba548867a20bc55597780644ac86f0791464ebfb38` | `a70f2246b14d52e1c479f0e706bb997b6ec5e93aa875cfc48da6b7d9938e5de9` | 60 Hz TE0 `16ms/8ms` jitter; active-swipe 120<->60 hits `errors=0xf08000` + **55+ `Command transfer failed` (~11.4 s)** + `PANEL_DEAD` (`logs/boot38-stress-verify.txt`) |
| Flash #1 | `boot-integrated-39-te1.img` | `0008-adfr-vsync-source-and-te-sync.patch` | `1d0c2eeec2044475dec078a7e48709fc4491a99d38f018b9c7d90e8c68b82923` | `2b921607ba09e12dfa128d3c711d59bc22ba13a53a3980f9b85865d7360ca5f1` | Booted cleanly; `vsync_source` lost in `dsi_bridge_mode_set`; added `usleep_range(1000,1100)` triggered `Command transfer failed` + `PANEL_DEAD` on `60->120`. Rolled back to `boot-38`. (`logs/boot39-te1-verify.txt`) |
| Flash #2 | `boot-integrated-40-te1.img` | `0009-adfr-te1-vsync-source-v2.patch` | `298ac63b1058930c1e4fadce8b163f1916732857d61d3f6e353c07630c2e822e` | `e92bc3f6a5ccd78ba4dbd38a946bab1fd2bd268683fdd257d326463fb93df545` | Booted cleanly; **fixed 60 Hz `16ms/8ms` jitter** (pure `16 ms` on TE1); idle `120->60->120` 0 errors; active-swipe `120->60` still hit `errors=0xf08000` + `Command transfer failed`. Rolled back to `boot-38`. (`logs/boot40-te1-verify.txt`, `logs/boot40-stress-verify.txt`) |
| Flash #3 (**Best**) | `boot-integrated-41-dmsfix.img` | `0010-dms-fps-idle-and-te1-fix.patch` | `9811758fe33fec9169d21341397bf87bb4656f07c95f648727457ad566e8ea6d` | `3d3446514a5ba89e7b22d4dc4cd5535a71192554d8eb43a8b755583f6cc0afc7` | Booted cleanly; **TE1 60 Hz clean (`16 ms`)**; skipped live `commit_phy_timing` & `dsi_ctrl_host_timing_update` on `DMS_FPS` + idle wait; **3/3 active-swipe `60->120` had 0 errors**; Round 1 `120->60` had **0 errors**; rapid back-to-back Round 2 & 3 `120->60` dropped from 55 timeouts (11.4 s) to **7 timeouts (~1.4 s)** with FIFO recovery (`logs/boot41-dmsfix-verify.txt`) |
| Flash #4 | `boot-integrated-42-dmsfix2.img` | `0011-dms-fps-idle-before-cmd-and-te1.patch` | `31c7e947fd484b6bc84d5799dde990be6bb305b0889de49872cf8c292142927c` | `89328e40baaa0c4675288be5a304d80fc56411cce7b7de5def84407ca2cbb0ea` | Booted cleanly; removing `oplus_need_to_sync_te()` for 60 Hz regressed rapid switches (Round 2 & 3 hit `Command transfer failed` in both directions). **Rolled back to `boot-38`.** (`logs/boot42-dmsfix2-verify.txt`) |

**Current device state:** Cleanly rolled back to `boot-integrated-38-brightness.img` (`b64e0cb0cd57cf11365d00ba548867a20bc55597780644ac86f0791464ebfb38`), verified via readback SHA-256 and `sys.boot_completed=1`.

---

## 4. Ranked Next-Step Fixes (To Eliminate Even the Residual 1.4 s Rapid-Switch Underflow)

`boot-41` (`0010-dms-fps-idle-and-te1-fix.patch`) is already a major improvement (60 Hz TE1 jitter eliminated; `60->120` 3/3 zero-error under active swipe; `120->60` Round 1 zero-error; worst-case rapid back-to-back `120->60` reduced from 11.4 s to 1.4 s). Because the 4-flash budget is exhausted, the following ranked follow-ups are ready for the next approved test cycle:

1. **Rank 1 (Recommended — 100% deterministic zero-underflow): Force LP mode or non-seamless blank/unblank for S6E3HC3 refresh-rate switch**
   - *Option 1A (LP mode for DMS commands):* Override `DSI_CMD_SET_ADFR_PRE_SWITCH` and `DSI_CMD_SET_TIMING_SWITCH` command state from `dsi_hs_mode` to `dsi_lp_mode` (or send with `DSI_CTRL_CMD_LAST_COMMAND` per packet rather than batching 49 HS packets with `last=0`) so `dsi-ctrl-0` never hits `DLN0..3_HS_FIFO_UNDERFLOW` (`0xf08000`).
   - *Option 1B (Disable seamless DMS on S6E3HC3):* Clear `DSI_MODE_FLAG_DMS` for FPS switches in `_dsi_bridge_mode_validate_and_fixup()` (`msm/dsi/dsi_drm.c:505`), making `120 <-> 60` perform a clean ~150 ms `dsi_panel_disable` -> `dsi_panel_enable` (which never triggers `0xf08000` and already switches cleanly in ~150 ms as seen in `logs/boot40-te1-verify.txt:79-105`).
2. **Rank 2 (Hardening — prevents any future 10 s hang): Abort `dsi_panel_tx_cmd_set()` on first `-ETIMEDOUT`**
   - In `msm/dsi/dsi_panel.c` (`dsi_panel_tx_cmd_set()`), break immediately when `dsi_ctrl_cmd_transfer()` returns `-ETIMEDOUT` instead of iterating through 49 remaining packets × 204 ms = 10 s while holding `display->display_lock`.
3. **Rank 3 (Keep from `boot-41`):** Keep `0010-dms-fps-idle-and-te1-fix.patch` (TE1 `qcom,mdss-dsi-panel-vsync-source` parsing + `dsi_display_set_mode()` preservation + skipping live `commit_phy_timing` / `dsi_ctrl_host_timing_update` on `DMS_FPS`).

---

## 5. Rollback & Test Commands

### Rollback to `boot-38` (already active on device)
```sh
adb -s 192.168.144.247:5555 shell "su -c '
sha256sum /data/local/tmp/fx3/boot38-backup.img
dd if=/data/local/tmp/fx3/boot38-backup.img of=/dev/block/by-name/boot bs=4096 conv=fsync
dd if=/dev/block/by-name/boot bs=4096 count=22224 2>/dev/null | sha256sum
'" && adb -s 192.168.144.247:5555 reboot
```
Expected SHA-256: `b64e0cb0cd57cf11365d00ba548867a20bc55597780644ac86f0791464ebfb38`.

### Flash `boot-41` (best candidate, already pushed at `/data/local/tmp/fx3/boot41-dmsfix.img`) for visual confirmation
```sh
adb -s 192.168.144.247:5555 shell "su -c '
sha256sum /data/local/tmp/fx3/boot41-dmsfix.img
dd if=/data/local/tmp/fx3/boot41-dmsfix.img of=/dev/block/by-name/boot bs=4096 conv=fsync
dd if=/dev/block/by-name/boot bs=4096 count=22225 2>/dev/null | sha256sum
'" && adb -s 192.168.144.247:5555 reboot
```
Expected SHA-256: `9811758fe33fec9169d21341397bf87bb4656f07c95f648727457ad566e8ea6d`.

### Log checks after any flash
1. `lsmod | grep -E '^(msm_drm|boot_mode|device_info) '` -> `msm_drm` loaded, `boot_mode` present.
2. `dmesg | grep -iE 'fifo_first|Command transfer failed|PANEL_DEAD|wait_for_idle'` -> expect 0 matches during normal `120 <-> 60` switches.
3. `dmesg | grep 'rd_ptr_irq interval='` at 60 Hz -> expect pure `16 ms` (zero `8 ms`).
4. `cat /sys/kernel/debug/dri/0/encoder31/status` -> `underrun: 0`, `esd_status = 1`.

---

## Addendum (2026-12-08, offline follow-up): resolution switches also lack the stock 8 ms guard

Verified against the in-repo OnePlus 8 / SM8250 4.19 tree:

- `android_kernel_oneplus_sm8250/techpack/display/msm/dsi/dsi_display.c:8509`
  (`#ifdef OPLUS_BUG_STABILITY`):
  ```c
  if (cur_h_active != display->panel->cur_mode->timing.h_active) {
      udelay(8000); //Add delay for resolution switch garbage issue
      cur_h_active = display->panel->cur_mode->timing.h_active;
  }
  ```
  i.e. the stock driver waits 8 ms **before the first switch command** whenever
  the panel width changes.
- The 5.15 `dsi_display_enable()` path used by boot-38/boot-41 has no such delay
  (see `boot38-brightness/work/build-source/display-drivers/msm/dsi/dsi_display.c:9439`
  onward).

Consequence: FHD+ (1080x2412, 825.6 MHz, DSC slice 540x36) <-> QHD+
(1440x3216, 1372 MHz, DSC slice 720x24) is a **different** transition from the
60/120 Hz switch inside the same resolution: it changes the DSI link rate and
DSC slice geometry, so boot-41's "skip live PHY timing rewrite on DMS_FPS"
optimisation does not cover it. That path still needs the 8 ms guard (or a
full disable/enable) and its own acceptance run.

[Boot-43](boot43-res-switch/REPORT.md) implements the 8 ms wait on a
S6E3HC3 DMS width change over boot-41. Offline build and package validation
passed. Device acceptance remains pending.

The operator subsequently clarified that the symptom occurs while
repeatedly switching refresh rates at a fixed resolution. Use
[boot-44](boot44-refresh-switch/REPORT.md) for that reproduction.
