# Reproduce E5r

Base: clean E5m display source
(`review-e5m-mdp-only-20261202/src/display-drivers`) plus Neon patches
`0002`, `0003`, `0004`; vendor arm-smmu
`arm_smmu-breadcrumb-20261129/kernel` plus `0001`.

```sh
cd review-e5r-neon-plane-20261202/src/display-drivers
patch --fuzz=0 -p1 < ../../patches/0002-...patch
patch --fuzz=0 -p1 < ../../patches/0003-...patch
patch --fuzz=0 -p1 < ../../patches/0004-...patch
cd ../..
VENDOR_KBUILD=1 ./build-drm.sh drm > work/build-drm.log 2>&1

# arm-smmu: patch the controlled tree, build in place, restore
K=../arm_smmu-breadcrumb-20261129/kernel
cp $K/drivers/iommu/arm/arm-smmu/arm-smmu.c /tmp/arm-smmu.c.e5r
patch -d $K -p1 --fuzz=0 < patches/0001-...patch
make -C $K M=$K/drivers/iommu/arm/arm-smmu ARCH=arm64 LLVM=1 LLVM_IAS=1 \
  CROSS_COMPILE=aarch64-linux-gnu- \
  KBUILD_EXTRA_SYMBOLS=../arm_smmu-breadcrumb-20261129/evidence/peer-modules-only.symvers \
  -j6 modules
cp $K/drivers/iommu/arm/arm-smmu/arm_smmu.ko arm_smmu.ko
mv /tmp/arm-smmu.c.e5r $K/drivers/iommu/arm/arm-smmu/arm-smmu.c

scripts/package.sh > verification.txt 2>&1
```

Gate: `offline-gate.txt` PASS (4772 version entries, 0 CRC/unresolved/
load-order), `payload-readback.txt` OK, `verification.txt` readback.
