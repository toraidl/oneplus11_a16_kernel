# S6 — RIL / `qcrild` Pre-Init Hang Root Cause Analysis

**Date:** 2026-12-07 17:51–18:01 CST  
**Device:** Find X3 `PEDM00` (`7f95dee9`), live AMSS session (zero reboots, zero unloads, zero module changes).

## Summary

`qcrild` is **not** blocked by `vendor.radio.qcril_pre_init_lock_held`, **not** blocked by SELinux, and **not** blocked by a broken QRTR link.  
Instead, **`QMI_DMS` (`service=2`), `QMI_NAS` (`service=3`), `QMI_WDS` (`service=1`), `QMI_UIM` (`service=11`), and `QMI_VOICE` (`service=9`) are never registered by SDX55M MPSS (Node 3) in `qrtr_ns`**, so `qcrild`'s `core_init` thread polls `SVC[0x2:0x0]` every 1 second forever and never leaves pre-init.

## Proven Findings (with evidence)

1. **`vendor.radio.qcril_pre_init_lock_held=1` is a symptom, not the blocker:**
   - Owned exclusively by `/vendor/lib64/libril-qc-hal-qmi.so` (`QCRIL_PRE_CLIENT_INIT_WAKE_LOCK_HELD_PROP`, `s6a-qcril-inspect.txt`, `s6g-qrtr-tftp-qcril.txt`).
   - `debuggerd -b 7196` (`s6b-qrtr-and-backtrace.txt`) shows `core_init` (`sysTid=12575`) actively looping in `qmi_ril_core_init_kicker_thread_proc()` → `sleep(1)`.
   - `/sys/kernel/debug/ipc_logging/qrtr_ns/log` (`s6b-qrtr-and-backtrace.txt`, `s6m-netmgr-unix-qrtr.txt`) proves `qcrild` (both slots) and `ims_rtp_daemon` send `cmd:0xa` (`QRTR_TYPE_NEW_LOOKUP`) for `SVC[0x2:0x0]` (`QMI_DMS`) every 1 s, receive empty results, close the client port (`cmd:0x6`), and retry.
   - Because `qmi_client_init_instance(DMS)` never succeeds, `qcrild` never clears `vendor.radio.qcril_pre_init_lock_held` and never replies to `RADIO_POWER`.

2. **QRTR / `qrtr_mhi` (`mhi1_IPCR`) transport and SELinux are healthy:**
   - `/vendor/bin/qmi-framework-tests/qmi_test_mt_client_init_instance -i 0 -n 1 -t 1 -d 2000` **PASSED** against `QMI_TEST` (`service=15`, Node 2/3) (`s6i-qmi-test-and-fds.txt`).
   - `qcrild` (`u:r:rild:s0`) reaches `qrtr_ns` every second with zero AVC denials.
   - `pm-service` (`pid 23664`) holds `/dev/subsys_esoc0` open (`fx3_esoc_subsys_shim` refcount=2); `tftp_server` served MPSS (`/mnt/vendor/persist/rfs/mdm/mpss` updated at 17:45); `rmt_storage` being stopped is stock on `ro.baseband=mdm` (`dmesg-stock-150s.txt:4591`).
   - SDX55M is still alive (`IRQ 506 errfatal=0`, `IRQ 507 status=1`, `IRQ 510=535`, `IRQ 511=203`).

3. **Exact gap: SDX55M MPSS stopped after early QRTR services and never registered cellular QMI services (`DMS/NAS/WDS/UIM/VOICE/IMS`):**
   - Live `/vendor/bin/qrtr-lookup` (`s6d-qrtr-lookup.txt`, `s6o-rc-and-qrtr-recheck.txt`) shows only 15 early SDX55M services (all arrived at `598.977–598.993 s`):
     - Node 2 (SDX55M APSS): `15` (Test), `20` (Core sound), `43` (SSCTL, inst 16), `49` (IPA, inst 1), `6001`.
     - Node 3 (SDX55M MPSS): `66` (SERVREG), `15` (Test), `21` (EFS), `24` (TMD), `23` (TS), `22` (Time), `36` (PDC), `49` (IPA, inst 2), `17` (SAR), `34` (COEX, port 22).
   - **Stock 4.19 comparison** (`stock-noise-baseline-20261203/dmesg-stock-150s.txt:5570-5647`):
     - `29.618–29.670 s`: `mhi_netdev` (`rmnet_mhi0` on `IP_HW0`), `ipa` (`ipa3`/`rmnet_ipa3` on `service=49`), and `rmnet_ctl` (`RMNET_CTL`) probe on `mhi`.
     - `29.720 s`: `COEX` (`node 3 port 22`) and `SSCTL` (`node 2 port 54`) arrive (identical to our 5.15).
     - `31.179–31.234 s` (+1.45 s): `oem_qmi`, `uim_qmi` (`service=11`), and `IMS` (`node 3 port 67`) arrive on QRTR Node 3, alongside `DMS/NAS/WDS/VOICE`.
   - **Missing on our 5.15 kernel (`s6e-mhi1-and-daemons.txt`, `s6f-ipa-rmnet-check.txt`):**
     - `mhi1_IP_HW0`, `mhi1_IP_HW0_RSC`, `mhi1_RMNET_CTL`, `mhi1_IP_CTRL` all have `driver -> NONE`.
     - No `ipa` / `rmnet_ipa3` (`/dev/ipa` absent), so nothing ever connects to `service=49` (`QMI_IPA` on Node 2 port 20 / Node 3 port 17) to send `QMI_IPA_INIT_MODEM_DRIVER_REQ_V01`, and no `rmnet_mhi0` / `rmnet_ctl` / `mhi_dtr` exists.
   - **Secondary note:** `oemnvbkdaemon` (`pid 24715`) exited as a zombie under `mdm_helper`; `/odm/bin/oemnvbkdaemon` references `/dev/block/bootdevice/by-name/mdm_oem_dycnvbk` (absent), while `mdm1oemnvbktmp` exists (`s6l-oemnvbk-and-qrtr.txt`).

## Single Next Action

Validate whether SDX55M MPSS unlocks `DMS (2) / NAS (3) / WDS (1) / UIM (11)` over QRTR once **`QMI_IPA_INIT_MODEM_DRIVER_REQ_V01` (`service=49`) and/or `mhi_netdev` (`IP_HW0`) + `rmnet_ctl` (`RMNET_CTL`)** are brought up — fastest non-invasive first probe is an offline-built minimal `QMI_IPA` (`service=49`) / `mhi_netdev` (`rmnet_mhi0`) + `rmnet_ctl` test module cohort (upstream MHI ABI, matching `mhi.ko`) before deciding whether full `dataipa` is required.

## Evidence Files

`s6a-qcril-inspect.txt`, `s6b-qrtr-and-backtrace.txt`, `s6c-tools-and-logs.txt`, `s6d-qrtr-lookup.txt`, `s6e-mhi1-and-daemons.txt`, `s6f-ipa-rmnet-check.txt`, `s6g-qrtr-tftp-qcril.txt`, `s6h-modem-liveness.txt`, `s6i-qmi-test-and-fds.txt`, `s6j-modem-deps.txt`, `s6k2-transport-fast.txt`, `s6l-oemnvbk-and-qrtr.txt`, `s6m-netmgr-unix-qrtr.txt`, `s6n-qrtr-ns-and-daemons.txt`, `s6o-rc-and-qrtr-recheck.txt`, `s6p-rmt-and-init-network.txt`.
