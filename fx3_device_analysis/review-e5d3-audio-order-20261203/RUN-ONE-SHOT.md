# E5D3 one-run runbook

Standing constraints: one reviewed temporary boot only; no flash, partition write, bootloader/vbmeta change or retry loop. Preserve first-run evidence and do not overwrite captures.

## Preconditions

1. Confirm the target is stock #155 PEDM00/OP4E5D, boot completed, bootloader unlocked, USB serial `7f95dee9`.
2. Confirm no active `STOP_ALL_TESTS` on the 8T host and that stock recovery is understood.
3. Copy exactly these names to the rooted OnePlus 8T host:
   - `/data/local/tmp/fx3-e5d3/E5D3-kona-audio-order.img`
   - `/data/local/tmp/fx3-e5d3/ALLOW_RUN`
   - `/data/local/tmp/fx3-e5d3/run-e5d3-8t.sh`
4. Image SHA-256 must be `a3f3dd49ff7c442481036bc181623e27ca73ab5395555e66464b1a0d501a45fe` (84586496 bytes); `ALLOW_RUN` must contain exactly that hash plus image name.

## Execute

```sh
sh /data/local/tmp/fx3-e5d3/run-e5d3-8t.sh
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
FX3E5D3 apr_core_hold
FX3E5D3 apr_core_allow
FX3E5BP apr_tx
FX3E5BP apr_rx
FX3E5BP q6core_rx
FX3E5BP q6core_probe
FX3E5BK q6core_retry
FX3E5BK LSM_retry
FX3E5BH q6core_get_state
FX3E5BH LSM service version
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
FX3E5C9 pdr_notifier_match
FX3E5C9 pdr_listener_send
FX3E5C9 pdr_listener_wait
FX3E5C9 pdr_listener_result
FX3E5C9 pdr_indication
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

- Baseline HELLO completion: `rx_done_raw ... iid=0` + `glink_rx_done_corr ... known=1` at ≈7.156 s.
- Unchanged epoch: every `fifo_tx` with `epoch=0`, no `fifo_reset`.
- ZERO APR writes before txn 0 outcome: no `FX3E5BP apr_tx` earlier than the `pdr_listener_wait ... txn=0` outcome line; `apr_core_hold` markers span [txn0 send, txn0 outcome]; `apr_core_allow` lands after the outcome.

Inconclusive-producer rule: any `apr_tx` before the txn0 outcome without a preceding `apr_core_hold`, or late locator pressure before the outcome, makes the run INCONCLUSIVE — record it and stop; M1/M2 do not decide.

Decision logic (see REPORT.md decision markers — verbatim):

- M1: rpos crosses NEW_SERVER + txn 0 with RX_DONE before APR DATA = QMI-first service works. New freeze exactly at first allowed APR frame favors APR-triggered stall: investigate APR announce/readiness ordering. Consumed listener + QMI timeout = SERVREG handling. Genuine UP + ispdup=1 = daemon INIT.
- M2: rpos frozen with APR DATA absent + listener queued = early APR unnecessary for stall; record new first unread command. Doorbell-vs-pump unresolved; next witness must be receiver-side IRQ/ISR-entry synced to AP submit; more FIFO writes cannot supply it.

Mapping to traces:

- `fifo_tx seq=A-B` advancing with derived `rpos` crossing NEW_SERVER/listener, plus `rx_done_raw`/`glink_rx_done_corr known=1` for the txn-0 iid before any `apr_tx`: QMI-first service works (M1) — the stall needed the early APR frame.
- `rpos` freezing exactly at the first allowed APR frame (`apr_tx` after `apr_core_allow`): APR-triggered stall favored (M1) — move to APR announce/readiness ordering.
- Consumed listener (RX_DONE) with `pdr_listener_wait ... origin=local_timeout` still firing: SERVREG handling (M1).
- `rpos` frozen, zero `apr_tx` before txn0 outcome, listener TX queued: early APR unnecessary (M2) — record the new first unread command; doorbell-vs-pump needs a receiver-side IRQ/ISR-entry witness synced to AP submit.
- `ssctl_match decision=accept` closes AP discovery; a subsequent failed/skipped peer event is a coordination candidate; a firmware hash/segment/PAS discrepancy is a loader candidate (timing correlations alone leave causality open).
- Valid remote UP (`state=0x1fffffff`) from `pdr_listener_result ... origin=remote` or `pdr_indication`, with `ispdup=1`: handoff to daemon bring-up (M2/M1) — then correlate audiopd INIT TX/RX and APR CORE RX. The 896-vs-960 `q6_pdr_dlkm` mismatch stays a separate rebuild.
