# Persistent SDX55M Modem Stack — `vendor-modem.img` (r6)

**Date:** 2026-12-07  
**Mode:** Strictly offline (zero device access, zero flashing, zero git writes).  
**Source tree untouched:** `/home/bruce/coloros_port/build/portrom/images/vendor` and `/home/bruce/coloros_port/build/portrom/images/vendor.img` were **not modified** (built from an isolated copy).

---

## 1. Image & Baseline Hashes

| Artifact | Size (bytes) | SHA-256 |
|---|---:|---|
| **New `vendor-modem.img`** | `384,393,216` (+1.79 MB) | `c9ea28a74c04f76ace2578b76080e7d71a4329f764df951a6f1f08eb647f5468` |
| Active pre-change `vendor.img` (`/home/bruce/coloros_port/build/portrom/images/vendor.img`) | `382,607,360` | `b0fd5a8b5e0655ea6f489295e73bf2ca9913ca9fa594ff1fdcc80f6080f71792` |
| Rollback `vendor-boot27.img` (`bringup-20261207/enforcing-full/rollback/vendor-boot27.img`) | `374,333,440` | `86c38b44609939ceaaad6ab44e0ee44521003213929bd3dc0355fdefd801b5e1` |

---

## 2. Shipped Modules & Verified Hashes (`/vendor/lib/modules/5.15/`)

All 6 `.ko` modules are `root:root` (`0:0`), mode `0644`, SELinux `u:object_r:vendor_file:s0`, exact vermagic `5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64`:

| Module | SHA-256 | Intra-dir `modules.dep` |
|---|---|---|
| `qcom_esoc.ko` | `82a5bc1ef8f9b0fb86c7631be9484116f4fb4a7fa434f591f460b1809f1bd018` | `qpnp_power_on.ko` |
| `fx3_esoc_subsys_shim.ko` | `c7be789f1c0919686eb42f97205b88b93b8531df10568484f438ef46a7a3cc83` | *(none)* |
| `mhi_dev_uci.ko` (fixed) | `acd5863c886eacb09b84f6e685ea61ebaaded09aa459b49221004f8016021aed` | *(none; `mhi.ko` in boot ramdisk)* |
| `mhi_pci_generic.ko` (r5) | `06ef2cf1b5b87cdd86fbc09707bfec604f34f3dc4b7b502ed1ef3a2eb590f82f` | *(none; `mhi.ko` in boot ramdisk)* |
| `fx3_rmnet_ctl.ko` | `b2c355914c1c34973ec46afbc384e75a5f47836598b6c038f81a581a8c6fd669` | *(none)* |
| `fx3_mhi_net.ko` | `34b9be98ac04793c3813c5972b697f58c49baf00afd5a6ff6d505d60105353d6` | *(none)* |

### Module Options Discovery (Important)
Binary string inspection of `/vendor/bin/modprobe` confirmed that Android's toolbox `modprobe -d /vendor/lib/modules/5.15` reads **`/vendor/lib/modules/5.15/modules.options`**, not `/vendor/etc/modprobe.d/*.conf`. Therefore `options mhi_pci_generic max_stage=4 defer_ms=200` is placed in **both**:
- `/vendor/lib/modules/5.15/modules.options` (`0:0`, `0644`, `u:object_r:vendor_file:s0`) — parsed by Android `/vendor/bin/modprobe`
- `/vendor/etc/modprobe.d/fx3-modem.conf` (`0:0`, `0644`, `u:object_r:vendor_configs_file:s0`) — standard kmod location requested by brief

---

## 3. Cold-Boot Ordering & `qcrild` Gate Design (`rc.diff`)

Existing `vendor.qcrild` / `vendor.qcrild2` starter located: **`/vendor/bin/init.class_main.sh`** (invoked by `service qcom-c_main-sh` in `init.qcom.rc:599`).

Cold-boot sequence implemented across `init.fx3-5.15.rc`, `fx3-modem-bringup.sh`, and `init.class_main.sh` (strictly gated on `Linux version 5.15.197-o-g5f6c469e916c-dirty` — 100% no-op on stock 4.19):

1. **`on post-fs` (`init.fx3-5.15.rc`):** `exec_start fx3_input_modules` → `exec_start fx3_cnss_modules` → **`exec_start fx3_modem_esoc`** (`u:r:vendor_modprobe:s0`: loads `qcom_esoc` + `fx3_esoc_subsys_shim` so `/dev/esoc-0` and `/dev/subsys_esoc0` already exist before `class core` starts `vendor.mdm_helper` and `vendor.per_mgr`).
2. **`on property:init.svc.vendor.mdm_helper=running`:** starts `vendor.fx3_modem_bringup` (`/vendor/bin/sh /vendor/bin/fx3-modem-bringup.sh`, `u:r:vendor_qti_init_shell:s0`, `disabled`, `oneshot`).
3. **`fx3-modem-bringup.sh`:**
   - Dynamically locates the ESOC remoteproc node (`/sys/class/remoteproc/remoteproc*/name` matching `*esoc*`/`*mdm*`, fallback `remoteproc3`).
   - Writes `start` to `$rproc/state` **in the background** (`(echo start > "$rproc/state") </dev/null >/dev/null 2>&1 &`) so init never blocks.
   - Polls up to 15s for `/sys/bus/pci/devices/0002:01:00.0` (RC2 enumeration), then sets `vendor.radio.fx3_modem_stage pci_ready` (`vendor_radio_prop`, verified allowed for `vendor_qti_init_shell` in `vendor_sepolicy.cil`).
4. **`on property:vendor.radio.fx3_modem_stage=pci_ready`:** stops `vendor.qcrild`, `vendor.qcrild2`, `vendor.ims_rtp_daemon` (belt-and-suspenders against `class main` racing ahead) and starts `fx3_modem_mhi` (`mhi_dev_uci`, `mhi_pci_generic` with `max_stage=4 defer_ms=200`, `fx3_rmnet_ctl`, `fx3_mhi_net`).
5. **`init.class_main.sh`:** on 5.15 + `ro.baseband=mdm|mdm2`, skips premature `start vendor.qcrild` / `start vendor.qcrild2` whenever `vendor.radio.fx3_modem_ready != 1`.
6. **AMSS ready:** `fx3-modem-bringup.sh` waits up to 25s for `$rproc/state == running`, sleeps 3s for MPSS Node 2/3 QRTR registration (`14 RFS`, `DMS/NAS/WDS/UIM`), then sets `vendor.radio.fx3_modem_ready 1` → `init.fx3-5.15.rc` starts `vendor.qcrild`, `vendor.qcrild2`, and `vendor.ims_rtp_daemon`.

---

## 4. Offline Verification Summary (`verify_vendor_modem.py` / `verify.log`)

- `fsck.erofs` structural integrity: **PASS**
- Re-extracted EROFS image (`extract.erofs -x`) verified **all 15 added/modified paths** for exact `uid:gid`, `mode`, and on-disk `security.selinux` xattr:
  - 6 `.ko` + `modules.{dep,alias,softdep,options}`: `0:0 0644 u:object_r:vendor_file:s0`
  - `etc/modprobe.d`: `0:0 0755 u:object_r:vendor_configs_file:s0`
  - `etc/modprobe.d/fx3-modem.conf`, `etc/init/hw/init.fx3-5.15.rc`: `0:0 0644 u:object_r:vendor_configs_file:s0`
  - `bin/fx3-modem-bringup.sh`: `0:2000 0644 u:object_r:vendor_file:s0`
  - `bin/init.class_main.sh`: `0:2000 0755 u:object_r:vendor_qti_init_shell_exec:s0`
- All 6 re-extracted `.ko` files match S10 SHA-256 bit-for-bit and exact `vermagic`.
- Original `/home/bruce/coloros_port/build/portrom/images/vendor.img` confirmed untouched (`b0fd5a8b...`).

---

## 5. 需要设备上验证的第一个点（First On-Device Checks & Manual Fallback）

1. **First thing to verify on cold boot:**
   - Check `getprop vendor.radio.fx3_modem_stage` (expect `amss_ready`) and `getprop vendor.radio.fx3_modem_ready` (expect `1`), plus `dmesg | grep -i avc` to confirm `vendor_qti_init_shell` writing `/sys/class/remoteproc/remoteproc3/state` (`sysfs_30_0`) succeeds under SELinux Enforcing with **0 AVCs**.
   - Confirm `gsm.version.baseband = Q_V1_P14,Q_V1_P14`, `vendor.radio.qcril_pre_init_lock_held = 0`, `remoteproc3 = running`, `rmnet_mhi0` present, and `qrtr-lookup` shows Node 3 `DMS(2)`.
2. **Manual fallback (zero-risk, built into the same RC services):**
   If automatic timing needs tuning on-device, all services are `disabled oneshot` and can be stepped manually via `su -c`:
   ```sh
   setprop ctl.start fx3_modem_esoc
   setprop ctl.restart vendor.mdm_helper
   setprop ctl.start vendor.fx3_modem_bringup
   # or manually release qcrild gate at any time:
   setprop vendor.radio.fx3_modem_ready 1
   ```

---

## 6. Flash & Rollback Commands (`fastbootd`)

### Flash new `vendor-modem.img`
```bash
adb -s 7f95dee9 reboot fastboot
fastboot -s 7f95dee9 flash vendor /home/bruce/kernel_build/fx3_device_analysis/bringup-20261207/vendor-modem-pack/vendor-modem.img
fastboot -s 7f95dee9 reboot
```

### Rollback to previous active `vendor.img` (`b0fd5a8b5e0655ea6f489295e73bf2ca9913ca9fa594ff1fdcc80f6080f71792`)
```bash
adb -s 7f95dee9 reboot fastboot
fastboot -s 7f95dee9 flash vendor /home/bruce/coloros_port/build/portrom/images/vendor.img
fastboot -s 7f95dee9 reboot
```

### Rollback to `vendor-boot27.img` (`86c38b44609939ceaaad6ab44e0ee44521003213929bd3dc0355fdefd801b5e1`)
```bash
adb -s 7f95dee9 reboot fastboot
fastboot -s 7f95dee9 flash vendor /home/bruce/kernel_build/fx3_device_analysis/bringup-20261207/enforcing-full/rollback/vendor-boot27.img
fastboot -s 7f95dee9 reboot
```

---

## 7. Deliverables in `vendor-modem-pack/`

`REPORT.md`, `vendor-modem.img`, `build.log`, `verify.log`, `verify_vendor_modem.py`, `modules.dep.diff`, `rc.diff`, `baseline-hashes.txt`, `SHA256SUMS`.
