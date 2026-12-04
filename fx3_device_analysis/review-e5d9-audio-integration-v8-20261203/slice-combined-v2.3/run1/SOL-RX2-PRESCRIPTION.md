# Post-Marker Verdict + Fix #2 (Sol, codex — second verdict)

**NO-GO for another triggered boot of `7915b85d…`.** Keep as verified Hang-C baseline. UNINIT guard fired and bypassed false-DOWN in `audio_pdr_status_cb()`, yet shells stopped. Fix #2 is the lead **diagnostic** change. Rebuild from v2.3 with bounded callback + ACK tracing in `pdr_interface.ko` only. Evidence does NOT support changing locks, ACK ordering, or listener ownership yet.

## Reserve verdict (validated)

64 MiB raw + gzip round-trip vs SHA `f2d8dde0…`. Eight legacy 2 MiB slots at `[0x00401000)` = stock 4.19 #155 bootcounts 1817–1824; physical/logged/mod-8 agree; seven slots byte-identical to Hang-B dump; excluded from Hang-C timeline. `FX3E4LG1` tail at `[0x03e00000)`, 510×4 KiB slots, binds boot `ddcbe195…`; header/block CRCs, commit words, slot order validate writes 1–356; active stream ends logger record **9171** / slot **355**, zero loss/gaps; 154 remaining slots foreign (identical to Hang-B offsets); `FX3MKR01` page `0x03fff000` holds successful start (printk 13736); watermark **9188** → **17 records (9172–9188) numbered but unrecoverable**; freeze time unknown.

Decisive records (printk seq, kernel us):

```text
12,13736,31021862,-,caller=T3069;FX3SEL E5D9V22 t_ms=31004 rproc_start rc=0 state=running
6,13809,31023299,-,caller=T259;FX3E5BV glink_announce_done lcid=1 rcid=3
6,13863,31024029,-,caller=T126;FX3E5C9 pdr_listener_send path=msm/adsp/audio_pd node=5 port=3 txn=0 enable=1 msg=0x20
6,13864,31024053,-,caller=T152;FX3E5C9 pdr_listener_send path=msm/adsp/audio_pd node=5 port=3 txn=0 enable=1 msg=0x20
6,13872,31024250,-,caller=C0;FX3E5C9 qrtr_data_ingress ver=1 type=1 src=5:3 dst=1:16397 len=21 qmi_type=2 txn=0 msg=0x20
6,13877,31024322,-,caller=T126;FX3E5C9 pdr_listener_result path=msm/adsp/audio_pd result=0 error=0 state_valid=1 state=2147483647 origin=remote
6,13880,31024336,-,caller=C0;FX3E5C9 qrtr_data_ingress ver=1 type=1 src=5:3 dst=1:16398 len=21 qmi_type=2 txn=0 msg=0x20
6,13884,31024396,-,caller=T152;FX3E5C9 pdr_listener_result path=msm/adsp/audio_pd result=0 error=0 state_valid=1 state=2147483647 origin=remote
6,13885,31024405,-,caller=T152;FX3E5BV pdr_listener path=msm/adsp/audio_pd node=5 port=3 state=0x7fffffff rc=0
6,13886,31024411,-,caller=T152;FX3E5D9 pdr_uninit_ignored service=avs/audio state=0x7fffffff
6,13887,31026475,-,caller=C0;FX3E5BV glink_rx_data lcid=1 rcid=3 liid=5 len=52 left=0 cmd=9
6,13888,31026488,-,caller=C0;FX3E5BV glink_rx_handoff rcid=3 liid=5 len=52 callback=1
6,13889,31026550,-,caller=T238;qrtr: ctrl_cmd_new_server(): FX3E5C7 qrtr_ns new_server service=51 instance=1281 node=5 port=7 from_node=5
6,13890,31026983,-,caller=C0;FX3E5BV glink_rx_data lcid=1 rcid=3 liid=1 len=52 left=0 cmd=9
6,13891,31026995,-,caller=C0;FX3E5BV glink_rx_handoff rcid=3 liid=1 len=52 callback=1
6,13892,31027053,-,caller=T238;qrtr: ctrl_cmd_new_server(): FX3E5C7 qrtr_ns new_server service=24 instance=257 node=5 port=8 from_node=5
```

`T152` entered audio callback via listener-result; source returns after 13886, but no caller-side return/unlock record. `T126` = separately registered FastRPC listener (inferred). Two `txn=0` responses to distinct local QRTR ports. Response `0x20` needs no indication ACK. Committed stream: no SERVREG indication `0x22`, ACK work, or ACK send `0x23`. Six post-guard records = parallel IPCRTR/QRTR progress 2.642 ms through service-24 insertion. Neither callback return nor QRTR lookup-notification completion established. No watchdog firing / terminal fault in committed 5.15 stream.

## Ranked prescription

1. **PDR callback boundary first. DeepSeek MAX** for bounded edit. In shipped v5 `pdr_interface.c`: instrument `pdr_notifier_work()` at **329–334** (before/after `status_lock`, after `pdr->status()` returns, after `list_lock` release at exit; carry handle cookie, callback `%ps`, raw state, peer, generation, listener TID). In `pdr_indication_cb()` **551–560** log queue event (peer/gen/TID). In `pdr_indack_work()` **465–498** bracket status lock, callback return, timer cancel, ACK send; log actual `pdr_send_indack_msg()` rc (current "ACK sent" ignores it). Bound all to `msm/adsp/audio_pd`. Expect: two attributable callback returns + worker unlocks for 13877/13884 equivalents; later indication → queue → return → ACK sequence. **Spark XHigh** owns conditional ordering fix IF a boundary stalls: audit `list_lock`→`status_lock`→client locks, peer/gen revalidation, lookup lifetime before moving callbacks; preserve ACK-after-release + both subscribers.
2. **LPASS IPCRTR receive + QRTR dispatch. Spark (ordering), DeepSeek (markers).** Promote if both PDR workers exit and loss reproduces. `13887–13892` only post-guard work. Bracket endpoint callback under `recv_lock`, RX completion + FIFO advance (`qcom_glink_native.c:1598–1636`), QRTR new-server notification through return (node 5). `glink_rx_handoff` precedes endpoint call; new-server marker precedes lookup completion.
3. **FastRPC + APR hold conditional.** FastRPC exhaustion at `11287/19,408,342µs`, repeats while shell healthy; its PDR callback takes no action on UNINIT. Raise if owner trace or `fastrpc_rpmsg_probe()` shows transition/stalled wake-up. Hold timer arms `13723/31,021,484µs` for 30 s; committed prefix ends 5.569 ms later; no APR open/hold/release. Raise hold only on matched capture reaching APR admission/timer. Bypass run would leave both PDR subscriptions + timer in play. DeepSeek paired markers, Spark transport/gate fix.
4. **APR probe, CORE, AVS, card, HAL after start-only survival.** Closed latch logged `1781/3,766,064µs`; no open/populate in prefix. Native APR probe independent of latch, but no `apr_audio_svc` open / `q6_apr_probe` entry captured. Verify transport bind + positive CORE reply first, then separately review population, AVS, card/PCM, HAL/playback. DeepSeek readiness markers, Spark integration.

## Next boot gate + capture deltas (apply to rebuilt image)

- **Conditional GO, one temporary START-only boot of rebuilt image.** Verified packed `7915b85d…` (v5 `pdr_interface.ko`, v5 hold `qcom_glink.ko`, v2.3 guard). Require strict MODPOST, import/export CRCs, load order, packed readback showing ONLY `pdr_interface.ko` changed vs v2.3. Preserve guard, Image, DTB, transport, gates, watchdog. ALLOW_RUN-7 consumed; successor needs fresh hash-bound review + authorization.
- **Match Hang-C on device clock.** W0 at uptime +5–7 s, sealed W1 +20–25 s, final both-closed seal +28–29 s, one six-byte trigger by same-directory atomic rename ~+30.8–31.0 s (Hang-C consumed at printk 13648/30.86 s after invalid read at 13630/30.76 s; planned +39–40 s is NOT observed device uptime). Record host monotonic + device uptime together. Missed seal/window = gates stay closed.
- **Prove live capture before START.** Hang-C `/dev/kmsg` = Permission denied. Require authorized growing kernel stream tied to current boot + timestamped USB/shell liveness (decisive window ms-wide). Keep START+1/+5/+15/+35 and +85/+140/+165 if alive. Record both callback outcomes, indication TID, ACK result, gate expiry ~arm+30 s. On loss: stream offsets + first failures, stock recovery, hash reserves + pstore + reboot-reason before next boot. Markers past recoverable boundary = inconclusive run.

Review only. No device calls, edits, commits, delegations.
