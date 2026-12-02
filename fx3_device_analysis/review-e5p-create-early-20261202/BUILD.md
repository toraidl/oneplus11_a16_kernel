# Reproduce E5p

Base: E5n display source
(`review-e5n-mdp-aspace-20261202/src/display-drivers`, `msm/msm_drv.c`
`f30d0bed…`, `msm/msm_smmu.c` `42531efb…`) plus Codex patch
`0001-sde-create-smmu-clients-before-master-probe.patch`.  The patch
changes `msm_drv.c`, `msm_drv.h`, `sde_rsc.c`, `msm_mmu.h` and
`msm_smmu.c`.

```sh
cd review-e5p-create-early-20261202/src/display-drivers
patch --fuzz=0 -p1 < ../../patches/0001-sde-create-smmu-clients-before-master-probe.patch
cd ../..
VENDOR_KBUILD=1 ./build-drm.sh drm > work/build-drm.log 2>&1
scripts/package.sh > verification.txt 2>&1
```

Build result: no errors or warnings; `msm_drm.ko` `01dab37d…`,
39,801,112 B.  Package replaces only `msm_drm.ko` in the E5c
69-module ramdisk; E5d DTB `4477aa2e…`, `Image-r47m`, r38 cmdline.
`offline-gate.txt` PASS (4770 version entries, 0 CRC/unresolved/
load-order), `payload-readback.txt` and `verification.txt` are the
readback record.

The image is **not run**; see `REPORT.md` for the open ERR_PTR and
plane-format blockers.
