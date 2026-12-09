# boot-kebab-v24 — logcat-capture diagnostic (built, awaiting one flash)

- Image: `boot-kebab-v24.img` SHA-256 `877680a39313d8972da035d7f36263ba7dd0c42010c23fa44868a2cc5ce7d926`
  (86,990,848 B). Fixed DTB (channel@0 + DISP_HF_AXI + reg-bus flatten,
  dtb `763a29e4…`), stock init via diagnostic wrapper (evidence-only
  `wrapper_v24.c` in this directory; not in the public repo).
- External review (Devin Opus 5.5, first task; SWE-2.1 follow-up reached
  the same chain): keystore2 registers only after constructing the
  mandatory TEE security level, which requires keymaster HAL
  `getHardwareInfo()` success. On kebab the HAL never registers:
  instance1 TA lookup+send then SIGABRT, instance2 silent after ion
  ENOTTY. FX3 positive control is the E5b-noGPU reserve5 log (listener
  response SCM, keystore2 found, mountFstab completes) — not the
  audio-38 capture. `fx3_shmbridge_nodt=1` is already active on kebab;
  SELinux ruled out by v23; f2fs invalid-magic noise is on both.
- v24 changes vs v22: wrapper staged loads (deps-first order, socinfo
  added — the omission that invalidated v6–v19 ICC readings), then
  exec init.stock; logger child additionally dumps
  `logcat -d -b main,system,crash -t 400` into the kernel_log stream
  every ~15 s once /system/bin/logcat exists, capturing keymaster HAL
  and keystore2 userspace failure reasons into the partition.
- Test criterion (no screen watching): flash from REC, wait ~3 min,
  pull kernel_log in REC, grep the LOGCAT DUMP sections for
  keymaster/keystore2/vold errors. Success also visible as desktop.
- Device currently rolled back to stock `boot_ksu.img` (`d7f31ee8…`,
  verified boot_completed=1) while this diagnostic was built.
