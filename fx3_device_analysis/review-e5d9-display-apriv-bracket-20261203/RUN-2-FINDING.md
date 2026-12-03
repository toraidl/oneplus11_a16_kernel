# E5D9 run 2 (M2 watched-log): GPU + composition PASS, 923 s zero-fault; panel + Android-boot open

Image `1a22b9068dd7371d50b73aa4295ec99e4d9c92a1f8a62924980db72ef8de4d8e`
(ALLOW_RUN-2, perfcounter=0 throughout, STOP cleared). Stock #155
(`93c19d20…`) → candidate (`446efa16…`, 923 s) → stock #155
(`b6e86824…`). No partition writes. Optical DEFERRED (operator
absent 6 h — verdict by logs only, screen unseen).

## Functional gates: all pass

- Same bootanimation PID **1155 for the entire 923 s** (E5D8 died
  every <3 s); fc=0, snapshot ts=0 from 12 s through final sample;
  0 `GPU PAGE FAULT` in 13.5 MB kf-final.
- `dumpsys SurfaceFlinger`: `GLES: Qualcomm, Adreno (TM) 650,
  OpenGL ES 3.2` (real GPU, not software); `BootAnimation#1` +
  `BootAnimation2` layers queued (BBQ active); full hierarchy
  (TaskDisplayArea, IME, magnification) = Android substantially
  booted.
- Early-printk gap persists: 128 KiB ring holds ~8 s of userspace
  spam; first ADB at 12 s sees buffer starting at 11.45 s, so
  `E5D9_STAGE8`/`AFIRST`/KGSL-probe lines (t<11 s) rotated before
  ANY capture (host `dmesg -w` dumps-then-exits on toybox — no
  follow). STAGE8 live proof still unobserved; needs E5D10
  `LOG_BUF_SHIFT=20` or pstore path.
- dri kickoff counters NOT captured: `/sys/kernel/debug/dri/0/
  encoder31/*` denies shell (root-only); atrace not attempted.
  Kickoff/`pp_done` advancement unproven — composition inferred
  from SF layers + CPU burn, not IRQ counts.

## Android boot: BLOCKED by soundtrigger SWT (Neon confirmed verbatim)

- `/proc/asound/cards`: no soundcards (display-only image).
- logcat (5.9 MB): `W Watchdog: at ...SoundTriggerModule.
  attachToHal(SoundTriggerModule.java:187)`; **`E Watchdog: **SWT
  happen **Blocked in handler on main thread (main) for 69s`**;
  **`W Watchdog: *** WATCHDOG KILLING SYSTEM PROCESS`**;
  keystore still `await_boot_completed`. No `sys.boot_completed=1`.
- system_server dies and respawns; bootanim (1155) + SF (991)
  survive it. Matches Neon mechanism exactly on this boot.

## Verdict

- **Display GPU-init + SF composition: PASS (log evidence).**
- Panel emission: OPEN (optical deferred 6 h).
- Android boot completion: OPEN, blocked on audio combined image
  (soundcard → getProperties → SWT clears).

## Preserved

`run2/identity-pre.txt`, `host-times.txt`, `fastboot-boot.txt`,
`identity-candidate.txt` (`446efa16…`), `dmesg-host-stream.txt`
(129 KB, buffer head 11.45 s) + `.err`, `baseline.txt` (pc=0/fc=0/
ts=0), `dri-nodes.txt`, `kf-loop.txt`, `encoder-baseline.txt`
(denied), `poll.txt` (62→120 s), `dumpsys-sf.txt` (123 KB, Adreno
650 + BootAnimation layers), `poll2.txt` (149→253 s),
`audio-state.txt` (no soundcards + lshal audio), `logcat-all.txt`
(5.9 MB, SWT kill verbatim), `kf-final.txt` (13.5 MB, 0 faults),
`fx3e9m2-logs.tar`, `final-state.txt` (923 s, fc=0, PID 1155),
`identity-after.txt` (stock `b6e86824…`).
