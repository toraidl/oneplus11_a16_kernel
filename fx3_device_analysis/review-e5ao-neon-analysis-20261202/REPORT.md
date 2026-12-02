# E5ao Independent Root-Cause Analysis: Find X3 Display Takeover Plateau

## Executive Summary & Owner Baseline

Across **E5al**, **E5am**, and **E5an**, temporary `fastboot boot` runs hit the same failure plateau (`5` or `12` DSI FIFO underflows on Frame A, `5` command-mode vblank `-110` timeouts, `PLL turned on before configuring PHY` around `t=8.4–9.2 s`, and `PANEL_DEAD`), despite adding a userspace `takeover_off` commit in E5am and adding `CLK_DONT_HOLD_STATE` to four `dispcc-sm8250` leaf branches in E5an.

Per the device owner's confirmed baseline:
- Seeing the bootloader fastboot UI during temporary `fastboot boot` is **expected hardware behavior** on Find X3 (`PEDM00` / `OP4E5D`), and a normal reboot restores a clean panel.
- Previous corrupted top/left bands were 5.15 MDP/DSI output written over or through retained panel GRAM, **not** persistent panel damage.
- Therefore, panel power-cycling / recovery is **not** recommended as the primary next step.

Independent source, DTB, stock-kernel binary, and raw `reserve5` audit establishes **three compounding software root causes** plus **four critical defects** caught prior to building [review-e5am-sol-a-only-fix-20261202](../review-e5am-sol-a-only-fix-20261202/REPORT.md):

1. **Rank 1 — `takeover_off` was silently neutered in 0.466 ms; `cont_splash` stayed live:** `sde_crtc_duplicate_state()` + `sde_connector_atomic_duplicate_state()` mutated the initial splash state in place (`encoder_mask=0, connector->state->crtc=NULL`), so `msm_disable_outputs()` skipped disabling the DSI bridge/encoder completely. `is_skip_op_required(display)` remained true for Frame A, skipping panel reset GPIO 75, PHY cold configuration, `DSI_CMD_SET_ON`, and `DSI_CMD_SET_PPS`.
2. **Rank 2 — E5an's 4-clock `dispcc` patch missed the 3 DSI0 RCG parents:** `byte0_clk_src`, `esc0_clk_src`, and `pclk0_clk_src` all implement `.is_enabled = clk_rcg2_is_enabled`. With `dispcc-sm8250.sync_state` active, `clk_core_hold_state()` still held `prepare_enable` on those three RCGs, pinning `dsi0pll_vco_clk` prepared. Unnoticed in E5an's summary, the raw E5an log proves that `disp_cc_mdss_byte0_clk` actually *did* gate off, then failed to re-enable with `disp_cc_mdss_byte0_clk: status stuck at 'off' after 200 us` (`rc=-16`) immediately after `dsi_phy_hw_v4_0_enable()` zeroed `PHY_CMN_PLL_CNTRL`.
3. **Rank 3 — Neither `SDE_PINGPONG_TE` nor `SDE_INTF_TE` is enabled on 5.15 `msm_drm.ko` + Kona DTB:** `sde_hw_catalog.c:3887` disables `SDE_PINGPONG_TE` for `major_version >= 5` (`SDE_HW_VER_600 = 0x60000000`), while `sde_hw_catalog.c:2367-2379` requires DT property `qcom,sde-intf-tear-irq-off` to enable `SDE_INTF_TE`. Both stock and `dtb-e5s-display.dtb` omit that property because stock 4.19 hardcoded `MDSS_INTF_TEAR_1_INTR = 0x6e800` and `MDSS_INTF_TEAR_2_INTR = 0x6e900`. As a result, `has_intf_te == false`: vblank waits arm dead `PINGPONG_RD_PTR` IRQs (5x `ret:-110` per run), `autorefresh_busy` prints `invalid params`, and on a cold commit `sde_encoder_phys_cmd_tearcheck_config()` (`L1229-1241`) would silently skip programming `INTF_TEAR_*` without logging an error.
4. **Rank 4 — Sol's `0001`+`0002` candidate would abort/fail on Find X3:** Before offline compilation, static audit of [0001](../review-e5am-sol-a-only-fix-20261202/PATCHES/0001-msm-drm-quiesce-firmware-command-route.patch) + [0002](../review-e5am-sol-a-only-fix-20261202/PATCHES/0002-dispcc-kona-release-dsi0-handoff-votes.patch) caught three guaranteed bind-time aborts (`DSI_PHY_VERSION_4_1 != DSI_PHY_VERSION_4_0`, `pp[i]->ops.setup_autorefresh == NULL`, and 3 un-opted-out RCGs keeping `pll_on=1 -> -EBUSY`) plus the silent `SDE_INTF_TE` omission.

---

## 1. Raw Run Evidence Timeline (E5al / E5am / E5an)

| Event | E5al (`5c98f545`, no `takeover_off`, unpatched `dispcc`) | E5am (`ce08366f`, helper `takeover_off`, unpatched `dispcc`) | E5an (`f86f096c`, helper `takeover_off`, 4-branch `dispcc`) |
|---|---|---|---|
| Discovered route | `2.926834 s`: `ctl=1 lm=2 dsc=2` (`L3022`) | `3.086684 s`: `ctl=1 lm=2 dsc=2` (`L3023`) | `3.081474 s`: `ctl=1 lm=2 dsc=2` (`L3024`) |
| Debugfs guard | `3.305386 s`: `enable=0 panic=0 ok=1` (`L3114`) | `3.457726 s`: `enable=0 panic=0 ok=1` (`L3115`) | `3.548518 s`: `enable=0 panic=0 ok=1` (`L3155`) |
| `takeover_off` | N/A | `3.492940->3.493406 s` (**0.466 ms**, `L3118-3119`) | `3.581659->3.582143 s` (**0.484 ms**, `L3317-3318`) |
| Frame A `SETCRTC` | `3.337925->3.475342 s` (`L3117, L3340`) | `3.993543->4.141735 s` (`L3753, L4292`) | `4.082336->4.223378 s` (`L4246, L4414`) |
| `autorefresh_busy` | `3.339890 s`: `invalid params` (`L3119`) | `3.995659 s`: `invalid params` (`L3757`) | `4.084433 s`: `invalid params` (`L4249`) |
| Pre-kickoff bit clk | Not logged (`no DMS`) | `3.997806 s`: `dsi bit clk has been configured to 0` (`L3762`) | `4.087119 s`: `dsi bit clk has been configured to 0` (`L4250`) |
| FIFO underflows | **12x** at `3.341617–3.346261 s` (`L3120-3131`) | **5x** at `3.999644–4.002594 s` (`L3778-3800`) | **5x** at `4.089628–4.092550 s` (`L4252-4256`) |
| Vblank waits | **5x** `-110` at `3.570802–3.954799 s` | **5x** `-110` at `4.234667–4.618653 s` | **5x** `-110` at `4.325438–4.717469 s` |
| ESD PHY warning | `8.427430 s`: `PLL turned on before configuring PHY` (`L6969`) | `9.195337 s`: `PLL turned on before configuring PHY` (`L7102`) | `9.198135 s`: `PLL turned on before configuring PHY` (`L6860`) |
| ESD clock failure | `8.429033 s`: `pclk0_clk_src: rcg didn't update ... 500 us` (`L6989`) | Suppressed (`pclk0` rate cached by DMS on A) | **`9.198864 s` & `9.418528 s`: `disp_cc_mdss_byte0_clk: status stuck at 'off' after 200 us` (`rc=-16`)** (`L6874, L6939`) |
| ESD status / recovery | `8.644547 s`: `PANEL_DEAD` -> force reset (`81c9d21c`) | `9.408937 s`: `PANEL_DEAD` -> force reset (`71c13214`) | `9.426857 s`: `PANEL_DEAD` -> force reset (`e15f5f4b`) |

Sources: [E5al log](../e4f-e5al-run-20261202T073256Z/oplusreserve5-post.img.parsed/reserve5-log.txt), [E5am log](../e4f-e5am-run-20261202T075617Z/oplusreserve5-post.img.parsed/reserve5-log.txt), [E5an log](../e4f-e5an-run-20261202T080903Z/oplusreserve5-post.img.parsed/reserve5-log.txt).

---

## 2. Detailed Root-Cause Analysis (Question 1)

### Rank 1: `takeover_off` Neutered in In-Place State Duplication (`sde_crtc` + `sde_connector`)
When `fx3-drm-test` issues `SETCRTC(crtc=126, fb=0, mode_valid=0)` (`takeover_off`), DRM calls `drm_atomic_get_crtc_state()` and `drm_atomic_get_connector_state()`, invoking the driver's `.atomic_duplicate_state` hooks:
- `sde_crtc_duplicate_state()` (`msm/sde/sde_crtc.c:4960-4967`) sees `old_cstate->cont_splash_populated == true`, and **mutates the live `crtc->state` in place** before duplicating: sets `plane_mask = 0`, `connector_mask = 0`, `encoder_mask = 0`, `enable = false`, and clears `cont_splash_populated = false`.
- `sde_connector_atomic_duplicate_state()` (`msm/sde/sde_connector.c:1556-1559`) sees `c_oldstate->cont_splash_populated == true` and **clears `connector->state->crtc = NULL`** in place.

Because the old connector state saved into the atomic transaction now has `old_conn_state->crtc == NULL`, `msm_disable_outputs()` (`msm/msm_atomic.c:205-206`) immediately executes `continue;` and **never calls** `dsi_bridge_disable()`, `sde_encoder_virt_disable()`, or `dsi_bridge_post_disable()`:
- The entire `takeover_off` ioctl completes in **0.466 ms** (E5am `L3118-3119`) / **0.484 ms** (E5an `L3317-3318`), instead of the tens/hundreds of milliseconds required for a genuine display disable + panel off-commands + regulator/clock teardown.
- `sde_encoder_phys_cmd->cont_splash_enabled` and `display->is_cont_splash_enabled` stay set, or if `sde_crtc_disable` cleared `cont_splash_enabled` only on CRTC/MDP without invoking DSI bridge disable, Frame A enters `dsi_display_prepare()` (`msm/dsi/dsi_display.c:8886-8996`) and `dsi_display_enable()` (`msm/dsi/dsi_display.c:9346-9369`) with:
  - `is_skip_op_required(display) == true` (`L108`) -> skips `dsi_panel_pre_prepare()`, skips `dsi_display_soft_reset()`, skips `dsi_panel_prepare()` (reset GPIO 75 never pulsed), skips `dsi_panel_enable()` (`DSI_CMD_SET_ON` never sent), skips `dsi_panel_update_pps()` (`DSI_CMD_SET_PPS` never sent), and returns early at `L9368`.
  - Meanwhile in `sde_encoder_phys_cmd_enable()` (`msm/sde/sde_encoder_phys_cmd.c:1416-1420`), `phys_enc->enable_state` is still `SDE_ENC_ENABLED`, so `sde_encoder_phys_cmd_enable_helper()` never runs either.
- Why `pclk0` RCG WARN vanished in E5am/E5an: Frame A on a freshly cleared/DMS state (`dsi bit clk has been configured to 0` at `3.997806 s` in E5am) ran `dsi_display_pre_kickoff()` while the bootloader PLL was still running, configuring `disp_cc_mdss_pclk0_clk_src` (`110.08 MHz`) in CCF's rate cache so the `t=9.2 s` ESD worker short-circuited `clk_set_rate(pclk0)`. Why underflows dropped from 12 to 5: `takeover_off` still called `sde_crtc_disable()` which tore down the inherited boot plane/MDP state cleanly before Frame A ran, reducing the first-transfer burst race, while still leaving the panel, DSI PHY, DSC/PPS, and PLL uninitialized.

### Rank 2: E5an Missed the 3 DSI0 RCG Parents (`byte0_clk_src`, `esc0_clk_src`, `pclk0_clk_src`)
`dispcc-sm8250.c:1861` registers `.sync_state = disp_cc_sm8250_sync_state`. CCF's `clk_core_hold_state()` (`drivers/clk/clk.c:1891-1903`) walks **every** registered clock whose `.ops->is_enabled()` returns true at probe (`boot_enabled = true`) and calls `clk_core_prepare_enable()` unless `CLK_DONT_HOLD_STATE` is set on **that individual clock**:
- In `drivers/clk/qcom/clk-rcg2.c`, `clk_byte2_ops` (`L1132`), `clk_rcg2_ops` (`L449`), and `clk_pixel_ops` (`L1232`) **all set `.is_enabled = clk_rcg2_is_enabled`**.
- E5an (`0002`) only added `CLK_DONT_HOLD_STATE` to the 4 leaf branches (`byte0_clk`, `byte0_intf_clk`, `esc0_clk`, `pclk0_clk`) and **omitted their 3 boot-active RCG parents**:
  - `disp_cc_mdss_byte0_clk_src` (`dispcc-sm8250.c:300`, `clk_byte2_ops`)
  - `disp_cc_mdss_esc0_clk_src` (`dispcc-sm8250.c:806`, `clk_rcg2_ops`)
  - `disp_cc_mdss_pclk0_clk_src` (`dispcc-sm8250.c:885`, `clk_pixel_ops`)
  (Note: `disp_cc_mdss_byte0_div_clk_src` at `L1018` uses `clk_regmap_div_ops` which has `.is_enabled == NULL`, so CCF treats `boot_enabled = false` and does not hold it; `mdss-pll.ko` has no `sync_state`.)
- **Direct E5an smoking-gun proof (`reserve5-log.txt:L6860-6986`):** Allowing `disp_cc_mdss_byte0_clk` (leaf) to unhold let the leaf branch gate off after Frame A, **while the 3 RCG parents kept `dsi0pll_vco_clk.prepare_count >= 2`**. Consequently, `vco_7nm_unprepare()` (`dsi_pll_7nm.c:1510`) never ran and `PHY_CMN_PLL_CNTRL` remained `1`. At `t=9.198135 s`, the ESD worker triggered `dsi_phy_hw_v4_0_enable()` -> printed `PLL turned on before configuring PHY` -> zeroed `PHY_CMN_PLL_CNTRL` -> `dsi_link_hs_clk_start()` called `clk_prepare_enable(byte_clk)`. Because CCF thought `dsi0pll_vco_clk` was still prepared/enabled through the held RCGs, `vco_7nm_prepare()` was skipped, leaving the PLL **dead in hardware**, so `clk_branch2_enable(disp_cc_mdss_byte0_clk)` timed out at `t=9.198864 s`:
  `disp_cc_mdss_byte0_clk: status stuck at 'off' after 200 us` (`CMD_RCGR: 0x80000000`, `CFG_RCGR: 0x00000101`, `CBCR: 0x80000001`, `WARNING drivers/clk/qcom/clk-branch.c:120`, `Failed to enable dsi byte clk, rc=-16`) -> `Command transfer failed` -> `PANEL_DEAD`.

### Rank 3: Missing `SDE_INTF_TE` & `INTF_TEAR` IRQ Wiring on 5.15 `msm_drm.ko` + Kona DTB
On Find X3 (`sde hardware revision:0x60000000`, `SDE_HW_VER_600`):
1. `msm/sde/sde_hw_catalog.c:3887-3888` only sets `SDE_PINGPONG_TE` when `major_version < SDE_HW_MAJOR(SDE_HW_VER_500)`. On Kona (`major_version = 6`), all `hw_pp->ops.{setup_tearcheck,enable_tearcheck,setup_autorefresh,get_autorefresh}` are `NULL` (`msm/sde/sde_hw_pingpong.c:472-482`).
2. `msm/sde/sde_hw_catalog.c:906,2367-2379` only sets `SDE_INTF_TE` and registers `SDE_INTR_HWBLK_INTF_TEAR` if DT property `qcom,sde-intf-tear-irq-off` is present and non-zero.
3. Both Find X3's stock DTB ([boot-dtb.dts](../boot-unpack/boot-dtb.dts#L18863-L18868)) and [dtb-e5s-display.dtb](../review-e5t-dsi-build-20261202/dtb-e5s-display.dtb) have `qcom,sde-intf-off = <0x6b000 0x6b800 0x6c000 0x6c800>` and `qcom,sde-intf-size = <0x2b8>` (covering `INTF_TEAR_*` `0x280..0x2b4`), **without** `qcom,sde-intf-tear-irq-off`. Stock 4.19's kernel ([boot-unpack/kernel](../boot-unpack/kernel)) hardcoded the Kona tear IRQ offsets `MDSS_INTF_TEAR_1_INTR = 0x6e800` and `MDSS_INTF_TEAR_2_INTR = 0x6e900` (`clr=0x6e808/0x6e908`, `en=0x6e800/0x6e900`, `status=0x6e804/0x6e904`, dumped from `0x2321c90..0x2321d04`).
4. Without `SDE_INTF_TE`, `phys_enc->has_intf_te` is `false` in `sde_encoder_phys_cmd_init()` (`L2398`), producing four immediate defects:
   - `sde_encoder_phys_cmd_init` (`L2431-2456`) binds dead `SDE_IRQ_TYPE_PING_PONG_RD_PTR` / `AUTO_REF` / `WR_PTR` IRQs -> **every single vblank wait times out (`enc31 wait for vblank failed ret:-110`, 5x in every E5al/E5am/E5an run)**.
   - `_sde_encoder_phys_wait_for_vsync_on_autorefresh_busy()` (`L1586-1589`) sees `hw_intf->ops.get_autorefresh_status == NULL` and prints `invalid params` in every run.
   - `_sde_encoder_phys_disable_autorefresh()` (`L139-142`) and `sde_encoder_phys_cmd_connect_te()` (`L1463-1471`) become silent no-ops.
   - On a cold enable, `sde_encoder_phys_cmd_tearcheck_config()` (`L1229-1241`) hits `!phys_enc->hw_pp->ops.setup_tearcheck`, logs only `SDE_DEBUG_CMDENC("tearcheck not supported\n")` (invisible at default loglevel), and returns early **without programming `INTF_TEAR_*` or enabling tearcheck** (`INTF_TEAR_TEAR_CHECK_EN`).

### Rank 4: Pre-Build Audit of Sol's `0001` + `0002` Candidate
Auditing [review-e5am-sol-a-only-fix-20261202](../review-e5am-sol-a-only-fix-20261202/FIX-PLAN.md) against the exact source and DTB caught three fatal abort bugs plus the missing `SDE_INTF_TE` wiring:

| Defect in Sol's Candidate | Location | Exact Failure on Find X3 | E5ao Fix |
|---|---|---|---|
| **Bug 1: PHY version mismatch** | `0001` (`dsi_display.c`: `phy->hw.version != DSI_PHY_VERSION_4_0`) | Find X3 DTB specifies `"qcom,dsi-phy-v4.1"` -> `DSI_PHY_VERSION_4_1` (`dsi_phy.c:51-57,96-97`); returns `-EOPNOTSUPP` (`-95`) at bind -> `cold_takeover_abort rc=-95`. | Accept `DSI_PHY_VERSION_4_0 .. DSI_PHY_VERSION_4_3_2` (all use `dsi_catalog_phy_4_0_init`). |
| **Bug 2: `pp[i]->ops.setup_autorefresh` check** | `0001` (`sde_rm.c`: `if (!pp[i] \|\| !pp[i]->ops.setup_autorefresh) return -EOPNOTSUPP;`) | Always `NULL` on `SDE_HW_VER_600` (`SDE_PINGPONG_TE` unset for `major >= 5`) -> `cold_takeover_abort rc=-95`. | Require `intf->ops.setup_autorefresh`, call `intf->ops.enable_tearcheck(intf, false)`, and only call `pp[i]->ops.setup_autorefresh` if non-NULL. |
| **Bug 3: 3 DSI0 RCG parents missing** | `0002` (`dispcc-sm8250.c`) | `clk_core_hold_state()` pins `dsi0pll_vco_clk` via the 3 RCGs -> `boot_link_dropped pll_on=1` -> `cold_takeover_abort rc=-16` (or `status stuck at 'off'` on ESD). | Add `CLK_DONT_HOLD_STATE` to all **7** clocks (`3` RCGs + `4` leaf branches). |
| **Bug 4: Missing `SDE_INTF_TE` & quiet TE skip** | `sde_hw_catalog.c`, `sde_encoder_phys_cmd.c` | Without DT `qcom,sde-intf-tear-irq-off`, `has_intf_te=0` -> vblank `-110`, silent tearcheck skip at `L1229-1241`. | Fallback `0x6e800` (`INTF_1`) / `0x6e900` (`INTF_2`) for Kona DSI + `SDE_ERROR` if tearcheck ops are ever missing. |

Confirmed sound in Sol's `0001` architecture: `sde_kms_postinit()` (`sde_kms.c:2444-2453`, run after `sde_kms_cont_splash_config()` in `msm_drv.c:989-1031`) sets bus quotas and calls `pm_runtime_put_sync()` to balance `msm_mdss_init()` when `num_splash_displays` drops to 0; `dsi_display_cont_splash_res_disable()` matches probe's regulator vote; `sde_hw_ctl_clear_all_blendstages()` (`sde_hw_ctl.c:955-974`) clears `CTL_FETCH_PIPE_ACTIVE`; `dsi_ctrl_enable_status_interrupt()` returns cleanly when `irq_num == -1`; and [panel_id07.dts](../extracted-nodes/panel_id07.dts) omits `qcom,suspend-ulps-enabled` and `qcom,mdss-dsi-lp11-init`.

---

## 3. Optical Left Vertical Band + Black Right Half Analysis (Question 4)

### Panel & Datapath Geometry
From [panel_id07.dts](../extracted-nodes/panel_id07.dts#L88-L171) (`timing@sdc_fhd_120`):
- Active resolution: `1080 x 2412` @ `120 Hz`, `30 bpp` wire format, `clockrate = 825600000` Hz across 4 lanes (`lane_map_0123`).
- Split topology: `2 LM / 2 DSC / 1 INTF` (`qcom,lm-split = <540 540>`, `qcom,mdss-dsc-encoders = <2>`).
- DSC parameters: `slice_width = 540`, `slice_height = 36`, `slice_per_pkt = 2`, `10 bpc`, `8 bpp`, block prediction enabled.
- Initialization semantics: `qcom,mdss-dsi-on-command` runs in `dsi_lp_mode` and sends the 90-byte PPS payload (`0x9e`), `0x9d 01`, `0x11` (Sleep Out + 120 ms wait), `2a 0..1079`, `2b 0..2411`, followed by `0x29` in `post-on-backlight`.

### Why the Left Band + Black Right Half Appeared (Software + Transport Coupling)
Photography alone cannot prove a single register value, because the visual artifact is **not** persistent panel hardware damage (confirmed clean on normal reboot). Across E5am/E5an, `takeover_off` tore down the active boot plane (`sde_crtc_disable()`, turning the right/unwritten areas dark as GRAM was cleared or starved), while Frame A executed **over an uninitialized command-mode DSI/panel pipeline**:
1. **Panel cold init & PPS skipped (`is_skip_op_required == true`):** Because `takeover_off` never invoked `dsi_bridge_disable` (`sde_connector.c:1556-1559`), the panel never received hardware reset (GPIO 75), `DSI_CMD_SET_ON`, or `DSI_CMD_SET_PPS` for FHD `1080x2412` (`540x36` slices). Frame A hit the panel DDIC through `DSI_MODE_FLAG_DMS` (`dsi bit clk has been configured to 0` at `3.997 s` / `4.087 s`) with leftover bootloader PHY/DSC/host state.
2. **Five HS data-lane FIFO underflows (`t=3.999–4.003 s` / `4.089–4.093 s`) + dead vblank/TE sync (`5x ret:-110`):** With `has_intf_te == false` and an unreset PHY/PLL handoff, MDP/DSC transfer bursts starved the DSI lane FIFOs on the first transfer while `sde_encoder_wait_for_event` timed out waiting for `PING_PONG_RD_PTR`. An aborted/underflowing split `540+540` dual-DSC stream stalls or corrupts slice packets mid-line, which naturally manifests spatially along the left half (`x < 540` / initial slice stream) while the remainder of the frame never lands cleanly in GRAM.

### Discriminating Runtime Markers for E5ao
With E5ao's cold quiesce (`FX3SEL E5AO`) and `fx3-drm-test.c` active, any residual optical artifact is immediately localized without guesswork:

| Subsystem Hypothesis | Primary Discriminating Markers in E5ao |
|---|---|
| **CTL / Boot Route Quiesce** | `FX3SEL E5AO boot_ctl`, `boot_ctl_stopped id=1` (0 after `CTL_SW_RESET`, `CTL_DSC_ACTIVE == 0`, `CTL_FETCH_PIPE_ACTIVE == 0`). Failure triggers `cold_takeover_abort`. |
| **PHY / PLL / CCF Hold** | `FX3SEL E5AO boot_pll_on=<n> phy_ver=3`, `boot_link_dropped rc=0 pll_on=0`, and passive `clock_count` at `before_a` showing **all 7 DSI0 clocks + `dsi0pll_vco_clk` at `prepare=0 enable=0`**, followed by no `PLL turned on before configuring PHY` or `status stuck at 'off'` at `t~9 s`. |
| **Kona TE / Vblank Wiring** | `FX3SEL E5AO intf_te_fallback intf=1 off=0x6e800`, absence of `autorefresh_busy:1587 invalid params`, absence of `enc31 wait for vblank failed ret:-110`, absence of `missing tearcheck ops`, and non-zero MDP IRQ counts in `/proc/interrupts`. |
| **Panel Reset / Init / PPS** | `FX3SEL E5AO panel_reset steps=3`, `FX3SEL E5AO pps_first rc=0 pic=1080x2412 slice=540x36 bpc=10 bpp_x16=128 ... slices_per_packet=2`, `cold_dsi_enable rc=0`, followed at idle (`~8.5-9.8 s`) by `FX3SEL E5AO delayed_status conn=32 rc=1` (`0x0a == 0x9f` HS reg read succeeds). |
| **DSI Stream / DSC / Underflow** | `FX3SEL E5AO link_request ... wire_bpp=30 ... byte=103200000 byte_intf=51600000 pix=110080000 override=825600000`, `FX3SEL E5AO stream_first h=1080 v=2412 ... dsc=1 ...`, and absence of `FX3SEL E5AO fifo_first`. |

If `cold_dsi_enable rc=0`, `pps_first rc=0`, zero `fifo_first`, zero `vblank failed`, and `delayed_status rc>0` all pass while optical distortion persists in video, the bug is strictly narrowed to **panel command/DDIC timing/DSC slice packing** (comparing cold vs stock init bytes/ordering) rather than clock holds, TE IRQs, or bootloader splash contention.

---

## 4. Minimal Next Change Comparison (Question 2)

| Option | Description | Assessment | Verdict |
|---|---|---|---|
| **A. E5ao Corrected Bind-Time Quiesce + Kona `SDE_INTF_TE` + 7-Clock `dispcc` (RAM `fastboot boot`)** | Quiesce CTL1 + INTF1 autorefresh cleanly at bind (`DSI_PHY_VERSION_4_1` supported, `intf` autorefresh instead of `pp`, Kona `0x6e800`/`0x6e900` INTF TE IRQ fallback), release all 7 DSI0 clock holds so `dsi0pll_vco_clk` unprepares cleanly, keep private debugfs guard + 1-frame legacy `SETCRTC`. | Directly resolves **all three root causes** cleanly in one reversible RAM-only boot (`boot` `sde11` untouched). | **RECOMMENDED** |
| **B. Helper-Only / Regulator-Toggle Workarounds** | Repeated `SETCRTC` off/on or adding userspace delays/mode switches without kernel `cont_splash` quiesce. | Already disproven by E5am/E5an: `sde_crtc_duplicate_state` / `sde_connector_atomic_duplicate_state` mutate state in place so `msm_disable_outputs` never runs, and `SDE_INTF_TE` / 3 RCG holds remain broken. | **REJECTED** |
| **C. Persistent `fastboot flash boot` + Normal Reboot (`sde11`)** | Flash test image to single `boot` partition (`sde11`, stock backup `edc59e6a...`) to avoid bootloader fastboot UI during boot. | Even on a normal non-fastboot boot, Find X3's bootloader still initializes display and hands off `cont_splash` (CTL1 / 2 LM / 2 DSC / DSI0 PLL active). Therefore, a flashed normal reboot hits **the exact same Root Causes #1, #2, and #3**, while adding persistent partition flash risk and slower recovery (`fastboot flash boot` back to stock). Temporary `fastboot boot` already cleanly exercises real takeover once CTL1 is quiesced at bind. | **EXPLICITLY REJECTED** |
