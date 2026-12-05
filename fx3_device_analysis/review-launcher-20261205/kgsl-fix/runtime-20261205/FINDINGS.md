# KGSL GPU_COMMAND aggregate-list fix — PEDM00 5.15 runtime verification (2026-12-05)

Candidate: `boot-stage13-touch-neon4-ksu-v3.2.2-kgsl-abi-fix.img`
SHA-256 `31bff422c55f3921ff2448d2560fef0159e3ad678aadc776780f53584d0318e2`,
98,844,672 B. Temporary `fastboot boot` at 16:58:56Z (never flashed).
Kernel `5.15.197-o-g5f6c469e916c-dirty`, boot_id
`460e01db-5342-46e8-8043-8c91db25153c`. `msm_kgsl.ko` build ID
`daebbdfb3d0d243359d771a0a77c8c40b5171811` (matches the Devin rebuild,
SHA-256 `a688a055…`). KSU root: `uid=0(root) context=u:r:ksu:s0`.

## Result

The one-factor runtime discriminator **passes**.

- **2794 / 2794** `GPU_COMMAND` ioctls (`cmd=0xc040094a`) returned **0**.
- **363 / 363** aggregate submissions (`numcmds > 1`, `cmdsize ==
  numcmds*32`) were accepted, queued and submitted on their own context;
  **362 / 363** retired inside the trace window (the last one was submitted
  3 ms before tracing stopped).
- Median queue delay 22 µs (max 480 µs); median retire delay 8.7 ms
  (max 35.9 ms).
- **9** drawctxt waits, all `status=0`, **max 11.9 ms** (baseline: 11.929 s
  and 9.254 s waits on the same launcher/MMS workload).
- 0 `adreno_gpu_fault`, 0 `adreno_cmdbatch_fault`, no KGSL error in dmesg,
  no ANR, no fallback to stock (uptime 805 s at the final check).
- Touch driver bound (`3-004b → synaptics-s3908`), audio card
  `kona-mtp-snd-card`, watchdog cancel file present, KSU root working.

## Method

Trace (phone-side, root):

- KGSL tracepoints: drawctxt wait start/done, cmdbatch queued/submitted/
  retired/fault, gpu_fault, drawobj_timeline, context create/detach/destroy,
  drawctxt invalidate, waittimestamp entry/exit, register/fire event.
- dma_fence emit/signaled/wait start/end.
- libgsl uprobe at file offset `0x1eb254` (the `bl #0x2053a0` GPU ioctl call
  site) reading the 64-byte request: `cmdsize/numcmds`, `objsize/numobjs`,
  `syncsize/numsyncs`, `context_id`, `timestamp`.
- kprobe + kretprobe on `kgsl_ioctl_gpu_command` for the kernel-side
  `cmd`/`arg` and the return value.
- `trace_clock=global`, 4096 KB per CPU, window 668.35–689.74 s
  (~21 s), 40,482 lines, **0 overrun / 0 dropped** in every CPU's stats.

UI was driven by the coordinator with `input`/`am` over the 8T adb bridge,
not by hand: wake, dismiss keyguard, two launcher swipe-up + HOME sequences,
then `com.android.mms/.ui.ConversationList` (cold 2225 ms in run 1, hot
410 ms in run 2), swipe up/down and BACK. `analyze_kgsl_runtime.py` pairs
`gsl_ep0 → kgsl_gc` by TID/adjacency and `kgsl_gc → kgsl_gcr` by TID FIFO,
then joins queue/retire by `(ctx, timestamp)`.

The `0x1eb254` uprobe is a call site, so it also fires for non-GPU_COMMAND
ioctls (2530 of 5324 hits); only the record immediately preceding a
`kgsl_gc` is attributed to GPU_COMMAND. A uretprobe at `0x1eb258` is not a
function entry and never fires, so the return value comes from the kernel
kretprobe instead.

## Aggregate submissions

| Shape (`cmdsize/numcmds`) | Count | Return 0 | Queued | Retired |
|---|---:|---:|---:|---:|
| 64 / 2 | 281 | 281 | 281 | 280 |
| 96 / 3 | 82 | 82 | 82 | 82 |
| **Total** | **363** | **363** | **363** | **362** |

By app: `com.heytap.quicksearchbox` 290, `com.android.launcher` 67,
`com.android.mms` 2, `com.baidu.input_oppo` 4.

All 2794 GPU_COMMAND shapes (aggregate and native) are in
`runtime-summary.json`; the full 363-row table with per-submission context,
timestamp, delay and return is in `aggregate-submissions.txt`.

### Key excerpts (verbatim trace lines)

Quicksearchbox 3-element aggregate (ctx 19, ts 8819):

```
RenderThread-29828 [006] 668.516864: gsl_ep0: ... cmdsize=96 numcmds=3 ... ctx=19 ts=8819
RenderThread-29828 [006] 668.516884: adreno_cmdbatch_queued: ctx=19 ... ts=8819 queued=1
kgsl_dispatcher-246 [006] 668.530415: adreno_cmdbatch_retired: ctx=19 ... ts=8819 ...
```

MMS 2-element aggregate on the **exact user timestamp of the original
11.929 s stall** (`ts=12480`, now context 13):

```
RenderThread-29294 [004] 679.867764: gsl_ep0: ... cmdsize=64 numcmds=2 ... ctx=13 ts=12480
RenderThread-29294 [004] 679.867799: adreno_cmdbatch_queued: ctx=13 ... ts=12480
kgsl_dispatcher-246 [006] 679.870523: adreno_cmdbatch_retired: ctx=13 ... ts=12480
```

Kernel-side return for the same submission:

```
kgsl_gc:  (kgsl_ioctl_gpu_command+0x0/0x3b4 [msm_kgsl]) cmd=0xc040094a arg=0xffffffc0...
kgsl_gcr: (kgsl_ioctl_helper+0x118/0x204 [msm_kgsl] <- kgsl_ioctl_gpu_command) ret=0x0
```

Baseline (earlier capture, same workload): 99 errno-14 GPU_COMMAND records
and `RenderThread` waits of 11.929 s / 9.254 s whose timestamps never
appeared in any queue/retire record. This run: 0 non-zero returns and every
aggregate timestamp queued.

## Caveats

- The runtime workload only exercised **command-list** aggregates; every
  aggregate had `numobjs=0` and `numsyncs≤1`. Multi-object and multi-syncpoint
  aggregate lists are covered by the 21/21 host vectors, not by this device
  run. A future workload that submits several memory objects or fence
  syncpoints should be captured before closing those paths.
- `ctx 19 ts 9108` (2-element) was queued and submitted 3 ms before
  `tracing_on` was cleared; its retire landed after the window. This is a
  cutoff artifact, not a failure.
- The trace window is ~21 s and the input is synthetic (`input`). Physical
  touch was verified earlier and the driver is bound; a longer interactive
  session is still useful as soak evidence.
- Run 2's MMS launch was HOT (410 ms), so it reused a running process; run 1
  covered the COLD path (2225 ms).

## Raw artifacts

- `trace-repro1.txt` — first UI run (tracepoints + libgsl uprobe only).
- `trace-repro2.txt` — second UI run (adds kgsl entry/return kprobes).
- `repro1-run.log`, `repro2-run.log`, `repro2-final.log` — setup, focus,
  launch times, trace counters, PID map and cleanup.
- `runtime-summary.json` — machine-readable counts.
- `aggregate-submissions.txt` — 363-row aggregate table.
- `repro1-phone.sh`, `repro2-phone.sh`, `final-check-phone.sh` — exact
  phone-side scripts (run as root through the 8T adb bridge).

## Verdict

The reviewed candidate fixes the stock `libgsl` aggregate-size incompatibility
in live use: the parser accepts the stock forms, the ioctl returns 0, and the
requested timestamp is queued and retired on the same context with bounded
waits. UI/touch/audio/KSU are intact. Candidate `31bff422` is accepted for
continued bring-up; no rollback is needed.
