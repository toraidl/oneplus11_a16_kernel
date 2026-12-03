# E5D4 run 1: M1 CONFIRMED — QMI-first works, genuine remote UP, ispdup=1

Image `bd3a90ce47cdd36ac0888ce1729f29e8839c627cd38d9f590a8b58e751c57cad`.
Booted once from stock #155 (`0f5d4077...`); candidate alive past
70 s with ADB; +130 s watchdog rebooted to stock #155
(`1298e385...`) normally (late window missed — same as E5C9; mid
window at 70.87 s decides). No partition written.

## Validity witness (all required elements present)

- Gate `start` 6.8709 s, `armed` on all 3 lpass channels; HELLO
  RX_DONE flowing (iid=0 ×4 by 6.968 s).
- 5× `apr_hold` (CORE `0x1292c` ×4 + `0x1290c`; hold=1..5, seq
  1472/1792) — APR DATA held, zero APR writes before the terminal
  event. Epoch unchanged.
- `listener_match txn=0 len=64 hold=5 seq=1960` at 6.9670 s:
  actual listener FIFO write captured.
- `pdr_listener_send txn=0 msg=0x20` → `qrtr_data_ingress ...
  qmi_type=2 txn=0 msg=0x20` (wire reply) →
  **`pdr_listener_result result=0 error=0 state_valid=1
  state=536870911 origin=remote`** — 0x1FFFFFFF, the valid remote
  UP Sol predicted.
- `pdr_state ... state=UP ispdup=1` at 6.9676 s — genuine UP in
  the same second.
- `apr_allow reason=listener+6s hold=5 listen_txn=0` at 17.1307 s;
  post-allow APR CORE `0x1290c/0x1292c` answered rc=0 with
  `q6core_retry rc=0`, `LSM_retry rc=0` — the held APR path works
  fine once the gate opens.

## Decision (Sol M1 rule, first branch)

**rpos crosses NEW_SERVER + txn0 with matching RX_DONE before any
APR DATA; consumed listener + valid remote UP + ispdup=1.**
Per the table this is the QMI-first service window working. The
E5D3 question (does early APR trigger the stall) is now moot for
the primary path: with APR held out of the way, the whole
IPCRTR→PDR→UP chain completes in <100 ms. The production
direction is QMI-first ordering (or DSP-intake fix), not APR
removal — APR works normally post-gate.

## What did NOT happen (scope honesty)

- `pdr_indication=0` in-window: no 0x21 indication consumed
  locally (3 wire `msg=0x21` ingresses arrived txn=1/2/3 — DSP
  talks, AP routing of indications stays untraced).
- `sscrpcd` sensor attach still `retval=-1` (22 in-window, vs
  E5D3's 1905-storm — throttling + fewer retries helped, but the
  sensor-PD rejection persists; it is orthogonal to audio-PD UP).
- Daemon handoff (audiopd INIT TX/RX, APR CORE RX to userspace)
  is beyond kernel dmesg — next is logcat/userspace verification,
  not another kernel ordering image.
- Daemon-side: `pd-mapper` spawned 6.929 s (mechanism c holds).

## Preserved

`run1/identity-pre.txt`, `run1/image.sha256`,
`run1/fastboot-boot.txt`, `run1/identity-candidate.txt`,
`run1/first-adb.txt` (12.48 s, ring from 0.000000 — full early
window), `run1/dmesg-first.txt` (1.42 MB),
`run1/dmesg-mid.txt` (1.63 MB, 70.87 s), `run1/counts-mid.txt`,
`run1/uptime-mid.txt`, `run1/uptime-late.txt`,
`run1/identity-after.txt` (stock). Late dmesg empty (reboot race).
