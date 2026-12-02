# Test Plan: Single Reviewed Boot for 5.15 Display SMMU Bring-Up (OPPO Find X3)

## 1. Safety Gate and Rollback Path

- **Device:** OPPO Find X3 (`PEDM00`, SM8250 / Kona), currently on healthy stock 4.19.325 #155 (`boot_id 1614291a-04cc-4756-8911-c72226988b2a`).
- **Execution method:** Temporary `fastboot boot <image>` **only**. No flash, no slot/vbmeta/verity change, no userdata wipe, no writes outside reserve5's last 2 MiB (`0x03e00000..0x04000000`).
- **One reviewed run per image:** Preserve the first-run 64 MiB reserve5 capture verbatim. If a boot fails or stalls, stop and analyze the capture; never blindly retry the same image.
- **Rollback:** Hardware watchdog / reboot returns directly to stock 4.19.325 #155.

## 2. Fixed Baseline Inputs (Unchanged from E5m / E5n / E5o)

| Component | Source / Reference |
|---|---|
| Kernel image | `Image-r47m` (same 5.15.197 kernel as E5c/E5m/E5n/E5o) |
| DTB | E5d effective DTB (`4477aa2e…`, decoded at [effective-e5d.dts](/home/bruce/kernel_build/fx3_device_analysis/review-r47msg-display-stagec1-20261202/dt/effective-e5d.dts)) |
| Kernel cmdline | r38 cmdline (unchanged) |
| Base ramdisk | E5c 69-module ramdisk (`initramfs-e5c-display.cpio.gz`, containing `/init` `d3943319…` with `FX3SEL` -> `FX3MKR01` synchronous page-511 persistence) |
| Modules replaced | **Only** `arm_smmu.ko` (from S2 vendor tree) and `msm_drm.ko` (from E5m MDP-only display tree) |

## 3. Staged Two-Boot Plan (Honoring One-Functional-Change-Per-Image)

### Boot 1 (`E5q-smmu-handoff-unsec.img`): Prove SMMU Handoff + Unsec Client + `aspace[0]` + Clean Unwind

- **Patches applied:**
  - `arm_smmu.ko` (base `4d2862af…`):
    - `0001-iommu-arm-smmu-handoff-skip-init-smrs.patch` (functional: import `qcom,skip-init` hardware SMRs/S2CRs/CBs)
    - `0005a-diag-arm-smmu-fx3sel-markers.patch` (durable diagnostics: `FX3SEL` tags + `msleep(80)` before display `arm_smmu_write_sme()` and `arm_smmu_write_context_bank()`)
  - `msm_drm.ko` (base: pristine E5m MDP-only tree, verified via [BASE-SHA256SUMS](/home/bruce/kernel_build/fx3_device_analysis/review-e5p-neon-solution-20261202/patches/BASE-SHA256SUMS)):
    - `0002-drm-msm-create-unsec-sde-smmu-clients-at-module-init.patch` (functional: module-init child creation + `qcom,secure-buffer` DT gate for `qcom,smmu_sde_sec_cb`)
    - `0003-drm-msm-sde-fix-reg-dma-v1-err-ptr-cleanup.patch` (mandatory safety fix: prevents PID-1 Oops in `deinit_v1+0x24` during error unwind)
    - `0005b-diag-msm-drm-fx3sel-markers.patch` (durable diagnostics: `FX3SEL` tags + `msleep(80)` before `of_platform_device_create()`)
- **Held out of Boot 1:** `0004-drm-msm-sde-allow-legacy-dgm-without-cell-index.patch` (independent catalog fix; reserved for Boot 2 so Boot 1 isolates SMMU bring-up cleanly).

#### Durable-Marker Requirements for Boot 1 (`E5q`)

Because E5c `/init` persists normal kmsg lines in 4 KiB blocks (50 ms idle / 250 ms busy) and synchronously `pwrite64+fsync`s page 511 (`FX3MKR01`) **only** on lines containing `"FX3SEL"`, all critical boundary markers in `0001`, `0005a`, and `0005b` include `"FX3SEL"`, and `0005a`/`0005b` sleep `80 ms` immediately before the three potentially freezing operations (`of_platform_device_create()`, `arm_smmu_write_sme()`, `arm_smmu_write_context_bank()`) for `qcom,smmu_sde_*` only. That guarantees both page 511 (`FX3MKR01`) and the 50 ms idle ring-block flush hit UFS before any hardware-mutating display SMMU write.

#### Expected Ordered Marker Sequence (Boot 1 `E5q`)

1. `arm-smmu 15000000.apps-smmu: FX3SEL handoff-skip-init idx=<k> smr=0x... id=0x... mask=0x... s2cr=0x... type=... cb=<c>` (one per active ABL SMR)
2. `arm-smmu 15000000.apps-smmu: FX3SEL handoff-skip-init done count=<N>`
3. `msm_drm: skipping secure SDE SMMU child ... (no qcom,secure-buffer in DT)`
4. `FX3SEL E5P-SDE create_before ...qcom,smmu_sde_unsec_cb`
5. `FX3SEL E5P-SMMU probe_enter` -> `smes_before rpm_en=0` -> `sme_write_before idx=<k> pinned=1 cb=<c>` -> `sme_write_after idx=<k>` -> `smes_after ret=0` -> `probe_exit`
6. `FX3SEL E5P-SMMU cb_write_before cb=<c> delayed=1` -> `cb_write_after cb=<c>`
7. `FX3SEL E5P-SDE probing device qcom,smmu_sde_unsec` -> `FX3SEL E5P-SDE Created domain sde_unsecure, secure=0`
8. `FX3SEL E5P-SDE create_after ... ok=1`
9. `skip connector ...` (DSI/WB skipped as in E5m) -> `mapped mdp address space` -> `sde hardware revision:0x60000000`
10. **Zero** `failed to get aspace -22` and **zero** `Failed to allocate reg dma` lines (proves `_sde_kms_mmu_init()` succeeded, `sde_kms->aspace[0]` is live, and `reg_dma` allocated its IOVA buffers!).
11. Expected clean failure at `sde_plane_init` (`[0]no valid formats for plane`, because `0004` is held for Boot 2) -> `modeset init failed: -22` -> **clean `_sde_kms_hw_destroy()` unwind with ZERO Oops/panic** (`deinit_v1` does not crash!) -> kernel continues booting past `msm_drm` init, heartbeats continue (`FX3SEL hb n=...`), and USB/ADB comes up if initramfs reaches gadget bring-up.

#### Boot 1 (`E5q`) Pass / Fail Matrix

| Outcome | Interpretation | Next Action |
|---|---|---|
| **PASS:** Steps 1–11 observed; zero `aspace -22`; zero `Failed to allocate reg dma`; zero Oops; heartbeats continue past 5 s | SMMU handoff + unsec client + `aspace[0]` + `reg_dma` + clean unwind **100% proven** | Proceed to **Boot 2 (`E5r`)** |
| **PARTIAL A:** Steps 1–8 succeed, then `arm-smmu` context fault at `FAR=0x9cxxxxxx` after `enable_smmu_translations` | MDP-only continuous-splash DMA hit unmapped `cont_splash_region@9c000000` | Add 1:1 `cont_splash_region` mapping in `_sde_kms_mmu_init()` when `num_splash_regions == 0` |
| **FAIL B:** Halts immediately after a specific `FX3SEL E5P-*` marker (visible in page 511 `FX3MKR01` and ring block 56) | Exact failing call (`create_before`, `sme_write_before`, or `cb_write_before`) is now durably pinpointed along with ABL's exact `handoff-skip-init` SMR/CB dump | Stop and analyze exact failing step + SMR dump |
| **FAIL C:** `smes_after ret=-22` (`-EINVAL`) | ABL's hardware SMR mask is narrower than `0x820/0x402` (partial overlap in `arm_smmu_find_sme`) | Inspect `handoff-skip-init` `id`/`mask` in reserve5 and widen/replace matching pinned SMR |

---

### Boot 2 (`E5r-mdp-card.img`): Add Legacy DGM Catalog Fix (`0004`) to Reach Stable MDP-Only `/dev/dri/card0`

- **Prerequisite:** Boot 1 (`E5q`) PASS.
- **Patches applied:**
  - `arm_smmu.ko`: `0001` only (drop `0005a` sleeps/diag).
  - `msm_drm.ko`: `0002` + `0003` + `0004-drm-msm-sde-allow-legacy-dgm-without-cell-index.patch` (drop `0005b` sleeps/diag).

#### Boot 2 (`E5r`) Plane-Init & MDP-Only Acceptance Criteria

1. **Zero** `dgm sub-block index must be defined` and **zero** `bad range name ... 0x25000..0x251F8` errors.
2. **Zero** `sde_plane_init` `[0]no valid formats for plane` and **zero** `modeset init failed` errors.
3. **Zero** `failed to get aspace -22`, **zero** `Failed to allocate reg dma`, **zero** Oops/WARN/BUG, **zero** SMMU context faults.
4. DRM card registers cleanly (`Initialized msm_drm ... on minor 0` / `/dev/dri/card0` present with 0 connectors, VIG + DMA planes initialized).
5. Stable boot with continuous `FX3SEL` heartbeats, no watchdog reset, and usable shell/ADB (once USB gadget is up).

## 4. Path to Primary DSI (After Boot 2 Passes)

Once Boot 2 (`E5r`) achieves a stable MDP-only `/dev/dri/card0`, re-enable the primary DSI connector/panel in a separate reviewed boot (carrying E5l's prior double-destroy fix `0002` for DSI error unwind, and verifying `sde_kms_parse_splash_memory` now sees `num_displays = 1` and 1:1 maps `cont_splash_region@9c000000`).
