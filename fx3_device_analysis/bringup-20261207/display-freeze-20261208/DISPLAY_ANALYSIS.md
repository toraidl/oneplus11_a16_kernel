# Display-side analysis of `capture-235730` (ADFR fakeframe burst / wr_ptr waits)

Analyzed by the display line on 2026-12-09. Source capture:
`capture-235730/` and `freeze-235530/` in this directory (commit `0201e2eaa`).
Kernel tree used for the code references:
`fx3_device_analysis/review-e5s-sol-splash-20261202/src/display-drivers/`.

## 1. Verdict

The display path shows **no fault** in either capture:

- no `fifo_underflow`, no `wr_ptr` timeout, no ESD, no `wait for commit done failed`,
  no `SDE_ERROR` at all;
- the `FX3SEL hb` stacks show the *normal* cmd-mode commit-done wait, not a stuck one;
- the ADFR fakeframe burst is the **consequence** of the upper layer not submitting
  frames, not a cause of it.

The common factor of both captures is an **APR/audio (ADSP) message storm**, not the
display driver. The black part of the visible symptom is the brightness setting.

## 2. ADFR fakeframe burst — what it actually is

`dmesg.txt` has 322 `qcom,mdss-dsi-adfr-fakeframe-command` lines, but they span
**110.933 → 131.660 s = 20.7 s**, not ~130 s:

| deltas | count |
|---|---|
| < 20 ms (60 Hz) | 298 |
| 20–50 ms | 13 |
| 50–200 ms | 6 |
| 0.2–1 s | 2 |
| > 1 s | 2 (max 9.38 s) |

One continuous 60 Hz run of **287 commands ≈ 4.8 s**, then sporadic bursts.

Mechanism (`oplus/oplus_adfr.c`):

- `oplus_adfr_fakeframe_check()` sets `need_send_fakeframe_cmd = true` **only when
  `sde_crtc_frame_pending(sde_enc->crtc)` is false** — i.e. when no new frame is
  queued (`oplus_adfr.c:2000-2009`).
- `oplus_adfr_fakeframe_handle()` then sends the DCS command before the commit
  ("send fakeframe cmds before commit to trigger ddic flush panel next frame").

So a continuous 60 Hz fakeframe stream means "commits are happening but SurfaceFlinger
has nothing new to show" for ~5 s. That is an idle/stall **marker**, not a display error.

Healthy comparison: the current boot (uptime 515 s, same kernel class)
`dmesg | grep -c adfr-fakeframe` = **0**. So the burst is not a normal idle pattern —
it marks the window in which the UI stopped producing frames.

What was happening in that window (same dmesg / logcat):

- `110.933–111.02 s`: 22 × `q6asm_get_audio_client: invalid session: 0` inside an
  APR/glink storm (`apr_rx_dispatch ... rc=0`, `glink_tx ... fifo_rc=0`), and
  `111.233 msm_pcm_playback_close: CMD_EOS failed`;
- `FX3SEL hb` at `111.215`: `D0=4607:HwBinder:843_6:msm_component_close [platform_dlkm]`
  (a binder thread inside audio component teardown);
- logcat 23:56:29–23:56:43: `Timeout executing service`, `BindApplication timeout`,
  `Timeout waiting for drawn: undrawn=[NotificationShade]`;
- 23:57:27 (`VRR [OTI-ADFR]`): `targetRate change from 60 to 0`, while the user was
  still touching the panel (`GestureLog_OplusMultiPointerDetector`).

That is an AP-side stall with the display idling behind it. The fakeframe burst ends at
131.66 s and the very next line is `rd_ptr_irq interval=8 ms` (120 Hz), i.e. the panel
resumes normally as soon as frames appear again.

## 3. wr_ptr / commit waits — not timeouts

`FX3SEL hb` samples the commit kthread (225 / `crtc_commit:131`) here:

```
sde_encoder_helper_wait_for_irq
  <- _sde_encoder_phys_cmd_wait_for_wr_ptr
  <- sde_encoder_phys_cmd_wait_for_commit_done
  <- sde_encoder_wait_for_event
  <- sde_kms_wait_for_commit_done
```

This is the **normal** command-mode commit path: every commit waits for the WR_PTR IRQ
once. It is not evidence of a stall.

A real timeout produces (code references):

- `_sde_encoder_phys_cmd_wait_for_wr_ptr()` returns `-ETIMEDOUT`
  (`sde/sde_encoder_phys_cmd.c`), and `_sde_encoder_wait_timeout()` records
  `SDE_EVT32(..., SDE_EVTLOG_ERROR)`;
- `sde_kms_wait_for_commit_done()` then prints
  `SDE_ERROR("crtc:%d, enc:%d, cwb_d:%d, wait for commit done failed ret:%d")`
  and calls `sde_crtc_request_frame_reset()` (`sde/sde_kms.c:1740-1746`).

In both captures: `grep -c "wait for commit done failed"` = **0**, `grep -c SDE_ERROR` = **0**,
`grep -c fifo_underflow` = **0**. So the waits all completed.

Caveat when reading `FX3SEL hb`: the `dt=` field is `ktime_now - t0` in ms (uptime since
the heartbeat patch loaded), **not** the duration of the wait. Do not read `dt=114080`
as a 114 s stall.

## 4. The black screen in `capture-235730`

`dumpsys-display.txt`: `Display State=ON`, `mScreenState=ON`,
`mBrightnessState=3352.0`.

The slider range on this ROM is 0..8187, and the measured kernel DBV curve is
gamma ≈ 2.3 (see `../PROGRESS.md`, 2026-12-08 brightness entry):
3352 ≈ 41 % of the slider ≈ DBV 200–250 of 2047 ≈ 10–12 % panel brightness.
That is "black" in a lit room, with no display fault. The setting has since been moved
to 7000 (DBV ~1449) and auto-brightness was turned off (no ALS in DT yet).

## 5. `花屏` (corruption) — what is still unexplained and how to pin it

There is no kernel-side error that explains the corruption. Two candidates remain:

1. the ADFR idle/fakeframe path (the only display-side activity in the window,
   and the one path patches 0001–0004 do **not** cover);
2. the framebuffer itself (composition/SF) rather than the panel.

Cheapest discriminator, next time it happens:

```sh
# 1. is the artifact in the framebuffer or on the panel?
screencap -p /data/local/tmp/fx3-garble.png     # artifact present => SF/composition
                                               # artifact absent but visible on panel => DDIC/DSI

# 2. display-side state at that instant
dmesg | grep -E "rd_ptr_irq interval|adfr-fakeframe|underflow|wait for commit done failed|dce" > /data/local/tmp/fx3-disp.txt
cat /sys/kernel/debug/dri/0/debug/core_irq
cat /sys/kernel/oplus_display/esd_status
```

A/B tests (both reversible, no flash):

```sh
# A. disable the ADFR fakeframe bit only (0x7 -> 0x5: GLOBAL|VSYNC_SWITCH, fakeframe off)
echo 0x5 > /sys/kernel/oplus_display/adfr_config
# restore: echo 0x7 > /sys/kernel/oplus_display/adfr_config

# B. rule out SA/ADFR refresh switching, pin 60 Hz
settings put system min_refresh_rate 60.0
settings put system peak_refresh_rate 60.0
```

If `花屏` disappears under A it is the fakeframe path; if it survives A but disappears
under B it is the ADFR mode switch; if it survives both, capture the screencap and it is
most likely composition, not the panel.

## 6. Freeze line (`freeze-235530`) in one paragraph

`frozen-segment.txt` has **0** fakeframe lines, and after 244.999 s no display/DSI/SDE
message at all until the log stops at 578.668 s. The tail is an APR/glink exchange with
`svc=4 op=0x110e8 token=1024 payload=8` and `apr_tx op=0x100fc` — the APR (audio) service,
mid-storm, no panic, no suspend. The display is not part of that freeze either; the
shared suspect with the 23:57 black screen is the audio/APR teardown path
(`q6asm_get_audio_client: invalid session: 0` appears in both).
