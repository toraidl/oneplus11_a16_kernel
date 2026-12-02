# E5s cohort freeze and M0 decision

**Scope:** private, offline inventory of the first accepted MDP-only 5.15 cohort for OPPO Find X3 PEDM00 / SM8250 (kona). No device operations were performed for this review. Raw run evidence remains in its existing private location; this report deliberately omits serials, boot IDs, keys, and raw device identifiers.

## Decision

**M0 status: PRECURSOR, not pass.** E5s is accepted as the first verified 5.15 kernel boot to ADB and a registered MDP-only DRM card, but it does not meet the plan's M0 exit gate. `live-dmesg-final.txt` shows Android init launching zygote and other Android services, so Android userspace had advanced substantially. However, the recorded `live-identity.txt` has no `sys.boot_completed` value (the preceding `/proc/cmdline` read was denied); the capture does not establish `sys.boot_completed=1`. The run also does not establish stable physical display/UI interaction, normal data/unlock path, or the required same-boot partition/mount checks. An Android userspace start is not equivalent to M0 acceptance.

The next M0 attempt must use a new, reviewed image and preserve its first-run evidence. Do not rerun or alter E5s. M0 requires the exact target/build cohort, `sys.boot_completed=1`, stable visible UI plus a physical interaction, intended normal mounts/data path and ADB policy, and a documented tested return to stock #155. Keep peripheral, GPU, TEE and power claims scoped separately.

## Accepted boot cohort

Run record: `fx3_device_analysis/e4f-e5s-run-20261202T032327Z/`.
Package record: `fx3_device_analysis/review-e5s-sol-splash-20261202/`.

| Component | Frozen identity | Provenance / limit |
|---|---|---|
| Boot image | `E5s-sol-splash.img`, 78,987,264 bytes; SHA-256 `b8ff75f0d6db31934195842761e5dacbfb09628d6c66c6d341383bff32a02b12` | Android boot v2, 4096-byte page. Packed payload readback verifies kernel, ramdisk and DTB byte-for-byte and zero padding. Header matches `r47m-sg.img` except kernel/ramdisk/DTB size fields. |
| Kernel Image | `Image-r47m`, SHA-256 `e1b813fd902f1cde815ce3f2371e150c5e46968bb15d09c3718194d7764dec56` | Banner: Linux 5.15.197, localversion `-o-g5f6c469e916c-dirty`, build `#8`, Android Clang/LLD 14.0.7 based on r450784e. This is the r47m Image reused byte-for-byte, not rebuilt for E5s. `-dirty` means the banner alone does not identify a clean corresponding source tree. |
| `msm_drm.ko` | SHA-256 `2b340cbff1151f6501130cbed479e479a1b137accabe944f7cf17f2eebba127b` | Built from the E5s `src/display-drivers/msm` snapshot against the archived 5.15 kernel build inputs; see M1. |
| `arm_smmu.ko` | SHA-256 `e4d0216d596864ae5231bea7b269d904e99b6548719f4e8fa5900aeff572bd56` | Built from the controlled arm-smmu tree, with E5s patches 0001 and 0009a. The exact input file and revision require the source-to-binary reconciliation in M1. |
| Boot DTB | SHA-256 `8a3ff3f664879d1ae295af34782131ef33ad005ff90dc8b1d9e934ea19728d66`, 574,955 bytes | E5d DTB SHA-256 `4477aa2e3845611be581ccb42041b3873edbd74ef51e37e97615858dcbefcb10` plus patch 0009c. The added `qcom,mdp-only-splash-memory = <0x638>` reference resolves to the continuous splash region; effective-tree checks in the E5s report say this is the sole E5s DT delta. The E5d base itself came from a base DTB, DTBO and decompiled/edited intermediate; recover editable, authorized board source before staging. |
| Initramfs | SHA-256 `5f8a0a24cae2a8bd62d82aac749c13034932e6918623f7088dc8746dd419e533` | E5d/E5c template SHA-256 `7d14ed96ddb3fd359f74c4c6ac024f1db40990f286e83393dff438291e95dca7`, with only `msm_drm.ko` and `arm_smmu.ko` replaced per `work/initramfs-spec.json`. It carries a 69-module cohort. The complete member-by-member source, origin, license and sensitive-content ledger is still required. |
| Cmdline | 498 bytes; SHA-256 `737a83ca75a1599df0fe4fe19705448ded1c117a4b9453fd01993d9bb8872c7f` | Inherited from `review-dwc3-iommu-sol-20261201/r38-build/cmdline.txt`; E5s package script pins the file hash. Retain the actual value only in the private source lock after a sensitivity review. |
| Config / module ABI | `.config` SHA-256 `2fd02f997518680e6bb585bb2f04d22d438e38e14a8dda4abfac7b2225d01a1a`; `Module.symvers` SHA-256 `b728e000817dc26692a2a6f2dd69fbd8104a47e83cbbcd764f29a23dd79ea90f` | Archived at `review-r47-qseecom-module-20261201/kernel/`. Offline gate reports 69 modules, zero CRC/unresolved/load-order errors. These files pin an archived build, but they do not explain all source dirt or prove the whole package is redistributable. |
| Kernel source anchors | `msm-kernel` `8b939bbf6d3011c609584555ff690bd1f53af696`; `common` `5f6c469e916c0443b3336eb8108554c2414e9a31` | Both are current checkout anchors; both worktrees have local modifications. The binary says `-dirty`. The exact E5s compile tree/config/input digest and mapping of all modified files into this Image are unresolved. Do not represent these commits alone as complete corresponding source. |
| arm-smmu source anchor | controlled tree `c3cc9765f61c1d43b024abc9d521ec7fe5950be8` | `build-arm-smmu.log` builds from `fx3_device_analysis/arm_smmu-breadcrumb-20261129/kernel/...`; reconcile the exact committed source plus patch state and license before accepting it as corresponding source. |
| Display source anchor | copied `review-e5s-sol-splash-20261202/src/display-drivers/` tree | The copy contains source plus generated build products. The vendor origin/revision and per-file notices are not pinned in E5s metadata. It must be cleaned and matched to the built module before staging. |
| Toolchain | Android Clang/LLD 14.0.7, Clang package identifier `r450784e`; arm64, LLVM integrated assembler | Binary hashes: `clang` `41131b03d674645836c23635a7e2ae478bd869b3b3da98204365c06610ec5438`; `ld.lld` `858eaed0308ad1da1d21ff1df1616130cfe4b96f2502fd7099086f9cd48dbb41`. `dtc` `95be50d778149a799342d9af3d939640cdf26febf82f9d30f02d2229845f725a`; `ufdt_apply_overlay` `1db5aa65238b2d13be905434053d5ea9514658a7f43ebc05b376ebd53a1f6a31`. Freeze the complete prebuilt package and every used LLVM/host tool in the M1 lock; these four hashes do not constitute a full toolchain lock. |

## Patch set and artifact construction

Accepted patch files are the nine numbered files under `review-e5s-sol-splash-20261202/patches/`: 0001 SMMU handoff; 0002 unsecure SDE client creation/secure-child gate; 0003 reg-DMA error-pointer cleanup; 0004 legacy DGM/format handling; 0006 GEM ownership balance; 0007 borrowed SMMU wrapper release; 0008 address-space cleanup ownership; 0009a splash IOVA reservation; 0009b verify identity mapping before S1; 0009c board DT opt-in. There is no 0005 in this accepted series. Their SHA-256 values are in `COHORT-SHA256SUMS`.

`scripts/package.sh` pins the E5d template initramfs, E5s DTB, r38 cmdline and r47m Image; edits the two module entries with `tools/edit-initramfs.py`; packs using `phase2-ufs-e4-20261130/tools/pack_boot.py`; verifies payload readback; and runs the archived offline module gate. E5s DTB derivation begins with E5d DTB and applies patch 0009c. The original workstation runner is operational, one-shot lab tooling and is not eligible for the staging allowlist.

## Boot evidence and limits

`FINDING.md` and captures record 5.15 ADB, `msm_drm` and `arm_smmu` loaded, `/dev/dri/card0` and `renderD128`, SDE CRTCs with no connector, the MDP-only splash identity mapping and S1 enable, DRM registration, no listed SMMU fault/GEM WARN/component block/Oops, and a clean return to stock. The post-run reserve5 parser reports 9,381 records with zero reported loss/gaps. These establish the stated MDP-only kernel milestone, not physical display acceptance or M0.

Evidence basis: `FINDING.md`, `live-identity.txt`, `live-dmesg.txt`, `live-dmesg-final.txt`, `live-drm.txt`, `live-smmu.txt`, `live-state.txt`, `run.log`, `parse.json`, and package `REPORT.md`, `payload-readback.txt`, `offline-gate.txt`, `verification.txt`. Raw logs and reserve5 images remain private under D3. Do not copy them into the source tree.
