# E5D1 one-run runbook

Standing constraints: one reviewed temporary boot only; no flash, partition write, bootloader/vbmeta change or retry loop. Preserve first-run evidence and do not overwrite captures.

## Preconditions

1. Confirm the target is stock #155 PEDM00/OP4E5D, boot completed, bootloader unlocked, USB serial `7f95dee9`.
2. Confirm no active `STOP_ALL_TESTS` on the 8T host and that stock recovery is understood.
3. Copy exactly these names to the rooted OnePlus 8T host:
   - `/data/local/tmp/fx3-e5d1/E5D1-kona-audio-fifo.img`
   - `/data/local/tmp/fx3-e5d1/ALLOW_RUN`
   - `/data/local/tmp/fx3-e5d1/run-e5d1-8t.sh`
4. Image SHA-256 must be `1748aed485d0e453a2eae32e2cde5cd185123e6a7e482087a1dca5aa2fdd5fe7` (84578304 bytes); `ALLOW_RUN` must contain exactly that hash plus image name.

## Execute

```sh
sh /data/local/tmp/fx3-e5d1/run-e5d1-8t.sh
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

Decision logic (see REPORT.md decision markers — verbatim):

- M1: write advances, read stalls before NEW_SERVER/listener = unread FIFO boundary. Negative mailbox = submission failure. Accepted = doorbell/DSP drain open.
- M2: read crosses listener, valid intent, no raw completion = DSP completion/dispatch focus.
- M3: raw completion w/o decoded correlation = AP lookup; matched completion w/o QMI reply = DSP QRTR/QMI.
- M4: valid remote UP + ispdup=1 = daemon INIT + APR CORE RX.

Mapping to traces:

- `fifo_tx seq=A-B` advancing with derived `rpos` stalled before NEW_SERVER/listener: unread FIFO boundary (M1). `fifo_tx ... mbox_rc<0`: submission failure (M1). `mbox_rc=0` accepted and `rpos` advancing across listener TX: doorbell/DSP drain open (M1) — move to M2/M3.
- `rpos` crosses listener TX, `intent_dsp`/`intent_sel` show valid intent (riid 1/2/3, insert_rc=0), no `rx_done_raw` for that iid: DSP completion/dispatch focus (M2).
- `rx_done_raw` present but no `glink_rx_done_corr ... known=1` for same cid/iid: AP lookup (M3 first half). Matched `glink_rx_done_corr known=1` with no `qrtr_data_ingress msg=0x20` response / `msg=0x22` for the txn: DSP QRTR/QMI (M3 second half).
- `ssctl_match decision=accept`: AP discovery closes; a subsequent failed/skipped peer event is a coordination candidate; a firmware hash/segment/PAS discrepancy is a loader candidate (timing correlations alone leave causality open).
- Valid remote UP (`state=0x1fffffff`) from `pdr_listener_result ... origin=remote` or `pdr_indication`, with `ispdup=1`: handoff to daemon bring-up (M4) — then correlate audiopd INIT TX/RX and APR CORE RX. The 896-vs-960 `q6_pdr_dlkm` mismatch stays a separate rebuild.
