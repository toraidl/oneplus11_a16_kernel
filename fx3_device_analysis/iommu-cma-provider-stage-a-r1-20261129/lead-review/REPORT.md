# Stage-A R1 offline review

**Offline ABI and package gates: PASS. Device execution: HOLD, not authorized.**

## Candidate and build provenance

- `usb-cascade-repair-r1.img` SHA-256: `e84d0e555a4c1e034c5da27411d2cdd6c03236e1c5273d02af7491a01ee82d95`.
- `../build-modules.sh` builds the two vendor modules from source with ordinary external Kbuild against an isolated copy of the prepared frozen-compatible baseline. The kernel configuration, `Module.symvers`, release header, and BTF base used in the build are recorded in `../logs/output-config-symvers-sha256.txt`; the compiler and linker invocations are in `../logs/kbuild.log`. No CRC, frozen header, or module metadata was edited to pass an ABI check.
- Build receipt correction: the as-run script's `vmlinux` pin had an extra final `d`, so the pre-build `sha256sum -c` skipped that malformed entry. Post-build strict SHA-256 and byte comparisons independently confirmed that the archived and staged `vmlinux` both match `8d05d7468729dbc47466405bed77e94f088495c974ecfc6a5ef17e21c749dfe0`. The as-run recipe and logs are preserved; a future rebuild should use the 64-character pin and `sha256sum --strict -c`.
- `qcom_iommu_util.ko`: SHA-256 `34d71abbe12780de633e007e4ac1ef49ea3c2e63e975feced03a24fa158b1b13`.
- `iommu-logger.ko`: SHA-256 `dcdf2a2351c20b6cc8f0324a0c36be4f485dfbe8a3c3f6fbaf46b5f45ea8b7bc`.
- Both modules carry frozen-kernel vermagic `5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64` and vendor source SCM metadata `g8b939bbf6d30`. They are unsigned. The frozen configuration does not force a signature, and the archived frozen `vmlinux` has zero-sized GKI protected/exported symbol tables. This removes a known static signing obstacle for these two modules, not all possible causes of load failure.

## Independent unpack-and-compare evidence

- The actual new Android boot v2 image was read back and its embedded gzipped CPIO audited. Only the two `.ko` entries changed from the pinned Stage-A R0 CPIO; `init`, both dependency files, entry order, and every other CPIO record are byte-identical. The frozen kernel, DTB, cmdline, and all other boot header bytes apart from the ramdisk size are unchanged.
- `module-abi-audit.json` and `module-imports.tsv`: 34 modules, 1,616 ELF modversion records, 1,552 checked against the frozen kernel and 64 additionally checked against the actual provider `.ko` in the same package. Zero mismatches and zero untracked imports. All 34 modules carry the frozen `module_layout` CRC.
- The only import CRC changes on the replaced modules were `iommu_get_msi_cookie` (`0x4b0f89f7` to `0x9267536b`) and `iommu_put_dma_cookie` (`0xd8813281` to `0x94a28868`). Export names and export CRCs of both modules are unchanged. `hyp_assign_phys` resolves to the unchanged packaged `secure_buffer.ko` with `0x398b9914`.
- Reproduction: run `python3 lead-review/repack_and_audit.py` from a clean output copy of R1, with the same pinned R0 inputs adjacent. The script never loads a module and refuses to overwrite previous artifacts. Verify the delivered files with `sha256sum -c SHA256SUMS.txt` from this directory.

## Before any device operation

- The old Stage-A wrapper is pinned to R0 and must not be reused with its old command. A future one-shot temporary boot requires a separately reviewed R1 SHA-256 pin, unique execution tag, serial and stock-boot identity, circuit-breaker, pre/post capture and recovery checks, and explicit approval. No partition flash is part of Stage-A.
- The shared runner's default success criterion is the PMIC/PDC/PMIC-GPIO chain. A future Stage-A result must separately establish the Stage-A preload gate, both module-load return codes, `qcom_dma_iommu` registration and `dma_dev` binding, expected `arm_smmu`/DWC3/UDC boundaries, and verified stock recovery. A base-chain pass or `finit_module` success alone is not an ABI or binding verdict.
- No device was accessed or module loaded. This report does not establish runtime behavior or whole-transitive ABI equivalence.
