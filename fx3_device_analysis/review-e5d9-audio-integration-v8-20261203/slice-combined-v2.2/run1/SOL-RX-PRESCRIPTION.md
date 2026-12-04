# Two-Hang Verdict + Fix Prescription (Sol, codex — quota returned)

**No-go for another triggered boot of `913c1533…`.** Hang-B reproduced with population closed; its validated reserve continued **1.221 ms past `glink_announce_done`**. Last committed event: successful audio-PD listener registration reporting `UNINIT` (`0x7fffffff`). First rebuild changes ONLY `q6_pdr_dlkm.ko` so the audio PDR client preserves `UNINIT` without broadcasting framework DOWN. Source-confirmed state-handling bug; tests the strongest hypothesis. Exact hard-hang mechanism remains unproven.

## Reserve verdict (hashes + geometry validated)

Raw hashes + gzip round-trips verified for A reserve5 `4adc75ee…`, B reserve5 `38d75963…`, A reserve2 `254bcc3f…`. Both 64 MiB reserve5: eight valid legacy slots `[0x00401000, 0x01401000)`; physical/logged/bootcount-mod-8 agree. A = bootcounts 1814–1821, B = 1816–1823, all stock 4.19; six overlapping slots byte-identical. A reserve2 lacks custom-logger magic/boot-ID/markers. 5.15 evidence = custom tail `[0x03e00000, 0x04000000)`, headers `FX3E4LG1` v1, 510×4 KiB slots, `FX3MKR01` page at `0x03fff000`; magic/header/payload CRCs, commit words, slot positions, write/record continuity checked; marker pages agree with committed start records. Tail parser: `phase2-ufs-e4f-reserve5-20261130/tools/parse_reserve5_log.py:161`.

| | Hang-A `1e30c811` | Hang-B `293e5a93` |
|---|---|---|
| Committed blocks | 1–154 | 1–422 |
| Committed records | 1–4051, no gaps | 1–10678, no gaps |
| Watermark beyond end | 8 | 20 |
| Terminal seq | records 3961–4051, printk 8935–9025 | records 10425–10678, printk 15158–15411 |

Decisive lines:

```text
A: start_exit rc=0; glink_hold arm=hold timeout 30s; rproc_start rc=0 state=running (t_ms=7654); glink_announce_done (T223)
B: start_exit rc=0; glink_hold arm=hold; rproc_start rc=0 (t_ms=40193); glink_announce_done;
   pdr_listener_send msm/adsp/audio_pd enable=1 (x2);
   pdr_listener_result result=0 error=0 state_valid=1 state=2147483647 origin=remote;
   pdr_listener path=msm/adsp/audio_pd state=0x7fffffff rc=0
```

B W1 sealed T+30.63; START consumed T+40.03; populate gate closed throughout, no trigger issued. A auto-populated but reserve shows only the waiting message → **population unnecessary to reproduce**. Both PAS starts OK. Neither stream: APR channel open, apr_hold/allow, audio-PD UP, APR bind, AVS completion, panic/lockup. B advances the boundary; uncommitted tails hide last instruction + callback owner.

## Ranked prescription

1. **First boot delta — preserve UNINIT in `audio_pdr_status_cb()`. DeepSeek V4.1 Flash MAX.** Early return for `SERVREG_SERVICE_STATE_UNINIT` before `domain->curr_state` write or either SRCU notifier. One bounded marker recording ignored UNINIT. Keep UP/DOWN as-is. Today every non-UP takes DOWN → framework sets `NO_SERVICE`; later UP init only transitions `UNINIT_SERVICE` → false DOWN can brick the path even when real UP arrives. Expect: skip marker if UNINIT received, heartbeat + shell survive, genuine remote UP honored. No skip marker in a surviving run = hypothesis untested. Worker owns guard + single-module repack. Keep GLINK, generic PDR, FastRPC, APR, DTB, Image, both gates, firmware byte-identical. Pinned E5 external-module build + MODPOST; stage ONLY `q6_pdr_dlkm.ko` (existing Q6 script stages `q6_dlkm.ko` — its final copy step is unsuitable). Refs: `work/source/dsp/audio_pdr.c:51`, `audio_notifier.c:134`, `build-q6-v2.2.sh:9`.
2. **If still freezes — listener owner + callback boundary. Spark 1.3 XHigh.** In shipped v5 PDR path trace callback identity/raw state/peer/gen + entry/return around `pdr->status()` in notifier work and indication-ACK work. Audit `list_lock`→`status_lock`→client locking, ACK ordering, callback lifetime before changing locking/workqueue. FastRPC PDR already ignores UNINIT; B shows its sessions pre-START. GLINK hold/bypass comparison lower priority (same hold pair in both hangs; prebuilt bypass still arms start timer + exercises PDR callbacks; use matched pair only to isolate APR send admission). Keep population closed, real peer/gen validation, FastRPC limits + PAS untouched. Refs: v5 `work/audio-build-hold/pdr_interface.c:295`, `:450`, `adsprpc.c:7836`, `qcom_glink_native.c:2404`, `:3078`.
3. **After start-only survival — CORE readiness, then population + card. DeepSeek MAX** for bounded AVCS query/response/populate markers if ambiguous. **Spark XHigh** for any APR/AVS/clock/ordering fix. `apr_audio_svc` independent of population latch. Verify RPMSG bind + CORE svc 3, then real `AVCS_CMDRSP_ADSP_EVENT_GET_STATE` positive. Separately reviewed population run: open latch once post-start-capture; require gate-open/enter/return rc=0, AVS ok, SWR master/slave, `kona-mtp-snd-card` + PCM. One CORE owner, existing DT, codec/clocks unless evidence isolates fault. Refs: v5 `apr.c:420`, `q6-apr-compat.c:403`, `q6core.c:1136`, `kona.c:8841`.
4. **HAL + completed. Spark XHigh** integration; **DeepSeek MAX** for specific evidence-backed edits. After card: LSM `0x0d` bind + cmd/reply, AudioFlinger, `getProperties_2_3`, playback, `boot_completed=1` past watchdog window. Trace from first failing HAL op to PCM/mixer/cal/LSM dep. Keep watchdogs/services/HAL registration intact. Refs: `q6lsm.c:405`, v1 `NEON-DX-RUN1.md:58`.

## Next diagnostic boot (applies to the rebuilt candidate)

- Rebuild from v2.2, fresh hash-bound run record. Images/DTB identical across A/B; only ramdisk members differ (`q6_dlkm.ko`, helper). New candidate: packed readback showing ONLY intended `q6_pdr_dlkm.ko` delta + symbol/CRC/dep/load-order checks. Old SHA `…c5de95`; ALLOW_RUN-6 (`…c5de91` typo noted) single run used. Keep STOP discipline per review gate.
- One temporary boot, one START, population closed. Pre-boot: serial `7f95dee9`, PEDM00/SM8250, slot, stock #155 + completed=1; both triggers absent. First ADB: arm retained `/dev/kmsg` stream through an authorized reader AND verify it reads (Hang-B shell reader got Permission denied; else bounded dmesg + logger-active check). W0 ~T+5-7s, repeat T+20/T+30; seal identity/uptime/dmesg/diag/logger/fw/PAS/rproc-off/both-closed. Exact 6-byte trigger once ~T+39-40s (before T+44 cutoff); missed window = leave closed.
- Capture START+1/+5/+15/+35, T+85/T+140/T+165: boot ID, live shell + uptime, heartbeat, PAS/rproc, IPCRTR/QRTR, PDR result/callback markers, APR traffic. T+140 = last checkpoint before populate worker closed-timeout branch may itself query CORE readiness (`q6-apr-compat.c:412`). Latch closed at T+165 (late sample may carry timeout-branch APR traffic). Preserve first captures. On liveness loss: host timestamps + USB status, reviewed stock recovery, stock identity, hash raw reserves + pstore before next boot.

Lanes: **DeepSeek V4.1 Flash MAX** (`opencode/opencode-go/deepseek-v4.1-flash`, variant=max) bounded edits; **Spark 1.3 XHigh** (`opencode/opencode-go/muse-spark-1.3-contributor`, variant=xhigh) ordering/integration. Read-only review; device execution + fix unverified.
