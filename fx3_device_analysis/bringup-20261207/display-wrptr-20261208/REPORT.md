# Find X3 (SM8250, 5.15 OPLUS Display) Command-Mode WRPTR Timeout & DSI FIFO Underflow Root-Cause Analysis & Minimal Fixes

**Date:** 2026-12-08  
**Scope:** Pure offline source + captured-log analysis (no device access, no flashing, no git commit/push).  
**Target Baseline:** `boot48b` (`msm_drm.ko` built from [ref-baseline](file:///home/bruce/kernel_build/fx3_device_analysis/bringup-20261207/adfr-oplus-fix/work/ref-baseline/) + 9 patches in [boot48b-seamless/build-module.sh](file:///home/bruce/kernel_build/fx3_device_analysis/bringup-20261207/display-lp1-deadlock-20261208/boot48b-seamless/build-module.sh#L16-L26): `0004`, `0005`, `0006`, `0007`, `0010`, `0012`, `0014`, `0001`, `0002`).  
> **Note on source tree alignment:** All `file:line` numbers in `msm/...` and `oplus/...` below match the exact `boot48b` reconstructed source tree (`ref-baseline` + the 9 patches above). Note that [display-60hz-garble/work/build-source/display-drivers/](file:///home/bruce/kernel_build/fx3_device_analysis/bringup-20261207/display-60hz-garble/work/build-source/display-drivers/) on disk is an older Dec 7 `boot42` snapshot (missing `0010`, `0012`, `0014`, `0001`, `0002`).

---

## Executive Summary

1. **Direct mechanism of left-half garble + black screen + `WR_PTR` timeout (P0, proven to the µs):**  
   In `DSI_OP_CMD_MODE`, [`dsi_display_handle_fifo_underflow()`](file:///home/bruce/kernel_build/fx3_device_analysis/bringup-20261207/adfr-oplus-fix/work/ref-baseline/msm/dsi/dsi_display.c) lacks the `panel_mode != DSI_OP_VIDEO_MODE` guard that `dsi_display_handle_fifo_overflow()` and `dsi_display_handle_lp_rx_timeout()` both have. When `DSI_DLN0..3_HS_FIFO_UNDERFLOW` (`0xF00000`) fires during an active command-mode frame:
   - `dsi_ctrl_handle_error_status()` (`msm/dsi/dsi_ctrl.c:2874`) gates spurious-IRQ suppression on `&& dsi_ctrl->esd_check_underway`, so during normal operation it unconditionally re-enables error IRQs (`2882`), creating a **~40 kHz hard-IRQ storm** on CPU0 (`~2,880 IRQs/sec`, `dmesg-stream.txt:26055-26070`).
   - `dsi_err_workq` asynchronously executes `dsi_display_soft_reset()` (`DSI_CTRL &= ~0x7; DSI_SOFT_RESET = 1 -> 0`, `dsi_ctrl_hw_cmn.c:306-337`) **right in the middle of an active MDP command-mode DSC pixel transfer**.
   - On Find X3's **single-DSI (`dsi-ctrl-0`), 2-LM + 2-DSC (`[540, 540]`, `slice_per_pkt = 2`)** panel, mid-frame `DSI_SOFT_RESET` corrupts/truncates the compressed `0x2C`/`0x3C` DSC slice stream (**left-half/partial garble**) and breaks the MDP→INTF→DSI handshake so `CTL_START` stays pending and `WR_PTR`/`PP_DONE` time out (**black screen**). Because SDE force-signals both retire and release fences on timeout, Android SurfaceFlinger keeps compositing (`screencap` works, `adb` alive).
2. **Secondary catastrophic amplifier on 120↔60 Hz seamless switch (P0/P1, proven in logs):**  
   In [`0014-s6e3hc3-seamless-switch.patch`](file:///home/bruce/kernel_build/fx3_device_analysis/bringup-20261207/display-lp1-deadlock-20261208/boot48b-seamless/0014-s6e3hc3-seamless-switch.patch#L149-L171), when `dsi_display_pre_switch()` fails `DSI_IDLE` (`rc=-110`) and returns `-EUCLEAN`, `dsi_bridge_pre_enable()` (`msm/dsi/dsi_drm.c:255-277`) calls `dsi_display_disable()` + `dsi_display_unprepare()` + `dsi_display_prepare()` **without calling `dsi_display_pre_disable()` and without releasing `display->mdp_clk_handle`** (which SDE holds ON during DMS `PRE_MODESET`). This produces `Link refcount is zero` → **`DSI_0: Turning OFF PHY while PLL is on`** (`DSIPHY_CMN_CTRL_0 = 0x00`), killing DSI0 PLL silicon while `dsi_clk_mngr` still thinks `link_clk_state == DSI_CLK_ON`. The subsequent `dsi_display_prepare()` therefore skips re-locking DSI0 PLL, causing **20 seconds of `Command transfer failed`** (`537.361..557.489 s`), panel death, and `disp_cc_mdss_{byte0_intf,pclk0,byte0}_clk: status stuck at 'on'`.
3. **DMA timeout storm amplifier (P1):**  
   `dsi_ctrl_dma_cmd_wait_for_done()` (`msm/dsi/dsi_ctrl.c:375-415`) returns `void`, so `dsi_panel_tx_cmd_set()` never aborts on `Command transfer failed` (`200 ms` timeout) and loops through all 55+ DCS commands (`11–20 s` holding `display_lock`).
4. **Falsified suspects:**
   - `qcom,mdss-dsi-adfr-fakeframe-command` (`[1524.455]`) is a **no-op (`count = 0`)** on Find X3 (logged before `if (count == 0)` check; confirmed by evtlog `dsi_panel_tx_cmd_set:624 => 57 0 0`).
   - `PANEL_IOCTL_SET_ULTRA_LOW_POWER_AOD` (`[1524.452]`) is a **no-op** on Find X3 (`oplus,ofp-fp-type` absent in DT → `fp_type = BIT(0)` → `BIT(7)` unset → returns `0` at `oplus_onscreenfingerprint.c:4346`).
   - **Dual-DSI** is ruled out: Find X3 live DT uses **single DSI (`dsi-ctrl-0`, 4 D-PHY lanes)** with **2-LM + 2-DSC 3D-Merge** into 1 INTF.
5. **Initial FIFO underflow trigger (`errors=0xf08000`, `fifo=0x99991090`) — partially verified / residual hardware-side check required:**  
   Every boot (`boot38/40/41/42` and `boot48b`) hits the identical first underflow (`DSI_CMD_MDP_FIFO_UNDERFLOW | DSI_DLN0..3_HS_FIFO_UNDERFLOW`, `dsi=0x5`) during active command-mode pixel transfer (most frequently right around 120↔60 Hz switch or first frame after wake). **未验证 (Unverified offline):** whether the *initial* transient underflow (before the async `soft_reset` storm amplifies it) is caused by MDP core clock floor / `mdp_transfer_time_us = 6392` vs link rate `825.6 MHz`, MMSS/LLCC BW ramp latency on wakeup, or `DSI_COMMAND_MODE_MDP_CTRL2` burst/idle-ctrl settings. On-device register/clock verification steps are included in Section 5.

---

## 1. Exact Causal Mechanism (`file:line`)

### 1.1 Panel & Pipeline Topology (Find X3 Live DT)
From Find X3 extracted DT (`qcom,mdss_dsi_oplus20061_samsung_1440_3216_dsc_cmd_dvt_id07`):
- **Single DSI controller:** `dsi-ctrl-0`, 4 D-PHY data lanes (`mux_byte_clk0`/`mux_pixel_clk0`), NOT dual-DSI.
- **2-LM + 2-DSC + 1-INTF (3D-Merge) split:** `qcom,display-topology = [1, 1, 1, 2, 2, 1]`, `qcom,default-topology-index = 1`; `qcom,lm-split = [540, 540]` (FHD+ 1080×2412) / `[720, 720]` (WQHD+ 1440×3216); `qcom,mdss-dsc-encoders = 2`, `slice-width = 540`, `slice-height = 36`, `slice-per-pkt = 2`, `bpc = 10`, compressed `bpp = 8`.
- **FHD 120 Hz & 60 Hz timings:** identical bitclk `825.6 MHz` (`byte_clk = 103.2 MHz`, 4 lanes = `412.8 MB/s`, `pclk = 110.08 MHz`), identical `phy-timings`, `vsync-source = 1` (TE1 = GPIO 67), `mdp_transfer_time_us = 6392`.

### 1.2 Evtlog Markers & Code Paths (`_sde_encoder_phys_cmd_wait_for_wr_ptr` / `_sde_encoder_phys_cmd_handle_wr_ptr_timeout`)

Key evtlog constants (`msm/sde_dbg.h:18-32`):
- `0x1111` = `SDE_EVTLOG_FUNC_ENTRY`, `0x2222` = `SDE_EVTLOG_FUNC_EXIT`
- `0x3333` = `SDE_EVTLOG_FUNC_CASE1`, `0x4444` = `SDE_EVTLOG_FUNC_CASE2`
- `0xebad` = `SDE_EVTLOG_ERROR`
- In live dumps: `0x1f` = encoder DRM ID 31 (`enc31`), `0x83` = CRTC DRM ID 131, `0xffffff92` = `-110` (`-ETIMEDOUT`).

Call chain during every command-mode commit:
1. **`sde_encoder_phys_cmd_trigger_start()`** (`msm/sde/sde_encoder_phys_cmd.c:2224-2252`):  
   Issues `sde_encoder_helper_trigger_start()` (`CTL_START = 1`, `sde_encoder.c:4233`) when autorefresh is off (`frame_cnt == 0`) and clears `cmd_enc->wr_ptr_wait_success = false`.
2. **`sde_encoder_phys_cmd_wait_for_commit_done()`** (`msm/sde/sde_encoder_phys_cmd.c:1929-1961`):  
   Records `profile_timestamp = ktime_get()` (line `1934`) and calls `_sde_encoder_phys_cmd_wait_for_wr_ptr(phys_enc)` (line `1949`).
3. **`_sde_encoder_phys_cmd_wait_for_wr_ptr()`** (`msm/sde/sde_encoder_phys_cmd.c:1752-1832`):
   - Computes `timeout_ms = phys_enc->kickoff_timeout_ms` (~95 ms at 60/120 Hz; doubled to ~190 ms only when `c_conn->lp_mode` is `LP1` or `LP2`, lines `1772-1774`). Note: in the 1524 s incident (`1524.550 - 1524.455 ≈ 95 ms`), `lp_mode` was already `DPMS_ON`, not `LP1`/`LP2`.
   - Calls `sde_encoder_helper_wait_for_irq(phys_enc, INTR_IDX_WRPTR, &wait_info)` (`msm/sde/sde_encoder.c:540-619`), which splits the timeout into `EVT_TIME_OUT_SPLIT = 2` halves (lines `576-583`) using `wait_event_timeout()` (**`TASK_UNINTERRUPTIBLE` = D-state**). This directly explains why `crtc_commit:131` is observed in **D-state** inside `sde_encoder_helper_wait_for_irq` whenever `WR_PTR` or `PP_DONE` is stalling!
   - On `ret == -ETIMEDOUT` (lines `1795-1828`):
     - Reads `frame_pending = ctl->ops.get_start_state(ctl)` (`sde_hw_ctl.c:439`, lines `1798-1799`).
     - Evaluates line `1801`:
       ```c
       ret = (frame_pending || sde_connector_esd_status(phys_enc->connector)) ? ret : 0;
       ```
     - **`3333` branch (`sde_encoder_phys_cmd.c:1808-1823`) — CONFIRMED:**  
       When **`CTL_START` has already cleared (`frame_pending == false`) AND `sde_connector_esd_status()` (`msm/sde/sde_connector.c:3144-3182`) returns `0`** (TE check succeeded and `esd_recovery_pending == 0`), `ret` becomes `0`, line **`1810`** logs `SDE_EVT32(0x1f, 0x3333)` (`SDE_EVTLOG_FUNC_CASE1`), and lines `1812-1822` manually decrement `pending_retire_fence_cnt` and signal `SDE_ENCODER_FRAME_EVENT_SIGNAL_RETIRE_FENCE` in software — returning `0` silently.  
       *Live proof ([dmesg-stream.txt:23862-23866](file:///home/bruce/kernel_build/fx3_device_analysis/bringup-20261207/voice-nr5g-20261208/post-backoff-1726/dmesg-stream.txt#L23862-L23866)):* `sde_connector_esd_status:3179 => 0` immediately followed 573 ns later by `_sde_encoder_phys_cmd_wait_for_wr_ptr:1810 => 1f 3333`.
     - **`ebad` branch (`sde_encoder_phys_cmd.c:1869-1927`) — CONFIRMED:**  
       When **`frame_pending == true` (`CTL_START` is STILL stuck at 1)** OR **`sde_connector_esd_status()` returns `-ETIMEDOUT`** (TE check failed or `esd_recovery_pending == 1`), `_sde_encoder_phys_cmd_wait_for_wr_ptr()` returns `-ETIMEDOUT` → line `1957` calls `_sde_encoder_phys_cmd_handle_wr_ptr_timeout()`.

### 1.3 What `switch_te:0` Means — Does TE Actually Stop?
Look at `_sde_encoder_phys_cmd_needs_vsync_change()` (`msm/sde/sde_encoder_phys_cmd.c:1699-1750`):
- It walks `cmd_enc->te_timestamp_list` (which is populated **only** in `sde_encoder_phys_cmd_te_rd_ptr_irq()`, lines `390-398`, when `INTR_IDX_RDPTR` is registered) looking for **at least 2 consecutive `rd_ptr` IRQs after `profile_timestamp`** whose interval `time_diff` falls outside `[l_bound, u_bound]` (TE jitter).
- Therefore **`switch_te:0` does NOT prove TE stopped!** It occurs in two completely distinct cases:
  1. **TE is ticking steadily at nominal rate** (interval stays inside `[l_bound, u_bound]`): **proven in live boot48b log** ([dmesg-stream.txt:14343](file:///home/bruce/kernel_build/fx3_device_analysis/bringup-20261207/voice-nr5g-20261208/post-backoff-1726/dmesg-stream.txt#L14343)), where `sde_encoder_phys_cmd_te_rd_ptr_irq:414` keeps firing at `16.663 ms` (60 Hz) right through `wr_ptr_irq wait failed, switch_te:0` (`ebad`)!
  2. **Fewer than 2 `rd_ptr` IRQs** arrived after `profile_timestamp` — either because vblank (`INTR_IDX_RDPTR`) was disabled, OR because panel TE actually paused/stopped (e.g. panel in dead/unpowered state or DOZE).
- Because `switch_te == 0` and `!sde_connector_panel_dead()`, `_sde_encoder_phys_cmd_handle_wr_ptr_timeout()` (`1884-1922`) skips Watchdog-TE retry, prints `enc31 intf1 wr_ptr_irq wait failed, switch_te:0` (`1905`), logs `SDE_EVT32(0x1f, 0, 0xebad)` (`1906`), and **force-signals the retire fence in software** (`1912-1921`).

### 1.4 Why "Left-Half Garble + Black Screen + Android Still Compositing"?
1. **Why Android still composites (`screencap` normal, `adb` alive):**  
   - After `1906` (`ebad`) force-signals the **retire fence** (`1918`), `sde_encoder_phys_cmd_wait_for_commit_done()` jumps to `wait_for_idle` (`1960`) → waits on `INTR_IDX_PINGPONG_DONE` (`PP_DONE`).
   - When `PP_DONE` also times out (~96 ms later), `_sde_encoder_phys_cmd_handle_framedone_timeout()` (`sde_encoder_phys_cmd.c:649-724`) force-signals the **release fence** (`SDE_ENCODER_FRAME_EVENT_SIGNAL_RELEASE_FENCE`, lines `657, 718-719`) and sets `phys_enc->enable_state = SDE_ENC_ERR_NEEDS_HW_RESET` (`713`).
   - Because both retire and release fences complete, SurfaceFlinger's BufferQueue never stalls, GPU/SurfaceFlinger continue compositing new frames into memory (`screencap` reads the compositor framebuffer cleanly), and `adb` stays alive.
2. **Why left-half garble appears briefly, then black screen:**  
   - Find X3 sends each compressed scanline as **2 DSC slices (`[540, 540]`, `slice_per_pkt = 2`, 2 LM merged into 1 DSI stream)**.
   - When `dsi_display_handle_fifo_underflow()` (`msm/dsi/dsi_display.c:8732-8761`) fires `dsi_ctrl_hw_cmn_soft_reset()` (`msm/dsi/dsi_ctrl_hw_cmn.c:306-337`) **mid-frame** (clearing `DSI_CTRL & ~0x7` = disabling `DSI_EN` & `CMD_MODE_EN`, then pulsing `DSI_SOFT_RESET = 1 -> 0`):
     - The in-flight `0x2C`/`0x3C` compressed DSC packet stream is abruptly truncated/restarted mid-scanline, corrupting DSC slice alignment in panel GRAM → **partial / left-half garble** on that frame.
     - Simultaneously, resetting DSI while MDP is still actively driving pixels breaks the INTF↔DSI flow-control handshake → `CTL_START` sticks (`WR_PTR` timeout `ebad` + `PP_DONE` timeout) or ESD/LP1 disables output → **black screen** on all following frames until a clean power cycle (`SLEEP` + `WAKEUP`).

### 1.5 Are FIFO Underflow and WRPTR Timeout Mutually Causal?
**Proven directional causality (FIFO underflow → async `soft_reset` storm → `WR_PTR` timeout):**  
Directly proven to the microsecond in live `boot48b` evtlog ([dmesg-stream.txt:16162-16204](file:///home/bruce/kernel_build/fx3_device_analysis/bringup-20261207/voice-nr5g-20261208/post-backoff-1726/dmesg-stream.txt#L16162-L16204)):

```text
[560970.341 ms] sde_encoder_helper_trigger_start:4233  => 1f 0                  (CTL_START = 1)
[560971.018 ms] dsi_display_handle_fifo_underflow:8751 => 1111                  (+677 µs, async work!)
[560971.033 ms] dsi_ctrl_hw_cmn_soft_reset:336         => 0                     (DSI_SOFT_RESET mid-frame!)
[560972.072 ms] dsi_display_handle_fifo_underflow:8751 => 1111                  (+1.73 ms, 2nd async work!)
[560972.088 ms] dsi_ctrl_hw_cmn_soft_reset:336         => 0                     (2nd DSI_SOFT_RESET mid-frame!)
[561065.085 ms] sde_encoder_helper_wait_for_irq:605    => 1f e 2 58 0 1 0 ebad  (+94.74 ms, WR_PTR timeout!)
[561065.101 ms] _sde_encoder_phys_cmd_handle_wr_ptr_timeout:1906 => 1f 0 ebad   (switch_te:0)
[561161.071 ms] sde_encoder_helper_wait_for_irq:605    => 1f 1 1 8 0 1 0 ebad   (+190.73 ms, PP_DONE timeout!)
[561161.073 ms] _sde_encoder_phys_cmd_handle_framedone_timeout:677 => 1f 0 1 1 a
```

And in a second frame ([dmesg-stream.txt:28585-28970](file:///home/bruce/kernel_build/fx3_device_analysis/bringup-20261207/voice-nr5g-20261208/post-backoff-1726/dmesg-stream.txt#L28585-L28970)), >100 async `soft_reset` calls stretched a single 6.39 ms 120 Hz frame to **47.9 ms** (`573.492 → 573.540 s`), and the **exact microsecond `PP_DONE` completed (`573540.439 ms`), `DSI_DLN0..3_HS_FIFO_UNDERFLOW` stopped (`dsi_ctrl_isr:2915 => 0 0 0`)**.  
Conversely, `WR_PTR` timeout itself does **not** directly cause FIFO underflow — rather, once `soft_reset` puts the DSI/MDP stream into a stuck/error state, every subsequent frame that restarts MDP transfer re-triggers the same unthrottled underflow → `soft_reset` feedback loop (which is also why `SLEEP`+`WAKEUP` recovered the black screen while `fifo_underflow` kept recurring afterward).

---

## 2. Ranked Root Causes & Falsification Criteria

| Rank | Hypothesis | Status | Source & Log Evidence | How to Falsify / Confirm On-Device |
|---|---|---|---|---|
| **#1 (P0)** | **Command-mode async `dsi_display_soft_reset()` + unthrottled 40 kHz `DSI_FIFO_UNDERFLOW` IRQ storm** | **PROVEN** (direct µs causal chain) | `msm/dsi/dsi_display.c:8732-8761` has no `panel_mode != DSI_OP_VIDEO_MODE` guard (unlike `fifo_overflow:8778` & `lp_rx_timeout:8859`); `msm/dsi/dsi_ctrl.c:2849-2857` ignores `get_error_mask()`; `dsi_ctrl.c:2874-2882` only suppresses spurious IRQs when `esd_check_underway == true`, causing 40 kHz storm (`2,882 IRQs/s`, `dmesg-stream.txt:26055-26070`) and mid-frame `DSI_SOFT_RESET` → `WR_PTR` `ebad` (`dmesg-stream.txt:16162-16204`). | Apply **Patch 1**: mid-frame `handle DSI FIFO underflow error` vanishes completely, CPU0 IRQ storm stops at 16 IRQs (`mask CMD-mode FIFO underflow IRQ storm` logged at most once), and `WR_PTR` timeout + left-half garble no longer follow underflow. If `WR_PTR` timeout STILL happens with zero `soft_reset`s, #1 is not the sole trigger of `WR_PTR` timeout. |
| **#2 (P0/P1)** | **`0014` seamless-switch `-EUCLEAN` fallback kills DSI PHY while DSI0 PLL & `mdp_clk_handle` are ON** | **PROVEN** (exact log match) | `msm/dsi/dsi_drm.c:255-277` calls `dsi_display_disable()` + `dsi_display_unprepare()` during DMS (where `msm_disable_outputs` skipped `dsi_bridge_disable` & `sde_encoder_virt_disable`). `dsi_clk_handle` refcount is 0 (`Link/Core refcount is zero`, `dsi_clk_manager.c:1204,1223`, `dmesg-stream.txt:5272,5274`); `mdp_clk_handle` keeps `mngr->link_clk_state == DSI_CLK_ON` → `DSI_0: Turning OFF PHY while PLL is on` (`dsi_phy_hw_v4_0.c:561`, `dmesg-stream.txt:5273`) → `DSIPHY_CMN_CTRL_0=0` kills PLL silicon → next `prepare()` skips PLL re-lock (`dsi_clk_manager.c:1125`) → 20 s of `Command transfer failed` + `disp_cc` `status stuck at 'on'` (`558.454-460 s`). | Apply **Patch 2**: trigger `-EUCLEAN` fallback during 120↔60 Hz switch; verify zero `Link/Core refcount is zero`, zero `Turning OFF PHY while PLL is on`, zero `status stuck at 'on'`, and `qcom,mdss-dsi-on-command` succeeds immediately instead of 20 s DMA timeouts. |
| **#3 (P1)** | **`dsi_ctrl_dma_cmd_wait_for_done()` returns `void`, causing 11–20 s `display_lock` hold storms on wedged DMA** | **PROVEN** | `msm/dsi/dsi_ctrl.c:375-415, 445-469, 3656-3675` discard the `DSI_CTRL_TX_TO_MS` (200 ms) timeout; `dsi_panel_tx_cmd_set()` (`dsi_panel.c:647-676`) loops through all 55+ commands (`55 × 204 ms = 11.2 s` to `20.1 s` in `dmesg-stream.txt:537.565..557.489` and `boot40/41` logs), starving backlight, AOD/LP1, and ESD checks. | Apply **Patch 3**: if DSI DMA ever wedges, a cmd set aborts after 1 × 200 ms (`-ETIMEDOUT`) instead of holding `display_lock` for 11–20 s. |
| **#4 (P2 — 未验证)** | **Initial transient `DSI_CMD_MDP_FIFO_UNDERFLOW \| DSI_DLN0..3_HS_FIFO_UNDERFLOW` (`errors=0xf08000`, `fifo=0x99991090`) source** | **未验证** (offline) | Observed identically across `boot38/40/41/42/48b`: `FX3SEL E5AO fifo_first errors=0xf08000 fifo=0x99991090 dsi=0x5`. Possible sub-causes: (a) MDP core clock / NOC BW transiently below `412.8 MB/s` DSI HS burst rate on first frame after wake / mode switch (`mdp_transfer_time_us=6392`, `sde_core_perf.c:129-154`); (b) `DSI_COMMAND_MODE_MDP_CTRL2` burst/idle-ctrl (`dsi_ctrl_hw_cmn.c:773-777`) or `widebus_support` mismatch; (c) 120↔60 Hz `dsi_display_set_mode` overlapping an in-flight frame (`536.921844 → 536.925621`). | With **Patch 1** active, inspect `FX3SEL E5AO fifo_first`, `stream_first`, `DSI_COMMAND_MODE_MDP_CTRL2`, `sde_core_perf` (`core_clk_rate`, `core_ab/ib`), and `/sys/kernel/debug/clk/disp_cc_mdss_mdp_clk/clk_rate` right when the single `mask CMD-mode FIFO underflow IRQ storm` fires. If fixing `mdp_clk` floor (e.g. `fix_core_clk_rate` via debugfs) makes `fifo_first` disappear completely, #4a is proven. |
| **Falsified A** | `qcom,mdss-dsi-adfr-fakeframe-command` (`[1524.455]`) | **FALSIFIED** | `dsi_panel_tx_cmd_set()` (`msm/dsi/dsi_panel.c:616, 626`) prints `oplus_panel_cmd_print()` *before* `if (count == 0) goto error`. Find X3 DT defines `qcom,mdss-dsi-fakeframe-command`, not `adfr-fakeframe-command`, so `count == 0` (proven by `dmesg-stream.txt:23840`: `dsi_panel_tx_cmd_set:624 => 57 0 0`). | Already falsified by evtlog (`count=0`). |
| **Falsified B** | `PANEL_IOCTL_SET_ULTRA_LOW_POWER_AOD` (`[1524.452]`) | **FALSIFIED** | `OPLUS_OFP_FP_TYPE_ULTRA_LOW_POWER_AOD = BIT(7)` (`oplus/oplus_onscreenfingerprint.c:41, 52`); Find X3 DT lacks `oplus,ofp-fp-type` → defaults to `fp_type = BIT(0)` (`line 209`) → `oplus_ofp_set_ultra_low_power_aod_mode()` returns `0` at `line 4346` without taking `display_lock` or sending any DSI command. | Already falsified by source + absence of `OFP_ERR`/`DSI_CMD_ULTRA_LOW_POWER_AOD_*` logs. |
| **Falsified C** | Dual-DSI master/slave desync | **FALSIFIED** | Find X3 live DT uses single DSI (`dsi-ctrl-0`, `ctrl_count = 1`) with 2-LM + 2-DSC 3D-Merge into 1 INTF. Left-half garble comes from 2-DSC slice-per-pkt=2 truncation under mid-frame `DSI_SOFT_RESET`, not dual-DSI link skew. | Already falsified by live DT (`qcom,display-topology = [1, 1, 1, 2, 2, 1]`). |

---

## 3. Minimal Fixes (Prioritized, Cleanly Applicable to `boot48b`)

All 3 patches are saved under `/home/bruce/kernel_build/fx3_device_analysis/bringup-20261207/display-wrptr-20261208/` and do **not** touch, duplicate, or revert any existing `boot44–48` patches (`0004..0007`, `0010`, `0012`, `0014`, `0001`, `0002`).

### Patch 1 (P0 — Mandatory): Stop CMD-mode async `DSI_SOFT_RESET` & throttle `DSI_FIFO_UNDERFLOW` IRQ storm
- **File:** [0001-dsi-cmd-mode-no-async-soft-reset-and-throttle-underflow.patch](file:///home/bruce/kernel_build/fx3_device_analysis/bringup-20261207/display-wrptr-20261208/0001-dsi-cmd-mode-no-async-soft-reset-and-throttle-underflow.patch)
- **What it changes:**
  1. `msm/dsi/dsi_display.c` (`dsi_display_handle_fifo_underflow()`): guard on `(display->panel->panel_mode != DSI_OP_VIDEO_MODE)` — matching `dsi_display_handle_fifo_overflow()` (`8778`) and `dsi_display_handle_lp_rx_timeout()` (`8859`) — so CMD mode never executes asynchronous mid-frame `dsi_display_soft_reset()`.
  2. `msm/dsi/dsi_ctrl.c` (`dsi_ctrl_handle_error_status()`):
     - Check `!(mask & (0x1b << 26))` before reporting `DSI_FIFO_UNDERFLOW` (matching `DSI_FIFO_OVERFLOW` at line `2839`).
     - When `dsi_ctrl_check_for_spurious_error_interrupts()` trips (>15 IRQs/s) in `DSI_OP_CMD_MODE` on `error & 0xF00000` with `!esd_check_underway`, mask **only** `BIT(DSI_FIFO_UNDERFLOW)` under `irq_info.irq_lock` (preserving PLL unlock, PHY contention, ACK, timeout, and overflow IRQs; automatically re-armed on next `dsi_ctrl_toggle_error_interrupt_status(true)`) and emit a single `pr_warn_ratelimited`.
  3. `msm/dsi/dsi_ctrl.c` (`dsi_ctrl_mask_error_status_interrupts()`): protect `hw.ops.mask_error_intr` RMW of `DSI_ERR_INT_MASK0` with `spin_lock_irqsave(&dsi_ctrl->irq_info.irq_lock, flags)` to eliminate any SMP RMW race with hard-IRQ masking.
- **Lock-order & timing safety:**
  - Strictly **reduces** `display->display_lock` contention (no longer taken from `dsi_err_workq` in CMD mode).
  - `irq_info.irq_lock` is an existing leaf spinlock (`dsi_ctrl.c:2964, 3050, 3086`), never nested with `rc_lock`, `display_lock`, `event_thread`, or `delayed_off_work`.
  - Preserves `FX3SEL E5AO fifo_first` capture on the very first underflow IRQ before storm masking triggers on IRQ #16.

```diff
--- a/msm/dsi/dsi_ctrl.c
+++ b/msm/dsi/dsi_ctrl.c
@@ -2847,7 +2847,12 @@
 
 	/* DSI FIFO UNDERFLOW error */
 	if (error & 0xF00000) {
-		if (cb_info.event_cb) {
+		u32 mask = 0;
+
+		if (dsi_ctrl->hw.ops.get_error_mask)
+			mask = dsi_ctrl->hw.ops.get_error_mask(&dsi_ctrl->hw);
+		/* no need to report FIFO underflow if already masked */
+		if (cb_info.event_cb && !(mask & (0x1b << 26))) {
 			cb_info.event_idx = DSI_FIFO_UNDERFLOW;
 			(void)cb_info.event_cb(cb_info.event_usr_ptr,
 						cb_info.event_idx,
@@ -2871,10 +2876,25 @@
 	 * case and prevent us from re enabling interrupts until a full ESD
 	 * recovery is completed.
 	 */
-	if (dsi_ctrl_check_for_spurious_error_interrupts(dsi_ctrl) &&
-				dsi_ctrl->esd_check_underway) {
-		dsi_ctrl->hw.ops.soft_reset(&dsi_ctrl->hw);
-		return;
+	if (dsi_ctrl_check_for_spurious_error_interrupts(dsi_ctrl)) {
+		if (dsi_ctrl->esd_check_underway) {
+			dsi_ctrl->hw.ops.soft_reset(&dsi_ctrl->hw);
+			return;
+		}
+		if (dsi_ctrl->host_config.panel_mode == DSI_OP_CMD_MODE &&
+		    (error & 0xF00000) && dsi_ctrl->hw.ops.mask_error_intr) {
+			unsigned long flags;
+
+			spin_lock_irqsave(&dsi_ctrl->irq_info.irq_lock, flags);
+			dsi_ctrl->hw.ops.mask_error_intr(&dsi_ctrl->hw,
+					BIT(DSI_FIFO_UNDERFLOW), true);
+			spin_unlock_irqrestore(&dsi_ctrl->irq_info.irq_lock,
+					flags);
+			pr_warn_ratelimited(
+				"msm-dsi: dsi-ctrl-%d: mask CMD-mode FIFO underflow IRQ storm (err=0x%lx, cnt=%u)\n",
+				dsi_ctrl->cell_index, error,
+				dsi_ctrl->error_interrupt_count);
+		}
 	}
 
 	/* enable back DSI interrupts */
@@ -4329,8 +4349,12 @@
 		dsi_ctrl->hw.ops.clear_error_status(&dsi_ctrl->hw,
 					DSI_ERROR_INTERRUPT_COUNT);
 	} else {
+		unsigned long flags;
+
+		spin_lock_irqsave(&dsi_ctrl->irq_info.irq_lock, flags);
 		dsi_ctrl->hw.ops.mask_error_intr(&dsi_ctrl->hw, idx,
 								mask_enable);
+		spin_unlock_irqrestore(&dsi_ctrl->irq_info.irq_lock, flags);
 		dsi_ctrl->hw.ops.clear_error_status(&dsi_ctrl->hw,
 					DSI_ERROR_INTERRUPT_COUNT);
 	}
--- a/msm/dsi/dsi_display.c
+++ b/msm/dsi/dsi_display.c
@@ -8735,6 +8735,7 @@
 
 	display = container_of(work, struct dsi_display, fifo_underflow_work);
 	if (!display || !display->panel ||
+	    (display->panel->panel_mode != DSI_OP_VIDEO_MODE) ||
 	    atomic_read(&display->panel->esd_recovery_pending)) {
 		DSI_DEBUG("Invalid recovery use case\n");
 		return;
```

### Patch 2 (P0/P1 — Strongly Recommended): Balance `dsi_clk_handle` & `mdp_clk_handle` in `0014` seamless-switch `-EUCLEAN` fallback
- **File:** [0002-dsi-fix-s6e3hc3-seamless-fallback-clk-phy-balance.patch](file:///home/bruce/kernel_build/fx3_device_analysis/bringup-20261207/display-wrptr-20261208/0002-dsi-fix-s6e3hc3-seamless-fallback-clk-phy-balance.patch)
- **What it changes:**
  1. `msm/dsi/dsi_clk.h` + `msm/dsi/dsi_clk_manager.c`: adds internal helper `dsi_clk_get_active_mask(void *handle)` (returns `DSI_CORE_CLK`/`DSI_LINK_CLK` mask currently held by a client; internal to `msm_drm.ko`, zero KMI/ABI change).
  2. `msm/dsi/dsi_drm.c` (`dsi_bridge_pre_enable()`): in `0014`'s `-EUCLEAN` recovery branch:
     - Calls `dsi_display_pre_disable(display)` before `dsi_display_disable(display)` (balancing `dsi_clk_handle` `0 → 1` so `dsi_display_unprepare()`'s `1 → 0` never underflows).
     - Snapshots `mdp_clk_mask = dsi_clk_get_active_mask(display->mdp_clk_handle)` and temporarily drops `mdp_clk_handle` **before** `dsi_display_unprepare()` so `mngr->link_clk_state` transitions `ON → OFF` and **DSI0 PLL is cleanly gated before `dsi_display_phy_disable()`**.
     - Restores `mdp_clk_handle` only after `dsi_display_prepare(display)` succeeds (which cleanly re-enables PHY and re-locks DSI0 PLL!).
- **Lock-order & timing safety:**  
  Runs in DRM atomic commit context (identical to `dsi_bridge_disable`/`dsi_bridge_post_disable`). Lock order is strictly `dsi_mngr_clk_mutex → clk_mutex` (exact match to `dsi_display_clk_ctrl()`), never acquiring `sde_enc->rc_lock`, and leaves both `dsi_clk_handle` (`1/1`, dropped in `dsi_bridge_enable`) and `mdp_clk_handle` (`1/1`, matching `SDE_ENC_RC_STATE_MODESET`) in their exact expected post-`prepare` states.

```diff
--- a/msm/dsi/dsi_clk.h
+++ b/msm/dsi/dsi_clk.h
@@ -290,6 +290,7 @@
  * return: error code in case of failure or 0 for success.
  */
 int dsi_display_clk_ctrl(void *handle, u32 clk_type, u32 clk_state);
+u32 dsi_clk_get_active_mask(void *handle);
 
 /**
  * dsi_clk_set_link_frequencies() - set frequencies for link clks
--- a/msm/dsi/dsi_clk_manager.c
+++ b/msm/dsi/dsi_clk_manager.c
@@ -1326,6 +1326,26 @@
 	return rc;
 }
 
+u32 dsi_clk_get_active_mask(void *handle)
+{
+	struct dsi_clk_client_info *c = handle;
+	u32 mask = 0;
+
+	if (!c || !c->mngr)
+		return 0;
+
+	mutex_lock(&dsi_mngr_clk_mutex);
+	mutex_lock(&c->mngr->clk_mutex);
+	if (c->core_refcount > 0)
+		mask |= DSI_CORE_CLK;
+	if (c->link_refcount > 0)
+		mask |= DSI_LINK_CLK;
+	mutex_unlock(&c->mngr->clk_mutex);
+	mutex_unlock(&dsi_mngr_clk_mutex);
+
+	return mask;
+}
+
 void *dsi_register_clk_handle(void *clk_mngr, char *client)
 {
 	void *handle = NULL;
--- a/msm/dsi/dsi_drm.c
+++ b/msm/dsi/dsi_drm.c
@@ -260,18 +260,47 @@
 			FX3_DSI_MODE_FLAG_SEAMLESS_SWITCH |
 			FX3_DSI_MODE_FLAG_SEAMLESS_CHECKED |
 			FX3_DSI_MODE_FLAG_SEAMLESS_SENT;
+		struct dsi_display *display = c_bridge->display;
+		u32 mdp_clk_mask = 0;
 		int recovery_rc;
 
 		DSI_INFO("FX3 S6E3HC3 seamless switch fallback: full disable/enable\n");
 		c_bridge->dsi_mode.dsi_mode_flags &= ~recovery_mask;
-		c_bridge->display->panel->cur_mode->dsi_mode_flags &= ~recovery_mask;
-		recovery_rc = dsi_display_disable(c_bridge->display);
+		display->panel->cur_mode->dsi_mode_flags &= ~recovery_mask;
+
+		/*
+		 * DMS skips dsi_bridge_disable() and sde_encoder_virt_disable(),
+		 * so dsi_clk_handle has 0 votes while mdp_clk_handle still holds
+		 * DSI_ALL_CLKS ON. Balance dsi_clk_handle via pre_disable and
+		 * release mdp_clk_handle before unprepare so DSI0 PLL is cleanly
+		 * disabled prior to PHY power-off, then restore mdp_clk_handle
+		 * after full prepare re-locks the PLL.
+		 */
+		recovery_rc = dsi_display_pre_disable(display);
+		if (recovery_rc)
+			DSI_ERR("FX3 S6E3HC3 fallback pre_disable failed rc=%d\n", recovery_rc);
+		recovery_rc = dsi_display_disable(display);
 		if (recovery_rc)
 			DSI_ERR("FX3 S6E3HC3 fallback disable failed rc=%d\n", recovery_rc);
-		recovery_rc = dsi_display_unprepare(c_bridge->display);
+		mdp_clk_mask = dsi_clk_get_active_mask(display->mdp_clk_handle);
+		if (mdp_clk_mask) {
+			recovery_rc = dsi_display_clk_ctrl(display->mdp_clk_handle,
+					mdp_clk_mask, DSI_CLK_OFF);
+			if (recovery_rc)
+				DSI_ERR("FX3 S6E3HC3 fallback mdp clk off failed rc=%d\n",
+					recovery_rc);
+		}
+		recovery_rc = dsi_display_unprepare(display);
 		if (recovery_rc)
 			DSI_ERR("FX3 S6E3HC3 fallback unprepare failed rc=%d\n", recovery_rc);
-		rc = dsi_display_prepare(c_bridge->display);
+		rc = dsi_display_prepare(display);
+		if (!rc && mdp_clk_mask) {
+			recovery_rc = dsi_display_clk_ctrl(display->mdp_clk_handle,
+					mdp_clk_mask, DSI_CLK_ON);
+			if (recovery_rc)
+				DSI_ERR("FX3 S6E3HC3 fallback mdp clk on failed rc=%d\n",
+					recovery_rc);
+		}
 		if (!rc)
 			DSI_INFO("FX3 S6E3HC3 fallback full prepare succeeded\n");
 	}
```

### Patch 3 (P1 — Optional Hardening): Propagate DMA TX timeout (`-ETIMEDOUT`) to abort multi-packet cmd-set storms
- **File:** [0003-dsi-propagate-dma-cmd-timeout-to-abort-cmd-set.patch](file:///home/bruce/kernel_build/fx3_device_analysis/bringup-20261207/display-wrptr-20261208/0003-dsi-propagate-dma-cmd-timeout-to-abort-cmd-set.patch)
- **What it changes:** Returns `-ETIMEDOUT` from `dsi_ctrl_dma_cmd_wait_for_done()` → `dsi_ctrl_post_cmd_transfer()` → `dsi_ctrl_transfer_unprepare()` (internal non-exported symbol) → `dsi_host_transfer_sub()` / `dsi_display_broadcast_cmd()` when `Command transfer failed` occurs (and also bails out of `dsi_message_rx()` on timeout). Async transfers (`DSI_CTRL_CMD_ASYNC_WAIT`) and non-last commands continue returning `0`.
- **Caveat:** Keep Patches 1 & 2 as the primary validation pair first; Patch 3 prevents 11–20 s `display_lock` wedging if DMA ever stalls, though note upstream `dsi_drm.c:291` calls `dsi_display_unprepare()` if `dsi_display_enable()` returns an error (so Patch 3 should be tested after confirming Patch 1+2 eliminate the root trigger).

---

## 4. Offline Verification Results (Completed)

1. **Zero-fuzz patch application on exact `boot48b` source (`ref-baseline` + 9 patches):**
   - `0001-dsi-cmd-mode-no-async-soft-reset-and-throttle-underflow.patch`: **PASS** (`--fuzz=0`, 0 offset).
   - `0002-dsi-fix-s6e3hc3-seamless-fallback-clk-phy-balance.patch`: **PASS** (`--fuzz=0`, 0 offset).
   - `0003-dsi-propagate-dma-cmd-timeout-to-abort-cmd-set.patch`: **PASS** (`--fuzz=0`, 0 offset).
   - *(Compatibility note on older Dec 7 `display-60hz-garble/work/build-source/display-drivers` tree: Patch 1 & 3 dry-run cleanly with line offsets; Patch 2 targets `0014` which only exists in `boot46+`/`boot48b`.)*
2. **Full Kbuild + ThinLTO + CFI + MODPOST compile verification:**
   - Toolchain: `clang-r450784e`, `ARCH=arm64 LLVM=1 LLVM_IAS=1 CONFIG_ARCH_KONA=y CONFIG_CFI_CLANG=y CONFIG_LTO_CLANG_THIN=y`, `KBUILD_EXTRA_SYMBOLS=all-exports.symvers`.
   - Result: **`BUILD_RC=0`**, `msm_drm.ko` (56 MiB unstripped) linked and passed `MODPOST` cleanly with **0 warnings / 0 errors** on all modified files (`dsi_ctrl.c`, `dsi_display.c`, `dsi_clk_manager.c`, `dsi_drm.c`).

---

## 5. On-Device Verification Plan (For Next Boot Image Candidate)

### 5.1 Build & Flash Integration
- Append Patches 1 & 2 (optionally Patch 3) to the end of `patches=()` in [`boot48b-seamless/build-module.sh`](file:///home/bruce/kernel_build/fx3_device_analysis/bringup-20261207/display-lp1-deadlock-20261208/boot48b-seamless/build-module.sh#L16-L26), rebuild `msm_drm.ko`, verify ABI/vermagic, and repack boot image (preserving all boot48b audio/SELinux/ramdisk entries).

### 5.2 Pass/Fail Acceptance Checks
Run 10× AOD wake (`KEYCODE_SLEEP` → wait 30 s → `KEYCODE_WAKEUP`) + 10× 120↔60 Hz refresh-rate toggles + video/UI scrolling while streaming `dmesg -w`:
1. **Zero mid-frame soft resets:** `grep -c "handle DSI FIFO underflow error"` == **0**.
2. **Zero WRPTR / PP_DONE timeouts:** `grep -c "wr_ptr_irq wait failed\|failed wait_for_idle"` == **0**.
3. **Zero PHY/PLL/clock corruption on any `-EUCLEAN` fallback:** `grep -c "Turning OFF PHY while PLL is on\|refcount is zero\|status stuck at 'on'\|Unbalanced regulator"` == **0**.
4. **Zero visual garble or black screen** across all transitions; `dumpsys display` matches actual screen state (`ON` / `DOZE` / `OFF`).
5. **IRQ storm bounded:** `/proc/interrupts` for DSI0 IRQ (`433`) no longer climbs by tens of thousands per second; at most one `mask CMD-mode FIFO underflow IRQ storm` line per power-on cycle.

### 5.3 Diagnosing Residual Initial Underflow (`#4`, 未验证)
If `FX3SEL E5AO fifo_first` or `mask CMD-mode FIFO underflow IRQ storm` still logs once after Patch 1+2 (even with clean visuals and zero WRPTR timeouts):
1. Capture on-device once right after the log:
   - `dmesg | grep -E "FX3SEL E5AO (stream_first|fifo_first)|mask CMD-mode"`
   - `/sys/kernel/debug/dri/0/encoder31/status` and `/sys/kernel/debug/dri/0/crtc-0/status` (check `core_clk_rate`, `core_ab`, `core_ib`, `wide_bus_en`)
   - `/sys/kernel/debug/clk/disp_cc_mdss_mdp_clk/clk_rate`, `disp_cc_mdss_byte0_clk/clk_rate`, `disp_cc_mdss_pclk0_clk/clk_rate`
2. **A/B falsification test for MDP clock floor (#4a):**  
   Temporarily pin MDP core clock to `345000000` or `460000000` Hz via `/sys/kernel/debug/dri/0/debug/core_perf/fix_core_clk_rate` before a wake/mode-switch cycle. If `fifo_first` disappears when pinned, the initial transient underflow is an MDP core-clock / `mdp_transfer_time_us` floor deficit (`sde_core_perf.c`); if `fifo_first` still occurs at 460 MHz MDP clock, inspect `DSI_COMMAND_MODE_MDP_CTRL2` (offset `0x1B8`) / `DSI_CLKOUT_TIMING_CTRL` / panel TE timing (hardware/DDIC boundary).
3. **Crash/hang safety net:** Keep `/data/adb/service.d/fx3-crash-capture.sh` (`oplus_kmsg_wb` → `opporeserve5`) + `fx3-boot-snapshot.sh` enabled; if any D-state stall recurs, dump `/sys/kernel/tracing/trace_pipe` with kprobes on `sde_encoder_helper_wait_for_irq` + `dsi_ctrl_hw_cmn_soft_reset` and decode the `opporeserve5` slot with `fx3_slot_timeline.py`.
