# E5BH Display Power/DCS Trace and S6E3HC3 Big-Endian DBV Fix

Built independently of ADSP/audio from E5BG (`cbb78c1796818f12f429a2e75ed0273d8f161b3d11c141f2c8c2995e017eea70`).
Kernel `Image`, DTB, both boot-v2 cmdline fields, and the other 70 ramdisk modules compare byte-for-byte with E5BG.

## Analysis of E5BG Black Screen

1. **Confirmed S6E3HC3 DCS `0x51` byte-order mismatch (`bl_inverted_dbv=0`)**:
   - The Find X3 DVT ID07 panel (`samsung S6E3HC3 dsc cmd mode panel`, `panel_id07.dts`) expects **big-endian 2-byte DBV** (`39 ... 03 51 0f 1f` -> MSB `0x0f`, LSB `0x1f`), yet `panel_id07.dts` omits `qcom,mdss-dsi-bl-inverted-dbv`.
   - In 5.15 `drm_mipi_dsi.c`, `mipi_dsi_dcs_set_display_brightness(dsi, bl_lvl)` emits little-endian `{ bl_lvl & 0xff, bl_lvl >> 8 }`.
   - When E5BG wrote `400` (`0x0190`), the wire payload was `{ 0x90, 0x01 }`. On a 12-bit big-endian S6E3HC3 (`byte0[3:0] << 8 | byte1`), `0x90 & 0x0f = 0x0`, yielding effective DBV **`0x001` (1/4095, pitch black)**.
   - By contrast, E5at worked optically because `sde_connector_helper_bridge_enable()` sent initial `props.brightness = 4095` (`0x0fff` -> `{ 0xff, 0x0f }` -> `0x0f0f`, bright) and never wrote `400`.
   - `actual_brightness=0` is a stub in QTI `sde_backlight_device_get_brightness()` (`return 0;`) and does not reflect panel DBV.
2. **Unresolved downstream states hidden by the permissive auditd dmesg flood**:
   - E5BG `dumpsys display` showed Display 0 `state=UNKNOWN` / `committedState=UNKNOWN` (expected while `system_server` has `mSystemReady=false`), BootAnimation visible/DEVICE/frame 1406, and a brief bottom-edge flash followed by black.
   - `sde_backlight_device_update_status()` silently returns `0` (`bl_write rc=0`) if `c_conn->allow_bl_update == false`.
   - Permissive AVC audit spam (`flags_health_ch`) overwrote `dmesg` before/after the ~15 s enable/flash transition, hiding whether HWC/SDE sent `0x28`/`0x10`/LP1/LP2, whether `0x0A` stayed `0x9f`, or whether SDE `wr_ptr`/`rd_ptr`/`pp_done`/`ctl_done`/kickoffs and active DRM plane/FB were advancing.

## Packed Changes (2 CPIO replacements)

1. **`lib/modules/5.15/msm_drm.ko`** (`patches/0001-msm-drm-e5bh-display-diag-and-s6e3hc3-dbv.patch`):
   - **Targeted fix (`dsi_panel.c`)**: Enable `panel->bl_config.bl_inverted_dbv = true` for `S6E3HC3` panels so `400` (`0x0190`) transmits big-endian `0x51 0x01 0x90` (and `4095` transmits `0x51 0x0f 0xff`).
   - **Audit-immune persistent display trace (`sde_kms.c`, `fx3_disp_diag.h`)**:
     - `/sys/module/msm_drm/parameters/fx3_disp_state` (read-only `0444`): atomic counters and live state (`en`, `dis`, `set_pwr`, `pwr_mode`, `lp_prop`, `allow_bl`, `unset_bl`, `bl_inv`, `bl_req`, `bl_wire`, `esd_0a`, `esd_cnt`, `commits`, `kickoffs`, `wr_ptr`, `rd_ptr`, `pp_done`, `ctl_done`, `crtc_act`, `planes`, `fb=id:WxH fmt`).
     - `/sys/module/msm_drm/parameters/fx3_disp_trace` (read-only `0444`): head (1536 B) + tail (2048 B) timestamped chronological log immune to `dmesg` wrapping.
   - **Hooks**:
     - `dsi_ctrl_cmd_transfer()`: logs every DCS `0x10`, `0x11`, `0x28`, `0x29`, `0x51`, `0x53`, `0x55` TX (with `lp`, `len`, wire bytes `p1,p2`, `rc`) and every `0x0A` ESD RX value/change.
     - `dsi_drm.c` (`dsi_bridge_pre_enable`/`enable`/`disable`/`post_disable`) and `dsi_display.c` (`dsi_display_set_power`).
     - `sde_connector.c` (`sde_backlight_device_update_status` including `allow_bl_update` and `unset_bl_level`, plus `conn_en`/`conn_dis`).
     - `sde_encoder_phys_cmd.c` (`ctl_done_irq`, `pp_tx_done_irq`, `te_rd_ptr_irq`, `wr_ptr_irq`, `prepare_for_kickoff`) and `sde_kms.c` (`sde_kms_commit` CRTC/plane/FB/LP property transitions).
   - No struct layout or exported symbol changes; all 4,926 module import CRCs match.
2. **`fx3-drm-test`** (`src/fx3-e5bh-display.c`):
   - Retains E5BG's `+8/+24/+52/+80 s` full DRM/SDE/DSI/sync_file/tracefs snapshots and the one-shot rooted `400` write at `+24 s`.
   - Adds lightweight `/dev/fx3-e5bh-disp-trace.txt` checkpoints at `+8/+16/+20/+24(pre+post BL)/+32/+52/+80 s` capturing `fx3_disp_state`, `fx3_disp_trace`, `dsi_enabled`, `dsi_dpms`, and backlight sysfs.

## Expected Optical and Software Evidence

- **If S6E3HC3 DBV endianness was the sole blocker**:
  - `bl_cfg ... inv=1`, `bl_dcs req=400 inv=1 wire=01,90 ... rc=0`, `dcs_tx op=51 ... p=01,90 rc=0`.
  - `esd_0a=0x9f`, `allow_bl=1`, `dis=0`, `wr_ptr`/`rd_ptr`/`pp_done`/`kickoffs` incrementing, `planes>=1`, `fb!=0`.
  - BootAnimation becomes optically visible at ~15 s (initial 4095 -> `0f,ff`) and/or dims cleanly to visible ~400 (`01,90`) at +24 s.
- **If the panel still stays optically black**:
  - `fx3_disp_trace` + `fx3_disp_state` cleanly separates the four failure classes:
    1. **Panel off / blank / LP**: `dcs_tx op=28`/`10`, `br_dis`, `set_pwr` to LP1/LP2, or `esd_0a != 0x9f`.
    2. **Backlight gated**: `bl_upd allow=0` (silent `rc=0` deferral) or `bl_dcs rc<0`.
    3. **SDE/DSI scanout stall**: `commits>0` but `kickoffs=0` or `wr_ptr`/`pp_done` stuck (check `dri/0/state` and `sync_file` fences).
    4. **Client/FB content**: `planes=0` or `fb=0` (or active FB is all-black despite `esd_0a=0x9f` and `dcs_tx op=51 p=01,90`).

## Offline Verification and One-Time Run

Rebuild with `./build-drm.sh && python3 pack.py`.
- Image: `/home/bruce/kernel_build/fx3_device_analysis/review-e5bh-display-diag-dbv-20261203/E5BH-display-diag-dbv.img`
- SHA-256: `761c90b34437a744ca99e7b59d78e1aeb552dcfa36b9459a850e415b8732bd36` (80,576,512 bytes)
- GATE1–6: `PASS` (71 modules, 4,926 `__versions` entries, `crc_mismatch=0`, `unresolved=0`, `unknown module options=0`).
- Verify hashes: `sha256sum -c SHA256SUMS`.

Stage `E5BH-display-diag-dbv.img`, `ALLOW_RUN`, and `work/run-e5bh-8t.sh` to `/data/local/tmp/fx3-e5bh/` on the rooted 8T OTG host after confirming stock #155 and active `STOP_ALL_TESTS` disposition. Start optical video of the Find X3 before running once as root on the 8T:

    /system/bin/sh /data/local/tmp/fx3-e5bh/run-e5bh-8t.sh

Preserve `display-*/disp-trace.txt`, `display-*/backlight.txt`, `display-*/kernel-*.txt`, `display-*/sf-*`, `dmesg-*.txt`, `logcat-final.txt`, and `run.log`.
