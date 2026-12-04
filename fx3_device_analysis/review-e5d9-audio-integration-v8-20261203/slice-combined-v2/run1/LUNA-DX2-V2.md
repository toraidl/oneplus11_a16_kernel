# Reserve Forensics Phase 2 (Luna MAX, codex) — v2 hang terminal event

## Forensic validity

- `oplusreserve5.raw` matches SHA-256 `4adc75ee…`; `.gz` round-trips to the same hash.
- Two log formats in the image: the **standard eight-slot area** validates as bootcounts **1814–1821, all `4.19.325-perf+`** (stale; whole-image `strings` counts from these slots CANNOT be attributed to the hung 5.15 boot — this corrects the phase-1 triage counts for Oops/BUG/die).
- The **custom logger at `[0x03e00000, 0x04000000)`** validates for the 5.15 boot: header + 154 current blocks pass CRC/commit; **4,051 committed records, no sequence gaps**; header watermark 4,059 → **eight produced-but-uncommitted records unrecoverable**. Marker page at `0x03fff000`.
- Custom stream identifies boot `1e30c811…`, kernel `5.15.197-o-g5f6c469e916c-dirty`. `oplusreserve2.raw` (128 MiB) has none of the boot-ID/E5D9V2/FX3SEL/5.15 markers, does not validate as standard reserve5 geometry → **excluded**.

## Decisive records (printk seq, kernel time us) — ADSP start fully succeeds

```text
6,8935,7533317,-,caller=T543;remoteproc remoteproc0: powering up 17300000.qcom,lpass
6,8936,7533486,-,caller=T543;remoteproc remoteproc0: Booting fw image adsp.mdt, size 8220
6,8957,7534039,-,caller=T543;qcom_q6v5_pas 17300000.qcom,lpass: FX3E5BF request_firmware_enter rc=0
6,8958,7534048,-,caller=T543;qcom_q6v5_pas 17300000.qcom,lpass: FX3E5BF request_firmware_rc rc=0
6,8960,7575485,-,caller=T543;qcom_q6v5_pas 17300000.qcom,lpass: FX3E5BF mdt_load_rc rc=0
6,8965,7670646,-,caller=T543;qcom_q6v5_pas 17300000.qcom,lpass: FX3E5BF ready_wait_rc rc=0
6,8968,7670683,-,caller=T543;qcom_q6v5_pas 17300000.qcom,lpass: FX3E5BF start_exit rc=0
6,8970,7670712,-,caller=T543;FX3E5BI SSR label=lpass code=1
6,8974,7671494,-,caller=T543;FX3E5D9 glink_hold gate=start lpass gen=0 FX3E5D9 arm=hold timeout_ms=30000 delay_ms=0
6,8979,7671601,-,caller=T543;FX3E5BI SMEM start label=lpass rc=0
6,8981,7671617,-,caller=T543;remoteproc remoteproc0: remote processor 17300000.qcom,lpass is now up
12,8984,7671757,-,caller=T543;FX3SEL E5D9V2 t_ms=7654 rproc_start rc=0 state=running
6,8987,7671953,-,caller=T223;FX3E5BI rx_open edge=lpass channel=IPCRTR rcid=3
6,8991,7672442,-,caller=T223;qcom_smd_qrtr soc:adsp.IPCRTR.-1.-1: FX3E5BV qrtr_smd_bound channel=IPCRTR net_id=2
6,8992,7672457,-,caller=T223;FX3E5BV glink_announce_enter lcid=1 rcid=3 ack=1 intentless=0
6,9000,7672540,-,caller=C0;FX3E5BV glink_rx_data lcid=1 rcid=3 liid=1 len=52 left=0 cmd=9
6,9011,7672794,-,caller=T237;qrtr: ctrl_cmd_new_server(): FX3E5C7 qrtr_ns new_server service=66 instance=18945 node=5 port=3 from_node=5
6,9017,7672854,-,caller=T102;FX3E5C9 ssctl_new_server self=adsp svc=43 ver=2 inst=20 node=5 port=2 expect_inst=20
6,9019,7672871,-,caller=T102;FX3E5C9 ssctl_match self=adsp decision=accept ver=2 node=5 port=2
6,9025,7672985,-,caller=T223;FX3E5BV glink_announce_done lcid=1 rcid=3
```

Last committed kernel event: **successful GLINK announce completion at T+7.672985s** (printk 9025, record 4051, block 153/write 154). Final persisted event ≠ proof hang is inside that function (8 uncommitted records unknown). Silent log cutoff after transport + service discovery; **no panic, subsystem-down, lockup, BUG:, or Oops in the 5.15 logger**. The single 5.15 `Call trace` (T+3.275538s) is an early benign duplicate-sysfs-name warning (`/devices/virtual/dma_heap/system`); boot continues 4+ s after.

Phase-1 helper-sync-write hypothesis: RULED OUT (firmware request + MDT load + ready_wait + start_exit all rc=0; helper `rproc_start rc=0`). Marker page `0x03fff000` holds the same start marker.

## Revised suspect ranking

1. **Audio subtree population + child probes.** Populator logged waiting-for-ADSP-UP at T+3.840642s; after readiness its worker calls `of_platform_populate()` synchronously; **no later `populate rc` record**. Strongest next boundary. (`work/source/dsp/q6-apr-compat.c:381`.)
2. **E5D9 GLINK/PDR hold path.** Run records `arm=hold`, 30 s timeout — real behavioral condition. Committed stream has **no `apr_hold`, `apr_allow`, or `audio_pd_up`** — whether the hold path affected APR traffic unresolved. (E5D9 GLINK patch `review-e5d9-audio-integration-v4-20261203/src/qcom_glink_native-e5d9.patch:390`.)
3. **Q6 core AVS probe.** Runs as part of population; `q6core_is_avs_up()` polls before `q6core_probe` logs. **No `q6core_probe avs_up` completion record.** (`work/source/dsp/q6core.c:1982`, `:2053`.)
4. **APR service probes incl. added IDs.** IPCRTR/QRTR active, but **no `q6_apr_probe svc_id=…` completion**. (`q6-apr-compat.c:180`, `:217`.)
5. **SoundWire child probing.** Downstream of population; could stall on hardware probing, but **no SoundWire probe records** in the committed stream. (Master probe `soc/swr-mstr-ctrl.c:2615`.)

SWT/audioserver and display/audio interplay rank lower: no active audioserver/SoundTrigger failure or terminal display fault in the stream. Correlation with post-start transport activity established; exact stopping instruction/probe not identified.

## v2.1 verdict: GO WITH CHANGES + capture adjustments

v2.1 gates ADSP start but leaves `q6_audio_apr_populate_work()` AUTO: once ADSP ready it calls `of_platform_populate()`. Modules retain `arm=hold` GLINK. Current `96742db…` collects a start-OFF baseline, but its single trigger cannot distinguish successful ADSP start from subsequent population/APR path. **Before the triggered diagnostic phase: add a separate, default-closed, one-shot population gate.** Keep ADSP-start trigger as its own phase; after start, capture rproc/PAS/GLINK with population closed; only then open population once. Record gate-open, populate-enter, populate-return. If population is the boundary, gate child probes individually in a later run. **Requires rebuild + revalidation (existing hash lacks the distinction).**

Capture: stream `/dev/kmsg` from first ADB; move W0 earlier to **T+5–6 s** (old T+7–10 s window may be past the observed T+7.673 s cutoff); W1 at T+20 s + explicit both-gates-closed check, hash W1 before one-shot start; post-start phase with population closed (rproc/PAS/GLINK/IPCRTR/QRTR/helper state; kmsg essential — transition took ~20 ms); open populate gate only after saves; record populate-enter/return, AVS, APR IDs, SWR binding; GLINK/PDR `audio_pd_up`/`apr_hold`/`apr_allow`/`apr_resume`/timeout/SSR markers; W2 T+85, W3 T+165 + gate states. Post-recovery: preserve+hash raw reserves + pstore before next boot.

Parser output under `/tmp`; in-repo evidence read-only. No device accessed, no repo files changed.
