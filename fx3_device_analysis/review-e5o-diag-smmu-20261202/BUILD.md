# Reproduce E5o

Base: E5n display source (`review-e5n-mdp-aspace-20261202/src/display-drivers`,
`msm/msm_drv.c` `f30d0bed…`, `msm/msm_smmu.c` `42531efb…`) plus Codex
patch `0002-diag-sde-child-create.patch`; vendor arm-smmu source
`arm_smmu-breadcrumb-20261129/kernel/drivers/iommu/arm/arm-smmu/arm-smmu.c`
(`4d2862af…`) plus `0003-diag-vendor-arm-smmu-client.patch` (patched
hash `ef5423aa…`).

```sh
# display
cd review-e5o-diag-smmu-20261202/src/display-drivers
patch --fuzz=0 -p1 < ../../patches/0002-diag-sde-child-create.patch
cd ../..
VENDOR_KBUILD=1 ./build-drm.sh drm > work/build-drm.log 2>&1

# vendor arm-smmu (in the controlled kernel tree, then restore the source)
K=../arm_smmu-breadcrumb-20261129/kernel
cp $K/drivers/iommu/arm/arm-smmu/arm-smmu.c /tmp/arm-smmu.c.bak
patch -d $K -p1 --fuzz=0 < patches/0003-diag-vendor-arm-smmu-client.patch
make -C $K M=$K/drivers/iommu/arm/arm-smmu ARCH=arm64 LLVM=1 LLVM_IAS=1 \
  CROSS_COMPILE=aarch64-linux-gnu- \
  KBUILD_EXTRA_SYMBOLS=../arm_smmu-breadcrumb-20261129/evidence/peer-modules-only.symvers \
  -j6 modules
cp $K/drivers/iommu/arm/arm-smmu/arm_smmu.ko arm_smmu.ko
mv /tmp/arm-smmu.c.bak $K/drivers/iommu/arm/arm-smmu/arm-smmu.c

# package (replaces both ramdisk members)
scripts/package.sh > verification.txt 2>&1
```

The initramfs spec is `work/initramfs-spec.json`; only
`lib/modules/5.15/msm_drm.ko` and `lib/modules/5.15/arm_smmu.ko` are
replaced.  Gates: `offline-gate.txt` (PASS), `payload-readback.txt`,
`verification.txt`.
