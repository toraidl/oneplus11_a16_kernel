# E5BD Android composition diagnostic

## What the existing boots establish

The reported repeat of E5at displayed full-screen color bars through the
DRM/KMS helper. E5BB showed an optical black screen while the class
brightness read 400 and DSI was connected and enabled. The captures at
35 and 95 s remained transparent. The next diagnostic is the Android
buffer and composition path. The class readback alone gives no pixel or
panel luminance measurement. [E5at finding](../review-e5at-cold-post-on-20261202/FINDING.md)
· [E5BB snapshot](../review-e5bb-brightness-20261203/device-run/snap-35.txt)

An earlier E5ay full SurfaceFlinger dump observed the BootAnimation
layer [BBQ] BootAnimation#1#2 with buffer ID 4836133175298, frame 1210,
1080x2412 bounds and V0_SRGB dataspace. HWC assigned DEVICE to that
layer. The display used device composition and its client target queue
had an ACQUIRED buffer at frame 1. This establishes a latched,
visible layer in that observation. Successful presentation and
the content of the buffer still need evidence. The accompanying DRM
output ended after the first seven planes and cannot characterize the
complete atomic state. [SF text](../review-e5ay-fastrpc-bright-20261203/device-run/sf-full-60.txt#L181)
· [HWC and client target](../review-e5ay-fastrpc-bright-20261203/device-run/sf-full-60.txt#L902)
· [Partial DRM state](../review-e5ay-fastrpc-bright-20261203/device-run/snap-60.txt#L113)

## Composition and system boot dependencies

For composition, BootAnimation has to produce a gralloc buffer and
enqueue it for SF to latch. SF/HWC then need usable fences, a DRM
framebuffer import and a complete presentation. A CLIENT frame adds
the RenderEngine/client-target dependency. A DEVICE frame can
present directly. The E5ax qseecom heap-25 and qcom system heap
allocation evidence establishes allocator progress. Import and
retirement need separate same-buffer observations. [E5ax allocation
and stack evidence](../review-e5ax-qcom-heap-20261202/RUN-3-FINDING.md)

For system boot, the E5ax run-3 log records StartDisplayManager at
23:11:42.005 and physical display discovery at 23:11:42.279. The
SoundTriggerMiddleware start/retry loop begins at 23:12:12.647,
after the 30 and 60 s dark screenshots. A separate E5ax log records
getProperties_2_3 code -19 in Lifecycle.onStart on the system_server
main thread. The loop and watchdog can stop subsequent framework/UI
startup and cause service loss across restarts. They cannot explain
the already-dark early frames in the recorded run. Follow
system_server PID and service availability at each snapshot. [E5ax
run-3 chronology](../e4f-e5ax-bl-20261202T151042Z/run-e5ax-20261202T151042Z/logcat-full.txt#L1380)
· [SoundTrigger exception](../e4f-e5ax-diag2-20261202T150010Z/logcat-full.txt#L24185)

## Packed changes and collection

E5BD starts from the packed E5ax image. The Image, DTB, all 71 modules,
and their metadata match E5ax. The ramdisk installs the tested E5ay
wrapper with a composition diagnostics helper. The extra command
line adds log_buf_len=16M. The helper uses current PID 1 root
descriptors and writes only its boot-local diagnostic text in /dev
and short-lived trace controls in a dedicated tracefs instance.

- At kernel T+8/24/52/80 s, the helper records root DRI atomic state,
  framebuffer and client tables, CRTC and encoder status/fence state,
  DSI state, IRQs, DMA-BUF exporters and attachments, and KGSL
  global/per-process memory. It enumerates BootAnimation, SF and
  composer FDs and reads graphics fdinfo. When pidfd access succeeds
  it reads each verified sync_file using SYNC_IOC_FILE_INFO. It saves
  the status, driver/timeline and timestamps, and logs permission
  or stale-FD failures. It records system_server PID/start time and
  main thread wchan/stack where readable.
- Each kernel sample attempts a private 1.2-second SDE, DRM vblank
  and dma_fence trace window. The helper selects wr_ptr/rd_ptr,
  kickoff, commit-done and completion markers and requests trace's
  boot clock. It reports event/filter errors and removes the
  instance. This instrumentation adds a short timing load.
- The 8T captures at first candidate ADB, then near host T+36/66/96 s.
  It saves full SF text, --list, --display-id, the BootAnimation
  --latency dump when the vendor layer name is exposed, the optional
  SF proto snapshot and screencap. Full SF and proto preserve layer
  frame/buffer/format/dataspace, client target state, slots and fences
  where the running build exposes those fields.
- Each set includes dumpsys display, service list and lshal display
  filters, boot properties, focused graphics and framework logs,
  kernel snapshots and before/after boot IDs and uptime. Each command
  has its own status and time range. Missing optional fields or
  tracepoints remain explicit.

The SF options were selected from AOSP's dump interface and the local
vendor output. Treat the proto and per-layer latency outputs as optional
on the shipped build. [AOSP SurfaceFlinger dump implementation](https://android.googlesource.com/platform/frameworks/native/+/refs/heads/main/services/surfaceflinger/SurfaceFlinger.cpp)

## Interpreting the new capture

| Evidence in matched snapshots | Layer to investigate |
|---|---|
| BootAnimation has a producer queue but no active buffer/frame in the SF composition state | Buffer latch or layer selection |
| Same buffer/fence remains active across snapshots, with a matching wait and no retirement in a covered trace window | Acquire fence or producer/GPU completion |
| Active layer advances and HWC has it, but a matching present call or fence reports failure or stalls | HWC display present path |
| CLIENT composition without a usable client target, or matching full DRM state has no framebuffer/CRTC on the expected output | RenderEngine/client target or DRM atomic scanout |
| Explicit gralloc, PRIME, ADDFB or KGSL import error matching the buffer size/inode or failing transaction | Allocator/DMA-BUF import path |
| Continued BootAnimation composition with SoundTrigger retries on a fixed main thread or a subsequent PID restart before SystemUI | Framework startup dependency |

A point-in-time active fence alone is normal. A DEVICE frame can
legitimately show an unused client target. Missing probe output,
timeouts, truncated views and boot-ID changes do not prove a missing
latch/present/import. Compare a completed kernel sample with the
closest SF capture and correlate by inode, fence timeline and time
where the available logs permit it.

## Offline verification and one boot

Run python3 pack.py to rebuild. The boot-v2 payload and CPIO diff
were read back after packing. GATE1–6 passed with the E5ax 71-module
set and 4,921 matching import CRCs. See payload-readback.txt,
offline-gate.txt and SHA256SUMS.

Copy E5BD-android-composition.img, ALLOW_RUN and work/run-e5bd-8t.sh
to /data/local/tmp/fx3-e5bd/ on the 8T OTG host. Review the active
STOP record and verify stock #155 before running the following as root.

    /system/bin/sh /data/local/tmp/fx3-e5bd/run-e5bd-8t.sh

This profile uses one temporary boot with a 120-second capture cap
and 60 seconds from reboot dispatch for stock recovery. Keep the
new run directory, or just the display-* sample directories and
run.log if transferring evidence. A2 is a separate candidate.
This image and its diagnostic interface have only host verification.
