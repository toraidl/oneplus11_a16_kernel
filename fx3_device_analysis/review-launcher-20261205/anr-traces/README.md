# ANR traces pulled 2026-12-05 14:29 (stock 4.19 root, /data/anr)

13 files in anr-launcher.tgz:
- 11 x com.android.launcher:
  13:50:43 anr_5498, 13:51:42 anr_20488, 13:52:44 anr_23342, 13:55:12 anr_25572,
  13:56:06 anr_30286 (matches the 13:56 swipe-up am_anr/am_kill)
  14:19:34 anr_15826, 14:20:22 anr_26537, 14:21:48 anr_28435, 14:22:33 anr_31390,
  14:25:56 anr_4533, 14:27:08 anr_6099 (camera-neon1 boot with camera/WiFi load)
- 2 x com.heytap.pictorial:ui: 14:23:58 anr_30014, 14:25:56 anr_4533
- trace_00 (tombstoned 14:19)

The 13:50-13:56 ANRs are from the touch-neon4 boot matching the icon-loss
report; the 14:19-14:27 ANRs are from the camera-neon1 boot. Sol 6.2 medium
is analyzing the blocked stacks and will append to SOL-ANALYSIS.md.
