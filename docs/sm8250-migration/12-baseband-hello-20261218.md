# 12 · Find X3 baseband unavailable: IPCR HELLO race (2026-12-18)

Source: `kernel_sm8250_5.15@8fdde038a` (pushed to `origin/main`)
- `94eb503c9` oplus: qrtr: build qrtr_mhi and hold the AP IPCR HELLO until SDX55 says HELLO
- `8fdde038a` boards: findx3: restore stock QCRIL/IMS start order

## Symptom

From the `42ca39869` vendor (`668f6891`) onward, most Find X3 boots ended with the
radio unavailable. Signature: QRTR node 3 stuck at 10 early services (15 17 21 22 23
24 34 36 49 66), node 2 without RFS (14) / 5003, `vendor.radio.qcril_pre_init_lock_held=1`,
dual QCRIL DMS init failure. MHI was in MISSION mode; M3 was not required to hit it.

## Root cause — VERIFIED (6/6 boots correlate)

`qrtr_mhi` logs the first IPCR packet of every boot (`hello-correlation-r5.txt`):

| boot | modem's first IPCR HELLO | node 3 | radio |
|---|---|---|---|
| esoc-noearly-boot1 | `2:fffe -> 0xffff` (broadcast, modem-initiated) | 44 | OK |
| ipcr-trace-boot4 | `2:fffe -> 0xffff` | 44 | OK |
| esoc-voteboot-boot1 | `2:fffe -> 1` (reply to AP HELLO) + second HELLO | 10 | FAIL |
| ipcr-trace-boot1..3 | `2:fffe -> 1` + second HELLO | 10 | FAIL |

The QTI `af_qrtr` sends an unsolicited HELLO from `qrtr_endpoint_register()`. When it
reaches the SDX55 router before the router has sent its own HELLO, the modem answers with
a directed HELLO. In that case node 2 never registers RFS `0xe/0x201` and 5003 `0x138b`
(in good boots it does so about 50 ms after HELLO), MPSS never publishes the cellular set
on node 3, and QCRIL stays in pre-init. Whether the AP HELLO arrives first is a race.
In this sample, 2 of 6 boots without the fix were good.

Full QMI-header traces of one good and one bad boot: `trace-good-ipcr-trace-boot4.txt`,
`trace-bad-ipcr-trace-boot3.txt`.

## Rejected hypotheses

- **REJECTED** IPCR UL loss / `announce_servers` abort: `tx_ring_full=0`, `tx_drops=0` on
  failing boots, and the AP announced all 24 servers (TFTP x12, servreg locator) to node 2.
- **REJECTED** qcom_esoc early kernel pre-boot (`ced4624ec`): with `early_boot=N`, booting
  on the per_proxy vote produced both good and bad boots. The source change was not kept.
- **REJECTED** QCRIL/IMS start order alone: the stock order (qcrild 11.3 s, IMS 10.9 s)
  brings the radio up on every boot once the HELLO race is fixed.

## Fix

`oplus/qrtr/mhi.c` builds `qrtr_mhi.ko` from source (it was a donor binary). It holds the
AP HELLO until the modem HELLO arrives, with a `hello_defer_ms` fallback of 5000 ms. The
held HELLO is released in the DL callback before the modem HELLO is posted to the QRTR
core, so it still precedes the nameservice announcements. The same commit also adds:
- UL backpressure on `-EAGAIN` (`ul_wait_ms`) instead of a drop and skb/socket leak.
- Stock DT `qcom,net-id` (modem `net_id=3`).
- IPCR counters and control/QMI logging that handles both v1 and v2 (version byte 3) headers.

`init.class_main.sh` is back to the stock vendor file (sha256 `2e5b3d36…`), and
`init.fx3-5.15.rc` no longer starts qcrild or IMS.

## Images

| Role | Image | SHA-256 |
|---|---|---|
| **ACTIVE (flashed 2026-12-18)** | `kernel_sm8250_5.15/out/release-20261218-qrtr-hello/vendor-findx3-5.15.197-qrtr-hello-20261218.img` | `8e533cd30a1799e368251eddcb906c405aa3546a21792cc6ece9f747e26b7107` |
| Base (stock QCRIL order + qrtr_mhi v1) | `out/release-20261218-qrtr-ipcr/vendor-findx3-5.15.197-qrtr-ipcr-20261218.img` | `6f58895b5e0031e389786727646ae96f690778e6420c81978400d9a3c525e23f` |
| Rollback (42ca39869) | `out/release-20261216-42ca39869/vendor-findx3-5.15.197-g42ca39869-sm8250.img` | `668f6891a78882277416bebf0626f9293bbec54eed924e0b8b34ef89a3b8ec60` |
| Superseded diagnostics, do not flash | `release-20261218-esoc-noearly` / `-esoc-voteboot` / `-ipcr-trace` | `b66f72b2…` / `5dd4ca63…` / `69713187…` |

The fix image changes only `lib/modules/5.15/qrtr_mhi.ko` compared with `6f58895b`. The
unstripped build is `426a6447…`, built from the committed source. Mode and label are
unchanged. The ABI closure against the device boot modules passed: 137 + 48 modules,
0 missing, 0 CRC mismatches. See `vendor-qrtr-hello-manifest.json` and `pack_vendor-qrtr-hello.py`.

Boot is unchanged. The kernel is `5.15.197-o-g8d7cf4db3a07`, the same kernel as
`release-20261216-8d7cf4db3`. The ramdisk is a variant: the device boot prefix sha256 is
`b7f4bc46…`, with `qrtr.ko` `f8a1b187`. That boot image is not in IMAGE_MANIFEST yet.

## Device verification — VERIFIED

`fix-boots.txt`, `hello-release-fix-r5.txt`: 6/6 boots on `8e533cd3`:
- `Q_V1_P14`, CHN-CT `NR_SA`, `qcril_pre_init_lock_held=0`.
- Node 3 = 44 services; node 2 includes 14 and 5003.
- The AP HELLO was released 0–12 ms after the modem broadcast HELLO; the fallback never fired.
- SIM1 voice and data registered `IN_SERVICE`, and `rmnet_data2` holds IPv4 and IPv6 addresses.

Boot 1 came up from `fastboot reboot`; boots 2–6 from `sync` + sysrq-b. Before boot 1 the
known P0 `adb reboot` shutdown hang reproduced once; the user recovered to fastbootd. That
hang is unrelated to this fix.

## Open

- Cellular data plane: verify with Wi-Fi off. `ping -I rmnet_data2` from the shell reported
  "Network is unreachable", which is likely policy routing.
- 8T (kebab) shares `init.class_main.sh` and the SDX55 race. It needs its own vendor with
  this `qrtr_mhi.ko`, plus a check before the next kebab pack.
- Lower the default `qrtr_mhi` logging (`ctrl_log_max` / `flow_log_max`) now that the root
  cause is known.
- `tools/sm8250/module_provenance.json` describes the kebab donor `qrtr_mhi.ko`; regenerate
  it once kebab is repacked.
