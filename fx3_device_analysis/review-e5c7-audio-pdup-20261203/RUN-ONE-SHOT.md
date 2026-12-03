# E5C7 one-run runbook

Standing constraints: one reviewed temporary boot only; no flash, partition write, bootloader/vbmeta change or retry loop. Preserve first-run evidence and do not overwrite captures.

## Preconditions

1. Confirm the target is stock #155 PEDM00/OP4E5D, boot completed, bootloader unlocked, USB serial `7f95dee9`.
2. Confirm no active `STOP_ALL_TESTS` on the 8T host and that stock recovery is understood.
3. Copy exactly these names to the rooted OnePlus 8T host:
   - `/data/local/tmp/fx3-e5c7/E5C7-kona-audio-pdup.img`
   - `/data/local/tmp/fx3-e5c7/ALLOW_RUN`
   - `/data/local/tmp/fx3-e5c7/run-e5c7-8t.sh`
4. Image SHA-256 must be `f8d7bff12cb3cc29e25bf0da89c758cfa44195abcd260c109fbdce06413423bb` (84557824 bytes); `ALLOW_RUN` must contain exactly that hash plus image name.

## Execute

```sh
sh /data/local/tmp/fx3-e5c7/run-e5c7-8t.sh
```

Do not rerun after a failed or partial attempt: the runner creates an attempt directory keyed by the image hash and intentionally refuses a second attempt. Collect the printed `run-…` evidence directory back to the host workspace before analysis.

## Minimum evidence to preserve

- `run.log`, `result.code`, all identity files, `fastboot-boot.txt`;
- raw `dmesg` snapshots/follow capture and logcat;
- all `daemon-*/init-state.txt`, `ps.txt`, FastRPC fd captures and service properties;
- helper `/dev/fx3-e5bq-diag.txt` snapshots;
- pstore/reserve5 captures and stock-return identity.

## Required extraction after the run

Search raw kernel log, helper diag sink, and logcat for:

```text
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
NEW_SERVER|new_server|service_locator
0x40
pdr_locator_server
pdr_locate
avs/audio|tms/servreg
msm/adsp/audio_pd|msm/adsp/sensor_pd
pdr_notifier|fastrpc_pdr_notifier_cb
ispdup
glink_rx_done|glink_rx_data|glink_rx_drop|glink_intent_tx
QRTR|qrtr|QCSI|qcsi|servreg
avc:  denied
linker|ld\.so|CANNOT LINK EXECUTABLE
```

Decision logic (see REPORT.md hypotheses):

- If any `glink_rx_done ... rcid=3` (IPCRTR) line appears, the AP→DSP RX path works at GLINK level: kill H intent-starvation; the stall is DSP-side silence or QMI-layer, and the QRTR NS lines say exactly what the DSP announced.
- If `glink_intent_tx ... rcid=3` never appears although `glink trace gate` did, intent advertisement for IPCRTR never ran: H intent-starvation confirmed — fix the announce/intent path next.
- If QRTR NS shows only service 66/instance 74 from node 5 and never SSCTL (nor service 74 / sensor equivalents), the DSP publishes servreg but no SSCTL/user-PD services: H sysmon-gate stands — next image must address the SSCTL handshake.
- If `pdr_retry pass` shows `state=1` (`SERVREG_SERVICE_STATE_UP`) for audio_pd, late-UP is confirmed: keep the retry/wait mechanism and move to daemon bring-up.
- If retries still end `rc=-110` with unchanged DOWN, the DSP genuinely never answers addressed QMI: the next step is DSP-firmware-side (segments loaded? user-PD crash? needs ADSP debugger), not another AP retry.
