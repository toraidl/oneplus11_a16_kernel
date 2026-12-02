# E5z result: child runs, /proc is moved by switch_root

Run `e4f-e5z-run-20261202T043615Z`, image
`b3e91c8f9271c27ccea10ae881c3e72a0320e9b8214c3fa7f42a8339b2faffaa`,
stock pre boot_id `39ffd1f2`, post boot_id `ac9c4a97`.

## Confirmed

The diagnostic child runs.  reserve5 records (seq 499-502):

```
FX3SEL E5Z parent_fork a=126 b=0
FX3SEL E5Z parent_fork a=0 b=0
FX3SEL E5Z child_start a=0 b=0
FX3SEL E5Z helper_open a=3 b=0
```

`helper_open a=3` proves `/fx3-drm-test` is present and opened in the
initramfs root, and the child survived to 1.74 s.  `ps -A` shows the
long-lived `fx3-early-adb` (pid 125/334) but no `fx3-drm-test`, and no
`card_ready`/`card_timeout` record appears.

## Root cause

Android first-stage init moves both `/dev` and `/proc` into the system
root before `switch_root`.  The child's own root remains the initramfs
root, so its path lookups of `/proc/1/root/dev/dri/card0` hit the old,
now-empty `/proc` mount point: every open returns ENOENT.  The child
would log `card_timeout` at ~41.7 s, but the 4 MiB reserve5 ring
(`AUX=4194304`) filled at ~17 s of this boot and stopped recording.
The live polls (11-26 s) therefore show nothing, and the later
`card_timeout` is outside both the ring and the short dmesg window.

The early-adb helper avoids this by pinning a `/proc` fd before the
move and resolving `1/root` relative to it.

## Health

`card0-DSI-1` stayed `connected`, no SMMU/GEM/component/Oops markers,
and the phone returned to stock #155 (`boot_id ac9c4a97`) cleanly.
This is again a harness/namespace issue, not a kernel regression.

## Disposition

E5aa pins `/proc` at child start and uses `openat(pfd, "1/root/...")`
for both the card poll and the chroot.  No E5z rerun.
