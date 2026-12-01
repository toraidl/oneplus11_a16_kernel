# r47m build record: QSEECOM as a module on the vendor SCM module (rank 1 / option C)

Offline only. No device, adb, fastboot or flash was used. The r38 tree, the vendor trees, `r47-kernel-work/kernel` (K) and the main repository were not modified. Nothing was committed.

Roots: `F=/home/bruce/kernel_build/fx3_device_analysis`, `D=$F/review-r47-qseecom-module-20261201`, `M=$F/scm-kexec-minimal-repair-v2-20261129` (source and build env of the deployed `qcom-scm.ko` 8eefb6e0), `MSM=/home/bruce/kernel_build/oneplus11_a16/kernel_platform/msm-kernel`.

Toolchain: `/home/bruce/kernel_build/oneplus11_a16/kernel_platform/prebuilts/clang/host/linux-x86/clang-r450784e/bin` (clang/LLD 14.0.7).

```sh
export PATH=/home/bruce/kernel_build/oneplus11_a16/kernel_platform/prebuilts/clang/host/linux-x86/clang-r450784e/bin:$PATH
export ARCH=arm64 LLVM=1 LLVM_IAS=1 CROSS_COMPILE=aarch64-linux-gnu-
```

## 1. Kernel (no SCM built in)

```sh
cp -a $F/review-dwc3-iommu-sol-20261201/r38-build/kernel $D/kernel   # fresh r38 baseline; K is left as Sol's evidence
make -C $D/kernel -j12 KBUILD_BUILD_VERSION=8 Image                   # rc 0, logs/kernel-build.log
```

- The source and `.config` are unchanged from r38. `.config` sha `2fd02f99…` equals r38. `CONFIG_QCOM_SCM` does not appear in `.config` at all: it is a hidden tristate with no selector, so it is not set, the same as r46. QSEECOM and QSEE_SHM_BRIDGE do not exist in this tree. `CONFIG_MODULES=y`, `CONFIG_MODVERSIONS=y`, `CONFIG_TRIM_UNUSED_KSYMS=y`, `CONFIG_MODULE_SIG_PROTECT=y` (both GKI protected/exported lists are empty), `# CONFIG_MODULE_SIG_FORCE is not set`.
- No kernel changes were needed. `CMA=y`, `DMA_CMA=y` and `DMABUF_HEAPS=y` are already set in r38. The module needs no `DMABUF_HEAPS_SYSTEM/CMA`. Every kernel symbol it imports is in the trimmed vmlinux `__ksymtab` (gate 5).
- `KBUILD_BUILD_VERSION=8` only gives the build its own banner (`#8 SMP PREEMPT Tue Dec 1 23:40:48 CST 2026`). The relink rebuilt `init/version.o`, the vdso objects (the absolute tree path in the debug-info cmd changed) and `kheaders_data.tar.xz`. As a result:
  - The vdso.so/vdso32 disassembly is identical to r38.
  - `Module.symvers` is byte-identical to r38 (`b728e000…`), so every export CRC is unchanged.
  - The System.map symbol-name set is identical.
  - `.rodata` grew by 1984 bytes (kheaders), so later addresses shift.
- Compiler warnings: 0. The 11 `resolve_btfids` WARN lines are the same set as the r39 build.

| Artifact | Size | SHA-256 |
|---|---|---|
| `Image-r47m` (= `kernel/arch/arm64/boot/Image`) | 41875968 | `e1b813fd902f1cde815ce3f2371e150c5e46968bb15d09c3718194d7764dec56` |
| `kernel/vmlinux` | | `fbcedf1e877f70e28f37ae0593a659b89d1c7cf42409e89840571031f0c62dc0` |
| `kernel/Module.symvers` (= r38) | | `b728e000817dc26692a2a6f2dd69fbd8104a47e83cbbcd764f29a23dd79ea90f` |

## 2. qcom-scm.ko rebuilt from M (bridge option i)

The build reuses M's private vendor Kbuild env. It copies `M/build/kbuild-out` to `work/scm-kbuild-out`; that directory's `vmlinux` = GKI common `8d05d746…` and its `Module.symvers` = `b728e000…` (the same file as r38's). It also uses `M/build/peer-only.Module.symvers` (`e44e857e…`).

```sh
cp -a $M/build/kbuild-out $D/work/scm-kbuild-out
cp $M/source/qcom-scm/{Makefile,*.c,*.h} $D/work/qcom-scm-orig/   # and $D/work/qcom-scm/
patch -p1 -d $D/work/qcom-scm < $D/patches/0001-qcom-scm-fx3-shmbridge-nodt.patch
for m in qcom-scm-orig qcom-scm; do
  make -C $MSM O=$D/work/scm-kbuild-out M=$D/work/$m ARCH=arm64 LLVM=1 LLVM_IAS=1 \
    KBUILD_EXTRA_SYMBOLS=$D/work/peer-only.Module.symvers modules     # rc 0, 0 warnings
done
```

Reproducibility control: an unchanged-source rebuild (`qcom-scm-orig`, sha `228b83cf…`) against the deployed 8eefb6e0 module gives:

- Identical sections: `.text`, `.data`, `.bss`, `__versions`, `__ksymtab`, `__kcrctab`, `__param`, `.gnu.linkonce.this_module`, `__jump_table`, `.init.text`, `.exit.text`, `.BTF`.
- Differences only in sections that carry the absolute build path or the LTO names derived from it: `__FILE__` strings in `.rodata`, `.modinfo` `scmversion=`, symtab/strtab, build-id, debug relocations.

The rebuilt module:

- **ABI**
  - Export set and CRCs are identical to 8eefb6e0 (121 exports).
  - `__versions` gains exactly three imports: `platform_device_register_full 0x056b2617`, `of_find_matching_node_and_match 0x8e3271a2` and `platform_device_unregister 0x51c4270d`. All three CRCs equal the r38 kernel's.
  - `this_module` size is 960. vermagic is `5.15.197-g8b939bbf6d30-dirty SMP preempt mod_unload modversions aarch64`, the same as the deployed module. The module is unsigned, the same as every r46 initramfs module.
- **New parameter:** `fx3_shmbridge_nodt` (bool, 0444, default 0).

| Artifact | Size | SHA-256 |
|---|---|---|
| `qcom-scm.ko` (rebuilt) | 1171456 | `55a3cfd9fa5a13ef04938c16b8692ddb1f83ad3fe6f474c4916cf2407eb9da7a` |
| `qcom-scm.Module.symvers` | | see SHA256SUMS |

## 3. qseecom.ko (external module)

The source is series `0002`–`0004` (`review-r47-qseecom-impl-20261201/patches`) with `patches/0002-…delta…` applied; `patches/0003` has the complete module tree. The build uses the deliverable r38-copy kernel and the rebuilt qcom-scm exports:

```sh
make -C $D/kernel M=$D/work/qseecom KBUILD_EXTRA_SYMBOLS=$D/work/qcom-scm/Module.symvers modules   # rc 0, 0 warnings
```

- `name=qseecom`, `depends=qcom-scm`, vermagic `5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64` (the r38 kernel's own string), `this_module` size 960, 0 exports, unsigned.
- **Imports from qcom-scm.ko** (each CRC matches its Module.symvers): `qcom_scm_qseecom_call`, `qcom_scm_is_available` and `qtee_shmbridge_{is_enabled,register,deregister,allocate_shm,free_shm,flush_shm_buf,inv_shm_buf}`.
- **Kernel imports:** all CRCs equal the r38/r46 vmlinux (gate 4).

| Artifact | Size | SHA-256 |
|---|---|---|
| `qseecom.ko` | 855000 | `d8f9b6ee9941513759a1251244cf4a7c0de86a7fe1d04e37277d92c33cf4d199` |

## 4. Initramfs

`tools/edit-initramfs.py` rewrites the r46 cpio (`d1a753c3…`). It keeps the other 69 records byte-identical, including `init` (r46 custom wrapper), `init.stock`, `fx3-early-adb` (helper/collector) and the 49 unchanged vendor modules.

```sh
python3 $D/tools/edit-initramfs.py \
  $F/review-adbd-exit-opus-20261201/r46-offline.045z9V/initramfs-r46.cpio.gz \
  $D/initramfs-r47m.cpio.gz $D/work/initramfs-spec.json        # spec: patches/initramfs-spec.json
```

- Replaced: `lib/modules/5.15/qcom-scm.ko`, `modules.load`, `modules.dep`, `modules.options`, `modules.alias`.
- Added: `lib/modules/5.15/qseecom.ko` (mode 0644, uid/gid 0, metadata cloned from `secure_buffer.ko`).
- `modules.load`: `qseecom.ko` is appended as entry 51. Order: `qcom-scm.ko` (18) → `secure_buffer.ko` (19) → … → `dwc3-msm.ko` (50) → `qseecom.ko` (51).
- `modules.dep`: `qseecom.ko: qcom-scm.ko`.
- `modules.options`: `options qcom-scm download_mode=0 diag_skip_dload_query=1 diag_skip_kexec_poweroff_actions=1 fx3_shmbridge_nodt=1`.
- `modules.alias`: the two `of:N*T*Cqcom,qseecom` aliases are added.
- Text diff: `patches/0004-initramfs-r47m-module-lists.patch`. Per-entry hashes: `verification.txt` §5.

| Artifact | Size | SHA-256 |
|---|---|---|
| `initramfs-r47m.cpio.gz` | 12324295 | `9a072389ea201e5c6bfa113e5a1f3534b4a102e020f7eb721d382403c6b31624` |

## 5. Pack and readback

```sh
python3 $F/phase2-ufs-e4-20261130/tools/pack_boot.py $D/r47m.img $D/Image-r47m $D/initramfs-r47m.cpio.gz \
  $F/phase2-ufs-qos-20261130/candidate/dtb-v3e-qos.dtb "$(cat $F/review-dwc3-iommu-sol-20261201/r38-build/cmdline.txt)"
python3 $D/tools/verify-boot.py $D/r47m.img $D/Image-r47m $D/initramfs-r47m.cpio.gz \
  $F/phase2-ufs-qos-20261130/candidate/dtb-v3e-qos.dtb $F/review-dwc3-iommu-sol-20261201/r38-build/cmdline.txt \
  $F/review-adbd-exit-opus-20261201/r46-offline.045z9V/r46.img > $D/payload-readback.txt
python3 $D/tools/offline-gate.py $D/kernel/vmlinux $D/kernel/modules.builtin $D/r47m.img > $D/gate-r47m.txt
```

- Inputs: `pack_boot.py` `97aba566…`, cmdline `7c6b20a4…`, original DTB `f7686af1…` (not recompiled, compatible `qcom,scm`).
- Readback: the kernel, ramdisk and DTB are byte-identical to their inputs, padding is zero, and the header equals r46.img outside the kernel/ramdisk size fields. The Image banner equals the payload banner (`#8 … 23:40:48 CST 2026`).

| Artifact | Size | SHA-256 |
|---|---|---|
| `r47m.img` (boot v2, 4096-byte pages) | 54784000 | `a6b6fca8f4f8dbad1d55d3920e389fbbf8fdae2aac9134fe993b0f87ae6df69a` |

## 6. Module symvers summary

- vmlinux: 8638 `__ksymtab` exports and 13717 `__crc` entries after `TRIM_UNUSED_KSYMS`.
- The 51 initramfs modules have 2718 `__versions` entries: 0 CRC mismatches and 0 unresolved.
