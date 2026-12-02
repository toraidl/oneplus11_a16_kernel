# Reproduce E5n

Base: the E5m MDP-only display source snapshot
(`review-e5m-mdp-only-20261202/src/display-drivers`,
`msm/msm_drv.c` sha256
`48f035753b6e74444372309ffe9eb97dc19fac214f294398f07bdeb488e30d98`,
`msm/msm_smmu.c` sha256
`9fe59b732862db86dfec955992e6dfe2b3e0ccb70cafdf0335884b79a05ce3a2`).

The Codex patch has a mail-style preamble that `git apply` parses as
an empty diff on this repo; apply only the diff part:

```sh
sed -n '/^diff --git/,$p' \
  review-e5l-aspace-fix-20261202/patches/0001-drm-msm-populate-sde-smmu-children.patch \
  > review-e5n-mdp-aspace-20261202/patches/0001-clean.patch
cd review-e5n-mdp-aspace-20261202/src/display-drivers
patch -p1 < ../../patches/0001-clean.patch
```

Result: `msm/msm_drv.c` sha256
`f30d0bed5902b7756774896b53cd9574d821d55cf0f37ebee33469434f29dffd`,
`msm/msm_smmu.c` sha256
`42531efbafc541951b2f4ddaf3d232215e8338d3a9a21f4debb31ad56ed9cce3`.

Build and package:

```sh
VENDOR_KBUILD=1 ./build-drm.sh drm > work/build.log 2>&1
scripts/package.sh > verification.txt 2>&1
```

The vendor build output (`work/vendor-out`), the E5c 69-module ramdisk,
the verified E5d DTB (`4477aa2e…`), r47m kernel and r38 cmdline are
reused.  Only `msm_drm.ko` is replaced in the ramdisk.  Gate outputs
are `offline-gate.txt` (PASS), `payload-readback.txt` and
`verification.txt`.
