# Find X3 boot-44 refresh-rate switch candidate

The corrected trigger is repeated refresh-rate changes at a fixed resolution.
The boot-41 capture shows a clean first 120 → 60 Hz transition at 1080×2412,
then seven DSI command timeouts on each of rounds 2 and 3. Round 2 also
logged a FIFO underflow and `PANEL_DEAD`. The native panel enable sequence
was observed separately after recovery in the boot-40 capture, where the
panel reached 1080×2412 at 60 Hz.
[Boot-41 capture](../logs/boot41-dmsfix-verify.txt#L21) ·
[Boot-40 capture](../logs/boot40-te1-verify.txt#L79)

Boot-44 uses the boot-41 image and disables seamless DMS for the
S6E3HC3 60 ↔ 120 Hz pair when the active dimensions are equal. It clears
the seamless flags in DSI bridge mode fixup before they are propagated to
the DRM connector. This selects the standard disable/enable sequence and
the target mode's panel-on commands instead of reprogramming a lit panel
in place. Both modes remain available. A brief blank is expected during
this full modeset. The fixup log reports mode selection and the kernel's
panel disable and enable logs establish that the commit executed it.

## Offline verification

From this directory:

```sh
bash ../boot43-res-switch/build-module.sh . 0013-s6e3hc3-60-120-full-modeset.patch
python3 ../boot43-res-switch/pack-boot43.py --candidate-dir . \
  --image boot-integrated-44-refresh-switch.img --marker 'FX3 S6E3HC3 full modeset'
sha256sum -c SHA256SUMS
```

The patch passes kernel checkpatch. The image replaces just the boot-41
`msm_drm.ko` ramdisk record after checking exact vermagic, imports, exports
and their CRCs and after resolving all module symbols and version CRCs.
Kernel, DTB, bootconfig and other ramdisk records are byte-identical to
boot-41. Image digest and exact readback length are in
[validation.json](validation.json).

## Device acceptance

Boot-44 was flashed and passed visual acceptance on 2026-12-08: sixteen
60 ↔ 120 Hz round trips at FHD+ were clean (no DSI errors, no garble,
407–487 ms blank per full modeset). See
[DEVICE_RUN_20261208.md](DEVICE_RUN_20261208.md). Preserve a hash-verified
backup of the currently installed Find X3 boot image and use the established physical-boot
backup/readback procedure. Verify the candidate over the number of
4096-byte pages in `validation.json` before rebooting. Rollback is the
verified image installed immediately before this run.

Keep the phone at one resolution, preferably FHD+ to match boot-41, and
alternate the actual 120 and 60 Hz modes while interacting with the screen.
Run up to five round trips and verify the active size and rate in
SurfaceFlinger. Stop on the first garble, stuck black screen or new
`fifo_first`, `Command transfer failed` or `PANEL_DEAD` event. Keep the
first failed transition's logs. For successful switches capture the driver
selection line, panel disable/enable and the optical result together.
