# One reviewed temporary boot

Apply this plan only to the exact gated `E5at-cold-display-on.img` SHA-256. T0 is the host monotonic time of the single temporary boot command invocation. End candidate capture and initiate recovery by T0+34 s. Confirm stock #155 by T0+90 s. Device printk and helper marks use boot-relative clocks and are separate from the two host deadlines.

## Before T0

1. Use the project's device authorization and STOP lifecycle. Review the completed image manifest, patch hashes, evidence-preserving runner and recovery route for this exact image. Preserve the prior STOP and captures. Any STOP clearance follows the project’s reviewed root-cause procedure.
2. Use a fresh capture directory. Confirm the Find X3 PEDM00/OP4E5D, Kona/SM8250, expected USB serial `7f95dee9`, stock 4.19 #155, active slot, boot ID and `sys.boot_completed=1`. If using the 8T OTG host, identify the 8T separately and scope every target command to the Find X3 USB serial. Record identity, untouched 64 MiB reserve5 and available pstore with hashes. Check same serial and slot in fastboot.
3. Start external video with the entire panel and bezel visible, a reference timer or sync cue, and an operator ready for the known Power hold recovery gesture. Mark T0 in the video and runner. Review runner timing using one absolute deadline for transfer, ADB start and capture, and the independent absolute stock deadline. Make polls and reboot commands consume only the remaining time. Capture raw logs in addition to any filtered summary. Exclude echoed ADB command text from fault matching. [Authorization](/home/bruce/kernel_build/fx3_device_analysis/DEVICE_AUTHORIZATION.md), [E5as OTG runner reference](/home/bruce/kernel_build/fx3_device_analysis/review-e5as-backlight-wait-20261202/run-e5as-8t.sh).

## T0 to T0+34 s

Issue exactly one `fastboot -s 7f95dee9 boot <reviewed-image>`. Verify same-target candidate boot ID, 5.15.197 banner and uptime, and capture raw dmesg where obtainable and backlight/connector samples. Continue external video until recovery starts or an immediate stop is observed. Record both host and device timestamps to correlate the first image, first ESD and DRM handoff.

| Expected device uptime | Required observations |
| --- | --- |
| About 3.1–3.4 s | `boot_ctl_stopped`, `boot_link_dropped rc=0 pll_on=0`, `cold_takeover_ready`, guard `ok=1`, selected 1080×2412 at 120 Hz command mode, panel reset, `stream_first`, `pps_first rc=0`. |
| Immediately after PPS | `cold_post_on rc=0 dcs=0x29 lp=1` before `cold_dsi_enable rc=0`. Then `setcrtc_result frame=A rc=0` and `post_commit_crtc … valid=1 match=1`. |
| About 3.3 s onward | `backlight_wait start … timeout_ms=6000 poll_ms=100`. Expect `ready=1` near 8.3 s based on E5as, then `backlight_on level=400 … write_errno=0`, preferably `bl_power=0 brightness=400`. Report exact time and any readback errors. `actual=0` is expected from the stub. The deadline is about 9.3 s given the baseline wait start, with scheduler/poll granularity. |
| First delayed ESD, about 8.2–8.5 s | A real `cold_esd_read cmd=0x0a value=0x9f`, then `delayed_status conn=32 rc>0` (or positively identified same DSI connector). No mismatch or PANEL_DEAD. The brightness write may occur on either side of the ESD check. |
| Around 9.8–12 s | Capture `clock_count phase=after_esd_window` and `master_release_begin/end`, then `worker_idle`. The helper can still be waiting at the earlier idle-sample deadline, in which case there is no idle sample. |
| Through T0+34 s | No panic, Oops, command failure, underflow, timeout, PLL/RCG failure or unexpected display disruption. Preserve the timeline even if a sampled marker was only available in the post-run ring. |

**Optical pass** requires video of full-width, full-height vertical color bars, correct color order and no tear, repeated bands, half-width output, stale bootloader image or sustained flicker after activation. A short transient around reset may be recorded and assessed separately. Bars may appear early if effective brightness is already nonzero, but about 8.3 s is the intended observation window when the helper can write. Record the first complete frame and a settled frame near 20 s. Require stability through ESD and through master release. If Android visibly replaces the bars at handoff, record the exact transition and content. Treat premature takeover or lost visibility as incomplete evidence for the bars hold. A successful transport marker, 0x9f or CRTC readback alone cannot prove optical output.

**Stop and recover immediately** on transfer/identity failure, any cold-enable or takeover error, early panic/Oops, FIFO underflow, vblank/kickoff timeout, PLL/RCG regression, positive evidence of dropped frame A, raw status other than 0x9f, PANEL_DEAD, helper timeout or failed brightness write, or abnormal visible blanking/flicker/corruption. Missing evidence by the capture deadline leaves that criterion inconclusive. Preserve the first failure sample. No retry, manual brightness poke, second modeset, ESD override, flash, slot/vbmeta change or automated second boot.

## Recovery and disposition

Start the bounded normal reboot by T0+34 s or sooner on stop. Use the previously reviewed force-reset route immediately if normal recovery cannot start, or escalate by about T0+60 s if stock has yet to appear. Verify the same USB target and active slot, a fresh boot ID, stock Linux 4.19 #155 and `sys.boot_completed=1` by T0+90 s. Mark any forced reset or missed deadline as a stop even if stock subsequently returns. Capture stock identity and untouched post-run reserve5/pstore and hashes. Archive raw video, host/boot timestamps, logs, and ring parsing with the correct candidate boot segment. Only the first boot may be used for the decision.

Record separately whether host transfer completed, the exact ESD byte passed, the helper wrote brightness, the optical result passed, and recovery met the deadline. A good ESD byte with dark glass leaves the luminance/scanout path open. A marker followed by 0x99 leaves 0x29 acceptance/timing open. A different byte should be decoded before proposing another image.
