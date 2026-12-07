# S7 — QMI_IPA Probe Matrix & `fx3_mhi_net` / `fx3_rmnet_ctl` Live Test

**Date:** 2026-12-07 19:13–19:16 CST  
**Device:** Find X3 `PEDM00` (`192.168.144.247:5555`), same live AMSS session (`uptime 1:38`, zero reboots, zero unloads).

## 1. Root-Cause Verdict

1. **`QMI_IPA_INIT_MODEM_DRIVER_REQ_V01 (0x0021)` is NOT part of the APQ↔SDX55M protocol — ruled out by both source and live test:**
   - **Source proof:** `oneplus11_a16/vendor/qcom/opensource/dataipa/drivers/platform/msm/ipa/ipa_v3/ipa_qmi_service.c:1776-1781`:
     ```c
     if (ipa3_is_apq()) {
         ipa3_qmi_modem_init_fin = true;
         return;
     }
     ```
     On APQ (`SM8250 + SDX55M`), the AP `ipa` driver never sends `0x0021` to SDX55M MPSS; SDX55M's own APSS (Node 2) owns and initializes SDX55M's IPA.
   - **Live matrix proof (`s7c-qmi-ipa-matrix.txt`):**
     - Node 3 Port 17 (`service=49, inst=2`): `0x0021` timed out for all `platform_type` values (`3=MSM_ANDROID, 6=LE_MHI, 2=LE, 1=TN`); `0x0020` (empty) returned `RESULT=1 ERR=0x0030(48)`.
     - Node 2 Port 20 (`service=49, inst=1`): `0x0020 (tlv10=1)` and `0x0021 (plat=6)` returned `RESULT=1 ERR=0x0005(5)`.
     - `qrtr-lookup` before/after: **unchanged**.
   - **Answer to "是否只需轻量探针":** **NO.** A lightweight userspace `QMI_IPA` probe does not unlock `QMI_DMS(2)`.

2. **Upstream-ABI `fx3_rmnet_ctl.ko` + `fx3_mhi_net.ko` (`s7d-*`, `s7e-*`):**
   - Offline build & ABI verification (`s7d-verify-modules.txt`):
     - `fx3_mhi_net.ko`: exact vermagic, `31/31` modversions matched, `0` unresolved, `0` CRC mismatch.
     - `fx3_rmnet_ctl.ko`: exact vermagic, `16/16` modversions matched, `0` unresolved, `0` CRC mismatch.
   - Live `insmod` with zero unloads (`s7e-mhi-net-rmnet-ctl-live.txt`):
     - `fx3_rmnet_ctl.ko` (`rc=0`) **probed cleanly** on `mhi1_RMNET_CTL` (ch 109/110). `qrtr-lookup` unchanged.
     - `fx3_mhi_net.ko` (`rc=0`) failed probe on `mhi1_IP_HW0` with `-22` (`-EINVAL`) + `101/100: Failed to reset channel, still resetting` because `fx3_sdx55m_mhi_events[8]` (ch 101) has `.client_managed = true`, which upstream `mhi_net.c` does not drive.
   - Post-run health (`s7f-post-health.txt`): `mhi1` healthy, `QMI_TEST` (`service=15`) **PASS**, `IRQ 506=0`, `IRQ 507=1`, zero oops/SMMU/AER/AVC.

3. **Secondary note:** `oemnvbkdaemon` (`pid 24715`) remains a zombie under `mdm_helper` (expects `/dev/block/bootdevice/by-name/mdm_oem_dycnvbk`, which is absent while `mdm1oemnvbktmp` exists). No partition writes performed.

## 2. Gate Status

| Gate | Criterion | Status |
|---|---|---|
| MPSS service plane | `qrtr-lookup` shows `QMI_DMS (2)` | **NOT UNLOCKED** (Node 3 still 10 early services) |
| RIL plane | `gsm.version.baseband` & `gsm.sim.state` non-empty | **NOT UNLOCKED** (`vendor.radio.qcril_pre_init_lock_held=1`) |
| Data plane (optional) | `rmnet_mhi0` netdev present | **NOT UNLOCKED** (`mhi1_IP_HW0` probe `-22` due to ER8 `client_managed=true`) |

## 3. Single Next Action

On the next clean boot (avoiding live `mhi_pci_generic` unload), test `mhi_pci_generic.ko` with `fx3_sdx55m_mhi_events[8].client_managed = false` so `fx3_mhi_net.ko` binds `mhi1_IP_HW0` → `rmnet_mhi0` cleanly alongside `fx3_rmnet_ctl.ko`, AND capture `ks` (`pipe_10`) / `tftp_server` verbose logs during AMSS boot (`persist.vendor.kickstart.verbose=1`) to definitively separate whether MPSS is waiting on `IP_HW0` data-channel start or on EFS/NV (`ks`/`oemnvbk`).

## 4. Evidence Files

`s7a-qmi-ipa-probe.c`, `s7a-offline-stop.md`, `s7b-qmi-ipa-probe-run.txt`, `s7c-qmi-ipa-matrix.c`, `s7c-qmi-ipa-matrix.txt`, `s7d-build-mhi-net.log`, `s7d-build-rmnet-ctl.log`, `s7d-verify-modules.txt`, `s7e-mhi-net-rmnet-ctl-live.txt`, `s7f-post-health.txt`, `s7-report.md`.
