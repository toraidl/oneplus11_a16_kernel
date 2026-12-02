# E5au one-boot test: helper-free Android handoff

One temporary fastboot boot via the 8T OTG; no flash. 34 s checkpoint,
90 s ceiling, video mandatory.

Expected:
- evtlog_status: enable:0, panic:0, dump:2 before the first Android modeset
- cold takeover markers: boot_ctl, boot_ctl_stopped, boot_link_dropped
  rc=0 pll_on=0, cold_takeover_ready
- cold_post_on rc=0 dcs=0x29 lp=1 at ~3.3 s; cold_esd_read 0x0A=0x9f;
  delayed_status rc=1; no mismatch/PANEL_DEAD
- no helper markers (no backlight_wait/backlight_on/master_release/
  setcrtc_result); no /fx3-drm-test in the ramdisk
- Android: record the actual composer3/allocator service state, DRM
  master/owner, first real modeset/present, bootanimation/UI.
Pass: full-panel Android boot animation/UI with a real HWC commit and a
healthy post-present ESD sample. If the panel stays black, classify the
first missing service/ownership/transaction marker (E5at already shows
composer3/allocator lookups); do not call it a display-driver hang.
Stop on cold_takeover_abort, pll_on=1, mismatch/PANEL_DEAD, underflow,
-110, Oops, panic, or unsafe unresponsiveness.
