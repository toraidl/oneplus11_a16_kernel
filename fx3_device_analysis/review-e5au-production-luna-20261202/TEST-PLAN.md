# First production-like test plan (no helper modeset)

## Candidate image

Use the transition image defined in [CLEANUP.md](CLEANUP.md#0-first-transition-image-android-hwc-owns-the-first-modeset): exact E5at kernel, DTB, cmdline and modules, with the single `fx3-drm-test` newc member omitted. Keep `fx3_cold_takeover=1` for this controlled run; do not yet change the kernel source or seven clock flags. Keep early ADB and reserve5 logging for evidence capture, but never run a DRM helper or issue a host-side DRM SETCRTC. This isolates Android's normal compositor/HWC first modeset.

Pinned members:

| Member | SHA-256 |
|---|---|
| Boot Image (before removal) | `61e5d6b24ea5f565f7b6a54b573bdc9b21693d3f22281df286ac7f6ff3d50a75` |
| Kernel Image | `e1b813fd902f1cde815ce3f2371e150c5e46968bb15d09c3718194d7764dec56` |
| DTB | `8a3ff3f664879d1ae295af34782131ef33ad005ff90dc8b1d9e934ea19728d66` |
| `msm_drm.ko` | `e57aacfcd178510571791755b6510b1c91410a886389e19898f0b6a9ea9ef9a1` |
| `dispcc-sm8250.ko` | `dd866fe96ed273c77b425d9a8532295b1a0c1a88ef0b27260a6ec6713b5d8767` |
| `mdss-pll.ko` | `8c0812509a4da3fdfbfd22a47d92e50975a75809a9b6b3adb6f6cbca6105ecd0` |
| `modules.options` | `d8de2285dd9c883c304846e1251f714bc1f443f94fbd9ac45c8ec1374ef4263f` |
| Helper | Absent from ramdisk; the new initramfs hash must be generated and recorded. |

This is a test prescription only. No image was built or device accessed for this audit.

## Run limits and evidence

- One reviewed temporary boot on the already-authorized Find X3 PEDM00/OP4E5D, using the existing 5.15.197 Android 17 setup. Confirm serial/model/SoC/build and the expected stock 4.19 #155 recovery before execution.
- Capture a continuous 34-second window from boot start. Do not extend the 5.15 observation window or reboot it repeatedly.
- Return to stock #155 and complete the existing recovery path within 90 seconds. Preserve the untouched reserve5/pstore pre-capture; capture the post state after the stock return. Do not clear or overwrite the first-run evidence.
- Take an optical photo/video showing the full panel after Android HWC's own first modeset. Record whether the UI is boot animation, lockscreen, or home screen.
- Capture early kernel log, Android logcat, composer/HWC service state, DRM connector/mode state, backlight class/brightness state when present, and the full boot identity. Keep exact timestamps aligned to the 34-second window.

## Expected sequence

| Deadline | Required evidence |
|---|---|
| ~3.1–3.4 s | `boot_ctl` with the inherited CTL1/route identified; `boot_ctl_stopped id=1`; `boot_pll_on=1 phy_ver=3`; `boot_link_dropped rc=0 pll_on=0`; `cold_takeover_ready`. This build still emits the E5at `FX3SEL E5AO` markers. |
| Before first scanout | `panel_reset steps=3`, `pps_first rc=0 pic=1080x2412 slice=540x36 bpc=10 bpp_x16=128`, `cold_dsi_enable rc=0`, and `cold_post_on rc=0 dcs=0x29 lp=1`. |
| ~8.4 s | `cold_esd_read cmd=0x0a value=0x9f` and `delayed_status conn=32 rc=1` (or another documented positive status for the same DSI connector). No crash in the 5.15 worker. |
| By 34 s | Android composer/HWC is running and has performed its own first modeset with no helper-issued ioctl. A complete 1080x2412 optical frame is visible, no left band/black half, and the requested Android brightness path can change brightness and report the current level. Capture clock summary after ESD and confirm the DSI0 link clocks/PLL can idle and re-enable without warnings. |

With the helper removed, `clock_count` helper markers are not expected. Collect `/sys/kernel/debug/clk/clk_summary` (or the available clock summary interface) through the diagnostic ADB path after ESD, and record all seven DISPCC clocks plus `dsi0_phy_pll_out_dsiclk` and `dsi0pll_vco_clk`. Do not equate one idle sample to proof of correct suspend/resume.

## Pass / fail

**Pass only if all hold:** cold takeover succeeds; post-PPS DISPLAY_ON succeeds; ESD reads `0x9f`; the ordinary Android HWC performs the first modeset; the full panel displays without bands; Android brightness control is observable; no kernel Oops, `cold_takeover_abort`, `kickoff_blocked`, DSI FIFO underflow, `vblank ... ret:-110`, `PANEL_DEAD`, PLL/RCG warning, panel status mismatch, or repeated composer restart occurs through 34 seconds; stock #155 recovery completes within 90 seconds.

**Fail/STOP if any hold:** a required marker is missing or nonzero, no HWC modeset occurs by the 34-second limit, image is partial/black, brightness remains uncontrolled, a listed kernel/display error occurs, ADB becomes unstable, or stock recovery exceeds 90 seconds. Preserve all raw logs/images and STOP marker. Record the cause before clearing any STOP state. Do not retry the same candidate in this task.

## Rollback

This first cleanup candidate is a temporary boot image and must not be flashed. Use the already-established single reboot/recovery path to stock kernel build #155, then verify the returned identity. If the scripted return cannot complete, use only the existing reviewed recovery procedure; do not change slot, vbmeta, verity, or userdata. Keep the original E5at success artifacts and first failed-run captures unchanged.

