# KGSL extended capture v2 (root tracefs, touch-neon4), 2026-12-05 16:00-16:03

The v2 capture.sh (sha f663e9dc) enabled 26 events as root:
adreno_drawctxt_wait_start/done, cmdbatch queued/submitted/ready/retired/done/
fault, adreno_gpu_fault, kgsl_drawobj_timeline, kgsl_context_create/detach/
destroy, adreno_drawctxt_invalidate, kgsl_waittimestamp_entry/exit,
kgsl_register_event/fire_event, signal_generate/deliver, dma_fence emit/init/
enable_signal/signaled/wait_start/wait_end. The kprobes on kgsl_ioctl_gpu_command
and kgsl_ioctl_helper could not be installed (static symbols absent from
kallsyms). per-CPU loss counters: no overruns/dropped events in the sampled
window.

## Short reproduction: NO stall

The user woke the screen, swiped up once, opened one app and returned home
within ~60 s. Result:
- 19 paired adreno_drawctxt_wait_start/done waits, maximum 13.0 ms, all
  status=0; no wait >100 ms.
- kgsl_context_create x22, kgsl_context_destroy x9; contexts are created,
  destroyed and reused (e.g. ctx=6/7 recreated by PowerManagerService after
  BootAnimation; ctx=22 created/destroyed/reused within 175 s).
- kgsl_waittimestamp_entry shows the normal next-timestamp waits
  (curr_ts=20895 ts=20897, curr_ts=4160 ts=8320, curr_ts=24960 ts=29120),
  all completing in <=13 ms.
- No GPU_COMMAND/EFAULT/libgsl/kgsl error in launcher-capture3.logcat.
- No adreno_gpu_fault or cmdbatch_fault records.

Conclusion: the 9-12 s stalls are load/time dependent; they did not reproduce
in this short, light run. The previous 24 MB capture
(capture-20261205-ftrace/) remains the reference stall evidence (ctx=12
ts=12480 11.9 s, ctx=9 ts=23772 9.25 s, both -512 after kill, no submission).
The v2 extended events are in place for a longer/heavier reproduction.
