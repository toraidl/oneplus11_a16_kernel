# E5ar run: helper backlight write hit ENOENT; the panel node appeared late

Run `e4f-e5ar-run-20261202T113647Z`, image
`49a5d4f08dfb1da446ab71bdadfb87d85993347563fe3ad4b025c6f0d8d02f34`,
temporary `fastboot boot` through the OnePlus 8T OTG host.

## Timeline

```
11:36:48  stock 4.19 #155, boot_id 8c646401
11:36:49  untouched reserve5/pstore archived (64 MiB)
11:36:55  reserve5 tail cleared
11:37:09  fastboot serial 7f95dee9
11:37:13  fastboot boot rc=0 (3 s)
11:37:24  5.15 ADB up at T+14 s
11:37:28  FAULT at T+18 s (PANEL_DEAD)
11:37:29  bounded adb reboot ack=1
11:38:04  stock returned boot_id 6fed273e
11:38:12  post reserve5 29e430d6...
```

The operator saw a black screen, then the reboot; the reboot was the
runner's recovery action at T+19 s, not a spontaneous crash.  The 5.15
system was alive (ADB answered) until the deliberate reboot.

## Cold takeover / frame A still succeed

```
2.782 s intf_te_fallback 1=0x6e800 2=0x6e900
2.883 s boot_ctl id=1 top=0x20000 route=0x2 start=0 wb=0 cwb=0
2.883 s boot_ctl_stopped id=1
2.883 s boot_pll_on=1 phy_ver=3 -> boot_link_dropped rc=0 pll_on=0
2.884 s cold_takeover_ready
2.941 s guard_debugfs enable=0 panic=0 ok=1
2.942 s cold_initial fb=0 valid=0
2.976 s buffer frame=A fb=43; setcrtc_begin
3.152 s pps_first rc=0; cold_dsi_enable rc=0
3.155 s setcrtc_result rc=0; post_commit_crtc fb=43 valid=1 match=1
3.141 s backlight_on level=400 write_errno=2
          bl_power=- power_errno=2 brightness=- brightness_errno=2
          actual=- actual_errno=2
5.414 s idle clock_count: all 9 DSI0 clocks prepare=0 enable=0
8.177 s mismatch: 0x99
8.180 s delayed_status conn=32 rc=-22
8.181 s PANEL_DEAD conn=32 enc=31
9.800 s after_esd_window: all 9 clocks prepare=1 enable=1
12.000 s master_release
```

No Oops, no underflow, no vblank -110, no RCG/PLL warning.

## Root cause: the sysfs node did not exist at 3.141 s

`write_errno=2` is ENOENT.  The helper opened
`/sys/class/backlight/panel0-backlight/brightness` and the reads of
`bl_power`, `brightness` and `actual_brightness` all failed with the
same errno.  The whole `panel0-backlight` class directory was absent at
3.141 s.

By the T+14 s poll the node exists:

```
brightness=4095
actual_brightness=0
bl_power=0
```

So the backlight node is registered late relative to the helper's
post-commit call; the helper's single immediate write cannot work.  This
is the "node appears late" branch from Sol's NEXT-FIX, not the
"post-on flag consumed" branch: the write never reached the driver, so
`0x29` was never attempted through this path.  The ESD read still
returned 0x99 at 8.177 s and PANEL_DEAD followed.

## Next

E5as: helper-only.  After post_commit match=1, poll
`/sys/class/backlight/panel0-backlight/brightness` every 100 ms for up
to 4.5 s (until ~7.6 s, before the 8.2 s ESD check), log
`backlight_wait ready/waited_ms`, then write 400 and log
`backlight_on ... waited_ms=... write_errno=...`.  Keep ESD enabled.
Only `fx3-drm-test` changes relative to E5ar; all modules, DTB, cmdline
and init stay byte-identical.  If the node never appears by 4.5 s or the
write succeeds but 0x99 recurs, move to the kernel-side post-on
instrumentation/fallback from Sol's NEXT-FIX.
