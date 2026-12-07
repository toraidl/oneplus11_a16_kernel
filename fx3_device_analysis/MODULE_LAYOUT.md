# Find X3 (PEDM00) 5.15 Enforcing Module & Partition Layout

Single source of truth for where 5.15.197 kernel modules (`.ko`), firmware configs, and SELinux contexts live on Find X3 (`7f95dee9`, PEDM00 / OP4E5D, SM8250 Kona) under **SELinux Enforcing** (`fx3sel.permissive=0`, KSU-free boot/vendor startup).

## Active Verified Baseline (2026-12-07)

| Partition | Active Verified Image | SHA-256 | Rollback |
|---|---|---|---|
| `boot` | `bringup-20261207/boot29/boot-integrated-29-enforcing.img` | `ac983e53fc7ed0d4b4fe0086c944f8faa6bc09c6df39da88dcc0f25fa09fe440` | `bringup-20261207/boot28/boot-integrated-28-enforcing.img` (`802db247...`) / `boot25/boot-integrated-25-allinone.img` (`12df6d2e...`) |
| `vendor` | `bringup-20261207/enforcing-full/vendor-5.15-enforcing.img` | `b0fd5a8b5e0655ea6f489295e73bf2ca9913ca9fa594ff1fdcc80f6080f71792` | `bringup-20261207/enforcing-full/rollback/vendor-boot27.img` (`86c38b44...`) |
| `system_ext` | Patched for `IQspmhal` HIDL fallback (`~/coloros_port/tools/patch_qspm_hidl_fallback.py`) | `d300af1d...` | `~/coloros_port` stock build |

- **Kernel ABI / Toolchain**: `5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64`, Clang `r450784e`, `CONFIG_CFI_CLANG=y`, `CONFIG_LTO_CLANG_THIN=y`, `O=/home/bruce/kernel_build/.kernel-sources/e5d9-v8-kernel-out`.

---

## 1. Boot Ramdisk (`/lib/modules/5.15/`) — First-Stage Early Modules Only

Loaded by Android first-stage `init` before `/vendor` is mounted. Keep this minimal (`boot` partition cap is `100,663,296` bytes; `boot-28` is `90,685,440` bytes with `9.98 MB` headroom):

- Core SoC / storage / USB / SPMI / PMIC / clocks / IOMMU / SMEM / IPC / remoteproc
- `pinctrl-spmi-gpio.ko` (patched in `boot-28` to dispose legacy 4.19 pre-mapped parent IRQs in `pmic_arb->domain->revmap_tree` so PM8150 GPIO6/7 volume keys deliver IRQs 347/348)
- Display & GPU: `msm_drm.ko` (Rev 3 seamless cont-splash + 400 DBV + S6E3HC3 post-on `0x29`), `msm_kgsl.ko` (KGSL ABI fix)
- Audio / DSP native boot: `adsp_loader_dlkm.ko`, `q6_dlkm.ko`, `bolero_cdc_dlkm.ko`, `fx3_cdsp_boot.ko`
-TEE / Secure Heap: `qcom_dma_heaps.ko` (lazy mapping), `qcom_dma_heap_probe.ko` (`qcom,secure-cdsp`), `qseecom.ko` (patched in `boot-29` for modfd phys-only mapping so `VMID_CP_CDSP` buffers avoid HLOS `vmap` `-EPERM`)
- Reboot mode: `fx3_reboot_mode.ko`

**Critical ramdisk rule**: Whenever adding a new `.ko` to `lib/modules/5.15/modules.load` in boot ramdisk, you **MUST** also add `<name>.ko:` to `lib/modules/5.15/modules.dep` — otherwise first-stage `init` (`LoadWithAliases`) aborts with `InitFatalReboot: signal 6`.

---

## 2. Vendor Partition (`/vendor/lib/modules/5.15/`) — Second-Stage Late Modules

Under SELinux Enforcing, legacy `u:r:kernel:s0` ramdisk scripts (`fx3-persist.sh`, `fx3-stage4-probe`, `/data/local/tmp/fx3mods/*.ko`) are **retired / blocked (`EACCES`)**. All late-stage 5.15 modules are staged in `/home/bruce/coloros_port/build/portrom/images/vendor/lib/modules/5.15/` and loaded natively at cold boot by stock `vendor_modprobe` (`u:r:vendor_modprobe:s0`) gated on `/proc/version` (stock 4.19 modules in `/vendor/lib/modules/` remain untouched).

### Current 25 Staged Vendor 5.15 Modules (`root:root`, `0644`, `u:object_r:vendor_file:s0`)

- **OPLUS platform / touch chain**: `oplus_project.ko` (rebuilt against active `smem.ko` `qcom_smem_get` CRC `0x5899664c`), `oplusboot.ko`, `buildvariant.ko`, `panel_event_notifier.ko`, `oplus_bsp_fw_update.ko`, `oplus_bsp_tp_comon.ko`, `oplus_bsp_tp_custom.ko`, `oplus_bsp_tp_syna_comnon.ko`, `oplus_bsp_tp_tcm_oncell.ko`
- **Fingerprint**: `oplus_fp_common.ko`, `goodix_optical_fp.ko`
- **Sensors / PMIC PON / UART / BT**: `oplus_sensor.ko`, `qpnp_power_on.ko`, `msm_geni_serial.ko`, `btpower.ko`
- **PCIe / CNSS / WiFi / QRTR-MHI**: `pci_msm_drv.ko`, `cnss_prealloc.ko`, `cnss_utils.ko`, `cnss_nl.ko`, `cnss_plat_ipc_qmi_svc.ko`, `wlan_firmware_service.ko`, `cnss2.ko`, `cfg80211.ko`, `qca_cld3_wlan.ko`, `qrtr_mhi.ko`

### Additional Vendor 5.15 Additions in `vendor.img`

1. **Module loader**: Imported from `init.qcom.rc`, checks `/proc/version` for `5.15.197` (does not use restricted `ro.kernel.version` property trigger) and invokes toolbox `modprobe` in `u:r:vendor_modprobe:s0` (`root:shell 0750 vendor_modinstall-sh_exec`).
2. **Power-supply SELinux `file_contexts`**: Narrow labels mapping 5.15 canonical sysfs paths (`spmi-0/0-02`, `888000.i2c/i2c-3/3-0055`) to stock vendor battery/USB supply types so `hal_health_default` reads real battery % and charging state under Enforcing.
3. **WiFi firmware & HAL compat**:
   - `qca6390/regdb.bin` and `wlan/qca_cld/qca_cld3_wlan/WCNSS_qcom_cfg.ini` (`0644 vendor_firmware_file`)
   - Bounded readiness init action creating `/dev/wlan -> /dev/null` (`vendor_wlan_device`) when `qca_cld3_wlan` and `wlan0` are live, satisfying the stock WiFi HAL control node check under Enforcing.

---

## 3. Rules for Future Agents Adding or Updating `.ko` Modules

- **Check where a module lives BEFORE editing/rebuilding**:
  - Early boot / display / GPU / SPMI / audio / QSEECom / DMA-heap -> `boot` ramdisk (`/lib/modules/5.15/`).
  - Late-stage peripherals (Touch, WiFi, BT, FP, Sensors, Camera 6 `.ko`, SDX55M Modem/ESOC/MHI/IPA `.ko`, etc.) -> `vendor` partition (`/vendor/lib/modules/5.15/`).
- **Do NOT** put new late-stage modules into `/data/local/tmp/fx3mods` for persistence (blocked under Enforcing; only use `/data/local/tmp` for temporary manual `su -c insmod` testing before staging into `vendor`).
- **Repacking `vendor.img`**:
  1. Stage stripped, ABI-verified `.ko` files + updated `modules.load` / `modules.dep` into `/home/bruce/coloros_port/build/portrom/images/vendor/lib/modules/5.15/` (`root:root 0644`, `u:object_r:vendor_file:s0`).
  2. Repack via `cd /home/bruce/coloros_port && bash mk_erofs.sh vendor`.
  3. Flash **only** the unsuffixed logical `vendor` partition in `fastbootd` (`adb reboot fastboot` -> `fastboot -s 7f95dee9 flash vendor <img_path>`), followed by full SHA-256 readback verification.
- **Keep `boot` and `vendor` changes cleanly separated**: Do not bloat `boot` ramdisk with large late modules (`qca_cld3_wlan.ko` is 16 MB, `camera.ko` is 10.8 MB).
