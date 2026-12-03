# E5C9 run 1: addressed listener TX never gets remote RX_DONE — DSP QRTR intake silent

Image `97ae2aebc7bdaa1d8a1b7b5bfbfe93d3b15b2b57b9135ce44215cd7984d4aca0`.
Booted once from stock #155 (`379f80e9...`); candidate
`5.15.197-o-g5f6c469e916c-dirty` (`855e525e...`) lived past 73 s
device uptime with ADB. The +130 s watchdog rebooted and stock #155
(`593786df...`, `#155`) returned normally. No partition was written.

## What passed (AP side fully proven)

- SSCTL discovery closes on the AP: `sysmon_lookup_add self=adsp
  ssctl_instance=20`, `ssctl_new_server self=adsp svc=43 ver=2 inst=20
  node=5 port=2`, `ssctl_match decision=accept`. (The slpi
  `reject_v2_instance` is expected — one ADSP announcement, two local
  self-subscriptions.)
- Notifier match + send path proven: `pdr_notifier_match svc=66
  inst=74 node=5 port=3 match=1`; three `pdr_listener_send … msg=0x20`
  (txn=0/1/2 at 6.80/27.12/54.25 s); three GLINK `tx_corr`
  (iid=1/2/3, len=64, fifo_rc=0).
- APR TX path still clean (25 probes, all fifo_rc=0).

## What failed (the first unresolved boundary, now localized)

- **Zero remote consumption of the addressed listener frames.**
  `glink_rx_done_corr` appears exactly ONCE in the whole 73 s — at
  6.713 s for iid=0 (the QRTR HELLO), `reuse=1 known=1`. The three
  addressed 64-byte listener TX (iid=1/2/3) NEVER get an RX_DONE.
  The DSP GLINK endpoint consumed the HELLO handshake and then never
  consumed addressed QRTR again — while still consuming APR channel
  TX at the FIFO level.
- All three listener waits: `rc=-110 origin=local_timeout
  state=DOWN(fallback)`. Zero `pdr_listener_result`,
  zero `pdr_indication`, zero `qrtr_data_ingress` (no addressed QRTR
  DATA ever arrived back), zero further NS traffic.
- Per the decision table: **FIFO TX without correlated RX_DONE →
  boundary stays at addressed delivery or remote consumption.**
  The HELLO RX_DONE proves the RX_DONE reporting path itself works,
  so the missing RX_DONEs are real remote non-consumption, not a
  tracing artifact.

## Classification

The fault is now between the AP GLINK FIFO and the DSP QRTR intake
for ADDRESSED frames: either (a) the DSP GLINK layer never pulls the
addressed intent/data (intent starvation or channel-specific stall on
rcid=3 for non-HELLO frames), or (b) it pulls but the DSP QRTR/QMI
layer never answers (request-handling stall). APR (rcid=6) TX also
gets no reply, but APR RX intents were only published at 9.196 s in
E5BV while probes start at 7.6 s — intent timing is a separate,
still-open APR-side question, NOT evidence for the IPCRTR path
(which had intents published BEFORE the listener TX at 6.80 s).

## Next (Sol diagnosis -> Spark execution)

Hand to Sol with the mid-window evidence (`run1/dmesg-mid.txt`,
1.50 MB): the question is now GLINK-intent/DSP-intake specific —
why does the DSP endpoint RX_DONE the HELLO (iid=0, len=52) but never
the addressed listener frames (iid=1/2/3, len=64)? Candidates: intent
advertisement scope (HELLO vs addressed intents), DSP-side GLINK RX
queue stall after HELLO, QMI message-ID-specific handling (0x20
listener vs HELLO), or a DSP firmware wait that blocks QRTR intake
while keeping the channel nominally open. Do not retry E5C9 as-is;
the next image needs DSP-intake/GLINK-intent-scoped tracing or a
targeted stimulus (e.g. re-HELLO, intent re-advertise, different QMI
message). Keep the E5C9 trace set as the base.

## Preserved

`run1/identity-pre.txt`, `run1/image.sha256`,
`run1/fastboot-boot.txt`, `run1/identity-candidate.txt`,
`run1/dmesg-mid.txt` (1.50 MB), `run1/counts-mid.txt`,
`run1/uptime-mid.txt`, `run1/uptime-late.txt`,
`run1/identity-after.txt` (stock). Late-window captures empty.
