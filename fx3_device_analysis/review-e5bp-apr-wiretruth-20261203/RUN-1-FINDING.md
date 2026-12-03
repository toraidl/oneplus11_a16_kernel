# E5BP run 1: no APR RX at all; audio PD/daemon still absent

Image `79144d37456659ab85c3ab5f742c40224eb70002b7f7256b6829970f4e19fca7`.
Candidate boot id `3a622efa-db17-44d5-acdf-ba3c17e223d2`; captures at
device uptime 31/41/52/62 s; stock #155 returned (`7a88fc78...`) after
the normal reboot. No partition was written.

## Token-0 request is sent, but nothing comes back

```
25.770  FX3E5BP q6core_probe token_zero=1 src_port=0 dest_port=0
25.770  FX3E5BP apr_tx op=0x1290c token=0 src=5:3:0 dest=4:3:0 size=20 send_rc=0
26.023  FX3E5BK q6core_retry attempt=0 t_ms=256 rc=-110 state=0
```

The TX path accepts the packet, and token 0 matches the stock OEM
contract. But there is **no `FX3E5BP apr_rx` and no
`FX3E5BP q6core_rx` anywhere** in the captures. The q6core attempts
0-3 all return `-110`. Therefore the current failure is not token
filtering: the ADSP is not replying to APR at all (or no RX packet
reaches `apr_callback`).

## FastRPC context banks now populate

```
2.993  FX3E5BP cb_probe cb10 label=adsprpc-smd cid=0 cb=3 session=0 rc=0
2.993  FX3E5BP cb_probe cb11 label=adsprpc-smd cid=0 cb=4 session=1 rc=0
2.993  FX3E5BP cb_probe cb12 label=adsprpc-smd cid=0 cb=5 session=2 rc=0
2.993  FX3E5BP cb_populate rc=0
2.993  FX3E5BP parent_probe rc=0 max_size_limit=0x78000000 adsp_sessions=3
```

The nonfatal service-locator change worked; the earlier
`adsp_sessions=0` is fixed. The aborts are gone.

## Only the sensors daemon opens FastRPC, and its INIT fails

```
7.383  dev_open comm=sscrpcd pid=537 minor=1
7.383  session_alloc comm=sscrpcd cid=0 session=0 cb=3 pd_type=0 sharedcb=1
7.383  init_enter comm=sscrpcd flags=0x3 filelen=0 memlen=0 pd=0
25.768 attach_done comm=sscrpcd pd=2 invoke_rc=-1 rc=-1
25.768 init_done comm=sscrpcd pd=2 rc=-1
```

`ps` shows only `sscrpcd` (PID 537, state D). Its logcat says:

```
remote_handle_open: Successfully opened handle ... createstaticpd:sensorspd
Error 0x200: apps_dev_init failed for domain 0, errno Operation not permitted
Error 0x200: open_dev (-1) failed for domain 0 (errno Operation not permitted)
remote_handle_open failed for adsp_default_listener
```

It loops in `fastrpc_init_process`/`fastrpc_wait_for_completion`. There
is **no `adsprpcd` and no `audiopd` process** in the captured window,
and `/proc/asound/cards` stays `--- no soundcards ---`. The audio
daemon is not attaching to the newly populated ADSP context banks.

## Interpretation

- The token-0 experiment is inconclusive for token policy because there
  is no RX to filter. The APR TX side is proven.
- The FastRPC context-bank population is fixed, but the static PD INIT
  still fails with EPERM for the sensors PD; the audio PD/daemon is not
  up at all.
- The Q6 timeout is most likely downstream of the missing audio PD /
  audio daemon, not an APR header/token problem. The ADSP may also be
  gating the audio APR services until the audio PD is registered.
- The `sscrpcd` EPERM may be a timing/secure-PD issue (its INIT starts
  while the manually started ADSP is only ~0.1 s old and the PD is not
  ready), a TEE/secure-PD rejection, or a missing firmware PD service.
  The audio daemon may have exited or never started because the vendor
  audio stack/sound card is absent.

## Next

1. Capture `init.svc.vendor.adsprpcd` / `init.svc.vendor.adsprpcd_audiopd`,
   the vendor `.rc`, and the daemon exit reason; determine why
   `adsprpcd audiopd` is absent.
2. Check the ADSP audio PD state (`msm/adsp/audio_pd`, `avs/audio`) and
   the FastRPC EPERM timing; retry the static PD INIT after the ADSP has
   settled, or start the ADSP earlier/at the stock time.
3. Only after the audio PD/daemon is up does the APR RX/q6core question
   become meaningful.
4. Keep the token-0/APR RX instrumentation; no need to port the full
   OEM machine yet.

## Preserved

`device-run/` with snap-30/40/50/60 identity, dmesg, markers, ps,
logcat and transport; `host-run.log`; stock return boot id
`7a88fc78-befe-489e-bc8a-48bd43dab096`.
