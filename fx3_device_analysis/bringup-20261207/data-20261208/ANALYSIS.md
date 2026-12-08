# Find X3 (PEDM00 / SM8250 / 5.15.197) Mobile Data (`ctnet` `respErr=5`) Root-Cause Analysis

**Date:** 2026-12-08  
**Device state inspected (strictly read-only on `192.168.144.247:5555`, `boot53`):**
- `voice_reg=IN_SERVICE`, `data_reg=IN_SERVICE`, RAT=`20(NR_SA)`, `CHN-CT`, `maxDataCalls=16`
- IMS PDN (`cid=0`, `rmnet_data2`): `CONNECTED`, IPv6 `240e:576:ec2:833c:58e4:8dff:fe22:29c9/64`, P-CSCF present
- `rmnet_data3`: `UP,LOWER_UP` with orphaned IPv4 `10.37.27.89/30` **and** IPv6 `240e:476:eca:ebd:9819:e3ff:fe37:acb4/64`, no `ip rule` table, no active `cid`

---

## 1. Executive Verdict: What `respErr=5` Actually Is

**`respErr=5` is NOT a carrier/modem APN rejection — it is a `qcril_data` internal error (`ResponseError::INTERNAL_ERROR = 5`) caused by a complete QMI WDS + QMI DSD timeout (`rc = -3`, `QMI_TIMEOUT_ERR`) that began during a `ctnet` teardown at `22:27:28`.**

### Direct Live Evidence (`logcat -b radio` + `dumpsys telephony.registry`)

1. **`ctnet` ALREADY SUCCEEDED dual-stack on NR_SA at `22:27:01`!**
   From `dumpsys telephony.registry`:
   - `22:26:48.980`: `IMS` (`cid=0`, `rmnet_data2`) → `CONNECTED` (`240e:576:ec2:833c::/64`).
   - `22:27:01.422`: **`CTNET` (`cid=1`, `rmnet_data3`, `_id=4713`, `authtype=3`, `NR_SA`) → `CONNECTED`**, receiving **both** China Telecom IPv4 (`10.37.27.89/30`, gw `10.37.27.90`, DNS `61.139.2.69`, `218.6.200.139`) **and** China Telecom IPv6 (`240e:476:eca:ebd:9819:e3ff:fe37:acb4/64`, gw `fe80::c083:8756:8bd2:fd0a`, DNS `240e:56:4000::218`, `240e:56:4000:8000::69`).
   - `22:27:28.672`: Android initiated `DISCONNECTING` on `ctnet` (`cid=1`, `rmnet_data3`) (normal teardown when WiFi took over default route).
   - `22:28:38.620` (**70 seconds later**): Teardown timed out with `LOST_CONNECTION(0x10004)`, leaving `rmnet_data3` **orphaned** (`UP` with stale IPv4+IPv6, but no `ip rule` and no modem `cid=1`).
   - Every `ctnet` setup attempt after `22:28:38` timed out (`OEM_DCFAILCAUSE_1(0x1001)` then 60.5 s `ERROR_UNSPECIFIED(0xffff)` / `respErr=5`).

2. **EVERY QMI WDS and QMI DSD sync request from `qcrild` is timing out with `rc = -3` (`QMI_TIMEOUT_ERR`) — not just `ctnet`!**
   From live `logcat -b radio`:
   - `22:39:27.844 -> 22:39:28.344` (500 ms): `[WDSModemEndPointModule] msgId=74 (QMI_WDS_SET_DEFAULT_PROFILE_NUM_V01)` → **`qmi_client_send_msg_sync returns : -3`**.
   - `22:39:38.345 -> 22:39:48.347` (10.002 s): `ProfileId based Bringup` (`ctnet`) → **`[DsiWrapper] dsiGetVerboseCallEndReason type=-2 code=-1`** (`DSI_CE_TYPE_INVALID` = modem never returned a call-end reason!) → `setupDataCallCompleted = 5` → `setupDataCallResponse resp=respErr=5 cid=-1{65535,...}`.
   - `22:40:44.102 -> 22:40:44.602` (500 ms): **`[WDSCallv6ModemEndPoint_0_Module] msgId=1` (even IMS `cid=0` dormancy report!)** → **`qmi_client_send_msg_sync returns : -3`**.
   - `22:40:27.911`, `22:40:47.912`, `22:41:14.604`, `22:41:24.605`: **`DSDModemEndPoint`** on **both** `RIL[0]` and `RIL[1]` (`qmi_dsd_reg_system_status_ind`, `qcril_data_qmi_dsd_report_lte_cell_info`, `msgId=105`, `msgId=37`) → **`rc = -3` (`QMI_TIMEOUT_ERR`)**, causing `DataModule-Looper` queue backlog (`Queue size = 10..12`).

3. **Meanwhile, QMI NAS on the exact same modem (QRTR Node 3) still responds normally:**
   - `qrtr-lookup` confirms Node 3 (SDX55M) still advertises `WDS (svc=1, port=64)`, `DSD (svc=42, port=70)`, and `NAS (svc=3, port=58)`.
   - `SignalStrengthReportingCriteriaModule` (`NAS`, port 58) receives immediate QMI responses at `22:40:44.112–231`.
   - `IMS` appears "working" only because its PDN (`cid=0`, `rmnet_data2`) came up at `22:26:48` **before** the `22:27:28` teardown stall — its own WDS control plane (`WDSCallv6ModemEndPoint_0`) is now ALSO timing out with `-3`!

---

## 2. Suspect Ranking (with Evidence)

| Rank | Candidate | Status | Evidence |
|---|---|---|---|
| **1** | **(e) Modem Data Services (`WDS` + `DSD`) / `rmnet_ctl` / `netmgrd` stall triggered during `ctnet` (`cid=1`) PDN teardown at `22:27:28`** | **CONFIRMED PRIMARY** | `ctnet` succeeded dual-stack at `22:27:01`, hung 70 s on `DISCONNECTING` at `22:27:28`, and ever since then **all** QMI `WDS` (including IMS `cid=0`) and `DSD` (both `RIL[0]` and `RIL[1]`) calls time out with `rc = -3` (`QMI_TIMEOUT_ERR`), while `NAS` still responds. Note also: [CONTINUATION.md](file:///home/bruce/kernel_build/fx3_device_analysis/bringup-20261207/pdn-volte-20261208/CONTINUATION.md#L14) records that `fx3_rmnet_ctl.ko` is a **discard/logging stub** (not real Qualcomm `rmnet_ctl` / QMAP control), and `/proc/net/dev` shows `rmnet_data3` transmitted `92 pkts (7608 B)` while `rmnet_mhi0` total TX across all 4 interfaces is only `73 pkts (5941 B)` — indicating `rmnet` / `fx3_mhi_net` / `fx3_rmnet_ctl` control/teardown desync. |
| **2** | **(d) Host `fx3_mhi_net` / `rmnet` mux only supports 1 PDN** | **Falsified as a static 1-PDN limit** | Both `rmnet_data2` (IMS `cid=0`) and `rmnet_data3` (CTNET `cid=1`) were simultaneously `CONNECTED` with real traffic at `22:27:01` (and `ctnet` passed `ping 223.5.5.5` 2/2 in [CONTINUATION.md](file:///home/bruce/kernel_build/fx3_device_analysis/bringup-20261207/pdn-volte-20261208/CONTINUATION.md#L68-L70)). However, **PDN teardown / QMAP flow-control** through the stub `fx3_rmnet_ctl.ko` + minimal [mhi_net.c](file:///home/bruce/kernel_build/fx3_device_analysis/bringup-20261207/pdn-volte-20261208/mhi-net-rmnet/mhi_net.c) is the top suspect for triggering the `22:27:28` stall. |
| **3** | **(a) APN / `authtype=3` / `ctnet@mycdma.cn` rejected on NR_SA** | **Falsified** | Exact same `_id=4713` (`authtype=3`, `ctnet@mycdma.cn`) connected dual-stack on NR_SA at `22:27:01`. And `dsiGetVerboseCallEndReason` is `type=-2 code=-1` (timeout, not a 3GPP auth reject). |
| **4** | **(b) NR_SA URSP / `sliceInfo=null` / `DNN=ctnet` rejected** | **Falsified** | Accepted on NR_SA at `22:27:01` with `sliceInfo=null`, `DNN=ctnet`. |
| **5** | **(c) Modem profile not provisioned / `MAX_DATA_CALLS`** | **Falsified** | `maxDataCalls = 16` in `DataSpecificRegistrationInfo`, and 2 simultaneous PDNs (`cid=0` + `cid=1`) already succeeded at `22:27:01`. |

*(Why `ping -I rmnet_data3 223.5.5.5` had 100% loss: `rmnet_data3` is an orphaned interface left over after `cid=1` timed out disconnecting at `22:28:38`; `ip rule` has no policy routing table for `rmnet_data3` and the modem no longer has an active bearer for `cid=1`.)*

---

## 3. Why NR Signal Strength Is `-32768 / -140 (level=0)` (and Relation to `ctnet`)

**Not the same root cause as `ctnet` `respErr=5`.**

Live `logcat -b radio` at `22:40:44.158–209` shows:
1. `qcril_qmi_nas_fetch_signal_strength_observations`: `validity sign info GSM 0, WCDMA 0, TDSCDMA 0, 1x 0, HRPD 0, LTE 0, NR5G_SIG_INFO 0, NR5G_RSRQ 0` — the modem's QMI NAS response has **`nr5g_sig_info_valid = 0`**, so `qcril` emits `RSRP: -32768` (`INT16_MIN` = invalid), which Android maps to `ssRsrp=-140, level=0`.
2. Immediately after (`22:40:44.209`): `enable_nwreg_indications 0, enable_signal_strength_indications 0` — because the **screen is black / OFF**, Android's `DeviceStateMonitor` disables unsolicited signal-strength indications.
3. As already established in [BOOT47_VALIDATION.md](file:///home/bruce/kernel_build/fx3_device_analysis/bringup-20261207/voice-audio-20261208/BOOT47_VALIDATION.md#L22-L31), SDX55M NR measurement degrades to `-32768 / level=0` after repeated warm reboots / forced resets (as happened during the display thread's reboot loop), and recovers to valid `ssRsrp=-87/-81, level=2` after a **clean cold boot from bootloader**.
4. Meanwhile `ctnet` **did** connect on NR_SA at `22:27:01`, and QMI NAS still responds normally; `ctnet`'s failure is strictly the post-`22:27:28` QMI WDS/DSD `-3` timeout.

---

## 4. Next-Round Read-Only Diagnostic Commands & Minimal Fix Direction

### A. Read-Only Commands (Run on a Clean Boot right after `ctnet` connects, and again if it stalls)

```bash
# 1) Check whether QMI WDS / DSD are responding (rc=0) or timing out (rc=-3)
adb -s 192.168.144.247:5555 logcat -b radio -d | grep -E \
  "WDSModemEndPoint|WDSCallv|DSDModemEndPoint|qmi_client_send_msg_sync returns|dsiGetVerboseCallEndReason|setupDataCallResponse" | tail -n 60

# 2) Check telephony.registry PDN lifecycle (verify if ctnet connected then hung on DISCONNECTING)
adb -s 192.168.144.247:5555 shell 'su -c "dumpsys telephony.registry | grep notifyDataConnectionForSubscriber | tail -n 20"'

# 3) Check rmnet vs rmnet_mhi0 TX/RX counters & policy routing
adb -s 192.168.144.247:5555 shell 'su -c "
cat /proc/net/dev | grep -E \"rmnet|mhi\"
ip addr show | grep -E \"rmnet_data|inet\"
ip rule show
"'

# 4) Check QRTR modem services & kernel dmesg for fx3_rmnet_ctl / fx3_mhi_net / qrtr_mhi errors
adb -s 192.168.144.247:5555 shell 'su -c "
qrtr-lookup | grep -E \"Service|    3 \"
dmesg | grep -iE \"rmnet_ctl|mhi_net|qrtr_mhi|mhi1_IP_HW0|mhi1_IPCR\" | tail -n 50
"'
```

### B. Minimal Fix / Verification Direction

1. **Immediate verification (no code changes needed to prove mobile data works right now):**
   - After a **clean cold boot** (which also clears the modem's stalled WDS/DSD task and restores NR `ssRsrp`), test mobile data **with WiFi OFF** (or `svc wifi disable` before `ctnet` connects) so Android does **not** immediately tear down `ctnet` (`DISCONNECTING`), and verify `ping -I rmnet_dataX 223.5.5.5` + `curl` succeed while `WDS`/`DSD` have zero `rc = -3`.
   - Then toggle WiFi ON → OFF once to confirm whether **teardown (`DISCONNECTING`)** deterministically triggers the `QMI WDS/DSD rc = -3` hang!
2. **Real fix if teardown reproduces the WDS/DSD `-3` stall:**
   - Replace the stub `fx3_rmnet_ctl.ko` (which currently only logs/discards `mhi1_RMNET_CTL` QMAP control frames!) with real Qualcomm `rmnet_ctl` / QMAP flow-control ACK handling (or check whether `fx3_mhi_net` stops/leaks TX descriptors on `mhi1_IP_HW0` when `rmnet_data3` is torn down without `QMAP` command completion).
   - Do **not** waste time modifying APN auth/protocol (`_id=4713` already works dual-stack on NR_SA) or NR_SA URSP/slice settings.
