# E5BN run 1: FastRPC 0x20c fixed, Q6 still silent

Image `c9310cc759d13a26b3cbc3a2713b81e3e3943599746f5b0530150de3ca772a7e`.
Candidate boot id `20ef1937-3848-498c-84e6-32aa5320dae6`. The host
runner aborted early on a local `set -u` bug, so the evidence below is
from manual host captures at device uptime 42.6/51.6/66.8 s. The +130 s
helper watchdog returned stock #155 (`f7f4bb53-aa04-4456-be7a-6f5908037369`,
`boot_completed=1`).

## FastRPC limit fix works

```
2.918929  FX3E5BN fastrpc_init max_size_limit=0x78000000 source=default
2.920084  parent_probe rc=-517 max_size_limit=0x78000000 adsp_sessions=0
2.937530  parent_probe rc=-17  max_size_limit=0x78000000 adsp_sessions=0
25.705920 FX3E5BN buf_limit_pass size=0x20c limit=0x78000000 cid=0
          dev=soc:qcom,msm-adsprpc-mem cb=0 enabled=0 sessions=0 pd=2
          type=0 comm=sscrpcd pid=524 caller=fastrpc_internal_invoke
25.706617 FX3E5BN buf_alloc_ok size=0x20c dev=soc:qcom,msm-adsprpc-mem comm=sscrpcd
```

The 524-byte allocation is now admitted. The repeated E5BK
`invalid allocation size 0x20c` loop is gone. The allocating process is
`sscrpcd`, not the audio daemon; the audio-PD identity remains open.

## Q6 still times out

```
25.964  q6core_retry attempt=0 t_ms=260   rc=-110 state=0
26.476  LSM_retry    attempt=0 t_ms=772   rc=-110
36.076  q6core_retry attempt=1 t_ms=10372 rc=-110 state=0
36.588  LSM_retry    attempt=1 t_ms=10884 rc=-110
46.060  q6core_retry attempt=2 t_ms=20356 rc=-110 state=0
46.572  LSM_retry    attempt=2 t_ms=20868 rc=-110
56.044  q6core_retry attempt=3 t_ms=30340 rc=-110 state=0
56.556  LSM_retry    attempt=3 t_ms=30852 rc=-110
```

The +45 s attempt would be around device +71 s; ADB disappeared around
+69 s, so it was not captured. `/proc/asound/cards` remained
`--- no soundcards ---`; `remoteproc0` stayed running; the APR/RPMSG
bindings from E5BI/E5BK are unchanged.

## Interpretation

The zero global FastRPC limit was a real bug and is fixed, but it is not
sufficient for Q6. The 0x20c request belongs to `sscrpcd` (sensors PD),
so the audio-PD daemon path is still unproven. Q6 CORE/LSM time out at
+0.3/+10/+20/+30 s with APR bound. The next audio step is to identify
the audio PD daemon/device and capture its FastRPC/PD logs, or trace the
APR TX/RX intent/token path if the audio PD is already up.

## Preserved

`device-run-manual/snap-35/50/65/` with identity, dmesg markers,
`ps -A`, transport/state and the manual capture logs. The host runner
bug (`local label=$1 d=...` under `set -u`) is local to the script and
does not affect the image.
