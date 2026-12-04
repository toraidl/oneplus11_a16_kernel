# Sol Populate First-Child Verdict / RX4 (codex — archived from task completion)

**NO-GO for another POPULATE on v2.6 as packed.** First child in outer DT walk = `qcom,msm-audio-ion` (readiness completed). Same worker reached `q6core_probe()` and entered nested `of_platform_populate()` at **118,049,923 µs**. First eligible nested child = `vote_lpass_core_hw`. Cannot establish which nested driver blocked, or MMIO stall vs lock vs lost fault (uncommitted tail).

## Run 2 terminal window (v2.6 boot `c4242b61…`, ALLOW_RUN-14)

Image/DTB read back from `boot.img`: Image SHA `94c4cc16…`, DTB exact match to merged-validation raw DTB. Dump hashes `c50a58b1…`. Seal + committed prefix bind boot `c4242b61…`. Reserve: successful probes + `child_bind rc=0` for all nine APR services at T+32.42 s.

| Checkpoint | printk seq | boot µs | message |
|---:|---:|---:|---|
| 8098 | 40961 | 117940095 | `populate_gate_open adsp_up=1` |
| 8114 | 40979 | 117941002 | `populate_enter adsp_up=1` |
| 8115 | 40980 | 117941007 | `populate_of_entry node=/soc/qcom,msm-audio-apr` |
| 8120 | 40986 | 117941908 | `core_send_rc rc=20` |
| 8129 | 40995 | 117942362 | `core_wait_rc rc=25 resp=1` |
| 8130 | 40996 | 117942364 | `core_reply rc=25 param=5 ret=1` |
| marker 710 | 41040 | 118029485 | `hb n=230` shows `T176` asleep in `msleep<q6core_probe [q6_dlkm]` |
| 8153 | 41069 | 118049911 | second `core_reply rc=25 param=5 ret=1` |
| 8154 | 41070 | 118049917 | `q6core_probe avs_up rc=0 state=5` |
| 8155 | 41071 | 118049923 | `q6core_nested_populate_enter node=.../qcom,q6core-audio` |
| 8157 | 41095 | 118078013 | `dev_open comm=sscrpcd` (last progress, +28 ms post nested entry) |

Seq 8094–8157 contiguous across wrap slot 63→0. 64 pages valid CRC/position/magic. Main stream froze at 445 blocks (record 11474 @ 41.9 s). Header total_seq=11478; marker disk_next_seq=11502. Legacy 4.19 slots 1824–1831 excluded.

Final checkpoint proves another task progressed 28 ms after nested entry. Heartbeat page older than marker 710, two-second write throttle. Frozen main stream + `FX3`-only filter leave ordinary printk between checkpoints and after 41095 unavailable. Neither populate return retained. No terminal fault retained. Missing n=231 bounds capture, cannot timestamp wedge.

## First child and mechanism

- **ION readiness completed.** Third CORE query after outer entry accounted by `msm_audio_ion_probe()` → `apr_get_q6_state()`. Node enables SMMUv2 SID `0x1801`, no LPASS reg/clock. Driver parses DT, inits list/mutex, records probe state. Reaching next sibling proves ION add/probe stopped blocking. Later query follows q6core `msleep(100)` (heartbeat 230).
- **CORE succeeded.** `20` = byte count of header-only APR `0x1290c` after RPMSG send 0. `25` = positive `wait_event_timeout()` in jiffies (full 100 ms budget, HZ=250). Reply `0x1290d` → param=5, resp=1, ret=1. Worker releases `cmd_lock`. Rules out CORE timeout at boundary; not AFE clock/hardware votes.
- **Vote providers first.** `vote_lpass_core_hw` / `vote_lpass_audio_hw` (`qcom,audio-ref-clk`, selectors `0x09`/`0x0b`); no reg/pinctrl/assigned clocks. Probe registers CCF provider; consumer `.prepare` issues AFE vote. First nested child = candidate for device-add or CCF stall; its probe has no direct LPASS MMIO. No nested child callback entry establishable.
- **Later MMIO paths admitted:** Bolero (async children), macros map windows (TX defers), SWR masters `SWRM_COMP_HW_VERSION` at TX `0x0323000`... (offsets per report), `lpi_pinctrl@33c0000` AFTER `sound` (slew regs `0x0355a000`, GPIO MMIO checks vote state), Kona defers on card/component bind, voice MHI later outer sibling with valid memory-region (alloc + DMA first). No evidence selecting one block or lock owner.

## Minimal delta and next boot (as prescribed)

- **DeepSeek MAX, one diagnostic ramdisk repack.** Keep v2.6 Image, effective DT, shipping modules byte-identical. Bounded observer using existing kprobe support: entry/return for `of_platform_bus_create()` with full DT path + named candidate probes (votes, Bolero work, LPI, SWR), clock/vote rcs, before/after first register access. Pinned vmlinux + modules contain symbols. Validate first unmatched entry, fault lines, watermarks survive flood + interrupted write.
- **Spark XHigh, functional fix after localization.** Visible defect at `swr-mstr-ctrl.c:2906` (`swrm_probe()` discards initial clock-request result, proceeds to MMIO): IF trace shows that failure, check return, unlock mlock, existing unwind; preserve `-EPROBE_DEFER`. Rebuild `swr_ctrl_dlkm.ko`, repack pinned Image. DT `status="disabled"` as one-node isolation once named.
- **Conditional GO** after STOP disposition, fresh hash auth, packed capture replay. Seal identity/both gates/capture/9 links/UP. Stream kmsg host-side alongside persistent capture. On failure preserve raw reserve + pstore + liveness timestamps. Fix passes when both populate calls return rc=0, both vote providers + implicated child bind, shell + heartbeat survive. OF return alone ≠ binding.

Review only. No device/edits/commits/delegations.
