# E5D3 APR-hold ordering stimulus on the verified E5D1 base

Offline delivery only. No phone boot, reboot, flash, fastboot, partition write, commit or push was performed for this package.

## Deliverable

- Image: `E5D3-kona-audio-order.img`
- SHA-256: `a3f3dd49ff7c442481036bc181623e27ca73ab5395555e66464b1a0d501a45fe`
- Size: 84586496 bytes
- Base: review-e5d1-audio-fifo-20261203/ image E5D1-kona-audio-fifo.img SHA 1748aed485d0e453a2eae32e2cde5cd185123e6a7e482087a1dca5aa2fdd5fe7 (re-read from SHA256SUMS, never trusted from memory).
- Name: E5D3 (E5D2 is the display track).
- Authorization: `ALLOW_RUN` pins the image hash for one reviewed temporary boot of PEDM00/OP4E5D on USB `7f95dee9`.

## Context (Sol spec, read-only — not re-diagnosed)

E5D1 run1 proved rpos frozen at exactly 1480 = start of first unread frame = APR CORE 0x1292c bytes [1480,1520). APR OPEN ends at 1480. IPCRTR NEW_SERVER + all 3 listener TX sit BEHIND that APR frame in the shared FIFO. 146 intent records are an initial burst ending 7.168436s (30 IPCRTR + 116 APR): early DSP activity proven, sustained IRQ service unobserved. Verified from E5D1 run1/dmesg-mid.txt: 146 `intent_rx_raw` (30 cid=3 + 116 cid=6), last at 7.168436s; 155 `fifo_tx` with zero negative `mbox_rc`; 57 samples with rpos=1480 spanning 7.168–68.874s while seq advances 1480 → 3152; single `rx_done_raw` iid=0 (HELLO) at 7.156s; `glink_features` negotiated=1 intentless=0; txn0 sent 7.233003s → `pdr_listener_wait ... txn=0 ... origin=local_timeout` at 12.268294s (rc=-110).

Fork: (a) DSP RX pump/dispatch stall leads; (b) AP-to-DSP doorbell open (mbox result is local token, mbox_client_txdone called by AP itself; DSP ISR unobserved). A re-HELLO or extra QMI queued after the stall would sit behind the same unread frame and prove nothing — so the stimulus is ORDERING: put the existing QMI listener txn 0 ahead of the first APR CORE DATA.

E5D1 APR traffic (24 `FX3E5BP apr_tx`, all CORE ops 0x1290c/0x1292c/0x12905, send_rc=0) shows two early CORE producer classes, both funnelled through `q6core_query`: the T150 audio-driver version queries starting 7.168135s (op=0x1292c, the frozen head frame) and the T138 q6core diagnostic attempt-0 at 8.49/9.00s (rc=-110). Gating `q6core_query` itself therefore holds every early APR CORE write with one check.

## Exact change

E5D3 is a one-module ordering stimulus on the verified E5D1 base. Everything else frozen: APR channel open, intent advertisement active, carried trace behavior, mechanism (c) helper-spawn, 6 s start floor, +15/+20 s PDR retries, +130 s watchdog.

Only `q6core.ko` rebuilt (`src/q6core-e5d3.patch`, on the pinned E5BP lineage that is byte-identical to E5D1's q6core.ko). In pinned E5D1 `q6core_query` (review-e5bp-apr-wiretruth-20261203/work/module-build/q6core.c:134), return -EAGAIN BEFORE request setup or apr_send_pkt for the first 7 s after core diagnostic_start (existing jiffies clock):

- `if (time_before(jiffies, core->diagnostic_start + 7*HZ))` → `dev_info` `FX3E5D3 apr_core_hold op=%#x elapsed_ms=%u` (held opcode + elapsed since diagnostic_start), return -EAGAIN. Zero APR bytes written, zero wait taken, no `core->request`/`core->token` state touched.
- First query after expiry → `dev_info` `FX3E5D3 apr_core_allow op=%#x elapsed_ms=%u` (one-shot `fx3_e5d3_gate_opened` flag, set under the callers' `q6core_lock`), recording the actual opcode of the first allowed query.

Window covers txn 0's normal 5 s wait: diagnostic_start is q6core probe time (≈7.167 s device time in E5D1 run1), so the hold covers ≈[7.167, 14.167) s while txn 0 spans [7.233, 12.268] s. The existing +10 s CORE diagnostic (retry schedule, same file:231, offsets `{0,10,20,30,45,55,80}`) supplies the later APR challenge with the gate expired (attempt-1 ≈17.6 s in E5D1 timing; expected first allowed opcode 0x1290c GET_STATE — the allow marker records its actual opcode on the night).

Carried forward unchanged (byte-identical to E5D1 image): the 4 E5D1 trace modules `qcom_glink.ko` (E5D1 FIFO/doorbell + intent/completion), `pdr_interface.ko`, `qrtr.ko`, `qcom_sysmon.ko`, plus reused `frpc-adsprpc.ko` + `qrtr-smd.ko`. E5BP token_zero wire contract and E5BK/E5BH diagnostic logging kept.

## Byte-difference summary vs E5D1

Verified by `pack.py` CPIO readback and summarized in `payload-readback.txt`:

- boot-v2 header: only the ramdisk-size field differs;
- kernel Image: byte-identical, SHA-256 `94c4cc162a5891b9a116fdfd3e1af230874e5a6faccf829ff9ba0c6143ef53`;
- DTB: byte-identical, SHA-256 `8292b299af0fc5a8460f2b665080213cda40636b8bbab1199785518cef41b3d0`;
- boot command fields: byte-identical; no bootconfig footer;
- uncompressed CPIO records: 123 -> 123;
- changed members: exactly `lib/modules/5.15/q6core.ko`;
- added/removed members: none (`fstab.qcom` byte-identical to E5D1/E5C9/E5C4, 11,129 bytes; helper byte-identical to E5C4);
- all other 97 module payloads, module metadata/order and every other pre-existing CPIO record are byte-identical;
- represented modversion CRC entries unchanged in kind (no import added or removed in the rebuilt module).

## Offline gates

`python3 pack.py` completed and `offline-gate.txt` reports `RESULT PASS` plus module audit and the two image self-checks (same gate family as E5D1, review-e5d1-audio-fifo-20261203/offline-gate.txt:1):

- ramdisk modules 98; `modules.load` entries 98;
- export collisions: 0; built-in/module-name collisions: 0;
- `this_module` size or vermagic mismatch: 0;
- `__versions__` entries: `crc_mismatch=0`, `unresolved=0`;
- unresolved undefined symbols, missing dependency closure providers and load-order errors: 0;
- unknown module options: 0.
- Provenance (build.sh): the pinned E5BP q6core sources WITHOUT the E5D3 delta reproduce the E5D1 base q6core.ko behavior exactly (same modinfo/exports/imports/CRCs, E5BP+E5BK+E5BH markers, no E5D3 marker); the E5D1 ramdisk q6core.ko is byte-identical to the pinned E5BP modules/q6core.ko.
- Module audit (pack.py): `q6core.ko` differs from E5D1 ONLY by the documented hold/allow tracing (imports/exports/CRC maps identical, pinned + E5D3 markers present); carried 4 E5D1 trace modules + 2 reused binaries byte-identical to E5D1.
- CHECK (a) PASS: `fstab.qcom` byte-identical to E5D1; zero non-block `first_stage_mount` sources; E5BY bind pattern absent.
- CHECK (b) PASS: helper byte-identical to reviewed E5D1 (=E5C4, mechanism (c) kept); post-switch resolution proof retained.

`verify.sh` additionally checks the manifest, `ALLOW_RUN` hash, shell syntax/shellcheck, and independently reopens the published image through `pack.py --verify`.

Build/pack provenance: `build.sh` verifies E5D1 base hash, the pinned E5BP q6core lineage and E5D1 carried inputs, reproduces E5D1 q6core.ko behavior (provenance assert), then applies only the E5D3 delta and rebuilds with the pinned clang-r450784e toolchain. `pack.py` is the exact script that generated this image. `verify.sh` is the exact verifier.

## One-run command

Review `ALLOW_RUN`, stock #155 recovery and `STOP_ALL_TESTS` first. Stage the image and script on the rooted OnePlus 8T host at `/data/local/tmp/fx3-e5d3/` with the same names, then execute:

```sh
sh /data/local/tmp/fx3-e5d3/run-e5d3-8t.sh
```

The runner refuses a second attempt for the same image hash. It performs the stock identity check, one `fastboot boot`, timed captures and stock recovery. `result.code=0` certifies only the harness live-and-return checks, not audio success.

## Expected runtime markers and stimulus validation

Capture the raw ring at first ADB and again around 65 and 90 s device uptime with the candidate boot ID (daemon windows at device 10/20/30/45/65/90 s; host snapshots at 38/65/90/116 s; dmesg-follow to 126 s host).

Stimulus validation from the FIFO trace (all three must hold):

1. Baseline HELLO completion: `FX3E5D1 rx_done_raw ... iid=0` plus decoded `FX3E5C9 glink_rx_done_corr ... known=1` at ≈7.156 s — proves the completion reporting path still works on this run.
2. Unchanged epoch: every `FX3E5D1 fifo_tx` carries `epoch=0` with no `FX3E5D1 fifo_reset` — the FIFO was not reset, so seq/rpos comparisons against E5D1 remain valid.
3. ZERO APR DATA writes before txn 0 replies or hits its original timeout: zero `FX3E5BP apr_tx` lines with a timestamp earlier than the `FX3E5C9 pdr_listener_wait ... txn=0` outcome line (≈12.27 s in E5D1 timing). The hold markers (`FX3E5D3 apr_core_hold op=... elapsed_ms=...`) must cover the whole [txn0 send, txn0 outcome] interval, and the `FX3E5D3 apr_core_allow` marker must land after txn0's outcome (expected ≈ attempt-1, actual opcode recorded).

Inconclusive-producer rule (state-then-stop, do not reinterpret): another early APR producer (any `FX3E5BP apr_tx` before the txn0 outcome that is not a held CORE query — e.g. a non-CORE opcode, or any APR write with no preceding `apr_core_hold`) or a late locator (pd-mapper locator/lookup driving new APR/QRTR pressure before the txn0 outcome) makes the run INCONCLUSIVE for ordering: the first-APR-frame premise is confounded and M1/M2 below do not decide.

Gate proof: `FX3E5D3 apr_core_hold` lines with rising elapsed_ms (new stimulus running); `FX3E5BH q6core_probe` and `FX3E5BK q6core_retry ... rc=-11` (held queries surface as -EAGAIN in the existing retry log); `FX3E5D3 apr_core_allow op=0x...` (first post-gate opcode, expected 0x1290c from the +10 s diagnostic); `FX3E5D1 glink trace gate=fifo+intent` + `FX3E5C9 glink trace gate=txn` (carried E5D1 tracing running).

## Decision markers

M1: rpos crosses NEW_SERVER + txn 0 with RX_DONE before APR DATA = QMI-first service works. New freeze exactly at first allowed APR frame favors APR-triggered stall: investigate APR announce/readiness ordering. Consumed listener + QMI timeout = SERVREG handling. Genuine UP + ispdup=1 = daemon INIT.
M2: rpos frozen with APR DATA absent + listener queued = early APR unnecessary for stall; record new first unread command. Doorbell-vs-pump unresolved; next witness must be receiver-side IRQ/ISR-entry synced to AP submit; more FIFO writes cannot supply it.

| Observation | Verdict |
|---|---|
| `fifo_tx seq` advances and derived `rpos` crosses the NEW_SERVER frame and txn 0 with `rx_done_raw` + `glink_rx_done_corr known=1` for iid of txn 0, all before the first `apr_tx` | M1 first clause — QMI-first service works on an APR-quiet FIFO; stall needed the early APR frame |
| `rpos` advances past listener TX but freezes exactly at the first allowed APR frame (`apr_tx` after `apr_core_allow`), with no further completions | M1 second clause — APR-triggered stall favored; move to APR announce/readiness ordering (who sends READY, who pulls first) |
| Listener consumed (RX_DONE) yet `pdr_listener_wait ... origin=local_timeout` still fires for the txn | M1 third clause — SERVREG handling (completion delivered, QMI layer never answered) |
| Valid remote UP (`state=0x1fffffff`) with `ispdup=1` | M1 fourth clause — handoff to daemon bring-up (audiopd INIT then APR CORE RX) |
| `rpos` frozen, zero `apr_tx` before txn0 outcome, listener TX queued behind the OLD unread position (HELLO point), hold markers cover the window | M2 first clause — early APR unnecessary for the stall; record the new first unread command/position |
| Any outcome under M2 | M2 second clause — doorbell-vs-pump stays unresolved; the next witness must be receiver-side IRQ/ISR-entry synced to the AP submit; more FIFO writes cannot supply it (no re-HELLO / extra-QMI retest) |

## Risks and blockers

- Hold-window timing: the 7 s gate is relative to `diagnostic_start` (q6core probe, ≈7.167 s in E5D1 run1), not to an absolute boot clock. Coverage of txn 0's 5 s wait (≈[7.233, 12.268] s) depends on the probe→APR-OPEN→txn0 ordering repeating as in E5D1. The runbook validates this per-run: `apr_core_hold` elapsed_ms must span the whole [txn0 send, txn0 outcome] interval. If probe timing shifts so the gate expires before txn0's outcome, the run degrades to a partial hold — report it as such, do not claim ordering.
- Inconclusive-producer rule: any `apr_tx` before the txn0 outcome that is not a held CORE query, or late locator pressure (pd-mapper/lookup) before the outcome, makes the run inconclusive — the first-APR-frame premise is confounded. This is a stop rule, not a retest trigger.
- -EAGAIN propagation: held callers (T150 audio-driver version queries, T138 diagnostic) see an immediate -EAGAIN (rc=-11 in `FX3E5BK q6core_retry`) instead of E5D1's -ETIMEDOUT after a 250 ms APR wait. Same failure class, no APR bytes, no wait — but drivers that give up permanently on first failure (rather than deferring) would stay down until the +10/+20 s retries. That matches the intended stimulus (APR-quiet FIFO) and the +15/+20 s PDR retries still fire; it does not hang boot (no fstab/import/class change; zero new imports asserted offline).
- `fx3_e5d3_gate_opened` relies on all `q6core_query` callers holding `q6core_lock` (true for `q6core_read_service`, `q6core_get_state`, `q6core_diagnostic` — the only callers; asserted in the code comment). A future caller without the lock would risk a doubled allow marker (cosmetic only; the gate itself is a pure jiffies comparison).
- If UP arrives but daemons still stall at vold/keystore/userdata, that is the pre-existing class-main ordering issue, isolated by this run, not scope for this image.
- E5D3 does not modify SSCTL/sysmon behavior, ADSP firmware, vendor audio DLKMs (896-vs-960 stays out of scope), or init supervision of the mapper.
- `qcom_glink_smem.ko` is built-in; its `glink_smem` IPC head/tail log is captured opportunistically — `fifo_tx seq/avail/rpos` alone still decides M1/M2.
