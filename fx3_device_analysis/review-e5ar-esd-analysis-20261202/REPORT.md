# E5aq result analysis and E5ar proposal

**Conclusion.** The ESD reg-read at 8.18 s did not fail. It read a real
panel status byte, **0x99**, where the driver expects **0x9f**. The panel
was never told DISPLAY_ON. For the selected timing, DISPLAY_ON (DCS 0x29)
is sent only from the first non-zero backlight write. Nothing in the 5.15
helper environment sets a backlight, so the panel stayed sleep-out, normal
mode, display **off**. That leads to the ESD mismatch and then
PANEL_DEAD. The same fact explains why frame A was not visible.

The E5ar fix is helper-only: write the default brightness through the
backlight class after frame A commits. This sends `DSI_CMD_POST_ON_BACKLIGHT`
(0x29) and the brightness. Only one initramfs member changes:
`fx3-drm-test`.

This analysis was read-only. Nothing was built, run, or sent to the device.

## Evidence

Source: `e4f-e5aq-run-20261202T095642Z/oplusreserve5-post.img.parsed/reserve5-log.txt`
(9,627 records, valid, 0 lost).

```
3.0337  FX3SEL E5AO panel_reset steps=3
3.0348  FX3SEL E5AO stream_first h=1080 v=2412 roi=0,0 1080x2412 dsc=1 wide=0 slice_bytes=540 pkt=1
3.1657  FX3SEL E5AO pps_first rc=0 pic=1080x2412 slice=540x36 bpc=10 bpp_x16=128 chunk=540 slices_per_packet=2
3.1657  FX3SEL E5AO cold_dsi_enable rc=0
3.1691  setcrtc_result frame=A rc=0 ; post_commit_crtc fb=43 valid=1 match=1
5.4153  clock_count phase=idle: all 9 DSI0 clocks prepare=0 enable=0
8.1785  [drm:dsi_display_validate_status] *ERROR* mismatch: 0x99          <-- the real panel byte
8.1792  dsi_display_status_reg_read: read status failed on master, rc=-22
8.1817  FX3SEL E5AO delayed_status conn=32 rc=-22
8.1827  esd check failed report PANEL_DEAD conn_id: 32 enc_id: 31
9.8153  clock_count phase=after_esd_window: all 9 prepare=1 enable=1 (byte0_clk_src 2/2)
12.015  master_release_begin/end; worker_idle
```

There is no backlight, brightness or `LCD_ERR`/`post_on_backlight` line
anywhere in the log. A case-insensitive grep for
`backlight|bl_lvl|brightness` in the reserve5 log returns nothing outside
avc/adb noise.

## Q1: why the ESD read fails validation

### Decoding 0x99 against 0x9f (DCS 0x0A get_power_mode)

| bit | meaning (MIPI DCS) | 0x9f expected | 0x99 read |
|---|---|---|---|
| 7 | booster on | 1 | 1 |
| 6 | idle mode | 0 | 0 |
| 5 | partial mode | 0 | 0 |
| 4 | sleep out | 1 | 1 |
| 3 | display normal mode | 1 | 1 |
| **2** | **display on** | **1** | **0** |
| 1–0 | vendor (Samsung) | 11 | 01 |

So the panel is powered, out of sleep and in normal mode. It answered a
read in HS mode with a plausible value. Only DISPLAY_ON, plus one vendor
bit that also tracks display state on Samsung DDICs, is missing.

### Why DISPLAY_ON was never sent

1. **The SDC timing was selected.** The helper's `cold_target` was
   h=1080/1144/1146/1194, v=2412/2414/2416/2424, 120 Hz. That is HFP 64,
   HPW 2, HBP 48, VFP 2, VPW 2, VBP 8, which matches
   `timing@sdc_fhd_120`
   ([panel_id07.dts:88](/home/bruce/kernel_build/fx3_device_analysis/extracted-nodes/panel_id07.dts:88)).
   That node also carries `qcom,mdss-dsi-timing-default` (`:91`). The
   `oplus_fhd_120` timing has different porches (100/12/48, 30/20/30).
2. **The on-command for that timing has no 0x29.** I decoded every command
   in `qcom,mdss-dsi-on-command` (`:115`). There are 79 commands, and the
   only DCS power commands are 0x11 (sleep out, 5 ms wait) and 0x35 (TE
   on). All `sdc_fhd_{60,90,120}` timings are the same. The `oplus_*`
   timings do end their on-command with 0x29.
3. **DISPLAY_ON is in `qcom,mdss-dsi-post-on-backlight = <0x05010000 0x0129>`**
   (`:116`). Decoded, that is DT 0x05 (DCS short write), last=1, payload
   len 1, byte **0x29**.
4. **That set is sent only on the first non-zero backlight.**
   - `dsi_panel_enable()` sets `need_power_on_backlight = true`
     ([dsi_panel.c:5900](/home/bruce/kernel_build/fx3_device_analysis/review-e5ap-devin-build-20261202/src/display-drivers/msm/dsi/dsi_panel.c:5900)).
   - `dsi_display_set_backlight()` calls `oplus_panel_post_on_backlight()`
     ([dsi_display.c:302](/home/bruce/kernel_build/fx3_device_analysis/review-e5ap-devin-build-20261202/src/display-drivers/msm/dsi/dsi_display.c:302)).
   - That function sends `DSI_CMD_POST_ON_BACKLIGHT` only when
     `need_power_on_backlight && bl_lvl`
     ([oplus_display_panel_feature.c:253-257](/home/bruce/kernel_build/fx3_device_analysis/review-e5ap-devin-build-20261202/src/display-drivers/oplus/oplus_display_panel_feature.c:253)).
   - There is no other sender of that set: the only other hit is the enum
     in `dsi_defs.h:404`.
5. **Nothing set a backlight.** In stock Android, HWC/SurfaceFlinger sets
   brightness right after unblank, so 0x29 goes out within milliseconds,
   long before the first ESD check. In every earlier image up to E5ao, the
   bootloader's splash had already turned the display on, and the inherited
   continuous-splash path never re-ran the on-sequence. E5ap/E5aq is the
   first run that really power-cycles the panel (`panel_reset steps=3`)
   and sends the cold on-command. That exposes this dependency.

### The ESD check itself is consistent

- The check ran 5.0 s after `cold_dsi_enable`, which is the normal
  status-check interval. It passed the oplus pre-checks in
  `dsi_display_check_status()`: `esd_pending` is only set for video mode,
  and `power_mode` is `SDE_MODE_DPMS_ON`, set in `dsi_panel_enable`.
- The generic validator printed the received byte
  ([dsi_display.c:777-780](/home/bruce/kernel_build/fx3_device_analysis/review-e5ap-devin-build-20261202/src/display-drivers/msm/dsi/dsi_display.c:777)).
  `dsi_display_validate_status()` (`:1052`) then returned -EINVAL, and
  `sde_connector_check_status_work` reported PANEL_DEAD.

### Ranking the candidate causes

| Rank | Candidate | Verdict | Evidence |
|---|---|---|---|
| 1 | **The panel is in a different power mode** | **Confirmed root cause:** display-off because 0x29 was never sent | Byte 0x99 = 0x9f minus DISPLAY_ON. The SDC on-command has no 0x29. 0x29 lives in post-on-backlight, and no backlight was ever written. |
| 2 | Zero or stale buffer: the command did not reach the panel | Falsified | A zero buffer would read 0x00. The byte 0x99 has booster, sleep-out and normal set, and only the panel can produce that. `return_buf` is filled from this read. |
| 3 | ESD enables ALL_CLKS but not the PHY/lanes after the cold PLL drop | Falsified | A link that is not up cannot return a valid DCS read response. `after_esd_window` shows the PHY PLL, VCO and link clocks prepare=1 enable=1, so the read ran on a live link. The E5aq mdss-pll fix made this re-prepare work. |
| 4 | Status command, length, VC or page wrong for 5.15 | Unlikely | `[06 01 00 01 05 00 02 0a 00]` (DCS read 0x0A, rlen 1) gives a correct-looking power-mode byte. `ESD_SWITCH_PAGE` is a no-op for this panel name. The same configuration runs on stock. |
| 5 | Check ran while the link was idle/ULPS | Not the cause | The clocks were turned on for the read, the read completed and returned data. |

**Side observation.** `after_esd_window` shows the DSI0 clocks still
prepared and enabled at 9.8 s, with `byte0_clk_src` at 2/2. After a
PANEL_DEAD report the status worker is not re-armed, and with no
compositor no commit lets idle power-collapse release them. This is
benign. After E5ar the ESD check should pass, and the clocks should drop
back after the idle timeout. That is a useful secondary signal.

## Q2: optical result

The link and pixel configuration supports a correct full 1080x2412 frame.
The panel was never switched on to show it.

| Item | Value | Consistent? |
|---|---|---|
| Topology | 2 LM + 2 DSC → 1 INTF, 2 slices of 540 px | yes: `slice=540x36`, `slices_per_packet=2`, `pkt_per_line=1` (both slices of a line in one packet) |
| `slice_bytes` | 540 | yes: 540 px × 8 bpp / 8 |
| `bpp_x16` | 128 (8.0 bpp compressed, 10 bpc source) | yes: panel DSC setting. Panel `bpp=30` is the uncompressed source format (3×10). |
| `wire_bpp` | 24 | yes: the msm driver reports DSC link bpp as compressed bpp × 3 (pclk divided by 3). 8 × 3 = 24, which gives pix 137.6 MHz and byte 103.2 MHz at 825.6 Mbps/lane × 4 |
| `wide=0` | widebus off | yes: Kona DSI 2.4 has no widebus |
| Commit | `setcrtc rc=0`, `post_commit valid=1 match=1`, no underflow, no -110, no `fifo_first` | frame transferred to GRAM without errors |

**The operator's single bottom flash** best matches the panel power
sequence at `panel_reset` / sleep-out (3.03–3.17 s). OLED DDICs commonly
show a brief partial disturbance when the panel rails and reset cycle.
After that the screen is "nothing" because DISPLAY_ON never arrived. It
does not match a correct full frame, which would stay visible. It does not
match a partial first frame either: there was no underflow and the
transfer was complete. PANEL_DEAD at 8.18 s has no consumer in this
userspace, so it causes no optical action. This attribution is an
inference without video. E5ar must record video.

## Q3: recommendation (details in SOLUTION.md)

The recommendation is **option C**, a direct fix, delivered in the
**helper** rather than the kernel. The cause is clear and the fix uses the
vendor's own path. After `post_commit match=1`, the helper writes `400`
(`qcom,mdss-brightness-default-level = <0x190>`) to
`/sys/class/backlight/panel0-backlight/brightness`. The resulting kernel
path is:

`sde_backlight_device_update_status()` → `dsi_display_set_backlight()`
→ `oplus_panel_post_on_backlight()` → `DSI_CMD_POST_ON_BACKLIGHT` (0x29)
→ brightness DCS.

`allow_bl_update` and `props.power=UNBLANK` are set at bridge enable
([sde_connector.c:1377](/home/bruce/kernel_build/fx3_device_analysis/review-e5ap-devin-build-20261202/src/display-drivers/msm/sde/sde_connector.c:1377)).
The panel has no `sync-brightness-level`, so `is_spread_backlight()` is
false. The apollo path therefore calls `set_backlight` immediately
(`sde_connector.c:302-307`) instead of deferring to a kickoff.

ESD stays **enabled**. A pass reads 0x9f and `delayed_status rc=1`; that
proves both display-on and the ESD read path. Option A (suppress
PANEL_DEAD) is unnecessary because the raw byte is already logged.
Option B (disable ESD) would hide this exact class of bug.

## Q4: risks

See [RISKS.md](RISKS.md).
