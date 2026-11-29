# Stage-A R1 qcom_iommu_util/iommu-logger offline rebuild report

Date: 2026-11-29. Exclusive writable directory: `/home/bruce/kernel_build/fx3_device_analysis/iommu-cma-provider-stage-a-r1-20261129/`.

## Verdict

**Offline rebuild and packaging gates PASS. Device execution remains HOLD: no boot, prepare, module load, ADB/fastboot/ARTEMIS, or other device operation is authorized by this report. Root review is required before any use.**

Final artifacts:

| artifact | SHA-256 |
|---|---|
| rebuilt `qcom_iommu_util.ko` | `764ae0f4f9c694c201b60714e56e3cede49d0299566b3c39472b513bfc052714` |
| rebuilt `iommu-logger.ko` | `348806a82932b8998d765bf4eb3a8c9fa14b482885030a1b88a2e60adc8eea90` |
| Stage-A R1 boot candidate `candidate/usb-cascade-repair.img` | `cce40a7a1df7e7d6a50431fa8bc522aab329ce6a12a5ec3e6dd0409f29e516e1` |
| candidate uncompressed newc CPIO | `fe5b362ab5168e1fa8c11c036db73be4cd65b2f15ad8a80a663e3726e84a7098` |
| candidate gzip ramdisk | `23651fa3c0d5d841f3f75593464aad0a1ad20dd6aa42b222b94c5a90f7718ff3` |

Both modules have exactly this vermagic:

```text
5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64
```

Their `scmversion` is `g5f6c469e916c-dirty`, intentionally following the controlled frozen release lineage rather than the wrong `g8b939bbf6d30` dist output lineage.

## Boundaries honored

- No ADB, fastboot, ARTEMIS, phone, prepare, boot, module load, SMC, or MMIO.
- `reviewed_run.py` was executed only as `reviewed_run.py --help`; output is in `logs/reviewed-run-help.txt`.
- No subagent, no git checkout/worktree, and no modification of `PROGRESS.md`.
- No objcopy/llvm-objcopy/strip or in-place rewriting tool was run on any original input. All build inputs were copied into this directory first.
- `lead-review/` was read only; nothing under it was modified, moved, or deleted.
- The two concurrent audit directories named in the task were not touched.
- The controlled input tree was never used as the make output directory. A full private copy was made at `work/kernel-controlled/` and the external modules were built there.

## Controlled tree identity and zero-write proof

The input tree was `fx3_device_analysis/usb-phy-core-controlled-pair-20261129/builds/src-controlled`, currently the **patched phy.c** same-path controlled build. This is irrelevant to these two IOMMU modules: they do not compile or include `drivers/usb/phy/phy.c`. Recorded hashes:

- `.config`: `2fd02f997518680e6bb585bb2f04d22d438e38e14a8dda4abfac7b2225d01a1a` (exact frozen IKCONFIG)
- `Module.symvers`: `b728e000817dc26692a2a6f2dd69fbd8104a47e83cbbcd764f29a23dd79ea90f`
- release: `5.15.197-o-g5f6c469e916c-dirty`
- patched `drivers/usb/phy/phy.c`: `c5a0cd48aa69acc40eefe70cd4b504ce22894cce2d40f9bbf205a634cc112c8e`
- controlled `.scmversion`: `-o-g5f6c469e916c-dirty`

Snapshot evidence:

- before: `snapshots/src-controlled-pre.jsonl`
- after: `snapshots/src-controlled-post.jsonl`
- comparison: `evidence/src-controlled-tree-comparison.json`

The snapshot recorded every entry under the controlled tree: type, mode, size, nanosecond mtime, symlink target where applicable, and SHA-256 for every regular file. Result: **99,185 entries before, 99,185 after, 0 changed, 0 added, 0 missing, 0 hash/read errors; identical=true**.

## Module source and composite provenance

Exact vendor files were copied from `/home/bruce/kernel_build/oneplus11_a16/kernel_platform/msm-kernel` into `work/module-src/`; hashes and dependency-list linkage are in `evidence/module-input-provenance.json`.

The distribution `.cmd` files and Makefile establish that `qcom_iommu_util` is a **six-object composite**, despite the `.cmd` symversion-concatenation line naming only four members that contribute exported-symbol symversions:

1. `qcom-iommu-util.o`
2. `qcom-dma-iommu-generic.o`
3. `io-pgtable-fast.o`
4. `dma-mapping-fast.o`
5. `qcom-io-pgtable-arm.o`
6. `qcom-io-pgtable-alloc.o`

This is proven by dist `qcom_iommu_util.mod`, which contains all six rows. The four-object list in the task is the symversion-concatenation subset, not the complete link membership. Omitting `io-pgtable-fast.o` or `qcom-io-pgtable-arm.o` would not reproduce the dist composite or the documented init table.

Dependency comparison against the dist `.cmd` files: 595 vendor dependency paths total; 579 are byte-identical in the controlled tree. Ten vendor-private dependency files absent from the controlled tree were copied exactly (three module-local headers plus `linux/dma-mapping-fast.h`, `linux/io-pgtable-fast.h`, `linux/qcom-dma-mapping.h`, `linux/qcom-io-pgtable.h`, `linux/qcom-iommu-util.h`, `soc/qcom/msm_tz_smmu.h`, and `soc/qcom/secure_buffer.h`). The fourth local header, `io-pgtable-arm.h`, was also copied exactly for a self-contained module source tree although a byte-identical controlled copy already existed. Six kernel-owned headers differ between `msm-kernel` and the controlled tree and were deliberately **not** copied over the controlled ABI authority: `arch/arm64/include/asm/cache.h`, `asm/processor.h`, `asm/sparsemem.h`, `include/linux/io-pgtable.h`, `include/linux/swiotlb.h`, and `include/uapi/linux/stat.h`. Their relevant differences are inert for the frozen configuration or unrelated to these modules (`CONFIG_MSM_TZ_SMMU` absent, `CONFIG_ARM64_KMALLOC64`/ nonlinear SWIOTLB distinctions not active, and no dependency use of the UAPI stat bit or removed prototype).

## Toolchain and compile flags

Toolchain: Android clang r450784e / LLD 14.0.7 from `oneplus11_a16/kernel_platform/prebuilts`, invoked with `ARCH=arm64 LLVM=1 LLVM_IAS=1 CROSS_COMPILE=aarch64-linux-gnu-`.

The build used the controlled tree's generated kbuild flags, so kernel-config-derived expansion (including KEXEC/KEXEC_FILE/KEXEC_CORE) is the frozen one. Non-config semantic flags from the dist compile line were preserved: aarch64 target, integrated assembler, little endian, armv8.5-a branch protection, PAC/BTI, fixed x18, O2, frame-pointer behavior, stack protector, shadow call stack, thin LTO/split LTO units, CFI cross-DSO, UBSAN bounds mode, warning/error set, DWARF v4, and the OPLUS/Android preprocessor spellings. The external-module adaptations are explicit in `work/module-src/Kbuild`:

- missing vendor-private include directory;
- vendor module config spellings `CONFIG_IOMMU_IO_PGTABLE_FAST=1`, `CONFIG_QCOM_IOMMU_UTIL_MODULE=1`, `CONFIG_QTI_IOMMU_SUPPORT_MODULE=1`, `CONFIG_QCOM_SECURE_BUFFER_MODULE=1`;
- `__ANDROID_COMMON_KERNEL__` and the five dist OPLUS macros;
- file/macro prefix mapping to the same logical `drivers/iommu/` names despite the private external path.

The remaining include-path difference is structural to an external module build: controlled kernel headers are authoritative, and vendor-private headers supply only files absent from that tree. The six differing kernel-owned msm headers were not allowed to override the frozen ABI headers.

## Peer symbols

`KBUILD_EXTRA_SYMBOLS` was `work/peer-Module.symvers.filtered` (`9a7ce4c4ef6ad8845b111ad553fe368622a908232270f56fa9c8e44e4c4a5324`). It was derived from the Stage-A peer symvers by removing all 8,638 `vmlinux` rows and the 24 rows owned by the two modules being rebuilt, leaving 1,155 legitimate peer-owned rows. The required row is exactly:

```text
0x398b9914	hyp_assign_phys	drivers/soc/qcom/secure_buffer	EXPORT_SYMBOL
```

`hyp_assign_phys` is the only peer import of `qcom_iommu_util.ko`; `iommu-logger.ko` has no peer imports.

## Rebuilt-module ABI audit

Machine evidence: `evidence/rebuilt-module-audit.json`.

| module | imports | kernel-first | peer | mismatches | untracked | `module_layout` |
|---|---:|---:|---:|---:|---:|---:|
| `qcom_iommu_util.ko` | 116 | 115 | 1 (`hyp_assign_phys`) | 0 | 0 | `0x0222dd63` |
| `iommu-logger.ko` | 13 | 13 | 0 | 0 | 0 | `0x0222dd63` |
| combined | 129 | 128 | 1 | **0** | **0** | both correct |

The two formerly failing CRCs are now exactly the frozen values:

- `iommu_get_msi_cookie`: `0x9267536b`
- `iommu_put_dma_cookie`: `0x94a28868`

## Binary comparison against dist

The compiled init table in the new `qcom_iommu_util.ko` matches the required order exactly:

1. `dma_mapping_fast_init.cfi_jt`
2. `qcom_dma_iommu_generic_driver_init.cfi_jt`
3. `qcom_arm_lpae_do_selftests.cfi_jt`
4. `qcom_io_pgtable_alloc_init.cfi_jt`

`qcom_arm_lpae_do_selftests` is still the compiled return-zero stub; `CONFIG_IOMMU_IO_PGTABLE_LPAE_SELFTEST` is off. Export names are unchanged: 22/22 qcom exports and 2/2 logger exports match dist exactly.

After normalizing only (a) `.rodata` relocation addends and (b) clang/LTO local hash labels, the disassembly of both new modules is identical to dist. Thus there is **no unexpected machine-code difference**. Section/name differences are accounted for as follows:

- `__versions`: same record names/order/counts, with exactly the two intentional CRC value changes caused by frozen KEXEC type expansion; no other import CRC changed.
- `.modinfo`: vermagic line now names the frozen `o-g5f6c469e916c-dirty` release; scmversion follows the same frozen lineage; the old dist `intree=Y` marker is absent because these are external/private rebuilds. These are expected provenance changes, not code changes.
- `.rodata`: content differs only in embedded source/header path spellings and resulting string layout. Dist carries `msm-kernel` absolute paths; the private controlled build carries controlled/private paths or `./include` paths. This changes rodata size slightly and relocation addends, but normalized instructions are identical.
- `.BTF`, `.debug_*`, `.llvm_addrsig`, `.symtab`, `.strtab`: expected non-ABI differences from controlled-tree DWARF/BTF producer versions, path provenance, external-module metadata, and local clang/LTO hash suffixes. No exported symbol name or machine-code semantic difference was found.
- `__UNIQUE_ID_*` local symbol numbers differ because the modinfo string sequence changed; `free_page_to_pool.llvm.*` numeric suffixes differ as LTO local provenance labels. Both are metadata naming artifacts.

## Reproducibility

The final module build was repeated from a fresh copy of the same source directory at the same path (`work/build1`):

- `qcom_iommu_util.ko`: run1 `764ae0f4…`, run2 `764ae0f4…`, byte-identical.
- `iommu-logger.ko`: run1 `348806a8…`, run2 `348806a8…`, byte-identical.

The boot package was also independently generated twice (`candidate/` and `candidate-repro/`); the two final images are byte-identical. An earlier cross-path comparison intentionally embedded different private paths and was not used as the reproducibility verdict.

## Stage-A R1 package and strict 34-module audit

The R1 package was constructed from the reviewed old Stage-A candidate, not from the raw 7216 baseline. Exactly the two module payloads were replaced; everything else logical in the newc archive is unchanged.

Frozen pinned components all read back correctly from the boot-v2 image:

- kernel Image: `0ff4cfba48ec933b9aa5683a3ccd0240e0f1640ea1cd1c544fc261e29448de0d`
- DTB: `712f5f1e832b36b7c69c485deec35020d06d704e89106230b2f7935ac12420e0`
- cmdline: `91fce6a370f0f8d4cba3a7685c3db05a90fae7554498a9d4e19c3024914b1e27`

Full strict packaged-module ABI audit (`candidate/module-abi-audit.json`):

- modules: **34**
- total modversion imports: **1,616**
- kernel-first checked: **1,552**
- peer checked: **64**
- mismatches: **0**
- untracked: **0**
- `module_layout`: `0x0222dd63` in all modules
- result: **PASS**

Closure/order audit (`evidence/module-load-order-closure.json`): **PASS**, zero order errors and zero topology problems. `arm_smmu` is not packaged or actively loaded; SSPHY is not actively loaded. `qcom_iommu_util` still depends on `secure_buffer`, and the Stage-A order remains `iommu-logger` then `qcom_iommu_util` after `secure_buffer`.

Independent boot-v2/newc readback against the old Stage-A candidate (`candidate/newc-readback-diff-vs-stagea.json`):

- payload changed: exactly `modules/iommu-logger.ko` and `modules/qcom_iommu_util.ko`
- added: none; removed: none
- entry order: identical
- metadata changed other than required file-size fields: none
- `modules.dep`: byte-identical, because filenames and the `secure_buffer` dependency did not change
- init, kernel, DTB, cmdline, all other module payloads, and all other logical CPIO entries: unchanged

## reviewed wrapper

`builder/reviewed_run.py` now has arm `iommu-cma-stagea-r1`, unique tag `usbfix-iommu-stagea-r1-reviewed-20261129`, pinned to image hash `cce40a7a1df7e7d6a50431fa8bc522aab329ce6a12a5ec3e6dd0409f29e516e1`. It was run only with `--help`. This is not authorization to execute it.

## Comparison with lead-review

Lead-review artifacts (read-only input):

- `qcom_iommu_util.ko` `34d71abbe12780de633e007e4ac1ef49ea3c2e63e975feced03a24fa158b1b13`
- `iommu-logger.ko` `dcdf2a2351c20b6cc8f0324a0c36be4f485dfbe8a3c3f6fbaf46b5f45ea8b7bc`
- image `e84d0e555a4c1e034c5da27411d2cdd6c03236e1c5273d02af7491a01ee82d95`

They do not byte-match this build. The important ABI facts do match: identical `__versions` records, same frozen vermagic, same dependency (`secure_buffer`), and normalized disassembly equality for both modules. The byte/image differences are explained by build provenance and metadata rather than ABI or machine-code behavior:

1. This rebuild used a full private copy of the specified `usb-phy-core-controlled-pair-20261129/builds/src-controlled` tree. Lead-review used the earlier isolated baseline/critical-artifact hybrid.
2. This build uses controlled frozen scmversion lineage `g5f6c469e916c-dirty`; lead has vendor/dist lineage `g8b939bbf6d30` without `-dirty`.
3. This build additionally pins dist-style logical file-prefix mapping and the non-config OPLUS/Android compile defines explicitly, then validates the resulting binary differences.
4. Consequently debug/BTF/modinfo/string-table bytes and build IDs differ even though instructions and ABI records match.
5. Since the image is a bytewise package of different `.ko` payloads, the final image hash necessarily differs; no packaging error is indicated by that difference.

Lead-review itself notes an as-run malformed vmlinux pin in its build receipt. No such pin is used here; this report's controlled input identity and zero-write proof are independent full-tree snapshots.

## Remaining HOLD

Offline static gates pass. The sole HOLD is deliberate and material: **no runtime or boot evidence exists**. Root must review `REVIEW_BEFORE_BOOT.md` and explicitly authorize any later execution. Even then, the wrapper's documented device preflight, stock identity, circuit-breaker, pre/post capture, module-load/bind separation, and stock-recovery checks remain mandatory.
