# S5 — qcrild restart after AMSS online (coordinator run)

Result: `setprop ctl.restart vendor.qcrild` + `vendor.qcrild2` both rc=0; new pids
7196 / 7276. No behaviour change.

Observed after 20 s:

| check | value |
|---|---|
| `gsm.version.baseband` | empty |
| `gsm.sim.state` | empty |
| `vendor.radio.qcril_pre_init_lock_held` | `1` (still) |
| `persist.sys.oplus.radio.simready` | empty |
| `ip link` | no `rmnet`/`wwan` |
| qcrild fds | no `/dev/mhi*`, no visible qrtr/smd fd |
| qcrild threads (7196) | 33 futex, 7 binder_wait, 1 do_select, 1 do_epoll_wait, 1 nanosleep |
| SELinux | Enforcing, **no** radio/qrtr/qmi AVC denials |
| RILJ (radio log) | `WAKE_LOCK_TIMEOUT mRequestList=3` repeating, requests are `RADIO_POWER [PHONE0]/[PHONE1]` |
| `dumpsys telephony.registry` | both phones `OUT_OF_SERVICE`, RAT Unknown |

Kernel side is healthy at the same time: `remoteproc3=running`, `subsys0=ONLINE`,
28 `mhi1_*` devices, `IRQ 455 (WAKE#)=1`, `IRQ 507 (mdm status)=1`, no SMMU/AER/
oops. So the modem is up; the gap is now HAL/RIL: qcrild does not answer
`RADIO_POWER`.

Raw capture: `s5-qcril-restart.txt`.
