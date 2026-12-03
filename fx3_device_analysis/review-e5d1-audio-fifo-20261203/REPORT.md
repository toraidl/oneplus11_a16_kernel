# E5D1 Find X3 passive GLINK FIFO/doorbell trace image

Offline delivery only. No phone boot, reboot, flash, fastboot, partition write, commit or push was performed for this package.

## Deliverable

- Image: `E5D1-kona-audio-fifo.img`
- SHA-256: `1748aed485d0e453a2eae32e2cde5cd185123e6a7e482087a1dca5aa2fdd5fe7`
- Size: 84578304 bytes
- Base: review-e5c9-audio-txn-20261203/ image E5C9-kona-audio-txn.img SHA 97ae2aebc7bdaa1d8a1b7b5bfbfe93d3b15b2b57b9135ce44215cd7984d4aca0 (re-read from SHA256SUMS, never trusted from memory)
- Name: E5D1 (E5D0 is the GPU track; no collision).
- Authorization: `ALLOW_RUN` pins the image hash for one reviewed temporary boot of PEDM00/OP4E5D on USB `7f95dee9`.

## Context (Sol spec, read-only — not re-diagnosed)

Base E5C9 (`97ae2aeb…`): AP side fully proven (SSCTL accept adsp inst=20, notifier match=1, three listener sends txn=0/1/2 iid=1/2/3 fifo_rc=0) but remote consumption zero — the only `glink_rx_done_corr` in 73 s is the HELLO (iid=0); three addressed 64-byte listener frames never get RX_DONE; three waits all local_timeout DOWN; zero listener_result/indication/ingress. Boundary is addressed delivery or remote consumption (HELLO RX_DONE proves reporting path works).

Sol refinement: failure is BEFORE first QMI 0x20. The 52-byte QRTR NEW_SERVER at 6.801220s reused DSP intent riid=0 that ACKed the HELLO at 6.713480s, and also got no RX_DONE. So QMI-0x20-specific is lowest priority. Ranked: (1) post-HELLO FIFO drain or doorbell stall — fifo_rc=0 covers AP write only, qcom_glink_tx discards mailbox result, DSP servicing unverified; (2) DSP wait or stalled dispatch with channel open (read pointer may advance, completion absent); (3) intent scope — simple starvation RULED OUT (AP advertised 10 local RX intents by 6.713809s; listeners used DSP-advertised riid 1/2/3 with capacity); remote credit recycling still worth tracing; (4) QMI-specific lowest. APR stays separate (RX intents late ~9s, after early TX; IPCRTR intents done 6.713809s before 6.801683s listener TX). Refs: run1/dmesg-mid.txt HELLO+ACK, NEW_SERVER+txn0, local adv, APR; qcom_glink_native.c TX path; qcom_glink_smem.c free-space calc; E5C9 offline-gate.txt.

## Exact change

E5D1 is a one-module passive trace delta on the verified E5C9 base. Mechanism (c) helper-spawn, the mount-gated 6 s start floor, both +15/+20 s retries and the +130 s watchdog are retained. Zero stimulus, timing, firmware, config change. Zero fstab, vendor, system, helper, Image, DTB, command-line or rc-overlay change. Payload change is limited to ONE existing module — zero new imports, zero export/CRC drift (asserted in `build.sh` and `pack.py`):

Only `qcom_glink.ko` (`src/qcom_glink_native-e5d1.patch`, on top of the E5C7+E5C9 stack, scoped to lpass in `qcom_glink_native.c`):

(a) FIFO position + doorbell (all lpass channels sharing the FIFO, under `tx_lock`, incl `READ_NOTIF`):
- New `FX3E5D1 fifo_tx edge=lpass cmd/cid/p2/hlen/dlen/alen/seq/avail_b/avail_a/fifo_len/rpos/mbox_rc/epoch` on EVERY lpass TX FIFO write: `qcom_glink_tx` (all commands incl `TX_DATA`/`TX_DATA_CONT`/`INTENT`/`OPEN`/`VERSION`) and `qcom_glink_send_read_notify`. `avail_before` sampled immediately before `tx_pipe->write`, `avail_after` immediately after, then `mbox_send_message` return captured (`mbox_rc`) before `mbox_client_txdone`. `alen = ALIGN(hlen+dlen, 8)` matches SMEM 8-byte alignment. `seq` is the cumulative lpass TX byte interval (`seq0-seq1`). For positive `avail_after`, remote read pos derived as `rpos = seq1 - (fifo_len - 16 - avail_after)`. Zero `avail_after` is ambiguous (full vs transient) — logged as `rpos=ambiguous` with the reset epoch kept distinct. `fifo_reset` bumps `epoch` in `qcom_glink_pipe_reset` (`FX3E5D1 fifo_reset edge=lpass epoch=N`).
- `p2` carries the intent ID for `TX_DATA`/`TX_DATA_CONT` (param2 = iid) and the relevant param for control commands; `cid` is param1. Negative `mbox_rc` = submission failure (doorbell not accepted); accepted `mbox_rc` with advancing `seq`/`rpos` = doorbell/DSP-drain open; `seq` advancing while `rpos` stalls before NEW_SERVER/listener = unread FIFO boundary.
- Head/tail corroboration: `qcom_glink_smem.c` already emits `GLINK_SMEM_INFO("TX: remote-pid head tail")` on every TX write via the `glink_smem` IPC log context; E5D1 does not modify the built-in smem driver (out of `qcom_glink.ko` scope) — capture `/sys/kernel/debug/ipc_logging/glink_smem/log` (when accessible) alongside `fifo_tx` for head/tail corroboration.
(b) intent + completion (IPCRTR-gated except raw paths which are edge-gated):
- `FX3E5D1 intent_rx_raw edge=lpass cid/count/avail` before CID lookup in `qcom_glink_handle_intent`; then per-DSP-intent `FX3E5D1 intent_dsp ch=IPCRTR cid/iid/size/insert_rc` (ID, size, `idr_alloc` insertion result) for IPCRTR.
- `FX3E5D1 intent_sel ch=IPCRTR lcid/rcid/len/iid/intent_size/reuse` in `__qcom_glink_send` after best-fit selection (smallest sufficient DSP-advertised `riid`), incl intentless fallback branch. Uses existing traffic through final retry; zero new intent requests.
- `FX3E5D1 rx_done_raw edge=lpass cid/iid/reuse` at entry to `qcom_glink_handle_rx_done` BEFORE CID lookup, plus the existing decoded `FX3E5C9 glink_rx_done_corr ch/lcid/rcid/iid/reuse/known` after lookup (kept).
- `FX3E5D1 glink_features edge=lpass dir=rx|rx_ack ver/remote_feat/negotiated/intentless` in `qcom_glink_receive_version` / `receive_version_ack` after `features &=` negotiation (existing version handshake traffic only).
- New build marker `FX3E5D1 glink trace gate=fifo+intent lpass lcid/rcid` beside the kept `FX3E5C9 glink trace gate=txn` marker in `qcom_glink_announce_create` proves the new build running.

Carried forward unchanged (byte-identical to E5C9 image): `pdr_interface.ko` (E5C7 retry + E5C9 listener/match/result/indication), `qrtr.ko` (E5C7 ns + E5C9 ingress/route), `qcom_sysmon.ko` (E5C9 SSCTL/peer-event), plus `frpc-adsprpc.ko` + `qrtr-smd.ko` (E5BV reuse). All four E5C9 trace modules' behavior retained; E5D1 markers exist ONLY in `qcom_glink.ko` (asserted).

All added lines are `pr_info` on paths that already log (same lpass/IPCRTR gating philosophy as E5C9) plus `tx_pipe->avail` sampling under the held `tx_lock` and the already-required `mbox_send_message` return capture. Zero new GLINK/QMI transactions, zero waits, zero intent allocation change.

## Byte-difference summary vs E5C9

Verified by `pack.py` CPIO readback and summarized in `payload-readback.txt`:

- boot-v2 header: only the ramdisk-size field differs;
- kernel Image: byte-identical, SHA-256 `94c4cc162a5891b9a116fdf3e1af230874e5a6caccf829ff9ba0c6143ef53`;
- DTB: byte-identical, SHA-256 `8292b299af0fc5a8460f2b88436b8bbab1199785518cef1a3d0`;
- boot command fields: byte-identical; no bootconfig footer;
- uncompressed CPIO records: 123 -> 123;
- changed members: exactly `lib/modules/5.15/qcom_glink.ko`;
- added/removed members: none (`fstab.qcom` byte-identical to E5C9/E5C4, 11,129 bytes; helper byte-identical to E5C4);
- all other 97 module payloads, module metadata/order and every other pre-existing CPIO record are byte-identical;
- represented modversion CRC entries unchanged in kind (no import added or removed in the rebuilt module).

## Offline gates

`python3 pack.py` completed and `offline-gate.txt` reports `RESULT PASS` plus module audit and the two image self-checks:

- vmlinux exports 8,638; CRC entries 13,717;
- ramdisk modules 98; `modules.load` entries 98;
- export collisions: 0; built-in/module-name collisions: 0;
- `this_module` size or vermagic mismatch: 0;
- `__versions` entries: `crc_mismatch=0`, `unresolved=0`;
- unresolved undefined symbols, missing dependency closure providers and load-order errors: 0;
- unknown module options: 0.
- Provenance (build.sh): the pristine tree WITHOUT any deltas reproduces E5BV `qcom_glink.ko`, `pdr_interface.ko`, `frpc-adsprpc.ko` with identical modinfo (minus intree/scmversion)/exports/imports/CRC maps; the E5C7+E5C9 intermediate reproduces reviewed E5C9 `qcom_glink.ko` behavior exactly (same modinfo/exports/imports/CRCs, E5C7+E5C9 markers, no E5D1 marker).
- Module audit (pack.py): `qcom_glink.ko` differs from E5C9 ONLY by the documented tracing additions (imports/exports/CRC maps identical, E5C7+E5C9+E5D1 markers present); carried `pdr_interface.ko`/`qrtr.ko`/`qcom_sysmon.ko` + reused `frpc-adsprpc.ko`/`qrtr-smd.ko` byte-identical to E5C9.
- CHECK (a) PASS: `fstab.qcom` byte-identical to E5C9; zero non-block `first_stage_mount` sources; E5BY bind pattern absent.
- CHECK (b) PASS: helper byte-identical to reviewed E5C4 (mechanism (c) kept); post-switch resolution proof retained (switch_root → pid1_chroot → 1/root/system/bin/init → E5C4 on-device spawn+locator+lookup).

`verify.sh` additionally checks the manifest, `ALLOW_RUN` hash, shell syntax/shellcheck, and independently reopens the published image through `pack.py --verify`.

Build/pack provenance: `build.sh` verifies E5C9 base hash, the 5 carried/reused E5C9 binaries and pinned kernel sources, reproduces E5BV module behavior (provenance assert) and the E5C9 intermediate (assert), then applies only the E5D1 delta and rebuilds with the pinned clang-r450784e toolchain. `pack.py` is the exact script that generated this image. `verify.sh` is the exact verifier.

## One-run command

Review `ALLOW_RUN`, stock #155 recovery and `STOP_ALL_TESTS` first. Stage the image and script on the rooted OnePlus 8T host at `/data/local/tmp/fx3-e5d1/` with the same names, then execute:

```sh
sh /data/local/tmp/fx3-e5d1/run-e5d1-8t.sh
```

The runner refuses a second attempt for the same image hash. It performs the stock identity check, one `fastboot boot`, timed captures and stock recovery. `result.code=0` certifies only the harness live-and-return checks, not audio success.

## Expected runtime markers

Capture the raw ring at first ADB and again around 65 and 90 s device uptime with the candidate boot ID (daemon windows at device 10/20/30/45/65/90 s; host snapshots at 38/65/90/116 s; dmesg-follow to 126 s host). Logging is bounded to lpass traffic (FIFO all channels; intent/completion IPCRTR-gated; features edge-gated) to avoid timing perturbation. Use raw kernel timestamps and the candidate boot ID:

1. Gate proof: `FX3E5D1 glink trace gate=fifo+intent lpass` (new build running); helper `FX3E5C4 pd_mapper spawn`, locator `node=1`, locate `instance=74 rc=0`, E5C7 `pdr_retry armed/fire/pass/state` (E5C4/E5C7/E5C9 behavior kept); `FX3E5D1 glink_features ... negotiated=... intentless=0` (version handshake).
2. FIFO/doorbell: `FX3E5D1 fifo_tx edge=lpass cmd=9 cid=... p2=<iid> alen=... seq=A-B avail_b/avail_a/fifo_len/rpos/mbox_rc/epoch` for every lpass TX incl READ_NOTIF (cmd=13); `mbox_rc<0` = submission failure; `rpos` advancing = drain open; `rpos=ambiguous` only when `avail_a==0` (epoch distinguishes resets). Join by `seq`/`rpos` + existing `FX3E5C9 glink_tx_corr ch=IPCRTR ... fifo_rc=0`.
3. Intent: `FX3E5D1 intent_rx_raw` + `FX3E5D1 intent_dsp ch=IPCRTR ... insert_rc=0` (DSP intents arrive, insertion ok); `FX3E5D1 intent_sel ch=IPCRTR ... iid=<selected> intent_size=...` at each listener TX (riid 1/2/3 expected with capacity).
4. Completion: `FX3E5D1 rx_done_raw edge=lpass cid=... iid=... reuse=...` before lookup + `FX3E5C9 glink_rx_done_corr ... known=1` after (HELLO iid=0 proves path; listener iid=1/2/3 absent = remote consumption gap).
5. PDR/QRTR (carried E5C9): `FX3E5C9 qrtr_data_ingress ... msg=0x20` / `msg=0x22` + `FX3E5C9 qrtr_data_route result=...`; `FX3E5C9 pdr_listener_send ... txn=` / `...wait ... origin=local_timeout` / `...result ... origin=remote`; `FX3E5C9 ssctl_match decision=accept`.
6. Downstream (only if UP arrives): valid remote UP state `0x1fffffff` with `ispdup=1`; then audiopd INIT TX/RX and APR CORE RX.

## Decision markers

M1: write advances, read stalls before NEW_SERVER/listener = unread FIFO boundary. Negative mailbox = submission failure. Accepted = doorbell/DSP drain open.
M2: read crosses listener, valid intent, no raw completion = DSP completion/dispatch focus.
M3: raw completion w/o decoded correlation = AP lookup; matched completion w/o QMI reply = DSP QRTR/QMI.
M4: valid remote UP + ispdup=1 = daemon INIT + APR CORE RX.

| Observation | Verdict |
|---|---|
| `fifo_tx seq` advances but derived `rpos` stalls before NEW_SERVER/listener; `avail_a` drains to 0 and stays | Unread FIFO boundary (M1 first half) — AP writes queued, remote not draining |
| `fifo_tx mbox_rc` negative | Submission failure (M1 second clause) — mailbox/doorbell not accepted, not DSP drain |
| `fifo_tx mbox_rc` accepted (0) and `rpos` advances across listener TX | Doorbell/DSP drain open (M1 third clause) — move to M2/M3 |
| `rpos` crosses listener TX, `intent_dsp`/`intent_sel` show valid intent, no `rx_done_raw` for that iid | DSP completion/dispatch focus (M2) — FIFO delivered, remote never completed |
| `rx_done_raw` present for listener iid but no `glink_rx_done_corr known=1` for same cid/iid | AP lookup (M3 first half) — raw arrived, CID/intent lookup failed |
| `glink_rx_done_corr known=1` matched for listener iid but no `qrtr_data_ingress msg=0x20` response / `msg=0x22` for the txn | DSP QRTR/QMI (M3 second half) — completion delivered, DSP never answered |
| Valid remote UP (`state=0x1fffffff`) from `pdr_listener_result origin=remote` or `pdr_indication` with `ispdup=1` | Handoff to daemon bring-up (M4) — then correlate audiopd INIT TX/RX and APR CORE RX |
| SSCTL `ssctl_match decision=accept` closes AP discovery | AP discovery done; move down M1→M4 in order |
| HELLO `rx_done_corr iid=0 known=1` only (E5C9 baseline) with zero listener `rx_done_raw` | M1/M2 boundary — confirms reporting path works, consumption is the gap |

The known 896-vs-960 `q6_pdr_dlkm` ABI mismatch stays out of scope until locator/PDR is green (separate rebuild).

## Risks and blockers

- Added lines are `pr_info` on paths that already log (same lpass/IPCRTR gating as E5C9) plus `tx_pipe->avail` sampling under the already-held `tx_lock` and capture of the already-required `mbox_send_message` return. Log volume grows modestly on lpass in the 6–60 s window (one `fifo_tx` per TX incl control frames, plus intent/feature/raw lines on existing traffic); the 8 MiB log buffer and ratelimited IRQ line are retained, and E5C9 fit comfortably — logging-induced timing change is bounded to the named traffic. `avail` sampling is a head/tail MMIO read under lock, no wait, no allocation in the TX hot path (except the existing `pr_info` formatting).
- `fx3_e5d1_tx_seq`/`epoch` are module-global counters for the single lpass edge (the only edge gated); no struct layout change, no ABI drift (asserted). `rpos` derivation assumes the smem `avail = fifo_len - used - 16` reserve accounting (`FIFO_FULL_RESERVE 8 + TX_BLOCKED_CMD_RESERVE 8`); if a future pipe backend changes reserves, `rpos` degrades to monotonic `seq` comparison only — `seq` itself remains valid. Zero-avail ambiguity is explicitly logged, never inferred.
- PDR retry (+15/+20 s) adds at most two extra 5 s QMI txns on the single-thread PDR notifier workqueue (kept from E5C7); a wedged txn delays (not deadlocks) the queue, and the timer is cancelled synchronously in release. Sysmon adds zero transactions and zero waits. No boot-hang path is introduced (no fstab/import/class change; no new imports that could fail to resolve — asserted offline).
- If UP arrives but daemons still stall at vold/keystore/userdata, that is the pre-existing class-main ordering issue, isolated by this run, not scope for this image.
- E5D1 does not modify SSCTL/sysmon behavior, ADSP firmware, vendor audio DLKMs (896-vs-960 stays out of scope), or init supervision of the mapper (`init.svc.vendor.pd_mapper` stays empty by design).
- `qcom_glink_smem.ko` is built-in (not part of `qcom_glink.ko`); its `glink_smem` IPC head/tail log is captured opportunistically — if debugfs IPC logging is unavailable on the candidate, `fifo_tx seq/avail/rpos` alone still decides M1.
