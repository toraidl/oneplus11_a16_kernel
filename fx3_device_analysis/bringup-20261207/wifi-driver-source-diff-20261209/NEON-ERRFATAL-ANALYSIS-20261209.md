# Find X3 (PEDM00) Modem `errfatal` & Irreversible SSR Analysis — Root Cause, Fix Options, and Regression Prevention

- **Date**: 2026-12-09 (CST)
- **Target**: OPPO Find X3 `PEDM00` (`7f95dee9`), SM8250 + external SDX55M (`Q_V1_P14`) + QCA6390 WiFi, Linux `5.15.197-o-g5f6c469e916c-dirty`, SELinux Enforcing (`fx3sel.permissive=0`).
- **Scope**: Read-only live device log/slot capture + source-level protocol audit (`fx3_rmnet_ctl.c` stub/stage1/stage1b, stock 4.19 `dfc_qmap.c`, `fx3_mhi_net`, `qcom_esoc`, `mhi_pci_generic`, `qca_cld3_wlan` HDD stop path). **No flashing, no reboot, no live module swaps, no `svc data` toggles, no git commit/push.**
- **Live Capture Directory (host-local scratch, not in git)**: `/tmp/opencode/neon-cap-20261209-1243/`

---

## 1. Problem Restatement & Key Discovery

On 2026-12-09, after restoring the factory WiFi module `qca_cld3_wlan.ko` (`b6adc329`) alongside `fx3_rmnet_ctl.ko` **stage1** (`7f3b1923`) in `vendor-restored-shipped.img` (`52dca9f8`), two consecutive boots suffered severe modem failures:

1. **Incident A (12:17 boot, `slot_122732` / bootcount 2224)**: Turning WiFi OFF in UI was followed **5.9 seconds later** (uptime `297.290s`, 12:22:08 CST) by a genuine **`ext-mdm soc:qcom,mdm0: mdm_errfatal: mdm sent errfatal interrupt`**, immediately followed by a whole-system wedge (kernel logging stopped at `297.290s`, ADB/USB vanished).
2. **Incident B (12:27 boot, `slot_live_bc2225_slot1` / bootcount 2225)**: Modem died permanently at uptime `449.913s` (12:34:50 CST) with MHI devices dropping `28 → 5`, `remoteproc3 (esoc0): offline`, `rmnet` interfaces gone, `gsm.sim.state=UNKNOWN`, and no self-recovery.

**Critical Primary-Evidence Finding (Separating Incident A from Incident B):**
Live capture of `dumpsys telephony.registry` and the active `opporeserve5` slot 1 (`bc2225`) proves that **Incident A and Incident B are two distinct failure mechanisms**:
- **Incident A** was a **spontaneous modem `MDM2AP_ERRFATAL` IRQ** 5.9 s after WiFi disconnect promoted cellular (`ctnet`), which triggered `esoc_clink_request_ssr()` and wedged the AP.
- **Incident B was NOT a spontaneous modem `errfatal`**. It was a **70.0-second `ctnet` teardown hang** (`12:29:39 → 12:30:49`) followed by 7 consecutive `ctnet` setup failures, causing Android's `DataNetworkController` to escalate to `PENDING_TEAR_DOWN_ALL` + modem restart (`pm-service` `Binder:1014_3` **intentionally dropped the `esoc0` power-up vote** at `449.913s` and re-voted power-up 3 ms later at `450.459s`). That hit the **broken 5.15 warm-SSR path** (`mhi-pci-generic`: `pci_try_reset_function() = -25 (-ENOTTY)` → `esoc0 rproc_boot failed: -5`), leaving the modem permanently dead until a cold boot.

---

## 2. Verified Evidence Timeline (2026-12-09 CST)

### 2.1 Pre-incident Baselines
- **Dec 6–7 (WiFi native verified, `fx3_device_analysis/PROGRESS.md:14173-14290`)**: Factory `qca_cld3_wlan.ko` (`b6adc329`) + stock `WCNSS_qcom_cfg.ini` (`202fbf62`, containing `gInterfaceChangeWait=0` at line 297 and `gRuntimePM=0` at line 298, both before `END` at line 299) + `/dev/wlan -> /dev/null` shim verified under SELinux Enforcing.
- **Dec 8 (`PROGRESS.md:14975, 15106`)**: Known-good cellular data + IMS (`vroot2` baseline `f5112a3b` / `e627c937`): `rmnet.ko` (`c61a261b`) + ioctl `fx3_mhi_net.ko` (`81dc25d6`) + **discard-stub** `fx3_rmnet_ctl.ko` (`b2c35591`, 288,712 B). Data worked, though PDN teardown suffered ~70 s WDS timeouts (`REPORT.md:199`).
- **11:14 boot (`MERGED-VERIFY-1114.txt`)**: `fx3_rmnet_ctl` **stage1** (`7f3b1923`) active: `rx_dfc_ind=35, tx_ack=35, rx_end_marker=0`. **Teardown still hung ~128 s** (`11:14:10 deactivateDataCall → 11:16:18 response`, `DisconnectingState` 90 s timer).
- **11:33 boot (`MERGED-VERIFY-1133.txt`)**: Stage1 active: `rx_dfc_ind=74, tx_ack=74, rx_end_marker=0`. Cellular internet (`rmnet_data2`, `ping 223.5.5.5` 2/2) worked at uptime 99 s while WiFi was down (due to KSU ini SELinux label `-13`).

### 2.2 Incident A — 12:17 Boot (`vendor-restored-shipped.img` `52dca9f8`, `slot_122732`)
Source: `/data/local/tmp/fx3_crash/20261209-122732/slot.bin` parsed via `fx3_slot_timeline.py` (`18,968` lines; valid 12:17 boot window is uptime `238.411s–297.290s`; lines at `380.734s` and `460.030s` are **proven stale** from earlier boots because `380.735s` prints the old stub string `RMNET_CTL rx 32 bytes` and `460.036s` has UTC timestamp `13:14:31`).

| Uptime (s) | Wall (CST) | Event (exact log) | Significance |
|---:|---|---|---|
| 86.76–154.75 | 12:18–12:19 | `RESTORED-VERIFY-1218.txt`: WiFi default (`wlan0` `192.168.2.169`), IMS on `rmnet_data1`, `rx_dfc_ind=10, tx_ack=10, rx_end_marker=0` | Healthy while WiFi holds default route |
| 291.370 | 12:22:02.88 | `qca_cld3_wlan: osif_cm_disconnect_sync: vdevid-0: Received Disconnect reason:3 REASON_DEAUTH_NETWORK_LEAVING` | User turns WiFi OFF |
| 291.604 | 12:22:03.11 | `qca_cld3_wlan: [3499:I:HDD] vdev 1 destroyed successfully` | Clean vdev teardown |
| 291.913 | 12:22:03.42 | `qca_cld3_wlan: [876:I:HDD] vdev 0 destroyed successfully` + `hdd_psoc_idle_timer_start: psoc idle timer is disabled` | **Proves `gInterfaceChangeWait=0` active; NO idle-PSOC shutdown** |
| 292.104–293.296 | 12:22:03–04 | `scan start scan id 40966` → `scan id 40966 type COMPLETED(1) reason COMPLETED(1) scan found 15 bss` | **WiFi driver completely healthy after WiFi-off** |
| **297.290** | **12:22:08** | **`ext-mdm soc:qcom,mdm0: mdm_errfatal: mdm sent errfatal interrupt`** | **Spontaneous modem errfatal 5.9 s after WiFi-off (cellular promotion window)** |
| >297.290 | 12:22:08+ | **Zero further 12:17-boot log lines in `slot_122732`**; ADB closes 12:26:37, USB disappears 12:26:42 | `mdm_errfatal` → `ESOC_ERR_FATAL` → `mdm_ssr_fn` → `esoc_clink_request_ssr()` wedged the AP |

### 2.3 Incident B — 12:27 Boot (`bc2225`, live `slot 1` + `dumpsys telephony.registry`)
Sources: `/tmp/opencode/neon-cap-20261209-1243/telephony_data_history.txt` and `slot_live_bc2225_slot1_timeline.txt`.

| Uptime (s) | Wall (CST) | Event (exact log) | Significance |
|---:|---|---|---|
| ~95 | 12:29:03–07 | `CTNET` `CONNECTING → CONNECTED` (`id: 0, netId: 100`) | Cellular internet initially connects |
| ~102 | 12:29:10–12 | `IMS` `CONNECTING → CONNECTED` (`id: 1, netId: 101`) | IMS connects |
| ~131 | 12:29:39.649 | `CTNET` (`id: 0`) enters `DISCONNECTING` | Teardown starts |
| ~201 | **12:30:49.583** | `CTNET` `DISCONNECTED` (`cause=LOST_CONNECTION(0x10004)`) | **69.93 s teardown hang — identical to pre-stage1 70 s WDS hang!** |
| ~201–212 | 12:30:49–31:00 | 4× `CTNET` (`netId 102–105`) fail in 30–90 ms: `OEM_DCFAILCAUSE_1(0x1001)` | `qcril_data` still wedged from teardown |
| ~222–292 | 12:31:10–32:20 | `CTNET` (`netId 106`) hangs **69.46 s** → `ERROR_UNSPECIFIED(0xffff)` | WDS QMI sync timeout (`rc=-3`) |
| ~307–392 | 12:32:35–34:00 | `CTNET` (`netId 107`) hangs **85.03 s** → `NO_RETRY_FAILURE(0x1000b)` | Data retry exhaustion |
| ~392–412 | 12:34:00–34:20 | `CTNET` (`netId 108`) hangs **20.0 s** → `NO_RETRY_FAILURE(0x1000b)` | Final retry fails |
| ~412 | 12:34:20.258 | `IMS` (`id: 1`) enters `DISCONNECTING`; radio log shows `Data disallowed reasons: PENDING_TEAR_DOWN_ALL` | **Framework escalates to TEAR_DOWN_ALL + radio restart** |
| **449.913** | **12:34:50** | **`msm_subsys subsys0: esoc0: power-up vote dropped by Binder:1014_3`** (`pm-service`); `ims_rtp_daemon`/`imsdatadaemon` restart | **Userspace-initiated modem restart (NOT spontaneous errfatal)** |
| 450.456–450.459 | 12:34:50 | `remoteproc3: stopped remote processor esoc0` → 3 ms later `power-up vote from Binder:1014_2` → `powering up esoc0` | Warm SSR power cycle begins |
| 450.604–450.624 | 12:34:50 | `mhi-pci-generic 0002:01:00.0: Device died` → `fx3_rmnet_ctl removed` → `ext-mdm: errfatal irq when in pwroff` | Expected power-off GPIO; `mhi_pci_generic` starts recovery |
| **454.920** | **12:34:55** | **`mhi-pci-generic 0002:01:00.0: reset failed` / `Recovery failed: -25`** | `pci_try_reset_function()` (`pci_generic.c:735`) returns `-ENOTTY` |
| **550.823** | **12:36:31** | **`mdm-4x esoc0: booting failed` / `rproc_boot failed: -5`** (`allow_panic=0`) | Modem permanently `offline`; MHI devices `28 → 5`; cold boot required |

---

## 3. Protocol-Level Root Cause Analysis (`fx3_rmnet_ctl` vs Stock 4.19 `dfc_qmap.c`)

### 3.1 Exact Protocol Comparison: Stub vs Stage1 vs Stage1b vs Stock 4.19 (`dfc_qmap.c`)
Source files inspected:
- Stock 4.19 (SM8250/SDX55M target kernel): `/home/bruce/android_kernel_oneplus_sm8250/drivers/soc/qcom/dfc_qmap.c:143-355, 420-505`
- Stub (`b2c35591`): `baseband-rmnetctl-ember-20261209/work/fx3_rmnet_ctl/fx3_rmnet_ctl.c.orig`
- Stage1 (`7f3b1923`, currently deployed): `.../fx3_rmnet_ctl.c.stage1`
- Stage1b (`90dba3df`, offline-built, ABI-verified, not deployed): `.../fx3_rmnet_ctl.c`
- Physical netdev: `pdn-volte-20261208/mhi-net-rmnet/mhi_net.c:75-220`

| Protocol Operation | Stock 4.19 (`dfc_qmap.c`, built for SDX55M `Q_V1_P14`) | Stub (`b2c35591`) | Stage1 (`7f3b1923`, **deployed**) | Stage1b (`90dba3df`, **offline**) |
|---|---|---|---|---|
| **`DFC_CONFIG` (cmd 10, host → modem)** | Sent on `RMNET_CTL` UL at QMI `dfc_qmi` bind (`dfc_qmap.c:363-391, 502`) with `ep_type`/`iface_id`/`tx_info=1` | Not sent | Not sent | Not sent |
| **`DFC_IND` (cmd 11) ACK channel** | **IN-BAND ONLY** on `rmnet_mhi0` (IP_HW0) via `dfc_qmap_send_inband_ack()` (`dev_queue_xmit`, `ETH_P_MAP`, `dfc_qmap.c:143-156, 348-349`). **NEVER sent on `RMNET_CTL` UL.** | Dropped (no ACK) | **OUT-OF-BAND on `RMNET_CTL` UL (chan 110)** (`fx3_rmnet_ctl.c.stage1:137-170, 218`) | **In-band first** on `rmnet_mhi0` (`dev_queue_xmit`, `ETH_P_MAP`), **with ctl fallback** (`fx3_rmnet_ctl.c:205-250`) |
| **`DFC_IND` grant / `tx_info` handling** | `dfc_handle_tx_link_status_ind()` (if `tx_info_valid`) or `dfc_do_burst_flow_control()` per `(mux_id, bearer_id)` (`dfc_qmap.c:168-204`) | None | None (count `rx_dfc_ind` only) | Count `rx_ind_txinfo`, `rx_ind_tx_down`, `rx_ind_grant_bytes`; no queue stop/wake |
| **`DFC_END_MARKER` (cmd 13) confirm** | **IN-BAND ONLY** on `qos->real_dev` via `dfc_qmap_send_end_marker_cnf()` (`dfc_qmap.c:249-276, 420-452`). Deferred if `bearer->last_seq == seq_num && bearer->grant_size > 0`; dropped if no dev/qos. | Dropped | Immediate ACK on `RMNET_CTL` UL | Immediate ACK in-band first, ctl fallback |
| **`UNSUPPORTED`/`INVALID` replies** | `RMNET_CTL` UL (`dfc_qmap_send_cmd`) | None | `RMNET_CTL` UL | `RMNET_CTL` UL |

### 3.2 Two Critical Technical Defects Exposed
1. **Stage1 (`7f3b1923`) violates SDX55M's 4.19 channel contract for `DFC_IND` ACK**:
   - `ADDENDUM-419.md:57-59` assumed SDX55M accepts `DFC_IND` ACKs on either IP_HW0 (in-band) or `RMNET_CTL` UL (out-of-band) because newer `datarmnet` (OnePlus 11 / SM8550 / SDX70, 2023+) uses `RMNET_CTL` UL.
   - **SDX55M AMSS `Q_V1_P14` (2020/2021) was paired with 4.19 `dfc_qmap.c`**, which **exclusively** sends `DFC_IND` ACKs **in-band on IP_HW0 (`rmnet_mhi0`)** (`dfc_qmap.c:348-349`).
   - Sending `DFC_IND` ACKs on `RMNET_CTL` UL (chan 110) is an **untested, off-spec path on SDX55M**. At minimum, it failed to fix the 70 s/128 s teardown hang (`MERGED-VERIFY-1114.txt` 128 s; 12:27 boot 69.93 s); at worst, under `ctnet` promotion traffic, it triggers a modem DFC/QMAP state-machine assert or watchdog → `MDM2AP_ERRFATAL` (Incident A).
   - **Code review note on Stage1b (`fx3_rmnet_ctl.c:240-250`)**: `fx3_rmnet_ctl_tx_inband()` is transport-compatible with `fx3_mhi_net` (`mhi_net.c:75-100, 208-220`: `ARPHRD_RAWIP`, `hard_header_len=0`, `mhi_ndo_xmit` directly calls `mhi_queue_skb`), **HOWEVER** Stage1b still falls back to `RMNET_CTL` UL (`tx_ctl_fallback`) if `dev_get_by_name("rmnet_mhi0")` or `dev_queue_xmit` fails. If `RMNET_CTL` UL `DFC_IND` ACKs are toxic to SDX55M, **the ctl fallback for `DFC_IND` should be removed** (drop on in-band failure, matching 4.19).
2. **Why `deactivateDataCall` still hangs 70–128 s (and why `rx_end_marker == 0`)**:
   - Across all three stage1 boots (`11:14`, `11:33`, `12:17`), `rx_end_marker` was **strictly `0`** while `rx_dfc_ind` was `35 / 74 / 10`.
   - Therefore, the 70 s WDS teardown hang (`qmi_client_send_msg_sync returns -3` → `respErr=5`) is **NOT** caused by dropped `END_MARKER` frames on `RMNET_CTL`. Instead, it is caused by one (or both) of:
     - Modem never receives **in-band** `DFC_IND` ACKs on IP_HW0 (neither stub nor stage1 sends them in-band), leaving modem's DFC/UL-grant teardown state machine stuck waiting for in-band ACK or grant drain; and/or
     - Missing `QMAP_DFC_CONFIG` (`dfc_qmi` never binds) + `fx3_mhi_net` `RMNET_IOCTL_SET_SLEEP_STATE` no-op (`mhi_net.c:147-152`) + unfreed `skbagg_head` on `ndo_stop` (`mhi_net.c:64-73`).

---

## 4. Hypothesis Ranking & Falsification Matrix

| Rank | Hypothesis | Scope Explained | Confidence | Falsification Test (Decisive) |
|---:|---|---|---|---|
| **H1** | **Stage1 (`7f3b1923`) out-of-band `DFC_IND` ACK on `RMNET_CTL` UL (chan 110)** violates SDX55M `Q_V1_P14` expectations (4.19 sends in-band only) and triggers modem DFC/QMAP assert/watchdog → `MDM2AP_ERRFATAL` when `ctnet` is promoted under traffic. | **Incident A** (`297.290s` `mdm_errfatal`, 5.9 s after WiFi-off). Only module delta vs Dec-8 known-good `vroot2` is `fx3_rmnet_ctl` `b2c35591 → 7f3b1923`. | **High** (sole delta, mechanism matches 4.19 diff) | **Flash already-packed `vendor-stub-test.img` (`6cf8044f`)** (single-variable: stub `b2c35591`, factory qca `b6adc329`, stock ini `202fbf62`). Cold boot → 3× controlled WiFi-off cellular promotion cycles (with capture plan). **If 0 `mdm_errfatal` → H1 confirmed. If `mdm_errfatal` reproduces on stub → H1 falsified** (pivot to H3). |
| **H2** | **70–128 s WDS teardown hang (`rc=-3`) → Android `DataNetworkController` `PENDING_TEAR_DOWN_ALL` + radio-restart escalation → `pm-service` drops `esoc0` power-up vote → broken 5.15 warm-SSR (`mhi_pci_generic` `-25` / `rproc_boot -5`).** | **Incident B** (12:27 boot, 100% **PROVEN** by `telephony_data_history.txt` + `slot_live_bc2225_slot1`). Does NOT explain Incident A (`mdm_errfatal` fired before any vote drop). | **Proven (100% for Incident B)** | Already proven for Incident B. Fixing teardown to `< 2 s` (via Stage1b/2/3) prevents the escalation trigger; fixing warm-SSR prevents any future vote-drop from killing the modem permanently. |
| **H3** | **SDX55M FW / host-datapath mismatch independent of `fx3_rmnet_ctl` ACK** (e.g., missing `DFC_CONFIG`, `fx3_mhi_net` `SET_SLEEP_STATE` no-op, or upstream `rmnet.ko` in-band MAP flow-control / aggregation race during WiFi→NR_SA handover). | Alternative for **Incident A** if `vendor-stub-test.img` (`6cf8044f`) still hits `mdm_errfatal`. | **Medium** (fallback if H1 falsified) | Directly tested by the same `vendor-stub-test.img` (`6cf8044f`) run. If stub also hits `mdm_errfatal` on WiFi-off, capture `qrtr` + `rmnet` stats + `dmesg` before/during `ctnet` setup (using source-routed traffic first, then WiFi-off). |
| **H4** | **WiFi HDD stop / `qdf_wait_for_event_completion` wedge on factory `b6adc329`.** | Originally suspected for Incident A (`FREEZE-1220-WIFI-OFF.txt`). | **Falsified (0% for Incident A/B)** | **Already falsified by `slot_122732`**: `vdev 1`/`vdev 0` destroyed cleanly (`291.60–291.91s`), `psoc idle timer is disabled` (`291.913s`), scan `40966` completed (`293.296s`, 15 BSS), 4 s before `mdm_errfatal` (`297.290s`). |

---

## 5. Fix Options Ranked (with Code Scope & Regression Risks)

### Option (a): Deploy Stub `b2c35591` via Already-Packed `vendor-stub-test.img` (`6cf8044f`) — **IMMEDIATE STEP 1 (Diagnostic + Safety Baseline)**
- **Artifact**: `/home/bruce/kernel_build/fx3_device_analysis/bringup-20261207/wifi-rootfix-build-20261209/vendor-stub-test.img` (408,784,896 B, sha256 `6cf8044f504b14d18677c4f494f393fdf1b22e18cd53a7235cf5eb82cff58d51`).
- **Delta vs current device (`52dca9f8`)**: **Single file** — `fx3_rmnet_ctl.ko` `7f3b1923` (stage1) → `b2c35591` (Dec-8 known-good stub). Factory `qca_cld3_wlan.ko` (`b6adc329`) and stock ini (`202fbf62`) unchanged.
- **Pros**: Cleanly falsifies/confirms H1 in one flash; immediately eliminates off-spec `RMNET_CTL` UL `DFC_IND` ACKs; restores Dec-8 known-good data + WiFi baseline.
- **Risks / Limitations**: **Does NOT fix the ~70 s `ctnet` teardown hang.** If WiFi flaps repeatedly or `ctnet` tears down and reconnects rapidly, Incident B (`PENDING_TEAR_DOWN_ALL` → `pm-service` vote drop → dead modem `-25/-5`) can still occur.

### Option (b): Deploy Stage1b (`90dba3df`, or hardened Stage1b-no-ctl-fallback) — **RECOMMENDED STEP 2 (If H1 confirmed or teardown still 70 s)**
- **Artifact**: Offline-built `fx3_rmnet_ctl.ko` (`90dba3dfbe3b4682dcca8f344dc8605b286a4becb64a1c21eefbd27673feaec6`, vermagic + 36 modversions + CFI verified in `STAGE1B.md`).
- **What it fixes**: Moves `DFC_IND` and `END_MARKER` ACKs to **in-band `rmnet_mhi0` (`dev_queue_xmit`, `ETH_P_MAP`)**, matching stock 4.19 `dfc_qmap.c:348-349`, and adds telemetry (`tx_inband_ack`, `tx_inband_err`, `tx_ctl_fallback`, `rx_ind_txinfo`, `rx_ind_tx_down`, `rx_ind_grant_bytes`).
- **Recommended 5-line hardening before shipping Stage1b (if H1 is confirmed by Option (a))**:
  In `fx3_rmnet_ctl.c:240-250`, for `QMAP_DFC_IND`, **do NOT fall back to `RMNET_CTL` UL** when `rmnet_mhi0` is not yet registered (`tx_inband` fails); simply increment `tx_inband_err` and return (matching 4.19 `dfc_qmap_send_inband_ack`, which never sends `DFC_IND` ACK on ctl).
- **What remains unimplemented / regression risks**:
  - Still no grant-based TX queue stop/wake (if `rx_ind_tx_down > 0` during teardown, host may keep transmitting into a closing bearer).
  - Still no `QMAP_DFC_CONFIG` (`dfc_qmi`).
  - `dev_queue_xmit(skb)` on `rmnet_mhi0` executes in MHI DL threaded-IRQ context (`mhi_intvec_threaded_handler`) — legal, but if `rmnet_mhi0` TX ring is full (`mhi_ndo_xmit` drops and returns `NETDEV_TX_OK`), the in-band ACK is silently dropped without incrementing `tx_inband_err`.

### Option (c): Proper Flow Control / `END_MARKER` / `DFC_CONFIG` + `mhi_net` & Warm-SSR Fixes — **LONG-TERM THOROUGH FIX (Data-Driven Stage 2/3)**
Only implement the specific sub-items proven necessary by Stage1b's counters:
1. **Stage 2a (`fx3_rmnet_ctl.c`, ~40 LOC)**: If Stage1b shows `rx_ind_tx_down > 0` around teardown and teardown stays `> 2 s`, gate `rmnet_mhi0` TX (`netif_stop_queue` on `tx_info_valid && !tx_info`, `netif_wake_queue` on `tx_info == 1` or non-zero `grant`). Low risk, single-module.
2. **Stage 2b (`fx3_mhi_net/mhi_net.c`, ~30 LOC)**: Free `skbagg_head` in `mhi_ndo_stop()` (`mhi_net.c:64-73`), return `NETDEV_TX_BUSY` instead of silent drop when MHI UL ring is full (`mhi_net.c:82-87`), and evaluate upstream MHI LPM vote for `RMNET_IOCTL_SET_SLEEP_STATE` (`mhi_net.c:147-152`).
3. **Stage 3 (`dfc_qmi` + bearer `END_MARKER`, ~350–500 LOC, high complexity)**: Only if Stage1b still shows `rx_end_marker == 0` AND 70 s teardown persists. Requires a QMI client for `DFC_SERVICE_ID_V01` to obtain `(ep_type, iface_id)`, send `QMAP_DFC_CONFIG`, and hook `rmnet.ko` mux→vnd mapping for per-bearer `seq_num`/`grant_size` tracking. **Risk**: couples `fx3_rmnet_ctl` to `rmnet.ko` internals (currently upstream-clean).
4. **Orthogonal P1 Fix — Warm-SSR Recovery (`mhi_pci_generic` / `qcom_esoc`)**: Even with perfect QMAP, any future modem restart (`pm-service` vote drop or SSR) currently hits `pci_try_reset_function() = -25` and `rproc_boot failed: -5` because `mhi_pci_generic` tries PCIe FLR on an already powered-down SDX55M without coordinating PCIe link remove/rescan with `qcom_esoc`. Fixing warm-SSR (or preventing `esoc0` power-down without PCIe link teardown/re-enum) is the only way to make modem recovery survive without a cold boot.

### Option (d): Userspace-Side (`qcrild` / `per_mgr` / Telephony) Workaround — **SUPPLEMENTARY ONLY**
- **Scope**: Suppress Android's `DataStallRecovery` / `DataNetworkController` radio-restart escalation (e.g., carrier/overlay or `persist.vendor.radio.*` tuning) so repeated `ctnet` failures do not cause `pm-service` to drop the `esoc0` power-up vote.
- **Pros**: Mitigates Incident B's irreversible modem death while Option (b)/(c) are developed.
- **Cons / Risks**: Does **not** fix the 70 s teardown hang or genuine `mdm_errfatal` (Incident A); leaves `ctnet` stuck in `NO_RETRY_FAILURE` until manual intervention; risks masking genuine radio hangs.

---

## 6. Secondary Assessment: WiFi HDD Stop Path Robustness (Factory `b6adc329`)

**Question**: Could a future WiFi-off wedge via `qdf_wait_for_event_completion` still occur on factory `qca_cld3_wlan.ko` (`b6adc329`) after the modem fix?

- **Direct Evidence**:
  1. `WCNSS_qcom_cfg.ini` (`202fbf62`) verified on host (`/home/bruce/vendor-build-20261208/vroot2/vendor/firmware/wlan/qca_cld/qca_cld3_wlan/WCNSS_qcom_cfg.ini:297-299`):
     - Line 297: `gInterfaceChangeWait=0` (disables idle-PSOC shutdown in `hdd_psoc_idle_timer_start()`, `wlan_hdd_main.c:12496-12502`).
     - Line 298: `gRuntimePM=0` (disables runtime-PM auto-suspend through the empty `cnss_auto_suspend` stub, `PROGRESS.md:14179-14180`).
     - Line 299: `END` (both keys are **before** `END`, so the parser applies them).
  2. Live proof from Incident A (`slot_122732`, lines 18373–18704): When WiFi was turned OFF at `291.370s`, `vdev 1` and `vdev 0` were destroyed cleanly (`291.604s`, `291.913s`), `hdd_psoc_idle_timer_start: psoc idle timer is disabled` was logged (`291.913s`), and background scan `40966` completed cleanly (`293.296s`, 15 BSS) — **zero `qdf_wait_for_event_completion` hang**.
- **Residual Risk (Low, bounded)**:
  - Normal UI WiFi OFF/ON toggling does **not** trigger PSOC shutdown or runtime-PM suspend on `b6adc329 + 202fbf62`, so a `qdf_wait_for_event_completion` wedge on UI WiFi-off is **unlikely** once the modem issue is resolved.
  - **Remaining edge cases to avoid**: (1) `rmmod qca_cld3_wlan` live (still forbidden); (2) deep system suspend (`s2idle` → `wlan_hdd_bus_suspend`/`resume`, since `gEnableLpassSupport=1` in stock ini and `s2idle` currently exits in ~65 ms per `PROGRESS.md:15068`); (3) any future KSU bind-mount of `WCNSS_qcom_cfg.ini` without `u:object_r:vendor_firmware_file:s0` (`WIFI_INCIDENT_20261209.md:29-42`).

---

## 7. Recommended Execution Sequence (Coordinator Action Plan)

1. **Cold boot recovery first (current device has dead modem `remoteproc3: offline`, MHI `28 → 5`)**:
   - Note: `bc2225` slot 1 is already captured at `/tmp/opencode/neon-cap-20261209-1243/slot_live_bc2225_slot1.bin` and will also be auto-snapshotted by `fx3-boot-snapshot.sh` on next boot.
   - Perform cold boot (power off / bootloader restart; avoid plain `adb reboot` if display-hang risk applies). Verify MHI channels recover (`~28` devices including `mhi1_RMNET_CTL`) before any flash.
2. **Step 1 — Single-variable falsification test (Option (a), requires user approval)**:
   - Flash already-packed `vendor-stub-test.img` (`6cf8044f504b14d18677c4f494f393fdf1b22e18cd53a7235cf5eb82cff58d51`) via `fastbootd`, cold boot.
   - Rollback: `vroot2` (`f5112a3b`) or `vendor-restored-shipped.img` (`52dca9f8`).
   - Run the Regression Matrix (§8) Cycles 1–3 (cold boot + WiFi-off cellular promotion + WiFi-on cellular teardown).
   - **Decision Gate 1**:
     - **0 `mdm_errfatal` on stub** → **H1 CONFIRMED** (stage1 ctl ACK caused Incident A). Proceed to Step 2.
     - **`mdm_errfatal` reproduces on stub** → **H1 FALSIFIED**. Stop QMAP ACK work; investigate H3 (`fx3_mhi_net` / `rmnet.ko` / `qrtr` capture).
3. **Step 2 — Deploy hardened Stage1b (Option (b), requires user approval)**:
   - Patch out the `RMNET_CTL` UL fallback for `QMAP_DFC_IND` in `fx3_rmnet_ctl.c` (5-line diff), rebuild + ABI/CRC/CFI check, repack `vendor.img` on `vroot2` base with factory `qca_cld3_wlan` (`b6adc329`) + stock ini (`202fbf62`), flash via `fastbootd`, cold boot.
   - Run full Regression Matrix (§8) and inspect `/sys/kernel/debug/fx3_rmnet_ctl/stats`:
     - If teardown `< 2 s` and 0 `mdm_errfatal` → **SOLVED** (keep Stage1b).
     - If teardown still `> 2 s` and `rx_ind_tx_down > 0` → proceed to **Option (c) Stage 2a** (queue stop/wake on `tx_down`).
     - If teardown still `> 2 s` and `rx_ind_tx_down == 0, rx_end_marker == 0` → evaluate **Option (c) Stage 3** (`dfc_qmi` `DFC_CONFIG`) vs staying on stub/Stage1b + Option (d) recovery guard.
4. **Parallel P1 Track**: Investigate `mhi_pci_generic` `-25` / `esoc0` `-5` warm-SSR failure so a future userspace radio-restart never bricks the modem until cold boot.

---

## 8. Regression-Prevention Validation Matrix

Every candidate vendor image (`vendor-stub-test.img` `6cf8044f`, hardened Stage1b, etc.) MUST pass all applicable gates before acceptance. **No `svc data` toggles or live `rmmod`/`insmod` during testing.**

| Gate | Test Case | Pass Criteria | Fail Criteria | Evidence Commands |
|---|---|---|---|---|
| **G1** | **Cold-boot Baseline** (×2 cold boots) | `boot_completed=1` (< 90 s); `SELinux=Enforcing`; `mhi` devices `≥ 25` incl. `mhi1_RMNET_CTL`; `remoteproc3 (esoc0)=running`; `gsm.version.baseband=Q_V1_P14,Q_V1_P14`; `gsm.sim.state=LOADED,ABSENT` or `READY,ABSENT`; `wlan0` UP + DHCP; `fx3_rmnet_ctl.ko` + `qca_cld3_wlan.ko` sha256 match target | MHI `< 20`, `esoc0 offline`, SIM `UNKNOWN`, no `wlan0`, hash mismatch | `sha256sum /vendor/lib/modules/5.15/{fx3_rmnet_ctl,qca_cld3_wlan}.ko`; `ls /sys/bus/mhi/devices/ \| wc -l`; `cat /sys/class/remoteproc/remoteproc3/state`; `getprop gsm.sim.state`; `ip -br addr show wlan0` |
| **G2** | **WiFi-Off → Cellular Promotion** (×3 cycles, 60 s dwell each, **capture `dmesg` + `stats` before & after**) | WiFi disconnects cleanly (`psoc idle timer is disabled`, no `qdf_wait` hang); `ctnet` connects on `rmnet_data*` in `< 10 s`; `ping -c3 -W3 223.5.5.5` via `rmnet_data*` **3/3**; **0 `mdm_errfatal`**; **0 `esoc0: power-up vote dropped`**; MHI count unchanged | Any `mdm_errfatal`, AP wedge/USB drop, `ctnet` `ERROR_UNSPECIFIED`/`NO_RETRY_FAILURE`, ping loss | `dmesg \| grep -E "mdm_errfatal\|power-up vote\|Recovery failed\|qdf_wait"`; `ip route get 223.5.5.5`; `ping -c3 -W3 223.5.5.5`; `dumpsys telephony.registry \| grep notifyDataConnectionForSubscriber \| tail -10` |
| **G3** | **WiFi-On → `ctnet` Teardown Timing** (×3 cycles) | **Stub (`6cf8044f`)**: diagnostic only (record exact `DISCONNECTING → DISCONNECTED` duration; expected ~70 s, must NOT trigger `PENDING_TEAR_DOWN_ALL` if spaced ≥ 90 s). **Stage1b+**: `DISCONNECTING → DISCONNECTED` **`< 2.0 s`**, 0× `qmi_client_send_msg_sync returns -3`, 0× `respErr=5`, IMS `rmnet_data1` remains `CONNECTED` | **Stage1b+**: teardown `> 5 s`, `rc=-3`, `PENDING_TEAR_DOWN_ALL`, IMS lost | `dumpsys telephony.registry \| grep notifyDataConnectionForSubscriber \| tail -15`; `logcat -b radio -d -v time \| grep -E "deactivateDataCall\|qmi_client_send_msg_sync returns\|respErr\|PENDING_TEAR_DOWN" \| tail -30` |
| **G4** | **QMAP Counter Integrity** (Stage1b+ only) | `rx_invalid=0`, `rx_err=0`, `tx_err=0`, `in_reset=0`; `tx_inband_ack == rx_dfc_ind` (steady-state); `tx_ctl_fallback == 0` (hardened Stage1b); record `rx_end_marker`, `rx_ind_txinfo`, `rx_ind_tx_down`, `rx_ind_grant_bytes` | `in_reset > 0`, `tx_err > 0`, `tx_ctl_fallback` growing during data | `cat /sys/kernel/debug/fx3_rmnet_ctl/stats` |
| **G5** | **Errfatal Absence Soak** (10 min post-cycle) | 10 min continuous uptime after final WiFi-off/on cycle with WiFi ON + IMS `CONNECTED`, 0 `mdm_errfatal`, 0 `esoc0` vote drops, MHI count stable, `adb` responsive | Any modem crash, SSR loop, or USB/ADB freeze | `cat /proc/uptime`; `ls /sys/bus/mhi/devices/ \| wc -l`; `dmesg \| grep -E "mdm_errfatal\|esoc0\|Recovery failed"` |

---

## 9. Risks & Blockers

1. **Modem currently dead on device (`bc2225`)**: Cannot run any modem validation until a cold boot restores `esoc0` (`remoteproc3`) and MHI channels (`28` devices).
2. **Reboot hang hazard**: Plain `adb reboot` intermittently black-hangs on this port (`PROGRESS.md:14995`); coordinate cold boot / `fastbootd` entry with physical button fallback if needed.
3. **Single-device constraint (`7f95dee9`)**: Every flash requires explicit user approval with hash + rollback image (`vroot2` `f5112a3b` or `vendor-restored-shipped.img` `52dca9f8`).
4. **No AMSS internal crash log**: Without SDX55M ramdump decoding, H1 vs H3 cannot be distinguished from host logs alone — the `vendor-stub-test.img` (`6cf8044f`) single-variable test is the fastest, cleanest discriminator.

---

## Appendix: Device Commands & Timestamps Executed (Read-Only, 2026-12-09 CST)

All commands were strictly read-only (`adb devices`, `adb shell` state reads, `dmesg`/`logcat`/`dumpsys` pulls, `slot.bin` pull, and `dd` read of `opporeserve5` slot 1). No partitions, sysctls, properties, services, or modules were modified.

- `12:41:51 CST`: `adb devices -l` → `7f95dee9 device product:PEDM00`
- `12:42:08 CST`: Live state dump (`/tmp/opencode/neon-cap-20261209-1243/live_state.txt`): uptime `887.99s`, `MHI` 5 devices (`mhi0*`, `mhi1` only), `remoteproc3: esoc0 offline`, `CNSS` `0x6c00107 (FW_READY|DRIVER_PROBED)`, `gsm.sim.state=UNKNOWN,UNKNOWN`, `/sys/kernel/debug/fx3_rmnet_ctl/stats` absent (removed at `450.734s`).
- `12:42:xx CST`: Pulled `dmesg_live.txt` (130 K), `logcat_radio.txt` (1.3 M, starts `12:34:51.030`), `logcat_main_sys.txt` (1.7 M, starts `12:30:10.745`), `/data/local/tmp/fx3_crash/20261209-122732/slot.bin` (2.0 M → `slot_122732_timeline.txt`, 18,968 lines).
- `12:43:xx CST`: Read `/dev/block/sdf17` (`opporeserve5`) header (`bootcount=0x08b1 = 2225`, `PHOENIX2.0`) and live slot 1 (`skip=1537 count=512` → `slot_live_bc2225_slot1.bin` → `slot_live_bc2225_slot1_timeline.txt`, 18,540 lines, uptime `249.883s–931.303s`).
- `12:43:27 CST`: Pulled `dumpsys telephony.registry | grep notifyDataConnectionForSubscriber` (`telephony_data_history.txt`, 22 transitions from `12:29:03` to `12:34:51`) and `ps -ef` (`pm-service` pid 1014, `qcrild` 6787/6789, `ims_rtp_daemon`/`imsdatadaemon` restarted at `12:34:50`).
