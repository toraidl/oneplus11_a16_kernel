# E5D4 one-run runbook

Standing constraints: one reviewed temporary boot only; no flash, partition write, bootloader/vbmeta change or retry loop. Preserve first-run evidence and do not overwrite captures.

## Preconditions

1. Confirm the target is stock #155 PEDM00/OP4E5D, boot completed, bootloader unlocked, USB serial `7f95dee9`.
2. Confirm no active `STOP_ALL_TESTS` on the 8T host and that stock recovery is understood.
3. Copy exactly these names to the rooted OnePlus 8T host:
   - `/data/local/tmp/fx3-e5d4/E5D4-kona-audio-glinkhold.img`
   - `/data/local/tmp/fx3-e5d4/ALLOW_RUN`
   - `/data/local/tmp/fx3-e5d4/run-e5d4-8t.sh`
4. Image SHA-256 must be `bd3a90ce47cdd36ac0888ce1729f29e8839c627cd38d9f590a8b58e751c57cad` (84598784 bytes); `ALLOW_RUN` must contain exactly that hash plus image name.

## Execute

```sh
sh /data/local/tmp/fx3-e5d4/run-e5d4-8t.sh
```

Do not rerun after a failed or partial attempt: the runner creates an attempt directory keyed by the image hash and intentionally refuses a second attempt. Collect the printed `run-…` evidence directory back to the host workspace before analysis.

## Minimum evidence to preserve

- `run.log`, `result.code`, all identity files, `fastboot-boot.txt`;
- raw `dmesg` snapshots/follow capture and logcat — capture the raw ring
  at first ADB and again around 65 and 90 s device uptime (daemon windows
  at device 10/20/30/45/65/90 s carry the candidate boot ID; host
  snapshots at 38/65/90/116 s);
- all `daemon-*/init-state.txt`, `ps.txt`, FastRPC fd captures and service properties;
- helper `/dev/fx3-e5bq-diag.txt` snapshots;
- pstore/reserve5 captures and stock-return identity.
- `glink_smem` IPC log (`/sys/kernel/debug/ipc_logging/glink_smem/log` when accessible) for TX head/tail corroboration.

## Required extraction after the run

Search raw kernel log, helper diag sink, and logcat for:

```text
FX3E5D4 glink_hold gate=start
FX3E5D4 glink_hold gate=armed
FX3E5D4 listener_match
FX3E5D4 apr_hold
FX3E5D4 apr_allow
FX3E5D4 fifo_throttle
FX3E5D4 rxd_throttle
FX3E5D4 adsprpc_throttle
FX3E5D1 glink trace gate=fifo+intent lpass
FX3E5D1 fifo_tx
FX3E5D1 fifo_reset
FX3E5D1 intent_rx_raw
FX3E5D1 intent_dsp
FX3E5D1 intent_sel
FX3E5D1 rx_done_raw
FX3E5D1 glink_features
FX3E5C9 glink trace gate=txn corr=tx+iid+rx_done
FX3E5C9 glink_tx_corr
FX3E5C9 glink_rx_done_corr
FX3E5C9 qrtr_data_ingress
FX3E5C9 qrtr_data_route
FX3E5C9 pdr_listener_send
FX3E5C9 pdr_listener_wait
FX3E5C9 pdr_listener_result
FX3E5C9 pdr_indication
FX3E5C9 pdr_notifier_match
FX3E5C9 ssctl_new_server
FX3E5C9 ssctl_match
FX3E5C9 sysmon_lookup_add
FX3E5C9 sysmon_notify_skip
FX3E5C9 sysmon_notify_attempt
FX3E5C9 sysmon_send_event
FX3E5C7 glink trace gate=apr_audio_svc+IPCRTR
FX3E5C7 qrtr_ns new_server
FX3E5C7 qrtr_ns del_server
FX3E5C7 pdr_retry armed
FX3E5C7 pdr_retry fire
FX3E5C7 pdr_retry pass
FX3E5C7 pdr_retry state
FX3E5BV glink_tx_data
FX3E5BV glink_rx_done
FX3E5BV pg_tx
FX3E5BV pg_rx
FX3E5BV pg_wait_enter
FX3E5BV pg_wait_done
FX3E5BV pdr_gate
FX3E5BV pdr_state
FX3E5BQ attach_done
FX3E5BQ init_enter
FX3E5BQ init_done
FX3E5BQ channel_open_enter
FX3E5BQ channel_open_done
FX3E5BQ dev_open
FX3E5BQ session_alloc
FX3E5BP apr_tx
FX3E5BP apr_rx
Parsing file /init.qcom.rc
init.svc.vendor.pd_mapper
pd-mapper
pd_mapper
NEW_SERVER|new_server|service.locator
0x40
pdr_locator_server
pdr_locate
avs/audio|tms/servreg
msm/adsp/audio_pd|msm/adsp/sensor_pd
pdr_notifier|fastrpc_pdr_notifier_cb
ispdup
glink_rx_done|glink_rx_data|glink_rx_drop|glink_intent_tx
QRTR|qrtr|QCSI|qcsi|servreg
ssctl
avc:  denied
linker|ld\.so|CANNOT LINK EXECUTABLE
```

Stimulus validation (see REPORT.md — all three must hold):

- Baseline HELLO completion: `rx_done_raw ... iid=0` + `glink_rx_done_corr ... known=1` — proves the completion reporting path still works on this run.
- Hold engaged: `apr_hold` lines with rising `hold=` spanning the whole [listener send, listener outcome] interval; `listener_match txn=N` present; `apr_allow reason=...` lands after the outcome.
- ZERO APR DATA writes before the terminal event: no `FX3E5BP apr_tx` (and no `fifo_tx ... cid=<apr_lcid>` DATA) earlier than the `pdr_listener_wait ... txn=N` outcome line.

Inconclusive-producer rule: any `apr_tx` before the txn outcome without a preceding `apr_hold`, or late locator pressure (pd-mapper/lookup driving new APR/QRTR) before the outcome, makes the run INCONCLUSIVE — record it and stop; the table below does not decide.

Decision logic (see REPORT.md decision markers — verbatim):

- Require valid witness: HELLO completion + locator + notifier match + hold_count>0 + actual listener FIFO write + reply or original timeout, with ZERO APR DATA before terminal event. Listener never queues => report first missing stage.
- Listener queues + rpos stalls while APR held => early APR unnecessary for stall.
- Listener consumed + first allowed APR write becomes new unread head => APR ordering leading trigger.

Mapping to traces:

- `fifo_tx seq=A-B` advancing with derived `rpos` crossing NEW_SERVER/listener (`listener_match txn=N` + `glink_tx_corr ch=IPCRTR ... len=64`), plus `rx_done_raw`/`glink_rx_done_corr known=1` for the listener iid before any `apr_tx`/`apr_allow`: QMI-first service works on an APR-quiet FIFO — the stall needed the early APR frame.
- Consumed listener (RX_DONE) with `pdr_listener_wait ... origin=local_timeout` still firing: SERVREG handling.
- `rpos` frozen, zero `apr_tx` before txn outcome, listener TX queued (`listener_match` + IPCRTR `fifo_tx`) with `apr_hold` covering the window: early APR unnecessary — record the new first unread command; doorbell-vs-pump needs a receiver-side IRQ/ISR-entry witness synced to AP submit.
- `rpos` freezing exactly at the first allowed APR frame (`apr_tx` after `apr_allow reason=...`): APR ordering leading trigger — move to APR announce/readiness ordering.
- `ssctl_match decision=accept` closes AP discovery; a subsequent failed/skipped peer event is a coordination candidate; a firmware hash/segment/PAS discrepancy is a loader candidate (timing correlations alone leave causality open).
- Valid remote UP (`state=0x1fffffff`) from `pdr_listener_result ... origin=remote` or `pdr_indication`, with `ispdup=1`: handoff to daemon bring-up — then correlate audiopd INIT TX/RX and APR CORE RX. The 896-vs-960 `q6_pdr_dlkm` mismatch stays a separate rebuild.
- No `listener_match` by the 30 s cap (`apr_allow reason=cap-30s-no-listener`): missing/late locator — report as the first missing stage.
