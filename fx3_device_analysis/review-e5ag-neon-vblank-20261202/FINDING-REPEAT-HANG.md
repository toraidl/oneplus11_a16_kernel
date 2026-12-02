# E5ag repeat run: hard hang at ~6.8 s

Run `e4f-e5ag-run-20261202T063009Z`, same image
`b480129913d7d59645eb674da8daac1b6058aa1409166171b42c5b5d0fa5ea8e`
as the clean E5ag run.  This was one deliberate repeat for optical A/B
observation (the first window was missed); no source or image change.
Stock pre boot_id `84bcf3a0`, post `cd2a2aab`.

## Timeline (reserve5 + live dmesg)

| t (ms) | Observation |
| --- | --- |
| 3541 | watch pid=126; worker pid=220 |
| 3543 | route conn=32 crtc=126 pipe=0 `1080x2412x120cmd`; initial crtc fb=0 mode_valid=1 |
| 3577 | buffer A fb=43, vertical |
| 3604 | setcrtc_begin A; **seven DSI FIFO underflows** at 3623-3627 ms |
| 3741 | setcrtc_result A rc=0; GETCRTC fb=43 match=1 |
| 4341 | vblank A `rc=-1 errno=4 alarm=1 advanced=0` |
| 6241 | flip_begin B fb=226; flip_result B rc=0 |
| 6259 | pclk0 RCG WARN (`disp_cc_mdss_pclk0_clk_src` update timeout), T199 |
| 6799 | last recorded kmsg line (init late-init); logger/heartbeat stops |

The post reserve5 has 3,693 records and ends at 6.799 s.  Unlike the
first E5ag run there is no `PANEL_DEAD` line before the stop; the
system dies before the ESD worker reaches it.

## Failure mode

ADB `get-state` still reports `device`, but every `adb shell` hangs and
`adb reboot` times out (rc=124).  The user forced a power reset; stock
4.19 #155 returned with `sys.boot_completed=1` and boot_id
`cd2a2aab`.  pstore is empty; there is no kernel panic record.

The hang is non-deterministic: the first E5ag run (2 underflows)
survived to 93 s and returned cleanly; this repeat (7 underflows)
wedged at ~6.8 s.  The extra underflows and the B flip/RCG window are
the leading candidates; the exact lock/IRQ path is not yet known.

## Optical evidence

The user photographed the bootloader fastboot screen after the first
E5ag run: a colorful static/noise band across the top ~1/5 of the
panel, with normal fastboot text below.  This is residual panel/DSI
corruption, not the A/B pattern; the panel is not dead (fastboot
renders), but the top region is left in a bad state.

## Safety

Do not repeat this image again.  The next reviewed boot must use
bounded ADB commands, a host-side hard timeout, and a force-reset /
watchdog path.  No unbounded `adb shell` capture.

## Disposition

Handed to Claude Opus 5.5 Medium (Devin) with the clean and hung runs,
the fastboot photo description, Neon's A/B analysis, the current-mode
hypothesis, and the GPU/allocator chain.  Task:
`[Opus 5.5: DSI underflow and hard hang solution](t3-thread://v2/5345ece3-e892-4acd-ba14-3da70988e589/thread:delegated-task:command%3Amcp%3A3f5cdfd7-7398-4662-90a3-02af84352226%3Adelegate-task%3Af8a3f9f8-2a33-4675-bb20-d9cf08fb63d6)`.
