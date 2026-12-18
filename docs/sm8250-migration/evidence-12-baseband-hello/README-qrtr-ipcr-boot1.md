# PEDM00 2026-12-18 boot 876dccee: vendor 6f58895b (qrtr_mhi IPCR backpressure + stock QCRIL order)

Images: vendor `6f58895b5e0031e389786727646ae96f690778e6420c81978400d9a3c525e23f`
(`kernel_sm8250_5.15/out/release-20261218-qrtr-ipcr/`, base/rollback `668f6891…`
= `out/release-20261216-42ca39869/vendor-findx3-…img`); boot unchanged (kernel
`g8d7cf4db3a07`, device boot prefix sha `b7f4bc46…`, qrtr.ko `f8a1b187`).
Flashed via fastbootd, `fastboot reboot`, boot_completed ~38 s.

Result: FAIL, same signature as 20261218-233678aa. Node 3 = 10 early services,
node 2 = 15/20/43/49/6001 (no RFS 14 / 5003), `qcril_pre_init_lock_held=1`.

Evidence (reserve5.raw = 95-byte `ls` line + 64 MiB opporeserve5; boot1_window.txt):
- REJECTED transport loss: qrtr_mhi `tx_ring_full=0 tx_drops=0 tx_max_wait_ms=0`.
- VERIFIED modem IPCR `net_id=3` (stock DT value; was AUTO=1).
- VERIFIED 12.846 AP HELLO; 12.852 AP ns sent node 2 all 24 known servers incl.
  TFTP 0x1000 inst 1..12 and servreg locator 0x40 (old qrtr.ko, no abort seen).
- Timeline: mdm_helper 9.50, kernel pre-boot 9.81, IMS 10.94, qcrild 11.71/11.82,
  userspace power-up vote (per_mgr) 12.198 during pre-boot, AMSS ready 12.899,
  rproc up + handoff 13.246, tftp RESUME_TX to node 3 13.79+.
- GAP: no `ipcr rx` lines for mhi1_IPCR although node 2/3 traffic was received
  (mhi0_IPCR rx logging works) — instrumentation needs checking.
- 14.358 swrm (audio) unbalanced enable_irq WARN: unrelated.
