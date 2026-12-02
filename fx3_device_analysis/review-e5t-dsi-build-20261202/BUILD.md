# Reproduce E5t

Base: accepted E5s display source
(`review-e5s-sol-splash-20261202/src/display-drivers`) plus Sol's
patches 0001–0006 from
`review-e5t-dsi-primary-20261202/patches/`.  Verify the E5s base
hashes, apply with `patch --fuzz=0 -p1`, rebuild only `msm_drm.ko`:

```sh
cd review-e5t-dsi-build-20261202/src/display-drivers
for f in 0001-... 0002-... 0003-... 0004-... 0005-... 0006-...; do
  patch --fuzz=0 -p1 < "../../patches/$f"
done
cd ../..
VENDOR_KBUILD=1 ./build-drm.sh drm > work/build-drm.log 2>&1
```

Package with the E5s ramdisk as the base and only the DRM member
replaced; carry the E5s `arm_smmu.ko` and DTB:

```sh
scripts/package.sh > verification.txt 2>&1
```

Expected: `msm_drm.ko` `cda298ee…`, image `37dcd0fa…`, ramdisk
`1b0861ab…`, DTB `8a3ff3f6…`, arm_smmu member `e4d0216d…`, gate PASS.
