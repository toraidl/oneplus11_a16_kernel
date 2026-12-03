# E5D3 run 1: INCONCLUSIVE as ordering test — QMI path never ran; FastRPC storm ate the early window

Image `a3f3dd49ff7c442481036bc181623e27ca73ab5395555e66464b1a0d501a45fe`.
Booted once from stock #155 (`8c2fb5ba...`); candidate lived to the
+130 s watchdog, which rebooted to stock #155 (`f7b3c20b...`)
normally. No partition was written.

## Validity ruling (per Sol's 3-point rule): FAIL → inconclusive

1. **Baseline HELLO completion: unverifiable.** The surviving ring
   starts at **15.617 s** — everything 0–15.6 s (HELLO, NEW_SERVER,
   txn0 window) was overwritten by the storm below. No cid=3/iid=0
   RX_DONE exists in-window.
2. **Hold never engaged: `apr_core_hold=0`.** `apr_core_allow
   op=0x1290c elapsed_ms=10192` at 16.875 s → diagnostic_start ≈
   6.68 s, hold window ≈ [6.68,13.68) s saw ZERO q6core queries.
   The patch's only behavioral delta (conditional -EAGAIN) never
   fired; it was inert this run.
3. **PDR listener never sent: `pdr_listener_send=0`,
   `intent_sel=0`, `qrtr_data_ingress=0` in-window.** A txn0 at
   ~7.2 s (lost window) would still have retries at ~+15/+20 s
   in-window (cf. E5C9 12.27/32.49/59.37 s). None exist. The QMI
   transaction this run was supposed to order never occurred.

M1/M2 cannot be judged. This is not an M2 (frozen-without-APR):
there was no listener queued at all.

## New evidence (incidental, but load-bearing for the next spec)

- **DSP APR CORE is alive and responsive:** `apr_core_allow`,
  `apr_tx 0x1290c/0x1292c send_rc=0`, `apr_rx 0x1290d (4 B) /
  0x1292d (116 B)`, `q6core_retry rc=0`, `LSM_retry rc=0` — all at
  16.875–16.877 s. The DSP OS + APR driver answer; the stall is
  not a dead DSP.
- **sscrpcd FastRPC storm:** pid 543 (`fastrpc_init_process →
  fastrpc_wait_for_completion`, then `release_current_dsp_process`
  cycling; `pg_rx retval=-1`, `attach invoke_rc=-1`) generates
  11,429 cid-2 TX / 5,715 iid=146 RX_DONEs (15.6–71.9 s),
  heartbeat-blocker for 17–70 s, and its 8.8 MB log volume is what
  overwrote the 0–15.6 s window. The storm coincides with absent
  PDR audio bring-up — audio-PD-dependent FastRPC failing while
  APR CORE answers.
- **Patch-vs-variance:** with hold=0 the -EAGAIN branch is
  provably inert, so the storm cannot be caused by an active hold.
  Remaining: (a) boot variance (audio PD never initialized this
  boot, storm as downstream symptom), or (b) an unintended
  second-order effect of the rebuilt q6core.ko on probe sequencing
  (gates assert identical imports/exports/CRCs, but sequencing is
  not gated). One run cannot split these.

## Next (Sol decides)

- Option 1: re-run E5D3 unchanged — if the hold engages (hold>0)
  and PDR runs, judge M1/M2; if the storm recurs with hold=0,
  variance is excluded and the q6core rebuild itself is suspect.
- Option 2: revise the stimulus so the verdict does not depend on
  the fragile early window (e.g., hold keyed to first listener
  attempt rather than diagnostic_start; storm-throttle logging so
  the ring survives).
- Do NOT build on this run's data as if M1/M2 were tested.

## Preserved

`run1/identity-pre.txt`, `run1/image.sha256`,
`run1/fastboot-boot.txt`, `run1/identity-candidate.txt`,
`run1/dmesg-mid.txt` (8.80 MB, 15.6–71.9 s), `run1/counts-mid.txt`,
`run1/uptime-mid.txt`, `run1/uptime-late.txt`,
`run1/dmesg-late.txt` (0.76 MB, stock return),
`run1/counts-late.txt`, `run1/identity-after.txt` (stock).
