# E5ao independent analysis — Find X3 command-mode DSI bring-up

## Scope and bottom line

This is a read-only review of the E5al/E5am/E5an evidence, the E5t vendor
`msm_drm` source, the r47 DRM/CCF source, and the Sol/Opus plans. I did not
run ADB/fastboot, mount an image, build a module, or change the device.

**The next change should be Sol's coordinated cold takeover, not another
isolated clock tweak and not a persistent flash.** The strongest evidence says
that the helper's CRTC-off transaction removes the visible fastboot UI but
does not retire the continuous-splash state machine. The following A commit
therefore takes the splash shortcuts in DSI: it does not perform the cold
panel/PHY/host/PPS sequence and does not apply the link rates/PLL setup. The
five underflows and the left-band partial frame are downstream of that. A
residual CTL/autorefresh route and an inherited PLL are the two remaining
co-factors that must be made explicitly quiescent before cold init.

The E5an `CLK_DONT_HOLD_STATE` experiment is a useful negative result: the
four dispcc branch flags alone do not change the first-frame failure. They
remain useful as an enabler for the explicit link-drop/PLL-clear step, but are
not a standalone fix.

## What the three runs establish

| Run | What changed | What it proves |
|---|---|---|
| E5al | Guarded legacy SETCRTC A, no takeover | A can return 0 and match in GETCRTC while the transport is broken: 12 HS FIFO underflows, later pclk0 RCG timeout and PANEL_DEAD. KMS/atomic/B are not the first-order problem. |
| E5am | Helper CRTC-off, 500 ms gap, then A | The fastboot UI disappears, underflows drop 12 -> 5, and the pclk0 RCG warning disappears. A still has five underflows, a late PLL-on warning, PANEL_DEAD, and a left-band partial frame. Removing the UI is necessary but not sufficient. |
| E5an | Only `dispcc-sm8250.ko` changed; `CLK_DONT_HOLD_STATE` on pclk0/byte0/byte0_intf/esc0 | Same five underflows, PLL-on warning, PANEL_DEAD, and optical band. A CCF branch hold by itself is not the first-frame root cause. |

Evidence: [E5al finding](/home/bruce/kernel_build/fx3_device_analysis/review-e5al-legacy-setcrtc-20261202/FINDING.md),
[E5am finding](/home/bruce/kernel_build/fx3_device_analysis/review-e5am-opus-takeover-20261202/FINDING.md),
[E5an finding](/home/bruce/kernel_build/fx3_device_analysis/review-e5an-sol-dispcc-20261202/FINDING.md).

## Source-level mechanism

### 1. The helper's off transaction does not select the cold DSI path

The DSI skip predicate is `is_cont_splash_enabled || trusted_vm_env`
([dsi_display.c:103-109](/home/bruce/kernel_build/fx3_device_analysis/review-e5t-dsi-build-20261202/src/display-drivers/msm/dsi/dsi_display.c#L103)).
The flag is cleared by `dsi_display_splash_res_cleanup()`
([dsi_display.c:5858-5878](/home/bruce/kernel_build/fx3_device_analysis/review-e5t-dsi-build-20261202/src/display-drivers/msm/dsi/dsi_display.c#L5858)),
not by the CRTC-disable/unprepare path. The normal bridge order is
`set_mode -> prepare -> enable -> splash_res_cleanup`
([dsi_drm.c:195-261](/home/bruce/kernel_build/fx3_device_analysis/review-e5t-dsi-build-20261202/src/display-drivers/msm/dsi/dsi_drm.c#L195)).
Thus a CRTC-off followed by A can still enter A with the DSI splash flag set.

There is also direct evidence on the SDE side. During E5am A, the log contains
`_sde_encoder_phys_wait_for_vsync_on_autorefresh_busy:1587 ... invalid params`
at 3.995659 s
([reserve5-log.txt:2180](/home/bruce/kernel_build/fx3_device_analysis/e4f-e5am-run-20261202T075617Z/oplusreserve5-post.img.parsed/reserve5-log.txt#L2180)).
The caller is guarded by `if (phys_enc->cont_splash_enabled)`
([sde_encoder_phys_cmd.c:1642-1643](/home/bruce/kernel_build/fx3_device_analysis/review-e5t-dsi-build-20261202/src/display-drivers/msm/sde/sde_encoder_phys_cmd.c#L1642)).
The message itself is only the missing `get_autorefresh_status` op guard
([sde_encoder_phys_cmd.c:1581-1587](/home/bruce/kernel_build/fx3_device_analysis/review-e5t-dsi-build-20261202/src/display-drivers/msm/sde/sde_encoder_phys_cmd.c#L1581));
it is **not** a TE error. It is positive evidence that a physical-encoder
splash flag survived into the A kickoff.

The normal encoder disable does reset/unbind CTL, mixers, ping-pong and DSC
([sde_encoder.c:3564-3650](/home/bruce/kernel_build/fx3_device_analysis/review-e5t-dsi-build-20261202/src/display-drivers/msm/sde/sde_encoder.c#L3564)),
which explains why the fastboot UI disappears. It does not, however, prove
that all DSI/PHY/PLL and SDE splash state was retired. The boot-time code sets
`phys->cont_splash_enabled = true`
([sde_encoder.c:6861](/home/bruce/kernel_build/fx3_device_analysis/review-e5t-dsi-build-20261202/src/display-drivers/msm/sde/sde_encoder.c#L6861));
the E5am trace shows that this state must be checked, not assumed away.

### 2. With splash active, the cold panel/PHY/PPS sequence is skipped

`dsi_display_prepare()` skips `dsi_panel_pre_prepare()` when
`is_skip_op_required()` is true
([dsi_display.c:8890-8915](/home/bruce/kernel_build/fx3_device_analysis/review-e5t-dsi-build-20261202/src/display-drivers/msm/dsi/dsi_display.c#L8890)).
It still calls PHY/controller helpers, but passes `skip_op=true` into the
PHY/host paths, so the physical programming is skipped
([dsi_display.c:8935-8968](/home/bruce/kernel_build/fx3_device_analysis/review-e5t-dsi-build-20261202/src/display-drivers/msm/dsi/dsi_display.c#L8935),
[dsi_display.c:3512-3524](/home/bruce/kernel_build/fx3_device_analysis/review-e5t-dsi-build-20261202/src/display-drivers/msm/dsi/dsi_display.c#L3512),
[dsi_phy.c:1006-1048](/home/bruce/kernel_build/fx3_device_analysis/review-e5t-dsi-build-20261202/src/display-drivers/msm/dsi/dsi_phy.c#L1006)).
It then skips the explicit controller soft reset and `dsi_panel_prepare()`
([dsi_display.c:8974-8997](/home/bruce/kernel_build/fx3_device_analysis/review-e5t-dsi-build-20261202/src/display-drivers/msm/dsi/dsi_display.c#L8974)).

`dsi_display_enable()` has an early continuous-splash return. It enables the
command engine, cleans up splash clocks, marks the panel initialized, and
returns **before** `dsi_panel_enable()`, `dsi_panel_update_pps()`, and the
normal command-engine sequence
([dsi_display.c:9346-9368](/home/bruce/kernel_build/fx3_device_analysis/review-e5t-dsi-build-20261202/src/display-drivers/msm/dsi/dsi_display.c#L9346))
versus the cold path at
[dsi_display.c:9382-9451](/home/bruce/kernel_build/fx3_device_analysis/review-e5t-dsi-build-20261202/src/display-drivers/msm/dsi/dsi_display.c#L9382).
The skipped panel operations are the board reset/PRE_ON sequence
([dsi_panel.c:5384-5418](/home/bruce/kernel_build/fx3_device_analysis/review-e5t-dsi-build-20261202/src/display-drivers/msm/dsi/dsi_panel.c#L5384)),
ON/CMD_ON ([dsi_panel.c:5787-5835](/home/bruce/kernel_build/fx3_device_analysis/review-e5t-dsi-build-20261202/src/display-drivers/msm/dsi/dsi_panel.c#L5787)),
PPS ([dsi_panel.c:5213-5261](/home/bruce/kernel_build/fx3_device_analysis/review-e5t-dsi-build-20261202/src/display-drivers/msm/dsi/dsi_panel.c#L5213)),
and POST_ON ([dsi_panel.c:5897-5915](/home/bruce/kernel_build/fx3_device_analysis/review-e5t-dsi-build-20261202/src/display-drivers/msm/dsi/dsi_panel.c#L5897)).

The clock manager also short-circuits the actual rate programming while its
splash flag is set
([dsi_clk_manager.c:350-371](/home/bruce/kernel_build/fx3_device_analysis/review-e5t-dsi-build-20261202/src/display-drivers/msm/dsi/dsi_clk_manager.c#L350)).
It skips PHY configure and PLL toggle on link enable
([dsi_clk_manager.c:663-667](/home/bruce/kernel_build/fx3_device_analysis/review-e5t-dsi-build-20261202/src/display-drivers/msm/dsi/dsi_clk_manager.c#L663));
the DSI wrappers independently return early when `is_skip_op_required()`
([dsi_display.c:3137-3168](/home/bruce/kernel_build/fx3_device_analysis/review-e5t-dsi-build-20261202/src/display-drivers/msm/dsi/dsi_display.c#L3137)).
So "the mode asked for 825.6 MHz" is not evidence that the PHY/RCGs were
programmed to it.

The `dsi bit clk has been configured to 0` line is not a measured zero rate.
It prints `display->cached_clk_rate` after a force-update
([dsi_display.c:5899-5910](/home/bruce/kernel_build/fx3_device_analysis/review-e5t-dsi-build-20261202/src/display-drivers/msm/dsi/dsi_display.c#L5899));
E5am logs the 825.6 MHz mode request 3 ms earlier
([reserve5-log.txt:2178](/home/bruce/kernel_build/fx3_device_analysis/e4f-e5am-run-20261202T075617Z/oplusreserve5-post.img.parsed/reserve5-log.txt#L2178)).

### 3. The late PLL warning is a status-worker consequence, not the first-A cause

E5am's warning is at 9.195 s, after A and after the five underflows
([reserve5-log.txt:9856](/home/bruce/kernel_build/fx3_device_analysis/e4f-e5am-run-20261202T075617Z/oplusreserve5-post.img.parsed/reserve5-log.txt#L9856)).
The same worker is in `dsi_display_check_status()`
([reserve5-log.txt:9858](/home/bruce/kernel_build/fx3_device_analysis/e4f-e5am-run-20261202T075617Z/oplusreserve5-post.img.parsed/reserve5-log.txt#L9858)).
That path turns all DSI clocks on
([dsi_display.c:1383](/home/bruce/kernel_build/fx3_device_analysis/review-e5t-dsi-build-20261202/src/display-drivers/msm/dsi/dsi_display.c#L1383));
on the LP-clock side it can call `dsi_display_phy_idle_on()` and then
`dsi_phy_idle_ctrl()`, which invokes `phy->hw.ops.enable()`
([dsi_display.c:2690-2701](/home/bruce/kernel_build/fx3_device_analysis/review-e5t-dsi-build-20261202/src/display-drivers/msm/dsi/dsi_display.c#L2690),
[dsi_phy.c:1147-1175](/home/bruce/kernel_build/fx3_device_analysis/review-e5t-dsi-build-20261202/src/display-drivers/msm/dsi/dsi_phy.c#L1147)).
The v4 PHY enable warns if `DSIPHY_CMN_PLL_CNTRL.bit0` is still set
([dsi_phy_hw_v4_0.c:118-125](/home/bruce/kernel_build/fx3_device_analysis/review-e5t-dsi-build-20261202/src/display-drivers/msm/dsi/dsi_phy_hw_v4_0.c#L118),
[dsi_phy_hw_v4_0.c:519-528](/home/bruce/kernel_build/fx3_device_analysis/review-e5t-dsi-build-20261202/src/display-drivers/msm/dsi/dsi_phy_hw_v4_0.c#L519)).
The subsequent status read fails and reports PANEL_DEAD
([reserve5-log.txt:9866-9871](/home/bruce/kernel_build/fx3_device_analysis/e4f-e5am-run-20261202T075617Z/oplusreserve5-post.img.parsed/reserve5-log.txt#L9866),
[sde_connector.c:3162-3202](/home/bruce/kernel_build/fx3_device_analysis/review-e5t-dsi-build-20261202/src/display-drivers/msm/sde/sde_connector.c#L3162)).

Therefore the PLL warning is evidence of bad handoff/idle-restart state. It
does not explain the earlier 4.0 s underflows, and E5an shows that changing
the dispcc hold flags alone does not clear it.

### 4. CTL/autorefresh teardown is improved but not proven

The E5am helper's off path goes through the normal physical disable, which
resets CTL, unbinds ping-pong/DSC and flushes/starts the cleared path. That
accounts for the removed fastboot UI and the lower underflow count. But the
normal disable does not provide a readback that the inherited command route
is inactive, and the A trace still has a physical-encoder splash flag. The
`invalid params` line also shows that the INTF autorefresh query is absent on
this Kona path, so a software "autorefresh is off" inference is not a safe
substitute for explicitly disabling both INTF and ping-pong autorefresh and
checking CTL state.

Sol's `sde_rm_quiesce_boot_cmd()` does exactly that: validate one CTL1/INTF1
command route with two LMs/two DSCs, disable INTF/PP autorefresh, bound the
pending-start drain, reset CTL, clear blend/INTF/DSC/flush state, and read it
back. This is the right way to remove the remaining route ambiguity before
cold init.

### 5. DSC/PPS and link-rate values are not the leading suspects

The ID07 FHD120 mode is internally consistent with the stock reference:
1080x2412, 540x36 slices, two slices per packet, 10 bpc/8 bpp, two DSC
encoders, `lm-split = <540 540>`, and an 825.6 MHz link-rate override
([saved ID07 DT](/home/bruce/kernel_build/fx3_device_analysis/live/dt/base/soc/qcom,mdss_mdp@ae00000/qcom,mdss_dsi_oplus20061_samsung_1440_3216_dsc_cmd_dvt_id07)).
The DSI rate calculation uses that override
([dsi_ctrl.c:1033-1128](/home/bruce/kernel_build/fx3_device_analysis/review-e5t-dsi-build-20261202/src/display-drivers/msm/dsi/dsi_ctrl.c#L1033));
the compressed stream is programmed from the post-DSC packet/slice geometry
([dsi_ctrl_hw_cmn.c:545-672](/home/bruce/kernel_build/fx3_device_analysis/review-e5t-dsi-build-20261202/src/display-drivers/msm/dsi/dsi_ctrl_hw_cmn.c#L545)).
There is no evidence of a wrong PPS value. The stronger statement is that the
normal PPS/panel path was skipped.

## Ranked root causes

| Rank | Hypothesis | Confidence | Discriminating evidence |
|---|---|---|---|
| 1 | **Continuous-splash/DSI handoff state survives the helper off and forces the cold panel/PHY/host/PPS sequence to be skipped.** | **High / direct source + trace** | `phys_enc->cont_splash_enabled` survives into A; DSI `is_skip_op_required()` is true; no cold PRE_ON/ON/PPS path. This is the primary defect. |
| 2 | **Residual inherited CTL/autorefresh/fetch state still disturbs the first command frame.** | **Medium-high** | UI removal proves partial teardown, not a quiescent CTL. The A trace has the splash-only autorefresh query. Sol's explicit INTF/PP autorefresh disable, CTL reset and readback is the direct discriminator. |
| 3 | **Inherited DSI link/PHY/PLL ownership causes the late PHY/RCG failure and can also corrupt the first frame.** | **High for the late warning; medium for first A** | PLL enable bit is set when the status worker reconfigures PHY. E5an falsifies the branch-hold-only theory. Require `boot_link_dropped ... pll_on=0` before cold init. |
| 4 | **DSC/PPS or DSI stream geometry mismatch.** | **Low-medium as a value bug; high as a skipped operation** | The DT values are coherent, but PPS is not sent on the splash path. `pps_first` and `stream_first` will distinguish a programming error from the skip. A stable ~540-pixel half-frame would point at one of the two DSC/LM paths. |
| 5 | **Command-mode kickoff/TE logic.** | **Low-medium** | SETCRTC returns 0 and no kickoff timeout is logged. The invalid autorefresh message is a missing op, not a TE failure. If cold init and PPS succeed but underflows remain, capture CTL_START/RDPTR/TE and the raw FIFO class next. |
| 6 | **DSI byte/pixel clock rate is simply wrong.** | **Low as a standalone cause** | The 825.6 MHz request is present; the splash clock manager skips applying rates. The cached zero is not a measurement. Read individual `clk_rate`/counts before changing a rate. |
| 7 | **Panel scan failure or persistent panel damage.** | **Very low** | The owner reports a clean panel after normal reboot. The left band is a partial update, not evidence of a damaged panel. |

## What the left vertical band says

A stable band with black elsewhere means that **some** HS data reached the
panel and the panel can scan/update at least that region. It is inconsistent
with a completely dead PLL/link and with a panel that cannot scan. It is
consistent with a transfer that stopped early or with only one of the two
LM/DSC paths contributing a valid region.

Of the five proposed mechanisms, the immediate optical favorite is the
**CTL/dual-DSC path selection** (including one half not being flushed or
accepted), with byte/pixel-clock starvation next. A pure PPS value mismatch
is less likely because the stock tuple is coherent, a global PHY PLL failure
is unlikely to leave a stable localized band, and panel scan failure is the
least likely. This optical ranking does not replace the primary handoff
root cause; it says where to look if the cold-init fix exposes a residual
half-frame.

The ID07 FHD120 mode has two DSC encoders and `lm-split = <540 540>`. A band
whose width is approximately 540 pixels would strongly implicate one LM/DSC
half-path or its CTL/flush state. An irregular/corrupted band with lane-FIFO
underflows favors producer starvation/clock pacing. A full-width image with
wrong colors/geometry would favor PPS/DSC interpretation. A clean left region
with the rest black is not the expected signature of a global PLL failure.

For the next run, record full-panel video with a scale/ruler and measure the
band width, while capturing `fifo_first`, `stream_first`, `pps_first`,
`link_request`, the per-clock rate/count snapshots, and CTL/DSC state. The raw
FIFO decode is: error bits 14/15 = CMD_DMA/CMD_MDP underflow, bits 20-23 =
lane 0-3 HS underflow; raw `DSI_FIFO_STATUS` bits 7/10 and 19/23/27/31 carry
the same classes
([dsi_ctrl_hw.h:263-272](/home/bruce/kernel_build/fx3_device_analysis/review-e5t-dsi-build-20261202/src/display-drivers/msm/dsi/dsi_ctrl_hw.h#L263),
[dsi_ctrl_hw_cmn.c:1280-1322](/home/bruce/kernel_build/fx3_device_analysis/review-e5t-dsi-build-20261202/src/display-drivers/msm/dsi/dsi_ctrl_hw_cmn.c#L1280)).

## Minimal next change

Use the Sol cold-takeover design as one coordinated experiment:

1. At bind, validate and stop the inherited CTL1/INTF1 command route and its
   two LM/DSC paths; disable INTF/PP autorefresh and require CTL readback.
2. Drop the inherited DSI link vote while preserving the borrowed IOMMU
   mapping. Require the PHY PLL enable bit to clear; abort if it does not.
3. Publish an inactive KMS route. Let the normal cold path perform panel
   reset/PRE_ON/ON, PHY/PLL setup, host init, PPS, and command-engine enable.
4. Only then allow the guarded single A commit.

The dispcc `CLK_DONT_HOLD_STATE` flags belong in this experiment because the
explicit link drop must be able to reach the last unprepare. E5an proves they
are not sufficient alone; it does not make them useless in the coordinated
sequence.

Do **not** substitute a flag-only "force cold init" hack. E5am already shows
that partial teardown is not enough, and a flag-only change would leave the
CTL and PLL ownership questions unanswered. Do **not** use the E5am takeover
helper for this test; use Sol's cold-bind helper.

## Flash-boot/normal-reboot assessment

The persistent flash experiment is not the next discriminator. The helper
already removes the fastboot UI, and the remaining failure is the kernel's
splash-state/cold-init behavior. Flashing the test image and rebooting normally
would change the bootloader handoff as well as the boot medium, so a different
result would be ambiguous, while a persistent write adds recovery risk. It is
reasonable only as a later, separately approved experiment if the cold
takeover proves that the normal-boot handoff itself must be compared.

## Blockers and limits

- The Sol msm_drm patch is dry-run applicable to the pinned E5t source, but it
  has **not been compiled or booted**. The dry-run is not a build result.
- The Sol directory's `SHA256SUMS` is stale for
  `0001-msm-drm-quiesce-firmware-command-route.patch`: the manifest lists
  `6b7d3dcf...`, while the current file and the copy staged here hash to
  `9487b5ec...`. Use the staged file and its manifest, not the stale line.
- No live register dump proves which residual CTL/autorefresh bit or which
  PLL holder remains after E5am. The proposed one boot is designed to obtain
  those facts with positive stage markers and an abort on `pll_on=1`.
- If `cold_takeover_ready`, `panel_reset`, `pps_first rc=0`, and
  `cold_dsi_enable rc=0` all appear but the underflow/band remains, the
  handoff theory is falsified and the next investigation must be DSC/stream
  geometry, CTL/TE, or the dual-LM/dual-DSC path, not another blind clock
  change.
