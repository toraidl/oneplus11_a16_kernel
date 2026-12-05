# Find X3 launcher: 8T bridge capture results

## Conclusion

The strongest evidence points to an HWUI RenderThread stall while waiting for
an Adreno/KGSL command timestamp during EGL surface teardown. Launcher main
then blocks waiting for RenderThread work, stops acknowledging input, and
ActivityManager kills the launcher after an ANR. That directly explains the
long home-screen outage and the icons disappearing while Launcher is dead;
the repeated multi-second frame stalls explain slow entry/recovery.

This does not yet prove which kernel or GPU scheduling bug prevented timestamp
completion. The kernel log bundle contains no KGSL/Adreno/GPU line with an
error, fault, hang, timeout, reset, or failure keyword. No timestamp value,
retirement event, or ioctl return code was captured. The specific reported
horizontal one-icon jitter was not reproduced with a synchronized video or
FrameTimeline capture, so it remains a related but not directly proven visual
symptom.

## Capture route and boundaries

- Workstation ADB reached the OnePlus 8T KB2000 at `192.168.144.228:5555`.
- The 8T's phone-side ADB reached Find X3 serial `7f95dee9` over USB. The
  target was PEDM00 on kernel `5.15.197-o-g5f6c469e916c-dirty`, boot ID
  `5c173842-b0bd-47f7-937b-6fe741183f70`.
- Phone-side capture started at 2026-12-05 14:28:07 CST, uptime 811.76 s.
  The last 1-second sample is 14:28:22 CST, uptime 826.07 s. The sampler then
  records system_server and SurfaceFlinger disappearing and repeated
  `logcat_exit_126`; the root logger records `zygote=stopped` at uptime 830.75.
- Persistent ring logs and ANR traces were subsequently pulled through the
  same 8T bridge. The target later re-enumerated on a separate 4.19.325-perf+
  boot (`boot_id=81c76059-1bd2-42e9-b40d-b1bb14569553`,
  `ro.boot.bootreason=reboot,shell`). The capture did not request a reboot;
  the cause is not established. At the final read-only check the 8T reported
  no USB host connection and its nested ADB listed only its own emulator.
- No scripted swipe/app launch/force-stop reproduction was performed during
  this short capture. `getevent.txt` is empty; `gfx-before.txt` reports zero
  rendered launcher frames. Treat this as log/stack diagnosis, not a controlled
  visual reproduction.

The corrected target identity record is in [00_identity.txt](00_identity.txt).
The untouched tar and pulled root logs have SHA-256 entries in
[SHA256SUMS](SHA256SUMS).

## Direct evidence

### 1. Input ANR followed by launcher death

At 14:26:02 CST, WindowManager recorded the pending touchscreen DOWN at
`(541.5, 2411.8)` for `[Gesture Monitor] swipe-up`. At 14:26:07.466,
ActivityManager reported `Input dispatching timed out` after 5000 ms for
Launcher PID 768. At 14:26:07.488 it killed PID 768 with the explicit reason
`user request after error: Input dispatching timed out`; PID 768 died at
14:26:07.608. This is an ANR recovery kill, not an LMKD kill.

Launcher PID 6099 restarted at 14:26:17.904. Startup immediately showed
Choreographer dropping 444 frames and an HWUI `Davey! duration=3943ms`, then
further frame drops and Daveys of 1119 ms and 1061 ms. At 14:27:17.001 the
same process ANRed on a `SCREEN_OFF` broadcast, was killed after error, and
died at 14:27:17.152; a new process was started at 14:27:17.242. This repeated
ANR/death/restart cycle is consistent with the missing home surface and slow
return.

Evidence: [event log](reboot-evidence/fx3diag-20261205-1426/logcat.txt),
[window snapshot](extracted-5.15/launcher-cap-20261205-1426/window-before.txt),
[PID 768 ANR trace](reboot-evidence/anr/temp_anr_7939924823534926081.txt),
[PID 6099 ANR trace](reboot-evidence/anr/anr_6099_2026-12-05-14-27-08-682).

### 2. The synchronous wait chain

Both ANR traces show the launcher main thread waiting in
`pthread_cond_wait` / `std::__1::__assoc_sub_state::__sub_wait` during
`RenderProxy::RenderProxy` and `ThreadedRenderer` creation through
`ViewRootImpl.enableHardwareAcceleration` / `SurfaceControlViewHost.setView`.
The launcher cannot complete this work until its RenderThread processes the
queued operation.

In both traces, RenderThread is blocked in
`ioctl_kgsl_cmdstream_waittimestampevent` from `/vendor/lib64/libgsl.so`,
through the Adreno GLES library, while `eglDestroySurfaceImpl` is called from
HWUI `EglManager::destroySurface` → `SkiaOpenGLPipeline::setSurface` →
`CanvasContext::discardFreeBuffers`. The kernel wait-channel snapshot says
`adreno_drawctxt_wait` for RenderThread. The first trace shows this at lines
719–731 (with wchan at 3379); PID 6099 repeats it at lines 902–914 (wchan at
3799). This is direct evidence for the blocked graphics-fence/timestamp wait,
not merely a slow icon database load.

Evidence: [PID 768 main and RenderThread stacks](reboot-evidence/anr/temp_anr_7939924823534926081.txt),
[PID 6099 main and RenderThread stacks](reboot-evidence/anr/anr_6099_2026-12-05-14-27-08-682).

### 3. Competing explanations

- **Low memory / LMKD: unlikely for these incidents.** At capture start the
  sampler recorded 3,248,264 kB MemAvailable, launcher RSS about 347,712 kB,
  low memory PSI (`some avg10=0.00`), and no swap. At the end MemAvailable
  was about 3,987,056 kB. The two observed launcher deaths are explicitly
  after-error ANR kills. The 14:26 ANR CPU snapshot does show elevated
  `adsprpcd` usage and system activity; this may aggravate scheduling but
  does not displace the captured RenderThread wait as the direct blocker.
- **Camera HAL crash loop: possible load amplifier, not proven primary cause.**
  Repeated CameraX provider aborts and tombstone/dropbox work continue during
  the incident. No captured stack connects that work to the RenderThread's
  KGSL wait. The camera service was not stopped.
- **Launcher DB/icon cache: weak support.** No stack identifies SQLite or
  icon-cache reload as the blocking call. Lifecycle and renderer creation
  appear in the synchronous path.
- **SurfaceFlinger/display path: not the captured stall point.** The blocked
  thread is Launcher RenderThread waiting in the graphics client/KGSL ioctl.
  No matching SF/SDE/DSI error was found in the captured kernel logs. This
  does not rule out an upstream GPU retirement or waiter-signaling defect.
- **KGSL/Adreno: strongest mechanism; exact defect unknown.** A process stack
  proves the waiter is sleeping in the KGSL timestamp ioctl, but the dump
  lacks context ID, requested timestamp, retirement progress, fence producer,
  return code, and scheduler wake timing. Do not patch by forcing a wake,
  skipping waits, or increasing a global timeout.

## Next useful diagnostic on a verified 5.15 boot

Keep the capture read-only and arm a 30–45 s Perfetto trace before one
controlled launcher transition. Include scheduler wake/switch, Android input,
window and graphics slices, and only KGSL/dma-fence/ioctl tracepoints actually
advertised by that kernel. Record the RenderThread TID and correlate
wait entry, target timestamp, timestamp retirement, callback/wakeup, GPU
fault/reset and thread rescheduling. Avoid repeatedly polling `dumpsys gfxinfo`
during the event because it can add a synchronous graphics-memory query to
the launcher main thread. Pair with external video or FrameTimeline to verify
whether the single-icon jitter occurs before or after the process restart.

Do not compare the captured 5.15 segment to the later 4.19 boot as a same-boot
control. First re-verify target serial/model, kernel and boot ID after the
Find X3 is reachable again through the 8T.
