# Runtime checklist — oplus_hans.ko on the Find X3 5.15 port

One boot only. The candidate is booted transiently with `fastboot boot`; nothing
is written to any partition, so a plain reboot returns to the installed image.

Candidate:

```
/home/bruce/kernel_build/fx3_device_analysis/review-hans-20261205/
  boot-stage13-touch-neon4-ksu-v3.2.2-kgsl-abi-fix-hans.img
SHA-256 1cbd734f5f9a11285c2f721671d71fe021de32aa26ec4e609a3a5e77a0222b5c
size    99,254,272 bytes  (cap 100,663,296)
```

Host-side pre-check (before the single boot):

```
sha256sum boot-stage13-touch-neon4-ksu-v3.2.2-kgsl-abi-fix-hans.img
fastboot boot boot-stage13-touch-neon4-ksu-v3.2.2-kgsl-abi-fix-hans.img
```

Wait for USB re-enumeration, then run every gate below in this same boot.
Record the output verbatim in a new capture directory (do not overwrite any
earlier capture). All commands are read-only; no `stop`/`start`/`setprop ctl.*`
is used anywhere in this checklist.

---

## Gate 1 — boot reached userspace

```
adb shell getprop sys.boot_completed
adb shell getprop ro.boot.bootreason
adb shell uptime
adb shell getprop init.svc.zygote
```

PASS: `sys.boot_completed=1` within the normal window, `init.svc.zygote=running`,
uptime keeps increasing. (Boot animation exit / launcher visible.)

FAIL: recovery mode, bootloop, or no adb — collect the previous-boot logs via
the stock recovery procedure and STOP.

## Gate 2 — module is loaded

```
adb shell 'lsmod | grep -E "^oplus_hans\b"'
adb shell 'cat /sys/module/oplus_hans/refcnt'
adb shell 'cat /proc/modules | grep oplus_hans'
adb shell 'dmesg | grep -E "hans_core_init|hans_handler|oplus_hans"'
```

PASS:
- `lsmod` shows `oplus_hans` with a non-zero refcount (at least the genl family
  and the registered vendor hooks hold references).
- `dmesg` contains `hans_core_init: -` (the module's init message from
  `hans.c`).
- `dmesg` contains no `disagrees about version of symbol`,
  `Unknown symbol`, `invalid module format`, or `module verification failed`.

If `dmesg` reports a version disagreement, stop: that is a kernel/Module.symvers
identity problem, not a userspace problem.

## Gate 3 — generic-netlink family `oplus_hans` exists

```
adb shell 'cat /proc/net/netlink'
adb shell 'cat /proc/net/netlink | grep -i oplus_hans'
adb shell 'dmesg | grep -E "LOOP_BACK|support cgroupv2"'
```

PASS:
- `/proc/net/netlink` contains at least one `NETLINK_GENERIC` row (`Eth 16`) —
  the kernel's genl socket is present as soon as the family is registered.
- On builds whose netlink table prints family names, `grep -i oplus_hans` must
  match. **This 5.15 tree prints numeric protocols only**
  (`netlink_native_seq_show()` in `net/netlink/af_netlink.c` has no name
  column), so an empty `grep` here is *not* a failure by itself; the
  authoritative family/handshake proof is the next line.
- `dmesg` shows the handshake after `/system_ext/bin/hans` connects:
  `hans_handler: --> LOOP_BACK, port = <pid>` and
  `hans_kern_support_cgrpv2: hans support cgroupv2`.

FAIL: no `LOOP_BACK` line after ≥30 s and repeated
`HANS createRcvThread: genl_get_family_id failed` in logcat → see Gate 5.

## Gate 4 — init knows the service is running

```
adb shell getprop init.svc.hans
adb shell getprop persist.sys.system.abnormalboot
```

PASS: `init.svc.hans=running` and `persist.sys.system.abnormalboot` empty (or
free of `zygote reboot by zygote_secondary`).

FAIL: `restarting` (the pre-fix state) or any `zygote reboot` reason.

## Gate 5 — daemon no longer fails family resolution

```
adb shell 'logcat -d -s IHansComunication' | tail -40
adb shell 'logcat -d | grep -c "genl_get_family_id failed"'
adb shell 'ps -A | grep -E "system_ext/bin/hans|/system_ext/bin/hans"'
adb shell 'pidof hans'
```

PASS:
- `genl_get_family_id failed` count is **0** for this boot.
- The `hans` process exists, and `pidof hans` stays stable across two samples
  60 s apart (it must not be re-spawned every 5 s).

## Gate 6 — system_server HANS handler does not crash (10 minutes)

```
adb shell 'pidof system_server'          # sample 1
adb shell 'logcat -b crash -d'
adb shell 'logcat -d | grep -E "FATAL EXCEPTION IN SYSTEM PROCESS|HansMainHandler|OplusHansManager"'
adb shell 'dmesg | grep -iE "zygote.*(reboot|crash)|watchdog"'
# wait >= 10 minutes without rebooting, then:
adb shell 'pidof system_server'          # sample 2, must equal sample 1
adb shell uptime
```

PASS after ≥10 minutes:
- `pidof system_server` identical in both samples.
- No `FATAL EXCEPTION IN SYSTEM PROCESS: HansMainHandler` and no
  `NullPointerException ... IOplusOsenseCommonManager.getAppStatus`.
- No `zygote reboot by zygote_secondary`, no zygote restart in `dmesg`/crash
  buffer; `uptime` ≥ 600 s and still climbing.

## Gate 7 — KernelSU still works

```
adb shell '/system/bin/su -c id'
adb shell 'ls -l /system/bin/su'
adb shell 'dmesg | grep -i kernelsu'
```

PASS: `uid=0(root) gid=0(root) ...` from `su -c id`; KernelSU version string
present; no KSU error in dmesg. (The image carries the verified KSU v3.2.2
kernel and userspace from the base candidate.)

## Gate 8 — KGSL still loaded

```
adb shell 'lsmod | grep msm_kgsl'
adb shell 'cat /sys/class/kgsl/kgsl-3d0/gpu_model'
adb shell 'dmesg | grep -iE "kgsl|adreno" | tail -20'
```

PASS: `msm_kgsl` present, `gpu_model` readable (e.g. `Adreno610`/`A610`), no
KGSL fault/probe failure newer than the boot baseline. The packed
`msm_kgsl.ko` is byte-identical to the previously validated `a688a055` build.

## Gate 9 — no display / audio regression

```
adb shell 'cat /sys/class/drm/card0-DSI-1/status'
adb shell 'dmesg | grep -iE "msm_drm|dsi|panel" | tail -20'
adb shell 'cat /proc/asound/cards'
adb shell 'dumpsys media.audio_flinger | head -20'
adb shell 'media volume --stream 3 --get'   # optional, read-only query
```

PASS: DSI connector `connected`, panel initialised without new errors, ALSA
card list unchanged from the KGSL base boot, AudioFlinger reports an output
device, and the UI renders at the expected resolution/refresh rate.

---

## Abort / rollback

`fastboot boot` does not modify flash. If any gate fails:

1. Keep the capture directory and the boot's `dmesg`/logcat.
2. Reboot normally (`adb reboot`) — the installed boot image is untouched.
3. Do not retry the candidate in the same run; report the failing gate and the
   exact error text.

## Notes for the operator

- The module is unsigned (`CONFIG_MODULE_SIG_FORCE` is not set in the target
  config), so loading taints the kernel with `module verification failed`-style
  taint flags only if the kernel logs it; this is the same situation as the
  already-validated rebuilt `msm_kgsl.ko`.
- `CONFIG_CFS_BANDWIDTH` is not set in the target kernel, so the optional
  cpuctl (`SYNC_BINDER_CPUCTL`/`SIGNAL_CPUCTL`/`CPUCTL_TRANS`) paths compile to
  no-ops. Freeze/unfreeze reporting (binder, signal, package, frozen-trans)
  is unaffected.
- If the stock daemon negotiates `HANS_USE_CGRPV2`, expect the
  `hans support cgroupv2` line; it is informational.
