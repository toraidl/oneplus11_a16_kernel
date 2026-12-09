# boot-kebab-v23 — permissive test ruled out; keystore2 stall (device rolled back)

- v23 = v22 image with `fx3sel.permissive=1` (SELinux permissive test),
  SHA-256 `614e0606e27f8ae4432598c81ab5ccc241b5e1786ad6dde60e8f9d4f4bec4077`.
- Result: identical stall to v20–v22. Timeline (bootcount=4, slot4,
  6,648 lines to 64.3 s): MDSS probed OK (reg-bus fix works), second-stage
  init reached `vdc cryptfs mountFstab` at 5.306 s, vold FBE decrypt started
  5.318 s, then `Waited one second for keystore2` loop to end of log.
  No surfaceflinger/zygote start. SELinux is therefore NOT the blocker.
- Stall chain (VERIFIED from timelines v20/v22/v23):
  init(pid1) blocked in vdc cryptfs mountFstab → vold waits keystore2
  service registration forever → keystore2 (pid407, started 5.194 s) never
  registers → keymaster HAL instance1 TA lookup+send then SIGABRT (same
  on FX3), instance2 silent in kmsg after ion ENOTTY (same on FX3, where
  it registers and works). qseecom-service exits status1 on both.
  Notable diff spotted: FX3 loads qcom-scm.ko with
  `fx3_shmbridge_nodt=1` module param; kebab stock init loads it with "".
- External follow-up to the first reviewer (Devin Opus 5.5) failed:
  weekly quota exhausted. At operator request, switched to
  Devin SWE-2.1 (`swe-2-1-medium`) with a self-contained delta brief
  (keystore2/keymaster/qseecom registration analysis, read-only).
- Device state after test: rolled back to stock `boot_ksu.img`
  (`d7f31ee8…`) on boot_a via REC dd + readback verify; stock system
  verified online (4.19.325-perf+, boot_completed=1, slot _a).
  No further flashes pending until external analysis picks the next test.
