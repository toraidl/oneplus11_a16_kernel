# Neon Terminal Forensics + v2.7-diag Spec (antigravity gemini-4-neon)

## 1. Reserve5e validation & boot binding (v2.6 run2)

- Raw 67,108,864 B, SHA `c50a58b1…`; .gz round-trips. Legacy slots: all stock 4.19 (excluded from c4242b61).
- Custom tail FX3E4LG1 v1: valid, crc_ok, boot_magic `0x46583345b3dcfcce`; main ring 445/445 blocks, 11,474 records seq 1..11474 no gaps, frozen_full; **64/64 FX3CKP01 valid (seq 8094..8157, torn=0, foreign=0)**; FX3HBT01 valid (seq 58, t_ms=117280, ckp_seq=8032, disk_frozen=1, ckp_write_errors=0); FX3MKR01 valid (seq 710).
- Boot bound: main rec 12,1524 (helper_start, boot_id c4242b61, matches seal-trig.txt; ALLOW_RUN-14; image 6ce2d22d, Image 94c4cc16).
- Ring-wrap uncommitted tail: FX3CKP01 holds ONLY FX3-tagged lines (source-delta-v26.patch:91-96). Non-FX3 printks (driver dev_err/pr_info, oops/CFI/SError/BUG backtraces) dropped post-freeze. Between ckp 8155 (41071, 118.049923) and 8156 (41093, 118.077742): **21 non-FX3 records (41072..41092) emitted and dropped**; anything after ckp 8157 (41095, 118.078013) uncommitted at wedge.

## Verbatim terminal window

Main ring START phase (proven pass): helper_start t=3606; start_trigger_consumed t=29008; rproc_start rc=0 running t=29160; pdr_uninit_ignored; all 9 APR added+probed; glink_announce lcid=3; audio_pd UP x2 + apr_allow remote-up + pdr_state UP ispdup=1 + both indication ACKs.
Checkpoint ring POPULATE phase (trigger 117.58s): ckp 8096-8098 CORE#1 ok (rc=25 param=5 ret=1, msm_audio_ion_probe path); ckp 8099-8113 CORE#2 ok (send rc=20, wait rc=25, reply rc=25 — q6core_is_avs_up path); ckp 8114 populate_enter; ckp 8115 of_entry; ckp 8116-8130 CORE#3 ok; marker hb n=230 (T122 dstk msleep<q6core_probe); ckp 8139-8153 CORE#4 ok; ckp 8154 q6core_probe avs_up rc=0 state=5; ckp 8155 nested_populate_enter; [21 non-FX3 dropped]; ckp 8156-8157 sscrpcd dev_open x2. TERMINAL: no further checkpoints, no sscrpcd tick ~118.106s, no hb n=231, no FX3HBT01.

## 2. Decoding + stopping boundary (two crucial corrections)

- CORE round-trip 100% healthy 4/4 in <0.5ms: send rc=20 = APR hdr byte count (apr_send_pkt returns hdr->pkt_size after rpmsg_trysend ok); wait rc=25 = remaining jiffies (100ms budget @HZ=250, replied in <4ms, RTT 0.45ms); reply param=5 = ADSP_MODULES_READY_AVS_STATE, ret=1.
- **Corrections:** (1) Top-level children #1 (msm-audio-ion) AND #2 (qcom,q6core-audio) BOTH probed and succeeded (ion via CORE#3, q6core via CORE#4 + avs_up rc=0 + nested enter). (2) Effective DTB DOES contain lpi_pinctrl@33c0000 + 6x msm-cdc-pinctrl under qcom,q6core-audio. Full child order: vote_lpass_core_hw, vote_lpass_audio_hw (audio-ref-clk/wcd9xxx), bolero-cdc (async children: clk-rsc-mngr, tx/rx/wsa/va-macro, wcd938x-codec → swr masters), sound (kona-asoc-snd → kona_extend_dai_links in audio_extend), lpi_pinctrl@33c0000, 6x cdc_dmic/tx_swr pinctrl (wcd_core), [outer: voice-mhi-audio later].
- Failure zone: inside q6core.c:2077 of_platform_populate AFTER 118.049923, T176 not returning after +28ms (8157 @118.078), full wedge 118.078–~118.106. Zero apr_tx rules out (up to 118.078): lpi_pinctrl, bolero-cdc, bolero-clk-rsc, swr-mstr-ctrl MMIO paths (all gated behind clock votes → apr_tx). ELF scan: zero reachable cross-DSO CFI mismatches (25 unmatched IDs benign). kona_extend_dai_links CFI matches.
- Exact single child unnameable yet: 21 dropped lines may hold audio_extend/kona/bolero/lpi/swrm output or early WARN/oops. Two fits: (a) synchronous fault/stall on T176 inside one of 11 children; (b) async bolero_add_child_devices/wcd938x/swrm crash/MMIO stall at 118.078-80 killing SoC before return/flush.

## 3. v2.7-diag prescription + next-boot plan (NO-GO v2.6 re-run)

- NO-GO re-running v2.6 unchanged (same blind spot). No speculative DT/driver/lock edits before capturing child name + backtrace.
- Rank 1 (required): per-child populate loop in q6core.c:2075-2085 (q6_dlkm ONLY): for_each_available_child_of_node + dev_info enter(name) + of_platform_device_create + dev_info exit(name, dev?). Rank 2 (same repack): capture non-FX3 errors/panics + stop sscrpcd churn in init-v26.c:645 (exclude sscrpcd dev_open; post-populate-enter latch routes ALL kmsg (or level<=4/Oops/BUG/SError/CFI/Call trace/pc:/lr: + FX3) into FX3CKP01).
- Lane: DeepSeek MAX (bounded 2-file diagnostic delta; reuse v2.6 build/pack/verify gates). No Image/DTB rebuild, no other module.
- Conditional GO: offline gates (Image/DTB unchanged, CFI IDs, host test: post-enter non-FX3 panic lines survive + sscrpcd excluded). Next boot: START+POPULATE EARLY (+20s/+35s), host dmesg -w tee as secondary channel. Completion yields populate_return rc=0 or exact child + terminal stack for single targeted Spark fix.
