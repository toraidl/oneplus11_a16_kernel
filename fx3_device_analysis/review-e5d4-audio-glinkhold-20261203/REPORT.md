# E5D4 GLINK-held ordering stimulus on the verified E5D1 base

Offline delivery only. No phone boot, reboot, flash, fastboot, partition write, commit or push was performed for this package.

## Deliverable

- Image: `E5D4-kona-audio-glinkhold.img`
- SHA-256: `bd3a90ce47cdd36ac0888ce1729f29e8839c627cd38d9f590a8b58e751c57cad`
- Size: 84598784 bytes
- Base: review-e5d1-audio-fifo-20261203/ image E5D1-kona-audio-fifo.img SHA 1748aed485d0e453a2eae32e2cde5cd185123e6a7e482087a1dca5aa2fdd5fe7 (re-read from SHA256SUMS, never trusted from memory)
- Name: E5D4 (E5D3 taken/superseded).
- Authorization: `ALLOW_RUN` pins the image hash for one reviewed temporary boot of PEDM00/OP4E5D on USB `7f95dee9`.

## Context (Sol spec, read-only — not re-diagnosed)

E5D3 run1 inconclusive: ring survived only from 15.617 s (sscrpcd FastRPC storm overwrote 0–15.6 s); q6core -EAGAIN hold never engaged (hold=0) yet attempt=1 at 16.875 s implies attempt=0 queries took the hold branch with printks lost — active-hold probe effect stays in play alongside variance. Storm root-caused: sscrpcd INIT_ATTACH_SENSORS to msm/adsp/sensor_pd, DSP retval=-1, 1905 attach/release cycles; APR CORE answered fine (separate service). Missing retries argue against the familiar timed-out listener path (retries arm only on failure).

E5D1 run1 proved rpos frozen at exactly 1480 = start of first unread APR CORE frame; IPCRTR NEW_SERVER + all 3 listener TX sit behind that APR frame in the shared FIFO. The GLINK hold therefore moves to the GLINK layer itself: hold APR DATA in `__qcom_glink_send` before intent selection/FIFO write, keyed to the first listener frame actually entering the FIFO, so the verdict no longer depends on the fragile early window or on a rebuilt q6core probe sequence.

## Exact change

E5D4 rebuilds TWO modules on the verified E5D1 base. Everything else frozen: q6core.ko is the E5D1 original (NOT E5D3 patched), APR channel OPEN + intent advertisements active, carried trace behavior, mechanism (c) helper-spawn, 6 s start floor, +15/+20 s PDR retries, +130 s watchdog.

Only `qcom_glink.ko` (`src/qcom_glink_native-e5d4.patch`, on top of the E5C7+E5C9+E5D1 stack, scoped to lpass in `qcom_glink_native.c`) and `frpc-adsprpc.ko` (`src/adsprpc-e5d4.patch`, TRACE ONLY, no behavior change):

(a) GLINK APR hold (`__qcom_glink_send`, BEFORE remote-intent selection or FIFO write, lpass + `apr_audio_svc` only):
- `if (lpass && channel == apr_audio_svc && gate_closed()) return -EAGAIN` before the `!glink->intentless` intent-selection block. Zero APR bytes written, zero wait taken, no `intent->in_use` touched, no FIFO seq consumed. `apr_send_pkt` (rpmsg_trysend) already returns -EAGAIN on this path today, so callers see the existing transient-failure class.
- Gate: `lpass_start` = first lpass `__qcom_glink_send` (CNTVCT, `arch_timer_get_cntfrq`, no new imports). Closed while `now < min(listener+6s, lpass_start+30s)`; open afterwards. No listener by 30 s cap releases with reason `cap-30s-no-listener` (missing/late locator observable, not silent). Listener at T releases at `min(T+6s, start+30s)` with reason `listener+6s` or `cap-30s`.
- Listener match (bounded, no new imports, manual byte loops only): outbound IPCRTR, QRTR-v1 (`ver==1`, `type==1/DATA`), QMI `type==0/REQUEST`, `msg==0x20`, TLV-parsed `enable==1` + `msm/adsp/audio_pd` path in TLV `0x02` (fallback substring scan when no TLV framing). Length-bounded (`len>=39`, scan capped at 512 B; listener is 64 B). Recorded AFTER successful `qcom_glink_tx` (`ret==0`, single-chunk `left_size==0`) so it proves the frame actually entered the FIFO.
- Logging (always kept): `FX3E5D4 glink_hold gate=start lpass freq=%u` (lpass start + counter freq); `FX3E5D4 glink_hold gate=armed lpass ch=%s lcid=%u rcid=%u` (per-channel lcid/rcid capture for the throttle keep-list); `FX3E5D4 listener_match txn=%u len=%d hold=%d seq=%llu` (transaction, length, hold count at match, FIFO seq after the write); `FX3E5D4 apr_hold dst=%u/%u/%u op=%#x token=%u len=%d hold=%u seq=%llu` (APR destination svc/domain/port, opcode, token, attempted length, cumulative hold count, current FIFO seq without consuming it); `FX3E5D4 apr_allow reason=%s hold=%d listen_txn=%u` (one-shot first-allowed APR with release reason `listener+6s` / `cap-30s` / `cap-30s-no-listener`, total holds, listener txn).

(b) Throttling at source (logging frequency only — FIFO byte accounting kept for EVERY write incl suppressed records):
- `qcom_glink.ko` `fx3_e5d1_log_tx`: seq (`fx3_e5d1_tx_seq`) advances on EVERY write before the keep/suppress decision. Keep-list (always logged): all `TX_DATA/CONT/ZERO_COPY` for captured IPCRTR/APR lcids + all control frames (`OPEN/CLOSE/ACK/VERSION/INTENT/RX_INTENT_REQ/ACK/SIGNALS`). All other lpass writes (FastRPC storm: `RX_DONE_W_REUSE`, `READ_NOTIF`, non-audio DATA): first 200 logged, then 1 per 500 + `FX3E5D4 fifo_throttle suppressed=%d kept=%d`.
- `qcom_glink.ko` `rx_done_raw`: always logged for `iid==0` (HELLO baseline) + captured IPCRTR/APR rcids; all other lpass RX_DONE: first 10 logged, then 1 per 500 + `FX3E5D4 rxd_throttle suppressed=%d kept=%d`.
- `frpc-adsprpc.ko` (TRACE ONLY, zero behavior change — wrappers evaluate only `atomic_inc/read` + `pr_info`, no logic touched): `pg_tx/pg_wait_enter/pg_wait_done/pg_rx/attach_done/dynamic_init_done/static_init_done/init_enter/init_done/channel_open_enter/channel_open_done/dev_open/session_alloc` each gated by `fx3_e5d4_throttle` (first 4 logged, then 1 per 500 + `FX3E5D4 adsprpc_throttle tag=%s count=%d`). `pdr_state`, `pdr_gate` and every other marker untouched (always logged). Suppression skips only the `pr_info` call; all return values, waits and state updates are identical.

Carried forward unchanged (byte-identical to E5D1 image): `pdr_interface.ko` (E5C7 retry + E5C9 listener/match/result/indication), `qrtr.ko` (E5C7 ns + E5C9 ingress/route), `qcom_sysmon.ko` (E5C9 SSCTL/peer-event), `q6core.ko` (E5D1 original = E5BP lineage, NOT E5D3), plus reused `qrtr-smd.ko`. All four E5D1 trace modules' behavior retained; E5D4 markers exist ONLY in `qcom_glink.ko` + `frpc-adsprpc.ko` (asserted).

All added lines are `pr_info` on paths that already log (same lpass/IPCRTR gating philosophy as E5D1) plus CNTVCT reads (inline `MRS`, no import, no wait, no allocation) and bounded byte scans (no library calls, no new imports). Zero new GLINK/QMI transactions, zero waits, zero intent allocation change. The hold itself adds zero FIFO bytes and releases the caller immediately with the pre-existing -EAGAIN class.

## Byte-difference summary vs E5D1

Verified by `pack.py` CPIO readback and summarized in `payload-readback.txt`:

- boot-v2 header: only the ramdisk-size field differs;
- kernel Image: byte-identical, SHA-256 `94c4cc162a5891b9a116fdf3e1af230874e5a6caccf829ff9ba0c6143ef53`;
- DTB: byte-identical, SHA-256 `8292b299af0fc5a8460f2b665080213cda40636b8bbab1199785518cef41b3d0`;
- boot command fields: byte-identical; no bootconfig footer;
- uncompressed CPIO records: 123 -> 123;
- changed members: exactly `lib/modules/5.15/qcom_glink.ko` + `lib/modules/5.15/frpc-adsprpc.ko`;
- added/removed members: none (`fstab.qcom` byte-identical to E5D1/E5C9/E5C4, 11,129 bytes; helper byte-identical to E5C4);
- all other 96 module payloads, module metadata/order and every other pre-existing CPIO record are byte-identical;
- represented modversion CRC entries unchanged in kind (no import added or removed in either rebuilt module).

## Offline gates

`python3 pack.py` completed and `offline-gate.txt` reports `RESULT PASS` plus module audit and the two image self-checks:

- vmlinux exports 8,638; CRC entries 13,717;
- ramdisk modules 98; `modules.load` entries 98;
- export collisions: 0; built-in/module-name collisions: 0;
- `this_module` size or vermagic mismatch: 0;
- `__versions` entries: `crc_mismatch=0`, `unresolved=0`;
- unresolved undefined symbols, missing dependency closure providers and load-order errors: 0;
- unknown module options: 0.
- Provenance (build.sh): the pristine tree WITHOUT any deltas reproduces E5BV `qcom_glink.ko`, `pdr_interface.ko`, `frpc-adsprpc.ko` with identical modinfo (minus intree/scmversion)/exports/imports/CRC maps; the E5C7+E5C9 intermediate reproduces reviewed E5C9 `qcom_glink.ko` behavior exactly (same modinfo/exports/imports/CRCs, E5C7+E5C9 markers, no E5D1/E5D4 marker); the E5D1 intermediate reproduces reviewed E5D1 `qcom_glink.ko` + `frpc-adsprpc.ko` exactly (no E5D4 marker, no E5D3 marker).
- Module audit (pack.py): `qcom_glink.ko` + `frpc-adsprpc.ko` differ from E5D1 ONLY by the documented hold/throttle additions (imports/exports/CRC maps identical, E5C7+E5C9+E5D1 markers retained plus E5D4 markers present, no E5D3 marker); carried `pdr_interface.ko`/`qrtr.ko`/`qcom_sysmon.ko`/`q6core.ko` + reused `qrtr-smd.ko` byte-identical to E5D1.
- CHECK (a) PASS: `fstab.qcom` byte-identical to E5D1; zero non-block `first_stage_mount` sources; E5BY bind pattern absent.
- CHECK (b) PASS: helper byte-identical to reviewed E5D1 (=E5C4, mechanism (c) kept); post-switch resolution proof retained.

`verify.sh` additionally checks the manifest, `ALLOW_RUN` hash, shell syntax/shellcheck, and independently reopens the published image through `pack.py --verify`.

Build/pack provenance: `build.sh` verifies E5D1 base hash, the carried E5D1 binaries and pinned kernel sources, reproduces E5BV module behavior (provenance assert), the E5C9 intermediate (assert) and the E5D1 intermediate (assert), then applies only the E5D4 deltas and rebuilds with the pinned clang-r450784e toolchain. `pack.py` is the exact script that generated this image. `verify.sh` is the exact verifier.

## One-run command

Review `ALLOW_RUN`, stock #155 recovery and `STOP_ALL_TESTS` first. Stage the image and script on the rooted OnePlus 8T host at `/data/local/tmp/fx3-e5d4/` with the same names, then execute:

```sh
sh /data/local/tmp/fx3-e5d4/run-e5d4-8t.sh
```

The runner refuses a second attempt for the same image hash. It performs the stock identity check, one `fastboot boot`, timed captures and stock recovery. `result.code=0` certifies only the harness live-and-return checks, not audio success.

## Expected runtime markers

Capture the raw ring at first ADB and again around 65 and 90 s device uptime with the candidate boot ID (daemon windows at device 10/20/30/45/65/90 s; host snapshots at 38/65/90/116 s; dmesg-follow to 126 s host). Throttling keeps the early window: first FastRPC cycles + periodic counts are logged, every IPCRTR/APR/PDR marker is kept. Use raw kernel timestamps and the candidate boot ID:

1. Gate proof: `FX3E5D4 glink_hold gate=start lpass freq=...` (CNTVCT started) + `FX3E5D4 glink_hold gate=armed lpass ch=IPCRTR/APR ...` (lcid/rcid captured); carried `FX3E5D1 glink trace gate=fifo+intent lpass` (E5D1 tracing running); helper `FX3E5C4 pd_mapper spawn`, locator `node=1`, locate `instance=74 rc=0`, E5C7 `pdr_retry armed/fire/pass/state`.
2. Hold/stimulus: `FX3E5D4 apr_hold dst=... op=... token=... len=... hold=N seq=...` with rising hold counts covering the whole [listener send, listener outcome] interval; `FX3E5D4 listener_match txn=%u len=%d hold=%d seq=%llu` once (first matching audio listener actually entered the FIFO); `FX3E5D4 apr_allow reason=... hold=... listen_txn=...` once (first allowed APR after gate expiry, reason is `listener+6s`, `cap-30s` or `cap-30s-no-listener`).
3. FIFO/doorbell (E5D1 kept): `FX3E5D1 fifo_tx edge=lpass ...` for every IPCRTR/APR write (full seq/rpos accounting) + throttled FastRPC writes with `FX3E5D4 fifo_throttle suppressed=... kept=...`; `mbox_rc<0` = submission failure; `rpos` advancing = doorbell/DSP-drain open. `FX3E5D4 fifo_throttle` lines prove the storm was capped at source, not lost to ring overwrite.
4. Intent/completion (E5D1 kept): `FX3E5D1 intent_sel/intent_dsp` for IPCRTR; `FX3E5D1 rx_done_raw` for HELLO iid=0 + IPCRTR/APR + throttled FastRPC with `FX3E5D4 rxd_throttle`; decoded `FX3E5C9 glink_rx_done_corr ... known=1`.
5. Throttle proof (adsprpc): `FX3E5D4 adsprpc_throttle tag=... count=...` lines plus first 4 of each `pg_tx/pg_wait_enter/pg_wait_done/pg_rx/attach_done/init_*` — the storm, if it recurs, is capped at source and the 0–15 s window survives.
6. PDR/QRTR (carried E5D1/E5C9): `FX3E5C9 pdr_listener_send path=msm/adsp/audio_pd ... txn=... enable=1 msg=0x20`; `FX3E5C9 qrtr_data_ingress ... msg=0x20/0x22` + `FX3E5C9 qrtr_data_route result=...`; `FX3E5C9 pdr_notifier_match`, `..._result`, `..._indication`; `FX3E5C9 ssctl_match decision=accept`.
7. Downstream (only if UP arrives): valid remote UP state `0x1fffffff` with `ispdup=1`; then audiopd INIT TX/RX and APR CORE RX.

Stimulus validation (all three must hold):
- Baseline HELLO completion: `rx_done_raw ... iid=0` plus decoded `glink_rx_done_corr ... known=1` — proves the completion reporting path still works on this run.
- Hold engaged: `hold_count>0` (`apr_hold` lines with rising hold) spanning the whole [listener send, listener outcome] interval; `listener_match` present with the listener txn; `apr_allow` lands after the listener outcome with the logged release reason.
- ZERO APR DATA writes before the terminal event (listener reply or original timeout): zero `FX3E5BP apr_tx` (and zero `FX3E5D1 fifo_tx ... cid=<apr_lcid>` DATA) with a timestamp earlier than the `FX3E5C9 pdr_listener_wait ... txn=<listener_txn>` outcome line. Inconclusive-producer rule (state-then-stop, do not reinterpret): any APR DATA before the outcome that is not a held query, or a late locator driving new APR/QRTR pressure before the outcome, makes the run INCONCLUSIVE.

## Decision markers

Require valid witness: HELLO completion + locator + notifier match + hold_count>0 + actual listener FIFO write + reply or original timeout, with ZERO APR DATA before terminal event. Listener never queues => report first missing stage.

Listener queues + rpos stalls while APR held => early APR unnecessary for stall.

Listener consumed + first allowed APR write becomes new unread head => APR ordering leading trigger.

| Observation | Verdict |
|---|---|
| `fifo_tx seq` advances and derived `rpos` crosses the NEW_SERVER frame and the listener TX (with `listener_match txn=N` + `glink_tx_corr ch=IPCRTR ... len=64`) with `rx_done_raw` + `glink_rx_done_corr known=1` for the listener iid, all before the first `apr_tx`/`apr_allow` | QMI-first service works on an APR-quiet FIFO — the stall needed the early APR frame |
| Listener consumed (RX_DONE) yet `pdr_listener_wait ... origin=local_timeout` still fires for the txn | SERVREG handling — completion delivered, QMI layer never answered |
| `rpos` frozen, zero `apr_tx` before txn outcome, listener TX queued (`listener_match` + `fifo_tx` for IPCRTR) with `apr_hold` covering the window | Early APR unnecessary for the stall — record the new first unread command/position |
| First allowed APR write (`apr_tx` after `apr_allow reason=...`) becomes the new unread head (`rpos` freezes exactly at that frame) | APR ordering leading trigger — move to APR announce/readiness ordering (who sends READY, who pulls first) |
| Any outcome with `rpos` frozen and APR held | Doorbell-vs-pump stays unresolved — the next witness must be receiver-side IRQ/ISR-entry synced to the AP submit; more FIFO writes cannot supply it |
| Valid remote UP (`state=0x1fffffff`) with `ispdup=1` | Handoff to daemon bring-up — then correlate audiopd INIT TX/RX and APR CORE RX |
| `ssctl_match decision=accept` closes AP discovery | AP discovery done — move down the table in order |
| HELLO `rx_done_corr iid=0 known=1` only with zero listener `rx_done_raw` | First missing stage is the listener — report it, do not claim ordering |
| No `listener_match` by 30 s cap (`apr_allow reason=cap-30s-no-listener`) | Missing/late locator observable — report it as the first missing stage |

The known 896-vs-960 `q6_pdr_dlkm` ABI mismatch stays out of scope until locator/PDR is green (separate rebuild).

## Risks and blockers

- Hold-window keying: the gate is keyed to CNTVCT deltas (`listener+6s`, `lpass_start+30s`) with the counter frequency read inline at first lpass send (fallback 19.2 MHz). If the counter frequency differs on this boot, the 6 s/30 s windows scale with the misread frequency — the runbook validates per-run (`listener_match` → `apr_allow` delta must be ≈6 s in kernel timestamps; `gate=start` → `apr_allow` with no listener must be ≈30 s). If probe/locator timing shifts so the listener arrives after the 30 s cap, the run degrades to a cap release (`reason=cap-30s`) — report it as such, do not claim listener-gated ordering.
- Throttle completeness: the keep-list is keyed to captured IPCRTR/APR lcids/rcids from `announce_create`. If the channel open order differs on this boot, the first IPCRTR/APR DATA could arrive before its `gate=armed` capture and be throttled as FastRPC (its `fifo_tx` suppressed after the first 200). Mitigation: control frames are always kept, `glink_tx_corr`/`intent_sel` are never throttled, and `listener_match` is logged independently of `fifo_tx` — the witness joins on txn/len even if one `fifo_tx` line is suppressed. Report any `fifo_throttle` gap overlapping the listener txn as a throttle caveat, not as a stall.
- -EAGAIN propagation: held APR callers see immediate -EAGAIN (no APR bytes, no wait) instead of E5D1's success-after-FIFO-write. Same failure class as the existing `qcom_glink_tx(wait=false)` no-space path, but drivers that give up permanently on first failure (rather than deferring) would stay down until the gate opens. That matches the intended stimulus (APR-quiet FIFO) and the +15/+20 s PDR retries still fire; it does not hang boot (no fstab/import/class change; zero new imports asserted offline).
- `fx3_e5d4_allow_logged` is a one-shot bool (first allowed APR only). A second gate cycle cannot occur (listener is latched, start is latched) — cosmetic only.
- If UP arrives but daemons still stall at vold/keystore/userdata, that is the pre-existing class-main ordering issue, isolated by this run, not scope for this image.
- E5D4 does not modify SSCTL/sysmon behavior, ADSP firmware, vendor audio DLKMs (896-vs-960 stays out of scope), or init supervision of the mapper.
- `qcom_glink_smem.ko` is built-in (not part of `qcom_glink.ko`); its `glink_smem` IPC head/tail log is captured opportunistically — `fifo_tx seq/avail/rpos` alone still decides the FIFO question.
