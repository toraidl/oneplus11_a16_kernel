# E5ak result: guard works; atomic TEST_ONLY EINVAL; runner false fault

Run `e4f-e5ak-run-20261202T072636Z`, image
`5c4b403216065148bb67ff9c6859be7fd34586a3a82a8abcf2a5fba499c97f8c`.
Stock pre boot_id `0b1cf350`, post `6a40c911`.

## Positive

- `plane_scan id=58 fb=0 crtc=126 possible=0x3f`, `id=77 fb=0
  crtc=126`, plus four free primaries on crtc 0.  The helper chose
  plane 58 and logged `atomic_route plane=58 plane_fb=0 plane_crtc=126
  connector_crtc=126 active=1 mode_id=224`.
- The private debugfs guard worked for the first time:
  `debugfs source=private_mount fd_ok=1`,
  `guard_debugfs name="msm_drm dev=ae00000.qcom,mdss_mdp" enable=0
  panic=0 ok=1`, `guard_result debugfs=1`.
- `buffer frame=A fb=225` at `1080x2412x120cmd` (vertical bars).

## Blocker

```
test_only_begin fb=225
probe_stop step=test_only errno=22
worker_exit_fail ret=1 drop_master=1
```

`errno=22` is EINVAL from `DRM_IOCTL_MODE_ATOMIC(TEST_ONLY)`.  The
vendor SDE atomic check rejects the plane-only request (no connector /
CRTC state, or a vendor-specific plane constraint).  No commit and no A
frame.  The worker correctly dropped master and closed the fd; the watch
reaped it (`worker_reaped code=1`).

## Runner false fault

Poll 2's `dmesg | tail -20` contains the `FX3ADB ev=adbd_stderr` lines
for the poll's own shell command; that command string contains
`reg-dump|debug-bus|Kernel panic`.  The runner's fault grep matched its
own command text, declared a fault at 07:27:14, and issued `adb reboot`.
The reserve5 tail shows the system entering a normal shutdown at 14.3 s
(servicemanager/vold/hwservicemanager SIGTERM), not a kernel panic.  The
operator force-reset at ~30 s; stock returned.  This was a harness
false positive, not a display hang.

## Next (E5al)

- Use the **legacy `DRM_IOCTL_MODE_SETCRTC`** at the same active
  `1080x2412x120cmd` mode with the same A FB and the validated guard.
  This is the E5ag A path; no atomic plane-only check, no B.
- Runner: filter out `FX3ADB ev=adbd_stderr` before the fault grep;
  only match real kernel dump/panic/kickoff lines.  Do not print
  `FORCE RESET NOW` until 20-30 s of stock wait; a normal shutdown can
  take that long.
- The guard stays; on a commit failure drop master/close.
