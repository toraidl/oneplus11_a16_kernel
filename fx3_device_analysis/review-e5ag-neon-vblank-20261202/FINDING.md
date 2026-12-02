# E5ag result: A/B accepted, DSI still faults, SF aborts on GPU buffers

Run `e4f-e5ag-run-20261202T062216Z`, image
`b480129913d7d59645eb674da8daac1b6058aa1409166171b42c5b5d0fa5ea8e`.
Stock pre boot_id `381e1e04`, post `84bcf3a0`; 5.15 ADB up, Android
services ran, stock returned cleanly.  The runner was bound to the Find
X3 serial after the first preflight mistakenly selected the attached
8T; no writes occurred in that aborted attempt.

## A/B probe

| t (ms) | Marker |
| --- | --- |
| 3215 | `card_ready a=16 b=6`, `helper_fds a=4 b=5` |
| 3202 | watch pid=126 ppid=1 pgid=126 sid=126; worker pid=223 ppid=126 pgid=223 sid=223 |
| 3203 | `route conn=32 encoder=31 crtc=126 pipe=0 mode=1080x2412x120cmd`, `initial_crtc fb=0 mode_valid=1` |
| 3236 | `buffer frame=A fb=43 pitch=4352 size=10498048 pattern=vertical` |
| 3264 | `buffer frame=B fb=226 ... pattern=horizontal_reversed`; `setcrtc_begin frame=A fb=43` |
| 3283/3286 | **DSI FIFO underflow x2** |
| 3407 | `setcrtc_result frame=A rc=0`; `getcrtc frame=A fb=43 expected_fb=43 match=1` |
| 4007 | `vblank_result frame=A rc=-1 errno=4 alarm=1 advanced=0` |
| 5907 | `flip_begin frame=B fb=226`; `flip_result frame=B rc=0` |
| 5924 | pclk0 RCG WARN (`disp_cc_mdss_pclk0_clk_src` update timeout) |
| 6249 | `flip_event frame=B cookie=0x4535414700000002 crtc=126 seq=1`; `getcrtc frame=B fb=226 match=1` |
| 6850 | `vblank_result frame=B rc=-1 alarm=1 advanced=0` |
| 8730 | `esd check failed report PANEL_DEAD conn_id:32 enc_id:31` |
| 9507 | `kms_result a_state=1 b_state=1 b_event=1` |
| 10284 | `cleanup_done ret=0`; `worker_idle ret=0 until_ms=50000` |

The KMS route works: both SETCRTC and the same-mode page flip return 0,
the flip event is delivered (cookie, crtc 126, seq 1), and both GETCRTC
reads match the expected FBs.  The DSI transport still underflows
during A, the pclk RCG still fails around B, and the ESD worker still
declares the panel dead at 8.7 s.  No vblank (A or B) within the 2 s
samples.

The helper survived to 47.2 s (`watch_heartbeat worker=223`,
`worker_status state="S (sleeping)" wchan=hrtimer_nanosleep`).  The
earlier "~40 s kill" was an observation artifact (the fd-exec comm was
"3", not "fx3-drm"); it is not reproduced here.  No `worker_exit`/
`worker_reaped` marker was captured before the dmesg window rolled.

## Android/HWC side (same boot, late probes)

- At ~60 s, `service check` still reports
  `composer3.IComposer/default`, `allocator.IAllocator/default` and
  `perf2.IPerf/default` as **not found**.  `service list` does show
  `SurfaceFlinger`/`SurfaceFlingerAIDL`, `vendor.oplus...IPerformance`
  and `vendor.perfservice`.
- `dumpsys SurfaceFlinger` nevertheless reports a pacesetter display
  1080x2412@120 (HWC display 0, port 129, pnpId QCM).
- `sys.boot_completed` is still empty at 93 s.
- logcat shows SurfaceFlinger crash-looping:
  `Fatal signal 6 (SIGABRT)` in `RenderEngine`, abort message
  `output buffer not gpu writeable` (first at 13.7 s, repeated).
  Camera provider service children also SIGABRT in HIDL passthrough
  loading; `init second_stage` children abort in `RunService`.

This directly links the missing `allocator.IAllocator` (and the absent
GPU/KGSL buffers) to the SF RenderEngine abort.  A VINTF declaration
alone will not fix it if the allocator/GPU path cannot produce
GPU-writable buffers.

## Open question

Did the panel physically show the vertical-bar A frame (~3.4 s) and the
horizontal reversed-bar B frame (~6.2 s)?  The markers prove KMS
acceptance and the flip event, not photons.  Without an external
observation the first-frame DSI fault and the visible result remain
separate.

## Disposition

- Do not change the kernel/module/DTB from this run alone.
- If A and B were visible: the transport works despite the underflow;
  focus on TE/RDPTR/vblank and the ESD pclk revote.
- If neither was visible: focus on the first-frame DSI FIFO underflow /
  pixel-clock / DSC/trigger handoff.
- The Android UI path is blocked by allocator/GPU buffer writability,
  not only by the composer3 VINTF entry.
