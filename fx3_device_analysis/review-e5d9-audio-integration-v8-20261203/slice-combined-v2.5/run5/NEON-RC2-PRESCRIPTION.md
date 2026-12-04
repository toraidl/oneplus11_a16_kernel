# Neon Post-Marker Analysis #2 — Populate-Blindness Verdict (antigravity gemini-4-neon)

## 1. Reserve5e forensics & timeline (validated)

- Raw 67,108,864 B, SHA `dd152b00…`; .gz round-trips. Legacy 8-slot `[0x00401000,0x01401000)`: all stock 4.19; unanchored `kona-asoc-snd populate_snd_card_dailinks` (~T+6.7s) strictly excluded from boot 02f2b0ab.
- Custom tail `[0x03e00000,0x04000000)` (`FX3E4LG1` v1): `valid=true, crc_ok=true, boot_magic=0x46583345b3fa15cd`, 510 blocks, head=0, total_seq=12944, no gaps, **12,943 committed rec=1..12943**. Boot bound at rec=1531 (02f2b0ab, matches run5/identity.txt).
- **Blind spot (`DISK_FROZEN_FULL`):** `flush_disk_block()` freezes main stream permanently once `disk_blocks_written >= 510` (no ring wrap; `init_e4f.c:795-799`). After START (rec=9057, 29.210s), `sscrpcd` (T549) emitted **2,941/3,886 (75.7%)** of remaining records (`dev_open` + `fastrpc_get_info -87`), exhausting block 510 at **50.736422s** (rec=12943, printk 18061) — **51.8s before POPULATE at 102.53s**.
- `FX3MKR01` marker page (`0x03fff000`): keeps updating past frozen disk; final recoverable timestamp heartbeat n=201 at **102.894253s** (+0.364s after populate-trig.txt 102.53).

Verbatim custom-logger timeline (boot 02f2b0ab): helper_start t_ms=3704; start_trigger_consumed t_ms=29008; rproc_start rc=0 running t_ms=29160; glink_announce_done; IPCRTR rx_open; PDR listener results (UNINIT) x2 + guard marker; all 9 Adding APR dev (4:3..4:d) + all 9 q6_apr_probe svc_id; glink_announce_done lcid=3 (apr_audio_svc); pdr_indication UP x2 (T184 + T1013); audio_pd_up state=536870911 gen=0 origin=indication; apr_allow remote-up; pdr_state UP ispdup=1; Indication ack sent x2; [blocks 368..509: 75.7% sscrpcd spam]; rec=12943 dev_open; [FROZEN]; [populate trigger 102.53]; marker hb n=201 @102.894. NO populate_gate_open/enter/return/child/panic lines captured.

## 2. Verdict: stopping point, mechanism, determinism

- **Start-only (CFI fix): PROVEN PASS.** 9 probed, guard fired, UP, allow, both ACKs, alive past 102.894s.
- **Populate (>102.53s): EXACT SITE UNRESOLVED** (frozen at 50.736s). Heartbeat every 512ms (n=202 due ~103.406s never written) → halted within **<=0.87s** of populate wake-up: synchronous panic/CFI/SError under PANIC_ON_OOPS/PANIC_TIMEOUT=-1/reboot=panic_warm, not multi-second timeout. Worker polls every 500ms.
- **Static audit:** CFI clean (apr_hdr 20B identical both headers; no remaining `__asm__`/shadow aliases in work/source + providers/); kona `.compoundliteral` ruled out (deep-copy + writable .data); voice_mhi returns -EINVAL (no memory-region; benign).
- **Unproven candidates in 102.53–103.40s window (execution order):** (a) FIRST live APR TX/RX round-trip via q6core_is_adsp_ready → q6_apr_send_pkt → q6_apr_bus_send_pkt → apr_send_pkt → q6_apr_callback → aprv2_core_fn_q (start-only never sent APR packets; new TX+RX path untested); (b) child probe MMIO/clock-vote/SoundWire/LPI/Bolero/Kona (lpi_pinctrl@33c0000 pinctrl-lpi.c:752-857; bolero-cdc → macros 0x3200000/22/24/3370000 + swr-mstr-ctrl.c:2905-2931; sound qcom,kona-asoc-snd kona.c:8757-8848). Unclocked/unvoted LPASS MMIO → immediate SError/external abort.
- **Determinism unconfirmed** (single run, zero post-50.736s records); <0.87s window strongly suggests deterministic synchronous fault on gate open.

## 3. Fix prescription + next-boot plan (v2.6-diag)

- **v2.5 NO-GO for re-run** (same blind spot unless populate before T+50s — fragile: sscrpcd burns 143 blocks/21.5s; any post-510 oops lost). No speculative driver/DT/locking fixes before capturing the crash trace.
- **Rank 1 (required): kill DISK_FROZEN_FULL** — ring-wrap flush_disk_block (preserve head/blocks_written) OR dedicated post-trigger tail window, AND suppress/rate-limit dev_open/fastrpc -87 spam (75.7% of post-START blocks). Ramdisk /init only — NO kernel Image rebuild. Lane: DeepSeek MAX (bounded /init edit + parse_reserve5_log.py ring-wrap check). Repack ramdisk only.
- **Rank 2 (same repack): 1-line breadcrumbs** around child probes (populate worker already logs gate_open/enter/return; q6core_probe logs avs_up; add dev_info before/after of_platform_populate in q6core_probe + entry/exit of q6core_is_adsp_ready). Lane: DeepSeek MAX (1-module q6_dlkm rebuild with CFI gate) — optional if Rank-1 ring-wrap captures full oops/backtrace.
- **Rank 3 (deferred): targeted fix** for captured fault (APR TX/RX vs LPASS MMIO/clock vs swrm_probe vs kona). Lane: Spark XHigh.
- **Next boot:** offline gates (Image/DTB unchanged; CFI IDs; strict MODPOST; unit-test /init ring-wrap on 520-block synthetic stream + parse check). Runtime: START early (~T+20s), verify 9 links + UP; background `adb shell dmesg -w` to host BEFORE populate; POPULATE ~T+35s, wait 35s. Pass: populate_enter → avs_up rc=0 → populate_return rc=0 + shell/heartbeat >35s post-populate. Fail actionable: reserve5 ring-wrapped tail must contain gate-open/enter + exact terminal stack.
