# IOMMU provider preparation — ABI closure and private DT draft

Offline host-only analysis. No device, ADB/fastboot/ARTEMIS, SMC/HVC/MMIO access, kernel/module build, boot-image packaging, or proposed load. This directory is private to `fx3_device_analysis/iommu-provider-preparation-20261129/`; no shared source, DT, Kbuild, PROGRESS, existing report, or SSPHY candidate was modified.

## Bottom line

1. **ABI static closure: PASS for the source-narrowed core/peer field set.** Exact frozen `common/vmlinux` (sha256 `8d05d746…`, matching the exact `kernel.Image` lineage sha256 `0ff4cfba…`) was checked by BTF plus one streaming DWARF pass; actual vendor ELFs `arm_smmu.ko` and `qcom_iommu_util.ko` were checked by DWARF and split-BTF where applicable. The field matrix is `evidence/abi-field-matrix.json` and has **0 member mismatches** for the narrowed set.
2. **The prior “inline accessors make it low risk” argument is no longer needed.** The exact offsets are now measured, including `device` tail members, bitfields, `dev_iommu`, `of_phandle_args`, `io_pgtable_cfg`, ops tables, KABI guard slots, `dev_archdata`, and peer-private `qcom_io_pgtable_info`.
3. **A minimal private DT transform draft exists and host-merge validates: PASS.** It adds only TBU `qcom,iova-width` properties and one `qcom,iommu-dma` provider node linked to the existing `linux,cma` reserved-memory node. It does not copy the full vendor SMMU dtsi, change carve-out sizes, invent power/clock/SCM/TCSR data, or replace the USB supply chain.
4. **This is not device readiness.** Power/GDSC ownership, firmware context ownership, bootloader state, and peripheral state remain runtime unknowns. Even with ABI+DT static PASS, loading `arm_smmu` must not be attempted from this evidence alone.

## 1. ABI closure — exact result and boundaries

Evidence: `evidence/abi-field-matrix.json`, `evidence/io-pgtable-cfg-nested-evidence.json`, `evidence/config-evidence.json`; extractor: `tools/extract_abi.py`.

### Method

- Exact core: `oneplus11_a16/kernel_platform/common/vmlinux` sha256 `8d05d7468729dbc47466405bed77e94f088495c974ecfc6a5ef17e21c749dfe0`.
- Actual vendor ELFs: `out/kona-thinlto/dist/arm_smmu.ko` sha256 `a61f1a04…`; `qcom_iommu_util.ko` sha256 `8238c1a7…`.
- Core extraction: bpftool BTF raw parse plus one streaming `readelf --debug-dump=info` pass (64,521,225 lines, stopped after target closure; no repeated per-field pahole scans).
- Vendor extraction: actual ELF DWARF; split module BTF was decoded against the matching `out/kona-thinlto/dist/vmlinux` base. Split BTF contains only module-local types, so absence of core structs there is expected and not used as a layout failure.
- No tool installation or network use.

### Key byte layout facts (exact core BTF == exact core DWARF == vendor module DWARF)

- `struct device`: size **912**. `dma_ops` 664, `cma_area` 736, zero-sized `archdata` 752, `of_node` 752, `fwnode` 760, `iommu_group` 824, `iommu` 832, `power` 264. `dma_coherent` is bit 6757 (byte 844 bit 5). Android KABI reserve slots 1..8 occupy 848..911.
- `struct dev_pm_info`: size **344**, `usage_count` at 240 (used by `dev->power.usage_count`).
- `struct dev_iommu`: size **88**; `fwspec` and `priv` are the inline-accessed fields used by `dev_iommu_fwspec_get()` / `dev_iommu_priv_get()`.
- `struct iommu_fwspec`: base size **24**; `ops` 0, `iommu_fwnode` 8, `flags` 16, `num_ids` 20, flexible `ids` 24.
- `struct iommu_ops`: size **336**, all 42 callback/owner/bitmap member offsets match, closing the prior truncation after `def_domain_type`.
- `struct dma_map_ops`: size **216**, including Android KABI reserved slots at 184/192/200/208.
- `struct iommu_domain`: 72; `struct iommu_device`: 40; `struct of_phandle_args`: 80; `struct device_node`: 248; `struct platform_device`: 1008 (`dev` at byte 16 in bit units 128).
- `struct io_pgtable_cfg`: size **88**; direct fields `quirks` 0, `pgsize_bitmap` 8, `ias` 16, `oas` 20, `coherent_walk` 24, `tlb` 32, `iommu_dev` 40, anonymous format union 48. `struct io_pgtable_ops`: 48; `struct io_pgtable`: 152 (`fmt` 0, `cookie` 8, `cfg` 16, `ops` 104); `struct io_pgtable_init_fns`: 16.
- `enum io_pgtable_fmt`: `ARM_32_LPAE_S1=0`, `ARM_32_LPAE_S2=1`, `ARM_64_LPAE_S1=2`, `ARM_64_LPAE_S2=3`, `ARM_V7S=4`, `ARM_MALI_LPAE=5`, `AMD_IOMMU_V1=6`, `APPLE_DART=7`, `IO_PGTABLE_NUM_FMTS=8` in both exact core and vendor ELFs. `ARM_MSM_SECURE` is absent because `CONFIG_MSM_TZ_SMMU` is absent.
- Vendor peer-private `struct qcom_io_pgtable_info`: size **128** in both `arm_smmu` and `qcom_iommu_util` DWARF+split-BTF; embedded `cfg` 0, `iommu_tlb_ops` 88, `pgtable_log_ops` 96, `vmid` 104, `iova_base` 112, `iova_end` 120.

### Boundary conclusions

- `ARM_V8L_FAST` (`(unsigned)-1`) and `QCOM_ARM_64_LPAE_S1` (`(unsigned)-2`) are vendor-private formats. `qcom_alloc_io_pgtable_ops()` handles them inside `qcom_iommu_util`; only `fmt < IO_PGTABLE_NUM_FMTS` calls frozen-core `alloc_io_pgtable_ops` (`qcom-iommu-util.c:449-450`). Therefore FAST/private-format internal allocator details are **peer ABI**, not frozen-core ABI.
- The expected qsmmuv500 AArch64 stage-1 non-fast USB path uses `QCOM_ARM_64_LPAE_S1`, so it remains inside the same vendor peer pair. Nevertheless core enum and public pgtable layouts remain proven because other stage/format combinations can cross into core `alloc_io_pgtable_ops`.
- `struct iommu_group` is opaque to the modules: vendor code passes the object to exported `iommu_group_get/set_iommudata` and reads only `dev->iommu_group`. Its absence as a complete type in vendor DWARF is evidence of that boundary, not a layout hole. Exact core layout was still extracted (size 304) for completeness.
- Nested `io_pgtable_cfg` union rows used by the AArch64 stage-1 path are retained in `evidence/io-pgtable-cfg-nested-evidence.json`: absolute primary offsets `arm_lpae_s1_cfg.ttbr` 48, `.tcr` 56, `.mair` 64; TCR bitfield positions also match across exact core and vendor module DWARF.
- `CONFIG_DMA_OPS_BYPASS` is absent in the exact image config, so `device.dma_ops_bypass` is not a missing mismatch; it is compiled out of the layout.

### MSM TZ/SCM correction

Exact-image and vendor config evidence agrees that `CONFIG_MSM_TZ_SMMU` is absent. `io-pgtable-msm-secure.o` is not in the `qcom_iommu_util` object list, and `include/soc/qcom/msm_tz_smmu.h` supplies the inline zero-return stub for `register_iommu_sec_ptbl`. Thus the compiled-out secure registration path is **not** an actual SCM obstacle for this build. This does not contradict the separate DeepSeek SCM/kexec audit; secure-vmid/static-CB branches remain out of scope and inactive for the USB non-secure DMA path.

## 2. Minimal DT transform draft and host validation

Evidence: `evidence/dt-node-matrix.json`, `evidence/dt-host-validation.json`; draft: `draft/iommu-provider-base.diff`, `draft/iommu-provider-base.dts`; generated offline artifacts in `out/`.

### Transform

Starting point is the latest SSPHY 3ff6 clock-repair lineage, specifically `ssphy-clock-contract-repair-20261129/candidate/repaired-base.dts` plus stock DTBO entry. The private transform:

1. Adds `qcom,iova-width` to the 10 existing apps-SMMU TBU children, using the local 5.15 `msm-arm-smmu-kona.dtsi` node-by-node values:
   - 36-bit: `anoc_1_tbu` SID base 0x0, `anoc_2_tbu` 0x400, `anoc_1_pcie_tbu` 0x1c00.
   - 32-bit: `mnoc_hf_0/1`, `compute_dsp_0/1`, `adsp`, `mnoc_sf_0/1` TBUs.
   This deliberately does not blind-apply 32 to every TBU; USB SID0 is covered by `anoc_1_tbu` and therefore uses **36**.
2. Adds a phandle to the existing `/reserved-memory/linux,cma` node without changing its shape (`shared-dma-pool`, reusable, 4 MiB alignment, 32 MiB size, `linux,cma-default`, no `no-map`).
3. Adds `/soc/dma_dev` with only:
   - `compatible = "qcom,iommu-dma";`
   - `memory-region = <linux,cma phandle>;`
   No `dma-coherent` property is added.

### Host merge result — PASS

- First merge deliberately exposed phandle rebasing: input USBPD forward-reference phandle 1964 became effective SMB5 phandle **1965** after the new CMA phandle.
- The validator rewrote all 14 USBPD `io-channels` references dynamically, remerged, and converged at effective phandle **1965** with zero errors. It did not hard-code 1964.
- Final effective DTB sha256: `87ebb90b57eb5d46a0a2a36fb71c17c09de2149970e08415e58ad75deae41b22`.
- Validation confirms all TBU widths/SID ranges, `dma_dev` compatible and memory-region resolution to `/reserved-memory/linux,cma`, unique phandles, all 14 USBPD IIO channel IDs/providers, and unchanged CMA shape.

### CMA/coherency/config gates

Exact `kernel.Image` embedded config evidence (`evidence/exact-image.config`) has `CONFIG_CMA=y`, `CONFIG_DMA_CMA=y`, `CONFIG_CMA_SIZE_MBYTES=16`, `CONFIG_DMA_COHERENT_POOL=y`, `CONFIG_DMA_REMAP=y`, `CONFIG_OF_IOMMU=y`, `CONFIG_IOMMU_DMA=y`; core `CONFIG_ARM_SMMU` is off because the driver is a vendor module. The exact DT CMA node is 32 MiB, not merely the 16 MiB default size: reserved-memory shape controls the actual area.

`qcom-dma-iommu-generic.c:736+` requires all of the following before `probe_finished`: device must not be dma-coherent; `of_reserved_mem_device_init_by_idx()` must connect the real CMA and set `dev->cma_area`; `dma_atomic_pool_init()` must succeed; `dma_set_mask_and_coherent(64-bit)` must succeed. `of_dma_is_coherent()` walks DMA parents, so the validator explicitly rejects `dma-coherent` on the provider node; no parent in the validated effective tree makes it coherent.

## 3. Provider-only module closure and staging design (no USB consumer)

This is a design artifact only, not an executable device wrapper.

Static ordering remains:

1. baseline prerequisites already in the frozen supply chain: `qcom-scm.ko`, `secure_buffer.ko`;
2. `iommu-logger.ko`;
3. `qcom_iommu_util.ko` — registers the `qcom_dma_iommu` platform driver; with the DT draft it can bind `/soc/dma_dev` and set `probe_finished`;
4. `arm_smmu.ko` — registers TBU driver first, then SMMU driver;
5. hard host/runtime gate (future, not performed): apps-SMMU driver bound, all expected TBU children bound, no context/secure configuration errors;
6. only after that gate may any DWC3/USB consumer be allowed to probe. In this preparation design there is **no USB controller consumer** in the provider-only stage.

Rationale for no-late-load migration remains as previously proven: `dma_configure` is one-shot; `-ETIMEDOUT` is swallowed into direct mapping; later `bus_set_iommu` replay cannot attach a consumer whose fwspec ops were never populated. A late provider must not be treated as migrating already-bound direct-mapped consumers.

## 4. Remaining hard unknowns / non-authorizations

Not proven and not claimed:

- apps-SMMU power/GDSC/clock state at handoff;
- firmware ownership of context banks or secure state;
- bootloader SMR/S2CR/context state at 5.15 entry;
- actual translated DMA on the wire;
- runtime safety of probing/resetting the SMMU.

`qcom,skip-init` is still a no-op in this 5.15 vendor driver and cannot preserve bootloader mappings. This report supplies static ABI and DT contract closure only. It does not authorize loading SMMU, does not produce a device wrapper, and does not claim device readiness.
