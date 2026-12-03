# E5BK run 1: GLINK/APR healthy, Q6 still silent, FastRPC 0x20c loop

Image `d30146f0f63b1cf67448f9beb711b7fcdf04e48b1bc61dddbe3df6d95b46d6aa`.
Single host-side temporary boot on direct USB `7f95dee9`; candidate boot
id `0ff50e21-0263-4262-b624-4b8089535aec`. The +130 s helper watchdog
returned stock #155 (`1f24c41f-87f6-435a-b870-72b7c37976ce`,
`boot_completed=1`) at host +181 s. No partition was written.

## GLINK and APR remain healthy

At device +25.59/+25.74 s the lpass SSR/register/start sequence is
identical to E5BI (`irq=470`, all rc 0), and the ADSP opened
`apr_audio_svc rcid=6`. At +42.65 s:

```
/sys/bus/rpmsg/devices/soc:adsp.apr_audio_svc.-1.-1 driver=qcom,apr
/sys/bus/aprbus/devices/aprsvc:apr-service:4:3 driver=qcom-q6core
/sys/bus/aprbus/devices/aprsvc:apr-service:4:4 driver=qcom-q6afe
/sys/bus/aprbus/devices/aprsvc:apr-service:4:7 driver=qcom-q6asm
/sys/bus/aprbus/devices/aprsvc:apr-service:4:8 driver=qcom-q6adm
remoteproc0 = running
/proc/asound/cards = --- no soundcards ---
```

## Q6 retries still time out

```
26.028  FX3E5BK q6core_retry attempt=0 t_ms=276  rc=-110 state=0
26.540  FX3E5BK LSM_retry    attempt=0 t_ms=788  rc=-110 api=0x0 branch=0x0
62.700  FX3E5BK q6core_retry attempt=1 t_ms=36948 rc=-110 state=0
63.212  FX3E5BK LSM_retry    attempt=1 t_ms=37460 rc=-110 api=0x0 branch=0x0
```

The +35 s retry rules out "the query was simply too early". The +55 and
+80 s retries were not captured because ADB/USB disappeared around
device +69 s (host snapshot 116 failed with `device not found`). The
phone stayed alive; the helper watchdog rebooted it at +130 s.

## FastRPC 0x20c loop starts with the lpass rpmsg probe

```
25.750935  adsprpc (101): kworker/0:1H: fastrpc_rpmsg_probe: opened rpmsg channel for lpass
25.750959  adsprpc: fastrpc_buf_alloc: invalid allocation size 0x20c   [PID 527]
25.751018  adsprpc: fastrpc_buf_alloc: invalid allocation size 0x20c
25.751284  adsprpc: fastrpc_buf_alloc: invalid allocation size 0x20c
...
69.470089  adsprpc: fastrpc_buf_alloc: invalid allocation size 0x20c
```

PID 527 emits three lines every ~28 ms for the rest of the capture.
`0x20c` is 524 bytes. The check in
`drivers/char/adsprpc.c:1523` is `size > 0 && size < me->max_size_limit`;
the failure means the relevant `me->max_size_limit` is zero or below
524. `max_size_limit` is set in `fastrpc_init()` from
`qcom,iommu-dma-addr-pool[1]` (default `0x78000000` only when the second
cell is 0). The audio-PD / adsprpc device path is the prime suspect.
The loop is the first concrete FastRPC failure and is temporally
coincident with the APR channel becoming available; if it blocks
`adsprpcd_audiopd`, the ADSP audio services never answer Q6.

The `ps` snapshot at +42 s was empty (the capture command produced no
rows), so the daemon name/PID mapping is not yet confirmed. The stock
4.19 baseline runs both `adsprpcd` and `adsprpcd_audiopd` and has
`/dev/snd/controlC0`.

## ADB/USB loss

The host captures succeeded at +40/+68/+95 s, then the phone's ADB
disappeared around device +69 s. The kernel was not wedged: the
userspace watchdog fired at +130 s and rebooted to stock. The FastRPC
loop is a plausible contributor (daemon busy-loop / USB starvation),
but not proven. The next runner should capture earlier (+30/+45/+60)
and include a full `ps -A` and `logcat` for the FastRPC daemons.

## Next

1. Instrument `fastrpc_buf_alloc` to print `me->max_size_limit`, the
   device/context name, caller and `me` init source; identify why 524
   bytes is rejected on the audio-PD path.
2. Fix the limit/default or the audio-PD device, then check whether
   `adsprpcd_audiopd` starts and the Q6 CORE/LSM replies. A working
   audio PD is the prerequisite for the OEM sound card/LSM port.
3. Keep the GLINK fix, Q6 retries and +130 s watchdog. Move some Q6
   retries earlier (+10/+20/+30/+45) so they are captured before the
   ADB loss; add full `ps`/logcat snapshots.
4. Do not treat the Q6 timeout as a timing issue: the +37 s attempt
   already failed.

## Preserved

`device-run/` with `snap-38/65/92` dmesg, markers, transport, identity
and `host-run.log`. The +116 snapshot failed because ADB was gone.
Image/package: `review-e5bk-q6-retry-20261203/`.
