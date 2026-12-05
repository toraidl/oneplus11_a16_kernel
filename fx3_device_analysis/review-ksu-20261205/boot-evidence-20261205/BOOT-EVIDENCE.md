# Upstream KernelSU v3.2.2 boot test, 2026-12-05 16:11 CST

Candidate: review-ksu-20261205/impl/boot-stage13-touch-neon4-ksu-v3.2.2.img
sha256 71340eb8bffc56eb0682dd0f94b85294967391ea100938846abd0252972bd33b,
98,840,576 B; embedded Image 6f1c834c; upstream tiann/KernelSU v3.2.2 45910a5d.

## Result: PASS (root works)

- `uname -r`: 5.15.197-o-g5f6c469e916c-dirty
- `getprop sys.boot_completed`: 1 (uptime 189 s)
- No 4.1-4.5 s halt; the kernel completed boot.
- `/system/bin/su -c id` -> `uid=0(root) gid=0(root) groups=0(root)
  context=u:r:ksu:s0`; plain `su -c id` also uid=0.
- KernelSU active in kmsg: repeated `KernelSU: hook_manager: unmark <pid>
  exec ...` and `KernelSU: handle_setresuid ...`; no preinit-runner and no
  selinux_hide lines (upstream v3.2.2 behavior).
- Touch: `/sys/bus/i2c/devices/3-004b/driver -> synaptics-s3908`.
- Audio: `kona-mtp-snd-card` present.
- Watchdog: `/dev/fx3-e5bq-watchdog.cancel` created at boot; live capture.sh
  7416594e (no-camera-stop hygiene).
- WiFi /data modules from the earlier Route-A test still fail (expected; not
  part of this candidate).

## Preflight inventory (stock 4.19, read-only)

- `/data/adb/ksud`: 5,973,416 B, sha256 07942087ac9f149437bcecc694d8b76e6a251f04ef16bdcb804ec9a8475a3d03
  (the stock's newer downstream ksud).
- `/data/adb/ksu/{bin,lib,log,preinit_status}` present.
- `/system/bin/su`: 298,120 B (stock). No /system/xbin/su.
- `pm list packages | grep -i kernelsu`: no output (the me.weishu.kernelsu
  manager was not listed/visible). Root escalation works at the kernel hook
  level even without the manager; the manager/UAPI compatibility remains open
  (the stock ksud is the newer downstream line; this candidate is upstream
  v3.2.2 driver 32425).
