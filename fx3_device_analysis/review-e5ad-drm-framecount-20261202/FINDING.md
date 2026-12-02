# E5ad result: debugfs at /debug aborts init's switch_root

Run `e4f-e5ad-run-20261202T050701Z`, image
`fa105293377888be27ec15236fc76a00c4ecaa84a051ba406dba9213674872cd`.
The 5.15 boot never reached ADB; the stock watchdog recovered at ~38 s
(boot_id 62f92069).

## What worked

The mknod init child and the fixed helper ran at 3.30 s:

```
card_ready a=17 b=5
FX3SEL E5U drm_test_start
debugfs_mount_ok
open_ok path=/card0
set_master_ok
display_ready=1 waited_ms=0        <- E5ac's 20 s was the EFAULT bug
resources conns=1 crtcs=6 encs=1 fbs=0
connector id=32 ... modes=14
addfb_ok fb=42
setcrtc_before ... 1080x2412@120
setcrtc_ok conn=32 crtc=126 fb=42
dbg_after_setcrtc no_vblank
hold_begin_20s fbcount=-1
```

## Root cause of the abort

```
init: Switching root to '/system'
init: Unable to move mount at '/debug': No such file or directory
init: InitFatalReboot: signal 6
init: Reboot ending, jumping to kernel
```

The helper mounted debugfs at `/debug`.  Android first-stage
`SwitchRoot` enumerates **every** mount in the old root (`GetMounts`)
and moves each to `/system/<path>`; the system root is EROFS, so
`mkdir("/system/debug")` fails, `mount --move` returns ENOENT, and
init's `PLOG(FATAL)` aborts PID 1.  Any mount created before
switch_root would fail the same way, whatever its path.  The
`clk-rcg2 update_config` WARN and the DSI command failures that follow
are the DRM shutdown path racing the reboot, not the SETCRTC itself.

## Evidence

- reserve5 records 1541-1560 (helper), 1621-1634 (switch_root/abort),
  1638-1727 (shutdown WARN/DSI errors).
- No SMMU fault or kernel panic; pstore empty.

## Disposition

E5ae keeps the same helper but mounts debugfs at `/fx3d`, which init's
switch_root does not move.  The early SETCRTC path (3.3 s) remains
unproven because this run died at switch_root, not at the commit.
