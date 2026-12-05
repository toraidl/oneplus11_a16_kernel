# KGSL timestamp stall capture (touch-neon4 + root ftrace), 2026-12-05 15:38-15:43

Kernel 5.15.197-o-g5f6c469e916c-dirty, boot 15:38:07 CST. The live
/data/local/tmp/fx3log/capture.sh (sha 25407c04) enabled the KGSL/dma_fence
tracepoints as root (all 16 `enable ... rc=0`) and streamed trace_pipe to
ftrace-kgsl.txt. Perfetto could NOT enable these events (traced_probes
SELinux/denial: ftrace_setup_errors=6 for the same events in a minimal
config; only sched_switch recorded), hence the root ftrace path.

## The stall

Paired adreno_drawctxt_wait_start/wait_done (62 waits total; all but 4 <= 40 ms):

| RenderThread | ctx | ts | wait duration | status |
|---|---:|---:|---:|---:|
| RenderThread-15010 (com.android.mms pid 14889) | 12 | 12480 | 11.929 s (271.636 -> 283.564) | -512 (ERESTARTSYS) |
| RenderThread-6020 | 9 | 23772 | 9.254 s (230.983 -> 240.237) | -512 |
| RenderThread-6020 | 9 | 23772 | 1.848 s (240.292 -> 242.140) | -512 |
| RenderThread-15010 | 12 | 12480 | 1.032 s (283.618 -> 284.649) | -512 |

The waits do not time out; they end only when the process is signalled/killed
(-512). com.android.mms then ANRs at 15:42:56 ("Input dispatching timed out,
ConversationList is not responding, waited 5.0s") and is killed.

## The timestamps never retired

adreno_cmdbatch_retired for the same contexts around the stall (286.17 s):

  ctx=12 ts=1..7, ts=4160   (context timeline has restarted at 1)
  ctx=9  ts=8320..8331      (context timeline at ~8331)

The waited timestamps (ctx=12 ts=12480, ctx=9 ts=23772) are far ahead of the
retired context timestamps and never appear in any cmdbatch_retired,
submitted, queued, ready or done record in the capture.

- adreno_gpu_fault / adreno_cmdbatch_fault: no event (only the enable lines);
  all retired entries report recovery=none.
- kgsl_drawobj_timeline: no runtime records (only the enable line).
- SurfaceFlinger's dma_fence waits on kgsl-3d0_3-surfaceflinger complete in
  ~1 ms throughout (e.g. seqno 48102..48109 at 271.45-271.57, 48111/48113 at
  276.19); the SF/composer path is healthy. The stalled waits are the app
  RenderThreads' KGSL context timestamps.
- The logcat also shows an ANR/kill of com.android.mms at 15:42:56; the same
  input-dispatch timeout pattern as the earlier launcher ANRs.

## Interpretation (to be confirmed by the KGSL owner)

The evidence points to the waited context timestamp never being retired while
the context's retired timeline has restarted/advanced elsewhere (ctx=12
retire ts=1.. at 286 s after the wait on ts=12480). Candidates: a KGSL context
reset/recreate (timestamp wrap/reset accounting), a lost waiter notification
after retirement, or a submission that never reached the ring. No GPU fault
was recorded. The wait ends only via signal (-512), then the app ANR-kills.

Files: ftrace-kgsl.txt.gz (full 24 MB text capture), launcher-capture2.logcat
(userspace window incl. the MMS ANR), SHA256SUMS.
