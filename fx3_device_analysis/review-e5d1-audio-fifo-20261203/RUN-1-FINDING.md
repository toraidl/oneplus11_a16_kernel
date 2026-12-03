# E5D1 run 1: remote read pointer frozen at 1480 — unread FIFO boundary confirmed

Image `1748aed485d0e453a2eae32e2cde5cd185123e6a7e482087a1dca5aa2fdd5fe7`.
Booted once from stock #155 (`11e684f1...`); candidate
`5.15.197-o-g5f6c469e916c-dirty` (`ad90e1cc...`) alive past 70 s
with ADB. +130 s watchdog armed; stock return verified after.
No partition was written.

## Verdict (M1 confirmed)

The DSP-side read position of the lpass SMEM FIFO advances normally
during handshake (rpos 8 -> 1480 across ~98 samples) and then freezes
at **exactly 1480 from 7.168 s through 68.874 s (57 consecutive
fifo_tx samples)**. Meanwhile the AP queues ~1670 further bytes
behind it (seq 1480 -> 3152, avail 16304 -> 14696), including the
NEW_SERVER frame and all three 64-byte listener TX
(txn0 iid=1 at 7.233 s, txn1 iid=2 at 27.372 s, txn2 iid=3 at
54.252 s — the last visible as `cmd=9 dlen=64 alen=80
seq=2936-3016`, rpos still 1480).

- **Zero negative `mbox_rc` in 155 fifo_tx samples** — every mailbox
  submission accepted. Submission failure is excluded.
- The single `rx_done_raw` (iid=0, HELLO, 7.156 s) is the last remote
  consumption ever; the decoded `glink_rx_done_corr` matches it.
  No raw completion exists for any addressed frame.
- Per the decision table: **AP write advances + remote read stalls
  before NEW_SERVER/listener = unread FIFO boundary. Accepted
  mailbox leaves doorbell delivery vs DSP drain open.**

## New constraint: DSP control path alive, data path dead

The DSP GLINK endpoint is not dead: **146 incoming intent
advertisements** (`intent_rx_raw`, cid=3) and 30 IPCRTR
`intent_dsp` insertions (insert_rc=0..) arrive from the DSP side,
and `glink_features` negotiates ver=1/remote_feat=7 (then ack
remote_feat=1, negotiated=1, intentless=0). The DSP keeps talking
control (intents) while never draining data — this favors a
**DSP-side RX dispatch stall or a doorbell that never reaches the
DSP RX pump** over a dead DSP GLINK. A dead endpoint would not keep
advertising intents.

Intent scope stays excluded: listeners used DSP-advertised
riid=1/2/3 with size=128 >= 64-byte frames (intent_sel confirms);
`intentless=0` both directions.

## What stays open (for Sol)

(a) Doorbell accepted by whom — does `mbox_send_message` success
mean the DSP was interrupted, or only that the mailbox HW latched
it? (b) If the DSP was interrupted, where does its RX pump stall
(intents advertised but FIFO never pulled)? (c) Whether a targeted
stimulus (re-HELLO, intent re-advertise, channel reopen) unblocks
the pump — the next image should be stimulus, not more passive
tracing; the passive trace has nothing left to reveal on this
path. APR TX path untouched by this verdict (separate intent-timing
question, still open).

## Preserved

`run1/identity-pre.txt`, `run1/image.sha256`,
`run1/fastboot-boot.txt`, `run1/identity-candidate.txt`,
`run1/dmesg-mid.txt` (1.56 MB), `run1/counts-mid.txt`,
`run1/uptime-mid.txt`, plus late-window/stock-return captures.
