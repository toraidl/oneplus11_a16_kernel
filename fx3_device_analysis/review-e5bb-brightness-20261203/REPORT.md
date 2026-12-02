# E5BB brightness-only diagnostic

E5az's 45, 60 and 90 second snapshots show `brightness=4095`,
`actual_brightness=0`, and `bl_power=0`. The captured helper messages
provide no positive result for a write of 400. The 12/20 second screen
files are empty. Pillow read the 45/60/90 second and final captures as
1080×2412 RGBA with alpha extrema `(0, 0)`. Optical panel state needs
the synchronized panel recording on the next run.

E5BB starts from packed E5ax. Its kernel, DTB, and all 71 module payloads
and module lists match that base, including `msm_drm.ko`. It replaces
ramdisk `init` with the E5ay wrapper and adds a brightness-only helper
at `/fx3-drm-test`. The stock init is preserved. The extra boot-v2 field
only adds `log_buf_len=16M` to retain diagnostic markers. This path has
no ADSP or FastRPC staging or DCS override.

The helper waits until T+20 s, then reopens PID 1's current root on each
poll until T+65 s. It requires DSI enabled and a backlight limit that
supports level 400. It reads `brightness`, `actual_brightness`, and
`bl_power`, logs `bl_write_begin`, writes 400 once to
`1/root/sys/class/backlight/panel0-backlight/brightness`, and records
`bl_write rc=… errno=…` with immediate, +1 s and +5 s readbacks on
success. It also logs a distinct path/readiness timeout.

## Offline verification

Image 80,547,840 bytes. GATE1–6 passed with 71 modules, 4,921 import
CRCs and zero unresolved symbols. Boot-v2 fields and payloads were
read back, including the two expected ramdisk member differences.
Run `sha256sum -c SHA256SUMS` in this directory. See
[payload readback](payload-readback.txt) and [ABI gate](offline-gate.txt).
Rebuild with `python3 ../build-pid1-diag.py brightness`.

## One temporary boot

Copy `E5BB-brightness.img`, `ALLOW_RUN`, and
`work/run-e5bb-8t.sh` to `/data/local/tmp/fx3-e5bb/` on the 8T
OTG host. After the active STOP record has been reviewed, start the
optical recording of the Find X3 panel and bezel with a time reference,
then run there as root:

```sh
/system/bin/sh /data/local/tmp/fx3-e5bb/run-e5bb-8t.sh
```

The brightness profile captures the helper markers, DSI and backlight
readbacks, and screenshots. It uses one temporary boot and a fresh
60-second stock recovery window after dispatch. Pull only the new run
directory if evidence is needed.

- If the panel emits light at the write, the existing brightness route
  can produce optical output. Correlate it with the screenshot; a
  transparent capture still calls for the surface/composition diagnosis.
- If the write returns zero, reads back 400, and the panel stays dark,
  stage the next optical diagnostic as one `0x51 0x01 0x90` transfer in
  cold post-on. Preserve the `0x29`/ESD order and record the transfer
  result. If that transfer succeeds and the panel remains dark, compare
  the stock `0x53`/`0x55` and ACL setup. Check PMIC WLED only if the
  panel's backlight routing shows that it uses WLED.
- A write error or path timeout identifies the helper or driver entry
  that must be resolved before interpreting an optical null result.

Candidate boot, sysfs write, and optical response remain unverified on
hardware.
