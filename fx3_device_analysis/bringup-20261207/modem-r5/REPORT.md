# Modem bring-up r5 — Teardown Hang Root Cause & Full SDX55M AMSS Bring-up (PASS)

**Date:** 2026-12-07 17:44–17:46 CST  
**Device:** OPPO Find X3 `PEDM00` (`7f95dee9`), kernel `5.15.197-o-g5f6c469e916c-dirty #18 SMP PREEMPT`, SELinux Enforcing, `ro.baseband=mdm`  
**Outcome:** **GO — FULL AMSS BRING-UP ACHIEVED.**  
`ESOC_PWR_ON` → PMX55 SPMI warm reset (`qpnp_pon_modem_pwr_off(PON_POWER_OFF_WARM_RESET)`) → SDX55M PBL → `WAKE#` (GPIO 87 / IRQ 455) → automatic RC2 enumeration (`0002:01:00.0` at 8.0 GT/s x2) → `mhi_pci_generic` (`fx3-sdx55m-r4`) BHI `sbl1.mbn` → `mdm_helper` SAHARA transfer over `/dev/mhi_0306_02.01.00_pipe_2` → `MDM2AP_STATUS` high (IRQ 507) → `MHI_EE_AMSS` → `remoteproc3=running`, `subsys0=ONLINE`, QRTR node 2/3 QMI services live, zero hangs, zero SMMU/AER/oops/AVC.

---

## 1. Root cause of the r4 teardown hang (`p7-esoc-poweron.raw.txt`)

In r4, `p7-esoc-poweron.raw.txt` ran:
```sh
rmmod mhi_pci_generic   # returned 0 (mhi1 torn down cleanly)
rmmod mhi_dev_uci       # hard-hung here; echo start > remoteproc3/state never ran
```

### Exact bug in `mhi_uci.c` (use-after-free + spinlock/list corruption in `mhi_uci_exit`)

Source: `fx3_device_analysis/bringup-20261207/modem-fix/work/uci/mhi_uci.c` (from `oneplus11_a16/kernel_platform/msm-kernel/drivers/bus/mhi/devices/mhi_uci.c`):

1. **Primary bug — `class_destroy()` called BEFORE `mhi_driver_unregister()` (`mhi_uci.c:819-830`):**
   ```c
   static void __exit mhi_uci_exit(void)
   {
       if (mhi_uci_drv.major) {
           unregister_chrdev_region(MKDEV(mhi_uci_drv.major, 0),
                   mhi_uci_drv.major);
           mhi_uci_drv.major = 0;
       }

       class_destroy(mhi_uci_drv.class);      /* line 827: frees class + class->p */

       mhi_driver_unregister(&mhi_uci_driver); /* line 829: triggers mhi_uci_remove() */
   }
   ```
   - Even though `rmmod mhi_pci_generic` had already torn down `mhi1` (SDX55M), **`mhi0` (QCA6390 Wi-Fi, owned by `cnss2`, not `mhi_pci_generic`) was still live** with `mhi0_DIAG` (`/dev/mhi_1101_00.01.00_pipe_4`) and `mhi0_LOOPBACK` (`/dev/mhi_1101_00.01.00_pipe_0`) still bound to `mhi_uci_driver` (proven in `modem-live-r4/p5-sahara.txt:21-30` and `p6-esoc-vote.raw.txt:38-45`).
   - At `mhi_uci.c:827`, `class_destroy(mhi_uci_drv.class)` calls `class_unregister()` (`.kernel-sources/e5-src/drivers/base/class.c:204-209`) → `kset_unregister(&cls->p->subsys)`.
   - `device_add()` (`.kernel-sources/e5-src/drivers/base/core.c:3436-3446`) does **not** take a `class_get()` reference on `cls->p->subsys.kobj`. Therefore `kset_unregister()` immediately drops the refcount to 0 and invokes `class_release()` (`class.c:49-63`), calling `class_create_release(cls)` → `kfree(cls)` (`class.c:214`) and `kfree(cp)` (`class.c:62`, freeing `cls->p` containing `klist_devices` and `mutex`).
   - At `mhi_uci.c:829`, `mhi_driver_unregister(&mhi_uci_driver)` detaches the still-bound `mhi0_LOOPBACK` and `mhi0_DIAG` devices via `mhi_driver_remove()` (`drivers/bus/mhi/host/init.c:1296-1364`) → `mhi_uci_remove()` (`mhi_uci.c:583-624`).
   - Inside `mhi_uci_remove()` at **`mhi_uci.c:603`**:
     ```c
     device_destroy(mhi_uci_drv.class, uci_dev->devt);
     ```
     This passes the **already-freed** `mhi_uci_drv.class` to `device_destroy()` (`drivers/base/core.c:4207-4216`) → `class_find_device()` (`class.c:404-429`) → `class_dev_iter_init()` (`class.c:286-295`) → `klist_iter_init_node(&class->p->klist_devices, ...)` → `spin_lock(&k->k_lock)` on freed/reused `subsys_private` slab memory (and subsequently `mutex_lock(&dev->class->p->mutex)` / `klist_del(&dev->p->knode_class)` in `device_del()` at `core.c:3598-3606`). Spinning on a non-zero poisoned/reused `k_lock` or walking a corrupted `klist_devices` list produces a silent CPU hard lockup with no kernel oops — matching the `opporeserve5` capture (`modem-live-r4/RESERVE5_ANALYSIS.md`).

2. **Secondary teardown bugs in `mhi_uci.c`:**
   - **Missing `.owner = THIS_MODULE` in `mhidev_fops` (`mhi_uci.c:526-533`):** `chrdev_open()` never calls `try_module_get()`, so `rmmod mhi_dev_uci` is not refused with `-EBUSY` even when userspace holds open `/dev/mhi_*_pipe_*` fds.
   - **Wrong chrdev teardown (`mhi_uci.c:821-824`):** `mhi_uci_init()` (`mhi_uci.c:799`) uses `register_chrdev(0, MHI_UCI_DRIVER_NAME, &mhidev_fops)` (which allocates a `cdev` and 256 minors), but `mhi_uci_exit()` calls `unregister_chrdev_region(MKDEV(mhi_uci_drv.major, 0), mhi_uci_drv.major)` instead of `unregister_chrdev(mhi_uci_drv.major, MHI_UCI_DRIVER_NAME)`, leaking the `cdev` and unregistering `major` minors instead of 256.

### Fix patch & offline verification

Patch: `patches/0001-mhi-uci-fix-exit-order-and-fops-owner.patch`
- Adds `.owner = THIS_MODULE` to `mhidev_fops`.
- Reorders `mhi_uci_exit()` to: `mhi_driver_unregister()` → `class_destroy()` → `unregister_chrdev()`.
- Built offline into `work/uci/mhi_dev_uci.ko` (zero warnings, `build-mhi_dev_uci-r5.log`), verified against `../all-exports.symvers` + `$O/Module.symvers` + `$O/vmlinux.symvers` (`verify-mhi_dev_uci-r5.txt`):
  - `vermagic`: `5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64` (exact match)
  - `modversions_checked`: 52, `matched`: 52, `unresolved`: 0, `crc_mismatch`: 0.

---

## 2. Live bring-up sequence executed (zero live unloads)

All four modules were the already-verified `modem-fix/out/*.ko` binaries on device at `/data/local/tmp/mdm/` (hashes verified in `s0-baseline.txt`). Total module loads: 4 (within limit); total unloads: 0.

### Step S0 — Baseline (`s0-baseline.txt`)
- Clean boot (`up 8 min`), `ro.baseband=mdm`, no modem modules loaded, `qpnp_power_on` + `mhi` + `qrtr_mhi` + `qcom_sysmon` + `pci_msm_drv` present.
- Only RC0 (`0000:00:00.0`, `0000:01:00.0` QCA6390) enumerated; RC2 (`0002:*`) absent; `IRQ 455 (msmgpio 87 msm_pcie_wake) = 0`.
- `mhi0`, `mhi0_DIAG`, `mhi0_IPCR`, `mhi0_LOOPBACK` present; `remoteproc0..2` running.

### Step S1 — Load ESOC + SSR shim and attach `mdm_helper` (`s1-esoc-mdmhelper.txt`)
Commands:
```sh
insmod /data/local/tmp/mdm/qcom_esoc.ko          # rc=0
insmod /data/local/tmp/mdm/fx3_esoc_subsys_shim.ko # rc=0
setprop ctl.restart vendor.mdm_helper            # rc=0
```
Observed state:
- `/dev/esoc-0` (`vendor_esoc_device`), `/dev/subsys_esoc0` (`vendor_ssr_device`), `esoc0` = `SDX55M` / `0306_02.01.00`.
- `remoteproc3=esoc0 state=offline`, `subsys0=esoc0 state=OFFLINE`.
- `mdm_helper` (pid 23662) opened `/dev/esoc-0`, called `ESOC_REG_REQ_ENG` (`ESOC_REQ_ENG_ON`), and blocked in `ESOC_WAIT_FOR_REQ` (`esoc-mdm` IPC log).
- `IRQ 506 (mdm errfatal) = 0`, `IRQ 507 (mdm status) = 0`.

### Step S2 — Trigger `ESOC_PWR_ON` with NO MHI PCI driver bound (`s2-esoc-poweron.txt`)
Command (backgrounded because `mdm_rproc_powerup()` blocks in `wait_for_completion_killable_timeout(&mdm_drv->pon_done)` until `ESOC_RUN_STATE`):
```sh
(echo start > /sys/class/remoteproc/remoteproc3/state; echo "rproc_start_rc=$?") \
  >/data/local/tmp/mdm/r5_rproc_start.log 2>&1 </dev/null &
```
Observed state at t+4 s:
- `esoc-mdm` IPC log:
  - `565.066027`: `sdx55m_toggle_soft_reset`: `Doing a Warm reset using SPMI`
  - `565.067083`: `sdx55m_toggle_soft_reset`: `Warm reset done using SPMI` (1.05 ms!)
  - `565.223478`: `Setting AP2MDM_STATUS = 1` → `Queueing the request: ESOC_REQ_IMG` → `Waiting for pon_done notification..`
- **WAKE# asserted and RC2 auto-enumerated** (no manual `debug/enumerate` needed!):
  - `IRQ 455 (msmgpio 87 msm_pcie_wake)` incremented `0 → 1`.
  - `565.105..565.235`: `pci-msm 1c10000.qcom,pcie` trained RC2 link and enumerated `0002:01:00.0` (`15.752 Gb/s`, 8.0 GT/s x2).
- `mdm_helper` received `ESOC_REQ_IMG` (`17:44:57.764`), switched to `SAHARA`, acquired wake_lock, and waited for `/dev/mhi_0306_02.01.00_pipe_2`.
- Device completely responsive, zero errors.

### Step S3 — Load `mhi_dev_uci` + `mhi_pci_generic max_stage=4` (`s3-mhi-sahara.txt`)
Commands:
```sh
insmod /data/local/tmp/mdm/mhi_dev_uci.ko              # rc=0
insmod /data/local/tmp/mdm/mhi_pci_generic.ko max_stage=4 # rc=0
```
Observed state (within 5 seconds):
- `596.504`: `mhi-pci-generic 0002:01:00.0` allocated 18 MSI vectors (`irq[0]=508`), validated 45 channels / 17 events.
- `596.707`: Stage 2 (`mhi1 soc=0:2048 rev=1.64`) → Stage 3 (`bhi_off=0x100`) → Stage 4 (`mhi_async_power_up` → BHI `sdx55m/sbl1.mbn`).
- `mdm_helper` completed SAHARA image transfer over `/dev/mhi_0306_02.01.00_pipe_2` (`ESOC_IMG_XFER_DONE` at `598.640`).
- `598.763`: `MDM2AP_STATUS IRQ received!` (`IRQ 507: 0 → 1`) → `ESOC_BOOT_STATE`.
- `599.641`: `mdm_helper` confirmed `/dev/mhi_0306_02.01.00_pipe_10` (EFS), started `oemnvbkdaemon`, sent `ESOC_BOOT_DONE` → `ESOC_RUN_STATE` → `PON_SUCCESS`.
- `599.657`: `remoteproc remoteproc3: remote processor esoc0 is now up`; background `echo start` exited cleanly (`rproc_start_rc=0`).
- **`remoteproc3=running`, `subsys0=ONLINE`**.
- Full AMSS MHI channel set active: `mhi1_IPCR`, `mhi1_QMI0`, `mhi1_QMI1`, `mhi1_DIAG`, `mhi1_EFS`, `mhi1_DUN`, `mhi1_DCI`, `mhi1_TF`, `mhi1_LOOPBACK`, `mhi1_IP_HW0`, `mhi1_IP_HW0_RSC`, `mhi1_RMNET_CTL`, `mhi1_ADSP_0..3`, `mhi1_SLPI_0..3`, `mhi1_AUDIO_VOICE_0`.
- UCI device nodes created: `/dev/mhi_0306_02.01.00_pipe_{0,4,10,14,16,22,26,32}`.

### Step S4 — Post-bringup verification (`s4-amss-verify.txt`, `s4b-radio-qrtr.txt`, `s4c-qcril-check.txt`)
- **`qrtr_mhi` + `qcom_sysmon` live:**
  - `598.987`: `ssctl_new_server self=SDX55M svc=43 ver=2 inst=16 node=2 port=54` → `decision=accept`.
  - 15+ QMI services announced on `qrtr_ns` from `from_node=2` (nodes 2 & 3: services `15, 17, 20, 21, 22, 23, 24, 34, 36, 43, 49, 66, 6001`) and active bidirectional QRTR traffic (`src=3:* <-> dst=1:*`).
  - `vendor.ims.DATA_DAEMON_STATUS=1` triggered `vendor.ims_rtp_daemon` restart.
- **Health:** ZERO SMMU faults, ZERO PCIe AER, ZERO oops/BUG, ZERO SELinux AVC denials for modem/esoc/mhi/subsys. Device stable and responsive.
- **Minor non-fatal notes for follow-up:**
  1. `598.974`: one non-fatal `voice_mhi_map_pcie_and_send: dma_mapping_error` warning from `q6_dlkm` (audio voice offload channel `AUDIO_VOICE_0` DMA map).
  2. `qcrild` (pids 1744, 1775) started at early boot before the modem came up (`vendor.radio.qcril_pre_init_lock_held=1`, `gsm.version.baseband` not yet populated, no `rmnet_mhi*` netdev yet because `rmnet_ipa`/`mhi_netdev` or `qcrild` restart hasn't run).
  3. `vendor.per_mgr` still does not auto-vote `/dev/subsys_esoc0` on boot (needs either fixing its missing USB peripheral init path or shipping the 4 modules into `/vendor/lib/modules/5.15/` with a boot-time vote trigger).

---

## 3. Go / No-Go & Single Next Action

**Verdict: GO.** The entire SDX55M kernel + ESOC + PCIe + MHI + SAHARA + AMSS + QRTR stack is verified working end-to-end on the live device.

**Single next action:** Restart `vendor.qcrild` / `vendor.qcrild2` (and check `rmnet` / `qcril` QMI registration + `gsm.version.baseband` / `gsm.sim.state`) on this already-running AMSS session, and incorporate `patches/0001-mhi-uci-fix-exit-order-and-fops-owner.patch` into `modem-fix` before packaging the 4 modules for cold-boot loading in `/vendor/lib/modules/5.15/`.

---

## 4. Evidence & Artifacts

- `s0-baseline.txt` — clean pre-run baseline
- `s1-esoc-mdmhelper.txt` — `qcom_esoc` + `fx3_esoc_subsys_shim` load and `mdm_helper` attach
- `s2-esoc-poweron.txt` — `ESOC_PWR_ON`, SPMI warm reset, WAKE# IRQ 455, automatic RC2 enumeration, `ESOC_REQ_IMG`
- `s3-mhi-sahara.txt` — `mhi_dev_uci` + `mhi_pci_generic max_stage=4`, SAHARA transfer, `MDM2AP_STATUS` high, `AMSS`, `remoteproc3=running`
- `s4-amss-verify.txt`, `s4b-radio-qrtr.txt`, `s4c-qcril-check.txt` — post-bringup QRTR/SSCTL/QMI/RIL/stability verification
- `patches/0001-mhi-uci-fix-exit-order-and-fops-owner.patch` — fix for the r4 `mhi_dev_uci` teardown hang
- `build-mhi_dev_uci-r5.log`, `verify-mhi_dev_uci-r5.txt` — offline build & modversion/vermagic verification
- `SHA256SUMS` — integrity hashes of all tracked text deliverables
