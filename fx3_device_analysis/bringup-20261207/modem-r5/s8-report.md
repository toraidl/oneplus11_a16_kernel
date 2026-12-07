# S8 — Planned Reboot, Fixed `mhi_dev_uci` + `mhi_pci_generic(r5)` + `rmnet_mhi0` Bring-Up

**Date:** 2026-12-07 19:19–19:23 CST  
**Device:** Find X3 `PEDM00` (`192.168.144.247:5555`), planned `adb reboot` completed cleanly (~60s reconnect).

## 1. Key Results

1. **Data-plane `mhi1_IP_HW0 -> rmnet_mhi0` UNLOCKED:**
   - Built & ABI-verified `mhi_pci_generic.ko` (`fx3-sdx55m-r5`, sha256 `06ef2cf1b5b87cdd86fbc09707bfec604f34f3dc4b7b502ed1ef3a2eb590f82f`) with `fx3_sdx55m_mhi_events[8].client_managed = false` (`s8b-verify-mhi-pci-r5.txt`: exact vermagic, `74/74` matched, `0` unresolved, `0` CRC mismatch; patch `patches/0002-mhi-pci-generic-ev8-host-managed.patch`).
   - Re-executed S1→S2→S3 using fixed `mhi_dev_uci.ko` (`acd5863c886eacb09b84f6e685ea61ebaaded09aa459b49221004f8016021aed`) + new `mhi_pci_generic.ko max_stage=4`: `remoteproc3=running`, `subsys0=ONLINE` in 4s.
   - Loaded `fx3_rmnet_ctl.ko` (`rc=0`) and `fx3_mhi_net.ko` (`rc=0`):
     - `mhi1_RMNET_CTL -> fx3_rmnet_ctl`
     - `mhi1_IP_HW0 -> mhi_net`
     - `rmnet_mhi0` created and brought UP (`ip link set rmnet_mhi0 up` → `rc=0`, `<POINTOPOINT,NOARP,UP,LOWER_UP>`, MTU 16384).
2. **MPSS cellular QMI services STILL ABSENT (crucial elimination):**
   - Even with `mhi1_IP_HW0 -> rmnet_mhi0 UP` + `mhi1_RMNET_CTL -> fx3_rmnet_ctl` + `QMI_TEST PASS` + `ks` running on `pipe_10`, `qrtr-lookup` on Node 3 remains unchanged (10 early services ending at `34 Coexistence`, port 22; **no `1(WDS) / 2(DMS) / 3(NAS) / 9(VOICE) / 11(UIM) / IMS(67)`**).
   - Therefore `qcrild` was NOT restarted (per brief: only restart if `DMS(2)` appears); `gsm.version.baseband` / `gsm.sim.state` remain empty and `vendor.radio.qcril_pre_init_lock_held=1`.
3. **Health:** `QMI_TEST` (`service=15`) **PASS**, `IRQ 506 (errfatal)=0`, `IRQ 507 (status)=1`, zero oops / SMMU / AER / AVC.
4. **Secondary note:** `mdm_helper` spawned both `ks -m -p /dev/mhi_0306_02.01.00_pipe_10 ... -g mdm1` (running) and `oemnvbkdaemon` (exited immediately as zombie `[oemnvbkdaemon]`, pid `12299`).

## 2. Gate Status

| Gate | Criterion | Status |
|---|---|---|
| Data plane (optional) | `rmnet_mhi0` netdev present & UP | **UNLOCKED** (`mhi1_IP_HW0 -> mhi_net`, `rmnet_mhi0` UP) |
| MPSS service plane | `qrtr-lookup` shows `QMI_DMS (2)` | **NOT UNLOCKED** |
| RIL plane | `gsm.version.baseband` & `gsm.sim.state` non-empty | **NOT UNLOCKED** |

## 3. Eliminated Hypotheses & Single Next Action

We have now definitively eliminated:
- `QMI_IPA (service=49)` (APQ early-return + `s7c` matrix)
- `mhi1_RMNET_CTL` (`fx3_rmnet_ctl` bound)
- `mhi1_IP_HW0` / `rmnet_mhi0` (`mhi_net` bound & interface UP)
- `qcrild` / SELinux / `qrtr_mhi` (`QMI_TEST` PASS, zero AVCs)

**Single next action:** Inspect SDX55M MPSS boot progression directly (read-only on this live AMSS session) by comparing Node 1 AP QMI services + `/sys/kernel/debug/ipc_logging/qrtr_ns/log` (what services Node 3 MPSS looks up during boot) and `tftp_server` / `mdm_helper` / `mhi1_DIAG` / `oemnvbkdaemon` behavior against stock 4.19, to identify the exact missing host service or NV/EFS handshake that gates MPSS cellular QMI registration (`DMS/NAS/WDS/UIM`).

## 4. Evidence Files

`s8a-pre-reboot.txt`, `s8b-build-mhi-pci-r5.log`, `s8b-verify-mhi-pci-r5.txt`, `s8c-s1-s2.txt`, `s8d-amss-mhi-net.txt`, `s8e-rmnet-up-and-ks-log.txt`, `s8f-post-state.txt`, `s8-report.md`, `patches/0002-mhi-pci-generic-ev8-host-managed.patch`.
