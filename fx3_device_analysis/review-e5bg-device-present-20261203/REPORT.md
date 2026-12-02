# E5BG DEVICE presentation and one-shot brightness diagnostic

E5BD observed a visible 1080×2412 BootAnimation DEVICE layer at frame
1406 with buffer 5214090297346. The unfired-fence counter sits in
VsyncReactor, with the relevant fence identity and scanout still
unresolved. E5BB separately verified the backlight sysfs write and the
operator saw a black panel. E5at showed optical color bars via direct
KMS. Use synchronized optical footage and same-boot presentation data
to evaluate this candidate. The transparent screenshot is a capture
result and does not establish panel appearance.
[E5BD finding](../review-e5bd-android-composition-20261203/RUN-1-FINDING.md)
· [E5BB snapshot](../review-e5bb-brightness-20261203/device-run/snap-35.txt)

## Packed changes and expected evidence

The sole CPIO change from E5BD is `fx3-drm-test`. The helper takes the
same device-uptime +8/+24/+52/+80 s snapshots. At the first eligible
sample at or after +24 s, it verifies enabled DSI and a valid maximum,
opens the backlight through PID 1's root, and writes 400 once through
the existing backlight driver. The pre-write/return record in
`/dev/fx3-e5bg-backlight.txt` includes boot ID, timestamp, errno,
brightness, actual brightness, power and maximum before and after.
Further snapshots record readbacks. The dedicated file can be pulled
before the larger snapshot finishes.

The helper retains the DRM atomic state, FB/CRTC/plane, DSI/IRQ, DRM
vblank, DMA-BUF and sync_file observations. The trace window also
selects TE IRQ markers alongside SDE wr_ptr/rd_ptr, kickoff and
commit-done markers. The 8T collects backlight data, raw kernel
samples, SF state and BootAnimation information, status sidecars and
boot IDs at first live ADB and near host +36/+66/+96 s. Inspect file
status before interpreting a missing trace line. The DTB, Image, both
boot-v2 command fields and E5BD module set compare byte-for-byte.
The helper contains no ADSP start, PAS module change or raw DCS write.

- If BootAnimation becomes optically visible after a successful write,
  compare its onset with the write timestamp and the pre/post SDE/TE
  samples. The experiment measures a one-time brightness write.
- If it stays optically black with `bl_write rc=0` and 400 read back,
  correlate the DEVICE frames with HWC presentation, named sync_file
  timelines and signal timestamps, the active CRTC/FB and SDE/DSI
  completion. A DEVICE frame can leave the client target unused.
  With successful presentation and scanout of the expected content,
  investigate 0x53/0x55/ACL and panel-side brightness state.
- Separately, repeated SoundTrigger ENODEV during system_server
  startup can block framework/UI progression while BootAnimation
  continues. Use PID and framework service evidence to evaluate that
  dependency.

## Offline verification and one boot

Rebuild with `python3 pack.py`. Boot-v2 and exact CPIO readback passed,
as did GATE1–6 with 71 modules and 4,921 matching CRCs. Run
`sha256sum -c SHA256SUMS` from this directory. See
[payload-readback.txt](payload-readback.txt),
[offline-gate.txt](offline-gate.txt) and [SHA256SUMS](SHA256SUMS).

After stock #155 has returned from E5BF, place
`E5BG-device-present.img`, `ALLOW_RUN` and `work/run-e5bg-8t.sh` in
`/data/local/tmp/fx3-e5bg/` on the rooted 8T OTG host. Review the
existing STOP disposition. Start video of the Find X3 before running
once as root on the 8T.

    /system/bin/sh /data/local/tmp/fx3-e5bg/run-e5bg-8t.sh

The runner uses a +120 s capture cap and a separate 60 s stock
recovery window after reboot dispatch. Save `display-*` in full,
including `kernel-*.txt`, `backlight.txt`, status files and run.log,
with footage spanning the brightness write. This candidate was
verified offline.
