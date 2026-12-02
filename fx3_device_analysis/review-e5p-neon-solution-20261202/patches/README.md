# Patch Inventory and Application Guide

All patches are clean `patch -p1` unified diffs (no mail preamble, zero fuzz, zero offset, `git apply --whitespace=error` verified). Work on isolated copies of the two base trees; never modify the reference trees in place.

## Base Trees

| Tree | Reference Path | Applies |
|---|---|---|
| Vendor `arm-smmu` (S2) | `/home/bruce/kernel_build/fx3_device_analysis/arm_smmu-breadcrumb-20261129/kernel` (`drivers/iommu/arm/arm-smmu/arm-smmu.c` matches `smmu-readonly-log-20261130/source/baseline/arm-smmu.c`) | `0001`, optional `0005a` |
| Display driver (clean MDP-only E5m base) | `/home/bruce/kernel_build/fx3_device_analysis/review-e5m-mdp-only-20261202/src/display-drivers` | `0002`, `0003`, `0004`, optional `0005b` |

Verify base file hashes from [`BASE-SHA256SUMS`](file:///home/bruce/kernel_build/fx3_device_analysis/review-e5p-neon-solution-20261202/patches/BASE-SHA256SUMS) before patching.

## Patch Set

| Patch | Target Tree | Role | Boot Staging |
|---|---|---|---|
| `0001-iommu-arm-smmu-handoff-skip-init-smrs.patch` | `arm-smmu` | **Functional fix (SMMU handoff)**: when `qcom,skip-init` is set and `qcom,handoff-smrs` is absent (4.19 Kona DTB), import active hardware SMRs/S2CRs and pin `S2CR_TYPE_TRANS` context banks at probe (matching 4.19 `arm_smmu_handoff_cbs`) and emit `FX3SEL handoff-skip-init` records. | **Boot 1 (E5q)** |
| `0002-drm-msm-create-unsec-sde-smmu-clients-at-module-init.patch` | `display-drivers` | **Functional fix (SMMU client creation)**: create SDE SMMU children in `msm_drm_register()` before `platform_driver_register(&msm_platform_driver)`, skip `qcom,iommu-vmid` children (`qcom,smmu_sde_sec_cb`) when `"qcom,secure-buffer"` is absent from DT, and fix `msm_smmu_remove()` / init unwind. | **Boot 1 (E5q)** |
| `0003-drm-msm-sde-fix-reg-dma-v1-err-ptr-cleanup.patch` | `display-drivers` | **Mandatory crash-prevention safety fix**: clear `ERR_PTR` slots in `init_v1()` on allocation failure and guard `deinit_v1()` with `!IS_ERR_OR_NULL()` so any KMS init error unwind returns cleanly instead of Oopsing PID 1 at `deinit_v1+0x24`. | **Boot 1 (E5q)** |
| `0004-drm-msm-sde-allow-legacy-dgm-without-cell-index.patch` | `display-drivers` | **Independent functional fix (plane formats)**: fall back to sequential DGM child index (`0, 1`) in `_sde_sspp_setup_dmas()` when 4.19 Kona DT omits `cell-index`, restoring `id`/`name`/`format_list` on all 4 DMA SSPPs and fixing `sde_plane_init: [0]no valid formats for plane`. | **Boot 2 (E5r)** *(hold out of Boot 1 under strict one-functional-change-per-image)* |
| `0005a-diag-arm-smmu-fx3sel-markers.patch` | `arm-smmu` | **Optional durable diagnostics**: `FX3SEL`-tagged probe/SME/CB breadcrumbs with `msleep(80)` before display `arm_smmu_write_sme()` and `arm_smmu_write_context_bank()` so reserve5 page 511 (`FX3MKR01`) and ring block flush commit before any potentially freezing register write. | **Boot 1 (E5q)** *(drop once SMMU attach passes)* |
| `0005b-diag-msm-drm-fx3sel-markers.patch` | `display-drivers` | **Optional durable diagnostics**: `FX3SEL`-tagged `create_before`/`create_after` (with `msleep(80)` before `of_platform_device_create()`) plus `FX3SEL` tags on `msm_smmu_probe` `probing device` / `Created domain`. Depends on `0002`. | **Boot 1 (E5q)** *(drop once SMMU attach passes)* |

## Exact Apply Commands

### Boot 1 (`E5q`: SMMU handoff + module-init unsec client + safety unwind + durable diagnostics)

```sh
PATCHES=/home/bruce/kernel_build/fx3_device_analysis/review-e5p-neon-solution-20261202/patches

# 1) Isolated copy of S2 arm-smmu tree
cd "$SMMU_BUILD_COPY"
sha256sum -c <(grep 'arm-smmu.c' "$PATCHES/BASE-SHA256SUMS")
patch --fuzz=0 -p1 < "$PATCHES/0001-iommu-arm-smmu-handoff-skip-init-smrs.patch"
patch --fuzz=0 -p1 < "$PATCHES/0005a-diag-arm-smmu-fx3sel-markers.patch"

# 2) Isolated copy of E5m display-drivers tree
cd "$DISP_BUILD_COPY"
sha256sum -c <(grep '^[^#].*msm/' "$PATCHES/BASE-SHA256SUMS")
patch --fuzz=0 -p1 < "$PATCHES/0002-drm-msm-create-unsec-sde-smmu-clients-at-module-init.patch"
patch --fuzz=0 -p1 < "$PATCHES/0003-drm-msm-sde-fix-reg-dma-v1-err-ptr-cleanup.patch"
patch --fuzz=0 -p1 < "$PATCHES/0005b-diag-msm-drm-fx3sel-markers.patch"
```

### Boot 2 (`E5r`: Add legacy DGM catalog fix to reach live MDP-only `/dev/dri/card0`)

Apply `0001` (without `0005a`) to `arm-smmu`, and `0002` + `0003` + `0004` (without `0005b`) to `display-drivers`.
