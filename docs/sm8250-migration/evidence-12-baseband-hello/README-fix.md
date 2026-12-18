# PEDM00 2026-12-18 baseband root cause + kernel fix (qrtr_mhi HELLO hold)

Fix image: vendor `8e533cd30a1799e368251eddcb906c405aa3546a21792cc6ece9f747e26b7107`
(`kernel_sm8250_5.15/out/release-20261218-qrtr-hello/`) = `6f58895b` + `qrtr_mhi.ko` only.
Boot unchanged (kernel g8d7cf4db3a07, device boot prefix b7f4bc46, qrtr.ko f8a1b187).
Rollback: `out/release-20261216-42ca39869/vendor-findx3-…img` (668f6891).

VERIFIED root cause (6/6 correlation, trace boots in ../20261218-*-boot*):
- modem's first IPCR HELLO to broadcast (0xffff, modem-initiated) -> node 2 registers
  RFS 0xe/0x201 + 5003 within ~50 ms -> node 3 publishes 44 services -> radio OK.
- modem's first HELLO directed to node 1 (reply to the AP's unsolicited HELLO sent by
  af_qrtr qrtr_endpoint_register) + second HELLO -> node 2 never registers RFS/5003,
  node 3 stuck at 10 early services, qcril_pre_init_lock_held=1.
- Pre-fix sample: 2 good / 4 bad (esoc-noearly, ipcr-trace-boot4 good).
REJECTED: UL ring loss (tx_ring_full=0, drops=0), qcom_esoc early pre-boot (fails and
succeeds with early_boot=N), QCRIL start order alone (stock order succeeds with fix).

Fix: qrtr_mhi holds the AP HELLO until the modem HELLO arrives (hello_defer_ms=5000
fallback), releasing it before the modem HELLO is posted to the QRTR core.
Result: 6/6 boots good (qrtr-hello-boot1..6): Q_V1_P14, NR_SA, lock=0, node3=44,
node2 has 14/5003; HELLO released after 0-12 ms, fallback never fired.
Boot1 entered via fastboot reboot; boots 2-6 via sync + sysrq-b (the adb reboot
shutdown hang reproduced once before boot1; unrelated, known P0).
