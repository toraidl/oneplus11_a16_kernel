# OPPO Find X3 (SM8250, 5.15.197) — SELinux Enforcing Fix Report (KSU-Free)

## 1. Executive Summary

`boot-integrated-27-enforcing.img` boots OPPO Find X3 (`7f95dee9`, PEDM00 / OP4E5D) cleanly in **SELinux Enforcing** mode (`fx3sel.permissive=0`, `getenforce == Enforcing`) with **zero KernelSU dependency**, full ADSP (`remoteproc0`) / SSC (`remoteproc1`) / CDSP (`remoteproc2`) bring-up, `kona-mtp-snd-card` ALSA registration (61 `/dev/snd/` nodes), zero `SoundTriggerModule` `-19` loops or `system_server` Watchdog kills, and `sys.boot_completed=1` (`User #0: state=RUNNING_UNLOCKED`).

All `boot-25` Rev 2 core artifacts — kernel (`6f1c834c...`), DTB, bootconfig footer, `msm_drm.ko` Rev 3, `qcom_dma_heap_probe.ko`, `qseecom.ko`, `qcom_dma_heaps.ko`, and `fx3_reboot_mode.ko` — remain byte-identical.

---

## 2. Root Cause Analysis (`boot-26` Audit with `kernel.audit = 1`)

Enabling `kernel.audit = 1` in bootconfig on `boot-26` (`boot26-audit-dmesg.txt`) exposed the exact root cause of why ADSP, CDSP, and ALSA failed under SELinux Enforcing:

1. **Legacy userspace-gated audio modules + `u:r:kernel:s0` ramdisk helpers**:
   - `boot-25` Rev 2 and `boot-26` inherited the legacy gated audio modules (`adsp_loader_dlkm.ko`, `q6_dlkm.ko` with `fx3_populate_gate`, `bolero_cdc_dlkm.ko` with `fx3_bolero_gate`) that depended on ramdisk helpers forked by `/init` before `init.stock` transitioned to `u:r:init:s0`.
   - Those helpers (`fx3-stage4-probe`, `fx3-drm-test`, `init`'s `bolero_release_child`) remained in **`u:r:kernel:s0`**.
   - Under SELinux Enforcing, `u:r:kernel:s0` was denied access to PID 1's root (`/proc/1/root`), `/data/local/tmp/*`, `/sys/class/remoteproc/*`, and `/sys/module/*/parameters/*`:
     ```text
     avc: denied { read } for comm="3" (exe="/fx3-drm-test") scontext=u:r:kernel:s0 tcontext=u:r:init:s0 tclass=file permissive=0
     avc: denied { read } for comm="init" (exe="/init") scontext=u:r:kernel:s0 tcontext=u:r:init:s0 tclass=file permissive=0
     ```
   - Consequently:
     - `remoteproc0` (`17300000.qcom,lpass` ADSP) stayed `offline` (because `adsp_loader_dlkm.ko` had `subsystem_get("adsp")` stubbed to `NULL`).
     - `q6_dlkm`'s `fx3_populate_gate` remained closed (timed out closed at 150 s).
     - `bolero_cdc_dlkm`'s `fx3_bolero_gate` remained `closed` — which is why even manually starting `remoteproc0` and writing `1` to `/sys/kernel/boot_adsp/boot` still produced `--- no soundcards ---`!
   - Manually opening both gates while still in `Enforcing` immediately registered `kona-mtp-snd-card` and brought `sys.boot_completed` to `1`, proving stock ColorOS userspace (`hal_audio_default`, `audioserver`, `system_server`) had **zero** boot-blocking SELinux denials.

2. **CDSP (`remoteproc2`, `8300000.qcom,turing`) had no kernel-side loader**:
   - Stock ColorOS `/vendor/etc/init/hw/init.qcom.rc:145` writes `1` to `/sys/kernel/boot_cdsp/boot`, which did not exist on 5.15, and `qcom_q6v5_pas.ko` did not auto-boot `8300000.qcom,turing`.

3. **Legacy 900 s observation watchdog in `fx3-drm-test`**:
   - Because `fx3-drm-test` ran in `u:r:kernel:s0` and was denied `read` on `/proc/1/root`, it could no longer observe `/dev/fx3-e5bq-watchdog.cancel` and would falsely trigger a reboot at t=900 s under Enforcing.

4. **Non-boot-critical late modules note (`/data/local/tmp/fx3mods/*.ko`)**:
   - `fx3-persist.sh` (which loads optional `/data/local/tmp/fx3mods/*.ko` such as WiFi `cnss2`/`qca_cld3_wlan`, BT `msm_geni_serial`/`btpower`, touchpanel `oplus_bsp_tp_*`, and Goodix FP `fingerprint_spi`/`goodix_optical_fp`) also runs in `u:r:kernel:s0` and receives `rc=126` (`EACCES`) on `/system/bin/insmod` under Enforcing.
   - To load those modules without KSU under Enforcing, they should be packed into first-stage `lib/modules/5.15/modules.load` (or `/vendor/lib/modules`) where first-stage `init` loads them before SELinux enforcement — kept out of scope here to preserve `boot-25`'s module set and headroom (`9.87 MB` free).

---

## 3. Clean KSU-Free Fix Applied

Built on top of `boot-25` Rev 2 (`12df6d2e9f385f1b321226993fb2db7e8e3d5089aa8592d97bf771e58ce98121`) via [pack-boot27-enforcing.py](/home/bruce/kernel_build/fx3_device_analysis/bringup-20261207/enforcing-fix/pack-boot27-enforcing.py):

1. **Kernel cmdline**: `fx3sel.permissive=1` -> `fx3sel.permissive=0` (SELinux Enforcing; `fx3sel.lazy_label=1` and bootconfig footer preserved).
2. **Kernel-native audio DLKMs** (exact vermagic `5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64`):
   - `lib/modules/5.15/adsp_loader_dlkm.ko`: handles stock `vendor_init`'s write to `/sys/kernel/boot_adsp/boot` by calling `rproc_boot(qcom,kona-adsp-pas)` directly in-kernel with bounded retries until `/vendor/firmware_mnt/image` is ready.
   - `lib/modules/5.15/q6_dlkm.ko`: `fx3_populate_gate` removed; polls `q6core_is_adsp_ready()` natively and populates `soc:qcom,msm-audio-apr`.
   - `lib/modules/5.15/bolero_cdc_dlkm.ko`: `fx3_bolero_gate` and kretprobe removed; schedules `bolero_add_child_devices_work` natively in `bolero_probe()`.
3. **Native kernel CDSP loader** ([fx3_cdsp_boot.c](/home/bruce/kernel_build/fx3_device_analysis/bringup-20261207/enforcing-fix/cdsp-boot/src/fx3_cdsp_boot.c) -> `lib/modules/5.15/fx3_cdsp_boot.ko`, added to `modules.load` and `modules.dep`):
   - Resolves `qcom,kona-cdsp-pas` (`8300000.qcom,turing`), exposes `/sys/kernel/boot_cdsp/boot`, and calls `rproc_boot()` via bounded delayed work (1 s × 60 retries) once `/vendor/firmware_mnt/image/cdsp.mdt` is mounted. Built with Clang r450784e (`CONFIG_CFI_CLANG=y`, `CONFIG_LTO_CLANG_THIN=y`, `-Werror`).
4. **Retire legacy `fx3-drm-test` watchdog** ([fx3-drm-test-noop.c](/home/bruce/kernel_build/fx3_device_analysis/bringup-20261207/enforcing-fix/fx3-drm-test-noop.c)):
   - Replaced `/fx3-drm-test` with a static no-op binary (`return 0;`), preventing false 900 s watchdog reboots and `u:r:kernel:s0` audit spam.

---

## 4. Offline Validation & Artifacts

- **Image**: [boot-integrated-27-enforcing.img](/home/bruce/kernel_build/fx3_device_analysis/bringup-20261207/enforcing-fix/boot-integrated-27-enforcing.img)
- **Size**: `90,791,936` B (`9,871,360` B headroom under `100,663,296` B cap)
- **SHA-256**: `5068085ca161e21550077a8543cfab6aca0424485df492491b868ba6680f984e`
- **Validation**: [validation.json](/home/bruce/kernel_build/fx3_device_analysis/bringup-20261207/enforcing-fix/validation.json) (16/16 gates PASS, `ksu_free: true`)
- **Checksums**: [SHA256SUMS](/home/bruce/kernel_build/fx3_device_analysis/bringup-20261207/enforcing-fix/SHA256SUMS)
- **Audit & live logs**:
  - [boot26-audit-dmesg.txt](/home/bruce/kernel_build/fx3_device_analysis/bringup-20261207/enforcing-fix/boot26-audit-dmesg.txt)
  - [live-boot27-enforcing-verify.txt](/home/bruce/kernel_build/fx3_device_analysis/bringup-20261207/enforcing-fix/live-boot27-enforcing-verify.txt)

---

## 5. Live Verification on Find X3 (`7f95dee9`)

Flashed to `/dev/block/by-name/boot` (`/dev/block/sde11`) with exact SHA-256 readback (`5068085ca161e21550077a8543cfab6aca0424485df492491b868ba6680f984e`) and cold-rebooted:

| Check | Result |
|---|---|
| `getenforce` | **`Enforcing`** |
| `/proc/cmdline` | `fx3sel.permissive=0 fx3sel.lazy_label=1 fx3sel.hb_ms=250 audit="0"` |
| `getprop sys.boot_completed` | **`1`** |
| `dumpsys activity users` | **`User #0: state=RUNNING_UNLOCKED`** |
| `remoteproc0` (`17300000.qcom,lpass` ADSP) | **`running`** |
| `remoteproc1` (`5c00000.qcom,ssc` SSC) | **`running`** |
| `remoteproc2` (`8300000.qcom,turing` CDSP) | **`running`** |
| `/proc/asound/cards` | **`0 [konamtpsndcard ]: kona-mtp-snd-ca - kona-mtp-snd-card`** |
| `/dev/snd/` | **61 nodes** (`controlC0`, `hwC0D1000`, `pcmC0D0p`, `pcmC0D0c`, `comprC0D*`, ...) |
| `SoundTriggerModule` `-19` / `Watchdog` kills | **0 / 0** |
| Display brightness | **`536`** active (`8` dimmed) |
| `/dev/dma_heap/qcom,secure-cdsp` | Present (`u:object_r:dmabuf_heap_device:s0`) |
| `fx3_reboot_mode` & `fx3_cdsp_boot` | Both loaded (`lsmod`) |
| `fx3-drm-test` watchdog | Retired (not running) |
| KernelSU dependency | **None (100% KSU-free)** |
