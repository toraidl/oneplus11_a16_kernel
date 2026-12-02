# E5ay-A design (Luna)

Source: Codex GPT-6 Luna, E5ay brightness/capture diagnostic plan, 2026-12-03.
Read-only design; no image/boot yet.

## 1. One-shot brightness

Use a root-owned userspace helper, with the existing `fx3-drm-test`
brightness routine as the code reference.  Do not use a kernel module or
rely on `su`.

- The E5at helper waits for the backlight node and writes through the
  normal backlight class.  Its six-second wait began after its own DRM
  commit and expired before the node appeared; it was not gated on an
  Android HWC present.  Reuse its single-write/readback logic, but move
  its timing and ownership gate.
- Add a small root helper to the E5ay ramdisk.  It waits, with a bounded
  timeout, for a one-time trigger from the host runner.  The runner
  creates that trigger only after it captures evidence of a completed
  HWC present.  Include the current candidate boot ID in the trigger so
  a stale file cannot cause a write.  If the present cannot be
  established, record that and do not write.
- The helper checks the node metadata and SELinux state, writes `400\n`
  exactly once to `/sys/class/backlight/panel0-backlight/brightness`,
  and records the write result plus `brightness`, `actual_brightness`,
  and `bl_power`.  Do not write `4095` or rewrite `bl_power` unless its
  captured value is nonzero.
- The effective S6E3HC3 configuration uses DCS brightness with maximum
  `0xFFF` and default `0x190` (400).  The intended DBV request is
  `0x0190`; the standard two-byte DCS payload is MSB-first, so the
  expected command is `51 01 90`.  The Oplus brightness scaling/remap
  path can transform the value, so confirm the actual sent level in
  driver tracing if the exact on-wire DBV must be proven.  The sysfs
  route is preferable to manually issuing DCS.
- The class entry is a `root:root` symlink; the target is labelled
  `u:object_r:vendor_sysfs_graphics:s0`; the shell-domain access was
  denied.  E5ay should record `stat -L` and `ls -Z`; expect the
  brightness attribute to be root-writable; do not `chmod`, change
  policy, or globally toggle SELinux.  `actual_brightness=0` is a stub
  getter, not a measurement of panel output.

## 2. Capture and layer diagnostics

At the first confirmed present, then immediately before and after the
brightness write, capture a full `dumpsys SurfaceFlinger`,
`dumpsys SurfaceFlinger --list`, `dumpsys display`, and the relevant
`logcat -b all` window.  `--list` alone is insufficient.

For each BootAnimation layer retain: active buffer/slot, frame number,
buffer dimensions, format/dataspace; crop, transform, alpha, bounds,
visible/opaque regions, display-composition eligibility; acquire-fence
state; HWC composition assignment (CLIENT/DEVICE); release fence;
display client-target buffer and fence; display present fence.

Also capture:

- `/sys/kernel/debug/dri/0/state` and the available DRM debugfs listing.
- SDE/DSI event state and existing `wr_ptr`/TE/commit-done/underflow
  logs; record which debugfs counters actually exist.
- `/sys/kernel/debug/dma_buf/bufinfo`, the BootAnimation/SF/composer
  PIDs and their `/proc/<pid>/fd` + `/proc/<pid>/fdinfo/<fd>`; correlate
  dma-buf inode/exporter/size and attachments; capture KGSL per-process
  memory/import for the same PIDs.
- `dumpsys SurfaceFlinger --latency <layer>` as a supplement, not a
  replacement for the full layer/fence dump.

Preserve the initial full dump even if later snapshots show zygote or
system_server restarts.

## 3. E5ay image and one-boot run

Keep the E5ax kernel, DTB, command line, Qualcomm heap modules and all
vendor/odm content unchanged.  The image delta is ramdisk-only: add the
root one-shot probe and a non-secure, CPU-filled color control client.

Base the runner on `run-e5ax-bl-8t.sh`, retaining the identity gates,
temporary `fastboot boot`, one-run boundary and stock recovery:

1. Capture identity/image hash and start the full-panel video.
2. Poll for the first HWC present and collect the first synchronized
   layer/HWC/DRM snapshot.
3. Trigger the root one-shot only after the present gate; record its
   single write and immediate readback.
4. Queue a known non-secure RGBA8888 buffer through a small
   `SurfaceComposerClient` test client, fill it on the CPU with an
   unmistakable quadrant pattern, queue it briefly as a visible top
   layer, capture it, then remove it.  Verify the buffer pixels before
   queueing and retain the layer/fence dump while displayed.
5. Capture pre-write and post-write screencaps, preserve the original
   PNGs, record dimensions and per-channel statistics.  Continue
   observation long enough to capture the SoundTrigger/system_server
   behavior without treating it as the display verdict.
6. Preserve the single boot's video, logcat, dmesg, dumps and artifacts,
   then follow the bounded return-to-stock path.  No retry boot.

The E5ax first HWC modeset is around 15 s, so the first present is
likely near that; use the event/fence gate, not a fixed T+20 write.  If
no completed present can be established, leave brightness unwritten and
preserve that as the result.

Proof requires both software and optical evidence: an active
BootAnimation buffer with advancing frames and a signaled acquire fence;
a completed HWC present/release sequence; a nontransparent capture with
changing frames; and the external video showing those frames after the
400 write.  `brightness=400` proves only that the class value was
accepted; `actual_brightness=0` is expected.

## 4. Transparent capture versus a missing layer

`screencap` exercises SF's capture/readback.  A fully transparent RGBA
image could come from capture rendering/readback even if the panel is
displaying content.  A name in `--list` proves only that a layer exists,
not that it has a latched buffer or contributes pixels.

The CPU color control distinguishes:

- Control pixels appear in `screencap` and on the panel → capture path
  works; focus on BootAnimation's producer/latching.
- Control visible on the panel but capture all-zero → suspect SF
  capture/readback; compare display and layer capture.
- Control latched/visible in the dump but neither capture nor panel
  shows it → inspect HWC assignment, client target, present/release
  fences, DRM plane state.
- Control captures correctly but BootAnimation has no active buffer, a
  stale frame, an unsignaled acquire fence, or an empty visible region
  → upstream of scanout (BootAnimation EGL/BufferQueue or buffer
  import/synchronization).

## 5. If brightness succeeds but capture remains transparent

Do not raise brightness or repeat the write.  Keep the optical video
and the original transparent PNGs.  Use the control result:

- Control also transparent, panel visibly renders it: isolate SF
  capture/readback.
- Control captures, BootAnimation does not: inspect BootAnimation EGL
  buffer queue, swap/latch/frame progression, acquire-fence retirement,
  then dma-buf import and KGSL mapping/cache.
- Control neither captured nor visible: inspect HWC CLIENT/DEVICE,
  client target, present/release fences, DRM FB/plane, TE/WR_PTR.

## Risks

False present gate; root helper blocked by DAC or SELinux; the color
client changing composition/resource allocation; the independent
SoundTrigger/system_server restart obscuring later framework state.  The
color client must be short-lived; do not change framework files or
vendor/odm.
