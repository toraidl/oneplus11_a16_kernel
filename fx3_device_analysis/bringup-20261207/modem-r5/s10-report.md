# S10 — Option A (`SERVREG`/`PDC`) & Option B (Quiet-`qcrild` Boot Window): FULL BASEBAND & RIL UNLOCKED

**Date:** 2026-12-07 19:29–19:35 CST  
**Device:** Find X3 `PEDM00` (`192.168.144.247:5555`).

## 1. Breakthrough Summary — ALL THREE GATES UNLOCKED

| Gate | Criterion | Status |
|---|---|---|
| MPSS service plane | `qrtr-lookup` shows `QMI_DMS (2)` | **UNLOCKED** — 40+ cellular services live on Node 3 (`WDS(1)`, `DMS(2)`, `NAS(3)`, `QOS(4)`, `WMS(5)`, `AUTH(7)`, `AT(8)`, `VOICE(9)`, `CAT(10)`, `UIM(11)`, `PBM(12)`, `LOC(16)`, `IMSS(18)`, `IMSA(33)`, `DSD(42)`, etc.) |
| RIL plane | `gsm.version.baseband` & `gsm.sim.state` non-empty | **UNLOCKED** — `gsm.version.baseband = Q_V1_P14,Q_V1_P14`, `gsm.sim.state = ABSENT,ABSENT`, `gsm.current.phone-type = 1,1`, `vendor.radio.qcril_pre_init_lock_held = 0` |
| Data plane | `rmnet_mhi0` netdev present | **UNLOCKED** — `mhi1_IP_HW0 -> mhi_net` (`rmnet_mhi0`), `mhi1_RMNET_CTL -> fx3_rmnet_ctl` |

**Health (`s10f-post-unlock-verify.txt`):** `remoteproc3=running`, `subsys0=ONLINE`, `IRQ 506 (errfatal)=0`, `IRQ 507 (status)=1`, `IRQ 511=2403` (active QMI traffic), zero oops / SMMU / AER / SELinux AVC.

## 2. Option A (Pre-Reboot, Zero-Reboot Read-Only Probe — `s10a-servreg-pdc-out.txt`)

- `SERVREG_LOC` (`1:16404`, `tms/servreg`): returned 6 domains including `mdm/modem/root_pd` (`inst=165`).
- `SERVREG_NOTIF` (`3:2`, `inst=165`): reported `mdm/modem/root_pd` = `DOWN(0x1fffffff)` (and `wlan_pd`/`audio_pd`/`oem_pd` = `UNINIT(0x7fffffff)`).
- `PDC` (`3:16`, `LIST_CONFIGS`): returned `RESULT=1 ERR=0x0011`.

## 3. Option B (Planned Reboot + Quiet `qcrild` Window — `s10b`..`s10f`)

1. Quiesced `vendor.qcrild`, `vendor.qcrild2`, and `vendor.ims_rtp_daemon` **before** S1/S2/S3.
2. Loaded `qcom_esoc.ko`, `fx3_esoc_subsys_shim.ko`, restarted `vendor.mdm_helper`, started `remoteproc3`, then loaded fixed `mhi_dev_uci.ko` (`acd5863c...`), `mhi_pci_generic.ko` (`06ef2cf1...`, `max_stage=4`), `fx3_rmnet_ctl.ko`, and `fx3_mhi_net.ko`.
3. `s10b-qrtr-ns-boot-window.txt` captured the entire 639-line boot window:
   - `t=98.338..98.348s`: Node 2 & Node 3 registered early platform services including `SSCTL` (`[0x2b:0x1002]@[0x2:0x36]`, service 43, ver 2, inst 16).
   - `t=98.364..98.365s`: Node 2 registered `14 (Remote file system service)` (`[0xe:0x201]@[0x2:0x5d]`) and `5003` (`[0x138b:0x1]@[0x2:0x5e]`) — **neither had ever appeared in S5–S8!**
   - `t=99.658..100.157s`: Node 3 registered **all cellular QMI services** (`VOICE(9)`, `NAS(3)`, `CAT(10)`, `UIM(11)`, `WDS(1)`, `QOS(4)`, `AT(8)`, `WMS(5)`, `DSD(42)`, `DMS(2)`, `AUTH(7)`, `IMSA(33)`, `IMSS(18)`, `LOC(16)`, etc.).
4. Restored `vendor.qcrild`, `vendor.qcrild2`, `vendor.ims_rtp_daemon` → `qcrild` immediately bound `QMI_DMS(2)` and populated `gsm.version.baseband = Q_V1_P14,Q_V1_P14`, `gsm.sim.state = ABSENT,ABSENT`, and cleared `vendor.radio.qcril_pre_init_lock_held = 0` (`s10e-live-ril-check.txt`, `s10f-post-unlock-verify.txt`).
5. Extra observation points:
   - **SSCTL(43):** Registered cleanly at `t=98.341s` with `inst=16` (`[0x2b:0x1002]@[0x2:0x36]`), matching expected `esoc0` instance `16`. (dmesg `sysmon` lines scrolled out due to `FX3E5C9 qrtr_data_ingress` debug logs during active QMI burst.)
   - **EFS/RFS (`ks` & `tftp_server`, `s10d`):** `ks` on `pipe_10` had `read_bytes=0, write_bytes=0` (idle in `do_select`), while `tftp_server` actively served RFS (`read_bytes=442368, write_bytes=4096`).

## 4. Root-Cause Conclusion (Confirmed vs Hypothesis)

- **Confirmed:** The **sole operational difference** between S8 (MPSS stuck at 10 early services, no `DMS`) and S10 (full 40+ cellular services + `gsm.version.baseband = Q_V1_P14,Q_V1_P14`) was **quiescing `vendor.qcrild`, `vendor.qcrild2`, and `vendor.ims_rtp_daemon` prior to ESOC/MHI bring-up**, then starting them after `remoteproc3=running`.
- **Mechanism (aligned with stock `qcrild.rc`):** On stock 4.19, `qcrild`/`qcrild2` are marked `disabled` in `/vendor/etc/init/qcrild.rc` and only start *after* ESOC/MHI/modem bring-up via cold-boot `vendor_modprobe`. During manual post-boot bring-up (S5–S8), `qcrild`/`qcrild2`/`ims_rtp_daemon` were already running and hammering `qrtr_ns` (~6 `NEW_LOOKUP`/`DEL_CLIENT` cycles/sec) during `mhi1_IPCR` initial `HELLO`/service sync, preventing Node 2 (`14 RFS`, `5003`) and Node 3 cellular QMI services from completing registration.

## 5. Single Minimal Proposed Fix & Rollback (Not Executed)

- **Minimal fix (production cold-boot integration per `MODULE_LAYOUT.md`):**
  1. Ship the 6 verified 5.15 modules (`qcom_esoc.ko`, `fx3_esoc_subsys_shim.ko`, fixed `mhi_dev_uci.ko` `acd5863c...`, `mhi_pci_generic.ko` r5 `06ef2cf1...`, `fx3_rmnet_ctl.ko`, `fx3_mhi_net.ko`) in `/vendor/lib/modules/5.15/` so `vendor_modprobe` loads them at early boot **before** `vendor.mdm_helper` / `vendor.qcrild` start (matching stock startup ordering).
  2. For any live/manual bring-up script before packaging, enforce the exact sequence: `stop vendor.qcrild && stop vendor.qcrild2 && stop vendor.ims_rtp_daemon` → S1–S3 + `fx3_rmnet_ctl` + `fx3_mhi_net` → wait `remoteproc3=running` + 3s → `start vendor.qcrild && start vendor.qcrild2 && start vendor.ims_rtp_daemon`.
- **Rollback:** Revert the 6 `.ko` files from `/vendor/lib/modules/5.15/` (or for live script, simply reboot).

## 6. Evidence Files

`s10a-servreg-pdc-probe.c`, `s10a-servreg-pdc-out.txt`, `s10b-boot-run.txt`, `s10b-qrtr-ns-boot-window.txt`, `s10c-dmesg-sysmon-mhi.txt`, `s10d-ks-efs-servreg.txt`, `s10e-live-ril-check.txt`, `s10f-post-unlock-verify.txt`, `s10-report.md`.
