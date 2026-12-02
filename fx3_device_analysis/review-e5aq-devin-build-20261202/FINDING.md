# E5aq run: PLL fix holds; ESD status read fails validation and panics the panel

Run `e4f-e5aq-run-20261202T095642Z`, image
`60541ea94eb01b337e3bbb43eabf807e8fa60e23457eb3287121df11b06f6b20`
(E5ap + only `mdss-pll.ko`, cached-rate restore calls `vco_7nm_set_rate`).

## Timeline

```
09:56:43  stock verified 4.19 #155, boot_id d6b0a17d
09:57:05  fastboot boot rc=0
09:57:15  5.15 ADB up at 14 s
09:57:20  FAULT marker (PANEL_DEAD); capture stopped
09:58:31  runner ends with 5.15 still alive; no force reset needed
09:58:5x  bounded `adb reboot`; stock back at 31 s, boot_id 8c646401
```

Post reserve5 `fe0c3924...`, parsed 9,627 records, 0 lost, 510 blocks.
The device stayed alive through the helper's 16.9 s heartbeat and the 12 s
master release.

## Cold takeover and frame A still succeed

```
2.829 s  intf_te_fallback intf=1 off=0x6e800 / intf=2 off=0x6e900
2.934 s  boot_ctl id=1 top=0x20000 route=0x2 start=0x0 wb=0x0 cwb=0x0
2.934 s  boot_ctl_stopped id=1
2.934 s  boot_pll_on=1 phy_ver=3 -> boot_link_dropped rc=0 pll_on=0
2.935 s  cold_takeover_ready
2.955 s  guard_debugfs enable=0 panic=0 ok=1
2.956 s  cold_initial fb=0 valid=0; cold_target 1080x2412x120cmd
2.989 s  buffer frame=A fb=43 vertical; setcrtc_begin
3.006 s  link_request h=1080 v=2412 fps=120 lanes=4 wire_bpp=24
          per_lane=825600000 byte=103200000 byte_intf=51600000 pix=137600000
3.033 s  panel_reset steps=3
3.034 s  stream_first dsc=1 wide=0 slice_bytes=540 pkt_per_line=1
3.165 s  pps_first rc=0 pic=1080x2412 slice=540x36 bpc=10 bpp_x16=128
          chunk=540 slices_per_packet=2
3.165 s  cold_dsi_enable rc=0
3.169 s  setcrtc_result rc=0; post_commit_crtc fb=43 valid=1 match=1
5.415 s  clock_count idle: all 9 clocks prepare=0 enable=0
```

**No Oops.** The E5ap `vco_7nm_prepare` crash is gone: the cached-rate
restore no longer dereferences `hw->init`.

## New stop at 8.181 s: ESD status validation

```
8.179 s [drm:dsi_display_status_reg_read] *ERROR* [msm-dsi-error]:
        [qcom,mdss_dsi_oplus20061_samsung_1440_3216_dsc_cmd_dvt_id07]
        read status failed on master, rc=-22
8.181 s FX3SEL E5AO delayed_status conn=32 rc=-22
8.182 s [sde error] esd check failed report PANEL_DEAD conn_id: 32 enc_id: 31
```

`dsi_display_validate_status()` returns `-EINVAL` when the register read
completes but `oplus_panel_validate_reg_read()` returns 0 (the value does
not match the DT's expected `0x9f`).  The panel ESD config is `reg_read`,
status command `06 01 00 01 05 00 02 0a 00`, read length 1, expected
`0x9f` (panel id07 DTS).  The failure path schedules no further status
work and reports PANEL_DEAD, which turns the display off.  The rest of the
system stays alive.

`after_esd_window` at 9.800 s shows all 9 DSI0 clocks at prepare=1
enable=1, i.e. the failed ESD check left the link clocks enabled (the
check's OFF vote did not drop the count to zero, or another holder
remains).  This is a clock/ESD state issue to explain, not a PLL crash.

## Optical

Operator: "the bottom of the screen flashed once, then nothing".  No
photo/video.  The flash timing is not established (panel reset at 3.03 s,
first frame commit at 3.17 s, or the PANEL_DEAD at 8.18 s).  The logs
prove the frame commit succeeded, but not that the full 1080x2412
vertical-bar image was visible.

Marker note: `stream_first pkt=1` is `pkt_per_line` (one packet per line),
not the DSC slice-per-packet; PPS confirms `slices_per_packet=2`.  So this
is not a contradiction.  `wire_bpp=24` is the uncompressed stream bpp
reported by the link calculation; it needs confirmation against the panel
30 bpp / DSC 8 bpp configuration.

## Next

E5ar must (a) keep the panel alive past 8.18 s and (b) produce a full-frame
optical result.  Candidate directions: print the raw ESD status bytes and
temporarily suppress the ESD/PANEL_DEAD action, or disable the ESD check
via a controlled module/DTB switch so the committed frame stays visible;
then debug the register-read value.  Opus 5.5 was asked to analyze the
exact cause and produce the minimal patch set, gates, and one-boot plan.
