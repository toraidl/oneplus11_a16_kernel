# E5BL Display + GPU2 Candidate (`E5BL-display-gpu2.img`)

Built offline on top of `E5BJ-display-gpu.img` (`45224ce886b6ea4f9270ae5f8e935fa2a3d53d2c5573012b1491b0ffafaa6edd`).
**Only `lib/modules/5.15/msm_kgsl.ko` and `extra_cmdline[1024]` differ from E5BJ** (and only `msm_kgsl.ko`, `extra_cmdline[1024]`, and the E5BJ GPU-only DTB differ from E5BH). Kernel `Image`, `msm_drm.ko` (DBV + `fx3_disp_state`/`fx3_disp_trace`), `fx3-drm-test`, all other 70 modules, `cmdline[512]`, and the E5BJ DTB are **byte-identical**.

**Not booted on device** — offline build and verification only.

---

## Artifacts & Hashes

- **Image:** `E5BL-display-gpu2.img` — `80,560,128` bytes, SHA-256 `db60ae110e512c47f6eaf2f337d86528a630490a7463fd0895d3c5e72c6b4b43`
- **DTB (byte-identical to E5BJ):** `work/e5bj.dtb` — `575,725` bytes, SHA-256 `b38ae4b57d184269f534869e50bdaf482fc7ee335c252c2710eed1f111d94f49`
- **Kernel `Image` (byte-identical to E5BH/E5BJ):** `94c4cc162a5891b9a116fdfd3e1af230874e5a6faccf829ff9a9ba0c6143ef53` (`41,875,968` bytes)
- **Ramdisk:** `work/e5bl.cpio.gz` — `38,099,082` bytes, SHA-256 `f81b48baeba2b126d89bbe032667f0f542e4a093bbc6b221cc23e477d3ba9de1`
  - **Replaced (1 file only):** `lib/modules/5.15/msm_kgsl.ko` — `39,937,232` bytes, SHA-256 `82b8faeda8bd5857fffdc9c14057a95a60607be851db9b4c30a063aaf2b368b0`
  - **Unchanged (byte-identical to E5BH/E5BJ):** `lib/modules/5.15/msm_drm.ko` (`116b6368...`), `fx3-drm-test` (`fa2e8690...`), all other 70 modules, `modules.load`, `modules.options`, and `fx3-early-adb`.
- **Scripts & evidence:** `scripts/build-kgsl.sh`, `pack.py`, `scripts/verify-e5bl.py`, `patches/0001-kgsl-e5b-provider-stubs.patch`, `kgsl-abi-diff.txt`, `payload-readback.txt`, `offline-gate.txt`, `SHA256SUMS`, `ALLOW_RUN`.

---

## 1. `msm_kgsl.ko` Config & Import Diff

Built from `oneplus11_a16/vendor/qcom/opensource/graphics-kernel` against the exact E5BH/E5AV vendor Kbuild tree (`review-e5av-hwc-first-commit-20261202/work/vendor-out`, `UTS_RELEASE="5.15.197-g8b939bbf6d30-dirty"`) with `patches/0001-kgsl-e5b-provider-stubs.patch` (identical to `review-e5b-20261202/patches/0003-kgsl-e5b-provider-stubs.patch`):
- Force-included `fx3_e5b_kgsl.h` undefines `CONFIG_QCOM_LLCC*`, `CONFIG_MSM_PERFORMANCE*`, `CONFIG_QCOM_DCVS*`, `CONFIG_QCOM_VA_MINIDUMP*`, and `CONFIG_QCOM_MEM_BUF*`, eliminating the infinite `-EPROBE_DEFER` in `adreno_probe_llcc()` when `llcc-qcom` does not bind `qcom,llcc-v2`.
- 4-line guard in `kgsl.c:verify_secure_access()` returns `0` when `CONFIG_QCOM_MEM_BUF` is disabled.

**ABI & Import Verification (`kgsl-abi-diff.txt`):**
- `vermagic`: `5.15.197-g8b939bbf6d30-dirty SMP preempt mod_unload modversions aarch64` (exact match to E5BH `msm_kgsl.ko`).
- Shared imported symbols: **471**, CRC mismatches: **0**.
- Added imports: **0**.
- Removed imports (**18**, strictly the 5 stubbed providers): `llcc_get_slice_id`, `llcc_slice_activate`, `llcc_slice_deactivate`, `llcc_slice_getd`, `llcc_slice_putd`, `mem_buf_dma_buf_copy_vmperm`, `mem_buf_dma_buf_exclusive_owner`, `msm_minidump_add_region`, `msm_minidump_enabled`, `msm_minidump_remove_region`, `msm_perf_events_update`, `qcom_dcvs_hw_minmax_get`, `qcom_dcvs_register_voter`, `qcom_dcvs_unregister_voter`, `qcom_dcvs_update_votes`, `qcom_va_md_add_region`, `qcom_va_md_enabled`, `qcom_va_md_register`.
- Remaining `depends`: `qcom_iommu_util,qcom-scm,cmd-db,clk-qcom,socinfo,mdt_loader,secure_buffer` (all present in E5BH's 71-module set).

---

## 2. Firmware Path Mechanism & Ordering

- **Mechanism:** Kernel boot parameter in `extra_cmdline[1024]`:
  ```
  extra_cmdline[1024]: firmware_class.path=/vendor/firmware,/vendor/firmware_mnt/image log_buf_len=16M
  ```
  (`cmdline[512]` is byte-identical to E5BH/E5BJ; `fx3-drm-test` is untouched.)
- **Kernel parsing:** `drivers/base/firmware_loader/main.c:489-514` (`firmware_param_path_set`) splits comma-separated paths into `fw_path_para[0] = "/vendor/firmware"` and `fw_path_para[1] = "/vendor/firmware_mnt/image"` during early kernel `parse_args()` at `t=0`, **before PID 1, before module load, and long before SurfaceFlinger's first `/dev/kgsl-3d0` open (~11–14 s)**.
- **Coverage:** Direct kernel `request_firmware()` searches `/vendor/firmware` (`a650_sqe.fw`, `a650_gmu.bin`) and `/vendor/firmware_mnt/image` (`a650_zap.mdt`/`b00..b02`) without relying on `CONFIG_FW_LOADER_USER_HELPER_FALLBACK`.

---

## 3. Offline Gate & Verification

- **`offline-gate.txt`:** `RESULT PASS` — 71 modules (`modules.load` = 71), `GATE1–6` all 0 errors (`__versions` = 4,908 [4,926 − 18 removed KGSL imports], `crc_mismatch=0`, `unresolved=0`, `load_order_errors=0`, `unknown module options=0`).
- **`scripts/verify-e5bl.py`:** `PASS` — byte-identical kernel `Image`, `msm_drm.ko`, `fx3-drm-test`, other 70 modules, `cmdline[512]`, and E5BJ DTB; CPIO delta is strictly `lib/modules/5.15/msm_kgsl.ko`.
- **`SHA256SUMS`:** `sha256sum -c` OK.
