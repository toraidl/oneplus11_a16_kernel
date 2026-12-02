# Patch selection and base verification

The functional variant is **0001 alone**. The diagnostic variant is **0002 plus 0003**. Patch 0002 alone is a less granular diagnostic fallback. The previous E5l patch 2 for DSI teardown is independent of both variants.

Work on isolated copies. The display base is `/home/bruce/kernel_build/fx3_device_analysis/review-e5n-mdp-aspace-20261202/src/display-drivers`, already carrying E5l patch 1. The optional vendor SMMU diagnostic starts with `smmu-readonly-log-20261130/source/baseline/arm-smmu.c` at the S2 build tree path `drivers/iommu/arm/arm-smmu/arm-smmu.c`. The generic arm-smmu file under `review-r47-qseecom-module-20261201/kernel` is a reference and is a different base.

From the chosen display copy root:

```sh
review=/home/bruce/kernel_build/fx3_device_analysis/review-e5n-hang-fix-20261202
sha256sum -c "$review/patches/display-base.sha256"
display_patch=0002-diag-sde-child-create.patch
patch --dry-run --fuzz=0 -p1 < "$review/patches/$display_patch"
patch --fuzz=0 -p1 < "$review/patches/$display_patch"
```

For 0001, set `display_patch=0001-sde-create-smmu-clients-before-master-probe.patch` instead on the pristine E5n copy. For 0003, run from the isolated S2 vendor build tree with the pinned baseline source installed:

```sh
review=/home/bruce/kernel_build/fx3_device_analysis/review-e5n-hang-fix-20261202
sha256sum -c "$review/patches/arm-base.sha256"
patch --dry-run --fuzz=0 -p1 < "$review/patches/0003-diag-vendor-arm-smmu-client.patch"
patch --fuzz=0 -p1 < "$review/patches/0003-diag-vendor-arm-smmu-client.patch"
```

These are clean diffs. On standalone source copies, `git apply --check --no-index` and `git apply --no-index` also work. Verification used copies of the exact sources, checked base hashes, used `git apply --check --no-index --whitespace=error` and applied with zero fuzz, then dry-ran the reverse patch. Build and module validation are pending. [Apply check](/home/bruce/kernel_build/fx3_device_analysis/review-e5n-hang-fix-20261202/APPLY-CHECK.txt).
