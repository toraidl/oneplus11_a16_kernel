# E5am: helper-only display takeover (Opus plan)

E5al proved the debugfs guard works but the first same-mode A still
produces 12 DSI FIFO underflows, then the pclk0 RCG timeout and
PANEL_DEAD.  The bootloader fastboot UI is expected during `fastboot
boot`; the kernel is inheriting a display that is not idle.  The missing
`_sde_encoder_phys_wait_for_vsync_on_autorefresh_busy` hook (it logs
`invalid params`) does not stop the takeover.

E5am keeps the E5al kernel, DTB, msm_drm and dispcc unchanged, and
changes only the helper:

1. validated private debugfs guard (enable=0, panic=0);
2. legacy `SETCRTC` with `mode_valid=0` to disable the inherited route;
3. GETCRTC must report `mode_valid=0`;
4. 500 ms idle gap (> 72 ms IDLE_POWERCOLLAPSE) so the DSI0 PLL can
   unprepare;
5. legacy `SETCRTC` with the vertical A FB at the same 1080x2412 mode;
   the driver's normal cold enable should run panel reset/on, PPS, PHY
   and PLL lock;
6. post GETCRTC match; master release at 12 s; worker idle.

No kernel/module/dispcc patch and no flash.  The dispcc
`CLK_DONT_HOLD_STATE` and Sol's msm_drm quiesce patches are deferred
until this helper-only takeover is tested.

Image `E5am-takeover.img`
`ce08366fd11d937b061d29bfec1a6386e039b43545ff945cc08ab488223eccc4`.
Helper `9386bddf95c2055df25f612036ec5c1db1a55c67eb5dfbb71aa9a06163420000`;
init `90d0087e`.

Expected: `takeover_off_begin/result rc=0 mode_valid=0`,
`takeover_off_done`, then `setcrtc_begin/result rc=0`,
`post_commit_crtc match=1`, `master_release`.  The panel may go black
for ~0.5 s during the off window, then A vertical bars if the cold
takeover works.

Stop on `probe_stop step=takeover_off` (disable failed/mode_valid
still 1), any underflow/RCG/PANEL_DEAD, dump/panic, hard hang or forced
reset.  The guard suppresses the SDE dump/panic, not the underflow.
