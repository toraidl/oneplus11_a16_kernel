# Toolchain and packaging license inventory — E5s 5.15 cohort

Read-only offline inventory. Paths are relative to the private
workspace. Hashes are SHA-256 of the exact files inspected on
2026-12-02. No toolchain binary is copied into this report.

## 1. Build and packaging toolchain

| Component | Version / identity | Path | SHA-256 | Origin / revision | License | Notice status |
|---|---|---|---|---|---|---|
| Clang driver | 14.0.7; Android build 8508608; based on r450784e | `oneplus11_a16/kernel_platform/prebuilts/clang/host/linux-x86/clang-r450784e/bin/clang` | `41131b03d674645836c23635a7e2ae478bd869b3b3da98204365c06610ec5438` | AOSP `platform/prebuilts/clang/host/linux-x86`; LLVM commit `4c603efb0cca074e9238af8b4106c30add4418f6`; llvm_android `207c6bec0197283db14f4ab1b52c4f062aaa050e`; base `282c83c32384cb2f37030c28650fef4150a8b67c` | Apache-2.0 WITH LLVM-exception; bundled compiler-rt/libc++/libc++abi dual UIUC-NCSA/MIT | `NOTICE` present (2,414 lines, `f96f763beb66a7ba7a667647fc64c0226ace875e590c831fdd9579ec1c1d91e1`) |
| Clang++ | same build | `.../bin/clang++` | `41131b03d674645836c23635a7e2ae478bd869b3b3da98204365c06610ec5438` | same | same | same |
| LLD | 14.0.7 | `.../bin/ld.lld` → `.../bin/lld` (10,487,320 bytes) | `858eaed0308ad1da1d21ff1df1616130cfe4b96f2502fd7099086f9cd48dbb41` | same LLVM source | Apache-2.0 WITH LLVM-exception | covered by clang `NOTICE` |
| llvm-nm | 14.0.7 | `.../bin/llvm-nm` | `8ef2bb1edcf34922b01ca4dcba2e527c253a9f76e20470336769851d89e09348` | same | Apache-2.0 WITH LLVM-exception | covered by clang `NOTICE` |
| llvm-strip | 14.0.7 | `.../bin/llvm-strip` | `611dc046eb2bb98d7ec80918355b977540399d38fca972b9d73309ab62fc5512` | same | Apache-2.0 WITH LLVM-exception | covered by clang `NOTICE` |
| clang version file | 14.0.7 / r450784e | `.../AndroidVersion.txt` | `2cfbc868675524b56d3dcd20e4b2888886ecec016aa531230316d75e65a09f67` | AOSP prebuilt | N/A | provenance file |
| clang source manifest | build 8508608 | `.../manifest_8508608.xml` | `dfee93dc7eafbec5e1cf9c2ce9ad6ba48c610196602a8184355293d77af64b8b` | AOSP `repo` manifest | N/A | provenance file |
| clang source notes | base 282c83c3 + cherry-picks | `.../clang_source_info.md` | `d1c95f0acb4056b415cb884ab6cb17e6bb492e27121347b18a2854a8befd7f04` | AOSP `toolchain/llvm_android` | N/A | provenance file |
| dtc | 1.6.0-Android-build | `oneplus11_a16/kernel_platform/prebuilts/kernel-build-tools/linux-x86/bin/dtc` (also via `build/kernel/build-tools/path/linux-x86/dtc` symlink) | `95be50d778149a799342d9af3d939640cdf26febf82f9d30f02d2229845f725a` | AOSP `kernel/prebuilts/build-tools` package `0fb21fa343b2157c91e21b7ead1e99c1ea82125b`; manifest pins `external/dtc` `f500e27127cc8f2e9345fceedf2cef604eb38c9d`; local `external/dtc` checkout is `7d93a906f90ff0613866b167871a5bbba47ed320` | dtc: GPL-2.0-or-later; libfdt: GPL-2.0-or-later OR BSD-2-Clause | **No `NOTICE`/license file in the prebuilt tree.** Source has `GPL`, `BSD-2-Clause`, `NOTICE`, `README.license`. AOSP `METADATA` says `license_type: RESTRICTED`. |
| libfdt runtime | 1.6.0 (dtc) | `.../prebuilts/kernel-build-tools/linux-x86/lib64/libfdt.so` | `d3518544aa20c9f2949e20be360abd239e96e8346d7e98fe0b9dfe30e78611a8` | built from pinned `external/dtc` | GPL-2.0-or-later OR BSD-2-Clause | no bundled notice |
| libc++ runtime for dtc | LLVM 14.0.7 | `.../prebuilts/kernel-build-tools/linux-x86/lib64/libc++.so` | `8fd5d1fc7f6d27fb448fa65a8a6572465d311e3b5666bda09c6fd91d68520a82` | AOSP build-tools prebuilt | UIUC-NCSA OR MIT | no bundled notice |
| libufdt `ufdt_apply_overlay` | no version string | `.../prebuilts/kernel-build-tools/linux-x86/bin/ufdt_apply_overlay` | `1db5aa65238b2d13be905434053d5ea9514658a7f43ebc05b376ebd53a1f6a31` | AOSP `platform/system/libufdt` pinned at `7d17937247d20a948e3d395c921fc00e67783bdd`; statically includes libfdt | Apache-2.0 (libufdt upstream; local source absent); libfdt BSD-2-Clause or GPL-2.0-or-later | **No `NOTICE` in prebuilt tree**; local source checkout absent |
| Python | 3.14.4 (`/usr/bin/python3` → `python3.14`; `python3.14-minimal 3.14.4-1ubuntu0.2`) | host `/usr/bin/python3.14` | `52e0a13e60a981d8c4b6478be2ba5176f69da07948a056bf49cf6f077e30cb41` | Ubuntu 26.04 host package | PSF-2.0 | `/usr/share/doc/python3.14/copyright` (`f1cbf908e1daa8789b389fdcf17811ed36b675d736b39a103591399861350382`); not redistributed |
| Android NDK (helper build) | r28c / 28.2.13676358; clang 19.0.1 (based on r530567e) | external host path `<NDK_ROOT>` (private); not redistributed | clang `6156dd4e5e466333197a00b8d20bca72c292186643b749dcaaa3aa9164afb1de`; `NOTICE` `faf0dc52cf6ce9ab09a04b0c074a378dd2565ee1ed9bc1179d83793bcdba012e`; `NOTICE.toolchain` `789714a9076571c580cf531bdcebec776a4d889c12c3c1108adafc6e4338710a` | Android NDK r28c | Apache-2.0 plus bundled LLVM/compiler-rt/libc++ notices | notices present; helper binaries are not public |

`dtc` links `libfdt.so` and `libc++.so`; `ufdt_apply_overlay` is
dynamically linked only to libc and statically contains libufdt/libfdt.
The helper binaries are not part of the kernel toolchain: `init` is
compiled with Android clang 19.0.1; `fx3-early-adb` additionally contains
AOSP bionic property-parser symbols, NDK libc++ and compiler-rt/scudo
runtime code. If a helper binary is ever published, include the AOSP
bionic/libbase and NDK notices in addition to the helper's own license.
The `build-prebuilts.sh` in the prebuilt package stages
`external/avb/test/data/testkey_rsa2048.pem` into `share/avb/` in the
upstream package. The local copy has no `share/` directory, so no test
key is present here. Never mirror an unpruned build-tools package.

## 2. Packaging and verification scripts

All four Python tools are project-authored, use only the standard
library, and contain no third-party source. They currently have no SPDX
identifier or copyright line. D2 proposes Apache-2.0; each file must get
`SPDX-License-Identifier: Apache-2.0`, a copyright line and a short
provenance note before staging.

| Script | Lines | SHA-256 | Runtime dependencies | Notes / required cleanup |
|---|---:|---|---|---|
| `phase2-ufs-e4-20261130/tools/pack_boot.py` | 47 | `97aba566d3174a32a45e58e4d5db127d359407b5dc6e3ca7f9845058181e7b9a` | Python 3 stdlib (`sys`, `struct`, `hashlib`, `pathlib`) | Original Android boot v2 packer; hardcodes PEDM00 header profile and `os_version` 12.0.0/2026-07. Document constants as profile inputs. No `mkbootimg`/`avbtool` linkage. |
| `review-r47-qseecom-module-20261201/tools/edit-initramfs.py` | 98 | `d2df862d7adc286919fc3a2e8698f381dda4686b424089c7a0e6c517dcc3a7c5` | Python 3 stdlib (`gzip`, `json`, `stat`, `sys`, `pathlib`) | Original newc rewriter; keeps unspecified records byte-identical; inserts before `TRAILER!!!`. |
| `review-e5s-sol-splash-20261202/scripts/verify-boot.py` | 44 | `52ae4dcc8272a3a2459655f7b0cbb9d0916857bacc0d450203a907305d70bd00` | Python 3 stdlib (`hashlib`, `re`, `struct`, `sys`, `pathlib`) | Original boot-image readback/byte comparison. Stage C copy. |
| `review-r47-qseecom-module-20261201/tools/offline-gate.py` | 284 | `550e987bc1df98d8f5ec100f34b278832638b8c32fea7e173b1193ef4b9bd015` | Python 3 stdlib + `llvm-nm` | Original module/kernel gate. **Hardcodes** `LLVM = "<private-workspace>/.../clang-r450784e/bin"`; replace with `--llvm-bin` and fail if absent. |
| `review-e5s-sol-splash-20261202/scripts/package.sh` | 36 | `669fce7c2bdf2ba8c07348bdc20d1a394c156f67e96ed0ffd284d32731c0d8c9` | bash, python3, `sha256sum`, `grep`, `cat`, `cp` | Original one-shot packaging. Assumes workspace layout, private hashes and review paths; not publishable as written. |
| `review-e5s-sol-splash-20261202/build-drm.sh` | 33 | `131cc63b965f6d0badf3ee0193fd8332b9aaf514a39879c309a0f4ab36d02261` | bash, make, clang/LLD | Original out-of-tree module build wrapper; assumes workspace layout and private peer `Module.symvers`; not publishable as written. |
| `review-e5b-20261202/scripts/build-helper.sh` | 40 | (private lab script; hash not reproduced) | bash, NDK clang, `sha256sum`, `readelf`, `rg` | Builds `fx3-early-adb` from `early-adb-e5b.c`; copies `host-key.h`; hardcodes private NDK path. Keep private. |
| `review-adbd-exit-opus-20261201/build-r46.sh` | 116 | (private lab script; hash not reproduced) | bash, NDK clang, python3 | Reads `adbkey.pub`, generates `host-key.h`, builds `init`/helper. Keep private; never publish key input or generated header. |

`offline-gate.py` invokes `llvm-nm`; that is tool use, not linking.
`pack_boot.py`/`verify-boot.py`/`edit-initramfs.py` do not invoke any
third-party binary. `package.sh` uses host coreutils/bash; those are not
redistributed.

## 3. NOTICE / LICENSES / SBOM contents

### 3.1 If the release is source-only and tools are external prerequisites

- No toolchain binary is redistributed. Record each tool in the SBOM with
  version, SHA-256, origin URL and `BUILD_TOOL_OF` relationship.
- Keep a `THIRD-PARTY.md` index naming Clang/LLD (Apache-2.0 WITH
  LLVM-exception), dtc (GPL-2.0-or-later), libfdt (BSD-2-Clause or
  GPL-2.0-or-later), libufdt (Apache-2.0), Python (PSF-2.0) and NDK
  (Apache-2.0 plus bundled notices).
- The kernel release still carries `COPYING`, `LICENSES/`, per-file
  SPDX/copyright and any vendor notices. Host tools do not change that.

### 3.2 If a toolchain or build container is mirrored

Include at minimum:

- `NOTICE` from `clang-r450784e` verbatim, plus `LICENSES/Apache-2.0.txt`,
  `LICENSES/LLVM-exception.txt`, `LICENSES/MIT.txt`,
  `LICENSES/UIUC-NCSA.txt`. Do not reduce Clang to “Apache-2.0” only; the
  NOTICE bundle covers compiler-rt, libc++, libc++abi and other bundled
  components.
- dtc: `LICENSES/GPL-2.0.txt`, dtc copyright/attribution, and a GPLv2
  §3 corresponding-source mechanism for the exact dtc binary. If libfdt
  is distributed separately, include `LICENSES/BSD-2-Clause.txt` and the
  libfdt copyright notice. Record which libfdt license is elected.
- libufdt: `LICENSES/Apache-2.0.txt` and the libufdt NOTICE; libfdt
  `BSD-2-Clause` notice. Pin `7d17937247d20a948e3d395c921fc00e67783bdd`.
- Python, if bundled: `LICENSES/PSF-2.0.txt` and the CPython copyright.
- NDK, if a helper build image is published: `NOTICE`,
  `NOTICE.toolchain`, and the static runtime notices.
- Do not mirror `share/avb/testkey_rsa2048.pem` or any key/signing
  material from the prebuilt package.

### 3.3 SBOM shape

Use SPDX 2.3 JSON (or tag-value) with:

- Document license `CC0-1.0`; namespaces and creation info.
- Packages: kernel source, each mapped module source, board DTS, each
  host script, clang/LLD, dtc/libfdt, libufdt, Python, NDK (if used).
- Exact `PackageVersion`, `PackageChecksum` (SHA-256), `DownloadLocation`,
  `SourceInfo` (commit/revision) and `LicenseConcluded`.
- `NOASSERTION` for any module/source whose origin or license is not
  established; never guess a license to fill the field.
- Relationships: `BUILD_TOOL_OF` for clang/LLD/dtc/libufdt/Python;
  `CONTAINS` for libfdt in dtc/ufdt; `GENERATED_FROM` for module binaries
  and the ramdisk; `DESCRIBES` for the release artifact.
- A `THIRD-PARTY.md` index mapping every package to its NOTICE/license
  file and to the exact artifact hash.

## 4. Compatibility notes

- The kernel and modules are GPL-2.0-only in the plan. Do not link
  Apache-2.0 userspace code into GPLv2-only kernel code. The host tools
  and helper executables are separate programs; syscalls and exec do not
  create a linked work.
- `dtc` is a build tool, not a kernel component. Its GPL obligation is
  satisfied for the tool distribution, not by the kernel's `COPYING`.
- GPL-2.0-or-later dtc code can be used under GPLv2; do not relicense it.
- `libfdt` dual licensing allows BSD-2-Clause election, but the election
  must be recorded. The prebuilt does not record it.
- Apache-2.0 requires preservation of NOTICE and a copy of the license;
  it does not require source disclosure for an unmodified binary. The
  LLVM exception does not remove the NOTICE obligation.

## 5. Status summary

| Item | Status |
|---|---|
| Clang/LLD identity and NOTICE | **PASS** (version, commit, hashes, NOTICE present) |
| dtc identity | **PARTIAL** (version and manifest pin; local checkout differs; binary-to-source not verified) |
| dtc/libfdt notices in prebuilt | **GAP** (none bundled; `METADATA` says RESTRICTED) |
| libufdt identity | **PARTIAL** (manifest revision only; no local source/NOTICE) |
| Python identity | **PASS for host use** (3.14.4; PSF-2.0; not redistributed) |
| Scripts' license headers | **GAP** (no SPDX/copyright) |
| Script reproducibility/paths | **GAP** (`offline-gate.py` hardcoded LLVM path; shell scripts assume workspace) |
| Helper toolchain pin | **GAP** (NDK r28c, not clang-r450784e; private path; no in-repo pin) |
| SBOM/NOTICE index | **OPEN** (not yet generated) |
