# Summary — E5s initramfs ledger and toolchain licenses

**Status: analysis complete; M1 gate remains OPEN.** No public
redistribution is approved by this package.

The E5s ramdisk
(`5f8a0a24cae2a8bd62d82aac749c13034932e6918623f7088dc8746dd419e533`)
contains 93 newc records: 92 filesystem members including the `.` root,
91 payload objects, 82 regular files (69 kernel modules + 13 others) and
10 directories. There are no symlinks, device nodes or firmware blobs.
Against the E5c/E5d base (`7d14ed96...`), only `msm_drm.ko` and
`arm_smmu.ko` changed; the other 80 files are byte-identical, so 67
modules and every helper/config are inherited rather than rebuilt.

**Sanitization.** Zero of the 82 regular files are approved as public
binary payload. All 69 modules are GPL-tagged by `MODULE_LICENSE` but
lack per-module source provenance; the 67 inherited modules have no
mapped commit at all. `init.stock` is stock/AOSP-derived OPPO init;
`fstab.qcom` is stock-derived with an embedded BSD-3-Clause notice;
`oplus.fstab` contains personal data (engineer name/email);
`avb/*.avbpubkey` are AOSP GSI public verification keys of presumed
provenance. `init` and `fx3-early-adb` are original lab helpers. The
latter embeds a 716-byte lab ADB **public** authorization line
(`fx3_host_key`, including NUL); no private key, PEM key material or
`adbkey` file is present in the archive. It is still private operational material and must not be
published. A public package must be built from lawful local stock inputs
and project-built components, never by stripping this ramdisk.

**Toolchain.** Kernel and module builds use AOSP clang/LLD 14.0.7
(`clang-r450784e`, build 8508608, LLVM `4c603efb...`), which has a
vendor-provided 2,414-line `NOTICE` (Apache-2.0 WITH LLVM-exception plus
UIUC/MIT components). `dtc` 1.6.0 is GPL-2.0-or-later with dual-licensed
libfdt, but the prebuilt has no bundled notice, its AOSP `METADATA` says
`RESTRICTED`, and the prebuilt manifest pin (`f500e271...`) differs from
the local checkout (`7d93a906...`). `ufdt_apply_overlay` is Apache-2.0
libufdt plus libfdt, pinned at `7d17937...`, with no local source or
notice. Python is host 3.14.4 (PSF-2.0) and is not redistributed. The
pack/verify/edit/gate scripts are original, stdlib-only and have no
third-party code, but lack SPDX headers, and `offline-gate.py` hardcodes
the private clang path. Helper binaries were built with NDK r28c (clang
19.0.1), not the kernel toolchain.

**Blockers.** Module source mapping (G01), unpinned `msm_drm` source
(G02), stock init redistribution (G04), embedded lab trust (G05), and
dtc/libufdt notice/source gaps (G08–G09) must close before any release.
See [GAPS.md](GAPS.md), [SANITIZATION.md](SANITIZATION.md),
[TOOLCHAIN-LICENSES.md](TOOLCHAIN-LICENSES.md) and
[INITRAMFS-LEDGER.tsv](INITRAMFS-LEDGER.tsv).
