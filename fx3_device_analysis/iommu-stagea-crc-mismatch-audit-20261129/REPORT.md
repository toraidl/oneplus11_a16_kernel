# Stage-A qcom_iommu_util CRC mismatch audit — offline analysis only

Date: 2026-11-29. Exclusive writable directory:
`/home/bruce/kernel_build/fx3_device_analysis/iommu-stagea-crc-mismatch-audit-20261129/`.

## Boundary and methods

No ADB, fastboot, ARTEMIS, phone access, `reviewed_run.py`, `make`, kernel/module compilation, object linking, shared-tree write, Git checkout/worktree, or subagent was used. Everything written by this audit is inside the directory above. All other trees were read-only inputs; `fx3_device_analysis/usb-phy-core-controlled-pair-20261129/` is mutable by another worker, so statements about it are moment-in-time read-only observations.

The only compiler-adjacent analysis was **preprocess-only** `clang -E` plus the already-built `genksyms` parser, with stdout and outputs confined to this audit directory. No `.o`, `.ko`, dependency file, kernel image, or build-tree output was produced. The exact commands are recorded in [genksyms/exact-controlled/commands.json](/home/bruce/kernel_build/fx3_device_analysis/iommu-stagea-crc-mismatch-audit-20261129/genksyms/exact-controlled/commands.json) and [genksyms/dist-no-kexec/commands.json](/home/bruce/kernel_build/fx3_device_analysis/iommu-stagea-crc-mismatch-audit-20261129/genksyms/dist-no-kexec/commands.json).

## Executive answer

The Stage-A report is correct: the actual `qcom_iommu_util.ko` really imports `iommu_get_msi_cookie` with CRC `0x4b0f89f7` and `iommu_put_dma_cookie` with CRC `0xd8813281`, while the frozen kernel really exports `0x9267536b` and `0x94a28868`. Those are the only two mismatches among the 129 imports of `qcom_iommu_util.ko` plus `iommu-logger.ko`; all 127 other imports match, with zero untracked imports.

The module was produced by/for the `out/kona-thinlto` `5.15.197-g8b939bbf6d30-dirty` build, not the frozen `5.15.197-o-g5f6c469e916c-dirty` kernel. Its exact byte hash appears in `out/kona-thinlto/msm-kernel/drivers/iommu/qcom_iommu_util.ko` and `out/kona-thinlto/dist/qcom_iommu_util.ko`; the matching wrong CRCs appear in that build's `Module.symvers`/`vmlinux.symvers`. The frozen CRCs are reproduced by the controlled frozen-configuration builds whose `Module.symvers` is exactly `b728e000817dc26692a2a6f2dd69fbd8104a47e83cbbcd764f29a23dd79ea90f`.

Root cause is proven to type-expansion level: the dist kernel embedded configuration has `CONFIG_KEXEC`/`CONFIG_KEXEC_FILE` off and consequently lacks `CONFIG_KEXEC_CORE`/`CONFIG_CRASH_CORE`, while the frozen kernel has them on. `drivers/iommu/dma-iommu.c` includes `<linux/crash_dump.h>` at line 26; `include/linux/crash_dump.h` includes `<linux/kexec.h>` at line 5; `include/linux/kexec.h` includes `<linux/module.h>` only under `CONFIG_KEXEC_CORE` at lines 23-28. Therefore genksyms sees the complete `struct module` in the frozen configuration, but only `struct module { UNKNOWN }` in the dist configuration. That changes the recursive expansion reached through `struct device_driver.owner` (`include/linux/device/driver.h:99`), `struct device.driver` (`include/linux/device.h:485`), `iommu_fault_handler_t`, and `struct iommu_domain`. It is a conservative modversions ABI expansion difference, **not** a proven layout difference in `struct iommu_domain` or `struct device`.

## 1. Independent verification of the mismatch

### Artifact identity

Verified hashes:

- `qcom_iommu_util.ko`: `8238c1a78cfd24cc6c74748b44e730cfc89d22c36722275f5c51cea9193dc37c`
- `iommu-logger.ko`: `f42d653dbb713f5952b47269ea1928a6d41d34f6c13c7ee9de5b468ef426dd98`
- frozen `Module.symvers`: `b728e000817dc26692a2a6f2dd69fbd8104a47e83cbbcd764f29a23dd79ea90f`
- peer/dist combined `Module.symvers`: `925ddca2c4bde9d8c9b1e902e74e3119194cc33036a1dfe2164204394b1512ae`
- frozen vmlinux preserved artifact: `8d05d7468729dbc47466405bed77e94f088495c974ecfc6a5ef17e21c749dfe0`
- frozen kernel Image: `0ff4cfba48ec933b9aa5683a3ccd0240e0f1640ea1cd1c544fc261e29448de0d`

Raw evidence: [raw/artifact-identity-and-qcom-versions.txt](/home/bruce/kernel_build/fx3_device_analysis/iommu-stagea-crc-mismatch-audit-20261129/raw/artifact-identity-and-qcom-versions.txt), [raw/qcom-module-copy-and-target-records.txt](/home/bruce/kernel_build/fx3_device_analysis/iommu-stagea-crc-mismatch-audit-20261129/raw/qcom-module-copy-and-target-records.txt), [raw/controlled-frozen-hashes-target-rows.txt](/home/bruce/kernel_build/fx3_device_analysis/iommu-stagea-crc-mismatch-audit-20261129/raw/controlled-frozen-hashes-target-rows.txt).

### ELF `__versions` evidence

The module `__versions` section is at file offset `0xbf00`, size `0x1d00`, with 116 64-byte LP64 records. Independent parser output is in [raw/modversion-comparison.json](/home/bruce/kernel_build/fx3_device_analysis/iommu-stagea-crc-mismatch-audit-20261129/raw/modversion-comparison.json) and [raw/modversion-comparison.tsv](/home/bruce/kernel_build/fx3_device_analysis/iommu-stagea-crc-mismatch-audit-20261129/raw/modversion-comparison.tsv).

| symbol | module record | module bytes / CRC | frozen symvers row | frozen CRC | result |
|---|---:|---|---:|---:|---|
| `iommu_get_msi_cookie` | index 34, file offset `0xc780` | bytes `f7 89 0f 4b` = `0x4b0f89f7` | line 6863 | `0x9267536b` | mismatch |
| `iommu_put_dma_cookie` | index 47, file offset `0xcac0` | bytes `81 32 81 d8` = `0xd8813281` | line 8389 | `0x94a28868` | mismatch |

The frozen vmlinux itself confirms the frozen values as absolute `__crc_` symbols: `__crc_iommu_get_msi_cookie = 0x9267536b`, `__crc_iommu_put_dma_cookie = 0x94a28868`, and `__crc_module_layout = 0x0222dd63`. See [raw/vmlinux-crc-symbols.txt](/home/bruce/kernel_build/fx3_device_analysis/iommu-stagea-crc-mismatch-audit-20261129/raw/vmlinux-crc-symbols.txt).

Counts:

- `qcom_iommu_util.ko`: 116 imports; 115 kernel-first + 1 peer (`hyp_assign_phys` from `drivers/soc/qcom/secure_buffer`); 114 matches, exactly the 2 mismatches above, 0 untracked.
- `iommu-logger.ko`: 13 imports; all kernel-first; 13 matches, 0 mismatches, 0 untracked.
- Combined: 129 imports; 127 matches, 2 mismatches, 0 untracked. `module_layout` matches at `0x0222dd63` in both modules.

Thus **all other qcom_iommu_util/iommu-logger imports match** under the kernel-first/peer-fallback rule.

## 2. Which build produced the module CRCs

The module hash `8238c1a78cfd24cc6c74748b44e730cfc89d22c36722275f5c51cea9193dc37c` is byte-identical at all three paths:

- `/home/bruce/kernel_build/fx3_device_analysis/iommu-cma-provider-stage-a-20261129/source/modules/qcom_iommu_util.ko`
- `/home/bruce/kernel_build/oneplus11_a16/kernel_platform/out/kona-thinlto/dist/qcom_iommu_util.ko`
- `/home/bruce/kernel_build/oneplus11_a16/kernel_platform/out/kona-thinlto/msm-kernel/drivers/iommu/qcom_iommu_util.ko`

`modinfo` reports `vermagic: 5.15.197-g8b939bbf6d30-dirty SMP preempt mod_unload modversions aarch64` and `scmversion: g8b939bbf6d30-dirty`. The `msm-kernel` output release file is `5.15.197-g8b939bbf6d30-dirty`; the frozen/controlled release is `5.15.197-o-g5f6c469e916c-dirty`. See [raw/module-modinfo.txt](/home/bruce/kernel_build/fx3_device_analysis/iommu-stagea-crc-mismatch-audit-20261129/raw/module-modinfo.txt) and [raw/qcom-module-call-sites.txt](/home/bruce/kernel_build/fx3_device_analysis/iommu-stagea-crc-mismatch-audit-20261129/raw/qcom-module-call-sites.txt).

The wrong CRCs are literal `vmlinux` rows in `out/kona-thinlto/dist/Module.symvers`, `out/kona-thinlto/dist/vmlinux.symvers`, `out/kona-thinlto/gki_kernel/dist/vmlinux.symvers`, and `out/kona-thinlto/msm-kernel/Module.symvers`. The little-endian CRC bytes are also in the direct dist `qcom_iommu_util.ko`. Therefore the producing/propagating tree is the `kona-thinlto` `g8b939bbf6d30` output family.

### Bounded workspace scan

The scan walked 56,773 directories / 834,279 filename entries under `/home/bruce/kernel_build` (pruning `.git`, `.repo`, caches), found 103 `Module.symvers`/`*.symvers` files and 6 directories named `dist`, parsed every symvers text file, and scanned dist direct files only in a bounded way: small files for ASCII hex plus the two relevant `.ko` payloads for raw little-endian CRC bytes. Huge `vmlinux`/Image payloads were not wholesale scanned; selected vmlinux CRC symbols were extracted with `llvm-readelf` instead. Complete machine-readable evidence is [raw/kernel-build-symvers-dist-inventory.json](/home/bruce/kernel_build/fx3_device_analysis/iommu-stagea-crc-mismatch-audit-20261129/raw/kernel-build-symvers-dist-inventory.json), [raw/symvers-inventory.tsv](/home/bruce/kernel_build/fx3_device_analysis/iommu-stagea-crc-mismatch-audit-20261129/raw/symvers-inventory.tsv), and [raw/target-crc-hits.tsv](/home/bruce/kernel_build/fx3_device_analysis/iommu-stagea-crc-mismatch-audit-20261129/raw/target-crc-hits.tsv).

Important negative/positive nuance: `out/kona-nolto` also contains the same two target CRCs, but its vmlinux symvers differs from frozen in 5,250 rows, so it is merely another no-KEXEC/type-expansion-affected kernel output, not the producer of this exact module. The strong producer evidence is the exact `.ko` byte identity plus matching `g8b939bbf6d30` vermagic and symvers in `kona-thinlto`.

### Every symvers hit path, grouped by byte identity and comparison to frozen

### `925ddca2c4bde9d8c9b1e902e74e3119194cc33036a1dfe2164204394b1512ae` — combined vmlinux+vendor peer Module.symvers byte identity

Comparison to frozen `b728`: vmlinux rows: 11 CRC differences, 0 missing, 0 added; all rows: 11 CRC differences, 10 missing, 1179 added.

The 11 vmlinux-row CRC differences are: `inode_newsize_ok`, `iommu_dma_enable_best_fit_algo`, `iommu_dma_get_resv_regions`, `iommu_get_dma_cookie`, `iommu_get_msi_cookie`, `iommu_put_dma_cookie`, `kernel_kobj`, `notify_change`, `of_fdt_unflatten_tree`, `setattr_copy`, `setattr_prepare`.

Hit paths:

- `/home/bruce/kernel_build/fx3_device_analysis/adc5-channel-repair-20261129/build/input/peer-Module.symvers`
- `/home/bruce/kernel_build/fx3_device_analysis/adc5-channel-repair-20261129/build/kbuild-out/Module.symvers`
- `/home/bruce/kernel_build/fx3_device_analysis/adc5-channel-repair-20261129/build/kbuild-out-v3/Module.symvers`
- `/home/bruce/kernel_build/fx3_device_analysis/hsphy-dpdm-smb5-20261129/source/input/abi/peer-Module.symvers`
- `/home/bruce/kernel_build/fx3_device_analysis/hsphy-dpdm-smb5-20261129/source/input/evidence/thinlto-Module.symvers`
- `/home/bruce/kernel_build/fx3_device_analysis/iio-gate-fix-20261129/source/input/abi/peer-Module.symvers`
- `/home/bruce/kernel_build/fx3_device_analysis/iommu-cma-provider-stage-a-20261129/source/kernel/peer-Module.symvers`
- `/home/bruce/kernel_build/fx3_device_analysis/reserve5-writer-offline/build/msm-kernel-output/Module.symvers`
- `/home/bruce/kernel_build/fx3_device_analysis/reserve5-writer-offline/evidence/msm-peer.Module.symvers`
- `/home/bruce/kernel_build/fx3_device_analysis/scm-kexec-minimal-repair-20261129/build/peer-full.Module.symvers`
- `/home/bruce/kernel_build/fx3_device_analysis/scm-kexec-minimal-repair-v2-20261129/build/peer-full.Module.symvers`
- `/home/bruce/kernel_build/fx3_device_analysis/scm-readiness-candidate-20261129/source/kernel/original-peer-Module.symvers`
- `/home/bruce/kernel_build/fx3_device_analysis/scm-readiness-candidate-r1-20261129/source/kernel/original-peer-Module.symvers`
- `/home/bruce/kernel_build/fx3_device_analysis/smb5-provider-candidate-20261129/build/input/peer-Module.symvers`
- `/home/bruce/kernel_build/fx3_device_analysis/ssphy-clock-contract-repair-20261129/source/kernel/dist-Module.symvers`
- `/home/bruce/kernel_build/fx3_device_analysis/ssphy-clock-contract-repair-20261129/source/kernel/peer-Module.symvers`
- `/home/bruce/kernel_build/fx3_device_analysis/ssphy-provider-candidate-20261129/source/kernel/dist-Module.symvers`
- `/home/bruce/kernel_build/fx3_device_analysis/ssphy-provider-candidate-20261129/source/kernel/peer-Module.symvers`
- `/home/bruce/kernel_build/fx3_device_analysis/ssphy-reg-contract-repair-20261129/source/kernel/dist-Module.symvers`
- `/home/bruce/kernel_build/fx3_device_analysis/ssphy-reg-contract-repair-20261129/source/kernel/peer-Module.symvers`
- `/home/bruce/kernel_build/fx3_device_analysis/tlmm-mask-adc5-v3-20261129/source/input/abi/peer-Module.symvers`
- `/home/bruce/kernel_build/fx3_device_analysis/tlmm-reserved-ranges-20261129/source/input/peer-Module.symvers`
- `/home/bruce/kernel_build/oneplus11_a16/kernel_platform/out/kona-thinlto/dist/Module.symvers`
- `/home/bruce/kernel_build/oneplus11_a16/kernel_platform/out/kona-thinlto/msm-kernel/Module.symvers`

### `469579a72e562c6f619f6d886297079a0442d2baec7bd28d70b90a6852a755aa` — vmlinux-only symvers byte identity

Comparison to frozen `b728`: vmlinux rows: 11 CRC differences, 0 missing, 0 added; all rows: 11 CRC differences, 10 missing, 0 added.

The 11 vmlinux-row CRC differences are: `inode_newsize_ok`, `iommu_dma_enable_best_fit_algo`, `iommu_dma_get_resv_regions`, `iommu_get_dma_cookie`, `iommu_get_msi_cookie`, `iommu_put_dma_cookie`, `kernel_kobj`, `notify_change`, `of_fdt_unflatten_tree`, `setattr_copy`, `setattr_prepare`.

Hit paths:

- `/home/bruce/kernel_build/fx3_device_analysis/reserve5-writer-offline/evidence/out-gki-dist.vmlinux.symvers`
- `/home/bruce/kernel_build/oneplus11_a16/kernel_platform/out/kona-thinlto/dist/vmlinux.symvers`
- `/home/bruce/kernel_build/oneplus11_a16/kernel_platform/out/kona-thinlto/gki_kernel/dist/vmlinux.symvers`

### `cd72bd4be27dd0325a6d204102aedb0ea3e6f3ac74a64ee085d05ba7443e728e` — peer symvers variant with same vmlinux symbol/CRC map but reordered/changed non-vmlinux rows

Comparison to frozen `b728`: vmlinux rows: 11 CRC differences, 0 missing, 0 added; all rows: 11 CRC differences, 10 missing, 1179 added.

The 11 vmlinux-row CRC differences are: `inode_newsize_ok`, `iommu_dma_enable_best_fit_algo`, `iommu_dma_get_resv_regions`, `iommu_get_dma_cookie`, `iommu_get_msi_cookie`, `iommu_put_dma_cookie`, `kernel_kobj`, `notify_change`, `of_fdt_unflatten_tree`, `setattr_copy`, `setattr_prepare`.

Hit paths:

- `/home/bruce/kernel_build/fx3_device_analysis/scm-readiness-candidate-20261129/candidate/actual-peer.Module.symvers`
- `/home/bruce/kernel_build/fx3_device_analysis/scm-readiness-candidate-r1-20261129/candidate/actual-peer.Module.symvers`

### `ee9b677cf1eda2b535c7adc2a1c9ead6c81e1169a7ebca2f3b6e9aa440fc7e1d` — kona-nolto kernel-only Module.symvers

Comparison to frozen `b728`: vmlinux rows: 5250 CRC differences, 2 missing, 0 added; all rows: 5250 CRC differences, 2 missing, 0 added.

The differing-symbol list is intentionally not inlined; see `raw/target-hit-symvers-comparisons.json`.

Hit paths:

- `/home/bruce/kernel_build/oneplus11_a16/kernel_platform/out/kona-nolto/gki_kernel/common/Module.symvers`

### `45c245bc0190770f6e338001bb6be42a0b4e818da6943e104a15480dc88e6a10` — kona-nolto vmlinux.symvers

Comparison to frozen `b728`: vmlinux rows: 5250 CRC differences, 2 missing, 0 added; all rows: 5250 CRC differences, 12 missing, 0 added.

The differing-symbol list is intentionally not inlined; see `raw/target-hit-symvers-comparisons.json`.

Hit paths:

- `/home/bruce/kernel_build/oneplus11_a16/kernel_platform/out/kona-nolto/gki_kernel/common/vmlinux.symvers`


Direct dist scan hits, in addition to the symvers rows above, were:

- `/home/bruce/kernel_build/oneplus11_a16/kernel_platform/out/kona-thinlto/dist/Module.symvers` — ASCII hits for both wrong CRCs
- `/home/bruce/kernel_build/oneplus11_a16/kernel_platform/out/kona-thinlto/dist/vmlinux.symvers` — ASCII hits for both wrong CRCs
- `/home/bruce/kernel_build/oneplus11_a16/kernel_platform/out/kona-thinlto/gki_kernel/dist/vmlinux.symvers` — ASCII hits for both wrong CRCs
- `/home/bruce/kernel_build/oneplus11_a16/kernel_platform/out/kona-thinlto/dist/qcom_iommu_util.ko` — raw little-endian bytes of both wrong CRCs

## 3. Root cause of the CRC difference

### Exported declarations

The declarations are in `include/linux/dma-iommu.h`:

- line 18: `int iommu_get_msi_cookie(struct iommu_domain *domain, dma_addr_t base);`
- line 19: `void iommu_put_dma_cookie(struct iommu_domain *domain);`

Definitions/exports are in `drivers/iommu/dma-iommu.c`: `iommu_get_msi_cookie` at lines 138-156 and `iommu_put_dma_cookie` at lines 165-183. `struct iommu_domain` is defined at `include/linux/iommu.h:101-109`. Source hashes for these files are byte-identical between shared `common` and the controlled private tree; see [raw/relevant-source-and-config-hashes.txt](/home/bruce/kernel_build/fx3_device_analysis/iommu-stagea-crc-mismatch-audit-20261129/raw/relevant-source-and-config-hashes.txt). Thus source drift is not the cause.

### Exact configuration delta

The embedded IKCONFIG extracted directly from `out/kona-thinlto/dist/vmlinux` is byte-identical to preserved `fx3_device_analysis/dist-kernel.config`, SHA256 `1be3fe4f5035ed8e2aed3d26a5724c1d2312b9dc9472f71944513d8ab20d2177`; see [raw/dist-vmlinux-ikconfig.txt](/home/bruce/kernel_build/fx3_device_analysis/iommu-stagea-crc-mismatch-audit-20261129/raw/dist-vmlinux-ikconfig.txt). Frozen embedded config SHA256 is `2fd02f997518680e6bb585bb2f04d22d438e38e14a8dda4abfac7b2225d01a1a`.

The complete key-level difference has only 9 keys, recorded in [raw/config-key-diff-frozen-vs-distkernel.txt](/home/bruce/kernel_build/fx3_device_analysis/iommu-stagea-crc-mismatch-audit-20261129/raw/config-key-diff-frozen-vs-distkernel.txt):

| key | frozen | dist kernel |
|---|---|---|
| `CONFIG_KEXEC` | `y` | not set |
| `CONFIG_KEXEC_FILE` | `y` | not set |
| `CONFIG_KEXEC_CORE` | `y` | absent |
| `CONFIG_CRASH_CORE` | `y` | absent |
| `CONFIG_KEXEC_SIG` | not set | absent |
| `CONFIG_CC_CAN_LINK` | absent | `y` |
| `CONFIG_CC_CAN_LINK_STATIC` | absent | `y` |
| `CONFIG_UAPI_HEADER_TEST` | absent | `y` |
| `CONFIG_PAHOLE_VERSION` | `131` | `123` |

### Genksyms reproduction proof

No `.symtypes` files were present in either output. I privately reproduced them preprocess-only. Two results are exact byte-for-byte matches to pre-existing `.o.symversions` artifacts:

| case | produced `dma-iommu.o.symversions` hash | pre-existing matching artifact | target CRCs |
|---|---|---|---|
| exact controlled/frozen config | `55db1e0cd784d2d2d7b6d357955358d4526947328bf3f8323cbb0e49fc99ba89` | controlled/frozen build `drivers/iommu/dma-iommu.o.symversions` same hash | frozen values `0x9267536b`, `0x94a28868` |
| synthesized dist no-KEXEC config | `7d6d5a397f4cf59a8fb08991c1c5f787471886526516690185218aaf9ff0b8b5` | original `out/kona-thinlto/gki_kernel/common/drivers/iommu/dma-iommu.o.symversions` same hash | wrong values `0x4b0f89f7`, `0xd8813281` |

See [raw/genksyms-private-reproduction-summary.json](/home/bruce/kernel_build/fx3_device_analysis/iommu-stagea-crc-mismatch-audit-20261129/raw/genksyms-private-reproduction-summary.json), [raw/dma-iommu-symversions.txt](/home/bruce/kernel_build/fx3_device_analysis/iommu-stagea-crc-mismatch-audit-20261129/raw/dma-iommu-symversions.txt), and the full expansions under [genksyms/](/home/bruce/kernel_build/fx3_device_analysis/iommu-stagea-crc-mismatch-audit-20261129/genksyms).

The synthesized dist case changed only the generated autoconf macros needed to represent the nine-key config delta; it did not change source or compile flags relevant to types. Reproducing both the exact frozen and exact wrong output hashes isolates the difference to the configuration macros. The type-relevant macro is `CONFIG_KEXEC_CORE`/`CRASH_CORE`; the other differences are linker/toolchain/UAPI/pahole metadata and have no type-layout role.

### Differing genksyms type

The exact expansion has a fully defined `struct module` at `genksyms/exact-controlled/dma-iommu.symtypes:116`; the no-KEXEC expansion has `s#module struct module { UNKNOWN }` at `genksyms/dist-no-kexec/dma-iommu.symtypes:50`. Both expansions have identical textual `struct device_driver`, `struct device`, and `struct iommu_domain` lines except for what `s#module` expands to. See [raw/genksyms-struct-module-evidence.txt](/home/bruce/kernel_build/fx3_device_analysis/iommu-stagea-crc-mismatch-audit-20261129/raw/genksyms-struct-module-evidence.txt) and [raw/dma-iommu-symtypes-exact-vs-dist.diff](/home/bruce/kernel_build/fx3_device_analysis/iommu-stagea-crc-mismatch-audit-20261129/raw/dma-iommu-symtypes-exact-vs-dist.diff).

The include/type chain is:

1. `drivers/iommu/dma-iommu.c:26` includes `<linux/crash_dump.h>`.
2. `include/linux/crash_dump.h:5` includes `<linux/kexec.h>`.
3. `include/linux/kexec.h:23-28` includes `<linux/module.h>` only under `CONFIG_KEXEC_CORE`.
4. `include/linux/module.h:365` starts the complete `struct module` definition.
5. `include/linux/device/driver.h:99` has `struct module *owner` in `struct device_driver`.
6. `include/linux/device.h:485` has `struct device_driver *driver` in `struct device`.
7. `include/linux/iommu.h:105` embeds `iommu_fault_handler_t handler`; that typedef at lines 61-62 references `struct device`, so the exported `iommu_get_msi_cookie(struct iommu_domain *, dma_addr_t)` and `iommu_put_dma_cookie(struct iommu_domain *)` inherit the changed recursive expansion.

This also explains the broader `dma-iommu.c` export CRC drift beyond the two imported by the vendor module. The 11 total vmlinux-row differences between wrong dist symvers and frozen are `inode_newsize_ok`, `kernel_kobj`, `notify_change`, `of_fdt_unflatten_tree`, `setattr_copy`, `setattr_prepare`, and all six dma-iommu exports. Those other nine do not affect the two Stage-A modules because they are not imported by them.

## 4. Vendor module use and layout exposure

The qcom module is a composite object: `.qcom_iommu_util.o.cmd` concatenates symversions for `qcom-iommu-util.o`, `qcom-dma-iommu-generic.o`, `dma-mapping-fast.o`, and `qcom-io-pgtable-alloc.o`, then archives them into `qcom_iommu_util.o`. See [raw/qcom-module-call-sites.txt](/home/bruce/kernel_build/fx3_device_analysis/iommu-stagea-crc-mismatch-audit-20261129/raw/qcom-module-call-sites.txt).

The only mismatched import call sites in the vendor module source are in `drivers/iommu/dma-mapping-fast.c`:

- line 950: `ret = iommu_get_msi_cookie(fast->domain, msi_iova_base);`
- line 1000: `iommu_put_dma_cookie(domain);`

Line 934 directly tests `fast->domain->iova_cookie`, so the module does rely on the offset/layout of `struct iommu_domain` in addition to calling the exported functions. The surrounding code also uses core layouts such as `struct device` (`of_node`, `cma_area`, driver/mapping relationships), `struct iommu_resv_region`, `struct io_pgtable_cfg`, `struct io_pgtable_ops`, `struct scatterlist`, and platform-device wrappers.

However, independent existing normalized ABI evidence comparing frozen canonical vmlinux, dist vmlinux, and the qcom module reports exact matches for the key layouts: `iommu_domain` size 72/7 members, `device` size 912/34 filtered members, `dev_iommu` 88, `io_pgtable_cfg` 88, `io_pgtable_ops` 48, `iommu_device` 40, `platform_device` 1008, `scatterlist` 32, and `device_node` 248, with zero mismatched/missing members in the compared fields. See [raw/abi-layout-status.txt](/home/bruce/kernel_build/fx3_device_analysis/iommu-stagea-crc-mismatch-audit-20261129/raw/abi-layout-status.txt) and the prior read-only input `/home/bruce/kernel_build/fx3_device_analysis/iommu-abi-extractor-review-20261129/evidence/normalized-abi-comparison.json`. My pahole spot-check also shows identical `iommu_domain`, `device`, `iommu_ops`, `iommu_dma_cookie`, and `iova_domain` layouts in frozen and dist vmlinux artifacts; see [raw/pahole-key-types-vmlinux.txt](/home/bruce/kernel_build/fx3_device_analysis/iommu-stagea-crc-mismatch-audit-20261129/raw/pahole-key-types-vmlinux.txt).

Conclusion: the vendor module embeds/dereferences kernel struct layouts, but **no layout difference was found** in the relevant structs. The CRC failure is because genksyms deliberately hashes the recursive type namespace, including whether complete `struct module` was visible, not because a proven field offset changed. It remains a hard loader ABI mismatch and must not be waved through.

## 5. Repair options, ranked by risk — proposal only, not implemented

### Option 1 — lowest risk: rebuild only the vendor modules against the frozen-compatible controlled kernel output

Rebuild `qcom_iommu_util.ko` and, for coherent provenance, `iommu-logger.ko` in a new isolated output directory against the controlled/frozen kernel build tree whose `Module.symvers` is exactly `b728e000817dc26692a2a6f2dd69fbd8104a47e83cbbcd764f29a23dd79ea90f` and whose release is `5.15.197-o-g5f6c469e916c-dirty`.

Prerequisites:

- explicit authorization for a new isolated build; this audit did not perform it
- controlled/frozen source tree and generated headers matching frozen IKCONFIG `2fd02f997518680e6bb585bb2f04d22d438e38e14a8dda4abfac7b2225d01a1a`
- same Android clang r450784e/LLD toolchain and vendor module source
- kernel `Module.symvers` `b728` as the kernel-first input plus legitimate peer-module symvers for `secure_buffer` and other peer exports
- no shared-tree writes and no reuse of the wrong `g8b939bbf6d30` output as the kernel ABI provider

Verification:

1. `modinfo` vermagic/scmversion must match the frozen `o-g5f6c469e916c` release lineage.
2. Parse the new `.ko` `__versions`; all kernel-first imports must match frozen `b728`, including the two target CRCs `0x9267536b`/`0x94a28868`.
3. Peer fallback must be only for legitimate peer-owned exports such as `hyp_assign_phys`; zero untracked and zero mismatches.
4. Repeat the full packaged-module audit for every module in the initramfs.
5. Compare module source hashes and composite object membership so no source drift is hidden.

Residual risk: low-to-moderate. The type layouts already match, but only a real rebuild proves modpost/linker/module ordering behavior.

### Option 2 — coherent full kernel+vendor rebuild from one controlled tree

Build the kernel and all vendor modules together in one clean controlled tree using frozen exact config and source provenance. This eliminates cross-output drift architecturally.

Prerequisites: much larger build authorization, controlled vendor output inclusion, frozen metadata reconstruction, and acceptance that the resulting kernel Image may not be byte-identical to frozen (the prior controlled baseline already did not reproduce frozen Image bytes despite matching symvers).

Verification: everything in Option 1 plus whole-kernel Image/vmlinux/hash reproducibility review and full boot-package provenance. Risk: moderate because it may replace the pinned frozen kernel rather than only repairing modules.

### Option 3 — use the `g8b939bbf6d30` dist kernel instead of the frozen kernel

This would make the modules consistent with their original kernel family but violates the frozen Stage-A kernel pin and discards the frozen kernel's KEXEC/kexec-file configuration and controlled provenance. Verification would require a complete new kernel/runtime validation matrix. Risk: high for the Stage-A objective; not recommended.

### Option 4 — remove or redesign the fast MSI-cookie path

Do not load `qcom_iommu_util`, or modify vendor source so `fast_smmu_reserve_msi_iova()` does not call `iommu_get_msi_cookie` and `fast_smmu_put_dma_cookie()` does not call `iommu_put_dma_cookie`. Simply dropping the module defeats Stage-A provider coverage. Source redesign would need a replacement MSI-reservation lifecycle and proof that no MSI doorbell IOVA is required or is safely reserved by other means. Verification would require symbols no longer present in `__versions`, compile-time call-graph review, and runtime DMA/IOMMU validation. Risk: high and function-changing.

### Rejected: CRC/header patching

Do **not** patch `.ko` `__versions`, `Module.symvers`, vmlinux CRC symbols, modinfo, vermagic, or headers. That would falsify provenance and bypass a conservative ABI check without proving semantic compatibility; it can also invalidate signing/attestation assumptions and make later audits meaningless. It is explicitly rejected regardless of how small the binary edit would be.

## Unproven / bounded points

1. No repaired module was built or verified; Option 1 is a proposal only.
2. The no-KEXEC root cause is proven for `dma-iommu` genksyms output by exact `.symversions` reproduction, but no attempt was made to root-cause the other non-imported vmlinux CRC differences (`inode_newsize_ok`, `kernel_kobj`, `notify_change`, `of_fdt_unflatten_tree`, `setattr_copy`, `setattr_prepare`) individually.
3. The workspace scan is exhaustive for `Module.symvers`/`*.symvers` filenames and bounded inside `dist` directories by design; huge binary payloads were not wholesale scanned. Selected relevant binaries were parsed/extracted directly.
4. The normalized ABI layout matrix covers the key compared members, not every byte/member of every transitive kernel type. It is strong evidence of no relevant layout drift, not a whole-ABI uniqueness proof.
5. `usb-phy-core-controlled-pair-20261129` is active/mutable; this audit used stable frozen artifacts where possible and does not rely on mutable vmlinux hashes there for its conclusion.
6. Runtime behavior was not tested and no boot/module load is authorized by this audit.

## Evidence index

Key raw evidence files:

- [raw/modversion-comparison.tsv](/home/bruce/kernel_build/fx3_device_analysis/iommu-stagea-crc-mismatch-audit-20261129/raw/modversion-comparison.tsv)
- [raw/qcom-module-copy-and-target-records.txt](/home/bruce/kernel_build/fx3_device_analysis/iommu-stagea-crc-mismatch-audit-20261129/raw/qcom-module-copy-and-target-records.txt)
- [raw/vmlinux-crc-symbols.txt](/home/bruce/kernel_build/fx3_device_analysis/iommu-stagea-crc-mismatch-audit-20261129/raw/vmlinux-crc-symbols.txt)
- [raw/target-crc-hits.tsv](/home/bruce/kernel_build/fx3_device_analysis/iommu-stagea-crc-mismatch-audit-20261129/raw/target-crc-hits.tsv)
- [raw/target-hit-symvers-comparisons.json](/home/bruce/kernel_build/fx3_device_analysis/iommu-stagea-crc-mismatch-audit-20261129/raw/target-hit-symvers-comparisons.json)
- [raw/genksyms-private-reproduction-summary.json](/home/bruce/kernel_build/fx3_device_analysis/iommu-stagea-crc-mismatch-audit-20261129/raw/genksyms-private-reproduction-summary.json)
- [raw/genksyms-struct-module-evidence.txt](/home/bruce/kernel_build/fx3_device_analysis/iommu-stagea-crc-mismatch-audit-20261129/raw/genksyms-struct-module-evidence.txt)
- [raw/root-cause-source-lines.txt](/home/bruce/kernel_build/fx3_device_analysis/iommu-stagea-crc-mismatch-audit-20261129/raw/root-cause-source-lines.txt)
- [raw/qcom-module-call-sites.txt](/home/bruce/kernel_build/fx3_device_analysis/iommu-stagea-crc-mismatch-audit-20261129/raw/qcom-module-call-sites.txt)
- [raw/abi-layout-status.txt](/home/bruce/kernel_build/fx3_device_analysis/iommu-stagea-crc-mismatch-audit-20261129/raw/abi-layout-status.txt)
