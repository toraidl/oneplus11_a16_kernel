# Find X3 continuous-splash seamless handoff implementation (Rev 3 — post-wake-0x29 / ESD fix)

Date: 2026-12-07  
Target: PEDM00 / OP4E5D, SM8250 Kona, S6E3HC3 ID07 CMD-mode DSC panel  
Scope: offline `msm_drm.ko` analysis, rework, build and ABI verification only. No ADB, device access, repack or flash was performed.

## Result

Rebuilt `out/msm_drm.ko` on top of the complete boot-21 `display-fix/impl` lineage plus Rev 2 seamless cont-splash handoff and Rev 3 S6E3HC3 `DISPLAY_ON` (`0x29`) / `PANEL_DEAD` recovery fix. All boot-21 and Rev 2 guarantees are preserved: seamless cont-splash handoff, initial 400 DBV backlight, S6E3HC3 big-endian DBV bytes, first-frame backlight gating, E5AT cold post-ON ordering, E5BH diagnostics and all 38 exported symbol CRCs.

Candidate (Rev 3):

- SHA-256: `a3594c901ac2a87b1a7a0116d838e438f1e4fdc3f3219b21636e4239dee5eeac`
- Stripped size: 4,219,128 B
- vermagic: `5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64`
- `__cfi_check`: present; no `.debug*` sections
- 585 undefined references, **0 unresolved**; 586 version imports, **0 CRC mismatches**
- 38 exported symbol names and the exported CRC table match the reproduced baseline
- Compiled-binary marker check: all 5 `pr_info("FX3_SPLASH: ...")` strings verified present in `out/msm_drm.ko`
- Simulated exact ramdisk replacement: 48,227,559 B vs 57,345,364 B; candidate boot image 90,836,992 B, below the 100,663,296 B cap

Machine-readable output: `work/offline-verify.json`.

## Root cause of `boot-23` Rev 2 rapid power-key black screen / ESD `0x99` / `PANEL_DEAD` freeze

1. **Half A — Why MIPI DCS `0x0A` (`GET_POWER_MODE`) returned `0x99` instead of `0x9F`:**
   - In `panel_id07.dts`, `qcom,mdss-dsi-on-command` sends PPS (`0x9e`), `0x9d 01`, `0x11` (Sleep Out), and panel init, **without** `0x29` (`MIPI_DCS_SET_DISPLAY_ON`). OPLUS places `0x29` in `qcom,mdss-dsi-post-on-backlight = <0x5010000 0x129>`, which is only parsed/sent when `OPLUS_FEATURE_DISPLAY` is enabled (not defined in our build).
   - In `msm/dsi/dsi_display.c:9532`, our E5AT post-PPS `mipi_dsi_dcs_set_display_on()` (`0x29`) workaround was gated on `if (display->fx3_cold_takeover && !display->poms_pending && display->config.panel_mode == DSI_OP_CMD_MODE)`.
   - In Rev 2, seamless cont-splash handoff kept `display->fx3_cold_takeover == false`. At boot, ABL had already sent `0x29`, so the panel started in `0x9F` (Display ON) and worked seamlessly.
   - On the **very first screen-off -> screen-on cycle** (`t=265.064s` in `boot23r2-pwrkey-freeze-slot5.txt`, where `FX3SEL E5AO panel_reset steps=3` and `FX3SEL E5AO pps_first rc=0` fired for the first time, with **zero** `cold_post_on` logged), `dsi_display_enable()` skipped `0x29` because `display->fx3_cold_takeover` was `false`.
   - Without `0x29`, the S6E3HC3 DDIC remained in Sleep Out + Display OFF: `GET_POWER_MODE (0x0A) = 0x99` (`1001_1001`, bits 2 & 1 clear) instead of `0x9F` (`1001_1111`, Display ON set).
   - Once the display remained awake for >5 s after the `t=296.603s` wake (`STATUS_CHECK_INTERVAL_MS = 5000`), `sde_connector_check_status_work` (`T85`) read `0x0A = 0x99` at `t=301.813s`, failed validation (`mismatch: 0x99`, `rc=-22`), set `esd_recovery_pending = 1`, and reported `PANEL_DEAD`.
2. **Half B — Why `PANEL_DEAD` recovery at `t=301.842s` stayed dark:**
   - HWC/SurfaceFlinger responded to `PANEL_DEAD` at `t=301.842s` with a modeset (`dsi_display_set_mode`), entering `dsi_display_enable()` with `display->fx3_cold_takeover == false`, which **again skipped `0x29`**, leaving the panel dark in `0x99`.
   - Additionally, `dsi_drm.c:211-212` only cleared `panel->esd_recovery_pending` when `crtc->state->active_changed` was true. Any non-seamless recovery enable where `active_changed == false` could leave `esd_recovery_pending == 1`, causing `dsi_host_transfer()` (`dsi_display.c:3745`) to silently drop all DCS commands.

## Rev 3 fix (`patches/0003-esd-panel-dead-recovery-fix.patch`)

1. **`msm/dsi/dsi_display.c` (`dsi_display_enable`):** Send `mipi_dsi_dcs_set_display_on()` (`0x29` in LPM) after PPS and `dsi_display_cmd_engine_enable()` whenever `display->fx3_cold_takeover` is set **or** `display->panel->name` contains `"S6E3HC3"` (for full command-mode enables; seamless cont-splash and DMS still return earlier and are unaffected). Log `pr_info("FX3_SPLASH: post_on dcs=0x29 lp=1 cold=%d\n", ...)`.
2. **`msm/dsi/dsi_drm.c` (`dsi_bridge_pre_enable`):** Clear `esd_recovery_pending` unconditionally before `dsi_display_prepare()` on any non-seamless full enable, preventing `esd_recovery_pending` from sticking at `1` during `PANEL_DEAD` recovery.

## Root cause of why `boot-23` still hit `kickoff_blocked` + `panel_reset`

1. **Stale compiled module in Rev 1 (`boot-23`):** Inspection of `boot23-slot6-splash.txt` (lines 85–96, 283–288, 315–322) and `strings` on the previous `out/msm_drm.ko` (`e4e13054...`) proved that the Rev 1 binary had been built at `10:57`, **before** `0002-cont-splash-seamless-handoff.patch` was expanded at `10:59`. As a result, the `msm_drm.ko` packed into `boot-23` still contained the unmodified `sde_kms.c:3977-3981` unconditional call to `sde_kms_fx3_cold_takeover(sde_kms)` and did not contain `FX3_SPLASH: adopt active splash` or `FX3_SPLASH: fallback cold enable` at all.
2. **Exact `boot-23` execution trace:**
   - `t=3.720s`: `sde_rm_cont_splash_res_init` discovered the live ABL splash route (`ctl=1 intf=0x2 lm=2 dsc=2`).
   - `t=3.727s`: Because the stale binary still called `sde_kms_fx3_cold_takeover()`, it ran `FX3SEL E5AO boot_ctl_stopped id=1`, `boot_link_dropped rc=0 pll_on=0`, and `cold_takeover_ready`, setting `display->fx3_cold_takeover = true` with `fx3_cold_ready = false` and destroying the active splash state.
   - `t=3.740s`, `t=8.963s`, `t=9.020s`: Early non-modeset commits hit `sde_kms_commit:1543` (`FX3SEL E5AO kickoff_blocked cold DSI prepare/enable failed`) because `fx3_cold_takeover == true && !fx3_cold_ready`.
   - `t=10.238s–10.401s`: SurfaceFlinger's first `1080x2412@120Hz` modeset triggered `FX3SEL E5AO panel_reset steps=3`, `cold_post_on`, and `cold_dsi_enable rc=0` — causing the observed black-screen gap.
3. **Second defect caught during audit (atomic-state duplication in Rev 1 patch):** Rev 1's `0002` patch also modified `sde_crtc_duplicate_state()`, `sde_connector_atomic_duplicate_state()`, and `sde_plane_duplicate_state()` to stop mutating `crtc->state`/`connector->state`/`plane->state` in place and only poison the duplicated copy. Tracing `msm_atomic.c` (`msm_disable_outputs` / `msm_atomic_helper_commit_modeset_enables`) shows this would have **broken seamless cont-splash handoff**:
   - Keeping `old_conn_state->crtc != NULL` and `old_crtc_state->enable == true` with `old_crtc_state->mode == 1080x2412@120Hz` causes `drm_atomic_crtc_needs_modeset()` to evaluate **false** on a matching first commit (`mode_changed=0, active_changed=0, connectors_changed=0`), skipping `dsi_bridge_pre_enable()` / `dsi_display_splash_res_cleanup()` and leaving `display->is_cont_splash_enabled` stuck `true`.
   - On a differing mode, keeping `old_conn_state->crtc != NULL` causes `msm_disable_outputs()` to call `dsi_bridge_disable()` + `dsi_bridge_post_disable()`, blanking and resetting the panel.
   - Stock Qualcomm 5.15's in-place clearing during the first duplication is specifically designed so `msm_disable_outputs()` skips `dsi_bridge_disable()` (keeping the panel ON without reset) while `connectors_changed == true` forces `msm_atomic_helper_commit_modeset_enables()` to run `dsi_bridge_pre_enable()` -> `dsi_display_prepare()` / `dsi_display_enable()` under `is_skip_op_required(display) == true` (adopting the live link without panel reset and running `dsi_display_splash_res_cleanup()`).
   - Rev 2 therefore leaves `sde_crtc.c`, `sde_connector.c`, and `sde_plane.c` at stock Qualcomm 5.15 semantics.
4. **Unconditional `dmesg` visibility:** Rev 1 used `DRM_INFO`/`DSI_INFO` for markers. Rev 2 switches all `FX3_SPLASH:` markers to `pr_info()` and adds a binary-string check in `verify.py` so stale builds fail verification immediately.

## Implemented state machine (Rev 2)

Patch: `patches/0002-cont-splash-seamless-handoff.patch` (applies cleanly with `--fuzz=0 -p1` on top of `0001-display-default-and-first-frame.patch`).

1. **Active-splash adoption gate (`sde_kms.c:sde_kms_cont_splash_config`):** When `fx3_cold_takeover=1` is passed and exactly one DSI display and one active splash route (`splash_display->cont_splash_enabled && splash_display->splash`) exist, the driver logs:
   `pr_info("FX3_SPLASH: adopt active splash ctl=%u lm=%u dsc=%u base=0x%lx size=0x%x\n", ...)`
   and proceeds through Qualcomm's continuous-splash adoption path with `display->fx3_cold_takeover` remaining `false` (so `sde_kms_commit:1543` does not block kickoff and `dsi_bridge_pre_enable` does not reset the panel).
2. **Runtime fallback if `cont_splash_config` fails (`sde_kms.c`):** If `sde_conn->ops.cont_splash_config()` returns an error while `fx3_cold_takeover=1` is active, the driver logs:
   `pr_info("FX3_SPLASH: cont_splash_config failed rc=%d, fallback cold enable\n", rc)`
   cleans up the partially populated CRTC/encoder/connector splash state, and falls back to `sde_kms_fx3_cold_takeover(sde_kms)`.
3. **Inactive-splash fallback (`sde_kms.c`):** If no active splash route is present, all DSI displays are marked `fx3_cold_takeover = true` and the driver logs:
   `pr_info("FX3_SPLASH: fallback cold enable displays=%d regions=%d active=%d\n", ...)`
   falling through to the proven E5AT cold-enable path.
4. **First-commit handoff & cleanup markers (`dsi_display.c`, `sde_kms.c`):**
   - `dsi_display_enable()` logs `pr_info("FX3_SPLASH: seamless handoff adopted\n")` when `is_skip_op_required(display)` completes `dsi_display_config_ctrl_for_cont_splash()` and `dsi_display_splash_res_cleanup()` without resetting the panel.
   - `_sde_kms_release_splash_resource()` logs `pr_info("FX3_SPLASH: splash resource released\n")` when the first committed frame releases the splash memory/votes.

## Expected live `dmesg` discriminator

- **Seamless path:**
  1. `FX3_SPLASH: adopt active splash ctl=1 lm=2 dsc=2 base=0x9c000000 size=...`
  2. `FX3_SPLASH: seamless handoff adopted`
  3. `FX3_SPLASH: splash resource released`
  4. No `FX3SEL E5AO boot_ctl_stopped`, no `FX3SEL E5AO kickoff_blocked`, no `FX3SEL E5AO panel_reset`, no `FX3SEL E5AO cold_dsi_enable`.
- **Fallback path:**
  - `FX3_SPLASH: fallback cold enable ...` (or `cont_splash_config failed ... fallback cold enable`), followed by the proven cold enable sequence.

## Build and verification commands

```sh
bash build.sh
python3 verify.py
```
